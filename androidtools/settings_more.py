# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Dictionnaire étendu (AOSP + constructeurs) et moteur de déduction pour les réglages inconnus."""
from __future__ import annotations

import re

# clé|explication|valeurs possibles
_BLOB = """
adaptive_sleep|Écran qui reste allumé tant que vous le regardez (caméra frontale).|0/1
airplane_mode_radios|Radios coupées par le mode avion.|liste: cell,bluetooth,wifi,nfc,wimax
airplane_mode_toggleable_radios|Radios que l'on peut rallumer en mode avion.|liste: bluetooth,wifi,nfc
alarm_alert|Sonnerie d'alarme par défaut.|adresse du son
alarm_manager_constants|Paramètres internes du gestionnaire d'alarmes.|liste clé=valeur
alarm_vibrate|Vibrer pendant l'alarme.|0/1
allow_mock_location|Autoriser les positions GPS simulées.|0/1
always_on_display|Écran toujours allumé (affichage veille).|0/1
always_on_vpn_app|Application VPN toujours active.|nom de paquet
always_on_vpn_lockdown|Bloquer le trafic hors VPN.|0/1
ambient_wake_display|Réveiller l'écran de veille à la réception d'une notification.|0/1
ambient_doze_always_on|Affichage de veille permanent.|0/1
ambient_tilt_to_wake|Réveiller l'écran en inclinant le téléphone.|0/1
ambient_wake_gesture_enabled|Réveil par geste devant l'écran.|0/1
ambient_display_pickup|Réveiller l'écran en prenant le téléphone en main.|0/1
ambient_display_tap_screen|Réveiller l'écran en touchant deux fois.|0/1
ambient_display_double_tap|Double toucher pour réveiller l'écran.|0/1
android_id|Identifiant propre à l'appareil et à l'utilisateur.|texte hexadécimal
animator_duration_scale|Vitesse des animations internes des applications.|0 aucune, 1 normal
apn_set_id|Groupe de configuration du réseau mobile (APN).|entier
app_auto_restriction_enabled|Restreindre automatiquement les applications abusives en arrière-plan.|0/1
app_ops_constants|Paramètres internes des autorisations d'applications.|liste clé=valeur
audio_safe_volume_state|État de l'avertissement de volume élevé au casque.|0 à 3
auto_replace|Correction automatique de texte.|0/1
auto_punctuate|Ponctuation automatique.|0/1
auto_caps|Majuscule automatique en début de phrase.|0/1
autofill_service|Service de saisie automatique (mots de passe, adresses).|composant
backup_enabled|Sauvegarde automatique vers le compte.|0/1
backup_transport|Service de sauvegarde utilisé.|composant
battery_saver_constants|Réglages détaillés de l'économiseur de batterie.|liste clé=valeur
battery_saver_device_specific_constants|Réglages de l'économiseur propres à l'appareil.|liste clé=valeur
battery_tip_constants|Conseils de batterie affichés.|liste clé=valeur
bluetooth_addr_valid|L'adresse Bluetooth est valide.|0/1
bluetooth_address|Adresse matérielle Bluetooth.|adresse MAC
bluetooth_disabled_profiles|Profils Bluetooth désactivés.|entier (masque)
bluetooth_on_while_driving|Garder le Bluetooth actif en voiture.|0/1
bluetooth_scan_always_enabled|Recherche Bluetooth même quand il est éteint (localisation).|0/1
boot_count|Nombre de démarrages de l'appareil.|entier
bugreport_in_power_menu|Raccourci de rapport de bug dans le menu marche/arrêt.|0/1
call_auto_retry|Rappel automatique si l'appel échoue.|0/1
camera_double_tap_power_gesture_disabled|Désactiver le double appui marche/arrêt pour la caméra.|0/1
camera_gesture_disabled|Désactiver le geste d'ouverture de la caméra.|0/1
camera_lift_trigger_enabled|Ouvrir la caméra en soulevant le téléphone.|0/1
car_dock_sound|Son de la station d'accueil voiture.|adresse
cdma_cell_broadcast_sms|Réception des diffusions d'alertes CDMA.|0/1
cell_on|État de la radio mobile.|0/1
charging_sounds_enabled|Son quand on branche le chargeur.|0/1
charging_vibration_enabled|Vibration quand on branche le chargeur.|0/1
compatibility_mode|Mode de compatibilité des applications.|0/1
contextual_screen_off_timeout|Délai d'écran adaptatif.|millisecondes
data_roaming|Données mobiles en itinérance (étranger).|0/1, attention aux frais
data_saver_mode|Économiseur de données.|0/1
database_creation_buildid|Version du système lors de la création de la base de réglages.|texte
date_format|Format d'affichage de la date.|ex. dd-MM-yyyy
default_device_name|Nom d'origine de l'appareil.|texte
default_install_location|Emplacement d'installation des applications.|0 auto, 1 interne, 2 externe
default_restrict_background_data|Restreindre les données d'arrière-plan par défaut.|0/1
dev_force_app_standby|Forcer la mise en veille des applications (test).|0/1
device_demo_mode|Mode démonstration (boutique).|0/1
device_name|Nom de l'appareil visible sur le réseau et en Bluetooth.|texte libre
device_provisioned|L'appareil a terminé sa configuration initiale.|0/1
disable_window_blurs|Désactiver les effets de flou.|0/1
display_density_forced|Densité d'affichage forcée.|ex. 420
display_size_forced|Résolution d'écran forcée.|ex. 1080,2400
doze_always_on|Affichage de veille toujours actif.|0/1
doze_pulse_on_double_tap|Afficher l'écran de veille au double toucher.|0/1
doze_pulse_on_pick_up|Afficher l'écran de veille quand on prend le téléphone.|0/1
download_manager_max_bytes_over_mobile|Taille maximale de téléchargement en données mobiles.|octets
dream_activate_on_dock|Économiseur d'écran sur la station d'accueil.|0/1
dream_activate_on_sleep|Économiseur d'écran pendant la charge.|0/1
dtmf_tone|Sons du clavier téléphonique.|0/1
dtmf_tone_type|Type de sons du clavier téléphonique.|0 normal, 1 long
emergency_tone|Tonalité d'urgence.|0 à 2
enable_accessibility_global_gesture_enabled|Raccourci d'accessibilité par geste.|0/1
enable_freeform_support|Fenêtres libres redimensionnables (test).|0/1
enable_gpu_debug_layers|Couches de débogage GPU.|0/1
encoded_surface_enabled|Option d'encodage vidéo de l'écran.|0/1
euicc_provisioned|eSIM configurée.|0/1
fancy_ime_animations|Animations du clavier.|0/1
font_scale|Taille du texte du système.|1.0 normal, 1.3 grand
force_allow_on_external|Autoriser les applications sur stockage externe.|0/1
force_resizable_activities|Forcer toutes les applications à être redimensionnables.|0/1
fps_cap|Limite d'images par seconde.|entier
freeform_window_management|Gestion de fenêtres libres.|0/1
fstrim_mandatory_interval|Intervalle de nettoyage obligatoire du stockage (TRIM).|millisecondes
game_driver_all_apps|Pilote graphique de jeu pour toutes les applications.|0/1
gpu_debug_app|Application avec couches de débogage GPU.|paquet
guest_user_enabled|Compte invité activé.|0/1
hdmi_control_enabled|Contrôle des appareils HDMI.|0/1
heads_up_notifications_enabled|Notifications flottantes en haut de l'écran.|0/1
hearing_aid_media_routing|Routage audio des appareils auditifs.|entier
hide_rotation_lock_toggle_for_accessibility|Masquer le verrou de rotation.|0/1
hidden_api_blacklist_exemptions|Exceptions aux API cachées.|liste
hide_error_dialogs|Masquer les boîtes de dialogue d'erreur.|0/1
high_text_contrast_enabled|Texte à contraste élevé.|0/1
immersive_mode_confirmations|Confirmations du mode immersif.|texte
inputmethod_selector_visibility|Affichage du sélecteur de clavier.|0 auto, 1 toujours
install_non_market_apps|Installer des applications hors Play Store.|0/1
keep_profile_in_background|Garder le profil professionnel actif.|0/1
lid_behavior|Comportement à la fermeture du volet.|entier
location_global_kill_switch|Interrupteur général de la localisation.|0/1
location_mode|Mode de localisation (ancien).|0 off, 3 précision max
location_providers_allowed|Sources de position autorisées (ancien).|gps,network
location_background_throttle_interval_ms|Fréquence de localisation en arrière-plan.|millisecondes
lock_screen_allow_private_notifications|Contenu des notifications sur l'écran verrouillé.|0/1
lock_screen_show_notifications|Notifications sur l'écran verrouillé.|0/1
lock_screen_show_silent_notifications|Notifications silencieuses sur l'écran verrouillé.|0/1
lock_screen_allow_remote_input|Répondre aux notifications depuis l'écran verrouillé.|0/1
lock_screen_owner_info|Texte affiché sur l'écran verrouillé.|texte libre
lock_screen_owner_info_enabled|Afficher le texte du propriétaire.|0/1
lock_screen_lock_after_timeout|Délai avant verrouillage après extinction.|millisecondes
lock_to_app_enabled|Épinglage d'écran.|0/1
lockscreen_sounds_enabled|Sons de verrouillage et déverrouillage.|0/1
lockscreen.disabled|Écran de verrouillage désactivé.|0/1
long_press_timeout|Durée d'un appui long.|millisecondes (ex. 400)
low_power|Économiseur de batterie actif.|0/1
low_power_trigger_level|Seuil automatique de l'économiseur.|pourcentage
low_power_sticky|L'économiseur reste actif après la charge.|0/1
low_power_back_data_off|Couper les données d'arrière-plan en économie d'énergie.|0/1
mdc_initial_max_retry|Nombre d'essais initial des téléchargements.|entier
media_button_receiver|Application recevant les boutons multimédia.|composant
mobile_data|Données mobiles activées.|0/1
mobile_data_always_on|Garder les données mobiles actives avec le Wi-Fi.|0/1
mock_location|Positions simulées (ancien réglage).|0/1
mode_ringer|Mode sonnerie.|0 silencieux, 1 vibreur, 2 normal
mode_ringer_streams_affected|Flux audio touchés par le mode sonnerie.|masque binaire
multi_cb|Diffusion cellulaire multiple.|0/1
navigation_mode|Type de navigation.|0 3 boutons, 1 2 boutons, 2 gestes
network_recommendations_enabled|Recommandations de réseaux Wi-Fi.|0/1
network_scoring_provisioned|Service de notation de réseaux prêt.|0/1
nfc_payment_default_component|Application de paiement NFC par défaut.|composant
night_display_activated|Lumière nocturne active.|0/1
night_display_auto_mode|Programmation de la lumière nocturne.|0 manuel, 1 personnalisé, 2 crépuscule
night_display_custom_start_time|Début de la lumière nocturne.|minutes depuis minuit
night_display_custom_end_time|Fin de la lumière nocturne.|minutes depuis minuit
night_display_color_temperature|Intensité de la lumière nocturne.|kelvins
notification_badging|Pastilles sur les icônes d'applications.|0/1
notification_bubbles|Bulles de notification.|0/1
notification_light_pulse|Voyant lumineux de notification.|0/1
notification_sound|Sonnerie de notification par défaut.|adresse
ntp_server|Serveur de synchronisation de l'heure.|nom d'hôte
nr_nsa_tracking_mode|Suivi 5G non autonome.|entier
one_handed_mode_enabled|Mode une main.|0/1
overlay_display_devices|Écrans simulés (développeur).|texte
package_verifier_enable|Vérification des applications (Play Protect).|0/1
package_verifier_user_consent|Consentement à la vérification des applications.|-1, 0, 1
pdp_watchdog_poll_interval_ms|Surveillance de la connexion de données.|millisecondes
pointer_location|Afficher les coordonnées des touchers.|0/1
pointer_speed|Vitesse du pointeur (souris).|-7 à 7
power_sounds_enabled|Sons de batterie faible/charge.|0/1
power_button_instantly_locks|Le bouton marche/arrêt verrouille aussitôt.|0/1
power_button_long_press|Action de l'appui long sur marche/arrêt.|entier
preferred_network_mode|Type de réseau mobile préféré.|entier (3G/4G/5G)
private_dns_mode|Mode du DNS privé.|off, opportunistic, hostname
private_dns_specifier|Serveur du DNS privé.|nom d'hôte
quick_settings_panel_position|Position des réglages rapides.|entier
radio_bluetooth|Radio Bluetooth.|0/1
radio_cell|Radio mobile.|0/1
radio_nfc|Radio NFC.|0/1
radio_wifi|Radio Wi-Fi.|0/1
read_external_storage_enforced_default|Accès au stockage restreint par défaut.|0/1
reduce_bright_colors_activated|Atténuation supplémentaire de la luminosité.|0/1
ringtone|Sonnerie par défaut.|adresse
screensaver_enabled|Économiseur d'écran activé.|0/1
screensaver_components|Économiseurs d'écran disponibles.|composants
screen_auto_brightness_adj|Ajustement de la luminosité auto.|-1.0 à 1.0
screen_brightness|Luminosité de l'écran.|0 à 255
screen_brightness_float|Luminosité de l'écran (précise).|0.0 à 1.0
screen_brightness_for_vr|Luminosité en réalité virtuelle.|entier
screen_brightness_mode|Luminosité auto ou manuelle.|0 manuelle, 1 auto
screen_off_timeout|Délai avant extinction de l'écran.|millisecondes
screen_dim_timeout|Délai avant atténuation de l'écran.|millisecondes
selected_input_method_subtype|Langue de saisie sélectionnée.|entier
selected_spell_checker|Correcteur orthographique actif.|composant
send_action_app_error|Proposer un rapport après un plantage.|0/1
show_ime_with_hard_keyboard|Clavier à l'écran avec clavier physique.|0/1
show_first_crash_dialog|Message au premier plantage.|0/1
show_notification_snooze|Bouton de répétition des notifications.|0/1
show_touches|Afficher les points de toucher.|0/1
show_zen_settings_suggestion|Suggestion de réglages Ne pas déranger.|0/1
sleep_timeout|Délai avant veille profonde.|millisecondes
smart_replies_in_notifications_enabled|Réponses suggérées dans les notifications.|0/1
sound_effects_enabled|Sons au toucher.|0/1
speak_password|Lire les mots de passe à voix haute.|0/1
stay_on_while_plugged_in|Écran allumé pendant la charge.|0 non, 1 secteur, 2 USB, 4 sans fil (sommes)
stylus_buttons_enabled|Boutons du stylet actifs.|0/1
sysui_qs_tiles|Tuiles des réglages rapides.|liste
tap_gesture|Geste de toucher.|0/1
tap_to_wake|Toucher l'écran pour le réveiller.|0/1
text_show_password|Afficher brièvement le dernier caractère du mot de passe.|0/1
text_auto_replace|Remplacement automatique de texte.|0/1
text_auto_caps|Majuscules automatiques.|0/1
text_auto_punctuate|Ponctuation automatique.|0/1
theme_customization_overlay_packages|Personnalisation des couleurs et du thème.|json
time_12_24|Format de l'heure.|12 ou 24
transition_animation_scale|Vitesse des transitions entre écrans.|0 aucune, 1 normal
trust_agents_initialized|Agents de confiance prêts (déverrouillage intelligent).|0/1
tty_mode|Mode texte téléphone (TTY).|0 à 3
tether_dun_required|Partage de connexion via DUN requis.|0/1
tether_offload_disabled|Accélération matérielle du partage désactivée.|0/1
touch_exploration_enabled|Exploration au toucher (TalkBack).|0/1
ui_night_mode|Mode sombre du système.|0 auto, 1 clair, 2 sombre
unknown_sources_default_reversed|Inversion du réglage sources inconnues.|0/1
usb_mass_storage_enabled|Stockage de masse USB.|0/1
use_google_mail|Utiliser Gmail.|0/1
user_rotation|Rotation forcée.|0, 1, 2 ou 3
user_setup_complete|Configuration initiale terminée.|0/1
vibrate_input_devices|Vibrer pour les périphériques de saisie.|0/1
vibrate_on|Vibrations activées (ancien).|0/1
vibrate_when_ringing|Vibrer pendant la sonnerie.|0/1
voice_interaction_service|Service d'assistant vocal.|composant
volume_alarm|Volume des alarmes.|entier
volume_bluetooth_sco|Volume des appels Bluetooth.|entier
volume_music|Volume des médias.|entier
volume_notification|Volume des notifications.|entier
volume_ring|Volume de la sonnerie.|entier
volume_system|Volume système.|entier
volume_voice|Volume d'appel.|entier
wake_gesture_enabled|Réveil par geste.|0/1
webview_data_reduction_proxy_key|Clé du proxy d'économie de données du navigateur intégré.|texte
webview_multiprocess|Navigateur intégré en multi-processus.|0/1
wfc_ims_enabled|Appels Wi-Fi activés.|0/1
wifi_connected_mac_randomization_enabled|Adresse MAC aléatoire sur le Wi-Fi.|0/1
wifi_country_code|Code pays du Wi-Fi (fréquences autorisées).|ex. FR
wifi_display_on|Affichage sans fil (Miracast).|0/1
wifi_networks_available_notification_on|Notifier les réseaux Wi-Fi ouverts.|0/1
wifi_on|Wi-Fi activé.|0/1
wifi_scan_always_enabled|Recherche Wi-Fi même éteint (localisation).|0/1
wifi_scan_throttle_enabled|Limiter la fréquence de recherche Wi-Fi.|0/1
wifi_sleep_policy|Wi-Fi actif pendant la veille.|0 jamais, 1 branché, 2 toujours
wifi_watchdog_on|Surveillance de la qualité du Wi-Fi.|0/1
window_animation_scale|Vitesse des animations de fenêtres.|0 aucune, 1 normal
zen_duration|Durée par défaut de Ne pas déranger.|minutes, 0 = jusqu'à désactivation
zen_mode|Ne pas déranger.|0 off, 1 prioritaires, 2 silence, 3 alarmes
zen_mode_config_etag|Version de la configuration Ne pas déranger.|texte
zen_settings_updated|Réglages Ne pas déranger modifiés.|0/1
zen_settings_suggestion_viewed|Suggestion Ne pas déranger vue.|0/1
"""

