import os
import sys
import json
import html
import re
import urllib.error
import urllib.request
from datetime import datetime, date
from collections import Counter
from urllib.parse import quote

from storage import (
    DOSSIER_SCRIPT,
    DOSSIER_RESSOURCES,
    FICHIER_CONFIG,
    FICHIER_LANGUES,
    FICHIER_AVATARS,
    FICHIER_MONDES,
    FICHIER_JOUEURS,
    FICHIER_INTERACTIONS,
    FICHIER_NOMS,
    FICHIER_NOMS_MONDES,
    FICHIER_NOMS_JOUEURS,
    FICHIER_NOMS_AMIS,
    FICHIER_HISTORIQUE_PSEUDOS,
    FICHIER_TAGS,
    FICHIER_RAPPORT_TXT,
    FICHIER_RAPPORT_HTML,
    FICHIER_REWIND_INTERACTIF,
    FICHIER_REWIND_VIEWER,
    REWIND_FENETRE_ACTIVE_DEFAUT,
    REWIND_FENETRE_DEBUT_DEFAUT,
    REWIND_FENETRE_FIN_DEFAUT,
    REWIND_FORCE_UNLOCK_DEFAUT,
    charger_json,
    sauvegarder_json,
    ecrire_texte_atomique,
    evaluer_fenetre_rewind,
    normaliser_config_rewind,
    normaliser_mm_dd,
)

APP_VERSION = "1.0.0"
GITHUB_REPO = "Zenod-Off/VRCRewind"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_USER_AGENT = f"VRCRewind/{APP_VERSION} (https://github.com/{GITHUB_REPO})"

FORMAT_DATE = "%Y.%m.%d %H:%M:%S"
ECART_MAX_SEC = 86400
FILTRE_TAG = None
_RE_TEMPLATE_TOKEN = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def _norm_str(val):
    return str(val).strip() if val is not None else ""


def _charger_template(nom):
    chemin = os.path.join(DOSSIER_RESSOURCES, "templates", nom)
    with open(chemin, "r", encoding="utf-8") as f:
        return f.read()


def _rendre_template(nom, contexte):
    contenu = _charger_template(nom)
    return _RE_TEMPLATE_TOKEN.sub(lambda m: str(contexte[m.group(1)]), contenu)


def _json_pour_script(donnees):
    return json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/")

