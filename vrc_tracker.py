import glob
import os
import re
import subprocess
import sys
import threading
import time

from storage import (
    DOSSIER_RESSOURCES,
    FICHIER_AVATARS,
    FICHIER_CONFIG,
    FICHIER_HISTORIQUE_PSEUDOS,
    FICHIER_INTERACTIONS,
    FICHIER_JOUEURS,
    FICHIER_MONDES,
    FICHIER_NOMS,
    FICHIER_RATTRAPAGE,
    charger_json,
    sauvegarder_json,
    verrou_donnees,
)


def _securiser_flux_console():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
    elif hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (OSError, ValueError, AttributeError):
            pass
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")
    elif hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(errors="replace")
        except (OSError, ValueError, AttributeError):
            pass


def _attendre(secondes, stop_event=None):
    if stop_event is not None:
        return stop_event.wait(secondes)
    time.sleep(secondes)
    return False

CONFIG_DEFAUT = {
    "intervalle_scan_sec": 1.0,
    "suivre_processus_vrchat": True,
    "modules": {
        "avatars": True,
        "mondes": True,
        "joueurs": True,
        "interactions": True,
    },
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
    ligne_propre = (ligne or "").strip()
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
    except (OSError, subprocess.SubprocessError):
        return True


def charger_config():
    cfg = charger_json(FICHIER_CONFIG, {})
    if not isinstance(cfg, dict):
        cfg = {}

    intervalle = cfg.get("intervalle_scan_sec", CONFIG_DEFAUT["intervalle_scan_sec"])
    if not isinstance(intervalle, (int, float)) or intervalle <= 0:
        intervalle = CONFIG_DEFAUT["intervalle_scan_sec"]

    modules_cfg = cfg.get("modules") if isinstance(cfg.get("modules"), dict) else {}
    config_finale = {
        **cfg,
        "intervalle_scan_sec": float(intervalle),
        "suivre_processus_vrchat": bool(cfg.get("suivre_processus_vrchat", CONFIG_DEFAUT["suivre_processus_vrchat"])),
        "modules": {
            "avatars": bool(modules_cfg.get("avatars", True)),
            "mondes": bool(modules_cfg.get("mondes", True)),
            "joueurs": bool(modules_cfg.get("joueurs", True)),
            "interactions": bool(modules_cfg.get("interactions", True)),
        },
    }

    if cfg != config_finale:
        with verrou_donnees():
            sauvegarder_json(FICHIER_CONFIG, config_finale)

    return config_finale


def extraire_date(ligne):
    match = MOTIF_DATE.search(ligne)
    return match.group(1) if match else "Inconnu"


def est_nom_manquant_ou_placeholder(nom_actuel):
    texte = str(nom_actuel).strip() if nom_actuel is not None else ""
    if not texte:
        return True
    return texte.startswith(("Avatar inconnu #", "Unknown Avatar #"))


def enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage):
    usr_id = str(usr_id).strip() if usr_id is not None else ""
    pseudo = str(pseudo).strip() if pseudo is not None else ""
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
    historique = entree.setdefault("historique", [])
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
    entree["anciens_pseudos"] = [p for p in anciens if p != pseudo]
    entree["pseudo_actuel"] = pseudo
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
        if not self.est_utilisateur_local_verifie() or pseudo_switch != self.mon_pseudo:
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