MORE: dict[str, tuple[str, str]] = {}
for _l in _BLOB.strip().splitlines():
    _p = _l.split("|")
    if len(_p) == 3:
        MORE[_p[0].strip()] = (_p[1].strip(), _p[2].strip())

# ---------------------------------------------------------------- déduction
WORDS = {
    "wifi": "Wi-Fi", "wlan": "Wi-Fi", "bluetooth": "Bluetooth", "bt": "Bluetooth", "nfc": "NFC", "gps": "GPS", "location": "localisation",
    "lte": "4G", "nr": "5G", "5g": "5G", "volte": "appels HD (VoLTE)", "vowifi": "appels Wi-Fi", "ims": "IMS (appels)", "sim": "SIM", "esim": "eSIM",
    "cell": "réseau mobile", "cellular": "réseau mobile", "mobile": "mobile", "data": "données", "roaming": "itinérance", "apn": "APN", "carrier": "opérateur",
    "network": "réseau", "dns": "DNS", "proxy": "proxy", "vpn": "VPN", "tether": "partage de connexion", "tethering": "partage de connexion", "hotspot": "point d'accès",
    "battery": "batterie", "power": "alimentation", "charging": "charge", "charger": "chargeur", "doze": "veille profonde", "standby": "mise en veille", "saver": "économiseur",
    "screen": "écran", "display": "affichage", "brightness": "luminosité", "rotation": "rotation", "refresh": "rafraîchissement", "rate": "fréquence", "dark": "sombre",
    "night": "nuit", "color": "couleur", "colour": "couleur", "contrast": "contraste", "font": "police", "text": "texte", "size": "taille", "density": "densité",
    "sound": "son", "audio": "audio", "volume": "volume", "ring": "sonnerie", "ringtone": "sonnerie", "vibrate": "vibration", "vibration": "vibration", "haptic": "retour haptique",
    "mute": "muet", "silent": "silencieux", "alarm": "alarme", "notification": "notification", "notifications": "notifications", "notif": "notification", "badge": "pastille",
    "lock": "verrouillage", "lockscreen": "écran verrouillé", "keyguard": "écran verrouillé", "password": "mot de passe", "pin": "code PIN", "biometric": "biométrie",
    "fingerprint": "empreinte", "face": "visage", "unlock": "déverrouillage", "trust": "confiance", "security": "sécurité", "secure": "sécurisé", "privacy": "vie privée",
    "permission": "autorisation", "permissions": "autorisations", "consent": "consentement", "accessibility": "accessibilité", "talkback": "TalkBack", "magnification": "agrandissement",
    "camera": "appareil photo", "gesture": "geste", "gestures": "gestes", "touch": "toucher", "tap": "toucher", "swipe": "balayage", "press": "appui", "key": "touche", "button": "bouton",
    "keyboard": "clavier", "input": "saisie", "ime": "clavier", "spell": "orthographe", "autofill": "saisie auto", "voice": "voix", "assistant": "assistant", "speech": "voix",
    "time": "heure", "date": "date", "zone": "fuseau", "timezone": "fuseau horaire", "clock": "horloge", "ntp": "synchro heure", "timeout": "délai", "delay": "délai",
    "interval": "intervalle", "duration": "durée", "count": "compteur", "counter": "compteur", "max": "maximum", "min": "minimum", "limit": "limite", "threshold": "seuil",
    "enabled": "activé", "enable": "activer", "disabled": "désactivé", "disable": "désactiver", "on": "actif", "off": "inactif", "allow": "autoriser", "allowed": "autorisé",
    "always": "toujours", "auto": "automatique", "automatic": "automatique", "default": "par défaut", "custom": "personnalisé", "mode": "mode", "state": "état", "status": "statut",
    "show": "afficher", "hide": "masquer", "hidden": "caché", "visible": "visible", "display_": "affichage", "debug": "débogage", "developer": "développeur", "development": "développement",
    "adb": "ADB", "usb": "USB", "app": "application", "apps": "applications", "package": "paquet", "packages": "paquets", "install": "installation", "update": "mise à jour",
    "updates": "mises à jour", "backup": "sauvegarde", "restore": "restauration", "sync": "synchronisation", "account": "compte", "user": "utilisateur", "guest": "invité",
    "storage": "stockage", "memory": "mémoire", "cache": "cache", "download": "téléchargement", "upload": "envoi", "file": "fichier", "media": "médias", "music": "musique",
    "video": "vidéo", "photo": "photo", "picture": "image", "wallpaper": "fond d'écran", "theme": "thème", "icon": "icône", "launcher": "lanceur", "home": "accueil",
    "widget": "widget", "dock": "dock", "edge": "bord d'écran", "panel": "panneau", "quick": "rapide", "tile": "tuile", "tiles": "tuiles", "status_bar": "barre d'état",
    "navigation": "navigation", "multi": "multi", "window": "fenêtre", "split": "écran partagé", "pip": "image dans l'image", "animation": "animation", "anim": "animation",
    "scale": "échelle", "game": "jeu", "gaming": "jeu", "performance": "performance", "perf": "performance", "cpu": "processeur", "gpu": "GPU", "thermal": "température",
    "temperature": "température", "fan": "ventilation", "emergency": "urgence", "sos": "SOS", "call": "appel", "calls": "appels", "sms": "SMS", "mms": "MMS", "message": "message",
    "messages": "messages", "contact": "contact", "contacts": "contacts", "dialer": "téléphone", "phone": "téléphone", "telephony": "téléphonie", "roam": "itinérance",
    "analytics": "statistiques", "telemetry": "télémétrie", "usage": "usage", "stats": "statistiques", "log": "journal", "logging": "journalisation", "crash": "plantage",
    "error": "erreur", "report": "rapport", "ads": "publicité", "ad": "publicité", "personalization": "personnalisation", "recommendation": "recommandation", "suggestion": "suggestion",
    "smart": "intelligent", "adaptive": "adaptatif", "ai": "IA", "version": "version", "build": "build", "id": "identifiant", "name": "nom", "token": "jeton", "key_": "clé",
    "last": "dernier", "first": "premier", "initial": "initial", "current": "actuel", "next": "suivant", "previous": "précédent", "start": "début", "end": "fin", "stop": "arrêt",
    "wake": "réveil", "sleep": "veille", "idle": "inactivité", "reboot": "redémarrage", "boot": "démarrage", "shutdown": "extinction", "restart": "redémarrage",
    "oem": "constructeur", "vendor": "constructeur", "factory": "usine", "demo": "démo", "test": "test", "tutorial": "tutoriel", "guide": "guide", "setup": "configuration",
    "wizard": "assistant de configuration", "complete": "terminé", "completed": "terminé", "provisioned": "provisionné", "shown": "affiché", "seen": "vu", "done": "fait",
    "has": "a", "is": "est", "should": "devrait", "use": "utiliser", "uses": "utilise", "support": "prise en charge", "supported": "pris en charge", "feature": "fonction",
    "service": "service", "services": "services", "manager": "gestionnaire", "provider": "fournisseur", "controller": "contrôleur", "policy": "politique", "constants": "paramètres",
    "config": "configuration", "settings": "réglages", "setting": "réglage", "preference": "préférence", "pref": "préférence", "prefs": "préférences", "options": "options",
    "level": "niveau", "percent": "pourcentage", "percentage": "pourcentage", "threshold_": "seuil", "high": "élevé", "low": "bas", "medium": "moyen", "normal": "normal",
    "light": "clair", "bright": "lumineux", "dim": "atténué", "blur": "flou", "shadow": "ombre", "motion": "mouvement", "reduce": "réduire", "remove": "supprimer",
}

