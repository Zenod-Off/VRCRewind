import os
import sys
import glob
import re
import time
import json
import subprocess

if getattr(sys, "frozen", False):
    DOSSIER_SCRIPT = os.path.dirname(sys.executable)
else:
    DOSSIER_SCRIPT = os.path.dirname(os.path.abspath(__file__))

FICHIER_CONFIG = os.path.join(DOSSIER_SCRIPT, "config.json")
FICHIER_AVATARS = os.path.join(DOSSIER_SCRIPT, "historique_avatars.json")
FICHIER_MONDES = os.path.join(DOSSIER_SCRIPT, "historique_mondes.json")
FICHIER_JOUEURS = os.path.join(DOSSIER_SCRIPT, "historique_joueurs.json")
FICHIER_NOMS = os.path.join(DOSSIER_SCRIPT, "noms_avatars.json")
FICHIER_HISTORIQUE_PSEUDOS = os.path.join(DOSSIER_SCRIPT, "historique_pseudos.json")
FICHIER_INTERACTIONS = os.path.join(DOSSIER_SCRIPT, "historique_interactions.json")
FICHIER_RATTRAPAGE = os.path.join(DOSSIER_SCRIPT, "historique_rattrapage.json")

CONFIG_DEFAUT = {
    "intervalle_scan_sec": 1.0,
    "suivre_processus_vrchat": True,
    "modules": {
        "avatars": True,
        "mondes": True,
        "joueurs": True,
        "interactions": True
    }
}

INTERVALLE_VEILLE_VRC_SEC = 5.0

MOTIF_DATE = re.compile(r"^(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})")
MOTIF_LOADING_AVTR = re.compile(r"Loading Avatar Data:(avtr_[a-zA-Z0-9-]+)")
MOTIF_SAVING_AVTR = re.compile(r"Saving Avatar Data:(avtr_[a-zA-Z0-9-]+)")
MOTIF_SWITCH_AVTR = re.compile(r"\[Behaviour\] Switching (.+?) to avatar (.+)$")
MOTIF_ENTERING_ROOM = re.compile(r"\[Behaviour\] Entering Room: (.+)$")
MOTIF_JOINING_WRLD = re.compile(r"\[Behaviour\] Joining (wrld_[a-zA-Z0-9-]+):")
MOTIF_PLAYER_JOIN = re.compile(r"\[Behaviour\] OnPlayerJoined (.+?) \((usr_[a-zA-Z0-9-]+)\)")
MOTIF_PLAYER_LEFT = re.compile(r"\[Behaviour\] OnPlayerLeft (.+?) \((usr_[a-zA-Z0-9-]+)\)")
MOTIF_LOCAL_USER = re.compile(r"(?:Preforming|Performing) post login checks for (.+?) \((usr_[a-zA-Z0-9-]+)\)")
MOTIF_LOCAL_PLAYER_API = re.compile(r'\[Behaviour\] Initialized PlayerAPI "(.+?)" is local')
MOTIFS_MODERATION = [
    ("mute", re.compile(r"\[ModerationManager\]\s+(.+?)\s+is now Muted$")),
    ("unmute", re.compile(r"\[ModerationManager\]\s+(.+?)\s+is no longer Muted$")),
    ("block", re.compile(r"\[ModerationManager\]\s+(.+?)\s+is now Blocked$")),
    ("unblock", re.compile(r"\[ModerationManager\]\s+(.+?)\s+is no longer Blocked$")),
    ("unshow_avatar", re.compile(r"\[ModerationManager\]\s+Blocked avatar\s+(.+)$")),
    ("show_avatar", re.compile(r"\[ModerationManager\]\s+Unblocked avatar\s+(.+)$")),
    ("votekick", re.compile(r"\[ModerationManager\]\s+A vote to kick\s+(.+?)\s+has been requested$")),
]


def parser_interaction_ligne(ts, ligne):
    ligne_propre = str(ligne or "").strip()
    for action, regex in MOTIFS_MODERATION:
        m = regex.search(ligne_propre)
        if m:
            return {
                "timestamp": ts,
                "action": action,
                "target": m.group(1).strip(),
            }
    return None


def trouver_dernier_log():
    dossier_vrc = os.path.expandvars(r"%USERPROFILE%\AppData\LocalLow\VRChat\VRChat")
    fichiers = glob.glob(os.path.join(dossier_vrc, "output_log_*.txt"))
    if not fichiers:
        return None
    return max(fichiers, key=os.path.getmtime)


