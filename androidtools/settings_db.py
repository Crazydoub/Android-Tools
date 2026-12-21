# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Explications en français des réglages Android (settings system/secure/global)."""
from __future__ import annotations

import re

# clé -> (explication, valeurs possibles)
KNOWN: dict[str, tuple[str, str]] = {
    # ---- animations / affichage
    "window_animation_scale": ("Vitesse des animations d'ouverture/fermeture de fenêtres.", "0 = aucune, 0.5 = rapide, 1 = normal, 2+ = lent"),
    "transition_animation_scale": ("Vitesse des transitions entre écrans.", "0 = aucune, 1 = normal"),
    "animator_duration_scale": ("Durée des animations internes des applications.", "0 = aucune, 1 = normal"),
    "screen_brightness": ("Niveau de luminosité de l'écran.", "0 à 255 (selon appareil)"),
    "screen_brightness_mode": ("Luminosité automatique ou manuelle.", "0 = manuelle, 1 = automatique"),
    "screen_off_timeout": ("Délai avant extinction de l'écran, en millisecondes.", "ex. 30000 = 30 s"),
    "font_scale": ("Taille du texte dans tout le système.", "1.0 = normal, 1.3 = grand"),
    "accelerometer_rotation": ("Rotation automatique de l'écran.", "0 = verrouillée, 1 = auto"),
    "user_rotation": ("Orientation forcée quand la rotation auto est désactivée.", "0 portrait, 1 paysage, 2 inversé, 3 paysage inversé"),
    "show_touches": ("Affiche un point à chaque toucher (utile pour les démos).", "0/1"),
    "pointer_location": ("Affiche les coordonnées des touchers en haut de l'écran.", "0/1"),
    "peak_refresh_rate": ("Fréquence d'écran maximale autorisée (Hz).", "ex. 60, 90, 120"),
    "min_refresh_rate": ("Fréquence d'écran minimale (Hz).", "ex. 60"),
    "night_display_activated": ("Filtre lumière nocturne actif.", "0/1"),
    "ui_night_mode": ("Mode sombre du système.", "0 auto, 1 clair, 2 sombre"),
    "display_color_mode": ("Profil de couleurs de l'écran.", "dépend du constructeur"),
    # ---- son
    "volume_music": ("Volume média mémorisé.", "0 à 15 en général"),
    "mode_ringer": ("Mode sonnerie.", "0 silencieux, 1 vibreur, 2 normal"),
    "vibrate_when_ringing": ("Vibrer pendant la sonnerie.", "0/1"),
    "haptic_feedback_enabled": ("Retour vibratoire au toucher.", "0/1"),
    "sound_effects_enabled": ("Sons au toucher/sélection.", "0/1"),
    "dtmf_tone": ("Tonalités du clavier téléphonique.", "0/1"),
    "lockscreen_sounds_enabled": ("Sons de verrouillage/déverrouillage.", "0/1"),
    "zen_mode": ("Mode Ne pas déranger.", "0 désactivé, 1 prioritaires, 2 silence total, 3 alarmes"),
    # ---- réseau
    "wifi_on": ("État du Wi-Fi.", "0/1"),
    "wifi_sleep_policy": ("Garder le Wi-Fi actif en veille.", "0 jamais, 1 branché, 2 toujours"),
    "wifi_scan_always_enabled": ("Recherche de réseaux Wi-Fi même Wi-Fi désactivé (localisation).", "0/1"),
    "bluetooth_on": ("État du Bluetooth.", "0/1"),
    "bluetooth_scan_always_enabled": ("Scan Bluetooth permanent (localisation).", "0/1"),
    "airplane_mode_on": ("Mode avion.", "0/1"),
    "mobile_data": ("Données mobiles activées.", "0/1"),
    "data_roaming": ("Données en itinérance.", "0/1 — attention aux frais"),
    "private_dns_mode": ("Mode du DNS privé (DNS over TLS).", "off, opportunistic, hostname"),
    "private_dns_specifier": ("Nom d'hôte du DNS privé.", "ex. dns.google, one.one.one.one"),
    "http_proxy": ("Proxy HTTP global.", "host:port ou :0 pour supprimer"),
    "captive_portal_mode": ("Détection des portails captifs Wi-Fi.", "0 off, 1 invite, 2 évite"),
    "captive_portal_detection_enabled": ("Vérification d'accès Internet des réseaux Wi-Fi.", "0/1"),
    "nfc_payment_default_component": ("Application de paiement NFC par défaut.", "composant Android"),
    "wifi_networks_available_notification_on": ("Notifier quand des réseaux ouverts sont disponibles.", "0/1"),
    "network_scoring_provisioned": ("Fournisseur de notation de réseaux provisionné.", "0/1"),
    # ---- développeur / adb
    "adb_enabled": ("Débogage USB.", "0/1"),
    "adb_wifi_enabled": ("Débogage sans fil.", "0/1"),
    "development_settings_enabled": ("Options pour les développeurs visibles.", "0/1"),
    "stay_on_while_plugged_in": ("Rester allumé pendant la charge.", "0 non, 1 USB, 2 secteur, 4 sans fil (sommes possibles : 3, 7)"),
    "install_non_market_apps": ("Autoriser l'installation d'applications hors Play Store.", "0/1"),
    "verifier_verify_adb_installs": ("Vérifier les applications installées via ADB.", "0/1"),
    "package_verifier_enable": ("Vérification des applications (Play Protect).", "0/1"),
    "debug_app": ("Application en attente de débogueur.", "nom de paquet"),
    "wait_for_debugger": ("Attendre un débogueur au lancement de l'app choisie.", "0/1"),
    "always_finish_activities": ("Détruire les activités dès qu'on les quitte (test mémoire).", "0/1 — dégrade l'expérience"),
    "force_gpu_rendering": ("Force le rendu 2D par le GPU.", "0/1"),
    "debug_layout": ("Affiche les limites de mise en page.", "true/false"),
    "usb_mass_storage_enabled": ("Stockage de masse USB.", "0/1"),
    "mock_location": ("Autoriser les positions simulées (ancien réglage).", "0/1"),
    "hidden_api_policy": ("Politique d'accès aux API cachées d'Android.", "0 off, 1 avertir, 2 refuser..."),
    # ---- batterie
    "low_power": ("Économiseur de batterie.", "0/1"),
    "low_power_trigger_level": ("Seuil d'activation automatique de l'économiseur (%).", "ex. 15"),
    "adaptive_battery_management_enabled": ("Batterie adaptative (limite les applis peu utilisées).", "0/1"),
    "app_standby_enabled": ("Mise en veille des applications inactives.", "0/1"),
    "automatic_power_save_mode": ("Économiseur automatique.", "0 par seuil, 1 routine"),
    "battery_estimates_last_update_time": ("Dernière mise à jour des estimations d'autonomie.", "horodatage ms"),
    "battery_saver_constants": ("Paramètres détaillés de l'économiseur.", "liste clé=valeur"),
    "activity_manager_constants": ("Paramètres avancés du gestionnaire d'activités (processus en cache…).", "liste clé=valeur"),
    # ---- sécurité / vie privée
    "lockscreen.disabled": ("Verrouillage d'écran désactivé.", "0/1"),
    "lock_screen_allow_private_notifications": ("Afficher le contenu des notifications sur l'écran verrouillé.", "0/1"),
    "lock_screen_show_notifications": ("Notifications sur l'écran verrouillé.", "0/1"),
    "location_mode": ("Mode de localisation (ancien).", "0 off, 3 haute précision"),
    "location_providers_allowed": ("Fournisseurs de position autorisés (ancien).", "gps,network"),
    "android_id": ("Identifiant unique de l'appareil (par utilisateur/app).", "lecture seule conseillée"),
    "accessibility_enabled": ("Services d'accessibilité actifs.", "0/1"),
    "enabled_accessibility_services": ("Liste des services d'accessibilité activés.", "composants séparés par :"),
    "enabled_notification_listeners": ("Applications autorisées à lire les notifications.", "composants séparés par :"),
    "default_input_method": ("Clavier par défaut.", "composant Android"),
    "enabled_input_methods": ("Claviers activés.", "composants séparés par :"),
    "assistant": ("Assistant vocal par défaut.", "composant Android"),
    "voice_interaction_service": ("Service d'interaction vocale.", "composant Android"),
    "autofill_service": ("Service de saisie automatique (mots de passe).", "composant Android"),
    "user_setup_complete": ("Assistant de configuration initiale terminé.", "0/1"),
    "device_provisioned": ("Appareil configuré au premier démarrage.", "0/1"),
    "tap_to_wake": ("Toucher l'écran pour le réveiller.", "0/1"),
    "doze_enabled": ("Mode Doze (économie en veille profonde).", "0/1"),
    "ambient_tilt_to_wake": ("Réveil par inclinaison.", "0/1"),
    # ---- système
    "device_name": ("Nom de l'appareil (réseau, Bluetooth).", "texte libre"),
    "bluetooth_name": ("Nom Bluetooth.", "texte libre"),
    "auto_time": ("Date et heure automatiques via le réseau.", "0/1"),
    "auto_time_zone": ("Fuseau horaire automatique.", "0/1"),
    "time_12_24": ("Format de l'heure.", "12 ou 24"),
    "date_format": ("Format de la date.", "ex. dd-MM-yyyy"),
    "ntp_server": ("Serveur de temps NTP.", "nom d'hôte"),
    "send_action_app_error": ("Proposer d'envoyer un rapport lors d'un plantage.", "0/1"),
    "anr_show_background": ("Afficher les « application ne répond pas » pour les apps en arrière-plan.", "0/1"),
    "show_processes": ("Afficher les statistiques des processus.", "0/1"),
    "sysui_qs_tiles": ("Tuiles des réglages rapides.", "liste séparée par des virgules"),
    "navigation_mode": ("Mode de navigation.", "0 3 boutons, 1 2 boutons, 2 gestes"),
    "heads_up_notifications_enabled": ("Notifications flottantes (heads-up).", "0/1"),
    "emergency_affordance_needed": ("Raccourci d'appel d'urgence requis.", "0/1"),
    "multi_sim_data_call": ("SIM utilisée pour les données mobiles.", "index de SIM"),
    "preferred_network_mode": ("Type de réseau mobile préféré.", "entier (3G/4G/5G selon version)"),
    "wifi_display_on": ("Affichage sans fil (Miracast).", "0/1"),
    "sleep_timeout": ("Délai avant écran de veille/verrouillage.", "millisecondes"),
}