class ParseurSessionLog:
    """Machine à états partagée pour parser un log VRChat (temps réel et rattrapage)."""

    def __init__(self, modules, dernier_avtr=None, dernier_ts_avtr=None):
        self.mod_avatars = bool(modules.get("avatars", True))
        self.mod_mondes = bool(modules.get("mondes", True))
        self.mod_joueurs = bool(modules.get("joueurs", True))
        self.mod_inter = bool(modules.get("interactions", True))
        self.suivi_avatar = SuiviAvatarLocal()
        self.nom_monde_en_attente = None
        self.joueurs_presents = {}
        self.dernier_avtr = dernier_avtr
        self.dernier_ts_avtr = dernier_ts_avtr

    def initialiser_ligne(self, ligne, noms_avatars):
        if self.suivi_avatar.mettre_a_jour_identite_ligne(ligne):
            return
        match_join = MOTIF_PLAYER_JOIN.search(ligne)
        if match_join:
            self.suivi_avatar.enregistrer_join_joueur(match_join.group(1).strip(), match_join.group(2))
            return
        if not self.mod_avatars:
            return
        match_switch = MOTIF_SWITCH_AVTR.search(ligne)
        if match_switch:
            self.suivi_avatar.traiter_switch(
                match_switch.group(1).strip(),
                match_switch.group(2).strip(),
                extraire_date(ligne),
            )
            return
        match_load = MOTIF_LOADING_AVTR.search(ligne)
        if match_load:
            self.suivi_avatar.traiter_loading(match_load.group(1), extraire_date(ligne), noms_avatars)
            return
        match_save = MOTIF_SAVING_AVTR.search(ligne)
        if match_save:
            self.suivi_avatar.traiter_saving(match_save.group(1), extraire_date(ligne))

    def _construire_evt_avatar(self, avtr_id, nom_cible, horodatage_evt):
        changement = avtr_id != self.dernier_avtr
        if changement:
            self.dernier_avtr = avtr_id
            self.dernier_ts_avtr = horodatage_evt
        return {
            "type": "avatar",
            "timestamp": horodatage_evt,
            "avatar_id": avtr_id,
            "nom_cible": nom_cible,
            "changement": changement,
        }

    def traiter_ligne(self, ligne, noms_avatars):
        if self.suivi_avatar.mettre_a_jour_identite_ligne(ligne):
            return None

        if self.mod_avatars:
            match_switch = MOTIF_SWITCH_AVTR.search(ligne)
            if match_switch:
                self.suivi_avatar.traiter_switch(
                    match_switch.group(1).strip(),
                    match_switch.group(2).strip(),
                    extraire_date(ligne),
                    joueurs_presents=self.joueurs_presents,
                )
                return None

            match_load = MOTIF_LOADING_AVTR.search(ligne)
            if match_load:
                avtr_id = match_load.group(1)
                nom_cible, ts_evt = self.suivi_avatar.traiter_loading(avtr_id, extraire_date(ligne), noms_avatars)
                return self._construire_evt_avatar(avtr_id, nom_cible, ts_evt)

            match_save = MOTIF_SAVING_AVTR.search(ligne)
            if match_save:
                avtr_id = match_save.group(1)
                nom_cible, ts_evt = self.suivi_avatar.traiter_saving(
                    avtr_id, extraire_date(ligne), self.dernier_ts_avtr
                )
                return self._construire_evt_avatar(avtr_id, nom_cible, ts_evt)

        if self.mod_mondes:
            match_room = MOTIF_ENTERING_ROOM.search(ligne)
            if match_room:
                self.nom_monde_en_attente = match_room.group(1).strip()
                return None

            match_wrld = MOTIF_JOINING_WRLD.search(ligne)
            if match_wrld:
                wrld_id = match_wrld.group(1)
                horodatage = extraire_date(ligne)
                leaves = []
                if self.mod_joueurs and self.joueurs_presents:
                    for usr_id_actif, pseudo_actif in list(self.joueurs_presents.items()):
                        leaves.append({
                            "timestamp": horodatage,
                            "action": "leave",
                            "user_id": usr_id_actif,
                            "username": pseudo_actif,
                            "raison": "world_change",
                        })
                    self.joueurs_presents.clear()

                nom_monde = self.nom_monde_en_attente or "Monde inconnu"
                self.nom_monde_en_attente = None
                return {
                    "type": "world",
                    "timestamp": horodatage,
                    "world_id": wrld_id,
                    "world_name": nom_monde,
                    "leaves": leaves,
                }

        match_join = MOTIF_PLAYER_JOIN.search(ligne)
        if match_join:
            pseudo, usr_id = match_join.group(1).strip(), match_join.group(2)
            est_local = self.suivi_avatar.enregistrer_join_joueur(pseudo, usr_id)
            if self.mod_joueurs and not est_local and usr_id != self.suivi_avatar.mon_user_id:
                self.joueurs_presents[usr_id] = pseudo
                return {
                    "type": "player_join",
                    "timestamp": extraire_date(ligne),
                    "user_id": usr_id,
                    "username": pseudo,
                }
            return None

        if self.mod_joueurs:
            match_left = MOTIF_PLAYER_LEFT.search(ligne)
            if match_left:
                pseudo, usr_id = match_left.group(1).strip(), match_left.group(2)
                if usr_id != self.suivi_avatar.mon_user_id:
                    self.joueurs_presents.pop(usr_id, None)
                    return {
                        "type": "player_leave",
                        "timestamp": extraire_date(ligne),
                        "user_id": usr_id,
                        "username": pseudo,
                    }
                return None

        if self.mod_inter and "[ModerationManager]" in ligne:
            ev_inter = parser_interaction_ligne(extraire_date(ligne), ligne)
            if ev_inter:
                return {"type": "interaction", "event": ev_inter}

        return None