def vrchat_est_lance():
    try:
        resultat = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq VRChat.exe", "/NH"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=5,
        )
        return "vrchat.exe" in (resultat.stdout or "").lower()
    except Exception:
        return True


def charger_json(chemin, defaut):
    if os.path.exists(chemin):
        with open(chemin, "r", encoding="utf-8") as f:
            return json.load(f)
    return defaut


def sauvegarder_json(chemin, donnees):
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(donnees, f, indent=2, ensure_ascii=False)


def charger_config():
    cfg = charger_json(FICHIER_CONFIG, {})
    if not isinstance(cfg, dict):
        cfg = {}

    intervalle = cfg.get("intervalle_scan_sec", CONFIG_DEFAUT["intervalle_scan_sec"])
    if not isinstance(intervalle, (int, float)) or intervalle <= 0:
        intervalle = CONFIG_DEFAUT["intervalle_scan_sec"]

    suivre_vrc = bool(cfg.get("suivre_processus_vrchat", CONFIG_DEFAUT["suivre_processus_vrchat"]))

    modules_cfg = cfg.get("modules", {})
    if not isinstance(modules_cfg, dict):
        modules_cfg = {}

    config_finale = {
        **cfg,
        "intervalle_scan_sec": float(intervalle),
        "suivre_processus_vrchat": suivre_vrc,
        "modules": {
            "avatars": bool(modules_cfg.get("avatars", True)),
            "mondes": bool(modules_cfg.get("mondes", True)),
            "joueurs": bool(modules_cfg.get("joueurs", True)),
            "interactions": bool(modules_cfg.get("interactions", True)),
        }
    }

    if cfg != config_finale:
        sauvegarder_json(FICHIER_CONFIG, config_finale)

    return config_finale


def extraire_date(ligne):
    match = MOTIF_DATE.search(ligne)
    return match.group(1) if match else "Inconnu"


def est_nom_manquant_ou_placeholder(nom_actuel):
    texte = str(nom_actuel or "").strip()
    if not texte:
        return True
    if texte.startswith("Avatar inconnu #") or texte.startswith("Unknown Avatar #"):
        return True
    return False


def enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage):
    usr_id = str(usr_id or "").strip()
    pseudo = str(pseudo or "").strip()
    if not usr_id or not pseudo:
        return False, None

    entree = hist_pseudos.get(usr_id)
    if not isinstance(entree, dict):
        hist_pseudos[usr_id] = {
            "pseudo_actuel": pseudo,
            "anciens_pseudos": [],
            "historique": [
                {
                    "pseudo": pseudo,
                    "premiere_vue": horodatage,
                    "derniere_vue": horodatage,
                }
            ],
        }
        return True, None

    pseudo_precedent = str(entree.get("pseudo_actuel") or "").strip()
    historique = entree.get("historique")
    if not isinstance(historique, list):
        historique = []
        entree["historique"] = historique

    if not pseudo_precedent:
        entree["pseudo_actuel"] = pseudo
        entree.setdefault("anciens_pseudos", [])
        historique.append({
            "pseudo": pseudo,
            "premiere_vue": horodatage,
            "derniere_vue": horodatage,
        })
        return True, None

    if pseudo == pseudo_precedent:
        if historique and historique[-1].get("pseudo") == pseudo:
            if horodatage and horodatage != "Inconnu" and historique[-1].get("derniere_vue") != horodatage:
                historique[-1]["derniere_vue"] = horodatage
                return True, None
        return False, None

    anciens = entree.get("anciens_pseudos")
    if not isinstance(anciens, list):
        anciens = []
    if pseudo_precedent not in anciens:
        anciens.append(pseudo_precedent)
    anciens = [p for p in anciens if p != pseudo]

    entree["pseudo_actuel"] = pseudo
    entree["anciens_pseudos"] = anciens
    historique.append({
        "pseudo": pseudo,
        "premiere_vue": horodatage,
        "derniere_vue": horodatage,
    })
    return True, pseudo_precedent


def initialiser_historique_pseudos(hist_pseudos, hist_joueurs):
    derniere_vue_initiale = {}
    for usr_id, entree in hist_pseudos.items():
        if isinstance(entree, dict) and entree.get("historique"):
            derniere = str(entree["historique"][-1].get("derniere_vue") or "")
            if derniere and derniere != "Inconnu":
                derniere_vue_initiale[usr_id] = derniere

    modifie = False
    for ev in hist_joueurs:
        if not isinstance(ev, dict):
            continue
        usr_id = ev.get("user_id")
        pseudo = ev.get("username")
        ts = ev.get("timestamp") or "Inconnu"
        derniere = derniere_vue_initiale.get(usr_id)
        if derniere and ts != "Inconnu" and ts <= derniere:
            continue
        a_change, _ = enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, ts)
        if a_change:
            modifie = True
    return modifie


