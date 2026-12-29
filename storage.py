import contextlib
import ctypes
from datetime import date
import json
import os
import re
import sys
import tempfile
import threading
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

if getattr(sys, "frozen", False):
    DOSSIER_SCRIPT = os.path.dirname(sys.executable)
    DOSSIER_RESSOURCES = getattr(sys, "_MEIPASS", DOSSIER_SCRIPT)
else:
    DOSSIER_SCRIPT = os.path.dirname(os.path.abspath(__file__))
    DOSSIER_RESSOURCES = DOSSIER_SCRIPT

FICHIER_CONFIG = os.path.join(DOSSIER_SCRIPT, "config.json")
FICHIER_LANGUES = os.path.join(DOSSIER_SCRIPT, "langues.json")
FICHIER_AVATARS = os.path.join(DOSSIER_SCRIPT, "historique_avatars.json")
FICHIER_MONDES = os.path.join(DOSSIER_SCRIPT, "historique_mondes.json")
FICHIER_JOUEURS = os.path.join(DOSSIER_SCRIPT, "historique_joueurs.json")
FICHIER_INTERACTIONS = os.path.join(DOSSIER_SCRIPT, "historique_interactions.json")
FICHIER_NOMS = os.path.join(DOSSIER_SCRIPT, "noms_avatars.json")
FICHIER_NOMS_MONDES = os.path.join(DOSSIER_SCRIPT, "noms_mondes.json")
FICHIER_NOMS_JOUEURS = os.path.join(DOSSIER_SCRIPT, "noms_joueurs.json")
FICHIER_NOMS_AMIS = os.path.join(DOSSIER_SCRIPT, "noms_amis.json")
FICHIER_HISTORIQUE_PSEUDOS = os.path.join(DOSSIER_SCRIPT, "historique_pseudos.json")
FICHIER_TAGS = os.path.join(DOSSIER_SCRIPT, "tags_avatars.json")
FICHIER_RATTRAPAGE = os.path.join(DOSSIER_SCRIPT, "historique_rattrapage.json")
FICHIER_RAPPORT_TXT = os.path.join(DOSSIER_SCRIPT, "rewind_rapport.txt")
FICHIER_RAPPORT_HTML = os.path.join(DOSSIER_SCRIPT, "rewind_rapport.html")
FICHIER_REWIND_INTERACTIF = os.path.join(DOSSIER_SCRIPT, "rewind_interactif.html")
FICHIER_REWIND_VIEWER = os.path.join(DOSSIER_SCRIPT, "rewind_viewer.html")
DOSSIER_EXPORTS = os.path.join(DOSSIER_SCRIPT, "exports")
FICHIER_VERROU = os.path.join(DOSSIER_SCRIPT, ".vrcrewind.lock")

REWIND_FENETRE_ACTIVE_DEFAUT = True
REWIND_FENETRE_DEBUT_DEFAUT = "12-26"
REWIND_FENETRE_FIN_DEFAUT = "01-02"
REWIND_FORCE_UNLOCK_DEFAUT = False
_RE_MM_DD = re.compile(r"^(\d{1,2})-(\d{1,2})$")

_DELAIS_RETRY_WINDOWS = (0.02, 0.04, 0.08, 0.12, 0.2, 0.3)
_VERROU_THREAD = threading.RLock()
_ETAT_LOCAL_VERROU = threading.local()


def _remplacer_atomiquement(chemin_tmp, chemin_cible):
    derniere_err = None
    for delai in (0.0, *_DELAIS_RETRY_WINDOWS):
        if delai > 0.0:
            time.sleep(delai)
        try:
            os.replace(chemin_tmp, chemin_cible)
            return
        except PermissionError as err:
            derniere_err = err
    raise derniere_err


def ecrire_texte_atomique(chemin, contenu):
    chemin_abs = os.path.abspath(chemin)
    dossier = os.path.dirname(chemin_abs) or "."
    os.makedirs(dossier, exist_ok=True)
    prefixe = f".{os.path.basename(chemin_abs)}."
    chemin_tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dossier,
            prefix=prefixe,
            suffix=".tmp",
            delete=False,
        ) as f:
            chemin_tmp = f.name
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
        _remplacer_atomiquement(chemin_tmp, chemin_abs)
        chemin_tmp = None
    finally:
        if chemin_tmp and os.path.exists(chemin_tmp):
            try:
                os.remove(chemin_tmp)
            except OSError:
                pass


