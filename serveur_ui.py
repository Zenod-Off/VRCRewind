import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import quote, urlparse

from rewind import (
    APP_VERSION,
    DOSSIER_SCRIPT,
    FICHIER_CONFIG,
    FICHIER_NOMS_AMIS,
    charger_config,
    charger_json,
    sauvegarder_json,
    generer_rewind,
    verifier_mise_a_jour_github,
)
from steamvr_autolaunch import (
    ErreurSteamVR,
    verifier_autolaunch,
    enregistrer_autolaunch,
    desenregistrer_autolaunch,
)
from vrc_api_sync import ErreurVRChatAPI, GestionnaireSessions2FA
from vrc_tracker import rattraper_logs_vrchat

PORT = 8765
MAX_IMPORT_SQLITE_OCTETS = 512 * 1024 * 1024
ENTETE_SQLITE = b"SQLite format 3\x00"
RE_USR_ID = re.compile(r"^usr_[a-zA-Z0-9-]+$")
VERROU_ECRITURE = threading.Lock()
GESTIONNAIRE_VRC_2FA = GestionnaireSessions2FA()
_VERROU_UPDATE = threading.Lock()
_ETAT_UPDATE = {
    "verifie": False,
    "disponible": False,
    "version_actuelle": APP_VERSION,
    "version_distante": None,
    "url": None,
}


def lancer_check_update_demarrage(config=None, opener=None, timeout=3.0, asynchrone=True):
    cfg = config if isinstance(config, dict) else charger_config()
    if not bool(cfg.get("check_updates", True)):
        with _VERROU_UPDATE:
            _ETAT_UPDATE.update({
                "verifie": False,
                "disponible": False,
                "version_actuelle": APP_VERSION,
                "version_distante": None,
                "url": None,
            })
        return False

    def _travail():
        res = verifier_mise_a_jour_github(
            version_actuelle=APP_VERSION,
            timeout=timeout,
            opener=opener,
        )
        with _VERROU_UPDATE:
            _ETAT_UPDATE.update(res)

    if asynchrone:
        threading.Thread(target=_travail, daemon=True).start()
    else:
        _travail()
    return True