class SuiviAvatarLocal:
    """Suit l'identité locale (usr_id + pseudo) et associe chaque avtr_id à son vrai nom."""

    def __init__(self):
        self.mon_pseudo = None
        self.mon_user_id = None
        self.dernier_player_join = None
        self.nom_actif = None
        self.id_actif = None
        self.nom_en_attente = None
        self.ts_switch_en_attente = None
        self.nom_precedent = None
        self.ts_switch_precedent = None
        self.attente_save_sortant = False

    def est_utilisateur_local_verifie(self):
        return bool(self.mon_user_id and self.mon_pseudo)

    def mettre_a_jour_identite_ligne(self, ligne):
        match_moi = MOTIF_LOCAL_USER.search(ligne)
        if match_moi:
            self.mon_pseudo = match_moi.group(1).strip()
            self.mon_user_id = match_moi.group(2)
            return True

        match_api = MOTIF_LOCAL_PLAYER_API.search(ligne)
        if match_api:
            pseudo_local = match_api.group(1).strip()
            if not self.mon_user_id and self.dernier_player_join and self.dernier_player_join[0] == pseudo_local:
                self.mon_pseudo, self.mon_user_id = self.dernier_player_join
            elif self.mon_user_id and pseudo_local:
                self.mon_pseudo = pseudo_local
            return True

        return False

    def enregistrer_join_joueur(self, pseudo, usr_id):
        self.dernier_player_join = (pseudo, usr_id)
        if self.mon_user_id and usr_id == self.mon_user_id:
            self.mon_pseudo = pseudo
            return True
        return False

    def est_switch_local(self, pseudo_switch, joueurs_presents=None):
        if not self.est_utilisateur_local_verifie():
            return False
        if pseudo_switch != self.mon_pseudo:
            return False
        if joueurs_presents:
            for usr_id_autre, pseudo_autre in joueurs_presents.items():
                if usr_id_autre != self.mon_user_id and pseudo_autre == pseudo_switch:
                    return False
        return True

    def traiter_switch(self, pseudo_switch, nom_switch, horodatage, joueurs_presents=None):
        if not self.est_switch_local(pseudo_switch, joueurs_presents):
            return False

        if self.nom_en_attente and self.nom_en_attente != nom_switch:
            self.nom_precedent = self.nom_en_attente
            self.ts_switch_precedent = self.ts_switch_en_attente
        elif self.nom_actif and self.nom_actif != nom_switch:
            self.nom_precedent = self.nom_actif
            self.ts_switch_precedent = None

        self.attente_save_sortant = bool(self.id_actif or self.nom_precedent) and (
            nom_switch != self.nom_actif or self.nom_en_attente is not None
        )
        self.nom_en_attente = nom_switch
        self.ts_switch_en_attente = horodatage
        return True

    def traiter_loading(self, avtr_id, horodatage, noms_avatars=None):
        nom_cible = None
        if self.nom_en_attente:
            nom_cible = self.nom_en_attente
            self.nom_actif = nom_cible
            self.nom_en_attente = None
            self.ts_switch_en_attente = None
        elif noms_avatars and not est_nom_manquant_ou_placeholder(noms_avatars.get(avtr_id)):
            self.nom_actif = str(noms_avatars[avtr_id]).strip()

        self.id_actif = avtr_id
        self.nom_precedent = None
        self.ts_switch_precedent = None
        self.attente_save_sortant = False
        return nom_cible, horodatage

    def traiter_saving(self, avtr_id, horodatage, dernier_ts_hist=None):
        if self.attente_save_sortant:
            # Sauvegarde de l'avatar sortant juste après Switching :
            # ne jamais lui attribuer nom_en_attente (qui appartient à l'avatar entrant).
            nom_cible = self.nom_precedent
            ts_evt = horodatage
            if self.ts_switch_precedent and self.ts_switch_precedent != "Inconnu":
                if not dernier_ts_hist or dernier_ts_hist == "Inconnu" or self.ts_switch_precedent >= dernier_ts_hist:
                    ts_evt = self.ts_switch_precedent
            self.id_actif = avtr_id
            self.nom_precedent = None
            self.ts_switch_precedent = None
            self.attente_save_sortant = False
            return nom_cible, ts_evt

        # Sauvegarde périodique de l'avatar actif (couvre aussi le retour sur un avatar en cache sans Loading).
        nom_cible = None
        ts_evt = horodatage
        if self.nom_en_attente:
            nom_cible = self.nom_en_attente
            if self.ts_switch_en_attente and self.ts_switch_en_attente != "Inconnu":
                if not dernier_ts_hist or dernier_ts_hist == "Inconnu" or self.ts_switch_en_attente >= dernier_ts_hist:
                    ts_evt = self.ts_switch_en_attente
            self.nom_actif = nom_cible
            self.nom_en_attente = None
            self.ts_switch_en_attente = None

        self.id_actif = avtr_id
        return nom_cible, ts_evt