def _ajouter_dans_liste_json(chemin, nouveaux_elements, cache_local):
    with verrou_donnees():
        courant = charger_json(chemin, [])
        if not isinstance(courant, list):
            courant = []
        courant.extend(nouveaux_elements)
        sauvegarder_json(chemin, courant)
    cache_local.extend(nouveaux_elements)


def _maj_nom_avatar_json(avtr_id, nom_cible, noms_avatars):
    with verrou_donnees():
        courant = charger_json(FICHIER_NOMS, {})
        if not isinstance(courant, dict):
            courant = {}
        if est_nom_manquant_ou_placeholder(courant.get(avtr_id)):
            courant[avtr_id] = nom_cible
            sauvegarder_json(FICHIER_NOMS, courant)
    noms_avatars[avtr_id] = nom_cible


def _maj_pseudo_json(usr_id, pseudo, horodatage, hist_pseudos):
    with verrou_donnees():
        courant = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})
        if not isinstance(courant, dict):
            courant = {}
        modifie, ancien_pseudo = enregistrer_pseudo_joueur(courant, usr_id, pseudo, horodatage)
        if modifie:
            sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, courant)
    enregistrer_pseudo_joueur(hist_pseudos, usr_id, pseudo, horodatage)
    return ancien_pseudo


def attendre_vrchat(stop_event=None):
    annonce_faite = False
    while not (stop_event and stop_event.is_set()):
        if vrchat_est_lance():
            if annonce_faite:
                print("\nVRChat.exe détecté -> reprise de la surveillance.")
            return
        if not annonce_faite:
            print("En attente de VRChat.exe (veille légère)...")
            annonce_faite = True
        if _attendre(INTERVALLE_VEILLE_VRC_SEC, stop_event):
            return


