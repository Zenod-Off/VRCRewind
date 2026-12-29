import base64
import http.cookiejar
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

BASE_URL = "https://api.vrchat.cloud/api/1"
USER_AGENT = "VRCRewind/1.0 (https://github.com/Zenod-Off/VRCRewind)"
TAILLE_PAGE_AMIS = 100
DELAI_ENTRE_PAGES_SEC = 0.5
MAX_PAGES_PAR_LISTE = 50
TTL_SESSION_2FA_SEC = 300.0
MAX_ESSAIS_2FA = 3
RE_USR_ID = re.compile(r"^usr_[a-zA-Z0-9-]+$")

METHODES_2FA_AUTORISEES = {
    "totp": "totp",
    "emailotp": "emailotp",
    "otp": "otp",
}


class ErreurVRChatAPI(Exception):
    def __init__(self, message, status_http=502, code="vrchat_api_error"):
        super().__init__(message)
        self.message = str(message)
        self.status_http = int(status_http)
        self.code = str(code)


def _extraire_message_erreur_http(corps_brut, code_http):
    try:
        data = json.loads(corps_brut.decode("utf-8", errors="replace"))
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if isinstance(err, str) and err.strip():
                return err.strip()
            if data.get("message"):
                return str(data["message"])
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    return f"Erreur API VRChat (HTTP {code_http})"