LANGUES_DEFAUT = {
    "fr": {
        "all_history": "tout l'historique",
        "generated_on": "Généré en local le {date}",
        "period_badge": "Période : {periode}",
        "disabled": "Désactivé",
        "unknown_avatar": "Avatar inconnu #{n}",
        "kpi_avatars_label": "Avatars",
        "kpi_mondes_label": "Mondes",
        "kpi_joueurs_label": "Joueurs croisés",
        "kpi_interactions_label": "Interactions",
        "kpi_avatars_val": "{uniques} uniques · {chgts} changements",
        "kpi_mondes_val": "{uniques} mondes · {entrees} visites",
        "kpi_joueurs_val": "{uniques} joueurs · {total} croisements",
        "kpi_interactions_val": "{total} actions · {cibles} cibles",
        "kpi_swaps_sg": "{n} changement",
        "kpi_swaps_pl": "{n} changements",
        "kpi_visits_sg": "{n} visite",
        "kpi_visits_pl": "{n} visites",
        "kpi_encounters_sg": "{n} croisement",
        "kpi_encounters_pl": "{n} croisements",
        "kpi_targets_sg": "{n} cible",
        "kpi_targets_pl": "{n} cibles",
        "kpi_variety_ratio": "{pct} % variété",
        "kpi_avg_per_world": "{moy}× / monde",
        "kpi_avg_short": "{moy}× moy.",
        "kpi_distinct_ratio": "{pct} % uniques",
        "kpi_empty_ratio": "—",
        "cfg_lang_label": "Langue",
        "cfg_period_label": "Période",
        "cfg_period_placeholder": "ex. 2026-12",
        "cfg_topn_label": "Top",
        "cfg_friends_only": "Amis uniquement",
        "cfg_manual_rewind": "Rewind manuel",
        "cfg_apply": "Appliquer",
        "tab_all": "Vue complète",
        "tab_avatars": "Avatars",
        "tab_mondes": "Mondes",
        "tab_joueurs": "Joueurs",
        "tab_interactions": "Interactions",
        "sec_avatars": "Avatars",
        "sec_mondes": "Mondes visités",
        "sec_joueurs": "Joueurs & Amis",
        "sec_interactions": "Interactions & Modération",
        "no_avatar_events": "Aucun événement d'avatar pour ces filtres.",
        "no_world_events": "Aucun monde enregistré pour l'instant.",
        "no_player_events": "Aucun joueur enregistré pour l'instant.",
        "no_interaction_events": "Aucune interaction enregistrée pour l'instant.",
        "no_duration_data": "Pas assez de données pour calculer une durée.",
        "avatar_summary": "{uniques} avatars uniques · {chgts} changements",
        "top_avatar_act": "Top activations",
        "top_avatar_dur": "Temps cumulé estimé",
        "count_times": "{n} fois",
        "count_visits": "{n} visites",
        "count_visit_sg": "{n} visite",
        "count_visit_pl": "{n} visites",
        "verdict_prefix": "Verdict :",
        "verdict_rare_badge": "Easter Egg · Rare",
        "dominant_tag": "Tag dominant : {tag}",
        "verdict_avtr_egg_title": "Anomalie du Registre",
        "verdict_avtr_egg": "100 000+ avatars distincts : à ce stade, même les serveurs VRChat te demandent ton secret.",
        "verdict_avtr_t6_title": "Archive Vivante",
        "verdict_avtr_t6": "10 000+ avatars uniques : une encyclopédie vivante de l'avatar VRChat.",
        "verdict_avtr_t5_title": "Garde-robe Infinie",
        "verdict_avtr_t5": "Plus d'un millier d'avatars essayés : une vraie bibliothèque ambulante.",
        "verdict_avtr_t4_title": "Métamorphe Légendaire",
        "verdict_avtr_t4": "Impossible de te reconnaître deux soirées de suite.",
        "verdict_avtr_t3_title": "Caméléon",
        "verdict_avtr_t3": "Tu changes d'avatar à toute vitesse, toujours une nouvelle silhouette en poche.",
        "verdict_avtr_t2_title": "Collectionneur Curieux",
        "verdict_avtr_t2": "Un bon équilibre entre tes valeurs sûres et tes nouvelles trouvailles.",
        "verdict_avtr_loyal_title": "Âme Fidèle",
        "verdict_avtr_loyal": "Fidélité absolue : tu n'as pas lâché ton avatar signature.",
        "verdict_avtr_t1_title": "Classique Assumé",
        "verdict_avtr_t1": "Quelques avatars bien choisis suffisent pour tes sessions.",
        "verdict_avtr_chameleon": "Mode caméléon : tu changes d'avatar à toute vitesse.",
        "verdict_avtr_balanced": "Équilibre entre tes valeurs sûres et tes essais.",
        "world_summary": "{uniques} mondes uniques · {entrees} visites",
        "top_world_visits": "Top mondes visités",
        "top_world_dur": "Temps passé par monde",
        "verdict_world_egg_title": "Atlas vivant",
        "verdict_world_egg": "10 000+ mondes uniques explorés : tu es littéralement la carte de VRChat.",
        "verdict_world_u4_title": "Cartographe du Métavers",
        "verdict_world_u4": "Des milliers de mondes découverts : aucun portail ne te résiste.",
        "verdict_world_u3_title": "Grand Voyageur",
        "verdict_world_u3": "Des centaines de mondes au compteur : tu traverses VRChat sans jamais t'arrêter.",
        "verdict_world_u2_title": "Nomade des Portails",
        "verdict_world_u2": "Déjà des dizaines de mondes découverts, toujours curieux du prochain portail.",
        "verdict_world_explorer_title": "Globe-Trotter VR",
        "verdict_world_explorer": "Explorateur dans l'âme : tu enchaînes les portails avec plaisir.",
        "verdict_world_homebody_title": "Casanier",
        "verdict_world_homebody": "Tu sais exactement où te poser : tes repères avant tout.",
        "verdict_world_mix_title": "Nomade Posé",
        "verdict_world_mix": "Un mix tranquille entre tes spots habituels et de nouvelles découvertes.",
        "verdict_map_egg_title": "Monument Historique",
        "verdict_map_egg": "5 000+ heures sur la même map : tu fais officiellement partie du décor.",
        "verdict_map_t4_title": "Propriétaire des Lieux",
        "verdict_map_t4": "Plus de 1 000 heures dans le même monde : VRChat devrait te payer un loyer.",
        "verdict_map_t3_title": "Locataire principal",
        "verdict_map_t3": "Plus de 100 heures sur la même map : tu connais chaque pixel par cœur.",
        "verdict_map_t2_title": "Habitué du miroir",
        "verdict_map_t2": "Tu as clairement posé tes valises sur ton spot favori.",
        "verdict_map_t1_title": "Mur porteur",
        "verdict_map_t1": "De longues sessions bien installées dans ton monde de prédilection.",
        "verdict_map_base_title": "Passage éclair",
        "verdict_map_base": "Des visites légères sans rester scotché au même endroit.",
        "rewind_avtr_swaps_label": "Total des changements d'avatars",
        "rewind_avtr_uniques_badge": "{n} uniques",
        "rewind_avtr_time_eyebrow": "Temps en avatar",
        "rewind_avtr_time_title": "Top 5 des avatars par temps passé",
        "verdict_avtr_time_egg_title": "Fusion de pixels",
        "verdict_avtr_time_egg": "5 000+ heures dans un seul avatar : impossible de savoir où tu t'arrêtes et où le mesh commence.",
        "verdict_avtr_time_t4_title": "Identité figée",
        "verdict_avtr_time_t4": "Plus de 1 000 heures dans la même apparence : changer d'avatar te paraît presque étrange.",
        "verdict_avtr_time_t3_title": "Seconde peau",
        "verdict_avtr_time_t3": "Plus de 100 heures avec cet avatar : il fait partie intégrante de ta présence en VR.",
        "verdict_avtr_time_t2_title": "Double numérique",
        "verdict_avtr_time_t2": "Des dizaines d'heures dans la même silhouette : tes amis te reconnaissent de loin.",
        "verdict_avtr_time_t1_title": "Tenue du moment",
        "verdict_avtr_time_t1": "Tu as trouvé un avatar confortable qui t'accompagne déjà sur de bonnes sessions.",
        "verdict_avtr_time_base_title": "Essayage rapide",
        "verdict_avtr_time_base": "Tu papillones d'un look à l'autre sans rester longtemps dans le même.",
        "rewind_worlds_discovered_eyebrow": "Exploration",
        "rewind_worlds_discovered_title": "Mondes uniques découverts",
        "rewind_worlds_discovered_label": "Mondes uniques explorés",
        "rewind_worlds_visits_label": "Changements de mondes / visites",
        "rewind_map_time_eyebrow": "Temps passé",
        "rewind_map_time_title": "Top 5 des maps par temps passé",
        "rewind_player_time_eyebrow": "Temps ensemble",
        "rewind_player_time_title": "Top 5 des joueurs par temps passé ensemble",
        "verdict_player_time_egg_title": "Lien d'instance éternel",
        "verdict_player_time_egg": "5 000+ heures ensemble : même un crash de serveur ne vous séparerait pas.",
        "verdict_player_time_t4_title": "Colocation virtuelle",
        "verdict_player_time_t4": "Plus de 1 000 heures dans les mêmes instances : vous partagez pratiquement le même loyer VR.",
        "verdict_player_time_t3_title": "Duo officiel",
        "verdict_player_time_t3": "Plus de 100 heures côte à côte : on vous voit rarement l'un sans l'autre.",
        "verdict_player_time_t2_title": "Coéquipier régulier",
        "verdict_player_time_t2": "Des dizaines d'heures ensemble : un visage sur qui tu peux toujours compter.",
        "verdict_player_time_t1_title": "Bonne compagnie",
        "verdict_player_time_t1": "Déjà plusieurs heures agréables passées dans la même instance.",
        "verdict_player_time_base_title": "Croisement éclair",
        "verdict_player_time_base": "Quelques salutations rapides entre deux portails.",
        "player_summary": "{uniques} joueurs uniques · {total} croisements",
        "top_player_joins": "Joueurs les plus croisés",
        "top_player_dur": "Temps ensemble estimé",
        "aka_prefix": "ex : {noms}",
        "prev_pseudos_title": "Anciens pseudos : {noms}",
        "no_friends_configured": "Le filtre « Amis uniquement » est actif, mais ta liste d'amis (noms_amis.json) est vide.",
        "empty_friends_hint": "Désactive temporairement « Amis uniquement » pour cliquer sur l'étoile ☆ à côté des joueurs, ou importe ta liste d'amis en lecture seule depuis VRCX.",
        "btn_show_all_players": "Afficher tous les joueurs",
        "btn_import_vrcx": "Importer depuis VRCX",
        "btn_pick_sqlite": ".sqlite3…",
        "btn_pick_sqlite_title": "Sélectionner un fichier VRCX.sqlite3 (lecture seule)",
        "friends_count_badge": "Amis : {n}",
        "fav_add_title": "Ajouter aux amis (noms_amis.json)",
        "fav_remove_title": "Retirer des amis (noms_amis.json)",
        "fav_added_status": "Ajouté aux amis ({n} au total)",
        "fav_removed_status": "Retiré des amis ({n} au total)",
        "vrcx_importing": "Import VRCX en cours…",
        "vrcx_imported_status": "VRCX : +{ajoutes} ajoutés ({total} amis)",
        "vrcx_not_found_status": "Base VRCX introuvable : sélectionne un fichier .sqlite3",
        "btn_sync_vrchat": "Synchroniser via API VRChat",
        "vrc_modal_title": "Synchroniser les amis via l'API VRChat",
        "vrc_modal_warning": "API VRChat non officielle : ton identifiant, mot de passe, code 2FA et cookie restent uniquement en mémoire le temps de la synchronisation, ne sont jamais enregistrés ni journalisés, et la session est déconnectée immédiatement après.",
        "vrc_label_user": "Identifiant ou e-mail VRChat",
        "vrc_label_pass": "Mot de passe",
        "vrc_label_2fa_method": "Méthode 2FA",
        "vrc_label_2fa_code": "Code 2FA",
        "vrc_btn_sync": "Synchroniser",
        "vrc_btn_verify_2fa": "Valider le code 2FA",
        "vrc_btn_cancel": "Annuler",
        "vrc_syncing": "Connexion et récupération de la liste d'amis…",
        "vrc_2fa_prompt": "Double authentification requise par VRChat. Entre ton code 2FA.",
        "vrc_synced_status": "API VRChat : +{ajoutes} ajoutés ({total} amis)",
        "steamvr_btn_on": "SteamVR Auto-launch : ON",
        "steamvr_btn_off": "SteamVR Auto-launch : OFF",
        "steamvr_btn_moved": "SteamVR Auto-launch : à réparer",
        "steamvr_btn_unavail": "SteamVR indisponible",
        "steamvr_status_on": "Auto-launch SteamVR activé",
        "steamvr_status_off": "Auto-launch SteamVR désactivé",
        "update_badge_label": "Mise à jour {version} disponible",
        "btn_manage_friends": "Gérer les amis ({n})",
        "btn_manage_friends_short": "Gérer les amis",
        "friends_modal_title": "Gérer les amis",
        "friends_opt_manual_title": "1. Favoris manuels",
        "friends_opt_manual_desc": "Clique sur l'étoile ★ à côté d'un joueur dans le rapport pour l'ajouter ou le retirer de noms_amis.json.",
        "friends_opt_vrcx_title": "2. Importer depuis VRCX",
        "friends_opt_vrcx_desc": "Import automatique en lecture seule depuis %AppData%\\VRCX\\VRCX.sqlite3, sans rien modifier dans VRCX.",
        "btn_pick_sqlite_full": "Choisir un fichier .sqlite3…",
        "friends_opt_api_title": "3. Synchroniser via l'API VRChat",
        "friends_opt_api_desc": "Connexion optionnelle (API non officielle) : aucun mot de passe ni cookie n'est stocké.",
        "btn_close": "Fermer",
        "btn_scan_logs": "Analyser les logs",
        "btn_scan_logs_title": "Analyser les logs VRChat locaux à la demande (sans laisser VRCRewind_Tracker.exe tourner en arrière-plan)",
        "scan_logs_running": "Analyse des logs…",
        "scan_logs_entry_sg": "{n} nouvelle entrée",
        "scan_logs_entry_pl": "{n} nouvelles entrées",
        "scan_logs_file_sg": "{n} log",
        "scan_logs_file_pl": "{n} logs",
        "scan_logs_added": "Logs analysés : +{entries} ({files})",
        "scan_logs_no_new": "Logs analysés ({files}) : aucune nouvelle entrée",
        "scan_logs_uptodate": "Logs déjà à jour ({files})",
        "scan_logs_none_found": "Aucun log VRChat local trouvé",
        "btn_help_title": "Guide rapide",
        "help_modal_title": "Guide rapide",
        "help_manual_title": "1. Mode 100 % manuel (sans tracker en arrière-plan)",
        "help_manual_desc": "Pas besoin de laisser VRCRewind_Tracker.exe tourner en arrière-plan : ouvre simplement le dashboard après tes sessions (rattrapage automatique au démarrage) ou clique sur « Analyser les logs » dans la barre d'outils pour importer tes logs locaux VRChat à la demande. Pense à lancer une analyse régulièrement avant que VRChat ne purge ses anciens logs.",
        "help_realtime_title": "2. Suivi temps réel (optionnel)",
        "help_realtime_desc": "VRCRewind_Tracker.exe (et l'auto-launch SteamVR) reste disponible si tu préfères un suivi continu pendant que VRChat tourne. Le mode manuel et le suivi temps réel partagent le même historique sans doublons.",
        "help_filters_title": "3. Filtres, amis & confidentialité",
        "help_filters_desc": "Filtre par période (ex. 2026 ou 2026-12), ajuste le Top N, ou active « Amis uniquement » via les étoiles ★, VRCX ou l'API VRChat. Toutes tes données restent 100 % locales sur ton PC.",
        "vrc_2fa_label_totp": "Application d'authentification (TOTP)",
        "vrc_2fa_label_otp": "Code par e-mail / secours (OTP)",
        "vrc_2fa_label_emailotp": "Code par e-mail (Email OTP)",
        "verdict_player_egg_title": "Légende Publique",
        "verdict_player_egg": "25 000+ joueurs uniques croisés : tout le métavers connaît ton pseudo.",
        "verdict_player_t5_title": "Aimant à Instances",
        "verdict_player_t5": "Des milliers de rencontres : impossible de passer inaperçu en instance.",
        "verdict_player_t4_title": "Papillon Social",
        "verdict_player_t4": "Tu croises énormément de monde et enchaînes les instances animées.",
        "verdict_player_t3_title": "Visage Familier",
        "verdict_player_t3": "Une belle foule croisée, entre nouvelles têtes et habitués.",
        "verdict_player_t2_title": "Bon voisin",
        "verdict_player_t2": "Des sessions animées avec un cercle qui s'élargit doucement.",
        "verdict_player_circle_title": "Cercle Privé",
        "verdict_player_social": "Papillon social : tu croises pas mal de monde.",
        "verdict_player_circle": "Sessions posées en petit comité ou entre proches.",
        "verdict_player_none": "Aucune arrivée enregistrée sur la période.",
        "interaction_summary": "{total} actions · {cibles} cibles uniques",
        "top_inter_actions": "Actions de modération",
        "top_inter_targets": "Cibles les plus fréquentes",
        "verdict_inter_egg_title": "Dictature",
        "verdict_inter_egg": "25 000+ actions de modération : même les crashers changent d'instance en te voyant.",
        "verdict_inter_t4_title": "Videur d'instance",
        "verdict_inter_t4": "Bouclier levé en permanence : personne ne ruine ton ambiance.",
        "verdict_inter_t3_title": "Législateur",
        "verdict_inter_t3": "Tu appliques tes règles sans hésiter dès qu'une instance dérape.",
        "verdict_inter_t2_title": "Bulle filtrée",
        "verdict_inter_t2": "Tu filtres activement ton entourage pour garder des sessions confortables.",
        "verdict_inter_calm_title": "Zen attitude",
        "verdict_inter_calm": "Ambiance détendue : la modération reste au placard.",
        "verdict_inter_active": "Gestion active : tu ajustes régulièrement ton confort en jeu.",
        "verdict_inter_strict": "Modération soutenue : tu fais le ménage sans hésiter.",
        "rewind_finale_ok": "Félicitations, vous n'êtes pas un puant !",
        "rewind_finale_storm": "Aie pitié pour les serveurs de VRChat",
        "action_mute": "Mute",
        "action_unmute": "Unmute",
        "action_block": "Block",
        "action_unblock": "Unblock",
        "action_unshow_avatar": "Avatar masqué",
        "action_show_avatar": "Avatar affiché",
        "action_votekick": "Votekick",
        "rewind_intro_title": "Ton VRCRewind est prêt",
        "rewind_intro_sub": "Un aperçu de ton activité VRChat sur {periode}.",
        "rewind_btn_prev": "Précédent",
        "rewind_btn_next": "Suivant",
        "rewind_btn_finish": "Terminer",
        "rewind_btn_restart": "Recommencer le Rewind",
        "rewind_btn_close": "Fermer",
        "rewind_btn_dashboard": "Ouvrir le dashboard complet",
        "rewind_slide_of": "Étape {cur} / {total}",
        "rewind_end_eyebrow": "Fin du Rewind",
        "rewind_end_title": "C'est dans la boîte",
        "rewind_end_sub": "{avatars} avatars · {mondes} mondes · {joueurs} joueurs croisés sur la période.",
        "rewind_end_note": "Toutes tes statistiques complètes restent accessibles dans le tableau de bord local.",
        "rewind_locked_badge": "Rewind · {debut} → {fin}",
        "rewind_locked_title": "Rewind verrouillé pour le moment",
        "rewind_locked_desc": "La vue VRCRewind est ouverte pendant la fenêtre annuelle configurée.",
        "rewind_next_window": "Prochaine fenêtre : du {debut} au {fin}",
        "rewind_window_badge_title": "Rewind verrouillé — prochaine fenêtre : du {debut} au {fin}",
        "rewind_test_badge_title": "Rewind actif (mode test)",
        "rewind_btn_export_png": "Exporter PNG",
        "rewind_export_modal_title": "Exporter en image PNG",
        "rewind_export_mode_recap": "Carte récapitulative",
        "rewind_export_mode_slide": "Slide actuelle",
        "rewind_export_mask_names": "Masquer les noms sensibles (joueurs)",
        "rewind_export_download_png": "Télécharger PNG",
        "rewind_export_choose_path": "Choisir le chemin…",
        "rewind_export_open_folder": "Ouvrir le dossier",
        "rewind_export_open_folder_err": "Impossible d'ouvrir le dossier : {error}",
        "rewind_export_ready": "Aperçu prêt ({w} × {h} px)",
        "rewind_export_slide_ready": "Slide actuelle : {label} ({w} × {h} px)",
        "rewind_export_slide_fallback": "Repli carte récapitulative ({w} × {h} px)",
        "rewind_export_saving": "Enregistrement du PNG…",
        "rewind_export_saved_path": "PNG enregistré : {path}",
        "rewind_export_browser_started": "Téléchargement lancé par le navigateur ({name})",
        "rewind_export_failed": "Échec de l'export PNG : {error}",
        "rewind_export_downloaded": "Image PNG téléchargée",
        "rewind_masked_player": "Joueur #{n}",
        "rewind_card_footer": "VRCRewind · Généré localement",
        "rewind_card_shared_badge": "Snapshot partagé",
        "rewind_card_top_avatars": "Top Avatars",
        "rewind_card_top_worlds": "Top Mondes",
        "rewind_card_top_players": "Top Joueurs",
        "rewind_card_top_interactions": "Modération",
        "rewind_btn_share": "Partager",
        "rewind_share_modal_title": "Partager ce Rewind",
        "rewind_share_local_note": "Mode 100 % local (sans serveur distant) : partage le fichier JSON ou le PNG directement. Un lien avec fragment (#snapshot=...) fonctionne uniquement dans un lecteur VRCRewind local et n'héberge rien en ligne.",
        "rewind_share_download_json": "Télécharger snapshot (.json)",
        "rewind_share_copy_link": "Copier lien local (#snapshot)",
        "rewind_share_open_viewer": "Ouvrir le lecteur local",
        "rewind_share_json_ok": "Snapshot JSON sanitisé téléchargé",
        "rewind_share_link_ok": "Lien local copié dans le presse-papiers",
        "rewind_share_link_too_long": "Snapshot trop volumineux pour un fragment URL : utilise le fichier .json.",
        "btn_open_snapshot_viewer": "Lecteur snapshot",
        "btn_open_snapshot_viewer_title": "Ouvrir un snapshot VRCRewind partagé (.json)",
        "viewer_title": "Lecteur de snapshot VRCRewind",
        "viewer_subtitle": "Ouvre un fichier snapshot .json partagé localement (lecture seule, sans serveur distant).",
        "viewer_drop_title": "Dépose un fichier snapshot .json ici",
        "viewer_drop_or": "ou sélectionne un fichier sur ton PC",
        "viewer_btn_pick_file": "Choisir un fichier .json",
        "viewer_btn_load_another": "Autre snapshot",
        "viewer_local_limit": "Limite locale : aucun lien public inter-machines sans backend externe. Envoie ton fichier .json à ton contact pour qu'il l'ouvre dans son lecteur VRCRewind local.",
        "viewer_invalid_snapshot": "Fichier invalide : ce JSON n'est pas un snapshot VRCRewind v1 valide.",
        "viewer_file_too_large": "Fichier trop volumineux (max 512 Ko).",
        "viewer_anonymized_badge": "Noms masqués",
        "viewer_source_fragment": "Chargé depuis le fragment URL local",
        "viewer_source_file": "Fichier : {name}",
    },
    "en": {
        "all_history": "all history",
        "generated_on": "Generated locally on {date}",
        "period_badge": "Period: {periode}",
        "disabled": "Disabled",
        "unknown_avatar": "Unknown Avatar #{n}",
        "kpi_avatars_label": "Avatars",
        "kpi_mondes_label": "Worlds",
        "kpi_joueurs_label": "Players met",
        "kpi_interactions_label": "Interactions",
        "kpi_avatars_val": "{uniques} unique · {chgts} swaps",
        "kpi_mondes_val": "{uniques} worlds · {entrees} visits",
        "kpi_joueurs_val": "{uniques} players · {total} encounters",
        "kpi_interactions_val": "{total} actions · {cibles} targets",
        "kpi_swaps_sg": "{n} swap",
        "kpi_swaps_pl": "{n} swaps",
        "kpi_visits_sg": "{n} visit",
        "kpi_visits_pl": "{n} visits",
        "kpi_encounters_sg": "{n} encounter",
        "kpi_encounters_pl": "{n} encounters",
        "kpi_targets_sg": "{n} target",
        "kpi_targets_pl": "{n} targets",
        "kpi_variety_ratio": "{pct}% variety",
        "kpi_avg_per_world": "{moy}× / world",
        "kpi_avg_short": "{moy}× avg",
        "kpi_distinct_ratio": "{pct}% unique",
        "kpi_empty_ratio": "—",
        "cfg_lang_label": "Language",
        "cfg_period_label": "Period",
        "cfg_period_placeholder": "e.g. 2026-12",
        "cfg_topn_label": "Top",
        "cfg_friends_only": "Friends only",
        "cfg_manual_rewind": "Manual rewind",
        "cfg_apply": "Apply",
        "tab_all": "Overview",
        "tab_avatars": "Avatars",
        "tab_mondes": "Worlds",
        "tab_joueurs": "Players",
        "tab_interactions": "Interactions",
        "sec_avatars": "Avatars",
        "sec_mondes": "Worlds visited",
        "sec_joueurs": "Players & Friends",
        "sec_interactions": "Interactions & Moderation",
        "no_avatar_events": "No avatar events for these filters.",
        "no_world_events": "No worlds recorded yet.",
        "no_player_events": "No players recorded yet.",
        "no_interaction_events": "No interactions recorded yet.",
        "no_duration_data": "Not enough data to calculate a duration.",
        "avatar_summary": "{uniques} unique avatars · {chgts} swaps",
        "top_avatar_act": "Top swaps",
        "top_avatar_dur": "Estimated total time",
        "count_times": "{n}×",
        "count_visits": "{n} visits",
        "count_visit_sg": "{n} visit",
        "count_visit_pl": "{n} visits",
        "verdict_prefix": "Verdict:",
        "verdict_rare_badge": "Easter Egg · Rare",
        "dominant_tag": "Top tag: {tag}",
        "verdict_avtr_egg_title": "Registry Anomaly",
        "verdict_avtr_egg": "100,000+ unique avatars: at this point, even VRChat's servers are asking how.",
        "verdict_avtr_t6_title": "Living Archive",
        "verdict_avtr_t6": "10,000+ unique avatars: a living encyclopedia of VRChat avatars.",
        "verdict_avtr_t5_title": "Infinite Wardrobe",
        "verdict_avtr_t5": "Over a thousand avatars tried: a walking avatar museum.",
        "verdict_avtr_t4_title": "Mythic Shapeshifter",
        "verdict_avtr_t4": "Impossible to recognize you two nights in a row.",
        "verdict_avtr_t3_title": "Chameleon",
        "verdict_avtr_t3": "Swapping avatars nonstop, always a fresh look ready.",
        "verdict_avtr_t2_title": "Curious Collector",
        "verdict_avtr_t2": "A balanced mix between go-to avatars and fresh finds.",
        "verdict_avtr_loyal_title": "True Loyalist",
        "verdict_avtr_loyal": "Total loyalty: you never let go of your signature avatar.",
        "verdict_avtr_t1_title": "Signature Style",
        "verdict_avtr_t1": "A few hand-picked avatars are all you need.",
        "verdict_avtr_chameleon": "Chameleon mode: swapping avatars nonstop.",
        "verdict_avtr_balanced": "Balanced mix between go-to avatars and experiments.",
        "world_summary": "{uniques} unique worlds · {entrees} visits",
        "top_world_visits": "Most visited worlds",
        "top_world_dur": "Time spent per world",
        "verdict_world_egg_title": "Living Atlas",
        "verdict_world_egg": "10,000+ unique worlds explored: you are literally the map of VRChat.",
        "verdict_world_u4_title": "Metaverse Cartographer",
        "verdict_world_u4": "Thousands of worlds discovered: no portal goes unvisited.",
        "verdict_world_u3_title": "Grand Voyager",
        "verdict_world_u3": "Hundreds of worlds logged: roaming across VRChat without slowing down.",
        "verdict_world_u2_title": "Portal Nomad",
        "verdict_world_u2": "Dozens of worlds discovered, always curious about the next portal.",
        "verdict_world_explorer_title": "VR Globe-Trotter",
        "verdict_world_explorer": "Born explorer: happily hopping from portal to portal.",
        "verdict_world_homebody_title": "Homebody",
        "verdict_world_homebody": "You know exactly where to chill: your favorite spots first.",
        "verdict_world_mix_title": "Balanced Wanderer",
        "verdict_world_mix": "A relaxed mix of regular hangouts and new worlds.",
        "verdict_map_egg_title": "Living Landmark",
        "verdict_map_egg": "5,000+ hours on the same map: you're officially part of the architecture.",
        "verdict_map_t4_title": "Deed Holder",
        "verdict_map_t4": "Over 1,000 hours in the same world: VRChat owes you rent.",
        "verdict_map_t3_title": "Main Tenant",
        "verdict_map_t3": "Over 100 hours on the same map: you know every pixel by heart.",
        "verdict_map_t2_title": "Mirror Regular",
        "verdict_map_t2": "You've officially moved into your favorite hangout spot.",
        "verdict_map_t1_title": "Load-Bearing Wall",
        "verdict_map_t1": "Long, cozy sessions settled into your go-to world.",
        "verdict_map_base_title": "Quick Drop-In",
        "verdict_map_base": "Light drop-ins without getting glued to a single spot.",
        "rewind_avtr_swaps_label": "Total avatar swaps",
        "rewind_avtr_uniques_badge": "{n} unique",
        "rewind_avtr_time_eyebrow": "Avatar time",
        "rewind_avtr_time_title": "Top 5 avatars by time spent",
        "verdict_avtr_time_egg_title": "Pixel Fusion",
        "verdict_avtr_time_egg": "5,000+ hours in a single avatar: nobody can tell where you end and the mesh begins.",
        "verdict_avtr_time_t4_title": "Locked Identity",
        "verdict_avtr_time_t4": "Over 1,000 hours in the same look: switching avatars almost feels weird now.",
        "verdict_avtr_time_t3_title": "Second Skin",
        "verdict_avtr_time_t3": "Over 100 hours in this avatar: it's practically your VR second skin.",
        "verdict_avtr_time_t2_title": "Digital Double",
        "verdict_avtr_time_t2": "Dozens of hours in the same silhouette: friends spot you from afar.",
        "verdict_avtr_time_t1_title": "Current Fit",
        "verdict_avtr_time_t1": "You've found a comfy go-to avatar for solid sessions.",
        "verdict_avtr_time_base_title": "Quick Try-On",
        "verdict_avtr_time_base": "Flitting from look to look without staying in one for long.",
        "rewind_worlds_discovered_eyebrow": "Exploration",
        "rewind_worlds_discovered_title": "Unique worlds discovered",
        "rewind_worlds_discovered_label": "Unique worlds explored",
        "rewind_worlds_visits_label": "World hops / visits",
        "rewind_map_time_eyebrow": "Time spent",
        "rewind_map_time_title": "Top 5 maps by time spent",
        "rewind_player_time_eyebrow": "Time together",
        "rewind_player_time_title": "Top 5 players by time spent together",
        "verdict_player_time_egg_title": "Soulbound Instance",
        "verdict_player_time_egg": "5,000+ hours together: not even a server crash could keep you apart.",
        "verdict_player_time_t4_title": "Virtual Roommate",
        "verdict_player_time_t4": "Over 1,000 hours in the same instances: you practically share VR rent.",
        "verdict_player_time_t3_title": "Official Duo",
        "verdict_player_time_t3": "Over 100 hours side by side: people rarely see one of you without the other.",
        "verdict_player_time_t2_title": "Regular Wingman",
        "verdict_player_time_t2": "Dozens of hours together: someone you can always count on running into.",
        "verdict_player_time_t1_title": "Good Company",
        "verdict_player_time_t1": "Already several chill hours spent in the same instance.",
        "verdict_player_time_base_title": "Passing Wave",
        "verdict_player_time_base": "A few quick hellos between portals.",
        "player_summary": "{uniques} unique players · {total} encounters",
        "top_player_joins": "Most encountered players",
        "top_player_dur": "Estimated time together",
        "aka_prefix": "prev: {noms}",
        "prev_pseudos_title": "Previous names: {noms}",
        "no_friends_configured": "\"Friends only\" filter is enabled, but your friends list (noms_amis.json) is empty.",
        "empty_friends_hint": "Temporarily disable \"Friends only\" to click the ☆ star next to players, or import your friends list read-only from VRCX.",
        "btn_show_all_players": "Show all players",
        "btn_import_vrcx": "Import from VRCX",
        "btn_pick_sqlite": ".sqlite3…",
        "btn_pick_sqlite_title": "Select a VRCX.sqlite3 file (read-only)",
        "friends_count_badge": "Friends: {n}",
        "fav_add_title": "Add to friends (noms_amis.json)",
        "fav_remove_title": "Remove from friends (noms_amis.json)",
        "fav_added_status": "Added to friends ({n} total)",
        "fav_removed_status": "Removed from friends ({n} total)",
        "vrcx_importing": "Importing from VRCX…",
        "vrcx_imported_status": "VRCX: +{ajoutes} added ({total} friends)",
        "vrcx_not_found_status": "VRCX database not found: pick a .sqlite3 file",
        "btn_sync_vrchat": "Sync via VRChat API",
        "vrc_modal_title": "Sync friends via VRChat API",
        "vrc_modal_warning": "Unofficial VRChat API: your username, password, 2FA code, and auth cookie stay strictly in memory during sync, are never saved or logged, and the session is logged out immediately after.",
        "vrc_label_user": "VRChat username or email",
        "vrc_label_pass": "Password",
        "vrc_label_2fa_method": "2FA method",
        "vrc_label_2fa_code": "2FA code",
        "vrc_btn_sync": "Sync now",
        "vrc_btn_verify_2fa": "Verify 2FA code",
        "vrc_btn_cancel": "Cancel",
        "vrc_syncing": "Signing in and fetching friends list…",
        "vrc_2fa_prompt": "Two-factor authentication required by VRChat. Enter your 2FA code.",
        "vrc_synced_status": "VRChat API: +{ajoutes} added ({total} friends)",
        "steamvr_btn_on": "SteamVR Auto-launch: ON",
        "steamvr_btn_off": "SteamVR Auto-launch: OFF",
        "steamvr_btn_moved": "SteamVR Auto-launch: needs repair",
        "steamvr_btn_unavail": "SteamVR unavailable",
        "steamvr_status_on": "SteamVR auto-launch enabled",
        "steamvr_status_off": "SteamVR auto-launch disabled",
        "update_badge_label": "Update {version} available",
        "btn_manage_friends": "Manage friends ({n})",
        "btn_manage_friends_short": "Manage friends",
        "friends_modal_title": "Manage friends",
        "friends_opt_manual_title": "1. Manual favorites",
        "friends_opt_manual_desc": "Click the ★ star next to any player in the report to add or remove them from noms_amis.json.",
        "friends_opt_vrcx_title": "2. Import from VRCX",
        "friends_opt_vrcx_desc": "Automatic read-only import from %AppData%\\VRCX\\VRCX.sqlite3, without modifying anything in VRCX.",
        "btn_pick_sqlite_full": "Choose a .sqlite3 file…",
        "friends_opt_api_title": "3. Sync via VRChat API",
        "friends_opt_api_desc": "Optional sign-in (unofficial API): no password or cookie is ever stored.",
        "btn_close": "Close",
        "btn_scan_logs": "Scan logs",
        "btn_scan_logs_title": "Scan local VRChat logs on demand (without leaving VRCRewind_Tracker.exe running in the background)",
        "scan_logs_running": "Scanning logs…",
        "scan_logs_entry_sg": "{n} new entry",
        "scan_logs_entry_pl": "{n} new entries",
        "scan_logs_file_sg": "{n} log",
        "scan_logs_file_pl": "{n} logs",
        "scan_logs_added": "Logs scanned: +{entries} ({files})",
        "scan_logs_no_new": "Logs scanned ({files}): no new entries",
        "scan_logs_uptodate": "Logs already up to date ({files})",
        "scan_logs_none_found": "No local VRChat logs found",
        "btn_help_title": "Quick guide",
        "help_modal_title": "Quick guide",
        "help_manual_title": "1. 100% manual mode (no background tracker)",
        "help_manual_desc": "No need to leave VRCRewind_Tracker.exe running in the background: simply open the dashboard after your sessions (automatic catch-up on launch) or click \"Scan logs\" in the toolbar to import local VRChat logs on demand. Scan periodically before VRChat rotates older log files.",
        "help_realtime_title": "2. Real-time tracking (optional)",
        "help_realtime_desc": "VRCRewind_Tracker.exe (and SteamVR auto-launch) remains available if you prefer continuous tracking while VRChat runs. Manual scans and real-time tracking share the same history without duplicates.",
        "help_filters_title": "3. Filters, friends & privacy",
        "help_filters_desc": "Filter by period (e.g. 2026 or 2026-12), adjust Top N, or enable \"Friends only\" via ★ stars, VRCX, or the VRChat API. All your data stays 100% local on your PC.",
        "vrc_2fa_label_totp": "Authenticator app (TOTP)",
        "vrc_2fa_label_otp": "Email / backup code (OTP)",
        "vrc_2fa_label_emailotp": "Email code (Email OTP)",
        "verdict_player_egg_title": "Metaverse Celebrity",
        "verdict_player_egg": "25,000+ unique players met: the entire metaverse knows your name.",
        "verdict_player_t5_title": "Instance Magnet",
        "verdict_player_t5": "Thousands of encounters: impossible to go unnoticed.",
        "verdict_player_t4_title": "Social Butterfly",
        "verdict_player_t4": "Meeting tons of people across lively instances.",
        "verdict_player_t3_title": "Familiar Face",
        "verdict_player_t3": "A lively crowd met, mixing new faces and regulars.",
        "verdict_player_t2_title": "Good Neighbor",
        "verdict_player_t2": "Lively sessions with a steadily growing circle.",
        "verdict_player_circle_title": "Tight Circle",
        "verdict_player_social": "Social butterfly: meeting plenty of people.",
        "verdict_player_circle": "Chill sessions in small groups or with close friends.",
        "verdict_player_none": "No joins recorded for this period.",
        "interaction_summary": "{total} actions · {cibles} unique targets",
        "top_inter_actions": "Moderation actions",
        "top_inter_targets": "Most frequent targets",
        "verdict_inter_egg_title": "Dictatorship",
        "verdict_inter_egg": "25,000+ moderation actions: even crashers switch instances when you join.",
        "verdict_inter_t4_title": "Instance Bouncer",
        "verdict_inter_t4": "Shields always up: nobody ruins your vibe.",
        "verdict_inter_t3_title": "Lawmaker",
        "verdict_inter_t3": "Enforcing house rules decisively the moment things get messy.",
        "verdict_inter_t2_title": "Curated Bubble",
        "verdict_inter_t2": "Actively curating your space to keep every session comfortable.",
        "verdict_inter_calm_title": "Zen Mode",
        "verdict_inter_calm": "Relaxed vibes: moderation barely ever comes out.",
        "verdict_inter_active": "Active control: regularly tuning your comfort settings.",
        "verdict_inter_strict": "Heavy moderation: keeping your space clean decisively.",
        "rewind_finale_ok": "Congrats, you actually go outside!",
        "rewind_finale_storm": "Have mercy on VRChat's servers",
        "action_mute": "Mute",
        "action_unmute": "Unmute",
        "action_block": "Block",
        "action_unblock": "Unblock",
        "action_unshow_avatar": "Avatar hidden",
        "action_show_avatar": "Avatar shown",
        "action_votekick": "Votekick",
        "rewind_intro_title": "Your VRCRewind is ready",
        "rewind_intro_sub": "A look back at your VRChat activity across {periode}.",
        "rewind_btn_prev": "Previous",
        "rewind_btn_next": "Next",
        "rewind_btn_finish": "Finish",
        "rewind_btn_restart": "Restart Rewind",
        "rewind_btn_close": "Close",
        "rewind_btn_dashboard": "Open full dashboard",
        "rewind_slide_of": "Step {cur} / {total}",
        "rewind_end_eyebrow": "Rewind complete",
        "rewind_end_title": "That's a wrap",
        "rewind_end_sub": "{avatars} avatars · {mondes} worlds · {joueurs} players met during this period.",
        "rewind_end_note": "Your complete statistics remain available in the local dashboard.",
        "rewind_locked_badge": "Rewind · {debut} → {fin}",
        "rewind_locked_title": "Rewind is currently locked",
        "rewind_locked_desc": "The VRCRewind view opens during the configured annual window.",
        "rewind_next_window": "Next window: {debut} to {fin}",
        "rewind_window_badge_title": "Rewind locked — next window: {debut} to {fin}",
        "rewind_test_badge_title": "Rewind active (test mode)",
        "rewind_btn_export_png": "Export PNG",
        "rewind_export_modal_title": "Export as PNG image",
        "rewind_export_mode_recap": "Summary card",
        "rewind_export_mode_slide": "Current slide",
        "rewind_export_mask_names": "Hide sensitive names (players)",
        "rewind_export_download_png": "Download PNG",
        "rewind_export_choose_path": "Choose path…",
        "rewind_export_open_folder": "Open folder",
        "rewind_export_open_folder_err": "Could not open folder: {error}",
        "rewind_export_ready": "Preview ready ({w} × {h} px)",
        "rewind_export_slide_ready": "Current slide: {label} ({w} × {h} px)",
        "rewind_export_slide_fallback": "Summary card fallback ({w} × {h} px)",
        "rewind_export_saving": "Saving PNG…",
        "rewind_export_saved_path": "PNG saved: {path}",
        "rewind_export_browser_started": "Download started by browser ({name})",
        "rewind_export_failed": "PNG export failed: {error}",
        "rewind_export_downloaded": "PNG image downloaded",
        "rewind_masked_player": "Player #{n}",
        "rewind_card_footer": "VRCRewind · Generated locally",
        "rewind_card_shared_badge": "Shared snapshot",
        "rewind_card_top_avatars": "Top Avatars",
        "rewind_card_top_worlds": "Top Worlds",
        "rewind_card_top_players": "Top Players",
        "rewind_card_top_interactions": "Moderation",
        "rewind_btn_share": "Share",
        "rewind_share_modal_title": "Share this Rewind",
        "rewind_share_local_note": "100% local mode (no remote server): send the JSON file or PNG directly. A fragment link (#snapshot=...) only works inside a local VRCRewind viewer and never hosts data online.",
        "rewind_share_download_json": "Download snapshot (.json)",
        "rewind_share_copy_link": "Copy local link (#snapshot)",
        "rewind_share_open_viewer": "Open local viewer",
        "rewind_share_json_ok": "Sanitized JSON snapshot downloaded",
        "rewind_share_link_ok": "Local link copied to clipboard",
        "rewind_share_link_too_long": "Snapshot too large for a URL fragment: use the .json file instead.",
        "btn_open_snapshot_viewer": "Snapshot viewer",
        "btn_open_snapshot_viewer_title": "Open a shared VRCRewind snapshot (.json)",
        "viewer_title": "VRCRewind Snapshot Viewer",
        "viewer_subtitle": "Open a shared .json snapshot locally (read-only, no remote server).",
        "viewer_drop_title": "Drop a .json snapshot file here",
        "viewer_drop_or": "or pick a file from your PC",
        "viewer_btn_pick_file": "Choose .json file",
        "viewer_btn_load_another": "Another snapshot",
        "viewer_local_limit": "Local-only limit: public cross-machine links require an external backend. Send your .json file to a friend so they can open it in their local VRCRewind viewer.",
        "viewer_invalid_snapshot": "Invalid file: this JSON is not a valid VRCRewind v1 snapshot.",
        "viewer_file_too_large": "File too large (max 512 KB).",
        "viewer_anonymized_badge": "Names hidden",
        "viewer_source_fragment": "Loaded from local URL fragment",
        "viewer_source_file": "File: {name}",
    }
}