def surveiller_log(config, stop_event=None):
    intervalle = config["intervalle_scan_sec"]
    suivre_vrc = config["suivre_processus_vrchat"]
    mods = config["modules"]

    with verrou_donnees():
        hist_avatars = charger_json(FICHIER_AVATARS, [])
        hist_mondes = charger_json(FICHIER_MONDES, [])
        hist_joueurs = charger_json(FICHIER_JOUEURS, [])
        hist_interactions = charger_json(FICHIER_INTERACTIONS, [])
        noms_avatars = charger_json(FICHIER_NOMS, {})
        hist_pseudos = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})

        if not isinstance(hist_avatars, list):
            hist_avatars = []
        if not isinstance(hist_mondes, list):
            hist_mondes = []
        if not isinstance(hist_joueurs, list):
            hist_joueurs = []
        if not isinstance(hist_interactions, list):
            hist_interactions = []
        if not isinstance(noms_avatars, dict):
            noms_avatars = {}
        if not isinstance(hist_pseudos, dict):
            hist_pseudos = {}

        if mods["joueurs"] and initialiser_historique_pseudos(hist_pseudos, hist_joueurs):
            sauvegarder_json(FICHIER_HISTORIQUE_PSEUDOS, hist_pseudos)

    dernier_avtr = hist_avatars[-1]["avatar_id"] if hist_avatars else None
    dernier_ts_avtr = hist_avatars[-1].get("timestamp") if hist_avatars else None
    parseur = ParseurSessionLog(mods, dernier_avtr=dernier_avtr, dernier_ts_avtr=dernier_ts_avtr)

    log_actuel = trouver_dernier_log()
    if not log_actuel:
        print("Aucun log VRChat trouvé.")
        _attendre(intervalle, stop_event)
        return

    print(f"Surveillance en continu de : {os.path.basename(log_actuel)}")
    print("Appuie sur Ctrl+C pour arrêter proprement.\n")

    compteur_verif_proc = 0

    with open(log_actuel, "r", encoding="utf-8", errors="ignore") as f:
        for ligne_init in f:
            if stop_event and stop_event.is_set():
                return
            parseur.initialiser_ligne(ligne_init, noms_avatars)

        f.seek(0, os.SEEK_END)

        while not (stop_event and stop_event.is_set()):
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

                if _attendre(intervalle, stop_event):
                    break
                continue

            evt = parseur.traiter_ligne(ligne, noms_avatars)
            if not evt:
                continue

            evt_type = evt["type"]
            if evt_type == "avatar":
                avtr_id = evt["avatar_id"]
                if evt["nom_cible"] and est_nom_manquant_ou_placeholder(noms_avatars.get(avtr_id)):
                    _maj_nom_avatar_json(avtr_id, evt["nom_cible"], noms_avatars)
                if evt["changement"]:
                    _ajouter_dans_liste_json(
                        FICHIER_AVATARS,
                        [{"timestamp": evt["timestamp"], "avatar_id": avtr_id}],
                        hist_avatars,
                    )
                    nom_affiche = noms_avatars.get(avtr_id) or avtr_id
                    print(f"[AVATAR] {evt['timestamp']} -> {nom_affiche} ({avtr_id})")

            elif evt_type == "world":
                if evt["leaves"]:
                    _ajouter_dans_liste_json(FICHIER_JOUEURS, evt["leaves"], hist_joueurs)
                _ajouter_dans_liste_json(
                    FICHIER_MONDES,
                    [{
                        "timestamp": evt["timestamp"],
                        "world_id": evt["world_id"],
                        "world_name": evt["world_name"],
                    }],
                    hist_mondes,
                )
                print(f"[MONDE]  {evt['timestamp']} -> {evt['world_name']} ({evt['world_id']})")

            elif evt_type in ("player_join", "player_leave"):
                action = "join" if evt_type == "player_join" else "leave"
                _ajouter_dans_liste_json(
                    FICHIER_JOUEURS,
                    [{
                        "timestamp": evt["timestamp"],
                        "action": action,
                        "user_id": evt["user_id"],
                        "username": evt["username"],
                    }],
                    hist_joueurs,
                )
                ancien_pseudo = _maj_pseudo_json(evt["user_id"], evt["username"], evt["timestamp"], hist_pseudos)
                if ancien_pseudo:
                    print(f"[RENAME] {evt['timestamp']} -> {ancien_pseudo} -> {evt['username']} ({evt['user_id']})")
                tag = "[JOIN]  " if action == "join" else "[LEAVE] "
                print(f"{tag} {evt['timestamp']} -> {evt['username']} ({evt['user_id']})")

            elif evt_type == "interaction":
                ev_inter = evt["event"]
                _ajouter_dans_liste_json(FICHIER_INTERACTIONS, [ev_inter], hist_interactions)
                print(f"[INTER]  {ev_inter['timestamp']} -> {ev_inter['action']} : {ev_inter['target']}")


