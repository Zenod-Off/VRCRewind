import contextlib
import json
import os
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
FICHIER_VERROU = os.path.join(DOSSIER_SCRIPT, ".vrcrewind.lock")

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