ANCIENNES_VALEURS_LANGUES = {
    "fr": {
        "kpi_avatars_val": "{uniques} uniques / {chgts} chgts",
        "kpi_mondes_val": "{uniques} uniques / {entrees} visites",
        "kpi_joueurs_val": "{uniques} croisés",
        "kpi_interactions_val": "{total} actions / {cibles} cibles",
        "avatar_summary": "Changements : {chgts} | Avatars uniques : {uniques}",
        "world_summary": "Entrées enregistrées : {entrees} | Mondes uniques : {uniques}",
        "player_summary": "Joueurs uniques croisés : {uniques}",
        "interaction_summary": "Actions enregistrées : {total} | Cibles uniques : {cibles}",
        "count_visits": "{n} visite(s)",
        "sec_mondes": "Mondes & Maps",
        "top_inter_actions": "Répartition par type",
        "rewind_intro_sub": "Date locale détectée : {date_loc} — Cible : {date_cible}",
        "verdict_avtr_loyal": "Fidélité absolue : tu n'as pas lâché le même avatar.",
        "verdict_world_explorer": "Explorateur : tu enchaînes les mondes.",
        "verdict_world_homebody": "Casanier / Habitué : tu restes dans tes spots.",
        "verdict_world_mix": "Mix entre tes spots habituels et de nouveaux mondes.",
        "verdict_player_circle": "Cercle ciblé : sessions plutôt posées ou entre proches.",
        "verdict_inter_calm": "Session zen : très peu d'actions de modération.",
        "verdict_world_t5_title": "Squatteur de Miroir Légendaire",
        "verdict_world_t4_title": "Habitué du Miroir",
        "verdict_world_t3_title": "Pilier de Spot",
        "verdict_player_t2_title": "Bande d'Habitués",
        "verdict_inter_egg_title": "Marteau Cosmique",
        "verdict_inter_egg": "10 000+ actions de modération : même les crashers changent d'instance en te voyant.",
        "verdict_inter_t4_title": "Videur d'Instance",
        "verdict_inter_t3_title": "Modération Ferme",
        "verdict_inter_t3": "Tu fais le ménage sans hésiter dès qu'une instance dérape.",
        "verdict_inter_t2_title": "Confort Sur-Mesure",
        "verdict_inter_t2": "Gestion active : tu ajustes régulièrement ton confort audio et visuel.",
        "verdict_inter_calm_title": "Session Zen",
        "verdict_world_egg_title": "Propriétaire des Lieux",
        "verdict_world_egg": "Plus de 1 000 h dans une seule map (ou 10 000 mondes visités) : VRChat devrait te payer un loyer.",
        "verdict_player_egg": "50 000+ joueurs croisés : tout le métavers connaît ton pseudo.",
        "verdict_avtr_t6_title": "Panthéon des Formes",
    },
    "en": {
        "kpi_avatars_val": "{uniques} unique / {chgts} swaps",
        "kpi_mondes_val": "{uniques} unique / {entrees} visits",
        "kpi_joueurs_val": "{uniques} met",
        "kpi_interactions_val": "{total} actions / {cibles} targets",
        "avatar_summary": "Swaps: {chgts} | Unique avatars: {uniques}",
        "world_summary": "Entries recorded: {entrees} | Unique worlds: {uniques}",
        "player_summary": "Unique players met: {uniques}",
        "interaction_summary": "Actions recorded: {total} | Unique targets: {cibles}",
        "count_visits": "{n} visit(s)",
        "sec_mondes": "Worlds & Maps",
        "top_inter_actions": "Breakdown by type",
        "rewind_intro_sub": "Local date detected: {date_loc} — Target: {date_cible}",
        "verdict_avtr_loyal": "Total loyalty: you stuck to the exact same avatar.",
        "verdict_world_explorer": "Explorer: hopping from world to world.",
        "verdict_world_homebody": "Regular: sticking to your favorite spots.",
        "verdict_world_mix": "A mix of regular hangouts and new worlds.",
        "verdict_player_circle": "Tight circle: chill sessions or close friends.",
        "verdict_inter_calm": "Chill sessions: very few moderation actions.",
        "verdict_world_t5_title": "Legendary Mirror Dweller",
        "verdict_world_t3_title": "Hangout Anchor",
        "verdict_player_t2_title": "Regular Crew",
        "verdict_inter_egg_title": "Cosmic Banhammer",
        "verdict_inter_egg": "10,000+ moderation actions: even crashers switch instances when you join.",
        "verdict_inter_t3_title": "No-Nonsense Mod",
        "verdict_inter_t3": "Cleaning up your space decisively the moment things get messy.",
        "verdict_inter_t2_title": "Tailored Comfort",
        "verdict_inter_t2": "Active control: regularly tuning your audio and visual comfort.",
        "verdict_world_egg_title": "Deed Holder",
        "verdict_world_egg": "1,000+ hours in a single world (or 10,000 worlds visited): VRChat owes you rent.",
        "verdict_player_egg": "50,000+ players met: the entire metaverse knows your name.",
        "verdict_avtr_t6_title": "Pantheon of Forms",
    },
}


def charger_langues():
    pack = charger_json(FICHIER_LANGUES, {})
    if not isinstance(pack, dict):
        pack = {}

    fusion = {}
    for code_langue, textes_defaut in LANGUES_DEFAUT.items():
        perso = pack.get(code_langue, {})
        if not isinstance(perso, dict):
            perso = {}
        anciennes = ANCIENNES_VALEURS_LANGUES.get(code_langue, {})
        perso_filtre = {
            k: v for k, v in perso.items()
            if not (k in anciennes and v == anciennes[k])
        }
        fusion[code_langue] = {**textes_defaut, **perso_filtre}

    for code_langue, textes_perso in pack.items():
        if code_langue not in fusion and isinstance(textes_perso, dict):
            fusion[code_langue] = {**LANGUES_DEFAUT["en"], **textes_perso}

    if not os.path.exists(FICHIER_LANGUES):
        sauvegarder_json(FICHIER_LANGUES, fusion)

    return fusion


def tr(catalogue, langue, cle, **kwargs):
    bloc_langue = catalogue.get(langue) or catalogue.get("fr") or LANGUES_DEFAUT["fr"]
    modele = bloc_langue.get(cle)
    if modele is None:
        modele = LANGUES_DEFAUT["fr"].get(cle) or LANGUES_DEFAUT["en"].get(cle) or cle
    try:
        return str(modele).format(**kwargs)
    except KeyError:
        return str(modele)


def tr_pluriel(catalogue, langue, cle_sg, cle_pl, n):
    cle = cle_sg if int(n) == 1 else cle_pl
    return tr(catalogue, langue, cle, n=n)


def formater_decimal_court(valeur, langue):
    texte = f"{float(valeur):.1f}"
    if texte.endswith(".0"):
        texte = texte[:-2]
    if str(langue).lower().startswith("fr"):
        texte = texte.replace(".", ",")
    return texte


def charger_config():
    cfg = charger_json(FICHIER_CONFIG, {})
    if not isinstance(cfg, dict):
        cfg = {}

    mods = cfg.get("modules", {})
    if not isinstance(mods, dict):
        mods = {}

    exp = cfg.get("export", {})
    if not isinstance(exp, dict):
        exp = {}

    rw_cfg = cfg.get("rewind_interactif", {})
    if not isinstance(rw_cfg, dict):
        rw_cfg = {}

    periode = cfg.get("periode", None)
    if periode is not None and not str(periode).strip():
        periode = None

    langue = str(cfg.get("langue", "fr")).strip().lower() or "fr"
    force_unlock, rw_norm = normaliser_config_rewind(cfg)

    val_top_n = cfg.get("top_n", 5)
    top_n = int(val_top_n) if isinstance(val_top_n, (int, float)) and int(val_top_n) > 0 else 5

    config_a_jour = {
        **cfg,
        "intervalle_scan_sec": cfg.get("intervalle_scan_sec", 1.0),
        "langue": langue,
        "periode": periode,
        "ouvrir_navigateur": bool(cfg.get("ouvrir_navigateur", True)),
        "amis_uniquement": bool(cfg.get("amis_uniquement", False)),
        "check_updates": bool(cfg.get("check_updates", True)),
        "rewind_force_unlock": force_unlock,
        "top_n": top_n,
        "modules": {
            "avatars": bool(mods.get("avatars", True)),
            "mondes": bool(mods.get("mondes", True)),
            "joueurs": bool(mods.get("joueurs", True)),
            "interactions": bool(mods.get("interactions", True)),
        },
        "export": {
            "txt": bool(exp.get("txt", True)),
            "html": bool(exp.get("html", True)),
        },
        "rewind_interactif": rw_norm,
    }
    config_a_jour.pop("theme", None)

    if cfg != config_a_jour:
        sauvegarder_json(FICHIER_CONFIG, config_a_jour)

    return config_a_jour


def _parser_version(version_str):
    texte = str(version_str or "").strip().lstrip("vV")
    morceaux = re.findall(r"\d+", texte)
    if not morceaux:
        return ()
    return tuple(int(m) for m in morceaux[:4])