_PATTERNS = [
    (r"(^|_)volume", "Réglage de volume.", "valeur numérique"),
    (r"(^|_)(wifi|wlan)", "Réglage du Wi-Fi.", "dépend de la clé"),
    (r"bluetooth", "Réglage Bluetooth.", "dépend de la clé"),
    (r"(^|_)(nfc)", "Réglage NFC.", "dépend de la clé"),
    (r"(^|_)(location|gps)", "Réglage de localisation.", "dépend de la clé"),
    (r"(battery|power|doze|standby)", "Réglage d'énergie / batterie.", "dépend de la clé"),
    (r"(notification|notif)", "Réglage des notifications.", "dépend de la clé"),
    (r"(anim|refresh|display|screen|brightness|rotation)", "Réglage d'affichage.", "dépend de la clé"),
    (r"(sound|ring|vibrat|haptic|audio)", "Réglage du son / vibrations.", "dépend de la clé"),
    (r"(lock|keyguard|biometric|fingerprint|face)", "Réglage de verrouillage / biométrie.", "dépend de la clé"),
    (r"(accessib|talkback|magnif|color_inversion|daltonizer)", "Réglage d'accessibilité.", "dépend de la clé"),
    (r"(adb|debug|developer|development)", "Réglage développeur.", "dépend de la clé"),
    (r"(privacy|permission|consent|tracking|analytics|usage_stat|telemetry)", "Réglage de vie privée / données.", "dépend de la clé"),
    (r"(time|date|zone|ntp)", "Réglage de date / heure.", "dépend de la clé"),
    (r"(sim|mobile|data|apn|roaming|telephony|network)", "Réglage réseau mobile.", "dépend de la clé"),
    (r"(^|_)(enabled|on)$|^(enable|is_)", "Interrupteur : active ou désactive une fonction.", "généralement 0 (non) / 1 (oui)"),
]