VENDORS = [
    (r"^(sec_|samsung|knox|sem_|bixby|edge_|game_?launcher|gamehub|multi_?window_?.*sec)", "Samsung (One UI / Knox)"),
    (r"^(miui|xiaomi|mi_|mui_|poco|hyperos|mipay|ai_?mi)", "Xiaomi (MIUI / HyperOS)"),
    (r"^(oppo|coloros|color_os|realme|heytap|oplus|oneplus|op_)", "Oppo / OnePlus / Realme (ColorOS / OxygenOS)"),
    (r"^(hw_|huawei|honor|emui|magic)", "Huawei / Honor (EMUI / MagicOS)"),
    (r"^(vivo|funtouch|iqoo|bbk)", "Vivo / iQOO (Funtouch OS)"),
    (r"^(asus|rog|zenui)", "Asus"), (r"^(lge|lg_|lgmdm)", "LG"), (r"^(moto|motorola)", "Motorola"),
    (r"^(sony|xperia)", "Sony"), (r"^(nothing|glyph)", "Nothing"), (r"^(pixel|google|gms|gsf|gboard|gearhead)", "Google"),
    (r"^(qti|qcom|qualcomm|mtk|mediatek|exynos)", "Processeur (Qualcomm / MediaTek / Exynos)"),
]