def ecrire_octets_atomique(chemin, contenu_octets):
    chemin_abs = os.path.abspath(chemin)
    dossier = os.path.dirname(chemin_abs) or "."
    os.makedirs(dossier, exist_ok=True)
    prefixe = f".{os.path.basename(chemin_abs)}."
    chemin_tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=dossier,
            prefix=prefixe,
            suffix=".tmp",
            delete=False,
        ) as f:
            chemin_tmp = f.name
            f.write(contenu_octets)
            f.flush()
            os.fsync(f.fileno())
        _remplacer_atomiquement(chemin_tmp, chemin_abs)
        chemin_tmp = None
    finally:
        if chemin_tmp and os.path.exists(chemin_tmp):
            try:
                os.remove(chemin_tmp)
            except OSError:
                pass


def charger_json(chemin, valeur_par_defaut):
    for delai in (0.0, *_DELAIS_RETRY_WINDOWS[:4]):
        if delai > 0.0:
            time.sleep(delai)
        try:
            with open(chemin, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return valeur_par_defaut
        except json.JSONDecodeError:
            return valeur_par_defaut
        except PermissionError:
            continue
    with open(chemin, "r", encoding="utf-8") as f:
        return json.load(f)


def sauvegarder_json(chemin, donnees):
    contenu = json.dumps(donnees, indent=2, ensure_ascii=False)
    ecrire_texte_atomique(chemin, contenu)


@contextlib.contextmanager
def verrou_donnees(chemin_verrou=None, timeout=10.0):
    """Verrou réentrant (thread + inter-processus via msvcrt/flock) autour des accès JSON partagés."""
    cible = os.path.abspath(chemin_verrou or FICHIER_VERROU)
    profondeurs = getattr(_ETAT_LOCAL_VERROU, "profondeurs", None)
    if profondeurs is None:
        profondeurs = {}
        _ETAT_LOCAL_VERROU.profondeurs = profondeurs

    with _VERROU_THREAD:
        niveau = profondeurs.get(cible, 0)
        if niveau > 0:
            profondeurs[cible] = niveau + 1
            try:
                yield
            finally:
                profondeurs[cible] = niveau
            return

        os.makedirs(os.path.dirname(cible) or ".", exist_ok=True)
        fh = open(cible, "a+b")
        verrouille = False
        try:
            # Windows msvcrt.locking exige au moins 1 octet présent à l'offset 0.
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"\x00")
                fh.flush()

            echeance = time.monotonic() + max(0.1, float(timeout))
            while True:
                fh.seek(0)
                try:
                    if os.name == "nt":
                        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    verrouille = True
                    break
                except OSError:
                    if time.monotonic() >= echeance:
                        raise TimeoutError(f"Verrou de données occupé : {cible}") from None
                    time.sleep(0.025)

            profondeurs[cible] = 1
            try:
                yield
            finally:
                profondeurs.pop(cible, None)
        finally:
            if verrouille:
                try:
                    fh.seek(0)
                    if os.name == "nt":
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            fh.close()


def _dossier_telechargements_windows():
    if os.name != "nt":
        return None

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    guid_downloads = _GUID(
        0x374DE290,
        0x123F,
        0x4565,
        (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B),
    )
    ptr = ctypes.c_void_p()
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        hr = shell32.SHGetKnownFolderPath(ctypes.byref(guid_downloads), 0, None, ctypes.byref(ptr))
        if hr == 0 and ptr.value:
            chemin = ctypes.wstring_at(ptr.value).strip()
            if chemin:
                return os.path.abspath(chemin)
    except (OSError, AttributeError, ValueError):
        return None
    finally:
        if ptr.value:
            try:
                ctypes.windll.ole32.CoTaskMemFree(ptr)
            except (OSError, AttributeError):
                pass
    return None


def obtenir_dossier_telechargements():
    candidats = []
    win_dl = _dossier_telechargements_windows()
    if win_dl:
        candidats.append(win_dl)
    home = os.path.expanduser("~")
    if home and home != "~":
        candidats.append(os.path.join(home, "Downloads"))
    for candidat in candidats:
        chemin_abs = os.path.abspath(candidat)
        if os.path.isdir(chemin_abs):
            return chemin_abs
    return None


def obtenir_dossier_exports_png():
    telechargements = obtenir_dossier_telechargements()
    if telechargements:
        return telechargements
    return os.path.abspath(DOSSIER_EXPORTS)


def normaliser_mm_dd(valeur, defaut):
    texte = str(valeur or "").strip()
    m = _RE_MM_DD.match(texte)
    if not m:
        return defaut
    mois, jour = int(m.group(1)), int(m.group(2))
    try:
        date(2024, mois, jour)
    except ValueError:
        return defaut
    return f"{mois:02d}-{jour:02d}"