class SessionVRChat:
    """Session HTTP VRChat strictement en mémoire (aucune persistance sur disque)."""

    def __init__(self, opener=None, timeout=15.0, delai_page_sec=DELAI_ENTRE_PAGES_SEC, sleep_fn=time.sleep):
        self._cookie_jar = http.cookiejar.CookieJar()
        self._opener = opener or urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._cookie_jar)
        )
        self._timeout = float(timeout)
        self._delai_page_sec = max(0.0, float(delai_page_sec))
        self._sleep = sleep_fn
        self._fermee = False

    def _requete_json(self, methode, chemin, payload=None, extra_headers=None):
        url = f"{BASE_URL}{chemin}"
        data_bytes = None
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if payload is not None:
            data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=methode)
        try:
            with self._opener.open(req, timeout=self._timeout) as resp:
                brut = resp.read()
                if not brut:
                    return {}
                return json.loads(brut.decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as err:
            corps = b""
            try:
                corps = err.read() or b""
            except OSError:
                pass
            msg = _extraire_message_erreur_http(corps, err.code)
            if err.code == 401:
                raise ErreurVRChatAPI(msg, status_http=401, code="auth_failed") from None
            if err.code == 429:
                raise ErreurVRChatAPI(
                    "Trop de requêtes vers l'API VRChat (HTTP 429). Réessaie dans quelques instants.",
                    status_http=429,
                    code="rate_limited",
                ) from None
            if err.code == 400:
                raise ErreurVRChatAPI(msg, status_http=400, code="bad_request") from None
            raise ErreurVRChatAPI(msg, status_http=502, code="vrchat_api_error") from None
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise ErreurVRChatAPI(
                f"Impossible de joindre l'API VRChat : {getattr(err, 'reason', err)}",
                status_http=502,
                code="network_error",
            ) from None
        except json.JSONDecodeError:
            raise ErreurVRChatAPI(
                "Réponse JSON invalide reçue depuis l'API VRChat.",
                status_http=502,
                code="invalid_response",
            ) from None

    def authentifier(self, username, password):
        user_str = str(username or "").strip()
        pass_str = str(password or "")
        if not user_str or not pass_str:
            raise ErreurVRChatAPI(
                "Identifiant et mot de passe requis.",
                status_http=400,
                code="missing_credentials",
            )

        # L'API VRChat attend un encodage URL de username et password avant Base64
        brut_basic = f"{quote(user_str, safe='')}:{quote(pass_str, safe='')}".encode("utf-8")
        entete_basic = "Basic " + base64.b64encode(brut_basic).decode("ascii")
        del brut_basic

        data = self._requete_json("GET", "/auth/user", extra_headers={"Authorization": entete_basic})
        del entete_basic

        methodes_brutes = data.get("requiresTwoFactorAuth") if isinstance(data, dict) else None
        if isinstance(methodes_brutes, list) and methodes_brutes:
            methodes = [str(m).strip() for m in methodes_brutes if str(m).strip()]
            return {"requires_2fa": True, "methods": methodes}

        return {"requires_2fa": False, "methods": []}

    def verifier_2fa(self, code, method="totp"):
        code_propre = str(code or "").strip().replace(" ", "")
        if not code_propre:
            raise ErreurVRChatAPI("Code 2FA requis.", status_http=400, code="missing_2fa")

        methode_cle = str(method or "totp").strip().lower()
        endpoint = METHODES_2FA_AUTORISEES.get(methode_cle)
        if not endpoint:
            raise ErreurVRChatAPI(
                f"Méthode 2FA non prise en charge : {method}",
                status_http=400,
                code="invalid_2fa_method",
            )

        try:
            data = self._requete_json(
                "POST",
                f"/auth/twofactorauth/{endpoint}/verify",
                payload={"code": code_propre},
            )
        except ErreurVRChatAPI as err:
            if err.status_http in (400, 401):
                raise ErreurVRChatAPI(
                    err.message or "Code 2FA refusé.",
                    status_http=401,
                    code="invalid_2fa",
                ) from None
            raise

        if not isinstance(data, dict) or not data.get("verified"):
            raise ErreurVRChatAPI("Code 2FA invalide.", status_http=401, code="invalid_2fa")

        return True

    def recuperer_amis(self):
        amis = {}
        requete_effectuee = False

        # L'API VRChat sépare amis en ligne/actifs (offline=false) et hors-ligne (offline=true)
        for offline_val in ("false", "true"):
            offset = 0
            for _ in range(MAX_PAGES_PAR_LISTE):
                if requete_effectuee and self._delai_page_sec > 0:
                    self._sleep(self._delai_page_sec)
                qs = urlencode({
                    "n": TAILLE_PAGE_AMIS,
                    "offset": offset,
                    "offline": offline_val,
                })
                page = self._requete_json("GET", f"/auth/user/friends?{qs}")
                requete_effectuee = True
                if not isinstance(page, list) or not page:
                    break

                ajoutes_page = 0
                for entree in page:
                    if not isinstance(entree, dict):
                        continue
                    uid = str(entree.get("id") or "").strip()
                    if not RE_USR_ID.match(uid):
                        continue
                    nom = str(entree.get("displayName") or "").strip()
                    amis[uid] = nom or amis.get(uid) or uid
                    ajoutes_page += 1

                if len(page) < TAILLE_PAGE_AMIS or ajoutes_page == 0:
                    break
                offset += len(page)

        return amis

    def deconnecter(self):
        if self._fermee:
            return
        self._fermee = True
        try:
            self._requete_json("PUT", "/logout")
        except (ErreurVRChatAPI, OSError):
            pass
        finally:
            try:
                self._cookie_jar.clear()
            except KeyError:
                pass


class GestionnaireSessions2FA:
    """Stocke temporairement en RAM uniquement les sessions 2FA en attente."""

    def __init__(self, ttl_sec=TTL_SESSION_2FA_SEC, max_essais=MAX_ESSAIS_2FA, fabrique_session=SessionVRChat):
        self._ttl_sec = float(ttl_sec)
        self._max_essais = int(max_essais)
        self._fabrique_session = fabrique_session
        self._verrou = threading.Lock()
        self._sessions = {}

    def _purger_expirees_locked(self):
        maintenant = time.monotonic()
        expirees = [
            tok for tok, entry in self._sessions.items()
            if (maintenant - entry["cree_a"]) > self._ttl_sec
        ]
        sessions_a_fermer = []
        for tok in expirees:
            entry = self._sessions.pop(tok, None)
            if entry:
                sessions_a_fermer.append(entry["session"])
        return sessions_a_fermer

    def purger_expirees(self):
        with self._verrou:
            a_fermer = self._purger_expirees_locked()
        for sess in a_fermer:
            sess.deconnecter()

    def demarrer_sync(self, username, password):
        self.purger_expirees()
        session = self._fabrique_session()
        conservee_2fa = False
        try:
            etat = session.authentifier(username, password)
            if etat["requires_2fa"]:
                token = secrets.token_urlsafe(24)
                with self._verrou:
                    self._sessions[token] = {
                        "session": session,
                        "methods": etat["methods"],
                        "cree_a": time.monotonic(),
                        "essais": 0,
                    }
                conservee_2fa = True
                return {
                    "requires_2fa": True,
                    "session_token": token,
                    "methods": etat["methods"],
                }

            amis = session.recuperer_amis()
            return {
                "requires_2fa": False,
                "amis": amis,
            }
        finally:
            if not conservee_2fa:
                session.deconnecter()

    def completer_2fa(self, session_token, code, method="totp"):
        self.purger_expirees()
        tok = str(session_token or "").strip()
        if not tok:
            raise ErreurVRChatAPI("Session 2FA manquante.", status_http=400, code="missing_session")

        with self._verrou:
            entry = self._sessions.get(tok)
            if not entry:
                raise ErreurVRChatAPI(
                    "Session 2FA expirée ou introuvable. Recommence la connexion.",
                    status_http=410,
                    code="session_expired",
                )
            session = entry["session"]

        try:
            session.verifier_2fa(code, method=method)
        except ErreurVRChatAPI as err:
            if err.code == "invalid_2fa":
                a_fermer = None
                with self._verrou:
                    cur = self._sessions.get(tok)
                    if cur:
                        cur["essais"] += 1
                        if cur["essais"] >= self._max_essais:
                            a_fermer = self._sessions.pop(tok)["session"]
                if a_fermer is not None:
                    a_fermer.deconnecter()
                    raise ErreurVRChatAPI(
                        "Trop d'essais 2FA invalides : session annulée.",
                        status_http=401,
                        code="too_many_2fa_attempts",
                    ) from None
            raise

        with self._verrou:
            self._sessions.pop(tok, None)

        try:
            amis = session.recuperer_amis()
            return {
                "requires_2fa": False,
                "amis": amis,
            }
        finally:
            session.deconnecter()

    def annuler(self, session_token):
        tok = str(session_token or "").strip()
        session = None
        with self._verrou:
            a_fermer = self._purger_expirees_locked()
            if tok:
                entry = self._sessions.pop(tok, None)
                if entry:
                    session = entry["session"]
        for s in a_fermer:
            s.deconnecter()
        if session is not None:
            session.deconnecter()
            return True
        return False

    def tout_fermer(self):
        with self._verrou:
            sessions = [e["session"] for e in self._sessions.values()]
            self._sessions.clear()
        for sess in sessions:
            sess.deconnecter()