def verifier_mise_a_jour_github(version_actuelle=APP_VERSION, timeout=3.0, opener=None):
    """Vérification passive unique via GitHub Releases (timeout court, échec silencieux hors ligne)."""
    resultat_defaut = {
        "verifie": False,
        "disponible": False,
        "version_actuelle": str(version_actuelle),
        "version_distante": None,
        "url": None,
    }
    req = urllib.request.Request(
        GITHUB_RELEASES_API,
        headers={
            "User-Agent": GITHUB_USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
        method="GET",
    )
    try:
        fn_open = opener.open if opener is not None else urllib.request.urlopen
        with fn_open(req, timeout=float(timeout)) as resp:
            brut = resp.read()
        data = json.loads(brut.decode("utf-8", errors="replace")) if brut else {}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return resultat_defaut

    if not isinstance(data, dict):
        return resultat_defaut

    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        return {**resultat_defaut, "verifie": True}

    v_loc = _parser_version(version_actuelle)
    v_dist = _parser_version(tag)
    disponible = bool(v_dist and v_loc and v_dist > v_loc)

    url_release = str(data.get("html_url") or "").strip()
    prefixe_autorise = f"https://github.com/{GITHUB_REPO}/"
    if not url_release.startswith(prefixe_autorise):
        url_release = f"https://github.com/{GITHUB_REPO}/releases"

    return {
        "verifie": True,
        "disponible": disponible,
        "version_actuelle": str(version_actuelle),
        "version_distante": tag,
        "url": url_release if disponible else None,
    }


def obtenir_nom_personnalise(entite_id, surcharge_map, nom_par_defaut=None):
    val = surcharge_map.get(entite_id) if isinstance(surcharge_map, dict) else None
    texte = str(val).strip() if val is not None else ""
    if texte:
        return texte
    return nom_par_defaut or entite_id


def construire_ensemble_amis(noms_amis):
    amis_set = set()
    if isinstance(noms_amis, dict):
        for cle, val in noms_amis.items():
            if cle and str(cle).strip():
                amis_set.add(str(cle).strip().lower())
            if val and str(val).strip():
                amis_set.add(str(val).strip().lower())
    elif isinstance(noms_amis, list):
        for item in noms_amis:
            if item and str(item).strip():
                amis_set.add(str(item).strip().lower())
    return amis_set


def est_ami(usr_id, pseudo_brut, pseudo_affiche, amis_set, anciens_pseudos=None):
    if not amis_set:
        return False
    candidats = {
        str(usr_id or "").strip().lower(),
        str(pseudo_brut or "").strip().lower(),
        str(pseudo_affiche or "").strip().lower(),
    }
    if anciens_pseudos:
        for p in anciens_pseudos:
            texte = str(p or "").strip().lower()
            if texte:
                candidats.add(texte)
    return bool(candidats & amis_set)


def obtenir_nom_avatar(avtr_id, dictionnaire_noms, index_inconnus, catalogue, langue):
    val = dictionnaire_noms.get(avtr_id)
    texte = str(val).strip() if val is not None else ""
    if texte and not texte.startswith("Avatar inconnu #") and not texte.startswith("Unknown Avatar #"):
        return texte

    if avtr_id not in index_inconnus:
        index_inconnus[avtr_id] = len(index_inconnus) + 1

    return tr(catalogue, langue, "unknown_avatar", n=index_inconnus[avtr_id])


def suffixe_court_id(entite_id, prefixe="", longueur=4):
    brut = str(entite_id or "").strip()
    if prefixe and brut.startswith(prefixe):
        brut = brut[len(prefixe):]
    return brut[:longueur]


def suffixe_court_avatar(avtr_id, longueur=4):
    return suffixe_court_id(avtr_id, prefixe="avtr_", longueur=longueur)


def detecter_noms_en_doublon(noms_resolus, noms_personnalises=None, ignorer_placeholders=False):
    ids_par_nom = {}
    for entite_id, nom in noms_resolus.items():
        cle = str(nom or "").strip().lower()
        if cle:
            ids_par_nom.setdefault(cle, set()).add(entite_id)

    if isinstance(noms_personnalises, dict):
        for entite_id, val in noms_personnalises.items():
            if entite_id in noms_resolus:
                continue
            texte = str(val).strip() if val is not None else ""
            if not texte:
                continue
            if ignorer_placeholders and (
                texte.startswith("Avatar inconnu #") or texte.startswith("Unknown Avatar #")
            ):
                continue
            ids_par_nom.setdefault(texte.lower(), set()).add(entite_id)

    return {cle for cle, ids in ids_par_nom.items() if len(ids) > 1}


def detecter_noms_avatars_en_doublon(noms_resolus_top, noms_avatars):
    return detecter_noms_en_doublon(
        noms_resolus_top,
        noms_personnalises=noms_avatars,
        ignorer_placeholders=True,
    )


def formater_nom_affichage(entite_id, nom_base, noms_en_doublon, prefixe="", longueur=4):
    if str(nom_base or "").strip().lower() in noms_en_doublon:
        suffixe = suffixe_court_id(entite_id, prefixe=prefixe, longueur=longueur)
        if suffixe:
            return f"{nom_base} (#{suffixe})"
    return nom_base


def formater_nom_avatar_affichage(avtr_id, nom_base, noms_en_doublon):
    return formater_nom_affichage(avtr_id, nom_base, noms_en_doublon, prefixe="avtr_")


def construire_historique_pseudos(hist_joueurs, hist_pseudos_sauvegarde=None):
    observations = {}
    seq = 0

    if isinstance(hist_pseudos_sauvegarde, dict):
        for usr_id, entree in hist_pseudos_sauvegarde.items():
            u_id = str(usr_id or "").strip()
            if not u_id or not isinstance(entree, dict):
                continue
            hist_list = entree.get("historique")
            if isinstance(hist_list, list) and hist_list:
                for span in hist_list:
                    if not isinstance(span, dict):
                        continue
                    pseudo = str(span.get("pseudo") or "").strip()
                    if not pseudo:
                        continue
                    ts = str(span.get("derniere_vue") or span.get("premiere_vue") or "").strip()
                    ts_cle = ts if (ts and ts != "Inconnu") else ""
                    observations.setdefault(u_id, []).append((ts_cle, seq, pseudo))
                    seq += 1
            else:
                for ancien in entree.get("anciens_pseudos") or []:
                    p = str(ancien or "").strip()
                    if p:
                        observations.setdefault(u_id, []).append(("", seq, p))
                        seq += 1
                actuel = str(entree.get("pseudo_actuel") or "").strip()
                if actuel:
                    observations.setdefault(u_id, []).append(("", seq, actuel))
                    seq += 1

    for ev in hist_joueurs or []:
        if not isinstance(ev, dict):
            continue
        u_id = str(ev.get("user_id") or "").strip()
        pseudo = str(ev.get("username") or "").strip()
        if not u_id or not pseudo:
            continue
        ts = str(ev.get("timestamp") or "").strip()
        ts_cle = ts if (ts and ts != "Inconnu") else ""
        observations.setdefault(u_id, []).append((ts_cle, seq, pseudo))
        seq += 1

    resultat = {}
    for u_id, obs in observations.items():
        obs.sort(key=lambda item: (item[0], item[1]))
        tous = []
        for _, _, pseudo in obs:
            if pseudo not in tous:
                tous.append(pseudo)
        pseudo_actuel = obs[-1][2]
        anciens = [p for p in tous if p != pseudo_actuel]
        resultat[u_id] = {
            "pseudo_actuel": pseudo_actuel,
            "anciens_pseudos": anciens,
            "tous_pseudos": tous,
        }
    return resultat


def formater_duree(secondes):
    secondes = max(0, int(secondes))
    heures, reste = divmod(secondes, 3600)
    minutes, sec = divmod(reste, 60)
    if heures > 0:
        return f"{heures}h {minutes:02d}m {sec:02d}s"
    return f"{minutes}m {sec:02d}s"


def parser_date(ts):
    try:
        return datetime.strptime(str(ts), FORMAT_DATE)
    except ValueError:
        return None


def filtrer_periode(historique, periode):
    if not periode:
        return historique
    cible = str(periode).replace("-", ".")
    return [e for e in historique if str(e.get("timestamp", "")).startswith(cible)]


def calculer_durees_consecutives(historique, cle_id):
    evenements = []
    for idx, ev in enumerate(historique):
        dt = parser_date(ev.get("timestamp"))
        entite = ev.get(cle_id)
        if dt is not None and entite is not None:
            evenements.append((dt, idx, entite))
    evenements.sort(key=lambda item: (item[0], item[1]))
    durees = Counter()
    for i in range(len(evenements) - 1):
        ecart = (evenements[i + 1][0] - evenements[i][0]).total_seconds()
        if 0 <= ecart <= ECART_MAX_SEC:
            durees[evenements[i][2]] += ecart
    return durees


def est_rewind_interactif_actif(config, hist_avatars=None, hist_mondes=None, hist_joueurs=None, hist_interactions=None, date_ref=None):
    etat = evaluer_fenetre_rewind(config, date_ref=date_ref)
    cible = f"{etat['fenetre_debut']}..{etat['fenetre_fin']}"
    return etat["actif"], etat["date_reference"], cible


def formater_date_fenetre(iso_str, langue):
    try:
        d = date.fromisoformat(str(iso_str))
    except ValueError:
        return str(iso_str or "")
    if str(langue).lower().startswith("fr"):
        return d.strftime("%d/%m/%Y")
    return d.isoformat()


def construire_html_rewind_verrouille(etat_rewind, catalogue, langue):
    prochaine = etat_rewind.get("prochaine_fenetre") if isinstance(etat_rewind, dict) else None
    if isinstance(prochaine, dict) and prochaine.get("debut") and prochaine.get("fin"):
        debut_fmt = formater_date_fenetre(prochaine["debut"], langue)
        fin_fmt = formater_date_fenetre(prochaine["fin"], langue)
        fenetre_txt = tr(catalogue, langue, "rewind_next_window", debut=debut_fmt, fin=fin_fmt)
    else:
        fenetre_txt = ""

    titre = html.escape(tr(catalogue, langue, "rewind_locked_title"))
    desc = html.escape(tr(catalogue, langue, "rewind_locked_desc"))
    fenetre_html = f'<p class="locked-window">{html.escape(fenetre_txt)}</p>' if fenetre_txt else ""
    btn_dash = html.escape(tr(catalogue, langue, "rewind_btn_dashboard"))
    btn_viewer = html.escape(tr(catalogue, langue, "btn_open_snapshot_viewer"))
    theme_css = generer_variables_theme_css()

    return f"""<!DOCTYPE html>
<html lang="{html.escape(langue)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="vrcrewind.ico">
  <title>VRCRewind — {titre}</title>
  <style>
{theme_css}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background:
        radial-gradient(65% 40% at 22% 0%, var(--bg-glow-cool), transparent 65%),
        radial-gradient(55% 36% at 84% 100%, var(--bg-glow-warm), transparent 65%),
        linear-gradient(180deg, var(--bg-top) 0%, var(--bg) 360px);
      background-color: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }}
    .locked-card {{
      width: 100%;
      max-width: 520px;
      background: linear-gradient(180deg, var(--panel-top) 0%, var(--panel-deep) 100%);
      border: 1px solid var(--border-strong);
      border-radius: 20px;
      padding: 28px;
    }}
    .eyebrow {{
      margin: 0 0 8px;
      color: var(--prism-ice);
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.09em;
    }}
    h1 {{ margin: 0 0 10px; font-size: 1.45rem; letter-spacing: -0.02em; }}
    p {{ margin: 0 0 14px; color: var(--muted); font-size: 0.9rem; line-height: 1.5; }}
    .locked-window {{
      padding: 11px 14px;
      border-radius: 12px;
      background: var(--surface-2);
      border: 1px solid var(--accent-border);
      color: var(--accent-pill-text);
      font-weight: 600;
      margin-bottom: 18px;
    }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .btn {{
      display: inline-flex;
      align-items: center;
      padding: 8px 16px;
      border-radius: 999px;
      font-size: 0.84rem;
      font-weight: 600;
      text-decoration: none;
      background: var(--btn-sec-bg);
      border: 1px solid var(--border);
      color: var(--btn-sec-text);
    }}
    .btn:hover {{ background: var(--btn-sec-bg-hover); color: var(--btn-sec-hover-text); border-color: var(--border-strong); }}
    .btn.primary {{
      background: var(--btn-primary-bg);
      border-color: var(--btn-primary-border);
      color: var(--btn-primary-text);
      font-weight: 700;
    }}
    .btn.primary:hover {{ background: var(--btn-primary-bg-hover); }}
  </style>
</head>
<body>
  <main class="locked-card">
    <p class="eyebrow">VRCRewind</p>
    <h1>{titre}</h1>
    <p>{desc}</p>
    {fenetre_html}
    <div class="actions">
      <a class="btn primary" href="rewind_rapport.html">{btn_dash}</a>
      <a class="btn" href="rewind_viewer.html">{btn_viewer}</a>
    </div>
  </main>
</body>
</html>
"""


def evaluer_verdict_avatars(uniques, catalogue, langue):
    if uniques >= 100_000:
        cle, rare = "verdict_avtr_egg", True
    elif uniques >= 10_000:
        cle, rare = "verdict_avtr_t6", True
    elif uniques >= 1_000:
        cle, rare = "verdict_avtr_t5", False
    elif uniques >= 250:
        cle, rare = "verdict_avtr_t4", False
    elif uniques >= 50:
        cle, rare = "verdict_avtr_t3", False
    elif uniques >= 10:
        cle, rare = "verdict_avtr_t2", False
    elif uniques == 1:
        cle, rare = "verdict_avtr_loyal", False
    else:
        cle, rare = "verdict_avtr_t1", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_temps_avatar(max_duree_sec, catalogue, langue):
    if max_duree_sec >= 5_000 * 3600:
        cle, rare = "verdict_avtr_time_egg", True
    elif max_duree_sec >= 1_000 * 3600:
        cle, rare = "verdict_avtr_time_t4", False
    elif max_duree_sec >= 100 * 3600:
        cle, rare = "verdict_avtr_time_t3", False
    elif max_duree_sec >= 25 * 3600:
        cle, rare = "verdict_avtr_time_t2", False
    elif max_duree_sec >= 5 * 3600:
        cle, rare = "verdict_avtr_time_t1", False
    else:
        cle, rare = "verdict_avtr_time_base", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_temps_joueur(max_duree_sec, catalogue, langue):
    if max_duree_sec >= 5_000 * 3600:
        cle, rare = "verdict_player_time_egg", True
    elif max_duree_sec >= 1_000 * 3600:
        cle, rare = "verdict_player_time_t4", False
    elif max_duree_sec >= 100 * 3600:
        cle, rare = "verdict_player_time_t3", False
    elif max_duree_sec >= 25 * 3600:
        cle, rare = "verdict_player_time_t2", False
    elif max_duree_sec >= 5 * 3600:
        cle, rare = "verdict_player_time_t1", False
    else:
        cle, rare = "verdict_player_time_base", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_mondes_uniques(uniques, catalogue, langue):
    if uniques >= 10_000:
        cle, rare = "verdict_world_egg", True
    elif uniques >= 2_500:
        cle, rare = "verdict_world_u4", False
    elif uniques >= 500:
        cle, rare = "verdict_world_u3", False
    elif uniques >= 50:
        cle, rare = "verdict_world_u2", False
    elif uniques >= 5:
        cle, rare = "verdict_world_explorer", False
    else:
        cle, rare = "verdict_world_homebody", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_temps_map(max_duree_sec, catalogue, langue):
    if max_duree_sec >= 5_000 * 3600:
        cle, rare = "verdict_map_egg", True
    elif max_duree_sec >= 1_000 * 3600:
        cle, rare = "verdict_map_t4", False
    elif max_duree_sec >= 100 * 3600:
        cle, rare = "verdict_map_t3", False
    elif max_duree_sec >= 25 * 3600:
        cle, rare = "verdict_map_t2", False
    elif max_duree_sec >= 5 * 3600:
        cle, rare = "verdict_map_t1", False
    else:
        cle, rare = "verdict_map_base", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_joueurs(uniques, catalogue, langue):
    if uniques >= 25_000:
        cle, rare = "verdict_player_egg", True
    elif uniques >= 2_500:
        cle, rare = "verdict_player_t5", False
    elif uniques >= 500:
        cle, rare = "verdict_player_t4", False
    elif uniques >= 100:
        cle, rare = "verdict_player_t3", False
    elif uniques >= 15:
        cle, rare = "verdict_player_t2", False
    else:
        cle, rare = "verdict_player_circle", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_interactions(total, catalogue, langue):
    if total >= 25_000:
        cle, rare = "verdict_inter_egg", True
    elif total >= 5_000:
        cle, rare = "verdict_inter_t4", False
    elif total >= 1_000:
        cle, rare = "verdict_inter_t3", False
    elif total >= 200:
        cle, rare = "verdict_inter_t2", False
    else:
        cle, rare = "verdict_inter_calm", False
    return tr(catalogue, langue, f"{cle}_title"), tr(catalogue, langue, cle), rare


def evaluer_verdict_final(data_avtr, data_mondes, data_joueurs, data_inter, catalogue, langue):
    av_uniques = int(data_avtr.get("uniques", 0)) if isinstance(data_avtr, dict) and not data_avtr.get("vide") else 0
    max_map_sec = int(data_mondes.get("max_duree_sec", 0)) if isinstance(data_mondes, dict) and not data_mondes.get("vide") else 0
    j_uniques = int(data_joueurs.get("uniques", 0)) if isinstance(data_joueurs, dict) and not data_joueurs.get("vide") else 0
    inter_total = int(data_inter.get("total", 0)) if isinstance(data_inter, dict) and not data_inter.get("vide") else 0

    intensif = (
        av_uniques >= 500
        or max_map_sec >= 100 * 3600
        or j_uniques >= 2_500
        or inter_total >= 5_000
    )
    if intensif:
        return "storm", tr(catalogue, langue, "rewind_finale_storm")
    return "fireworks", tr(catalogue, langue, "rewind_finale_ok")


def analyser_avatars(hist_avatars, noms_avatars, tags_map, filtre_tag, catalogue, langue, top_n=5):
    if filtre_tag:
        tag_cible = filtre_tag.strip().lower()
        hist_avatars = [
            e for e in hist_avatars
            if tag_cible in [t.lower() for t in tags_map.get(e.get("avatar_id", ""), [])]
        ]

    if not hist_avatars:
        return {
            "actif": True,
            "vide": True,
            "changements": 0,
            "uniques": 0,
            "top_activations": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_avatar_events"),
            "top_tag": None
        }

    limite = top_n if isinstance(top_n, int) and top_n > 0 else 5
    index_inconnus = {}
    avatars_uniques = len({e["avatar_id"] for e in hist_avatars})
    compteur = Counter(e["avatar_id"] for e in hist_avatars)
    durees = calculer_durees_consecutives(hist_avatars, "avatar_id")

    top_act_pairs = compteur.most_common(limite)
    top_dur_pairs = durees.most_common(limite)

    noms_resolus_top = {}
    for avtr_id, _ in top_act_pairs + top_dur_pairs:
        if avtr_id not in noms_resolus_top:
            noms_resolus_top[avtr_id] = obtenir_nom_avatar(
                avtr_id, noms_avatars, index_inconnus, catalogue, langue
            )

    noms_en_doublon = detecter_noms_avatars_en_doublon(noms_resolus_top, noms_avatars)

    top_activations = [
        {
            "avatar_id": avtr_id,
            "nom": formater_nom_avatar_affichage(avtr_id, noms_resolus_top[avtr_id], noms_en_doublon),
            "tags": tags_map.get(avtr_id, []),
            "valeur": nb,
            "label": tr(catalogue, langue, "count_times", n=nb)
        }
        for avtr_id, nb in top_act_pairs
    ]

    top_durees = [
        {
            "avatar_id": avtr_id,
            "nom": formater_nom_avatar_affichage(avtr_id, noms_resolus_top[avtr_id], noms_en_doublon),
            "valeur": sec,
            "label": formater_duree(sec)
        }
        for avtr_id, sec in top_dur_pairs
    ]

    max_duree_avtr = max(durees.values(), default=0)
    verdict_titre, verdict_texte, verdict_rare = evaluer_verdict_avatars(
        avatars_uniques, catalogue, langue
    )
    verdict_temps_titre, verdict_temps_texte, verdict_temps_rare = evaluer_verdict_temps_avatar(
        max_duree_avtr, catalogue, langue
    )

    compteur_tags = Counter()
    for e in hist_avatars:
        for tag in tags_map.get(e["avatar_id"], []):
            compteur_tags[str(tag).lower()] += 1

    top_tag = None
    if compteur_tags:
        t, nb_t = compteur_tags.most_common(1)[0]
        top_tag = f"#{t} ({nb_t}x)"

    return {
        "actif": True,
        "vide": False,
        "changements": len(hist_avatars),
        "uniques": avatars_uniques,
        "max_duree_sec": int(max_duree_avtr),
        "top_activations": top_activations,
        "top_durees": top_durees,
        "verdict": verdict_texte,
        "verdict_titre": verdict_titre,
        "verdict_rare": verdict_rare,
        "verdict_temps": verdict_temps_texte,
        "verdict_temps_titre": verdict_temps_titre,
        "verdict_temps_rare": verdict_temps_rare,
        "top_tag": top_tag
    }


def analyser_mondes(hist_mondes, noms_mondes, catalogue, langue, top_n=5):
    if not hist_mondes:
        return {
            "actif": True,
            "vide": True,
            "entrees": 0,
            "uniques": 0,
            "top_visites": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_world_events")
        }

    limite = top_n if isinstance(top_n, int) and top_n > 0 else 5
    noms_mondes_bruts = {}
    hist_valides = []
    for e in hist_mondes:
        if not isinstance(e, dict):
            continue
        w_id = str(e.get("world_id") or "").strip()
        if not w_id:
            continue
        hist_valides.append(e)
        nom_ev = str(e.get("world_name") or "").strip()
        if nom_ev and nom_ev != "Monde inconnu":
            noms_mondes_bruts[w_id] = nom_ev
        elif w_id not in noms_mondes_bruts:
            noms_mondes_bruts[w_id] = nom_ev or w_id

    if not hist_valides:
        return {
            "actif": True,
            "vide": True,
            "entrees": 0,
            "uniques": 0,
            "top_visites": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_world_events")
        }

    noms_resolus = {
        w_id: obtenir_nom_personnalise(w_id, noms_mondes, nom_brut)
        for w_id, nom_brut in noms_mondes_bruts.items()
    }
    noms_en_doublon = detecter_noms_en_doublon(noms_resolus, noms_mondes)
    mondes_uniques = len(noms_resolus)
    compteur = Counter(e["world_id"] for e in hist_valides)
    durees = calculer_durees_consecutives(hist_valides, "world_id")

    top_visites = [
        {
            "world_id": w_id,
            "nom": formater_nom_affichage(w_id, noms_resolus.get(w_id, w_id), noms_en_doublon, prefixe="wrld_"),
            "valeur": nb,
            "label": tr_pluriel(catalogue, langue, "count_visit_sg", "count_visit_pl", nb)
        }
        for w_id, nb in compteur.most_common(limite)
    ]
    top_durees = [
        {
            "world_id": w_id,
            "nom": formater_nom_affichage(w_id, noms_resolus.get(w_id, w_id), noms_en_doublon, prefixe="wrld_"),
            "valeur": sec,
            "label": formater_duree(sec)
        }
        for w_id, sec in durees.most_common(limite)
    ]

    max_duree_monde = max(durees.values(), default=0)
    verdict_titre, verdict_texte, verdict_rare = evaluer_verdict_mondes_uniques(
        mondes_uniques, catalogue, langue
    )
    verdict_temps_titre, verdict_temps_texte, verdict_temps_rare = evaluer_verdict_temps_map(
        max_duree_monde, catalogue, langue
    )

    return {
        "actif": True,
        "vide": False,
        "entrees": len(hist_valides),
        "uniques": mondes_uniques,
        "max_duree_sec": int(max_duree_monde),
        "top_visites": top_visites,
        "top_durees": top_durees,
        "verdict": verdict_texte,
        "verdict_titre": verdict_titre,
        "verdict_rare": verdict_rare,
        "verdict_temps": verdict_temps_texte,
        "verdict_temps_titre": verdict_temps_titre,
        "verdict_temps_rare": verdict_temps_rare,
    }


def analyser_joueurs(hist_joueurs, noms_joueurs, catalogue, langue, amis_set=None, amis_uniquement=False, top_n=5, hist_pseudos=None):
    amis_actifs = amis_set if isinstance(amis_set, set) else set()
    if amis_uniquement and not amis_actifs:
        return {
            "actif": True,
            "vide": True,
            "amis_liste_vide": True,
            "uniques": 0,
            "croisements_total": 0,
            "top_croisements": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_friends_configured")
        }

    if not hist_joueurs:
        return {
            "actif": True,
            "vide": True,
            "amis_liste_vide": False,
            "uniques": 0,
            "croisements_total": 0,
            "top_croisements": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_player_events")
        }

    limite = top_n if isinstance(top_n, int) and top_n > 0 else 5
    pseudos_par_id = construire_historique_pseudos(hist_joueurs, hist_pseudos)

    pseudos = {}
    croisements = Counter()
    temps_ensemble = Counter()
    entrees_actives = {}
    dernier_dt = None

    for e in hist_joueurs:
        if not isinstance(e, dict):
            continue
        usr_id = str(e.get("user_id") or "").strip()
        if not usr_id:
            continue
        action = e.get("action")
        info_pseudo = pseudos_par_id.get(usr_id, {})
        pseudo_brut = info_pseudo.get("pseudo_actuel") or e.get("username") or usr_id
        anciens_du_joueur = info_pseudo.get("anciens_pseudos") or []
        pseudo_resolu = obtenir_nom_personnalise(usr_id, noms_joueurs, pseudo_brut)

        if amis_uniquement and not est_ami(
            usr_id, pseudo_brut, pseudo_resolu, amis_actifs, anciens_pseudos=anciens_du_joueur
        ):
            continue

        pseudos[usr_id] = pseudo_resolu
        dt = parser_date(e.get("timestamp"))
        if dt and (dernier_dt is None or dt > dernier_dt):
            dernier_dt = dt

        if action == "join":
            croisements[usr_id] += 1
            if dt:
                entrees_actives[usr_id] = dt
        elif action == "leave":
            if dt and usr_id in entrees_actives:
                ecart = (dt - entrees_actives.pop(usr_id)).total_seconds()
                if 0 <= ecart <= ECART_MAX_SEC:
                    temps_ensemble[usr_id] += ecart

    if dernier_dt and entrees_actives:
        for usr_id, dt_join in entrees_actives.items():
            ecart = (dernier_dt - dt_join).total_seconds()
            if 0 <= ecart <= ECART_MAX_SEC:
                temps_ensemble[usr_id] += ecart

    if not croisements and not temps_ensemble:
        return {
            "actif": True,
            "vide": True,
            "amis_liste_vide": False,
            "uniques": 0,
            "croisements_total": 0,
            "top_croisements": [],
            "top_durees": [],
            "verdict": tr(catalogue, langue, "no_player_events")
        }

    noms_en_doublon = detecter_noms_en_doublon(pseudos, noms_joueurs)

    def anciens_pour_affichage(u_id, nom_base):
        anciens = pseudos_par_id.get(u_id, {}).get("anciens_pseudos") or []
        return [p for p in anciens if p != nom_base]

    def construire_item_joueur(u_id, valeur, label):
        info_p = pseudos_par_id.get(u_id, {})
        nom_base = pseudos.get(u_id, u_id)
        pseudo_brut = info_p.get("pseudo_actuel") or nom_base
        anciens = anciens_pour_affichage(u_id, nom_base)
        return {
            "user_id": u_id,
            "nom": formater_nom_affichage(u_id, nom_base, noms_en_doublon, prefixe="usr_"),
            "pseudo_brut": pseudo_brut,
            "anciens_pseudos": anciens,
            "est_ami": est_ami(
                u_id,
                pseudo_brut,
                nom_base,
                amis_actifs,
                anciens_pseudos=info_p.get("anciens_pseudos"),
            ),
            "valeur": valeur,
            "label": label,
        }

    top_croisements = [
        construire_item_joueur(u_id, nb, tr(catalogue, langue, "count_times", n=nb))
        for u_id, nb in croisements.most_common(limite)
    ]
    top_durees = [
        construire_item_joueur(u_id, sec, formater_duree(sec))
        for u_id, sec in temps_ensemble.most_common(limite)
    ]

    croisements_total = sum(croisements.values())
    max_duree_joueur = max(temps_ensemble.values(), default=0)
    if len(croisements) > 0:
        verdict_titre, verdict_texte, verdict_rare = evaluer_verdict_joueurs(
            len(croisements), catalogue, langue
        )
    else:
        verdict_titre, verdict_texte, verdict_rare = "", tr(catalogue, langue, "verdict_player_none"), False
    verdict_temps_titre, verdict_temps_texte, verdict_temps_rare = evaluer_verdict_temps_joueur(
        max_duree_joueur, catalogue, langue
    )

    return {
        "actif": True,
        "vide": False,
        "amis_liste_vide": False,
        "uniques": len(croisements),
        "croisements_total": croisements_total,
        "max_duree_sec": int(max_duree_joueur),
        "top_croisements": top_croisements,
        "top_durees": top_durees,
        "verdict": verdict_texte,
        "verdict_titre": verdict_titre,
        "verdict_rare": verdict_rare,
        "verdict_temps": verdict_temps_texte,
        "verdict_temps_titre": verdict_temps_titre,
        "verdict_temps_rare": verdict_temps_rare,
    }


def construire_texte_brut(titre, data_avtr, data_mondes, data_joueurs, catalogue, langue, data_inter=None):
    out = [f"================ {titre} ================", ""]

    def _ligne_verdict_txt(data):
        titre_v = str(data.get("verdict_titre") or "").strip()
        txt_v = str(data.get("verdict") or "").strip()
        if titre_v:
            tag_r = " [RARE]" if data.get("verdict_rare") else ""
            return f"{tr(catalogue, langue, 'verdict_prefix')} [{titre_v}{tag_r}] {txt_v}"
        return f"{tr(catalogue, langue, 'verdict_prefix')} {txt_v}"

    if data_avtr:
        out.append(f"--- {tr(catalogue, langue, 'sec_avatars').upper()} ---")
        if data_avtr["vide"]:
            out.append(data_avtr["verdict"])
        else:
            out.append(tr(catalogue, langue, "avatar_summary", chgts=data_avtr["changements"], uniques=data_avtr["uniques"]))
            out.append(f"{tr(catalogue, langue, 'top_avatar_act')} :")
            for i, item in enumerate(data_avtr["top_activations"], 1):
                tags_s = f" [{', '.join('#' + t for t in item['tags'])}]" if item["tags"] else ""
                out.append(f"  {i}. {item['nom']}{tags_s} -> {item['label']}")
            if data_avtr["top_durees"]:
                out.append(f"{tr(catalogue, langue, 'top_avatar_dur')} :")
                for item in data_avtr["top_durees"]:
                    out.append(f"  - {item['nom']} : {item['label']}")
            out.append(_ligne_verdict_txt(data_avtr))
            if data_avtr["top_tag"]:
                out.append(tr(catalogue, langue, "dominant_tag", tag=data_avtr["top_tag"]))
        out.append("")

    if data_mondes:
        out.append(f"--- {tr(catalogue, langue, 'sec_mondes').upper()} ---")
        if data_mondes["vide"]:
            out.append(data_mondes["verdict"])
        else:
            out.append(tr(catalogue, langue, "world_summary", entrees=data_mondes["entrees"], uniques=data_mondes["uniques"]))
            out.append(f"{tr(catalogue, langue, 'top_world_visits')} :")
            for i, item in enumerate(data_mondes["top_visites"], 1):
                out.append(f"  {i}. {item['nom']} -> {item['label']}")
            if data_mondes["top_durees"]:
                out.append(f"{tr(catalogue, langue, 'top_world_dur')} :")
                for item in data_mondes["top_durees"]:
                    out.append(f"  - {item['nom']} : {item['label']}")
            out.append(_ligne_verdict_txt(data_mondes))
        out.append("")

    if data_joueurs:
        out.append(f"--- {tr(catalogue, langue, 'sec_joueurs').upper()} ---")
        if data_joueurs["vide"]:
            out.append(data_joueurs["verdict"])
        else:
            total_crois = data_joueurs.get("croisements_total", data_joueurs["uniques"])
            out.append(tr(catalogue, langue, "player_summary", uniques=data_joueurs["uniques"], total=total_crois))
            out.append(f"{tr(catalogue, langue, 'top_player_joins')} :")
            for i, item in enumerate(data_joueurs["top_croisements"], 1):
                aka_s = (
                    f" ({tr(catalogue, langue, 'aka_prefix', noms=', '.join(item['anciens_pseudos']))})"
                    if item.get("anciens_pseudos")
                    else ""
                )
                out.append(f"  {i}. {item['nom']}{aka_s} -> {item['label']}")
            if data_joueurs["top_durees"]:
                out.append(f"{tr(catalogue, langue, 'top_player_dur')} :")
                for item in data_joueurs["top_durees"]:
                    aka_s = (
                        f" ({tr(catalogue, langue, 'aka_prefix', noms=', '.join(item['anciens_pseudos']))})"
                        if item.get("anciens_pseudos")
                        else ""
                    )
                    out.append(f"  - {item['nom']}{aka_s} : {item['label']}")
            out.append(_ligne_verdict_txt(data_joueurs))
        out.append("")

    if data_inter:
        out.append(f"--- {tr(catalogue, langue, 'sec_interactions').upper()} ---")
        if data_inter["vide"]:
            out.append(data_inter["verdict"])
        else:
            out.append(tr(catalogue, langue, "interaction_summary", total=data_inter["total"], cibles=data_inter["uniques"]))
            out.append(f"{tr(catalogue, langue, 'top_inter_actions')} :")
            for i, item in enumerate(data_inter["top_actions"], 1):
                out.append(f"  {i}. {item['nom']} -> {item['label']}")
            if data_inter["top_cibles"]:
                out.append(f"{tr(catalogue, langue, 'top_inter_targets')} :")
                for i, item in enumerate(data_inter["top_cibles"], 1):
                    out.append(f"  {i}. {item['nom']} -> {item['label']}")
            out.append(_ligne_verdict_txt(data_inter))
        out.append("")

    return "\n".join(out).rstrip() + "\n"


def obtenir_lien_entite(item):
    avtr_id = str(item.get("avatar_id") or "").strip()
    if avtr_id:
        return f"https://vrchat.com/home/avatar/{quote(avtr_id, safe='')}", avtr_id

    wrld_id = str(item.get("world_id") or "").strip()
    if wrld_id:
        return f"https://vrchat.com/home/world/{quote(wrld_id, safe='')}", wrld_id

    usr_id = str(item.get("user_id") or "").strip()
    if usr_id:
        return f"https://vrchat.com/home/user/{quote(usr_id, safe='')}", usr_id

    return None, None


def generer_barres_html(items, catalogue, langue, couleur_classe="c-purple", afficher_favoris=False):
    if not items:
        return f'<p class="muted">{html.escape(tr(catalogue, langue, "no_duration_data"))}</p>'
    max_val = max((it["valeur"] for it in items), default=1) or 1
    blocs = []
    for idx, it in enumerate(items, 1):
        pct = max(6, int((it["valeur"] / max_val) * 100))
        nom = html.escape(str(it["nom"]))
        anciens = [str(p).strip() for p in (it.get("anciens_pseudos") or []) if str(p).strip()]
        url_entite, entite_id = obtenir_lien_entite(it)
        if url_entite:
            titre_lien = entite_id
            if anciens:
                titre_lien = f"{entite_id} — {tr(catalogue, langue, 'prev_pseudos_title', noms=', '.join(anciens))}"
            nom_html = (
                f'<a class="avatar-link entity-link" href="{html.escape(url_entite, quote=True)}" '
                f'target="_blank" rel="noopener noreferrer" '
                f'title="{html.escape(titre_lien, quote=True)}">{nom}</a>'
            )
        else:
            nom_html = nom
        aka_html = ""
        if anciens:
            aka_txt = tr(catalogue, langue, "aka_prefix", noms=", ".join(anciens))
            aka_html = f' <span class="aka">({html.escape(aka_txt)})</span>'
        fav_html = ""
        usr_id = str(it.get("user_id") or "").strip()
        if afficher_favoris and usr_id:
            est_fav = bool(it.get("est_ami", False))
            pseudo_brut = str(it.get("pseudo_brut") or it.get("nom") or usr_id).strip()
            fav_title = tr(catalogue, langue, "fav_remove_title" if est_fav else "fav_add_title")
            fav_cls = "fav-btn active" if est_fav else "fav-btn"
            fav_sym = "★" if est_fav else "☆"
            fav_html = (
                f'<button type="button" class="{fav_cls}" '
                f'data-user-id="{html.escape(usr_id, quote=True)}" '
                f'data-username="{html.escape(pseudo_brut, quote=True)}" '
                f'aria-pressed="{"true" if est_fav else "false"}" '
                f'title="{html.escape(fav_title, quote=True)}" '
                f'onclick="basculerAmi(this)">{fav_sym}</button>'
            )
        label = html.escape(str(it["label"]))
        tags_html = ""
        if it.get("tags"):
            tags_html = " " + "".join(f'<span class="tag">#{html.escape(str(t))}</span>' for t in it["tags"])
        blocs.append(f"""
        <div class="bar-row">
          <div class="bar-head">
            <span class="rank">#{idx}</span>
            {fav_html}
            <span class="name">{nom_html}{aka_html}{tags_html}</span>
            <span class="val">{label}</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill {couleur_classe}" data-pct="{pct}" style="width: {pct}%;"></div>
          </div>
        </div>""")
    return "\n".join(blocs)


def generer_variables_theme_css():
    return _charger_template("theme.css").rstrip("\n")

def _construire_carte_kpi(label, chiffre, sous_ligne, ratio_txt, pct_jauge, accent=False):
    pct = max(0, min(100, int(pct_jauge)))
    cls_fill = "kpi-meter-fill is-accent" if accent else "kpi-meter-fill"
    return f"""      <div class="kpi">
        <div class="kpi-head">
          <span class="kpi-label">{html.escape(str(label))}</span>
          <span class="kpi-ratio">{html.escape(str(ratio_txt))}</span>
        </div>
        <strong class="kpi-num">{html.escape(str(chiffre))}</strong>
        <p class="kpi-sub" title="{html.escape(str(sous_ligne), quote=True)}">{html.escape(str(sous_ligne))}</p>
        <div class="kpi-meter"><div class="{cls_fill}" style="width: {pct}%;"></div></div>
      </div>"""


def construire_html_visuel(titre_periode, data_avtr, data_mondes, data_joueurs, catalogue, langue, rewind_dispo, config, data_inter=None, nb_amis=0, etat_rewind=None):
    date_gen = datetime.now().strftime("%d/%m/%Y %H:%M")
    disabled_txt = tr(catalogue, langue, "disabled")
    empty_ratio = tr(catalogue, langue, "kpi_empty_ratio")

    if data_avtr:
        av_u, av_c = data_avtr["uniques"], data_avtr["changements"]
        av_pct = round((av_u / av_c) * 100) if av_c > 0 else 0
        kpi_avatars_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_avatars_label"),
            av_u,
            tr_pluriel(catalogue, langue, "kpi_swaps_sg", "kpi_swaps_pl", av_c),
            tr(catalogue, langue, "kpi_variety_ratio", pct=av_pct) if av_c > 0 else empty_ratio,
            av_pct,
            accent=True,
        )
    else:
        kpi_avatars_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_avatars_label"), "—", disabled_txt, empty_ratio, 0
        )

    if data_mondes:
        m_u, m_e = data_mondes["uniques"], data_mondes["entrees"]
        m_pct = round((m_u / m_e) * 100) if m_e > 0 else 0
        m_moy = formater_decimal_court(m_e / m_u, langue) if m_u > 0 else None
        kpi_mondes_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_mondes_label"),
            m_u,
            tr_pluriel(catalogue, langue, "kpi_visits_sg", "kpi_visits_pl", m_e),
            tr(catalogue, langue, "kpi_avg_per_world", moy=m_moy) if m_moy else empty_ratio,
            m_pct,
        )
    else:
        kpi_mondes_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_mondes_label"), "—", disabled_txt, empty_ratio, 0
        )

    if data_joueurs:
        j_u = data_joueurs["uniques"]
        j_tot = data_joueurs.get("croisements_total", j_u)
        j_pct = round((j_u / j_tot) * 100) if j_tot > 0 else 0
        j_moy = formater_decimal_court(j_tot / j_u, langue) if j_u > 0 else None
        kpi_joueurs_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_joueurs_label"),
            j_u,
            tr_pluriel(catalogue, langue, "kpi_encounters_sg", "kpi_encounters_pl", j_tot),
            tr(catalogue, langue, "kpi_avg_short", moy=j_moy) if j_moy else empty_ratio,
            j_pct,
        )
    else:
        kpi_joueurs_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_joueurs_label"), "—", disabled_txt, empty_ratio, 0
        )

    if data_inter:
        i_tot, i_u = data_inter["total"], data_inter["uniques"]
        i_pct = round((i_u / i_tot) * 100) if i_tot > 0 else 0
        kpi_inter_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_interactions_label"),
            i_tot,
            tr_pluriel(catalogue, langue, "kpi_targets_sg", "kpi_targets_pl", i_u),
            tr(catalogue, langue, "kpi_distinct_ratio", pct=i_pct) if i_tot > 0 else empty_ratio,
            i_pct,
        )
    else:
        kpi_inter_card = _construire_carte_kpi(
            tr(catalogue, langue, "kpi_interactions_label"), "—", disabled_txt, empty_ratio, 0
        )

    sections = []

    if data_avtr:
        contenu_avtr = f'<p class="muted">{html.escape(data_avtr["verdict"])}</p>' if data_avtr["vide"] else f"""
        <div class="two-cols">
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_avatar_act"))}</h3>
            {generer_barres_html(data_avtr["top_activations"], catalogue, langue, "c-purple")}
          </div>
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_avatar_dur"))}</h3>
            {generer_barres_html(data_avtr["top_durees"], catalogue, langue, "c-cyan")}
          </div>
        </div>"""
        sections.append(f'<section class="card" data-cat="avatars"><h2>{html.escape(tr(catalogue, langue, "sec_avatars"))}</h2>{contenu_avtr}</section>')

    if data_mondes:
        contenu_mondes = f'<p class="muted">{html.escape(data_mondes["verdict"])}</p>' if data_mondes["vide"] else f"""
        <div class="two-cols">
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_world_visits"))}</h3>
            {generer_barres_html(data_mondes["top_visites"], catalogue, langue, "c-green")}
          </div>
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_world_dur"))}</h3>
            {generer_barres_html(data_mondes["top_durees"], catalogue, langue, "c-cyan")}
          </div>
        </div>"""
        sections.append(f'<section class="card" data-cat="mondes"><h2>{html.escape(tr(catalogue, langue, "sec_mondes"))}</h2>{contenu_mondes}</section>')

    if data_joueurs:
        if data_joueurs["vide"] and data_joueurs.get("amis_liste_vide"):
            contenu_joueurs = f"""
        <div class="empty-friends-box">
          <p class="empty-friends-title">{html.escape(data_joueurs["verdict"])}</p>
          <p class="muted">{html.escape(tr(catalogue, langue, "empty_friends_hint"))}</p>
          <div class="empty-friends-actions">
            <button type="button" class="btn-secondary" onclick="desactiverFiltreAmis()">{html.escape(tr(catalogue, langue, "btn_show_all_players"))}</button>
            <button type="button" class="btn-secondary" onclick="ouvrirModalAmis()">{html.escape(tr(catalogue, langue, "btn_manage_friends_short"))}</button>
          </div>
        </div>"""
        elif data_joueurs["vide"]:
            contenu_joueurs = f'<p class="muted">{html.escape(data_joueurs["verdict"])}</p>'
        else:
            contenu_joueurs = f"""
        <div class="two-cols">
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_player_joins"))}</h3>
            {generer_barres_html(data_joueurs["top_croisements"], catalogue, langue, "c-amber", afficher_favoris=True)}
          </div>
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_player_dur"))}</h3>
            {generer_barres_html(data_joueurs["top_durees"], catalogue, langue, "c-purple", afficher_favoris=True)}
          </div>
        </div>"""
        sections.append(f'<section class="card" data-cat="joueurs"><h2>{html.escape(tr(catalogue, langue, "sec_joueurs"))}</h2>{contenu_joueurs}</section>')

    if data_inter:
        contenu_inter = f'<p class="muted">{html.escape(data_inter["verdict"])}</p>' if data_inter["vide"] else f"""
        <div class="two-cols">
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_inter_actions"))}</h3>
            {generer_barres_html(data_inter["top_actions"], catalogue, langue, "c-rose")}
          </div>
          <div>
            <h3>{html.escape(tr(catalogue, langue, "top_inter_targets"))}</h3>
            {generer_barres_html(data_inter["top_cibles"], catalogue, langue, "c-cyan")}
          </div>
        </div>"""
        sections.append(f'<section class="card" data-cat="interactions"><h2>{html.escape(tr(catalogue, langue, "sec_interactions"))}</h2>{contenu_inter}</section>')

    etat_rw = etat_rewind if isinstance(etat_rewind, dict) else evaluer_fenetre_rewind(config)
    if rewind_dispo:
        rw_title = (
            f' title="{html.escape(tr(catalogue, langue, "rewind_test_badge_title"), quote=True)}"'
            if etat_rw.get("force_unlock")
            else ""
        )
        bouton_rewind = f'<a class="btn-rewind" href="rewind_interactif.html"{rw_title}>Rewind</a>'
    else:
        proch = etat_rw.get("prochaine_fenetre") or {}
        d_deb = formater_date_fenetre(proch.get("debut", ""), langue)
        d_fin = formater_date_fenetre(proch.get("fin", ""), langue)
        badge_txt = tr(catalogue, langue, "rewind_locked_badge", debut=d_deb, fin=d_fin)
        badge_title = tr(catalogue, langue, "rewind_window_badge_title", debut=d_deb, fin=d_fin)
        bouton_rewind = (
            f'<span class="badge-rewind-locked" title="{html.escape(badge_title, quote=True)}">'
            f'{html.escape(badge_txt)}</span>'
        )
    periode_actuelle = config.get("periode") or ""
    amis_uniquement_actuel = bool(config.get("amis_uniquement", False))
    val_top_n = config.get("top_n", 5)
    top_n_actuel = int(val_top_n) if isinstance(val_top_n, (int, float)) and not isinstance(val_top_n, bool) and int(val_top_n) > 0 else 5

    i18n_payload = {
        "friends_count_badge": tr(catalogue, langue, "friends_count_badge", n="{n}"),
        "fav_add_title": tr(catalogue, langue, "fav_add_title"),
        "fav_remove_title": tr(catalogue, langue, "fav_remove_title"),
        "fav_added_status": tr(catalogue, langue, "fav_added_status", n="{n}"),
        "fav_removed_status": tr(catalogue, langue, "fav_removed_status", n="{n}"),
        "vrcx_importing": tr(catalogue, langue, "vrcx_importing"),
        "vrcx_imported_status": tr(catalogue, langue, "vrcx_imported_status", ajoutes="{ajoutes}", total="{total}"),
        "vrcx_not_found_status": tr(catalogue, langue, "vrcx_not_found_status"),
        "vrc_btn_sync": tr(catalogue, langue, "vrc_btn_sync"),
        "vrc_btn_verify_2fa": tr(catalogue, langue, "vrc_btn_verify_2fa"),
        "vrc_syncing": tr(catalogue, langue, "vrc_syncing"),
        "vrc_2fa_prompt": tr(catalogue, langue, "vrc_2fa_prompt"),
        "vrc_synced_status": tr(catalogue, langue, "vrc_synced_status", ajoutes="{ajoutes}", total="{total}"),
        "steamvr_btn_on": tr(catalogue, langue, "steamvr_btn_on"),
        "steamvr_btn_off": tr(catalogue, langue, "steamvr_btn_off"),
        "steamvr_btn_moved": tr(catalogue, langue, "steamvr_btn_moved"),
        "steamvr_btn_unavail": tr(catalogue, langue, "steamvr_btn_unavail"),
        "steamvr_status_on": tr(catalogue, langue, "steamvr_status_on"),
        "steamvr_status_off": tr(catalogue, langue, "steamvr_status_off"),
        "update_badge_label": tr(catalogue, langue, "update_badge_label", version="{version}"),
        "btn_manage_friends": tr(catalogue, langue, "btn_manage_friends", n="{n}"),
        "vrc_2fa_label_totp": tr(catalogue, langue, "vrc_2fa_label_totp"),
        "vrc_2fa_label_otp": tr(catalogue, langue, "vrc_2fa_label_otp"),
        "vrc_2fa_label_emailotp": tr(catalogue, langue, "vrc_2fa_label_emailotp"),
        "scan_logs_running": tr(catalogue, langue, "scan_logs_running"),
        "scan_logs_entry_sg": tr(catalogue, langue, "scan_logs_entry_sg", n="{n}"),
        "scan_logs_entry_pl": tr(catalogue, langue, "scan_logs_entry_pl", n="{n}"),
        "scan_logs_file_sg": tr(catalogue, langue, "scan_logs_file_sg", n="{n}"),
        "scan_logs_file_pl": tr(catalogue, langue, "scan_logs_file_pl", n="{n}"),
        "scan_logs_added": tr(catalogue, langue, "scan_logs_added", entries="{entries}", files="{files}"),
        "scan_logs_no_new": tr(catalogue, langue, "scan_logs_no_new", files="{files}"),
        "scan_logs_uptodate": tr(catalogue, langue, "scan_logs_uptodate", files="{files}"),
        "scan_logs_none_found": tr(catalogue, langue, "scan_logs_none_found"),
    }

    def esc(cle, quote=False, **kw):
        return html.escape(tr(catalogue, langue, cle, **kw), quote=quote)

    return _rendre_template("dashboard.html", {
        "LANG": html.escape(langue),
        "TITRE_PERIODE": html.escape(titre_periode),
        "THEME_CSS": generer_variables_theme_css(),
        "GENERATED_ON": esc("generated_on", date=date_gen),
        "PERIOD_BADGE": esc("period_badge", periode=titre_periode),
        "BOUTON_REWIND": bouton_rewind,
        "BTN_HELP_TITLE": esc("btn_help_title", quote=True),
        "CFG_LANG_LABEL": esc("cfg_lang_label"),
        "LANG_FR_SELECTED": "selected" if langue == "fr" else "",
        "LANG_EN_SELECTED": "selected" if langue == "en" else "",
        "CFG_PERIOD_LABEL": esc("cfg_period_label"),
        "PERIODE_VAL": html.escape(periode_actuelle, quote=True),
        "CFG_PERIOD_PLACEHOLDER": esc("cfg_period_placeholder", quote=True),
        "CFG_TOPN_LABEL": esc("cfg_topn_label"),
        "TOPN_VAL": str(top_n_actuel),
        "AMIS_CHECKED": "checked" if amis_uniquement_actuel else "",
        "CFG_FRIENDS_ONLY": esc("cfg_friends_only"),
        "CFG_APPLY": esc("cfg_apply"),
        "BTN_MANAGE_FRIENDS": esc("btn_manage_friends", n=nb_amis),
        "BTN_SCAN_LOGS_TITLE": esc("btn_scan_logs_title", quote=True),
        "BTN_SCAN_LOGS": esc("btn_scan_logs"),
        "BTN_SNAPSHOT_VIEWER_TITLE": esc("btn_open_snapshot_viewer_title", quote=True),
        "BTN_SNAPSHOT_VIEWER": esc("btn_open_snapshot_viewer"),
        "REWIND_ETAT_JSON": _json_pour_script(etat_rw),
        "KPI_AVATARS": kpi_avatars_card,
        "KPI_MONDES": kpi_mondes_card,
        "KPI_JOUEURS": kpi_joueurs_card,
        "KPI_INTER": kpi_inter_card,
        "TAB_ALL": esc("tab_all"),
        "TAB_AVATARS": esc("tab_avatars"),
        "TAB_MONDES": esc("tab_mondes"),
        "TAB_JOUEURS": esc("tab_joueurs"),
        "TAB_INTERACTIONS": esc("tab_interactions"),
        "SECTIONS_HTML": "".join(sections),
        "HELP_MODAL_TITLE": esc("help_modal_title"),
        "HELP_MANUAL_TITLE": esc("help_manual_title"),
        "HELP_MANUAL_DESC": esc("help_manual_desc"),
        "HELP_REALTIME_TITLE": esc("help_realtime_title"),
        "HELP_REALTIME_DESC": esc("help_realtime_desc"),
        "HELP_FILTERS_TITLE": esc("help_filters_title"),
        "HELP_FILTERS_DESC": esc("help_filters_desc"),
        "BTN_CLOSE": esc("btn_close"),
        "FRIENDS_MODAL_TITLE": esc("friends_modal_title"),
        "FRIENDS_COUNT_BADGE": esc("friends_count_badge", n=nb_amis),
        "FRIENDS_OPT_MANUAL_TITLE": esc("friends_opt_manual_title"),
        "FRIENDS_OPT_MANUAL_DESC": esc("friends_opt_manual_desc"),
        "FRIENDS_OPT_VRCX_TITLE": esc("friends_opt_vrcx_title"),
        "FRIENDS_OPT_VRCX_DESC": esc("friends_opt_vrcx_desc"),
        "BTN_IMPORT_VRCX": esc("btn_import_vrcx"),
        "BTN_PICK_SQLITE_TITLE": esc("btn_pick_sqlite_title", quote=True),
        "BTN_PICK_SQLITE_FULL": esc("btn_pick_sqlite_full"),
        "FRIENDS_OPT_API_TITLE": esc("friends_opt_api_title"),
        "FRIENDS_OPT_API_DESC": esc("friends_opt_api_desc"),
        "BTN_SYNC_VRCHAT": esc("btn_sync_vrchat"),
        "VRC_MODAL_TITLE": esc("vrc_modal_title"),
        "VRC_MODAL_WARNING": esc("vrc_modal_warning"),
        "VRC_LABEL_USER": esc("vrc_label_user"),
        "VRC_LABEL_PASS": esc("vrc_label_pass"),
        "VRC_LABEL_2FA_METHOD": esc("vrc_label_2fa_method"),
        "VRC_2FA_TOTP": esc("vrc_2fa_label_totp"),
        "VRC_2FA_EMAILOTP": esc("vrc_2fa_label_emailotp"),
        "VRC_2FA_OTP": esc("vrc_2fa_label_otp"),
        "VRC_LABEL_2FA_CODE": esc("vrc_label_2fa_code"),
        "VRC_BTN_CANCEL": esc("vrc_btn_cancel"),
        "VRC_BTN_SYNC": esc("vrc_btn_sync"),
        "I18N_JSON": _json_pour_script(i18n_payload),
    })