def attendre_vrchat():
    annonce_faite = False
    while True:
        if vrchat_est_lance():
            if annonce_faite:
                print("\nVRChat.exe détecté -> reprise de la surveillance.")
            return
        if not annonce_faite:
            print("En attente de VRChat.exe (veille légère)...")
            annonce_faite = True
        time.sleep(INTERVALLE_VEILLE_VRC_SEC)


def surveiller_log(config):
    intervalle = config["intervalle_scan_sec"]
    suivre_vrc = config["suivre_processus_vrchat"]
    mods = config["modules"]

    hist_avatars = charger_json(FICHIER_AVATARS, [])
    hist_mondes = charger_json(FICHIER_MONDES, [])
    hist_joueurs = charger_json(FICHIER_JOUEURS, [])
    hist_interactions = charger_json(FICHIER_INTERACTIONS, [])
    if not isinstance(hist_interactions, list):
        hist_interactions = []
    noms_avatars = charger_json(FICHIER_NOMS, {})
    if not isinstance(noms_avatars, dict):
        noms_avatars = {}
    hist_pseudos = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})
    if not isinstance(hist_pseudos, dict):
        hist_pseudos = {}
    if mods["joueurs"] and initialiser_historique_pseudos(hist_pseudos, hist_joueurs):
        sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, hist_pseudos)

    dernier_avtr = hist_avatars[-1]["avatar_id"] if hist_avatars else None
    suivi_avatar = SuiviAvatarLocal()
    nom_monde_en_attente = None
    joueurs_presents = {}

    def appliquer_evenement_avatar(avtr_id, nom_cible, horodatage_evt):
        nonlocal dernier_avtr
        if nom_cible and est_nom_manquant_ou_placeholder(noms_avatars.get(avtr_id)):
            noms_avatars[avtr_id] = nom_cible
            sauvegarder_json(FICHIER_NOMS, noms_avatars)

        if avtr_id != dernier_avtr:
            hist_avatars.append({"timestamp": horodatage_evt, "avatar_id": avtr_id})
            sauvegarder_json(FICHIER_AVATARS, hist_avatars)
            dernier_avtr = avtr_id
            nom_affiche = noms_avatars.get(avtr_id) or avtr_id
            print(f"[AVATAR] {horodatage_evt} -> {nom_affiche} ({avtr_id})")

    log_actuel = trouver_dernier_log()
    if not log_actuel:
        print("Aucun log VRChat trouvé.")
        time.sleep(intervalle)
        return

    print(f"Surveillance en continu de : {os.path.basename(log_actuel)}")
    print("Appuie sur Ctrl+C pour arrêter proprement.\n")

    compteur_verif_proc = 0

    with open(log_actuel, "r", encoding="utf-8", errors="ignore") as f:
        for ligne_init in f:
            if suivi_avatar.mettre_a_jour_identite_ligne(ligne_init):
                continue
            match_join_init = MOTIF_PLAYER_JOIN.search(ligne_init)
            if match_join_init:
                suivi_avatar.enregistrer_join_joueur(
                    match_join_init.group(1).strip(),
                    match_join_init.group(2),
                )
                continue
            if mods["avatars"]:
                match_switch_init = MOTIF_SWITCH_AVTR.search(ligne_init)
                if match_switch_init:
                    suivi_avatar.traiter_switch(
                        match_switch_init.group(1).strip(),
                        match_switch_init.group(2).strip(),
                        extraire_date(ligne_init),
                    )
                    continue
                match_load_init = MOTIF_LOADING_AVTR.search(ligne_init)
                if match_load_init:
                    suivi_avatar.traiter_loading(
                        match_load_init.group(1),
                        extraire_date(ligne_init),
                        noms_avatars,
                    )
                    continue
                match_save_init = MOTIF_SAVING_AVTR.search(ligne_init)
                if match_save_init:
                    suivi_avatar.traiter_saving(
                        match_save_init.group(1),
                        extraire_date(ligne_init),
                    )

        f.seek(0, os.SEEK_END)

        while True:
            ligne = f.readline()
            if not ligne:
                nouveau_log = trouver_dernier_log()
                if nouveau_log and nouveau_log != log_actuel:
                    print(f"\nNouveau log détecté : {os.path.basename(nouveau_log)}")
                    break

                compteur_verif_proc += 1
                if suivre_vrc and (compteur_verif_proc * intervalle) >= INTERVALLE_VEILLE_VRC_SEC:
                    compteur_verif_proc = 0
                    if not vrchat_est_lance():
                        print("\nVRChat.exe fermé -> passage en veille.")
                        break

                time.sleep(intervalle)
                continue

            if suivi_avatar.mettre_a_jour_identite_ligne(ligne):
                continue

            if mods["avatars"]:
                match_switch = MOTIF_SWITCH_AVTR.search(ligne)
                if match_switch:
                    suivi_avatar.traiter_switch(
                        match_switch.group(1).strip(),
                        match_switch.group(2).strip(),
                        extraire_date(ligne),
                        joueurs_presents=joueurs_presents,
                    )
                    continue

                match_load = MOTIF_LOADING_AVTR.search(ligne)
                if match_load:
                    avtr_id = match_load.group(1)
                    horodatage = extraire_date(ligne)
                    nom_cible, horodatage_evt = suivi_avatar.traiter_loading(avtr_id, horodatage, noms_avatars)
                    appliquer_evenement_avatar(avtr_id, nom_cible, horodatage_evt)
                    continue

                match_avtr = MOTIF_SAVING_AVTR.search(ligne)
                if match_avtr:
                    avtr_id = match_avtr.group(1)
                    horodatage = extraire_date(ligne)
                    dernier_ts_hist = hist_avatars[-1]["timestamp"] if hist_avatars else None
                    nom_cible, horodatage_evt = suivi_avatar.traiter_saving(avtr_id, horodatage, dernier_ts_hist)
                    appliquer_evenement_avatar(avtr_id, nom_cible, horodatage_evt)
                    continue

            if mods["mondes"]:
                match_room = MOTIF_ENTERING_ROOM.search(ligne)
                if match_room:
                    nom_monde_en_attente = match_room.group(1).strip()
                    continue

                match_wrld = MOTIF_JOINING_WRLD.search(ligne)
                if match_wrld:
                    wrld_id = match_wrld.group(1)
                    horodatage = extraire_date(ligne)

                    if mods["joueurs"] and joueurs_presents:
                        for usr_id_actif, pseudo_actif in list(joueurs_presents.items()):
                            hist_joueurs.append({
                                "timestamp": horodatage,
                                "action": "leave",
                                "user_id": usr_id_actif,
                                "username": pseudo_actif,
                                "raison": "world_change"
                            })
                        joueurs_presents.clear()
                        sauvegarder_json(FICHIER_JOUEURS, hist_joueurs)

                    nom_monde = nom_monde_en_attente or "Monde inconnu"
                    hist_mondes.append({
                        "timestamp": horodatage,
                        "world_id": wrld_id,
                        "world_name": nom_monde
                    })
                    sauvegarder_json(FICHIER_MONDES, hist_mondes)
                    nom_monde_en_attente = None
                    print(f"[MONDE]  {horodatage} -> {nom_monde} ({wrld_id})")
                    continue

            match_join = MOTIF_PLAYER_JOIN.search(ligne)
            if match_join:
                pseudo, usr_id = match_join.group(1).strip(), match_join.group(2)
                est_local = suivi_avatar.enregistrer_join_joueur(pseudo, usr_id)
                if mods["joueurs"] and not est_local and usr_id != suivi_avatar.mon_user_id:
                    horodatage = extraire_date(ligne)
                    joueurs_presents[usr_id] = pseudo
                    hist_joueurs.append({
                        "timestamp": horodatage,
                        "action": "join",
                        "user_id": usr_id,
                        "username": pseudo
                    })
                    sauvegarder_json(FICHIER_JOUEURS, hist_joueurs)
                    modifie_pseudo, ancien_pseudo = enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage)
                    if modifie_pseudo:
                        sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, hist_pseudos)
                    if ancien_pseudo:
                        print(f"[RENAME] {horodatage} -> {ancien_pseudo} -> {pseudo} ({usr_id})")
                    print(f"[JOIN]   {horodatage} -> {pseudo} ({usr_id})")
                continue

            if mods["joueurs"]:
                match_left = MOTIF_PLAYER_LEFT.search(ligne)
                if match_left:
                    pseudo, usr_id = match_left.group(1).strip(), match_left.group(2)
                    if usr_id != suivi_avatar.mon_user_id:
                        horodatage = extraire_date(ligne)
                        joueurs_presents.pop(usr_id, None)
                        hist_joueurs.append({
                            "timestamp": horodatage,
                            "action": "leave",
                            "user_id": usr_id,
                            "username": pseudo
                        })
                        sauvegarder_json(FICHIER_JOUEURS, hist_joueurs)
                        modifie_pseudo, ancien_pseudo = enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage)
                        if modifie_pseudo:
                            sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, hist_pseudos)
                        if ancien_pseudo:
                            print(f"[RENAME] {horodatage} -> {ancien_pseudo} -> {pseudo} ({usr_id})")
                        print(f"[LEAVE]  {horodatage} -> {pseudo} ({usr_id})")
                    continue

            if mods["interactions"] and "[ModerationManager]" in ligne:
                horodatage = extraire_date(ligne)
                evenement_inter = parser_interaction_ligne(horodatage, ligne)
                if evenement_inter:
                    hist_interactions.append(evenement_inter)
                    sauvegarder_json(FICHIER_INTERACTIONS, hist_interactions)
                    print(f"[INTER]  {horodatage} -> {evenement_inter['action']} : {evenement_inter['target']}")


