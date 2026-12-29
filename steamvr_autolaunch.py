import json
import os
import subprocess
import sys

from storage import DOSSIER_SCRIPT, sauvegarder_json

APP_KEY = "vrcrewind.tracker"
NOM_EXE_TRACKER = "VRCRewind_Tracker.exe"
NOM_MANIFEST = "vrcrewind.vrmanifest"


class ErreurSteamVR(Exception):
    def __init__(self, message, code="steamvr_error"):
        super().__init__(message)
        self.message = str(message)
        self.code = str(code)


def _norm_chemin(chemin):
    return os.path.normcase(os.path.normpath(os.path.abspath(str(chemin))))


def _lire_json_dict(chemin):
    if not chemin or not os.path.isfile(chemin):
        return {}
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _interroger_vrpathreg_show(vrpathreg_exe):
    if not vrpathreg_exe or not os.path.isfile(vrpathreg_exe):
        return {}
    try:
        res = subprocess.run(
            [vrpathreg_exe, "show"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=5,
        )
        if res.returncode != 0:
            return {}
        infos = {}
        for ligne in (res.stdout or "").splitlines():
            if "=" not in ligne:
                continue
            cle, val = ligne.split("=", 1)
            cle = cle.strip().lower()
            val = val.strip()
            if cle == "runtime path" and val:
                infos["runtime_path"] = val
            elif cle == "config path" and val:
                infos["config_path"] = val
        return infos
    except (OSError, subprocess.SubprocessError):
        return {}


def detecter_chemins_openvr(vrpathreg_exe=None, fichier_vrpath=None):
    runtime_path = None
    config_path = None

    chemin_vrpath = fichier_vrpath or os.path.expandvars(r"%LOCALAPPDATA%\openvr\openvrpaths.vrpath")
    vrpath_data = _lire_json_dict(chemin_vrpath)
    runtimes = vrpath_data.get("runtime")
    if isinstance(runtimes, list) and runtimes and str(runtimes[0]).strip():
        runtime_path = str(runtimes[0]).strip()
    configs = vrpath_data.get("config")
    if isinstance(configs, list) and configs and str(configs[0]).strip():
        config_path = str(configs[0]).strip()

    candidats_vrpathreg = []
    if vrpathreg_exe:
        candidats_vrpathreg.append(vrpathreg_exe)
    if runtime_path:
        candidats_vrpathreg.append(os.path.join(runtime_path, "bin", "win64", "vrpathreg.exe"))
        candidats_vrpathreg.append(os.path.join(runtime_path, "bin", "win32", "vrpathreg.exe"))
    if not fichier_vrpath:
        candidats_vrpathreg.append(r"C:\Program Files (x86)\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe")

    vrpathreg_trouve = next((c for c in candidats_vrpathreg if c and os.path.isfile(c)), None)

    if vrpathreg_trouve and (not config_path or not os.path.isdir(config_path)):
        infos_reg = _interroger_vrpathreg_show(vrpathreg_trouve)
        runtime_path = infos_reg.get("runtime_path") or runtime_path
        config_path = infos_reg.get("config_path") or config_path

    steamvr_detecte = bool(config_path and os.path.isdir(config_path))
    appconfig_path = os.path.join(config_path, "appconfig.json") if config_path else None
    vrappconfig_dir = os.path.join(config_path, "vrappconfig") if config_path else None

    return {
        "steamvr_detecte": steamvr_detecte,
        "runtime_path": runtime_path,
        "config_path": config_path,
        "vrpathreg_exe": vrpathreg_trouve,
        "appconfig_path": appconfig_path,
        "vrappconfig_dir": vrappconfig_dir,
    }


def generer_contenu_manifest(exe_path, manifest_path=None):
    if manifest_path:
        dossier_m = os.path.dirname(os.path.abspath(manifest_path))
        dossier_e = os.path.dirname(os.path.abspath(exe_path))
        binaire = os.path.basename(exe_path) if _norm_chemin(dossier_m) == _norm_chemin(dossier_e) else os.path.abspath(exe_path)
    else:
        binaire = os.path.basename(exe_path)

    return {
        "source": "builtin",
        "applications": [
            {
                "app_key": APP_KEY,
                "launch_type": "binary",
                "binary_path_windows": binaire,
                "is_dashboard_overlay": False,
                "strings": {
                    "en_us": {
                        "name": "VRCRewind Tracker",
                        "description": "Local VRChat session tracker for VRCRewind",
                    },
                    "fr_fr": {
                        "name": "VRCRewind Tracker",
                        "description": "Suivi local des sessions VRChat pour VRCRewind",
                    },
                },
            }
        ],
    }


def _est_manifest_vrcrewind(chemin_manifest):
    if not chemin_manifest:
        return False
    if os.path.basename(str(chemin_manifest)).lower() == NOM_MANIFEST.lower():
        return True
    if os.path.isfile(chemin_manifest):
        apps = _lire_json_dict(chemin_manifest).get("applications")
        if isinstance(apps, list):
            for app in apps:
                if isinstance(app, dict) and str(app.get("app_key") or "").strip().lower() == APP_KEY:
                    return True
    return False


def _extraire_exe_depuis_manifest(manifest_path):
    if not manifest_path or not os.path.isfile(manifest_path):
        return None
    apps = _lire_json_dict(manifest_path).get("applications")
    if not isinstance(apps, list):
        return None
    dossier_m = os.path.dirname(os.path.abspath(manifest_path))
    for app in apps:
        if not isinstance(app, dict) or str(app.get("app_key") or "").strip().lower() != APP_KEY:
            continue
        bin_win = str(app.get("binary_path_windows") or "").strip()
        if not bin_win:
            return None
        cible = bin_win if os.path.isabs(bin_win) else os.path.join(dossier_m, bin_win)
        cible_abs = os.path.abspath(cible)
        if os.path.isfile(cible_abs):
            return cible_abs
    return None


def _trouver_manifest_valide_enregistre(chemins_openvr):
    if not chemins_openvr or not chemins_openvr.get("steamvr_detecte"):
        return None, None
    appconfig_path = chemins_openvr.get("appconfig_path")
    paths = _lire_json_dict(appconfig_path).get("manifest_paths") if appconfig_path else None
    if not isinstance(paths, list):
        return None, None
    for p in paths:
        p_str = str(p).strip() if p is not None else ""
        if not p_str or not _est_manifest_vrcrewind(p_str):
            continue
        exe_trouve = _extraire_exe_depuis_manifest(p_str)
        if exe_trouve:
            return os.path.abspath(p_str), exe_trouve
    return None, None


def _resoudre_chemins_app(dossier_app=None, exe_path=None, chemins_openvr=None):
    if exe_path:
        exe_abs = os.path.abspath(exe_path)
        dossier_abs = os.path.abspath(dossier_app) if dossier_app else os.path.dirname(exe_abs)
        return dossier_abs, exe_abs, os.path.join(dossier_abs, NOM_MANIFEST)

    if dossier_app:
        dossier_abs = os.path.abspath(dossier_app)
        return dossier_abs, os.path.join(dossier_abs, NOM_EXE_TRACKER), os.path.join(dossier_abs, NOM_MANIFEST)

    dossier_abs = os.path.abspath(DOSSIER_SCRIPT)
    exe_abs = os.path.join(dossier_abs, NOM_EXE_TRACKER)
    manifest_abs = os.path.join(dossier_abs, NOM_MANIFEST)

    if not getattr(sys, "frozen", False) and not os.path.isfile(exe_abs):
        manifest_reg, exe_reg = _trouver_manifest_valide_enregistre(chemins_openvr)
        if manifest_reg and exe_reg:
            return os.path.dirname(manifest_reg), exe_reg, manifest_reg
        exe_dist = os.path.join(dossier_abs, "dist", NOM_EXE_TRACKER)
        if os.path.isfile(exe_dist):
            dossier_dist = os.path.dirname(exe_dist)
            return dossier_dist, exe_dist, os.path.join(dossier_dist, NOM_MANIFEST)

    return dossier_abs, exe_abs, manifest_abs


def _verifier_manifest_pointe_vers_exe(manifest_path, exe_path):
    if not os.path.isfile(manifest_path):
        return False
    apps = _lire_json_dict(manifest_path).get("applications")
    if not isinstance(apps, list):
        return False
    exe_norm = _norm_chemin(exe_path)
    dossier_m = os.path.dirname(os.path.abspath(manifest_path))
    for app in apps:
        if not isinstance(app, dict) or str(app.get("app_key") or "").strip().lower() != APP_KEY:
            continue
        bin_win = str(app.get("binary_path_windows") or "").strip()
        if not bin_win:
            return False
        cible = bin_win if os.path.isabs(bin_win) else os.path.join(dossier_m, bin_win)
        return _norm_chemin(cible) == exe_norm and os.path.isfile(cible)
    return False


def verifier_autolaunch(dossier_app=None, exe_path=None, vrpathreg_exe=None, fichier_vrpath=None):
    chemins = detecter_chemins_openvr(vrpathreg_exe=vrpathreg_exe, fichier_vrpath=fichier_vrpath)
    dossier_abs, exe_abs, manifest_abs = _resoudre_chemins_app(
        dossier_app=dossier_app, exe_path=exe_path, chemins_openvr=chemins
    )

    exe_existe = os.path.isfile(exe_abs)
    manifest_norm = _norm_chemin(manifest_abs)

    enregistre_actuel = False
    anciens_manifests = []
    if chemins["steamvr_detecte"] and chemins["appconfig_path"]:
        paths = _lire_json_dict(chemins["appconfig_path"]).get("manifest_paths")
        if isinstance(paths, list):
            for p in paths:
                p_str = str(p).strip() if p is not None else ""
                if not p_str:
                    continue
                if _norm_chemin(p_str) == manifest_norm:
                    enregistre_actuel = True
                elif _est_manifest_vrcrewind(p_str):
                    anciens_manifests.append(p_str)

    manifest_valide = _verifier_manifest_pointe_vers_exe(manifest_abs, exe_abs) if exe_existe else False

    autolaunch_actif = False
    vrappconfig_path = (
        os.path.join(chemins["vrappconfig_dir"], f"{APP_KEY}.vrappconfig")
        if chemins["vrappconfig_dir"]
        else None
    )
    if vrappconfig_path and os.path.isfile(vrappconfig_path):
        autolaunch_actif = bool(_lire_json_dict(vrappconfig_path).get("autolaunch", False))

    chemin_deplace = bool(anciens_manifests and not enregistre_actuel)
    enregistre = bool(enregistre_actuel and manifest_valide)
    actif = bool(chemins["steamvr_detecte"] and exe_existe and enregistre and autolaunch_actif)

    return {
        "steamvr_detecte": chemins["steamvr_detecte"],
        "vrpathreg_detecte": bool(chemins["vrpathreg_exe"]),
        "exe_existe": exe_existe,
        "exe_path": exe_abs,
        "manifest_path": manifest_abs,
        "config_path": chemins["config_path"],
        "enregistre": enregistre,
        "autolaunch_actif": autolaunch_actif,
        "chemin_deplace": chemin_deplace,
        "anciens_manifests": anciens_manifests,
        "actif": actif,
    }


def enregistrer_autolaunch(dossier_app=None, exe_path=None, vrpathreg_exe=None, fichier_vrpath=None):
    chemins = detecter_chemins_openvr(vrpathreg_exe=vrpathreg_exe, fichier_vrpath=fichier_vrpath)
    dossier_abs, exe_abs, manifest_abs = _resoudre_chemins_app(
        dossier_app=dossier_app, exe_path=exe_path, chemins_openvr=chemins
    )

    if not chemins["steamvr_detecte"] or not chemins["appconfig_path"]:
        raise ErreurSteamVR("SteamVR / OpenVR introuvable sur cet ordinateur.", code="steamvr_introuvable")
    if not os.path.isfile(exe_abs):
        raise ErreurSteamVR(f"{NOM_EXE_TRACKER} introuvable dans {dossier_abs}.", code="exe_introuvable")

    sauvegarder_json(manifest_abs, generer_contenu_manifest(exe_abs, manifest_path=manifest_abs))

    appcfg = _lire_json_dict(chemins["appconfig_path"])
    anciens_paths = appcfg.get("manifest_paths") if isinstance(appcfg.get("manifest_paths"), list) else []

    manifest_norm = _norm_chemin(manifest_abs)
    nouveaux_paths = []
    deja_ajoute = False
    for p in anciens_paths:
        p_str = str(p).strip() if p is not None else ""
        if not p_str:
            continue
        if _norm_chemin(p_str) == manifest_norm:
            if not deja_ajoute:
                nouveaux_paths.append(manifest_abs)
                deja_ajoute = True
            continue
        if _est_manifest_vrcrewind(p_str):
            # Retire les anciens manifestes OpenVR si le dossier portable a été déplacé.
            continue
        nouveaux_paths.append(p_str)

    if not deja_ajoute:
        nouveaux_paths.append(manifest_abs)
    appcfg["manifest_paths"] = nouveaux_paths
    sauvegarder_json(chemins["appconfig_path"], appcfg)

    vrappconfig_path = os.path.join(chemins["vrappconfig_dir"], f"{APP_KEY}.vrappconfig")
    vrapp = _lire_json_dict(vrappconfig_path)
    vrapp["autolaunch"] = True
    vrapp.setdefault("last_launch_time", "0")
    sauvegarder_json(vrappconfig_path, vrapp)

    return verifier_autolaunch(
        dossier_app=dossier_abs,
        exe_path=exe_abs,
        vrpathreg_exe=vrpathreg_exe,
        fichier_vrpath=fichier_vrpath,
    )


def desenregistrer_autolaunch(dossier_app=None, exe_path=None, vrpathreg_exe=None, fichier_vrpath=None):
    chemins = detecter_chemins_openvr(vrpathreg_exe=vrpathreg_exe, fichier_vrpath=fichier_vrpath)
    dossier_abs, exe_abs, manifest_abs = _resoudre_chemins_app(
        dossier_app=dossier_app, exe_path=exe_path, chemins_openvr=chemins
    )

    if not chemins["steamvr_detecte"] or not chemins["appconfig_path"]:
        raise ErreurSteamVR("SteamVR / OpenVR introuvable sur cet ordinateur.", code="steamvr_introuvable")

    if os.path.isfile(chemins["appconfig_path"]):
        appcfg = _lire_json_dict(chemins["appconfig_path"])
        if isinstance(appcfg.get("manifest_paths"), list):
            manifest_norm = _norm_chemin(manifest_abs)
            appcfg["manifest_paths"] = [
                str(p).strip()
                for p in appcfg["manifest_paths"]
                if p is not None
                and str(p).strip()
                and _norm_chemin(str(p).strip()) != manifest_norm
                and not _est_manifest_vrcrewind(str(p).strip())
            ]
            sauvegarder_json(chemins["appconfig_path"], appcfg)

    vrappconfig_path = os.path.join(chemins["vrappconfig_dir"], f"{APP_KEY}.vrappconfig")
    if os.path.isfile(vrappconfig_path):
        try:
            os.remove(vrappconfig_path)
        except OSError:
            sauvegarder_json(vrappconfig_path, {"autolaunch": False, "last_launch_time": "0"})

    if os.path.isfile(manifest_abs):
        try:
            os.remove(manifest_abs)
        except OSError:
            pass

    return verifier_autolaunch(
        dossier_app=dossier_abs,
        exe_path=exe_abs,
        vrpathreg_exe=vrpathreg_exe,
        fichier_vrpath=fichier_vrpath,
    )


if __name__ == "__main__":
    cmd = sys.argv[1].strip().lower() if len(sys.argv) > 1 else "status"
    try:
        if cmd == "register":
            resultat = enregistrer_autolaunch()
        elif cmd == "unregister":
            resultat = desenregistrer_autolaunch()
        else:
            resultat = verifier_autolaunch()
        print(json.dumps(resultat, indent=2, ensure_ascii=False))
    except ErreurSteamVR as err:
        print(json.dumps({"ok": False, "code": err.code, "error": err.message}, indent=2, ensure_ascii=False))
        raise SystemExit(1)