SNAPSHOT_SCHEMA = "vrcrewind.snapshot.v1"


def _sanitiser_texte_snapshot(val, max_len=120):
    texte = str(val or "").replace("\r", " ").replace("\n", " ").strip()
    return texte[:max_len]


def _sanitiser_top_items(items, limite=5, anonymiser=False, masque_map=None, catalogue=None, langue="fr"):
    sortie = []
    for item in (items or [])[:limite]:
        if not isinstance(item, dict):
            continue
        nom_brut = _sanitiser_texte_snapshot(item.get("nom", ""), max_len=96)
        if anonymiser and masque_map is not None:
            cle = str(item.get("user_id") or nom_brut).strip().lower()
            if cle not in masque_map:
                masque_map[cle] = tr(catalogue, langue, "rewind_masked_player", n=len(masque_map) + 1)
            nom = masque_map[cle]
        else:
            nom = nom_brut
        try:
            valeur = max(0, int(item.get("valeur", 0)))
        except (TypeError, ValueError):
            valeur = 0
        sortie.append({
            "name": nom,
            "value": valeur,
            "label": _sanitiser_texte_snapshot(item.get("label", ""), max_len=48),
        })
    return sortie


def construire_snapshot_rewind(titre_periode, data_avtr, data_mondes, data_joueurs, data_inter, catalogue, langue, anonymiser=False):
    finale_mode, finale_texte = evaluer_verdict_final(
        data_avtr, data_mondes, data_joueurs, data_inter, catalogue, langue
    )
    masque_joueurs = {} if anonymiser else None

    if data_avtr:
        bloc_avtr = {
            "enabled": True,
            "empty": bool(data_avtr.get("vide", True)),
            "unique": int(data_avtr.get("uniques", 0) or 0),
            "swaps": int(data_avtr.get("changements", 0) or 0),
            "top_activations": _sanitiser_top_items(data_avtr.get("top_activations"), limite=5),
            "top_durations": _sanitiser_top_items(data_avtr.get("top_durees"), limite=5),
            "verdict_title": _sanitiser_texte_snapshot(data_avtr.get("verdict_titre", ""), 80),
            "verdict": _sanitiser_texte_snapshot(data_avtr.get("verdict", ""), 240),
            "verdict_rare": bool(data_avtr.get("verdict_rare", False)),
            "verdict_time_title": _sanitiser_texte_snapshot(data_avtr.get("verdict_temps_titre", ""), 80),
            "verdict_time": _sanitiser_texte_snapshot(data_avtr.get("verdict_temps", ""), 240),
            "verdict_time_rare": bool(data_avtr.get("verdict_temps_rare", False)),
        }
    else:
        bloc_avtr = {"enabled": False, "empty": True, "unique": 0, "swaps": 0, "top_activations": [], "top_durations": []}

    if data_mondes:
        bloc_mondes = {
            "enabled": True,
            "empty": bool(data_mondes.get("vide", True)),
            "unique": int(data_mondes.get("uniques", 0) or 0),
            "visits": int(data_mondes.get("entrees", 0) or 0),
            "top_visits": _sanitiser_top_items(data_mondes.get("top_visites"), limite=5),
            "top_durations": _sanitiser_top_items(data_mondes.get("top_durees"), limite=5),
            "verdict_title": _sanitiser_texte_snapshot(data_mondes.get("verdict_titre", ""), 80),
            "verdict": _sanitiser_texte_snapshot(data_mondes.get("verdict", ""), 240),
            "verdict_rare": bool(data_mondes.get("verdict_rare", False)),
            "verdict_time_title": _sanitiser_texte_snapshot(data_mondes.get("verdict_temps_titre", ""), 80),
            "verdict_time": _sanitiser_texte_snapshot(data_mondes.get("verdict_temps", ""), 240),
            "verdict_time_rare": bool(data_mondes.get("verdict_temps_rare", False)),
        }
    else:
        bloc_mondes = {"enabled": False, "empty": True, "unique": 0, "visits": 0, "top_visits": [], "top_durations": []}

    if data_joueurs:
        bloc_joueurs = {
            "enabled": True,
            "empty": bool(data_joueurs.get("vide", True)),
            "unique": int(data_joueurs.get("uniques", 0) or 0),
            "encounters": int(data_joueurs.get("croisements_total", data_joueurs.get("uniques", 0)) or 0),
            "top_encounters": _sanitiser_top_items(
                data_joueurs.get("top_croisements"),
                limite=5,
                anonymiser=anonymiser,
                masque_map=masque_joueurs,
                catalogue=catalogue,
                langue=langue,
            ),
            "top_durations": _sanitiser_top_items(
                data_joueurs.get("top_durees"),
                limite=5,
                anonymiser=anonymiser,
                masque_map=masque_joueurs,
                catalogue=catalogue,
                langue=langue,
            ),
            "verdict_title": _sanitiser_texte_snapshot(data_joueurs.get("verdict_titre", ""), 80),
            "verdict": _sanitiser_texte_snapshot(data_joueurs.get("verdict", ""), 240),
            "verdict_rare": bool(data_joueurs.get("verdict_rare", False)),
            "verdict_time_title": _sanitiser_texte_snapshot(data_joueurs.get("verdict_temps_titre", ""), 80),
            "verdict_time": _sanitiser_texte_snapshot(data_joueurs.get("verdict_temps", ""), 240),
            "verdict_time_rare": bool(data_joueurs.get("verdict_temps_rare", False)),
        }
    else:
        bloc_joueurs = {"enabled": False, "empty": True, "unique": 0, "encounters": 0, "top_encounters": [], "top_durations": []}

    if data_inter:
        bloc_inter = {
            "enabled": True,
            "empty": bool(data_inter.get("vide", True)),
            "total": int(data_inter.get("total", 0) or 0),
            "targets": int(data_inter.get("uniques", 0) or 0),
            "top_actions": _sanitiser_top_items(data_inter.get("top_actions"), limite=5),
            "verdict_title": _sanitiser_texte_snapshot(data_inter.get("verdict_titre", ""), 80),
            "verdict": _sanitiser_texte_snapshot(data_inter.get("verdict", ""), 240),
            "verdict_rare": bool(data_inter.get("verdict_rare", False)),
        }
    else:
        bloc_inter = {"enabled": False, "empty": True, "total": 0, "targets": 0, "top_actions": []}

    return {
        "schema": SNAPSHOT_SCHEMA,
        "app_version": APP_VERSION,
        "exported_at": date.today().isoformat(),
        "lang": "en" if str(langue).lower().startswith("en") else "fr",
        "period": _sanitiser_texte_snapshot(titre_periode, 80),
        "anonymized": bool(anonymiser),
        "summary": {
            "avatars": bloc_avtr,
            "worlds": bloc_mondes,
            "players": bloc_joueurs,
            "interactions": bloc_inter,
        },
        "finale": {
            "mode": finale_mode if finale_mode in ("fireworks", "storm") else "fireworks",
            "text": _sanitiser_texte_snapshot(finale_texte, 160),
        },
    }