def rattraper_logs_vrchat(config=None, dossier_logs=None):
    """Passe rapide de rattrapage des logs VRChat (sessions Desktop sans tracker actif)."""
    cfg = config if isinstance(config, dict) else charger_config()
    mods = cfg.get("modules", {})
    mod_avatars = bool(mods.get("avatars", True))
    mod_mondes = bool(mods.get("mondes", True))
    mod_joueurs = bool(mods.get("joueurs", True))
    mod_inter = bool(mods.get("interactions", True))

    dossier_vrc = dossier_logs or os.path.expandvars(r"%USERPROFILE%\AppData\LocalLow\VRChat\VRChat")
    fichiers = sorted(
        glob.glob(os.path.join(dossier_vrc, "output_log_*.txt")),
        key=os.path.getmtime,
    )
    if not fichiers:
        return {
            "logs_scannes": 0,
            "logs_ignores": 0,
            "ajouts": {"avatars": 0, "mondes": 0, "joueurs": 0, "interactions": 0},
        }

    etat_rattrapage = charger_json(FICHIER_RATTRAPAGE, {})
    if not isinstance(etat_rattrapage, dict):
        etat_rattrapage = {}

    a_scanner = []
    logs_ignores = 0
    for chemin in fichiers:
        try:
            st = os.stat(chemin)
        except OSError:
            continue
        nom = os.path.basename(chemin)
        empreinte = {"taille": st.st_size, "mtime": round(st.st_mtime, 3)}
        precedent = etat_rattrapage.get(nom)
        if (
            isinstance(precedent, dict)
            and precedent.get("taille") == empreinte["taille"]
            and precedent.get("mtime") == empreinte["mtime"]
        ):
            logs_ignores += 1
            continue
        a_scanner.append((chemin, nom, empreinte))

    if not a_scanner:
        return {
            "logs_scannes": 0,
            "logs_ignores": logs_ignores,
            "ajouts": {"avatars": 0, "mondes": 0, "joueurs": 0, "interactions": 0},
        }

    hist_avatars = charger_json(FICHIER_AVATARS, [])
    if not isinstance(hist_avatars, list):
        hist_avatars = []
    hist_mondes = charger_json(FICHIER_MONDES, [])
    if not isinstance(hist_mondes, list):
        hist_mondes = []
    hist_joueurs = charger_json(FICHIER_JOUEURS, [])
    if not isinstance(hist_joueurs, list):
        hist_joueurs = []
    hist_interactions = charger_json(FICHIER_INTERACTIONS, [])
    if not isinstance(hist_interactions, list):
        hist_interactions = []
    noms_avatars = charger_json(FICHIER_NOMS, {})
    if not isinstance(noms_avatars, dict):
        noms_avatars = {}
    hist_pseudos = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})
    if not isinstance(hist_pseudos, dict):
        hist_pseudos = {}

    vus_avatars = {
        (str(e.get("timestamp") or ""), str(e.get("avatar_id") or ""))
        for e in hist_avatars
        if isinstance(e, dict)
    }
    vus_mondes = {
        (str(e.get("timestamp") or ""), str(e.get("world_id") or ""))
        for e in hist_mondes
        if isinstance(e, dict)
    }
    vus_joueurs = {
        (str(e.get("timestamp") or ""), str(e.get("action") or ""), str(e.get("user_id") or ""))
        for e in hist_joueurs
        if isinstance(e, dict)
    }
    vus_inter = {
        (str(e.get("timestamp") or ""), str(e.get("action") or ""), str(e.get("target") or ""))
        for e in hist_interactions
        if isinstance(e, dict)
    }

    ajouts = {"avatars": 0, "mondes": 0, "joueurs": 0, "interactions": 0}
    noms_modifies = False
    pseudos_modifies = initialiser_historique_pseudos(hist_pseudos, hist_joueurs) if mod_joueurs else False

    for chemin, nom, empreinte in a_scanner:
        suivi_avatar = SuiviAvatarLocal()
        nom_monde_en_attente = None
        joueurs_presents = {}
        dernier_avtr_log = None
        dernier_ts_avtr_log = None

        def appliquer_avatar_log(avtr_id, nom_cible, horodatage_evt):
            nonlocal dernier_avtr_log, dernier_ts_avtr_log, noms_modifies
            if nom_cible and est_nom_manquant_ou_placeholder(noms_avatars.get(avtr_id)):
                noms_avatars[avtr_id] = nom_cible
                noms_modifies = True
            if avtr_id != dernier_avtr_log:
                cle = (horodatage_evt, avtr_id)
                if cle not in vus_avatars:
                    hist_avatars.append({"timestamp": horodatage_evt, "avatar_id": avtr_id})
                    vus_avatars.add(cle)
                    ajouts["avatars"] += 1
                dernier_avtr_log = avtr_id
                dernier_ts_avtr_log = horodatage_evt

        try:
            with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
                for ligne in f:
                    if suivi_avatar.mettre_a_jour_identite_ligne(ligne):
                        continue

                    if mod_avatars:
                        match_switch = MOTIF_SWITCH_AVTR.search(ligne)
                        if match_switch:
                            suivi_avatar.traiter_switch(
                                match_switch.group(1).strip(),
                                match_switch.group(2).strip(),
                                extraire_date(ligne),
                                joueurs_presents=joueurs_presents,
                            )
                            continue

                        match_load = MOTIF_LOADING_AVTR.search(ligne)
                        if match_load:
                            avtr_id = match_load.group(1)
                            nom_cible, ts_evt = suivi_avatar.traiter_loading(
                                avtr_id, extraire_date(ligne), noms_avatars
                            )
                            appliquer_avatar_log(avtr_id, nom_cible, ts_evt)
                            continue

                        match_avtr = MOTIF_SAVING_AVTR.search(ligne)
                        if match_avtr:
                            avtr_id = match_avtr.group(1)
                            nom_cible, ts_evt = suivi_avatar.traiter_saving(
                                avtr_id, extraire_date(ligne), dernier_ts_avtr_log
                            )
                            appliquer_avatar_log(avtr_id, nom_cible, ts_evt)
                            continue

                    if mod_mondes:
                        match_room = MOTIF_ENTERING_ROOM.search(ligne)
                        if match_room:
                            nom_monde_en_attente = match_room.group(1).strip()
                            continue

                        match_wrld = MOTIF_JOINING_WRLD.search(ligne)
                        if match_wrld:
                            wrld_id = match_wrld.group(1)
                            horodatage = extraire_date(ligne)

                            if mod_joueurs and joueurs_presents:
                                for usr_id_actif, pseudo_actif in list(joueurs_presents.items()):
                                    cle_j = (horodatage, "leave", usr_id_actif)
                                    if cle_j not in vus_joueurs:
                                        hist_joueurs.append({
                                            "timestamp": horodatage,
                                            "action": "leave",
                                            "user_id": usr_id_actif,
                                            "username": pseudo_actif,
                                            "raison": "world_change",
                                        })
                                        vus_joueurs.add(cle_j)
                                        ajouts["joueurs"] += 1
                                joueurs_presents.clear()

                            nom_monde = nom_monde_en_attente or "Monde inconnu"
                            cle_m = (horodatage, wrld_id)
                            if cle_m not in vus_mondes:
                                hist_mondes.append({
                                    "timestamp": horodatage,
                                    "world_id": wrld_id,
                                    "world_name": nom_monde,
                                })
                                vus_mondes.add(cle_m)
                                ajouts["mondes"] += 1
                            nom_monde_en_attente = None
                            continue

                    match_join = MOTIF_PLAYER_JOIN.search(ligne)
                    if match_join:
                        pseudo, usr_id = match_join.group(1).strip(), match_join.group(2)
                        est_local = suivi_avatar.enregistrer_join_joueur(pseudo, usr_id)
                        if mod_joueurs and not est_local and usr_id != suivi_avatar.mon_user_id:
                            horodatage = extraire_date(ligne)
                            joueurs_presents[usr_id] = pseudo
                            cle_j = (horodatage, "join", usr_id)
                            if cle_j not in vus_joueurs:
                                hist_joueurs.append({
                                    "timestamp": horodatage,
                                    "action": "join",
                                    "user_id": usr_id,
                                    "username": pseudo,
                                })
                                vus_joueurs.add(cle_j)
                                ajouts["joueurs"] += 1
                            mod_p, _ = enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage)
                            if mod_p:
                                pseudos_modifies = True
                        continue

                    if mod_joueurs:
                        match_left = MOTIF_PLAYER_LEFT.search(ligne)
                        if match_left:
                            pseudo, usr_id = match_left.group(1).strip(), match_left.group(2)
                            if usr_id != suivi_avatar.mon_user_id:
                                horodatage = extraire_date(ligne)
                                joueurs_presents.pop(usr_id, None)
                                cle_j = (horodatage, "leave", usr_id)
                                if cle_j not in vus_joueurs:
                                    hist_joueurs.append({
                                        "timestamp": horodatage,
                                        "action": "leave",
                                        "user_id": usr_id,
                                        "username": pseudo,
                                    })
                                    vus_joueurs.add(cle_j)
                                    ajouts["joueurs"] += 1
                                mod_p, _ = enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage)
                                if mod_p:
                                    pseudos_modifies = True
                            continue

                    if mod_inter and "[ModerationManager]" in ligne:
                        horodatage = extraire_date(ligne)
                        ev_inter = parser_interaction_ligne(horodatage, ligne)
                        if ev_inter:
                            cle_i = (horodatage, ev_inter["action"], ev_inter["target"])
                            if cle_i not in vus_inter:
                                hist_interactions.append(ev_inter)
                                vus_inter.add(cle_i)
                                ajouts["interactions"] += 1
        except OSError:
            continue

        etat_rattrapage[nom] = empreinte

    if ajouts["avatars"] > 0:
        hist_avatars.sort(key=lambda e: str(e.get("timestamp") or ""))
        sauvegarder_json(FICHIER_AVATARS, hist_avatars)
    if ajouts["mondes"] > 0:
        hist_mondes.sort(key=lambda e: str(e.get("timestamp") or ""))
        sauvegarder_json(FICHIER_MONDES, hist_mondes)
    if ajouts["joueurs"] > 0:
        hist_joueurs.sort(key=lambda e: str(e.get("timestamp") or ""))
        sauvegarder_json(FICHIER_JOUEURS, hist_joueurs)
    if ajouts["interactions"] > 0:
        hist_interactions.sort(key=lambda e: str(e.get("timestamp") or ""))
        sauvegarder_json(FICHIER_INTERACTIONS, hist_interactions)
    if noms_modifies:
        sauvegarder_json(FICHIER_NOMS, noms_avatars)
    if pseudos_modifies:
        sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, hist_pseudos)

    sauvegarder_json(FICHIER_RATTRAPAGE, etat_rattrapage)

    return {
        "logs_scannes": len(a_scanner),
        "logs_ignores": logs_ignores,
        "ajouts": ajouts,
    }


if __name__ == "__main__":
    try:
        while True:
            config_active = charger_config()
            if config_active["suivre_processus_vrchat"]:
                attendre_vrchat()
                config_active = charger_config()
            surveiller_log(config_active)
            time.sleep(config_active["intervalle_scan_sec"])
    except KeyboardInterrupt:
        print("\nArrêt de la surveillance. Historiques sauvegardés.")