def rattraper_logs_vrchat(config=None, dossier_logs=None):
    """Passe rapide de rattrapage des logs VRChat (sessions sans tracker actif)."""
    cfg = config if isinstance(config, dict) else charger_config()
    mods = cfg.get("modules") if isinstance(cfg.get("modules"), dict) else {}
    mod_joueurs = bool(mods.get("joueurs", True))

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

    with verrou_donnees():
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
        hist_mondes = charger_json(FICHIER_MONDES, [])
        hist_joueurs = charger_json(FICHIER_JOUEURS, [])
        hist_interactions = charger_json(FICHIER_INTERACTIONS, [])
        noms_avatars = charger_json(FICHIER_NOMS, {})
        hist_pseudos = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})

        if not isinstance(hist_avatars, list):
            hist_avatars = []
        if not isinstance(hist_mondes, list):
            hist_mondes = []
        if not isinstance(hist_joueurs, list):
            hist_joueurs = []
        if not isinstance(hist_interactions, list):
            hist_interactions = []
        if not isinstance(noms_avatars, dict):
            noms_avatars = {}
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
            parseur = ParseurSessionLog(mods)
            try:
                with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
                    for ligne in f:
                        evt = parseur.traiter_ligne(ligne, noms_avatars)
                        if not evt:
                            continue

                        evt_type = evt["type"]
                        if evt_type == "avatar":
                            avtr_id = evt["avatar_id"]
                            if evt["nom_cible"] and est_nom_manquant_ou_placeholder(noms_avatars.get(avtr_id)):
                                noms_avatars[avtr_id] = evt["nom_cible"]
                                noms_modifies = True
                            if evt["changement"]:
                                cle = (evt["timestamp"], avtr_id)
                                if cle not in vus_avatars:
                                    hist_avatars.append({"timestamp": evt["timestamp"], "avatar_id": avtr_id})
                                    vus_avatars.add(cle)
                                    ajouts["avatars"] += 1

                        elif evt_type == "world":
                            for leave_ev in evt["leaves"]:
                                cle_j = (leave_ev["timestamp"], "leave", leave_ev["user_id"])
                                if cle_j not in vus_joueurs:
                                    hist_joueurs.append(leave_ev)
                                    vus_joueurs.add(cle_j)
                                    ajouts["joueurs"] += 1
                            cle_m = (evt["timestamp"], evt["world_id"])
                            if cle_m not in vus_mondes:
                                hist_mondes.append({
                                    "timestamp": evt["timestamp"],
                                    "world_id": evt["world_id"],
                                    "world_name": evt["world_name"],
                                })
                                vus_mondes.add(cle_m)
                                ajouts["mondes"] += 1

                        elif evt_type in ("player_join", "player_leave"):
                            action = "join" if evt_type == "player_join" else "leave"
                            cle_j = (evt["timestamp"], action, evt["user_id"])
                            if cle_j not in vus_joueurs:
                                hist_joueurs.append({
                                    "timestamp": evt["timestamp"],
                                    "action": action,
                                    "user_id": evt["user_id"],
                                    "username": evt["username"],
                                })
                                vus_joueurs.add(cle_j)
                                ajouts["joueurs"] += 1
                            mod_p, _ = enregistrer_pseudo_joueur(
                                hist_pseudos, evt["user_id"], evt["username"], evt["timestamp"]
                            )
                            if mod_p:
                                pseudos_modifies = True

                        elif evt_type == "interaction":
                            ev_inter = evt["event"]
                            cle_i = (ev_inter["timestamp"], ev_inter["action"], ev_inter["target"])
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


def _boucle_surveillance(stop_event):
    while not stop_event.is_set():
        try:
            config_active = charger_config()
            if config_active["suivre_processus_vrchat"]:
                attendre_vrchat(stop_event=stop_event)
                if stop_event.is_set():
                    break
                config_active = charger_config()
            surveiller_log(config_active, stop_event=stop_event)
            _attendre(config_active["intervalle_scan_sec"], stop_event)
        except (OSError, TimeoutError, ValueError):
            _attendre(2.0, stop_event)