_CAT = [
    (r"wifi|wlan|bluetooth|nfc|network|cell|lte|sim|data|roam|apn|dns|vpn|tether|hotspot|volte|ims|carrier", "Réseau et connexions"),
    (r"battery|power|charg|doze|standby|saver|thermal", "Énergie et batterie"),
    (r"screen|display|bright|rotation|refresh|font|density|dark|night|color|animation|theme|wallpaper|icon|blur", "Affichage et apparence"),
    (r"sound|audio|volume|ring|vibrat|haptic|mute|alarm|zen|dnd", "Son et vibrations"),
    (r"notif|badge|heads_up", "Notifications"),
    (r"lock|biometric|fingerprint|face|password|pin|trust|security|encrypt|privacy|permission|consent", "Sécurité et vie privée"),
    (r"accessib|talkback|magnif|contrast|captions", "Accessibilité"),
    (r"gesture|touch|tap|swipe|navigation|button|key|input|ime|keyboard|spell|autofill", "Saisie et gestes"),
    (r"location|gps", "Localisation"),
    (r"time|date|zone|ntp|clock", "Date et heure"),
    (r"adb|debug|develop|usb|mock|force_|gpu", "Développeur"),
    (r"update|install|package|app_|backup|sync|account|user", "Applications et comptes"),
]