def valider_snapshot_rewind(data):
    if not isinstance(data, dict):
        return False
    if data.get("schema") != SNAPSHOT_SCHEMA:
        return False
    summary = data.get("summary")
    finale = data.get("finale")
    if not isinstance(summary, dict) or not isinstance(finale, dict):
        return False
    for cle in ("avatars", "worlds", "players", "interactions"):
        bloc = summary.get(cle)
        if not isinstance(bloc, dict) or not isinstance(bloc.get("enabled"), bool):
            return False
    if finale.get("mode") not in ("fireworks", "storm"):
        return False
    return True


def construire_lecteur_snapshot(catalogue, langue):
    def esc(cle, quote=False, **kw):
        return html.escape(tr(catalogue, langue, cle, **kw), quote=quote)

    viewer_i18n = {
        "slide_of": tr(catalogue, langue, "rewind_slide_of", cur="{cur}", total="{total}"),
        "btn_next": tr(catalogue, langue, "rewind_btn_next"),
        "btn_finish": tr(catalogue, langue, "rewind_btn_finish"),
        "end_eyebrow": tr(catalogue, langue, "rewind_end_eyebrow"),
        "end_title": tr(catalogue, langue, "rewind_end_title"),
        "end_sub": tr(catalogue, langue, "rewind_end_sub", avatars="{avatars}", mondes="{mondes}", joueurs="{joueurs}"),
        "intro_title": tr(catalogue, langue, "rewind_intro_title"),
        "intro_sub": tr(catalogue, langue, "rewind_intro_sub", periode="{periode}", date_loc="", date_cible=""),
        "disabled": tr(catalogue, langue, "disabled"),
        "kpi_avatars_label": tr(catalogue, langue, "kpi_avatars_label"),
        "kpi_mondes_label": tr(catalogue, langue, "kpi_mondes_label"),
        "kpi_joueurs_label": tr(catalogue, langue, "kpi_joueurs_label"),
        "kpi_interactions_label": tr(catalogue, langue, "kpi_interactions_label"),
        "kpi_swaps_sg": tr(catalogue, langue, "kpi_swaps_sg", n="{n}"),
        "kpi_swaps_pl": tr(catalogue, langue, "kpi_swaps_pl", n="{n}"),
        "kpi_visits_sg": tr(catalogue, langue, "kpi_visits_sg", n="{n}"),
        "kpi_visits_pl": tr(catalogue, langue, "kpi_visits_pl", n="{n}"),
        "kpi_encounters_sg": tr(catalogue, langue, "kpi_encounters_sg", n="{n}"),
        "kpi_encounters_pl": tr(catalogue, langue, "kpi_encounters_pl", n="{n}"),
        "kpi_targets_sg": tr(catalogue, langue, "kpi_targets_sg", n="{n}"),
        "kpi_targets_pl": tr(catalogue, langue, "kpi_targets_pl", n="{n}"),
        "sec_avatars": tr(catalogue, langue, "sec_avatars"),
        "sec_joueurs": tr(catalogue, langue, "sec_joueurs"),
        "sec_interactions": tr(catalogue, langue, "sec_interactions"),
        "top_avatar_act": tr(catalogue, langue, "top_avatar_act"),
        "rewind_avtr_swaps_label": tr(catalogue, langue, "rewind_avtr_swaps_label"),
        "rewind_avtr_uniques_badge": tr(catalogue, langue, "rewind_avtr_uniques_badge", n="{n}"),
        "rewind_avtr_time_eyebrow": tr(catalogue, langue, "rewind_avtr_time_eyebrow"),
        "rewind_avtr_time_title": tr(catalogue, langue, "rewind_avtr_time_title"),
        "rewind_worlds_discovered_eyebrow": tr(catalogue, langue, "rewind_worlds_discovered_eyebrow"),
        "rewind_worlds_discovered_title": tr(catalogue, langue, "rewind_worlds_discovered_title"),
        "rewind_worlds_discovered_label": tr(catalogue, langue, "rewind_worlds_discovered_label"),
        "rewind_worlds_visits_label": tr(catalogue, langue, "rewind_worlds_visits_label"),
        "rewind_map_time_eyebrow": tr(catalogue, langue, "rewind_map_time_eyebrow"),
        "rewind_map_time_title": tr(catalogue, langue, "rewind_map_time_title"),
        "top_player_joins": tr(catalogue, langue, "top_player_joins"),
        "rewind_player_time_eyebrow": tr(catalogue, langue, "rewind_player_time_eyebrow"),
        "rewind_player_time_title": tr(catalogue, langue, "rewind_player_time_title"),
        "top_inter_actions": tr(catalogue, langue, "top_inter_actions"),
        "verdict_rare_badge": tr(catalogue, langue, "verdict_rare_badge"),
        "masked_player": tr(catalogue, langue, "rewind_masked_player", n="{n}"),
        "export_ready": tr(catalogue, langue, "rewind_export_ready", w="{w}", h="{h}"),
        "export_saving": tr(catalogue, langue, "rewind_export_saving"),
        "export_saved_path": tr(catalogue, langue, "rewind_export_saved_path", path="{path}"),
        "export_browser_started": tr(catalogue, langue, "rewind_export_browser_started", name="{name}"),
        "export_failed": tr(catalogue, langue, "rewind_export_failed", error="{error}"),
        "export_open_folder_err": tr(catalogue, langue, "rewind_export_open_folder_err", error="{error}"),
        "export_downloaded": tr(catalogue, langue, "rewind_export_downloaded"),
        "card_footer": tr(catalogue, langue, "rewind_card_footer"),
        "card_shared_badge": tr(catalogue, langue, "rewind_card_shared_badge"),
        "card_top_avatars": tr(catalogue, langue, "rewind_card_top_avatars"),
        "card_top_worlds": tr(catalogue, langue, "rewind_card_top_worlds"),
        "card_top_players": tr(catalogue, langue, "rewind_card_top_players"),
        "card_top_interactions": tr(catalogue, langue, "rewind_card_top_interactions"),
        "anonymized_badge": tr(catalogue, langue, "viewer_anonymized_badge"),
        "invalid_snapshot": tr(catalogue, langue, "viewer_invalid_snapshot"),
        "file_too_large": tr(catalogue, langue, "viewer_file_too_large"),
        "source_fragment": tr(catalogue, langue, "viewer_source_fragment"),
        "source_file": tr(catalogue, langue, "viewer_source_file", name="{name}"),
        "btn_restart": tr(catalogue, langue, "rewind_btn_restart"),
        "btn_export_png": tr(catalogue, langue, "rewind_btn_export_png"),
    }

    return _rendre_template("rewind_viewer.html", {
        "LANG": html.escape(langue),
        "THEME_CSS": generer_variables_theme_css(),
        "VIEWER_TITLE": esc("viewer_title"),
        "VIEWER_SUBTITLE": esc("viewer_subtitle"),
        "VIEWER_DROP_TITLE": esc("viewer_drop_title"),
        "VIEWER_DROP_OR": esc("viewer_drop_or"),
        "VIEWER_BTN_PICK_FILE": esc("viewer_btn_pick_file"),
        "VIEWER_BTN_LOAD_ANOTHER": esc("viewer_btn_load_another"),
        "VIEWER_LOCAL_LIMIT": esc("viewer_local_limit"),
        "BTN_PREV": esc("rewind_btn_prev"),
        "BTN_NEXT": esc("rewind_btn_next"),
        "BTN_DASHBOARD": esc("rewind_btn_dashboard"),
        "BTN_EXPORT_PNG": esc("rewind_btn_export_png"),
        "EXPORT_MODAL_TITLE": esc("rewind_export_modal_title"),
        "EXPORT_MASK_NAMES": esc("rewind_export_mask_names"),
        "EXPORT_DOWNLOAD_PNG": esc("rewind_export_download_png"),
        "EXPORT_CHOOSE_PATH": esc("rewind_export_choose_path"),
        "EXPORT_OPEN_FOLDER": esc("rewind_export_open_folder"),
        "BTN_CLOSE": esc("btn_close"),
        "CARD_SHARED_BADGE": esc("rewind_card_shared_badge"),
        "VIEWER_I18N_JSON": _json_pour_script(viewer_i18n),
    })