NS_HELP = {
    "system": "Réglages utilisateur « simples » (luminosité, son, rotation…). Modifiables sans permission spéciale.",
    "secure": "Réglages sensibles (sécurité, claviers, accessibilité, localisation). Peut exiger WRITE_SECURE_SETTINGS (via ADB : autorisé).",
    "global": "Réglages valables pour tous les utilisateurs de l'appareil (réseau, développeur, batterie, animations).",
}


def explain_ex(ns: str, key: str, value: str = "") -> tuple[str, str, str]:
    """-> (explication, valeurs possibles, niveau) ; niveau = doc | inferred | unknown"""
    from .settings_more import MORE, infer
    if key in KNOWN:
        return (*KNOWN[key], "doc")
    if key in MORE:
        return (*MORE[key], "doc")
    off = official().get((ns, key))
    if off:
        return off, "voir la description (valeurs indiquées dans le texte officiel)", "official"
    return infer(ns, key, value)


_OFFICIAL: dict = {}


def official() -> dict:
    """Constantes officielles Settings.System/Secure/Global d'Android (AOSP, licence Apache 2.0), texte d'origine en anglais."""
    if not _OFFICIAL:
        import json
        from pathlib import Path
        try:
            for r in json.loads((Path(__file__).with_name("aosp_settings.json")).read_text(encoding="utf-8")):
                if r["doc"]:
                    note = " [réglage interne d'Android, non destiné aux applications]" if r["hidden"] else ""
                    dep = " [obsolète]" if r["dep"] else ""
                    _OFFICIAL[(r["ns"], r["key"])] = "Documentation officielle Android (anglais) : " + r["doc"][:700] + note + dep
        except (OSError, ValueError, KeyError):
            pass
        _OFFICIAL.setdefault(("", ""), "")
    return _OFFICIAL


def explain(ns: str, key: str, value: str = "") -> tuple[str, str, bool]:
    """-> (explication, valeurs possibles, documenté?)"""
    t, v, lvl = explain_ex(ns, key, value)
    return t, v, lvl in ("doc", "official")