def _formater_bilan_rattrapage(bilan, textes):
    logs_scannes = int(bilan.get("logs_scannes", 0) or 0)
    logs_ignores = int(bilan.get("logs_ignores", 0) or 0)
    total_ajouts = sum(int(v or 0) for v in (bilan.get("ajouts") or {}).values())
    if total_ajouts > 0:
        return textes["scan_ajouts"].format(ajouts=total_ajouts, logs=logs_scannes)
    if logs_scannes > 0:
        return textes["scan_aucun_ajout"].format(logs=logs_scannes)
    if logs_ignores > 0:
        return textes["scan_a_jour"].format(ignores=logs_ignores)
    return textes["scan_aucun_log"]


def scanner_maintenant(tray=None):
    """Rattrapage manuel hors cycle des logs VRChat (indépendant du suivi continu automatique)."""
    from tray_tracker import textes_tray_actuels

    textes = textes_tray_actuels()
    try:
        bilan = rattraper_logs_vrchat()
        if os.path.isdir(os.path.join(DOSSIER_RESSOURCES, "templates")):
            try:
                import rewind as _rewind

                _rewind.generer_rewind(afficher_console=False)
            except (ImportError, OSError, TimeoutError, ValueError):
                pass
        msg = _formater_bilan_rattrapage(bilan, textes)
        print(f"[SCAN] {msg}")
        if tray is not None:
            tray.notifier(msg)
        return bilan
    except TimeoutError:
        msg = textes["scan_occupe"]
        print(f"[SCAN] {msg}")
        if tray is not None:
            tray.notifier(msg)
        return None
    except (OSError, ValueError):
        msg = textes["scan_err"]
        print(f"[SCAN] {msg}")
        if tray is not None:
            tray.notifier(msg)
        return None


def executer_tracker(avec_tray=True):
    _securiser_flux_console()
    stop_event = threading.Event()

    if not avec_tray or os.name != "nt":
        try:
            _boucle_surveillance(stop_event)
        except KeyboardInterrupt:
            stop_event.set()
            print("\nArrêt de la surveillance. Historiques sauvegardés.")
        return

    from tray_tracker import (
        IconeTrayTracker,
        acquerir_mutex_tracker,
        liberer_mutex_tracker,
        ouvrir_ou_afficher_ui,
        textes_tray_actuels,
    )

    mutex_handle, premier = acquerir_mutex_tracker()
    if not premier:
        return

    verrou_scan = threading.Lock()
    verrou_ui = threading.Lock()
    tray_ref = [None]

    def _action_afficher():
        def _ouvrir():
            if not verrou_ui.acquire(blocking=False):
                return
            try:
                ouvrir_ou_afficher_ui()
            finally:
                verrou_ui.release()

        threading.Thread(target=_ouvrir, daemon=True).start()

    def _action_scanner():
        if not verrou_scan.acquire(blocking=False):
            if tray_ref[0] is not None:
                tray_ref[0].notifier(textes_tray_actuels()["scan_deja_en_cours"])
            return

        def _travail():
            try:
                scanner_maintenant(tray=tray_ref[0])
            finally:
                verrou_scan.release()

        threading.Thread(target=_travail, daemon=True).start()

    def _action_quitter():
        stop_event.set()

    worker = threading.Thread(target=_boucle_surveillance, args=(stop_event,), daemon=False)
    tray = IconeTrayTracker(
        on_show=_action_afficher,
        on_scan=_action_scanner,
        on_quit=_action_quitter,
        is_scanning=verrou_scan.locked,
    )
    tray_ref[0] = tray

    worker.start()
    try:
        try:
            tray.executer()
        except OSError:
            while not stop_event.is_set():
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        worker.join(timeout=5.0)
        liberer_mutex_tracker(mutex_handle)


if __name__ == "__main__":
    executer_tracker(avec_tray="--no-tray" not in sys.argv)