def construire_rewind_interactif(titre_periode, data_avtr, data_mondes, data_joueurs, catalogue, langue, date_loc, date_cible, data_inter=None):
    slides = []
    disabled_txt = tr(catalogue, langue, "disabled")

    hero_av_num = data_avtr["uniques"] if data_avtr else "—"
    hero_av_sub = tr_pluriel(catalogue, langue, "kpi_swaps_sg", "kpi_swaps_pl", data_avtr["changements"]) if data_avtr else disabled_txt
    hero_m_num = data_mondes["uniques"] if data_mondes else "—"
    hero_m_sub = tr_pluriel(catalogue, langue, "kpi_visits_sg", "kpi_visits_pl", data_mondes["entrees"]) if data_mondes else disabled_txt
    hero_j_num = data_joueurs["uniques"] if data_joueurs else "—"
    hero_j_tot = data_joueurs.get("croisements_total", data_joueurs["uniques"]) if data_joueurs else 0
    hero_j_sub = tr_pluriel(catalogue, langue, "kpi_encounters_sg", "kpi_encounters_pl", hero_j_tot) if data_joueurs else disabled_txt
    hero_i_num = data_inter["total"] if data_inter else "—"
    hero_i_sub = tr_pluriel(catalogue, langue, "kpi_targets_sg", "kpi_targets_pl", data_inter["uniques"]) if data_inter else disabled_txt

    slides.append(f"""
    <div class="slide active" data-slide-kind="intro">
      <p class="eyebrow">VRCRewind · {html.escape(titre_periode)}</p>
      <h2>{html.escape(tr(catalogue, langue, "rewind_intro_title"))}</h2>
      <p class="sub">{html.escape(tr(catalogue, langue, "rewind_intro_sub", periode=titre_periode, date_loc=date_loc, date_cible=date_cible))}</p>
      <div class="hero-grid">
        <div class="hero-box">
          <span class="hero-label">{html.escape(tr(catalogue, langue, "kpi_avatars_label"))}</span>
          <strong class="hero-num">{html.escape(str(hero_av_num))}</strong>
          <span class="hero-sub">{html.escape(hero_av_sub)}</span>
        </div>
        <div class="hero-box">
          <span class="hero-label">{html.escape(tr(catalogue, langue, "kpi_mondes_label"))}</span>
          <strong class="hero-num">{html.escape(str(hero_m_num))}</strong>
          <span class="hero-sub">{html.escape(hero_m_sub)}</span>
        </div>
        <div class="hero-box">
          <span class="hero-label">{html.escape(tr(catalogue, langue, "kpi_joueurs_label"))}</span>
          <strong class="hero-num">{html.escape(str(hero_j_num))}</strong>
          <span class="hero-sub">{html.escape(hero_j_sub)}</span>
        </div>
        <div class="hero-box">
          <span class="hero-label">{html.escape(tr(catalogue, langue, "kpi_interactions_label"))}</span>
          <strong class="hero-num">{html.escape(str(hero_i_num))}</strong>
          <span class="hero-sub">{html.escape(hero_i_sub)}</span>
        </div>
      </div>
    </div>""")

    def _rendre_bloc_verdict_valeurs(titre_v, txt_v, est_rare=False):
        titre_v = str(titre_v or "").strip()
        txt_v = str(txt_v or "").strip()
        est_rare = bool(est_rare)
        cls_card = "verdict-card is-rare" if est_rare else "verdict-card"
        rare_html = (
            f'<span class="verdict-rare-pill">{html.escape(tr(catalogue, langue, "verdict_rare_badge"))}</span>'
            if est_rare
            else ""
        )
        head_html = (
            f'<div class="verdict-head"><span class="verdict-title">{html.escape(titre_v)}</span>{rare_html}</div>'
            if titre_v
            else ""
        )
        return f'<div class="{cls_card}">{head_html}<p class="verdict-line">{html.escape(txt_v)}</p></div>'

    def _rendre_bloc_verdict_slide(data):
        return _rendre_bloc_verdict_valeurs(
            data.get("verdict_titre"),
            data.get("verdict"),
            data.get("verdict_rare", False),
        )

    if data_avtr and not data_avtr["vide"]:
        slides.append(f"""
        <div class="slide" data-slide-kind="avatars_swaps">
          <p class="eyebrow">{html.escape(tr(catalogue, langue, "sec_avatars"))}</p>
          <h2>{html.escape(tr(catalogue, langue, "top_avatar_act"))}</h2>
          <div class="countup-strip">
            <div class="countup-meta">
              <span class="countup-label">{html.escape(tr(catalogue, langue, "rewind_avtr_swaps_label"))}</span>
              <span class="countup-pill">{html.escape(tr(catalogue, langue, "rewind_avtr_uniques_badge", n=data_avtr["uniques"]))}</span>
            </div>
            <strong class="countup-num" data-countup="{int(data_avtr["changements"])}">{int(data_avtr["changements"])}</strong>
          </div>
          <div class="slide-bars">{generer_barres_html(data_avtr["top_activations"][:5], catalogue, langue, "c-purple")}</div>
          {_rendre_bloc_verdict_slide(data_avtr)}
        </div>""")

        if data_avtr.get("top_durees"):
            slides.append(f"""
            <div class="slide" data-slide-kind="avatars_time">
              <p class="eyebrow">{html.escape(tr(catalogue, langue, "rewind_avtr_time_eyebrow"))}</p>
              <h2>{html.escape(tr(catalogue, langue, "rewind_avtr_time_title"))}</h2>
              <div class="slide-bars">{generer_barres_html(data_avtr["top_durees"][:5], catalogue, langue, "c-cyan")}</div>
              {_rendre_bloc_verdict_valeurs(
                  data_avtr.get("verdict_temps_titre"),
                  data_avtr.get("verdict_temps"),
                  data_avtr.get("verdict_temps_rare", False),
              )}
            </div>""")

    if data_mondes and not data_mondes["vide"]:
        slides.append(f"""
        <div class="slide" data-slide-kind="worlds_visits">
          <p class="eyebrow">{html.escape(tr(catalogue, langue, "rewind_worlds_discovered_eyebrow"))}</p>
          <h2>{html.escape(tr(catalogue, langue, "rewind_worlds_discovered_title"))}</h2>
          <div class="countup-pair">
            <div class="countup-strip is-hero">
              <div class="countup-meta">
                <span class="countup-label">{html.escape(tr(catalogue, langue, "rewind_worlds_discovered_label"))}</span>
              </div>
              <strong class="countup-num" data-countup="{int(data_mondes["uniques"])}">{int(data_mondes["uniques"])}</strong>
            </div>
            <div class="countup-strip">
              <div class="countup-meta">
                <span class="countup-label">{html.escape(tr(catalogue, langue, "rewind_worlds_visits_label"))}</span>
              </div>
              <strong class="countup-num" data-countup="{int(data_mondes["entrees"])}">{int(data_mondes["entrees"])}</strong>
            </div>
          </div>
          <div class="slide-bars">{generer_barres_html(data_mondes["top_visites"][:5], catalogue, langue, "c-green")}</div>
          {_rendre_bloc_verdict_slide(data_mondes)}
        </div>""")

        if data_mondes.get("top_durees"):
            slides.append(f"""
            <div class="slide" data-slide-kind="worlds_time">
              <p class="eyebrow">{html.escape(tr(catalogue, langue, "rewind_map_time_eyebrow"))}</p>
              <h2>{html.escape(tr(catalogue, langue, "rewind_map_time_title"))}</h2>
              <div class="slide-bars">{generer_barres_html(data_mondes["top_durees"][:5], catalogue, langue, "c-cyan")}</div>
              {_rendre_bloc_verdict_valeurs(
                  data_mondes.get("verdict_temps_titre"),
                  data_mondes.get("verdict_temps"),
                  data_mondes.get("verdict_temps_rare", False),
              )}
            </div>""")

    if data_joueurs and not data_joueurs["vide"]:
        slides.append(f"""
        <div class="slide" data-slide-kind="players_encounters">
          <p class="eyebrow">{html.escape(tr(catalogue, langue, "sec_joueurs"))}</p>
          <h2>{html.escape(tr(catalogue, langue, "top_player_joins"))}</h2>
          <div class="slide-bars">{generer_barres_html(data_joueurs["top_croisements"][:5], catalogue, langue, "c-amber")}</div>
          {_rendre_bloc_verdict_slide(data_joueurs)}
        </div>""")

        if data_joueurs.get("top_durees"):
            slides.append(f"""
            <div class="slide" data-slide-kind="players_time">
              <p class="eyebrow">{html.escape(tr(catalogue, langue, "rewind_player_time_eyebrow"))}</p>
              <h2>{html.escape(tr(catalogue, langue, "rewind_player_time_title"))}</h2>
              <div class="slide-bars">{generer_barres_html(data_joueurs["top_durees"][:5], catalogue, langue, "c-purple")}</div>
              {_rendre_bloc_verdict_valeurs(
                  data_joueurs.get("verdict_temps_titre"),
                  data_joueurs.get("verdict_temps"),
                  data_joueurs.get("verdict_temps_rare", False),
              )}
            </div>""")

    if data_inter and not data_inter["vide"]:
        slides.append(f"""
        <div class="slide" data-slide-kind="interactions">
          <p class="eyebrow">{html.escape(tr(catalogue, langue, "sec_interactions"))}</p>
          <h2>{html.escape(tr(catalogue, langue, "top_inter_actions"))}</h2>
          <div class="slide-bars">{generer_barres_html(data_inter["top_actions"], catalogue, langue, "c-rose")}</div>
          {_rendre_bloc_verdict_slide(data_inter)}
        </div>""")

    nb_etapes = len(slides)
    recap_av = data_avtr["uniques"] if data_avtr else 0
    recap_m = data_mondes["uniques"] if data_mondes else 0
    recap_j = data_joueurs["uniques"] if data_joueurs else 0
    finale_mode, finale_texte = evaluer_verdict_final(
        data_avtr, data_mondes, data_joueurs, data_inter, catalogue, langue
    )

    slides.append(f"""
    <div class="slide slide-end" data-closing="true" data-slide-kind="end">
      <p class="eyebrow">{html.escape(tr(catalogue, langue, "rewind_end_eyebrow"))} · {html.escape(titre_periode)}</p>
      <h2>{html.escape(tr(catalogue, langue, "rewind_end_title"))}</h2>
      <div class="finale-banner is-{finale_mode}" id="finaleBanner" data-mode="{finale_mode}">
        <canvas class="finale-canvas" id="finaleCanvas" aria-hidden="true"></canvas>
        <div class="finale-flash" id="finaleFlash" aria-hidden="true"></div>
        <p class="finale-text">{html.escape(finale_texte)}</p>
      </div>
      <p class="sub">{html.escape(tr(catalogue, langue, "rewind_end_sub", avatars=recap_av, mondes=recap_m, joueurs=recap_j))}</p>
      <p class="end-note">{html.escape(tr(catalogue, langue, "rewind_end_note"))}</p>
      <div class="end-actions">
        <button type="button" class="btn primary" onclick="recommencerRewind()">{html.escape(tr(catalogue, langue, "rewind_btn_restart"))}</button>
        <button type="button" class="btn" onclick="ouvrirModalExportPng()">{html.escape(tr(catalogue, langue, "rewind_btn_export_png"))}</button>
        <button type="button" class="btn" onclick="ouvrirModalPartage()">{html.escape(tr(catalogue, langue, "rewind_btn_share"))}</button>
        <button type="button" class="btn" onclick="fermerRewind()">{html.escape(tr(catalogue, langue, "rewind_btn_close"))}</button>
        <a class="btn btn-ghost" href="rewind_rapport.html">{html.escape(tr(catalogue, langue, "rewind_btn_dashboard"))}</a>
      </div>
    </div>""")

    dots_html = "".join(
        f'<button type="button" class="step-dot{" active" if i == 0 else ""}" data-idx="{i}" aria-label="{html.escape(tr(catalogue, langue, "rewind_slide_of", cur=i + 1, total=nb_etapes), quote=True)}" onclick="allerEtape({i})"></button>'
        for i in range(nb_etapes)
    )

    snapshot_data = construire_snapshot_rewind(
        titre_periode, data_avtr, data_mondes, data_joueurs, data_inter, catalogue, langue, anonymiser=False
    )

    rw_i18n = {
        "slide_of": tr(catalogue, langue, "rewind_slide_of", cur="{cur}", total="{total}"),
        "btn_next": tr(catalogue, langue, "rewind_btn_next"),
        "btn_finish": tr(catalogue, langue, "rewind_btn_finish"),
        "end_eyebrow": tr(catalogue, langue, "rewind_end_eyebrow"),
        "end_title": tr(catalogue, langue, "rewind_end_title"),
        "end_sub": tr(catalogue, langue, "rewind_end_sub", avatars="{avatars}", mondes="{mondes}", joueurs="{joueurs}"),
        "intro_title": tr(catalogue, langue, "rewind_intro_title"),
        "intro_sub": tr(catalogue, langue, "rewind_intro_sub", periode="{periode}", date_loc="", date_cible=""),
        "disabled": tr(catalogue, langue, "disabled"),
        "kpi_avatars_label": tr(catalogue, langue, "kpi_avatars_label"),
        "kpi_mondes_label": tr(catalogue, langue, "kpi_mondes_label"),
        "kpi_joueurs_label": tr(catalogue, langue, "kpi_joueurs_label"),
        "kpi_interactions_label": tr(catalogue, langue, "kpi_interactions_label"),
        "kpi_swaps_sg": tr(catalogue, langue, "kpi_swaps_sg", n="{n}"),
        "kpi_swaps_pl": tr(catalogue, langue, "kpi_swaps_pl", n="{n}"),
        "kpi_visits_sg": tr(catalogue, langue, "kpi_visits_sg", n="{n}"),
        "kpi_visits_pl": tr(catalogue, langue, "kpi_visits_pl", n="{n}"),
        "kpi_encounters_sg": tr(catalogue, langue, "kpi_encounters_sg", n="{n}"),
        "kpi_encounters_pl": tr(catalogue, langue, "kpi_encounters_pl", n="{n}"),
        "kpi_targets_sg": tr(catalogue, langue, "kpi_targets_sg", n="{n}"),
        "kpi_targets_pl": tr(catalogue, langue, "kpi_targets_pl", n="{n}"),
        "sec_avatars": tr(catalogue, langue, "sec_avatars"),
        "sec_joueurs": tr(catalogue, langue, "sec_joueurs"),
        "sec_interactions": tr(catalogue, langue, "sec_interactions"),
        "top_avatar_act": tr(catalogue, langue, "top_avatar_act"),
        "rewind_avtr_swaps_label": tr(catalogue, langue, "rewind_avtr_swaps_label"),
        "rewind_avtr_uniques_badge": tr(catalogue, langue, "rewind_avtr_uniques_badge", n="{n}"),
        "rewind_avtr_time_eyebrow": tr(catalogue, langue, "rewind_avtr_time_eyebrow"),
        "rewind_avtr_time_title": tr(catalogue, langue, "rewind_avtr_time_title"),
        "rewind_worlds_discovered_eyebrow": tr(catalogue, langue, "rewind_worlds_discovered_eyebrow"),
        "rewind_worlds_discovered_title": tr(catalogue, langue, "rewind_worlds_discovered_title"),
        "rewind_worlds_discovered_label": tr(catalogue, langue, "rewind_worlds_discovered_label"),
        "rewind_worlds_visits_label": tr(catalogue, langue, "rewind_worlds_visits_label"),
        "rewind_map_time_eyebrow": tr(catalogue, langue, "rewind_map_time_eyebrow"),
        "rewind_map_time_title": tr(catalogue, langue, "rewind_map_time_title"),
        "top_player_joins": tr(catalogue, langue, "top_player_joins"),
        "rewind_player_time_eyebrow": tr(catalogue, langue, "rewind_player_time_eyebrow"),
        "rewind_player_time_title": tr(catalogue, langue, "rewind_player_time_title"),
        "top_inter_actions": tr(catalogue, langue, "top_inter_actions"),
        "verdict_rare_badge": tr(catalogue, langue, "verdict_rare_badge"),
        "masked_player": tr(catalogue, langue, "rewind_masked_player", n="{n}"),
        "export_ready": tr(catalogue, langue, "rewind_export_ready", w="{w}", h="{h}"),
        "export_slide_ready": tr(catalogue, langue, "rewind_export_slide_ready", label="{label}", w="{w}", h="{h}"),
        "export_slide_fallback": tr(catalogue, langue, "rewind_export_slide_fallback", w="{w}", h="{h}"),
        "export_saving": tr(catalogue, langue, "rewind_export_saving"),
        "export_saved_path": tr(catalogue, langue, "rewind_export_saved_path", path="{path}"),
        "export_browser_started": tr(catalogue, langue, "rewind_export_browser_started", name="{name}"),
        "export_failed": tr(catalogue, langue, "rewind_export_failed", error="{error}"),
        "export_open_folder_err": tr(catalogue, langue, "rewind_export_open_folder_err", error="{error}"),
        "export_downloaded": tr(catalogue, langue, "rewind_export_downloaded"),
        "card_footer": tr(catalogue, langue, "rewind_card_footer"),
        "card_shared_badge": tr(catalogue, langue, "rewind_card_shared_badge"),
        "card_top_avatars": tr(catalogue, langue, "rewind_card_top_avatars"),
        "card_top_worlds": tr(catalogue, langue, "rewind_card_top_worlds"),
        "card_top_players": tr(catalogue, langue, "rewind_card_top_players"),
        "card_top_interactions": tr(catalogue, langue, "rewind_card_top_interactions"),
        "anonymized_badge": tr(catalogue, langue, "viewer_anonymized_badge"),
        "share_json_ok": tr(catalogue, langue, "rewind_share_json_ok"),
        "share_link_ok": tr(catalogue, langue, "rewind_share_link_ok"),
        "share_link_too_long": tr(catalogue, langue, "rewind_share_link_too_long"),
    }

    return _rendre_template("rewind.html", {
        "LANG": html.escape(langue),
        "THEME_CSS": generer_variables_theme_css(),
        "DOTS_HTML": dots_html,
        "SLIDES_HTML": "".join(slides),
        "BTN_PREV": html.escape(tr(catalogue, langue, "rewind_btn_prev")),
        "BTN_NEXT": html.escape(tr(catalogue, langue, "rewind_btn_next")),
        "BTN_DASHBOARD": html.escape(tr(catalogue, langue, "rewind_btn_dashboard")),
        "BTN_EXPORT_PNG": html.escape(tr(catalogue, langue, "rewind_btn_export_png")),
        "BTN_SHARE": html.escape(tr(catalogue, langue, "rewind_btn_share")),
        "EXPORT_MODAL_TITLE": html.escape(tr(catalogue, langue, "rewind_export_modal_title")),
        "EXPORT_MODE_RECAP": html.escape(tr(catalogue, langue, "rewind_export_mode_recap")),
        "EXPORT_MODE_SLIDE": html.escape(tr(catalogue, langue, "rewind_export_mode_slide")),
        "EXPORT_MASK_NAMES": html.escape(tr(catalogue, langue, "rewind_export_mask_names")),
        "EXPORT_DOWNLOAD_PNG": html.escape(tr(catalogue, langue, "rewind_export_download_png")),
        "EXPORT_CHOOSE_PATH": html.escape(tr(catalogue, langue, "rewind_export_choose_path")),
        "EXPORT_OPEN_FOLDER": html.escape(tr(catalogue, langue, "rewind_export_open_folder")),
        "SHARE_MODAL_TITLE": html.escape(tr(catalogue, langue, "rewind_share_modal_title")),
        "SHARE_LOCAL_NOTE": html.escape(tr(catalogue, langue, "rewind_share_local_note")),
        "SHARE_DOWNLOAD_JSON": html.escape(tr(catalogue, langue, "rewind_share_download_json")),
        "SHARE_COPY_LINK": html.escape(tr(catalogue, langue, "rewind_share_copy_link")),
        "SHARE_OPEN_VIEWER": html.escape(tr(catalogue, langue, "rewind_share_open_viewer")),
        "BTN_CLOSE": html.escape(tr(catalogue, langue, "btn_close")),
        "NB_ETAPES": str(nb_etapes),
        "RW_I18N_JSON": _json_pour_script(rw_i18n),
        "REWIND_DATA_JSON": _json_pour_script(snapshot_data),
    })

