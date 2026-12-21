# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Contenu « grand public » : recettes en un clic, interrupteurs, curseurs, noms d'applications."""
from __future__ import annotations

import re

# ----------------------------------------------------------------- recettes
# steps : liste de commandes `adb shell` ; undo : pour revenir en arrière
RECIPES = [
    {"id": "fast", "icon": "⚡", "title": "Rendre le téléphone plus rapide",
     "desc": "Réduit les animations et vide les fichiers temporaires. Effet visible tout de suite, sans risque.",
     "steps": ["settings put global window_animation_scale 0.5", "settings put global transition_animation_scale 0.5",
               "settings put global animator_duration_scale 0.5", "pm trim-caches 999G"],
     "undo": ["settings put global window_animation_scale 1", "settings put global transition_animation_scale 1",
              "settings put global animator_duration_scale 1"]},
    {"id": "space", "icon": "🧹", "title": "Libérer de l'espace",
     "desc": "Supprime les fichiers temporaires de toutes les applications. Vos photos et données restent intactes.",
     "steps": ["pm trim-caches 999G", "sm fstrim"], "undo": []},
    {"id": "deep", "icon": "🚀", "title": "Optimisation profonde",
     "desc": "Réorganise les applications pour qu'elles démarrent plus vite. Peut prendre plusieurs minutes : laissez le téléphone branché.",
     "steps": ["cmd package compile -m speed-profile -a"], "undo": ["cmd package compile --reset -a"], "long": True},
    {"id": "battery", "icon": "🔋", "title": "Économiser la batterie",
     "desc": "Active l'économiseur, passe la luminosité en automatique et éteint l'écran plus vite.",
     "steps": ["settings put global low_power 1", "settings put system screen_brightness_mode 1",
               "settings put system screen_off_timeout 30000"],
     "undo": ["settings put global low_power 0", "settings put system screen_off_timeout 120000"]},
    {"id": "focus", "icon": "🎯", "title": "Ne pas être dérangé",
     "desc": "Active le mode « Ne pas déranger » (seules les alertes prioritaires passent).",
     "steps": ["cmd notification set_dnd priority"], "undo": ["cmd notification set_dnd off"]},
    {"id": "demo", "icon": "🎬", "title": "Mode présentation",
     "desc": "Écran toujours allumé pendant la charge, touches visibles à l'écran : parfait pour montrer le téléphone.",
     "steps": ["svc power stayon true", "settings put system show_touches 1", "settings put system screen_off_timeout 600000"],
     "undo": ["svc power stayon false", "settings put system show_touches 0", "settings put system screen_off_timeout 120000"]},
    {"id": "reset", "icon": "↩️", "title": "Tout remettre normal",
     "desc": "Annule les réglages de vitesse, d'affichage et de présentation faits avec cette application.",
     "steps": ["settings put global window_animation_scale 1", "settings put global transition_animation_scale 1",
               "settings put global animator_duration_scale 1", "settings put global low_power 0",
               "settings put system show_touches 0", "svc power stayon false", "cmd notification set_dnd off",
               "wm density reset", "wm size reset"], "undo": []},
]

