# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Catalogue d'actions ADB (declaratif). Chaque action = une commande parametrable."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from .adb import ADB, Result, sq

OUT = Path.home() / "Documents" / "AndroidTools"


@dataclass
class P:
    """Parametre d'action. kind: text | file | savefile | choice"""
    name: str
    label: str
    default: str = ""
    kind: str = "text"
    choices: tuple = ()


@dataclass
class Action:
    cat: str
    name: str
    desc: str
    shell: str = ""                 # commande executee dans `adb shell` ({param} auto-quote)
    adb: tuple = ()                 # OU arguments adb directs ({param} brut)
    params: tuple = ()
    danger: bool = False
    timeout: int = 60
    global_cmd: bool = False        # commande adb sans -s
    multi: tuple = ()               # OU plusieurs commandes shell executees a la suite


def out_path(name: str, ext: str) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    return str(OUT / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.{ext}")


def run_action(adb: ADB, a: Action, values: dict) -> str:
    q = {k: sq(v) for k, v in values.items()}
    raw = dict(values)
    raw["auto_png"] = out_path("capture", "png")
    raw["auto_mp4"] = out_path("record", "mp4")
    raw["auto_txt"] = out_path("rapport", "txt")
    lines = []
    if a.name == "Capture d'écran":
        png = adb.screencap_png()
        if not png:
            return "Échec de la capture."
        Path(raw["auto_png"]).write_bytes(png)
        return "Capture enregistrée : " + raw["auto_png"]
    if a.multi:
        for c in a.multi:
            r = adb.shell(c.format(**q), timeout=a.timeout)
            lines.append(f"$ {c.format(**q)}\n{r.text}")
    elif a.shell:
        cmd = a.shell.format(**q)
        r = adb.shell(cmd, timeout=a.timeout)
        lines.append(f"$ {cmd}\n{r.text}")
    elif a.adb:
        args = [x.format(**raw) for x in a.adb]
        r = adb.run(*args, timeout=a.timeout, global_cmd=a.global_cmd)
        lines.append("$ adb " + " ".join(args) + "\n" + r.text)
        if "auto_" in " ".join(a.adb):
            lines.append("Fichier : " + [x for x in args if str(OUT) in x][0])
    return "\n".join(lines)


def S(**kw):  # raccourci
    return Action(**kw)


CATALOG: list[Action] = [
    # ---------------- Informations ----------------
    S(cat="Infos", name="Modèle / Android / build", desc="Propriétés principales",
      multi=("getprop ro.product.manufacturer", "getprop ro.product.model", "getprop ro.build.version.release",
             "getprop ro.build.version.sdk", "getprop ro.build.display.id", "getprop ro.product.cpu.abi",
             "getprop ro.build.version.security_patch")),
    S(cat="Infos", name="Batterie", desc="État, niveau, température, santé", shell="dumpsys battery"),
    S(cat="Infos", name="Mémoire (RAM)", desc="/proc/meminfo", shell="cat /proc/meminfo | head -n 12"),
    S(cat="Infos", name="Stockage", desc="df des partitions", shell="df -h"),
    S(cat="Infos", name="CPU / processus gourmands", desc="top (1 itération)", shell="top -b -n 1 -m 15"),
    S(cat="Infos", name="Résolution / DPI", desc="wm size & density", multi=("wm size", "wm density")),
    S(cat="Infos", name="Adresse IP Wi-Fi", desc="wlan0", shell="ip -f inet addr show wlan0"),
    S(cat="Infos", name="Numéro de série / IMEI*", desc="*IMEI nécessite parfois root", multi=("getprop ro.serialno", "service call iphonesubinfo 1")),
    S(cat="Infos", name="Capteurs", desc="dumpsys sensorservice", shell="dumpsys sensorservice | head -n 60"),
    S(cat="Infos", name="Wi-Fi (dumpsys)", desc="Réseau actuel", shell="dumpsys wifi | grep -E 'mWifiInfo|SSID' | head -n 10"),
    S(cat="Infos", name="Activité au premier plan", desc="App affichée", shell="dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity'"),
    S(cat="Infos", name="Toutes les propriétés", desc="getprop complet", shell="getprop"),
    S(cat="Infos", name="Rapport de bug complet", desc="Enregistre bugreport.zip", adb=("bugreport", "{auto_txt}"), timeout=300),

    # ---------------- Alimentation ----------------
    S(cat="Alimentation", name="Redémarrer", desc="Reboot normal", adb=("reboot",), danger=True),
    S(cat="Alimentation", name="Redémarrer en recovery", desc="", adb=("reboot", "recovery"), danger=True),
    S(cat="Alimentation", name="Redémarrer en bootloader", desc="", adb=("reboot", "bootloader"), danger=True),
    S(cat="Alimentation", name="Éteindre", desc="", shell="reboot -p", danger=True),
    S(cat="Alimentation", name="Réveiller l'écran", desc="", shell="input keyevent KEYCODE_WAKEUP"),
    S(cat="Alimentation", name="Verrouiller l'écran", desc="", shell="input keyevent KEYCODE_SLEEP"),
    S(cat="Alimentation", name="Rester allumé (branché)", desc="on/off", params=(P("v", "1=oui 0=non", "1"),),
      shell="svc power stayon {v}"),
    S(cat="Alimentation", name="Simuler batterie", desc="Niveau factice (reset: 'Réinitialiser batterie')",
      params=(P("lvl", "Niveau %", "15"),), shell="dumpsys battery set level {lvl}"),
    S(cat="Alimentation", name="Réinitialiser batterie", desc="", shell="dumpsys battery reset"),
    S(cat="Alimentation", name="Mode économie d'énergie", desc="1=on 0=off", params=(P("v", "1/0", "1"),),
      shell="settings put global low_power {v}"),

    # ---------------- Optimisation ----------------
    S(cat="Optimisation", name="Animations x0.5 (plus fluide)", desc="Réduit window/transition/animator",
      multi=("settings put global window_animation_scale 0.5", "settings put global transition_animation_scale 0.5",
             "settings put global animator_duration_scale 0.5")),
    S(cat="Optimisation", name="Animations désactivées", desc="Ressenti très rapide",
      multi=("settings put global window_animation_scale 0", "settings put global transition_animation_scale 0",
             "settings put global animator_duration_scale 0")),
    S(cat="Optimisation", name="Animations normales", desc="Rétablir x1",
      multi=("settings put global window_animation_scale 1", "settings put global transition_animation_scale 1",
             "settings put global animator_duration_scale 1")),
    S(cat="Optimisation", name="Compiler toutes les apps (speed-profile)", desc="Peut durer plusieurs minutes",
      shell="cmd package compile -m speed-profile -a", timeout=1800),
    S(cat="Optimisation", name="Compiler toutes les apps (speed)", desc="Plus agressif, plus de stockage",
      shell="cmd package compile -m speed -a", timeout=3600),
    S(cat="Optimisation", name="Réinitialiser la compilation", desc="",
      shell="cmd package compile --reset -a", timeout=1800),
    S(cat="Optimisation", name="Vider les caches de toutes les apps", desc="Libère de l'espace",
      shell="pm trim-caches 999G", timeout=300),
    S(cat="Optimisation", name="TRIM du stockage (fstrim)", desc="Root requis sur certains appareils",
      shell="sm fstrim", timeout=300),
    S(cat="Optimisation", name="Limiter processus d'arrière-plan", desc="0=illimité, 1-4=limite",
      params=(P("n", "Limite", "4"),), shell="settings put global activity_manager_constants max_cached_processes={n}"),
    S(cat="Optimisation", name="Forcer le rendu GPU", desc="Active hardware UI", shell="setprop debug.hwui.renderer skiagl"),
    S(cat="Optimisation", name="Forcer 4x MSAA", desc="Jeux plus lisses (OpenGL ES 2)", shell="setprop debug.egl.force_msaa true"),
    S(cat="Optimisation", name="Désactiver la télémétrie Google (stats)", desc="Réduit l'activité en arrière-plan",
      multi=("settings put global netstats_enabled 0",)),
    S(cat="Optimisation", name="Mode Doze forcé (idle)", desc="Test d'économie d'énergie", multi=("dumpsys deviceidle force-idle",)),
    S(cat="Optimisation", name="Sortir du mode Doze", desc="", shell="dumpsys deviceidle unforce"),
    S(cat="Optimisation", name="Réinitialiser stats batterie", desc="", shell="dumpsys batterystats --reset"),
    S(cat="Optimisation", name="Défragmenter / maintenance idle", desc="Lance la maintenance en veille",
      shell="cmd jobscheduler run -f android 1", timeout=120),
    S(cat="Optimisation", name="Fréquence d'écran max", desc="Force le taux de rafraîchissement (Hz)",
      params=(P("hz", "Hz", "120"),), multi=("settings put system peak_refresh_rate {hz}", "settings put system min_refresh_rate {hz}")),
    S(cat="Optimisation", name="Fréquence d'écran auto", desc="Retire le forçage",
      multi=("settings delete system peak_refresh_rate", "settings delete system min_refresh_rate")),

    # ---------------- Affichage ----------------
    S(cat="Affichage", name="Changer la densité (DPI)", desc="Ex. 420", params=(P("d", "DPI", "420"),), shell="wm density {d}"),
    S(cat="Affichage", name="Réinitialiser la densité", desc="", shell="wm density reset"),
    S(cat="Affichage", name="Changer la résolution", desc="Ex. 1080x2400", params=(P("r", "LxH", "1080x2400"),), shell="wm size {r}"),
    S(cat="Affichage", name="Réinitialiser la résolution", desc="", shell="wm size reset"),
    S(cat="Affichage", name="Luminosité", desc="0-255", params=(P("b", "Valeur", "128"),),
      multi=("settings put system screen_brightness_mode 0", "settings put system screen_brightness {b}")),
    S(cat="Affichage", name="Luminosité auto", desc="", shell="settings put system screen_brightness_mode 1"),
    S(cat="Affichage", name="Délai de veille", desc="Millisecondes", params=(P("ms", "ms", "120000"),),
      shell="settings put system screen_off_timeout {ms}"),
    S(cat="Affichage", name="Rotation auto", desc="1/0", params=(P("v", "1/0", "1"),), shell="settings put system accelerometer_rotation {v}"),
    S(cat="Affichage", name="Rotation forcée", desc="0,1,2,3", params=(P("r", "Rotation", "1"),),
      multi=("settings put system accelerometer_rotation 0", "settings put system user_rotation {r}")),
    S(cat="Affichage", name="Mode sombre", desc="yes / no / auto", params=(P("m", "Mode", "yes", "choice", ("yes", "no", "auto")),),
      shell="cmd uimode night {m}"),
    S(cat="Affichage", name="Taille de police", desc="0.85 – 1.3", params=(P("s", "Échelle", "1.0"),), shell="settings put system font_scale {s}"),
    S(cat="Affichage", name="Afficher les touches (debug)", desc="1/0", params=(P("v", "1/0", "1"),), shell="settings put system show_touches {v}"),
    S(cat="Affichage", name="Position du pointeur (debug)", desc="1/0", params=(P("v", "1/0", "1"),), shell="settings put system pointer_location {v}"),
    S(cat="Affichage", name="Capture d'écran", desc="Enregistrée dans Documents/AndroidTools",
      shell="screencap"),  # intercepté dans run_action
    S(cat="Affichage", name="Enregistrer l'écran (30s)", desc="Vidéo MP4 sur l'appareil",
      shell="screenrecord --time-limit 30 /sdcard/rec.mp4", timeout=45),
    S(cat="Affichage", name="Récupérer l'enregistrement", desc="/sdcard/rec.mp4 → PC", adb=("pull", "/sdcard/rec.mp4", "{auto_mp4}"), timeout=120),

    # ---------------- Réseau ----------------
    S(cat="Réseau", name="Wi-Fi", desc="enable / disable", params=(P("m", "Mode", "enable", "choice", ("enable", "disable")),), shell="svc wifi {m}"),
    S(cat="Réseau", name="Données mobiles", desc="enable / disable", params=(P("m", "Mode", "enable", "choice", ("enable", "disable")),), shell="svc data {m}"),
    S(cat="Réseau", name="Mode avion", desc="1/0",
      params=(P("v", "1/0", "1"),), multi=("cmd connectivity airplane-mode {v}",)),
    S(cat="Réseau", name="Bluetooth", desc="enable / disable", params=(P("m", "Mode", "enable", "choice", ("enable", "disable")),), shell="svc bluetooth {m}"),
    S(cat="Réseau", name="NFC", desc="enable / disable", params=(P("m", "Mode", "enable", "choice", ("enable", "disable")),), shell="svc nfc {m}"),
    S(cat="Réseau", name="Localisation", desc="1/0", params=(P("v", "1/0", "1"),), shell="cmd location set-location-enabled {v}"),
    S(cat="Réseau", name="DNS privé", desc="Nom d'hôte (ex. dns.google)", params=(P("h", "Hôte", "dns.google"),),
      multi=("settings put global private_dns_mode hostname", "settings put global private_dns_specifier {h}")),
    S(cat="Réseau", name="DNS privé : auto", desc="", shell="settings put global private_dns_mode opportunistic"),
    S(cat="Réseau", name="Proxy global", desc="host:port", params=(P("p", "host:port", "192.168.1.10:8888"),), shell="settings put global http_proxy {p}"),
    S(cat="Réseau", name="Supprimer le proxy", desc="", shell="settings put global http_proxy :0"),
    S(cat="Réseau", name="Ping", desc="4 paquets", params=(P("h", "Hôte", "8.8.8.8"),), shell="ping -c 4 {h}"),
    S(cat="Réseau", name="Connexions actives", desc="netstat", shell="netstat -tun"),
    S(cat="Réseau", name="Activer ADB sans fil (tcpip)", desc="Puis 'adb connect IP:5555'", adb=("tcpip", "5555")),
    S(cat="Réseau", name="Connecter (Wi-Fi)", desc="IP:port", params=(P("a", "IP:port", "192.168.1.20:5555"),), adb=("connect", "{a}"), global_cmd=True),
    S(cat="Réseau", name="Associer (pair Android 11+)", desc="IP:port + code",
      params=(P("a", "IP:port", ""), P("c", "Code", "")), adb=("pair", "{a}", "{c}"), global_cmd=True),
    S(cat="Réseau", name="Déconnecter tout", desc="", adb=("disconnect",), global_cmd=True),
    S(cat="Réseau", name="Redirection de port", desc="tcp local → appareil",
      params=(P("l", "Local", "8080"), P("r", "Appareil", "8080")), adb=("forward", "tcp:{l}", "tcp:{r}")),
    S(cat="Réseau", name="Redirection inverse", desc="appareil → PC",
      params=(P("r", "Appareil", "8080"), P("l", "PC", "8080")), adb=("reverse", "tcp:{r}", "tcp:{l}")),

    # ---------------- Son ----------------
    S(cat="Son", name="Volume +", desc="", shell="input keyevent KEYCODE_VOLUME_UP"),
    S(cat="Son", name="Volume −", desc="", shell="input keyevent KEYCODE_VOLUME_DOWN"),
    S(cat="Son", name="Muet", desc="", shell="input keyevent KEYCODE_VOLUME_MUTE"),
    S(cat="Son", name="Régler volume média", desc="0-15", params=(P("v", "Volume", "8"),), shell="media volume --stream 3 --set {v}"),
    S(cat="Son", name="Média : lecture/pause", desc="", shell="input keyevent KEYCODE_MEDIA_PLAY_PAUSE"),
    S(cat="Son", name="Média : suivant", desc="", shell="input keyevent KEYCODE_MEDIA_NEXT"),
    S(cat="Son", name="Média : précédent", desc="", shell="input keyevent KEYCODE_MEDIA_PREVIOUS"),

    # ---------------- Sécurité / Dev ----------------
    S(cat="Système", name="Options développeur ON", desc="", shell="settings put global development_settings_enabled 1"),
    S(cat="Système", name="Débogage USB ON", desc="", shell="settings put global adb_enabled 1"),
    S(cat="Système", name="Lire un réglage", desc="namespace + clé",
      params=(P("ns", "Namespace", "global", "choice", ("global", "system", "secure")), P("k", "Clé", "device_name")),
      shell="settings get {ns} {k}"),
    S(cat="Système", name="Modifier un réglage", desc="settings put",
      params=(P("ns", "Namespace", "global", "choice", ("global", "system", "secure")), P("k", "Clé", ""), P("v", "Valeur", "")),
      shell="settings put {ns} {k} {v}", danger=True),
    S(cat="Système", name="Lister les réglages", desc="", params=(P("ns", "Namespace", "global", "choice", ("global", "system", "secure")),),
      shell="settings list {ns}"),
    S(cat="Système", name="Nom de l'appareil", desc="", params=(P("n", "Nom", "MonAndroid"),),
      multi=("settings put global device_name {n}", "settings put secure bluetooth_name {n}")),
    S(cat="Système", name="Fuseau horaire", desc="Ex. Europe/Paris", params=(P("z", "Fuseau", "Europe/Paris"),), shell="cmd alarm set-timezone {z}"),
    S(cat="Système", name="Autoriser sources inconnues", desc="Installation d'APK hors store", shell="settings put secure install_non_market_apps 1"),
    S(cat="Système", name="Journal (logcat) dernier extrait", desc="500 dernières lignes", adb=("logcat", "-d", "-t", "500")),
    S(cat="Système", name="Vider le logcat", desc="", adb=("logcat", "-c")),
    S(cat="Système", name="Redémarrer le serveur adb", desc="kill-server + start-server", global_cmd=True, adb=("kill-server",)),
]

CATEGORIES = []
for _a in CATALOG:
    if _a.cat not in CATEGORIES:
        CATEGORIES.append(_a.cat)

# touches utiles pour le panneau de contrôle
KEYS = [("⌂ Accueil", "KEYCODE_HOME"), ("◀ Retour", "KEYCODE_BACK"), ("▣ Récents", "KEYCODE_APP_SWITCH"),
        ("⏻ Power", "KEYCODE_POWER"), ("Vol +", "KEYCODE_VOLUME_UP"), ("Vol −", "KEYCODE_VOLUME_DOWN"),
        ("Menu", "KEYCODE_MENU"), ("Entrée", "KEYCODE_ENTER"), ("Suppr", "KEYCODE_DEL"), ("Tab", "KEYCODE_TAB"),
        ("▲", "KEYCODE_DPAD_UP"), ("▼", "KEYCODE_DPAD_DOWN"), ("◄", "KEYCODE_DPAD_LEFT"), ("►", "KEYCODE_DPAD_RIGHT"),
        ("OK", "KEYCODE_DPAD_CENTER"), ("Appareil photo", "KEYCODE_CAMERA"), ("Notifications", "__notif"),
        ("Réglages rapides", "__quick"), ("Assistant", "KEYCODE_ASSIST"), ("Capture", "KEYCODE_SYSRQ")]

ACTIVITY_SHORTCUTS = [
    ("Réglages", "android.settings.SETTINGS"), ("Wi-Fi", "android.settings.WIFI_SETTINGS"),
    ("Bluetooth", "android.settings.BLUETOOTH_SETTINGS"), ("Options développeur", "android.settings.APPLICATION_DEVELOPMENT_SETTINGS"),
    ("Applications", "android.settings.APPLICATION_SETTINGS"), ("Stockage", "android.settings.INTERNAL_STORAGE_SETTINGS"),
    ("Batterie", "android.settings.BATTERY_SAVER_SETTINGS"), ("Affichage", "android.settings.DISPLAY_SETTINGS"),
    ("Accessibilité", "android.settings.ACCESSIBILITY_SETTINGS"), ("À propos", "android.settings.DEVICE_INFO_SETTINGS"),
]