def _vendor(key: str) -> str | None:
    for pat, name in VENDORS:
        if re.search(pat, key):
            return name
    return None


def _value_hint(v: str) -> str:
    v = v.strip()
    if v in ("0", "1"):
        return "valeur actuelle de type interrupteur (0 = désactivé, 1 = activé)"
    if re.fullmatch(r"-?\d{12,13}", v):
        return "la valeur ressemble à une date/heure enregistrée (horodatage en millisecondes)"
    if re.fullmatch(r"-?\d+", v):
        return f"valeur numérique ({v})"
    if re.fullmatch(r"-?\d+\.\d+", v):
        return f"valeur décimale ({v})"
    if v.startswith("{") or v.startswith("["):
        return "contient des données structurées (JSON)"
    if re.search(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+", v) and "." in v:
        return "désigne un composant d'application (paquet/classe)"
    if re.search(r"^https?://", v):
        return "contient une adresse web"
    if v == "":
        return "valeur vide"
    if len(v) > 60:
        return "longue valeur technique (liste ou configuration interne)"
    return f"valeur texte « {v[:40]} »"


def category(key: str) -> str:
    k = key.lower()
    for pat, name in _CAT:
        if re.search(pat, k):
            return name
    return "Autre"


def infer(ns: str, key: str, value: str) -> tuple[str, str, str]:
    """Description déduite du nom. -> (texte, valeurs, niveau 'inferred' | 'unknown')"""
    low = key.lower()
    vend = _vendor(low)
    toks = [t for t in re.split(r"[_.\-:]+|(?<=[a-z])(?=[A-Z])", key) if t]
    words, unknown = [], []
    for t in toks:
        w = WORDS.get(t.lower())
        if w:
            words.append(w)
        elif not t.isdigit():
            unknown.append(t)
    cat = category(low)
    if not words:
        origin = f" Il semble provenir de : {vend}." if vend else ""
        pkg = " Le nom ressemble à celui d'une application ou d'un service." if "." in key else ""
        return (f"Réglage interne non documenté.{origin}{pkg} Catégorie probable : {cat}. Indice : {_value_hint(value)}.",
                "voir « Indice » ci-dessus", "unknown")
    sentence = " · ".join(dict.fromkeys(words))
    origin = f" Propre à : {vend}." if vend else ""
    txt = (f"Déduit du nom : {sentence}. Catégorie : {cat}.{origin} Indice : {_value_hint(value)}. "
           f"Cette description est une estimation ; vérifiez avant de modifier.")
    vals = "0 = désactivé, 1 = activé" if value in ("0", "1") else "dépend du réglage (voir valeur actuelle)"
    return txt, vals, "inferred"


WORDS.update({"aod": "affichage toujours activé (AOD)", "psm": "mode économie d'énergie", "previous": "état précédent", "before": "avant", "after": "après",
              "mode": "mode", "edge": "écran latéral (Edge)", "bixby": "Bixby", "knox": "Knox (sécurité Samsung)", "sec": "Samsung", "tw": "One UI (Samsung)",
              "motion": "gestes", "palm": "geste de la paume", "swipe": "balayage", "double": "double", "tap": "toucher", "wake": "réveil", "wakeup": "réveil",
              "glove": "mode gants", "ultra": "ultra", "game": "jeux", "gamemode": "mode jeu", "dex": "Samsung DeX", "multi": "multi-fenêtres", "window": "fenêtre",
              "dolby": "Dolby Atmos", "adapt": "adaptatif", "adaptive": "adaptatif", "navigation": "navigation", "gesture": "gestes", "gestures": "gestes",
              "vibration": "vibration", "haptic": "retour haptique", "ringtone": "sonnerie", "notification": "notification", "flash": "flash", "camera": "appareil photo"})


SENSITIVE = [
    (r"lock|password|pin_|_pin|biometric|fingerprint|face_unlock|trust|encrypt|credential|keystore|screen_lock", "Sécurité et verrouillage : une erreur peut vous empêcher de déverrouiller le téléphone."),
    (r"location|gps|geofence", "Localisation : modifie qui peut connaître votre position."),
    (r"accessibility|notification_listener|device_admin|enabled_input_methods|default_input_method|autofill|assistant|voice_interaction", "Accès étendu : donne ou retire à des applications le droit de lire l'écran, les notifications ou la saisie."),
    (r"install_non_market|unknown_sources|package_verifier|verifier|play_protect|safe_browsing", "Installation d'applications : affaiblit la protection contre les logiciels malveillants."),
    (r"adb|development_settings|usb_debug|debug_app|wait_for_debugger|mock_location|allow_mock", "Débogage : ouvre le téléphone aux outils de développement et peut réduire la sécurité."),
    (r"private_dns|http_proxy|global_http_proxy|vpn|captive_portal|dns|ntp_server", "Réseau : un mauvais réglage peut couper Internet ou rediriger votre trafic."),
    (r"account|backup|sync|google_services|gsf|gms_", "Comptes et données : peut désynchroniser ou supprimer des sauvegardes."),
    (r"device_provisioned|user_setup_complete|factory|frp|oem_unlock|secure_frp", "Configuration de l'appareil : peut relancer l'assistant de configuration ou bloquer l'appareil."),
    (r"airplane|radio_|cell_on|preferred_network|emergency|sos", "Connectivité et urgences : peut couper les appels, y compris d'urgence."),
]


def sensitivity(ns: str, key: str) -> str | None:
    k = key.lower()
    for pat, why in SENSITIVE:
        if re.search(pat, k):
            return why
    if ns == "secure":
        return "Espace « secure » : réglages de sécurité du système, à modifier avec prudence."
    return None