def _date_calendrier(annee, mois, jour):
    try:
        return date(annee, mois, jour)
    except ValueError:
        return date(annee, 2, 28)


def normaliser_config_rewind(cfg):
    brut = cfg if isinstance(cfg, dict) else {}
    rw_brut = brut.get("rewind_interactif")
    rw_cfg = rw_brut if isinstance(rw_brut, dict) else {}

    force_unlock = bool(brut.get("rewind_force_unlock", REWIND_FORCE_UNLOCK_DEFAUT))
    fenetre_active = bool(rw_cfg.get("fenetre_active", REWIND_FENETRE_ACTIVE_DEFAUT))
    fenetre_debut = normaliser_mm_dd(rw_cfg.get("fenetre_debut"), REWIND_FENETRE_DEBUT_DEFAUT)
    fenetre_fin = normaliser_mm_dd(rw_cfg.get("fenetre_fin"), REWIND_FENETRE_FIN_DEFAUT)
    date_cible = str(rw_cfg.get("date_declenchement", "2026-12-31")).strip() or "2026-12-31"

    return force_unlock, {
        "date_declenchement": date_cible,
        "debloquer_manuellement": force_unlock,
        "fenetre_active": fenetre_active,
        "fenetre_debut": fenetre_debut,
        "fenetre_fin": fenetre_fin,
    }


def evaluer_fenetre_rewind(config, date_ref=None):
    force_unlock, rw_cfg = normaliser_config_rewind(config)
    aujourd_hui = date_ref if isinstance(date_ref, date) else date.today()
    fenetre_active = rw_cfg["fenetre_active"]
    debut_str = rw_cfg["fenetre_debut"]
    fin_str = rw_cfg["fenetre_fin"]

    m1, d1 = (int(p) for p in debut_str.split("-"))
    m2, d2 = (int(p) for p in fin_str.split("-"))
    annee = aujourd_hui.year

    fenetre_courante = None
    if (m1, d1) <= (m2, d2):
        cur_debut = _date_calendrier(annee, m1, d1)
        cur_fin = _date_calendrier(annee, m2, d2)
        if cur_debut <= aujourd_hui <= cur_fin:
            dans_fenetre = True
            fenetre_courante = (cur_debut, cur_fin)
            prochaine = (_date_calendrier(annee + 1, m1, d1), _date_calendrier(annee + 1, m2, d2))
        elif aujourd_hui < cur_debut:
            dans_fenetre = False
            prochaine = (cur_debut, cur_fin)
        else:
            dans_fenetre = False
            prochaine = (_date_calendrier(annee + 1, m1, d1), _date_calendrier(annee + 1, m2, d2))
    else:
        prev_debut = _date_calendrier(annee - 1, m1, d1)
        prev_fin = _date_calendrier(annee, m2, d2)
        cur_debut = _date_calendrier(annee, m1, d1)
        cur_fin = _date_calendrier(annee + 1, m2, d2)
        if prev_debut <= aujourd_hui <= prev_fin:
            dans_fenetre = True
            fenetre_courante = (prev_debut, prev_fin)
            prochaine = (cur_debut, cur_fin)
        elif cur_debut <= aujourd_hui <= cur_fin:
            dans_fenetre = True
            fenetre_courante = (cur_debut, cur_fin)
            prochaine = (_date_calendrier(annee + 1, m1, d1), _date_calendrier(annee + 2, m2, d2))
        else:
            dans_fenetre = False
            prochaine = (cur_debut, cur_fin)

    if force_unlock:
        actif = True
        raison = "force_unlock"
    elif not fenetre_active:
        actif = True
        raison = "fenetre_desactivee"
    elif dans_fenetre:
        actif = True
        raison = "dans_fenetre"
    else:
        actif = False
        raison = "hors_fenetre"

    return {
        "actif": actif,
        "verrouille": not actif,
        "force_unlock": force_unlock,
        "fenetre_active": fenetre_active,
        "dans_fenetre": dans_fenetre,
        "raison": raison,
        "date_reference": aujourd_hui.isoformat(),
        "fenetre_debut": debut_str,
        "fenetre_fin": fin_str,
        "fenetre_courante": (
            {"debut": fenetre_courante[0].isoformat(), "fin": fenetre_courante[1].isoformat()}
            if fenetre_courante
            else None
        ),
        "prochaine_fenetre": (
            {"debut": prochaine[0].isoformat(), "fin": prochaine[1].isoformat()}
            if fenetre_active
            else None
        ),
    }