# ------------------------------------------------------------ interrupteurs
# get : commande renvoyant l'état ; on : valeur(s) considérée(s) comme « activé »
TOGGLES = [
    {"id": "wifi", "icon": "📶", "title": "Wi-Fi", "get": "settings get global wifi_on", "on": ["1", "2"],
     "set_on": "svc wifi enable", "set_off": "svc wifi disable"},
    {"id": "bluetooth", "icon": "🎧", "title": "Bluetooth", "get": "settings get global bluetooth_on", "on": ["1"],
     "set_on": "svc bluetooth enable", "set_off": "svc bluetooth disable"},
    {"id": "data", "icon": "📡", "title": "Données mobiles", "get": "settings get global mobile_data", "on": ["1"],
     "set_on": "svc data enable", "set_off": "svc data disable"},
    {"id": "airplane", "icon": "✈️", "title": "Mode avion", "get": "settings get global airplane_mode_on", "on": ["1"],
     "set_on": "cmd connectivity airplane-mode enable", "set_off": "cmd connectivity airplane-mode disable"},
    {"id": "location", "icon": "📍", "title": "Localisation", "get": "settings get secure location_mode", "on": ["1", "2", "3"],
     "set_on": "cmd location set-location-enabled true", "set_off": "cmd location set-location-enabled false"},
    {"id": "dark", "icon": "🌙", "title": "Mode sombre", "get": "cmd uimode night", "on": ["yes"], "parse": "night",
     "set_on": "cmd uimode night yes", "set_off": "cmd uimode night no"},
    {"id": "rotation", "icon": "🔄", "title": "Rotation automatique", "get": "settings get system accelerometer_rotation", "on": ["1"],
     "set_on": "settings put system accelerometer_rotation 1", "set_off": "settings put system accelerometer_rotation 0"},
    {"id": "awake", "icon": "☕", "title": "Écran allumé pendant la charge", "get": "settings get global stay_on_while_plugged_in",
     "on": ["1", "2", "3", "4", "5", "6", "7"], "set_on": "svc power stayon true", "set_off": "svc power stayon false"},
    {"id": "saver", "icon": "🔋", "title": "Économiseur de batterie", "get": "settings get global low_power", "on": ["1"],
     "set_on": "settings put global low_power 1", "set_off": "settings put global low_power 0"},
    {"id": "touches", "icon": "👆", "title": "Afficher mes touchers", "get": "settings get system show_touches", "on": ["1"],
     "set_on": "settings put system show_touches 1", "set_off": "settings put system show_touches 0"},
]

# ---------------------------------------------------------------- curseurs / choix
SLIDERS = [
    {"id": "brightness", "icon": "🔆", "title": "Luminosité", "min": 1, "max": 255, "get": "settings get system screen_brightness",
     "set": ["settings put system screen_brightness_mode 0", "settings put system screen_brightness {v}"]},
    {"id": "volume", "icon": "🔊", "title": "Volume du son (médias)", "min": 0, "max": 15,
     "get": "media volume --stream 3 --get", "parse": "volume", "set": ["media volume --stream 3 --set {v}"]},
]
CHOICES = [
    {"id": "fontsize", "icon": "🔠", "title": "Taille du texte", "get": "settings get system font_scale",
     "options": [["0.85", "Petit"], ["1.0", "Normal"], ["1.15", "Grand"], ["1.3", "Très grand"]],
     "set": "settings put system font_scale {v}"},
    {"id": "sleep", "icon": "⏱️", "title": "Extinction de l'écran après", "get": "settings get system screen_off_timeout",
     "options": [["15000", "15 secondes"], ["30000", "30 secondes"], ["60000", "1 minute"], ["120000", "2 minutes"],
                 ["300000", "5 minutes"], ["600000", "10 minutes"]],
     "set": "settings put system screen_off_timeout {v}"},
    {"id": "anim", "icon": "🎞️", "title": "Vitesse des animations", "get": "settings get global window_animation_scale",
     "options": [["0", "Aucune (très rapide)"], ["0.5", "Rapide"], ["1.0", "Normale"], ["1.5", "Lente"]],
     "set": ["settings put global window_animation_scale {v}", "settings put global transition_animation_scale {v}",
             "settings put global animator_duration_scale {v}"]},
]

SYSTEM_BUTTONS = [
    ("🏠", "Accueil", "KEYCODE_HOME"), ("◀️", "Retour", "KEYCODE_BACK"), ("▣", "Applications récentes", "KEYCODE_APP_SWITCH"),
    ("⏻", "Marche/arrêt", "KEYCODE_POWER"), ("🔉", "Volume −", "KEYCODE_VOLUME_DOWN"), ("🔊", "Volume +", "KEYCODE_VOLUME_UP"),
    ("🔔", "Notifications", "__notif"), ("⚙️", "Réglages rapides", "__quick"), ("📷", "Appareil photo", "KEYCODE_CAMERA"),
]