def _securiser_flux_console():
    """Garantit des flux stdout/stderr UTF-8 sûrs (évite le devnull cp1252 ouvert par pywebview)."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
    elif hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")
    elif hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(errors="replace")
        except Exception:
            pass


def scanner_logs_locaux(config=None, dossier_logs=None, regenerer=True):
    with VERROU_ECRITURE:
        cfg = config if isinstance(config, dict) else charger_config()
        bilan = rattraper_logs_vrchat(config=cfg, dossier_logs=dossier_logs)
        ajouts_bruts = (
            bilan.get("ajouts")
            if isinstance(bilan, dict) and isinstance(bilan.get("ajouts"), dict)
            else {}
        )
        ajouts = {
            "avatars": int(ajouts_bruts.get("avatars", 0) or 0),
            "mondes": int(ajouts_bruts.get("mondes", 0) or 0),
            "joueurs": int(ajouts_bruts.get("joueurs", 0) or 0),
            "interactions": int(ajouts_bruts.get("interactions", 0) or 0),
        }
        logs_scannes = int((bilan or {}).get("logs_scannes", 0) or 0)
        logs_ignores = int((bilan or {}).get("logs_ignores", 0) or 0)
        total_ajouts = sum(ajouts.values())
        if regenerer and (total_ajouts > 0 or logs_scannes > 0):
            generer_rewind(afficher_console=False)

    return {
        "ok": True,
        "logs_scannes": logs_scannes,
        "logs_ignores": logs_ignores,
        "ajouts": ajouts,
        "total_ajouts": total_ajouts,
    }


def obtenir_etat_update():
    cfg = charger_config()
    with _VERROU_UPDATE:
        copie = dict(_ETAT_UPDATE)
    return {
        "ok": True,
        "check_updates": bool(cfg.get("check_updates", True)),
        **copie,
    }


def chemin_vrcx_defaut():
    appdata = os.environ.get("APPDATA") or os.path.expandvars(r"%APPDATA%")
    return os.path.join(appdata, "VRCX", "VRCX.sqlite3")


def charger_amis_dict(chemin=None):
    cible = chemin or FICHIER_NOMS_AMIS
    brut = charger_json(cible, {})
    if isinstance(brut, dict):
        return {
            str(k).strip(): (str(v).strip() if v is not None else "")
            for k, v in brut.items()
            if str(k or "").strip()
        }
    if isinstance(brut, list):
        return {
            str(item).strip(): str(item).strip()
            for item in brut
            if str(item or "").strip()
        }
    return {}


def basculer_ami(amis_dict, user_id, username="", action="toggle"):
    u_id = str(user_id or "").strip()
    pseudo = str(username or "").strip()
    if not u_id:
        raise ValueError("user_id manquant")

    u_low = u_id.lower()
    p_low = pseudo.lower()
    cles_id = [k for k in amis_dict if k.lower() == u_low]
    cles_legacy = [
        k for k in amis_dict
        if not k.lower().startswith("usr_")
        and p_low
        and (k.lower() == p_low or str(amis_dict.get(k) or "").strip().lower() == p_low)
    ]
    deja_ami = bool(cles_id or cles_legacy)

    act = str(action or "toggle").strip().lower()
    if act == "add" or (act == "toggle" and not deja_ami):
        cle_cible = cles_id[0] if cles_id else u_id
        existant = str(amis_dict.get(cle_cible) or "").strip()
        if pseudo:
            amis_dict[cle_cible] = pseudo
        elif not existant:
            amis_dict[cle_cible] = u_id
        return True

    for cle in cles_id + cles_legacy:
        amis_dict.pop(cle, None)
    return False


def fusionner_amis(amis_dict, nouveaux_amis):
    ajoutes = 0
    mis_a_jour = 0
    deja_presents = 0
    index_cles = {k.lower(): k for k in amis_dict}

    for usr_id, pseudo in (nouveaux_amis or {}).items():
        u = str(usr_id or "").strip()
        p = str(pseudo or "").strip() or u
        if not u:
            continue
        u_low = u.lower()
        if u_low not in index_cles:
            amis_dict[u] = p
            index_cles[u_low] = u
            ajoutes += 1
        else:
            cle_ex = index_cles[u_low]
            val_ex = str(amis_dict.get(cle_ex) or "").strip()
            if (not val_ex or val_ex.lower() == u_low) and p != val_ex:
                amis_dict[cle_ex] = p
                mis_a_jour += 1
            else:
                deja_presents += 1

    return {
        "ajoutes": ajoutes,
        "mis_a_jour": mis_a_jour,
        "deja_presents": deja_presents,
    }


def _quoter_ident(nom):
    return '"' + str(nom).replace('"', '""') + '"'


def _ouvrir_sqlite_lecture_seule(chemin_sqlite):
    chemin_abs = os.path.abspath(chemin_sqlite).replace("\\", "/")
    uri = f"file:{quote(chemin_abs, safe=':/')}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=3.0)
    con.execute("PRAGMA query_only = ON;")
    return con


def _colonnes_table(cur, table):
    lignes = cur.execute(f"PRAGMA table_info({_quoter_ident(table)})").fetchall()
    return {str(col[1]).lower(): str(col[1]) for col in lignes}


def _trouver_colonne(cols_map, candidats):
    for c in candidats:
        if c in cols_map:
            return cols_map[c]
    return None


def _extraire_depuis_connexion_vrcx(con):
    cur = con.cursor()
    tables = [
        r[0]
        for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
    ]

    amis = {}
    tables_lues = []

    tables_current = [
        t for t in tables
        if t.lower() == "friend_log_current" or t.lower().endswith("_friend_log_current")
    ]
    tables_history = [
        t for t in tables
        if t.lower() == "friend_log_history" or t.lower().endswith("_friend_log_history")
    ]

    # 1. Source principale : tables d'amis actuels (*_friend_log_current)
    for table in tables_current:
        cols = _colonnes_table(cur, table)
        col_uid = _trouver_colonne(cols, ("user_id", "userid", "id"))
        col_nom = _trouver_colonne(cols, ("display_name", "displayname", "username", "name"))
        if not col_uid:
            continue
        select_cols = _quoter_ident(col_uid)
        if col_nom:
            select_cols += f", {_quoter_ident(col_nom)}"
        lignes = cur.execute(f"SELECT {select_cols} FROM {_quoter_ident(table)}").fetchall()
        lus_table = 0
        for row in lignes:
            uid = str(row[0] or "").strip()
            if not RE_USR_ID.match(uid):
                continue
            nom = str(row[1] or "").strip() if col_nom and len(row) > 1 else ""
            amis[uid] = nom or amis.get(uid) or uid
            lus_table += 1
        if lus_table > 0:
            tables_lues.append(table)

    # 2. Repli si *_friend_log_current est absente ou vide : *_friend_log_history
    if not amis and tables_history:
        for table in tables_history:
            cols = _colonnes_table(cur, table)
            col_uid = _trouver_colonne(cols, ("user_id", "userid"))
            col_nom = _trouver_colonne(cols, ("display_name", "displayname", "username", "name"))
            col_type = _trouver_colonne(cols, ("type",))
            col_order = _trouver_colonne(cols, ("id", "created_at"))
            if not col_uid:
                continue
            parts = [_quoter_ident(col_uid)]
            parts.append(_quoter_ident(col_nom) if col_nom else "''")
            parts.append(_quoter_ident(col_type) if col_type else "''")
            order_sql = f" ORDER BY {_quoter_ident(col_order)} ASC" if col_order else ""
            lignes = cur.execute(
                f"SELECT {', '.join(parts)} FROM {_quoter_ident(table)}{order_sql}"
            ).fetchall()
            actifs = {}
            for uid_raw, nom_raw, typ_raw in lignes:
                uid = str(uid_raw or "").strip()
                if not RE_USR_ID.match(uid):
                    continue
                nom = str(nom_raw or "").strip()
                typ = str(typ_raw or "").strip().lower()
                if typ == "unfriend":
                    actifs.pop(uid, None)
                else:
                    actifs[uid] = nom or actifs.get(uid) or uid
            if actifs:
                amis.update(actifs)
                tables_lues.append(table)

    # 3. Complément : favorite_friend (résolution des pseudos manquants via l'historique/cache)
    if "favorite_friend" in [t.lower() for t in tables]:
        table_fav = next(t for t in tables if t.lower() == "favorite_friend")
        cols_fav = _colonnes_table(cur, table_fav)
        col_uid = _trouver_colonne(cols_fav, ("user_id", "userid"))
        if col_uid:
            manquants = []
            for (uid_raw,) in cur.execute(
                f"SELECT {_quoter_ident(col_uid)} FROM {_quoter_ident(table_fav)}"
            ).fetchall():
                uid = str(uid_raw or "").strip()
                if RE_USR_ID.match(uid) and uid not in amis:
                    manquants.append(uid)

            if manquants:
                noms_resolus = {}
                tables_lookup = tables_history + [
                    t for t in tables
                    if any(
                        t.lower().endswith(sfx)
                        for sfx in ("_feed_gps", "_feed_online_offline", "_feed_status", "gamelog_join_leave")
                    )
                ]
                restants = set(manquants)
                for tbl in tables_lookup:
                    if not restants:
                        break
                    cols_l = _colonnes_table(cur, tbl)
                    c_u = _trouver_colonne(cols_l, ("user_id", "userid"))
                    c_n = _trouver_colonne(cols_l, ("display_name", "displayname", "username", "name"))
                    if not c_u or not c_n:
                        continue
                    c_ord = _trouver_colonne(cols_l, ("id", "created_at"))
                    ord_sql = f" ORDER BY {_quoter_ident(c_ord)} DESC" if c_ord else ""
                    for uid in list(restants):
                        row = cur.execute(
                            f"SELECT {_quoter_ident(c_n)} FROM {_quoter_ident(tbl)} "
                            f"WHERE {_quoter_ident(c_u)} = ? AND {_quoter_ident(c_n)} IS NOT NULL "
                            f"AND TRIM({_quoter_ident(c_n)}) != ''{ord_sql} LIMIT 1",
                            (uid,),
                        ).fetchone()
                        if row and str(row[0] or "").strip():
                            noms_resolus[uid] = str(row[0]).strip()
                            restants.discard(uid)

                for uid in manquants:
                    amis[uid] = noms_resolus.get(uid) or uid
                tables_lues.append(table_fav)

    return {"amis": amis, "tables_lues": tables_lues}


def extraire_amis_vrcx_sqlite(chemin_sqlite):
    if not chemin_sqlite or not os.path.isfile(chemin_sqlite):
        raise FileNotFoundError(chemin_sqlite or "")

    with open(chemin_sqlite, "rb") as f:
        entete = f.read(len(ENTETE_SQLITE))
    if entete != ENTETE_SQLITE:
        raise ValueError("Le fichier sélectionné n'est pas une base SQLite valide.")

    tmp_copie = None
    con = None
    try:
        try:
            con = _ouvrir_sqlite_lecture_seule(chemin_sqlite)
            return _extraire_depuis_connexion_vrcx(con)
        except sqlite3.OperationalError:
            if con is not None:
                con.close()
                con = None
            fd, tmp_copie = tempfile.mkstemp(prefix="vrcrewind_vrcx_ro_", suffix=".sqlite3")
            os.close(fd)
            shutil.copyfile(chemin_sqlite, tmp_copie)
            con = _ouvrir_sqlite_lecture_seule(tmp_copie)
            return _extraire_depuis_connexion_vrcx(con)
    finally:
        if con is not None:
            con.close()
        if tmp_copie and os.path.exists(tmp_copie):
            try:
                os.remove(tmp_copie)
            except OSError:
                pass


class RewindHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DOSSIER_SCRIPT, **kwargs)

    def _origine_locale_autorisee(self):
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return None
        parsed = urlparse(origin)
        if parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"):
            return origin
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        origine = self._origine_locale_autorisee()
        if origine:
            self.send_header("Access-Control-Allow-Origin", origine)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _envoyer_json(self, code_http, donnees):
        reponse = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(code_http)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(reponse)))
        self.end_headers()
        self.wfile.write(reponse)
        self.wfile.flush()

    def _lire_corps(self, limite=None):
        try:
            longueur = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return None
        if longueur < 0:
            return None
        if limite is not None and longueur > limite:
            return False
        return self.rfile.read(longueur) if longueur > 0 else b""

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/amis":
            amis = charger_amis_dict()
            self._envoyer_json(
                200,
                {
                    "ok": True,
                    "total": len(amis),
                    "amis": amis,
                    "vrcx_defaut_present": os.path.isfile(chemin_vrcx_defaut()),
                },
            )
            return
        if parsed.path == "/api/steamvr/autolaunch":
            self._envoyer_json(200, {"ok": True, "statut": verifier_autolaunch()})
            return
        if parsed.path == "/api/update-status":
            self._envoyer_json(200, obtenir_etat_update())
            return
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/config":
            self._gerer_post_config()
            return
        if parsed.path == "/api/amis/toggle":
            self._gerer_post_amis_toggle()
            return
        if parsed.path == "/api/amis/import-vrcx":
            self._gerer_post_import_vrcx()
            return
        if parsed.path == "/api/amis/sync-vrchat":
            self._gerer_post_sync_vrchat()
            return
        if parsed.path == "/api/amis/sync-vrchat/2fa":
            self._gerer_post_sync_vrchat_2fa()
            return
        if parsed.path == "/api/amis/sync-vrchat/cancel":
            self._gerer_post_sync_vrchat_cancel()
            return
        if parsed.path == "/api/steamvr/autolaunch":
            self._gerer_post_steamvr_autolaunch()
            return
        if parsed.path == "/api/logs/scan":
            self._gerer_post_scan_logs()
            return

        self._envoyer_json(404, {"ok": False, "error": "Endpoint inconnu"})

    def _gerer_post_config(self):
        brut = self._lire_corps(limite=1024 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"

        try:
            payload = json.loads(corps)
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return

        try:
            with VERROU_ECRITURE:
                cfg = charger_config()

                if "langue" in payload and payload["langue"]:
                    cfg["langue"] = str(payload["langue"]).strip().lower()

                if "periode" in payload:
                    p = payload["periode"]
                    cfg["periode"] = None if (p is None or str(p).strip() == "") else str(p).strip()

                if "amis_uniquement" in payload:
                    cfg["amis_uniquement"] = bool(payload["amis_uniquement"])

                if "check_updates" in payload:
                    cfg["check_updates"] = bool(payload["check_updates"])

                if "top_n" in payload and not isinstance(payload["top_n"], bool):
                    try:
                        val_top_n = int(payload["top_n"])
                        if val_top_n > 0:
                            cfg["top_n"] = val_top_n
                    except (TypeError, ValueError):
                        pass

                if isinstance(payload.get("modules"), dict):
                    for k in ("avatars", "mondes", "joueurs", "interactions"):
                        if k in payload["modules"]:
                            cfg["modules"][k] = bool(payload["modules"][k])

                if isinstance(payload.get("rewind_interactif"), dict):
                    ri = payload["rewind_interactif"]
                    if "debloquer_manuellement" in ri:
                        cfg["rewind_interactif"]["debloquer_manuellement"] = bool(ri["debloquer_manuellement"])
                    if "date_declenchement" in ri and ri["date_declenchement"]:
                        cfg["rewind_interactif"]["date_declenchement"] = str(ri["date_declenchement"]).strip()

                sauvegarder_json(FICHIER_CONFIG, cfg)
                generer_rewind(afficher_console=False)
        except Exception as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur génération rapport : {err}"})
            return

        self._envoyer_json(200, {"ok": True, "config": cfg})

    def _gerer_post_amis_toggle(self):
        brut = self._lire_corps(limite=256 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"

        try:
            payload = json.loads(corps)
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return

        user_id = str(payload.get("user_id") or "").strip() if isinstance(payload, dict) else ""
        username = str(payload.get("username") or "").strip() if isinstance(payload, dict) else ""
        action = str(payload.get("action") or "toggle").strip().lower() if isinstance(payload, dict) else "toggle"
        if not user_id:
            self._envoyer_json(400, {"ok": False, "error": "user_id requis"})
            return
        if action not in ("toggle", "add", "remove"):
            self._envoyer_json(400, {"ok": False, "error": "action invalide"})
            return

        try:
            with VERROU_ECRITURE:
                amis = charger_amis_dict()
                est_ami_apres = basculer_ami(amis, user_id, username=username, action=action)
                sauvegarder_json(FICHIER_NOMS_AMIS, amis)
                generer_rewind(afficher_console=False)
                total_amis = len(amis)
        except Exception as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur mise à jour amis : {err}"})
            return

        self._envoyer_json(
            200,
            {
                "ok": True,
                "user_id": user_id,
                "est_ami": est_ami_apres,
                "total_amis": total_amis,
            },
        )

    def _gerer_post_import_vrcx(self):
        content_type = str(self.headers.get("Content-Type") or "").lower()
        brut = self._lire_corps(limite=MAX_IMPORT_SQLITE_OCTETS)
        if brut is False:
            self._envoyer_json(413, {"ok": False, "error": "Fichier trop volumineux"})
            return
        if brut is None:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return

        tmp_upload = None
        try:
            if "application/octet-stream" in content_type:
                if not brut or not brut.startswith(ENTETE_SQLITE):
                    self._envoyer_json(
                        400,
                        {"ok": False, "code": "invalid_sqlite", "error": "Fichier SQLite invalide"},
                    )
                    return
                fd, tmp_upload = tempfile.mkstemp(prefix="vrcrewind_upload_", suffix=".sqlite3")
                with os.fdopen(fd, "wb") as f_tmp:
                    f_tmp.write(brut)
                source = "fichier"
                extraction = extraire_amis_vrcx_sqlite(tmp_upload)
            else:
                corps = brut.decode("utf-8", errors="replace") if brut else "{}"
                try:
                    payload = json.loads(corps) if corps.strip() else {}
                except json.JSONDecodeError:
                    self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
                    return
                if not isinstance(payload, dict):
                    self._envoyer_json(400, {"ok": False, "error": "Payload JSON invalide"})
                    return

                chemin_demande = str(payload.get("chemin") or "").strip()
                if chemin_demande:
                    chemin_cible = os.path.expandvars(chemin_demande)
                    source = "fichier"
                else:
                    chemin_cible = chemin_vrcx_defaut()
                    source = "vrcx_defaut"

                if not os.path.isfile(chemin_cible):
                    self._envoyer_json(
                        404,
                        {
                            "ok": False,
                            "code": "vrcx_not_found",
                            "error": f"Base VRCX introuvable : {chemin_cible}",
                            "chemin_recherche": chemin_cible,
                        },
                    )
                    return

                extraction = extraire_amis_vrcx_sqlite(chemin_cible)
        except ValueError as err:
            self._envoyer_json(400, {"ok": False, "code": "invalid_sqlite", "error": str(err)})
            return
        except (sqlite3.Error, OSError) as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur lecture SQLite : {err}"})
            return
        finally:
            if tmp_upload and os.path.exists(tmp_upload):
                try:
                    os.remove(tmp_upload)
                except OSError:
                    pass

        amis_vrcx = extraction["amis"]
        try:
            with VERROU_ECRITURE:
                amis = charger_amis_dict()
                stats = fusionner_amis(amis, amis_vrcx)
                sauvegarder_json(FICHIER_NOMS_AMIS, amis)
                generer_rewind(afficher_console=False)
                total_amis = len(amis)
        except Exception as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur sauvegarde amis : {err}"})
            return

        self._envoyer_json(
            200,
            {
                "ok": True,
                "source": source,
                "tables_lues": extraction["tables_lues"],
                "total_lus": len(amis_vrcx),
                "ajoutes": stats["ajoutes"],
                "mis_a_jour": stats["mis_a_jour"],
                "deja_presents": stats["deja_presents"],
                "total_amis": total_amis,
            },
        )

    def _sauvegarder_amis_sync_vrchat(self, amis_api):
        with VERROU_ECRITURE:
            amis = charger_amis_dict()
            stats = fusionner_amis(amis, amis_api)
            sauvegarder_json(FICHIER_NOMS_AMIS, amis)
            generer_rewind(afficher_console=False)
            total_amis = len(amis)
        return {
            "ok": True,
            "requires_2fa": False,
            "total_lus": len(amis_api),
            "ajoutes": stats["ajoutes"],
            "mis_a_jour": stats["mis_a_jour"],
            "deja_presents": stats["deja_presents"],
            "total_amis": total_amis,
        }

    def _gerer_post_sync_vrchat(self):
        brut = self._lire_corps(limite=64 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"
        try:
            payload = json.loads(corps)
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return
        if not isinstance(payload, dict):
            self._envoyer_json(400, {"ok": False, "error": "Payload JSON invalide"})
            return

        username = str(payload.get("username") or "").strip()
        password = str(payload.get("password") or "")
        if not username or not password:
            self._envoyer_json(
                400,
                {"ok": False, "code": "missing_credentials", "error": "Identifiant et mot de passe requis."},
            )
            return

        try:
            resultat = GESTIONNAIRE_VRC_2FA.demarrer_sync(username, password)
        except ErreurVRChatAPI as err:
            self._envoyer_json(err.status_http, {"ok": False, "code": err.code, "error": err.message})
            return
        finally:
            password = ""

        if resultat.get("requires_2fa"):
            self._envoyer_json(
                200,
                {
                    "ok": True,
                    "requires_2fa": True,
                    "session_token": resultat["session_token"],
                    "methods": resultat["methods"],
                },
            )
            return

        reponse = self._sauvegarder_amis_sync_vrchat(resultat["amis"])
        self._envoyer_json(200, reponse)

    def _gerer_post_sync_vrchat_2fa(self):
        brut = self._lire_corps(limite=32 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"
        try:
            payload = json.loads(corps)
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return
        if not isinstance(payload, dict):
            self._envoyer_json(400, {"ok": False, "error": "Payload JSON invalide"})
            return

        session_token = str(payload.get("session_token") or "").strip()
        code = str(payload.get("code") or "").strip()
        method = str(payload.get("method") or "totp").strip()
        if not session_token or not code:
            self._envoyer_json(
                400,
                {"ok": False, "code": "missing_2fa", "error": "Jeton de session et code 2FA requis."},
            )
            return

        try:
            resultat = GESTIONNAIRE_VRC_2FA.completer_2fa(session_token, code, method=method)
        except ErreurVRChatAPI as err:
            self._envoyer_json(err.status_http, {"ok": False, "code": err.code, "error": err.message})
            return
        finally:
            code = ""

        reponse = self._sauvegarder_amis_sync_vrchat(resultat["amis"])
        self._envoyer_json(200, reponse)

    def _gerer_post_sync_vrchat_cancel(self):
        brut = self._lire_corps(limite=16 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"
        try:
            payload = json.loads(corps) if corps.strip() else {}
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return
        if not isinstance(payload, dict):
            self._envoyer_json(400, {"ok": False, "error": "Payload JSON invalide"})
            return

        session_token = str(payload.get("session_token") or "").strip()
        GESTIONNAIRE_VRC_2FA.annuler(session_token)
        self._envoyer_json(200, {"ok": True})

    def _gerer_post_steamvr_autolaunch(self):
        brut = self._lire_corps(limite=16 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return
        corps = brut.decode("utf-8", errors="replace") if brut else "{}"
        try:
            payload = json.loads(corps) if corps.strip() else {}
        except json.JSONDecodeError:
            self._envoyer_json(400, {"ok": False, "error": "JSON invalide"})
            return
        if not isinstance(payload, dict):
            self._envoyer_json(400, {"ok": False, "error": "Payload JSON invalide"})
            return

        action = str(payload.get("action") or "toggle").strip().lower()
        if action not in ("register", "unregister", "toggle"):
            self._envoyer_json(400, {"ok": False, "error": "action invalide"})
            return

        try:
            with VERROU_ECRITURE:
                if action == "toggle":
                    courant = verifier_autolaunch()
                    if courant["actif"]:
                        statut = desenregistrer_autolaunch()
                    else:
                        statut = enregistrer_autolaunch()
                elif action == "register":
                    statut = enregistrer_autolaunch()
                else:
                    statut = desenregistrer_autolaunch()
        except ErreurSteamVR as err:
            self._envoyer_json(400, {"ok": False, "code": err.code, "error": err.message})
            return
        except OSError as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur SteamVR : {err}"})
            return

        self._envoyer_json(200, {"ok": True, "statut": statut})

    def _gerer_post_scan_logs(self):
        brut = self._lire_corps(limite=16 * 1024)
        if brut is None or brut is False:
            self._envoyer_json(400, {"ok": False, "error": "Requête invalide"})
            return

        try:
            resultat = scanner_logs_locaux(regenerer=True)
        except OSError as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur lecture logs : {err}"})
            return
        except Exception as err:
            self._envoyer_json(500, {"ok": False, "error": f"Erreur analyse logs : {err}"})
            return

        self._envoyer_json(200, resultat)

    def log_message(self, format, *args):
        pass


def _lancer_fenetre_native(url, titre="VRCRewind"):
    _securiser_flux_console()
    import webview

    webview.create_window(
        titre,
        url=url,
        width=1120,
        height=780,
        min_size=(760, 520),
        background_color="#0b0d12",
    )
    webview.start()


def demarrer_serveur_ui(fichier_initial="rewind_rapport.html", ouvrir=True, fenetre_native=True):
    _securiser_flux_console()
    cfg = charger_config()
    try:
        with VERROU_ECRITURE:
            bilan = rattraper_logs_vrchat(config=cfg)
            total_ajouts = sum(bilan.get("ajouts", {}).values())
            if total_ajouts > 0:
                print(
                    f"Rattrapage logs Desktop : {total_ajouts} nouvel(le)s entrée(s) "
                    f"({bilan['logs_scannes']} log(s) analysé(s))."
                )
    except Exception as err:
        print(f"Rattrapage logs ignoré ({err}).")

    generer_rewind(afficher_console=False)
    lancer_check_update_demarrage(config=cfg, asynchrone=True)
    serveur = ThreadingHTTPServer(("127.0.0.1", PORT), RewindHandler)
    url = f"http://127.0.0.1:{PORT}/{fichier_initial}"
    thread_serveur = threading.Thread(target=serveur.serve_forever, daemon=True)
    thread_serveur.start()

    try:
        if ouvrir and fenetre_native:
            try:
                print(f"Interface locale active sur {url} (fenêtre native)")
                _lancer_fenetre_native(url)
                return
            except Exception as err:
                print(f"Fenêtre native indisponible ({err}), repli vers le navigateur.")

        if ouvrir:
            webbrowser.open(url)
        print(f"Interface locale active sur {url} (Ctrl+C pour arrêter)")
        while thread_serveur.is_alive():
            thread_serveur.join(timeout=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        GESTIONNAIRE_VRC_2FA.tout_fermer()
        serveur.shutdown()
        thread_serveur.join(timeout=2)
        serveur.server_close()


if __name__ == "__main__":
    demarrer_serveur_ui()