def analyser_interactions(hist_inter, noms_joueurs, noms_amis, catalogue=None, langue="fr", amis_set=None, amis_uniquement=False, top_n=5):
    cat = catalogue if isinstance(catalogue, dict) else LANGUES_DEFAUT
    if not hist_inter:
        return {
            "actif": True,
            "vide": True,
            "total": 0,
            "uniques": 0,
            "par_action": {},
            "top_actions": [],
            "top_cibles": [],
            "verdict": tr(cat, langue, "no_interaction_events"),
        }

    amis_actifs = amis_set if isinstance(amis_set, set) else set()
    limite = top_n if isinstance(top_n, int) and top_n > 0 else 5
    alias_map = {}
    for src in (noms_joueurs, noms_amis):
        if isinstance(src, dict):
            for k, v in src.items():
                if k and v and str(v).strip():
                    alias_map[str(k).strip().lower()] = str(v).strip()

    compteur_actions = Counter()
    compteur_cibles = Counter()

    for ev in hist_inter:
        if not isinstance(ev, dict):
            continue
        action = str(ev.get("action") or "").strip()
        cible_brute = str(ev.get("target") or "").strip()
        if not action or not cible_brute:
            continue
        cible_res = alias_map.get(cible_brute.lower(), cible_brute)
        if amis_uniquement and not est_ami(cible_brute, cible_brute, cible_res, amis_actifs):
            continue
        compteur_actions[action] += 1
        compteur_cibles[cible_res] += 1

    if not compteur_actions:
        return {
            "actif": True,
            "vide": True,
            "total": 0,
            "uniques": 0,
            "par_action": {},
            "top_actions": [],
            "top_cibles": [],
            "verdict": tr(cat, langue, "no_interaction_events"),
        }

    total = sum(compteur_actions.values())
    top_actions = []
    for act, nb in compteur_actions.most_common(limite):
        cle_act = f"action_{act}"
        nom_act = tr(cat, langue, cle_act)
        if nom_act == cle_act:
            nom_act = act
        top_actions.append({
            "action": act,
            "nom": nom_act,
            "valeur": nb,
            "label": tr(cat, langue, "count_times", n=nb),
        })

    top_cibles = [
        {
            "nom": nom,
            "valeur": nb,
            "label": tr(cat, langue, "count_times", n=nb),
        }
        for nom, nb in compteur_cibles.most_common(limite)
    ]

    verdict_titre, verdict_texte, verdict_rare = evaluer_verdict_interactions(total, cat, langue)

    return {
        "actif": True,
        "vide": False,
        "total": total,
        "uniques": len(compteur_cibles),
        "par_action": dict(compteur_actions),
        "top_actions": top_actions,
        "top_cibles": top_cibles,
        "verdict": verdict_texte,
        "verdict_titre": verdict_titre,
        "verdict_rare": verdict_rare,
    }

def _imprimer_sur(texte):
    sortie = sys.stdout
    if sortie is None:
        return
    try:
        print(texte)
    except UnicodeEncodeError:
        enc = getattr(sortie, "encoding", None) or "utf-8"
        try:
            sortie.write(str(texte).encode(enc, errors="replace").decode(enc, errors="replace") + "\n")
            sortie.flush()
        except OSError:
            pass
    except OSError:
        pass


def generer_rewind(afficher_console=True):
    config = charger_config()
    catalogue = charger_langues()
    langue = config["langue"]
    periode = config["periode"]
    mods = config["modules"]
    exp = config["export"]
    amis_uniquement = bool(config.get("amis_uniquement", False))
    top_n = config.get("top_n", 5)

    noms_avatars = charger_json(FICHIER_NOMS, {})
    noms_mondes = charger_json(FICHIER_NOMS_MONDES, {})
    noms_joueurs = charger_json(FICHIER_NOMS_JOUEURS, {})
    noms_amis = charger_json(FICHIER_NOMS_AMIS, {})
    raw_pseudos = charger_json(FICHIER_HISTORIQUE_PSEUDOS, {})
    tags_map = charger_json(FICHIER_TAGS, {})

    amis_set = construire_ensemble_amis(noms_amis)

    raw_avtr = charger_json(FICHIER_AVATARS, [])
    raw_mondes = charger_json(FICHIER_MONDES, [])
    raw_joueurs = charger_json(FICHIER_JOUEURS, [])
    raw_inter = charger_json(FICHIER_INTERACTIONS, [])
    index_pseudos = construire_historique_pseudos(raw_joueurs, raw_pseudos)

    titre_periode = periode if periode else tr(catalogue, langue, "all_history")
    titre_complet = f"VRCRewind ({titre_periode})"

    data_avtr = (
        analyser_avatars(filtrer_periode(raw_avtr, periode), noms_avatars, tags_map, FILTRE_TAG, catalogue, langue, top_n=top_n)
        if mods["avatars"]
        else None
    )
    data_mondes = (
        analyser_mondes(filtrer_periode(raw_mondes, periode), noms_mondes, catalogue, langue, top_n=top_n)
        if mods["mondes"]
        else None
    )
    data_joueurs = (
        analyser_joueurs(
            filtrer_periode(raw_joueurs, periode),
            noms_joueurs,
            catalogue,
            langue,
            amis_set=amis_set,
            amis_uniquement=amis_uniquement,
            top_n=top_n,
            hist_pseudos=index_pseudos,
        )
        if mods["joueurs"]
        else None
    )
    data_inter = (
        analyser_interactions(
            filtrer_periode(raw_inter, periode),
            noms_joueurs,
            noms_amis,
            catalogue=catalogue,
            langue=langue,
            amis_set=amis_set,
            amis_uniquement=amis_uniquement,
            top_n=top_n,
        )
        if mods["interactions"]
        else None
    )

    if not os.path.exists(FICHIER_NOMS):
        sauvegarder_json(FICHIER_NOMS, noms_avatars)
    if not os.path.exists(FICHIER_NOMS_MONDES):
        sauvegarder_json(FICHIER_NOMS_MONDES, noms_mondes)
    if not os.path.exists(FICHIER_NOMS_JOUEURS):
        sauvegarder_json(FICHIER_NOMS_JOUEURS, noms_joueurs)
    if not os.path.exists(FICHIER_NOMS_AMIS):
        sauvegarder_json(FICHIER_NOMS_AMIS, noms_amis)

    texte_brut = construire_texte_brut(titre_complet, data_avtr, data_mondes, data_joueurs, catalogue, langue, data_inter=data_inter)
    if afficher_console:
        _imprimer_sur(texte_brut.rstrip())

    if exp["txt"]:
        ecrire_texte_atomique(FICHIER_RAPPORT_TXT, texte_brut)

    etat_rewind = evaluer_fenetre_rewind(config)
    rewind_dispo = etat_rewind["actif"]
    date_loc = etat_rewind["date_reference"]
    date_cible = f"{etat_rewind['fenetre_debut']}..{etat_rewind['fenetre_fin']}"

    if exp["html"]:
        if rewind_dispo:
            page_rewind = construire_rewind_interactif(
                titre_periode,
                data_avtr,
                data_mondes,
                data_joueurs,
                catalogue,
                langue,
                date_loc,
                date_cible,
                data_inter=data_inter,
            )
        else:
            page_rewind = construire_html_rewind_verrouille(etat_rewind, catalogue, langue)
        ecrire_texte_atomique(FICHIER_REWIND_INTERACTIF, page_rewind)
        ecrire_texte_atomique(FICHIER_REWIND_VIEWER, construire_lecteur_snapshot(catalogue, langue))

    if exp["html"]:
        nb_amis = len(noms_amis) if isinstance(noms_amis, (dict, list)) else 0
        page_html = construire_html_visuel(
            titre_periode,
            data_avtr,
            data_mondes,
            data_joueurs,
            catalogue,
            langue,
            rewind_dispo,
            config,
            data_inter=data_inter,
            nb_amis=nb_amis,
            etat_rewind=etat_rewind,
        )
        ecrire_texte_atomique(FICHIER_RAPPORT_HTML, page_html)


if __name__ == "__main__":
    generer_rewind()