POWER_ACTIONS = [
    {"id": "reboot", "icon": "🔁", "title": "Redémarrer", "cmd": ["reboot"], "adb": True},
    {"id": "sleep", "icon": "🌙", "title": "Mettre l'écran en veille", "cmd": ["shell", "input keyevent KEYCODE_SLEEP"]},
    {"id": "wake", "icon": "☀️", "title": "Réveiller l'écran", "cmd": ["shell", "input keyevent KEYCODE_WAKEUP"]},
    {"id": "recovery", "icon": "🛠️", "title": "Redémarrer en mode récupération", "cmd": ["reboot", "recovery"], "adb": True, "danger": True},
    {"id": "off", "icon": "⏻", "title": "Éteindre", "cmd": ["shell", "reboot -p"], "danger": True},
]

# ---------------------------------------------------------------- noms d'applications
KNOWN_APPS = {
    "com.whatsapp": "WhatsApp", "com.facebook.katana": "Facebook", "com.instagram.android": "Instagram",
    "com.snapchat.android": "Snapchat", "com.zhiliaoapp.musically": "TikTok", "com.twitter.android": "X (Twitter)",
    "org.telegram.messenger": "Telegram", "org.thoughtcrime.securesms": "Signal", "com.facebook.orca": "Messenger",
    "com.spotify.music": "Spotify", "com.netflix.mediaclient": "Netflix", "com.amazon.mShop.android.shopping": "Amazon",
    "com.google.android.youtube": "YouTube", "com.google.android.gm": "Gmail", "com.google.android.apps.maps": "Google Maps",
    "com.google.android.apps.photos": "Google Photos", "com.android.chrome": "Chrome", "com.google.android.googlequicksearchbox": "Google",
    "com.google.android.apps.messaging": "Messages", "com.google.android.dialer": "Téléphone", "com.google.android.contacts": "Contacts",
    "com.google.android.calendar": "Agenda", "com.google.android.apps.docs": "Google Drive", "com.android.vending": "Play Store",
    "com.google.android.gms": "Services Google Play", "com.google.android.apps.tachyon": "Google Meet",
    "com.google.android.apps.youtube.music": "YouTube Music", "com.google.android.keep": "Keep",
    "com.microsoft.office.outlook": "Outlook", "com.microsoft.teams": "Teams", "us.zoom.videomeetings": "Zoom",
    "com.discord": "Discord", "com.linkedin.android": "LinkedIn", "com.pinterest": "Pinterest", "com.reddit.frontpage": "Reddit",
    "com.samsung.android.messaging": "Messages Samsung", "com.samsung.android.dialer": "Téléphone Samsung",
    "com.sec.android.app.camera": "Appareil photo Samsung", "com.android.camera": "Appareil photo", "com.android.settings": "Réglages",
    "com.miui.gallery": "Galerie Xiaomi", "com.android.mms": "Messages", "com.android.contacts": "Contacts",
    "com.android.dialer": "Téléphone", "com.sec.android.gallery3d": "Galerie Samsung", "com.paypal.android.p2pmobile": "PayPal",
    "com.ubercab": "Uber", "com.booking": "Booking.com", "fr.leboncoin": "leboncoin", "com.waze": "Waze",
    "com.dropbox.android": "Dropbox", "com.google.android.apps.fitness": "Google Fit", "com.shazam.android": "Shazam",
}
_NOISE = {"com", "org", "net", "fr", "io", "android", "app", "apps", "mobile", "free", "lite", "google", "client", "main", "release"}


def app_name(pkg: str) -> str:
    if pkg in KNOWN_APPS:
        return KNOWN_APPS[pkg]
    parts = [p for p in re.split(r"[._]", pkg) if p and p.lower() not in _NOISE]
    word = parts[-1] if parts else pkg.split(".")[-1]
    return word[:1].upper() + word[1:]


def parse_state(t: dict, out: str) -> bool:
    out = out.strip().lower()
    if t.get("parse") == "night":
        return "yes" in out
    return out in t["on"]
