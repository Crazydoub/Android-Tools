# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Serveur web local (127.0.0.1) : l'interface est une page web, le moteur reste Python + adb."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import friendly as fr
from . import messaging as msg
from .adb import ADB, ROOT, download_platform_tools, find_adb, sq
from .settings_db import NS_HELP, explain_ex
from .settings_more import category, sensitivity
from .tools import CATALOG, CATEGORIES, OUT, run_action

WEB = ROOT / "web"
CONFIG = ROOT / "data" / "config.json"
TOKEN = secrets.token_urlsafe(24)
ROUTES: dict[tuple[str, str], callable] = {}


def route(method, path):
    def deco(fn):
        ROUTES[(method, path)] = fn
        return fn
    return deco


class State:
    def __init__(self):
        self.adb = ADB(self._cfg().get("adb_path"))
        self.jobs: dict[str, dict] = {}
        self.contacts: list[msg.Contact] = []
        self.settings_rows: list[tuple] = []
        self.campaign: msg.Campaign | None = None
        self.screen = (1080, 1920)
        self.lock = threading.Lock()

    @staticmethod
    def _cfg():
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def new_job(self, fn, title=""):
        jid = secrets.token_hex(4)
        job = {"id": jid, "title": title, "lines": [], "progress": None, "done": False, "ok": True, "result": None}
        self.jobs[jid] = job

        def log(t):
            job["lines"].append(str(t))

        def run():
            try:
                job["result"] = fn(job, log)
            except Exception as e:  # noqa: BLE001
                job["ok"] = False
                log(f"Erreur : {e}")
            job["done"] = True
        threading.Thread(target=run, daemon=True).start()
        return jid


S = State()


class ApiError(Exception):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


def need_device():
    if not S.adb.available:
        raise ApiError("adb_missing")
    if not S.adb.serial:
        raise ApiError("no_device")


def sh(cmd, timeout=60):
    need_device()
    return S.adb.shell(cmd, timeout=timeout)


def num(s, default=0.0):
    try:
        return float(str(s).strip())
    except ValueError:
        return default


# =================================================================== appareil
@route("GET", "/api/status")
def status(_):
    devs = S.adb.devices() if S.adb.available else []
    if S.adb.serial and S.adb.serial not in [d["serial"] for d in devs]:
        S.adb.serial = None
    if not S.adb.serial:
        ok = [d for d in devs if d["state"] == "device"]
        if ok:
            S.adb.serial = ok[0]["serial"]
    return {"adb": S.adb.available, "adb_path": S.adb.path, "devices": devs, "current": S.adb.serial}


@route("POST", "/api/device")
def set_device(b):
    S.adb.serial = b.get("serial") or None
    return {"ok": True}


@route("POST", "/api/adb/download")
def dl_adb(_):
    def work(job, log):
        log("Téléchargement des outils officiels Google…")
        S.adb.path = download_platform_tools(log)
        log("Terminé.")
    return {"job": S.new_job(work, "Installation d'adb")}


@route("POST", "/api/adb/path")
def set_adb_path(b):
    p = find_adb(b.get("path"))
    if not p:
        raise ApiError("Fichier adb introuvable.")
    S.adb = ADB(p)
    cfg = S._cfg()
    cfg["adb_path"] = p
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return {"ok": True}


@route("POST", "/api/wifi/connect")
def wifi_connect(b):
    r = S.adb.run("connect", b.get("addr", ""), global_cmd=True)
    return {"text": r.text}


@route("POST", "/api/wifi/enable")
def wifi_enable(_):
    need_device()
    return {"text": S.adb.run("tcpip", "5555").text}


@route("GET", "/api/summary")
def summary(_):
    need_device()
    gp = S.adb.getprop
    out = {"brand": gp("ro.product.manufacturer").capitalize(), "model": gp("ro.product.model"),
           "android": gp("ro.build.version.release"), "patch": gp("ro.build.version.security_patch")}
    bat = S.adb.shell("dumpsys battery").out
    lvl = re.search(r"level:\s*(\d+)", bat)
    st = re.search(r"status:\s*(\d+)", bat)
    tmp = re.search(r"temperature:\s*(\d+)", bat)
    out["battery"] = int(lvl.group(1)) if lvl else None
    out["charging"] = bool(st and st.group(1) == "2")
    out["temp"] = round(int(tmp.group(1)) / 10, 1) if tmp else None
    df = S.adb.shell("df -k /data | tail -n 1").out.split()
    nums = [int(x) for x in df if x.isdigit()]
    if len(nums) >= 3:
        out["storage_total"], out["storage_used"] = nums[0] * 1024, nums[1] * 1024
    mem = S.adb.shell("cat /proc/meminfo").out
    t = re.search(r"MemTotal:\s+(\d+)", mem)
    a = re.search(r"MemAvailable:\s+(\d+)", mem)
    if t and a:
        out["ram_total"], out["ram_free"] = int(t.group(1)) * 1024, int(a.group(1)) * 1024
    wm = re.search(r"(\d+)x(\d+)", S.adb.shell("wm size").out)
    if wm:
        S.screen = (int(wm.group(1)), int(wm.group(2)))
        out["screen"] = f"{wm.group(1)} × {wm.group(2)}"
    return out


# ============================================================ recettes / bascules
@route("GET", "/api/recipes")
def recipes(_):
    return [{k: v for k, v in r.items() if k not in ("steps", "undo")} | {"can_undo": bool(r["undo"]), "tech": r["steps"]}
            for r in fr.RECIPES]


@route("POST", "/api/recipe/run")
def recipe_run(b):
    need_device()
    r = next((x for x in fr.RECIPES if x["id"] == b.get("id")), None)
    if not r:
        raise ApiError("Recette inconnue")
    steps = r["undo"] if b.get("undo") else r["steps"]

    def work(job, log):
        for i, c in enumerate(steps, 1):
            job["progress"] = i / len(steps)
            res = S.adb.shell(c, timeout=1800)
            if not res.ok and res.err.strip():
                log(res.err.strip())
        job["progress"] = 1
        log("Terminé ✔")
    return {"job": S.new_job(work, r["title"])}


def _read_toggle(t):
    return fr.parse_state(t, S.adb.shell(t["get"]).out)


@route("GET", "/api/controls")
def controls(_):
    need_device()
    res = {"toggles": [], "sliders": [], "choices": []}
    for t in fr.TOGGLES:
        res["toggles"].append({"id": t["id"], "icon": t["icon"], "title": t["title"], "on": _read_toggle(t),
                                  "tech": f"{t['get']}  →  {t['set_on']} / {t['set_off']}"})
    for s in fr.SLIDERS:
        o = S.adb.shell(s["get"]).out.strip()
        m = re.search(r"(\d+)", o.split("is")[-1] if s.get("parse") == "volume" else o)
        res["sliders"].append({"id": s["id"], "icon": s["icon"], "title": s["title"], "min": s["min"], "max": s["max"], "tech": s["get"],
                               "value": int(m.group(1)) if m else s["min"]})
    for c in fr.CHOICES:
        v = S.adb.shell(c["get"]).out.strip()
        try:
            vf = float(v)
            cur = next((o[0] for o in c["options"] if abs(float(o[0]) - vf) < 1e-6), "")
        except ValueError:
            cur = ""
        res["choices"].append({"id": c["id"], "icon": c["icon"], "title": c["title"], "options": c["options"], "value": cur, "raw": v,
                               "tech": c["get"].replace("settings get ", "")})
    return res


@route("POST", "/api/toggle")
def toggle(b):
    need_device()
    t = next((x for x in fr.TOGGLES if x["id"] == b.get("id")), None)
    if not t:
        raise ApiError("Inconnu")
    S.adb.shell(t["set_on"] if b.get("on") else t["set_off"])
    time.sleep(0.4)
    return {"on": _read_toggle(t)}


@route("POST", "/api/slider")
def slider(b):
    need_device()
    s = next((x for x in fr.SLIDERS if x["id"] == b.get("id")), None)
    if not s:
        raise ApiError("Inconnu")
    v = int(max(s["min"], min(s["max"], num(b.get("value")))))
    for c in s["set"]:
        S.adb.shell(c.format(v=v))
    return {"ok": True}


@route("POST", "/api/choice")
def choice(b):
    need_device()
    c = next((x for x in fr.CHOICES if x["id"] == b.get("id")), None)
    if not c or b.get("value") not in [o[0] for o in c["options"]]:
        raise ApiError("Inconnu")
    for cmd in ([c["set"]] if isinstance(c["set"], str) else c["set"]):
        S.adb.shell(cmd.format(v=b["value"]))
    return {"ok": True}


@route("GET", "/api/power")
def power_list(_):
    return [{k: v for k, v in p.items() if k in ("id", "icon", "title", "danger")} for p in fr.POWER_ACTIONS]


@route("POST", "/api/power")
def power(b):
    need_device()
    p = next((x for x in fr.POWER_ACTIONS if x["id"] == b.get("id")), None)
    if not p:
        raise ApiError("Inconnu")
    return {"text": S.adb.run(*p["cmd"]).text}


# ================================================================ applications
@route("POST", "/api/apps")
def apps(b):
    flag = {"mine": "-3", "system": "-s", "paused": "-d", "all": ""}.get(b.get("scope", "mine"), "-3")
    r = sh(f"pm list packages {flag}")
    pk = sorted(l.split("package:")[-1].strip() for l in r.out.splitlines() if l.startswith("package:"))
    items = [{"pkg": p, "name": fr.app_name(p)} for p in pk]
    return sorted(items, key=lambda x: x["name"].lower())


@route("POST", "/api/app/do")
def app_do(b):
    need_device()
    pkg = b.get("pkg", "")
    if not re.fullmatch(r"[A-Za-z0-9._]+", pkg):
        raise ApiError("Nom invalide")
    k = b.get("kind")
    cmds = {"open": f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1", "stop": f"am force-stop {pkg}",
            "reset": f"pm clear {pkg}", "pause": f"pm disable-user --user 0 {pkg}", "resume": f"pm enable {pkg}",
            "uninstall": f"pm uninstall --user 0 {pkg}", "uninstall_keep": f"pm uninstall -k --user 0 {pkg}", "restore": f"cmd package install-existing {pkg}",
            "cache": f"cmd package compile -f -m verify {pkg}",
            "info": f"dumpsys package {pkg} | grep -E 'versionName|firstInstallTime|lastUpdateTime|installerPackageName'"}
    if k == "backup":
        path = S.adb.shell(f"pm path {pkg}").out.split("package:")[-1].strip().splitlines()
        if not path:
            raise ApiError("Application introuvable")
        OUT.mkdir(parents=True, exist_ok=True)
        dest = OUT / f"{pkg}.apk"
        r = S.adb.run("pull", path[0], str(dest), timeout=300)
        return {"text": f"Copie enregistrée : {dest}" if r.ok else r.text, "folder": str(OUT)}
    if k not in cmds:
        raise ApiError("Action inconnue")
    r = S.adb.shell(cmds[k])
    return {"text": r.text or "Fait ✔", "ok": r.ok and "Failure" not in r.text}


@route("POST", "/api/apk/backup_all")
def apk_backup_all(_):
    need_device()
    dest = OUT / f"Mes_applications_{time.strftime('%Y%m%d_%H%M%S')}"

    def work(job, log):
        dest.mkdir(parents=True, exist_ok=True)
        pk = sorted(l.split("package:")[-1].strip() for l in S.adb.shell("pm list packages -3").out.splitlines() if l.startswith("package:"))
        for i, p in enumerate(pk, 1):
            paths = S.adb.shell(f"pm path {p}").out.split("package:")
            base = next((x.strip() for x in paths if x.strip().endswith("base.apk") or x.strip().endswith(".apk")), "")
            if base:
                r = S.adb.run("pull", base, str(dest / f"{p}.apk"), timeout=600)
                log(f"{fr.app_name(p)} : {'ok' if r.ok else r.text}")
            job["progress"] = i / max(1, len(pk))
        log(f"{len(pk)} application(s) traitée(s).")
        job["result"] = str(dest)
    return {"job": S.new_job(work, "Sauvegarde des APK")}


PERM_FR = {
    "CAMERA": "Appareil photo", "RECORD_AUDIO": "Micro", "ACCESS_FINE_LOCATION": "Position précise", "ACCESS_COARSE_LOCATION": "Position approximative",
    "ACCESS_BACKGROUND_LOCATION": "Position en arrière-plan", "READ_CONTACTS": "Lire les contacts", "WRITE_CONTACTS": "Modifier les contacts",
    "GET_ACCOUNTS": "Voir les comptes", "READ_SMS": "Lire les SMS", "SEND_SMS": "Envoyer des SMS", "RECEIVE_SMS": "Recevoir des SMS",
    "READ_CALL_LOG": "Lire le journal d'appels", "WRITE_CALL_LOG": "Modifier le journal d'appels", "CALL_PHONE": "Passer des appels",
    "READ_PHONE_STATE": "État du téléphone et numéro", "READ_PHONE_NUMBERS": "Numéro de téléphone", "ANSWER_PHONE_CALLS": "Répondre aux appels",
    "READ_CALENDAR": "Lire l'agenda", "WRITE_CALENDAR": "Modifier l'agenda", "BODY_SENSORS": "Capteurs corporels", "ACTIVITY_RECOGNITION": "Activité physique",
    "READ_EXTERNAL_STORAGE": "Lire le stockage", "WRITE_EXTERNAL_STORAGE": "Écrire sur le stockage", "READ_MEDIA_IMAGES": "Photos", "READ_MEDIA_VIDEO": "Vidéos",
    "READ_MEDIA_AUDIO": "Musique et audio", "POST_NOTIFICATIONS": "Envoyer des notifications", "BLUETOOTH_CONNECT": "Se connecter en Bluetooth",
    "BLUETOOTH_SCAN": "Chercher des appareils Bluetooth", "BLUETOOTH_ADVERTISE": "Être visible en Bluetooth", "NEARBY_WIFI_DEVICES": "Appareils Wi-Fi proches",
    "ADD_VOICEMAIL": "Messagerie vocale", "USE_SIP": "Appels Internet (SIP)", "PROCESS_OUTGOING_CALLS": "Appels sortants", "UWB_RANGING": "Appareils à ultra-large bande",
}


@route("POST", "/api/perms")
def perms(b):
    pkg = b.get("pkg", "")
    if not re.fullmatch(r"[A-Za-z0-9._]+", pkg):
        raise ApiError("Nom invalide")
    out = sh(f"dumpsys package {pkg}", timeout=60).out
    items, on = [], False
    for line in out.splitlines():
        if re.match(r"\s+runtime permissions:", line):
            on = True
            continue
        if on:
            m = re.match(r"\s{4,}([\w.]+): granted=(true|false)", line)
            if m:
                short = m.group(1).split(".")[-1]
                items.append({"perm": m.group(1), "short": short, "label": PERM_FR.get(short, short.replace("_", " ").capitalize()),
                              "granted": m.group(2) == "true"})
            elif line.strip() and not line.startswith("      "):
                on = False
    return {"pkg": pkg, "name": fr.app_name(pkg), "items": items}


@route("POST", "/api/perm/set")
def perm_set(b):
    pkg, perm = b.get("pkg", ""), b.get("perm", "")
    if not (re.fullmatch(r"[A-Za-z0-9._]+", pkg) and re.fullmatch(r"[A-Za-z0-9._]+", perm)):
        raise ApiError("Nom invalide")
    r = sh(f"pm {'grant' if b.get('grant') else 'revoke'} {pkg} {perm}")
    return {"ok": r.ok and "Exception" not in r.text, "text": r.text}


# ==================================================================== fichiers
SPOTS = [("📷", "Photos et vidéos", "/sdcard/DCIM/"), ("🖼️", "Images", "/sdcard/Pictures/"), ("⬇️", "Téléchargements", "/sdcard/Download/"),
         ("📄", "Documents", "/sdcard/Documents/"), ("🎵", "Musique", "/sdcard/Music/"), ("🤳", "Captures d'écran", "/sdcard/Pictures/Screenshots/"),
         ("💬", "WhatsApp", "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/")]


@route("GET", "/api/files/spots")
def spots(_):
    return [{"icon": i, "title": t, "path": p} for i, t, p in SPOTS]


@route("POST", "/api/files/list")
def files_list(b):
    p = b.get("path") or "/sdcard/"
    if not p.endswith("/"):
        p += "/"
    r = sh(f"ls -1p {sq(p)}")
    if "No such file" in r.text:
        raise ApiError("Dossier introuvable.")
    items = [l for l in r.out.splitlines() if l.strip()]
    return {"path": p, "items": sorted(({"name": n.rstrip("/"), "dir": n.endswith("/")} for n in items),
                                       key=lambda x: (not x["dir"], x["name"].lower()))}


def _remote_ok(p):
    if not p.startswith("/sdcard/") and not p.startswith("/storage/"):
        raise ApiError("Seul le stockage partagé (/sdcard) est accessible ici.")
    if ".." in p.split("/"):
        raise ApiError("Chemin invalide.")
    return p


@route("POST", "/api/files/download")
def files_download(b):
    need_device()
    paths = [_remote_ok(p) for p in b.get("paths", [])]
    dest = OUT / f"Depuis_le_telephone_{time.strftime('%Y%m%d_%H%M%S')}"

    def work(job, log):
        dest.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(paths, 1):
            r = S.adb.run("pull", p, str(dest), timeout=7200)
            log(f"{p.rstrip('/').split('/')[-1]} : {'copié ✔' if r.ok else r.text}")
            job["progress"] = i / len(paths)
        log(f"Dossier : {dest}")
        job["result"] = str(dest)
    return {"job": S.new_job(work, "Copie vers le PC")}


@route("POST", "/api/files/delete")
def files_delete(b):
    need_device()
    paths = [_remote_ok(p) for p in b.get("paths", [])]
    for p in paths:
        if p.rstrip("/") in ("/sdcard", "/storage"):
            raise ApiError("Suppression refusée.")
    sh("rm -rf " + " ".join(sq(p) for p in paths))
    return {"ok": True}


@route("POST", "/api/files/mkdir")
def files_mkdir(b):
    _remote_ok(b["path"])
    sh(f"mkdir -p {sq(b['path'])}")
    return {"ok": True}


@route("POST", "/api/backup")
def backup(b):
    need_device()
    folders = b.get("folders") or ["/sdcard/DCIM/", "/sdcard/Pictures/"]
    folders = [_remote_ok(f) for f in folders]
    dest = OUT / f"Sauvegarde_{time.strftime('%Y%m%d_%H%M%S')}"

    def work(job, log):
        dest.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(folders):
            log(f"Copie de {f} …")
            r = S.adb.run("pull", f, str(dest), timeout=24 * 3600)
            log((r.out.strip().splitlines() or [""])[-1] or r.err.strip())
            job["progress"] = (i + 1) / len(folders)
        log("Sauvegarde terminée ✔")
        job["result"] = str(dest)
    return {"job": S.new_job(work, "Sauvegarde")}


@route("POST", "/api/open_folder")
def open_folder(b):
    p = Path(b.get("path", "")).resolve()
    if OUT.resolve() not in [p, *p.parents]:
        raise ApiError("Dossier non autorisé.")
    if os.name == "nt" and p.exists():
        os.startfile(p)  # noqa: S606
    return {"ok": True}


# ====================================================================== scrcpy
def find_scrcpy():
    exe = "scrcpy.exe" if os.name == "nt" else "scrcpy"
    cands = [shutil.which("scrcpy"), ROOT / "scrcpy" / exe]
    la = os.environ.get("LOCALAPPDATA")
    if la:
        base = Path(la) / "Microsoft" / "WinGet"
        cands.append(base / "Links" / exe)
        cands += list((base / "Packages").glob(f"Genymobile.scrcpy*/**/{exe}"))
    for c in cands:
        if c and Path(c).is_file():
            return str(c)
    return None


@route("GET", "/api/scrcpy/status")
def scrcpy_status(_):
    return {"found": find_scrcpy(), "winget": bool(shutil.which("winget"))}


@route("POST", "/api/scrcpy/launch")
def scrcpy_launch(b):
    need_device()
    exe = find_scrcpy()
    if not exe:
        raise ApiError("scrcpy n'est pas installé.")
    env = dict(os.environ)
    if S.adb.path:
        env["ADB"] = S.adb.path
    args = [exe, "-s", S.adb.serial, "--window-title", "Mon téléphone"]
    if b.get("stay_awake"):
        args.append("--stay-awake")
    subprocess.Popen(args, env=env, cwd=str(Path(exe).parent))
    return {"ok": True}


@route("POST", "/api/scrcpy/install")
def scrcpy_install(_):
    if not shutil.which("winget"):
        raise ApiError("winget est introuvable. Téléchargez scrcpy sur github.com/Genymobile/scrcpy/releases et placez-le dans le dossier « scrcpy » du programme.")

    def work(job, log):
        p = subprocess.Popen(["winget", "install", "--id", "Genymobile.scrcpy", "-e", "--accept-source-agreements",
                              "--accept-package-agreements"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        job["progress"] = 0.1
        for raw in iter(p.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").strip("\r\n ")
            if line and not set(line) <= set("-\\|/ "):
                log(line.split("\r")[-1])
        p.wait()
        job["ok"] = p.returncode == 0
        job["progress"] = 1
        log("Installation terminée ✔" if job["ok"] else f"Échec (code {p.returncode}).")
    return {"job": S.new_job(work, "Installation de scrcpy")}


# ====================================================================== écran
@route("GET", "/api/screen.png")
def screen_png(_):
    need_device()
    png = S.adb.screencap_png()
    if not png:
        raise ApiError("Capture impossible", 500)
    return ("image/png", png)


@route("POST", "/api/tap")
def tap(b):
    need_device()
    x, y = int(num(b["x"]) * S.screen[0]), int(num(b["y"]) * S.screen[1])
    if b.get("x2") is not None:
        x2, y2 = int(num(b["x2"]) * S.screen[0]), int(num(b["y2"]) * S.screen[1])
        S.adb.shell(f"input swipe {x} {y} {x2} {y2} 300")
    else:
        S.adb.shell(f"input tap {x} {y}")
    return {"ok": True}


@route("GET", "/api/buttons")
def buttons(_):
    return [{"icon": i, "title": t, "key": k} for i, t, k in fr.SYSTEM_BUTTONS]


@route("POST", "/api/key")
def key(b):
    k = b.get("key", "")
    if k == "__notif":
        sh("cmd statusbar expand-notifications")
    elif k == "__quick":
        sh("cmd statusbar expand-settings")
    elif re.fullmatch(r"KEYCODE_[A-Z_0-9]+", k):
        sh(f"input keyevent {k}")
    else:
        raise ApiError("Touche inconnue")
    return {"ok": True}


@route("POST", "/api/text")
def text(b):
    t = b.get("text", "")
    if t.isascii():
        sh("input text " + sq(t.replace(" ", "%s")))
        return {"ok": True}
    r = sh("am broadcast -a ADB_INPUT_TEXT --es msg " + sq(t))
    return {"ok": "Broadcast completed" in r.text,
            "text": "Les accents demandent le clavier gratuit « ADBKeyboard » installé sur le téléphone."}


@route("POST", "/api/open_settings")
def open_settings(b):
    a = b.get("action", "android.settings.SETTINGS")
    if not re.fullmatch(r"android\.settings\.[A-Z_]+", a):
        raise ApiError("Inconnu")
    sh(f"am start -a {a}")
    return {"ok": True}


# ============================================================ tous les réglages
@route("POST", "/api/settings/load")
def settings_load(_):
    need_device()
    rows = []
    for ns in ("system", "secure", "global"):
        for line in S.adb.shell(f"settings list {ns}", timeout=60).out.splitlines():
            if "=" in line and not line.startswith((" ", "\t")):
                k, _, v = line.partition("=")
                rows.append((ns, k, v))
            elif rows and rows[-1][0] == ns:
                rows[-1] = (ns, rows[-1][1], rows[-1][2] + "\n" + line)
    S.settings_rows = rows
    return {"count": len(rows)}


@route("POST", "/api/settings/search")
def settings_search(b):
    terms = (b.get("q") or "").lower().split()
    ns, only, cat = b.get("ns", "all"), b.get("known", False), b.get("cat", "")
    out, total, cats = [], 0, {}
    for n, k, v in S.settings_rows:
        if ns != "all" and n != ns:
            continue
        text, vals, lvl = explain_ex(n, k, v)
        known = lvl == "doc"
        if only and not known:
            continue
        if terms and not all(t in f"{k} {v} {text}".lower() for t in terms):
            continue
        c = category(k)
        cats[c] = cats.get(c, 0) + 1
        if cat and c != cat:
            continue
        total += 1
        if len(out) < 300:
            out.append({"ns": n, "key": k, "value": v, "known": known, "level": lvl, "cat": category(k), "sensitive": sensitivity(n, k), "about": text, "values": vals, "ns_help": NS_HELP[n]})
    return {"total": total, "all": len(S.settings_rows), "rows": out, "cats": dict(sorted(cats.items()))}


BACKUP = ROOT / "data" / "settings_backup.json"


def _bk():
    try:
        return json.loads(BACKUP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@route("POST", "/api/settings/set")
def settings_set(b):
    need_device()
    ns, key = b.get("ns"), b.get("key", "")
    if ns not in ("system", "secure", "global") or not key:
        raise ApiError("Réglage invalide")
    old = S.adb.shell(f"settings get {ns} {sq(key)}").out.rstrip("\n")
    bk = _bk()
    bk.setdefault(f"{S.adb.serial}|{ns}|{key}", old)
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    BACKUP.write_text(json.dumps(bk, ensure_ascii=False, indent=1), encoding="utf-8")
    if b.get("delete"):
        S.adb.shell(f"settings delete {ns} {sq(key)}")
    else:
        S.adb.shell(f"settings put {ns} {sq(key)} {sq(b.get('value', ''))}")
    new = S.adb.shell(f"settings get {ns} {sq(key)}").out.rstrip("\n")
    S.settings_rows = [(n, k, new if (n, k) == (ns, key) else v) for n, k, v in S.settings_rows]
    return {"value": new, "original": bk[f"{S.adb.serial}|{ns}|{key}"]}


@route("POST", "/api/settings/original")
def settings_original(b):
    return {"original": _bk().get(f"{S.adb.serial}|{b.get('ns')}|{b.get('key')}")}


# ===================================================================== messages
@route("POST", "/api/contacts/load")
def contacts_load(b):
    need_device()
    cs, err = msg.load_contacts(S.adb, b.get("cc", "+33"))
    S.contacts = cs
    return {"error": err}


@route("GET", "/api/contacts")
def contacts_get(_):
    opt = msg.get_optout()
    return [{"name": c.name, "number": c.number, "optout": c.number in opt} for c in S.contacts]


@route("POST", "/api/contacts/add")
def contacts_add(b):
    n = msg.normalize(b.get("number", ""), b.get("cc", "+33"))
    if len(n) < 6:
        raise ApiError("Numéro invalide")
    if n not in {c.number for c in S.contacts}:
        S.contacts.append(msg.Contact(b.get("name") or n, n))
    return {"ok": True, "number": n}


@route("POST", "/api/contacts/import")
def contacts_import(b):
    tmp = Path(tempfile.mkstemp(suffix=".csv")[1])
    try:
        tmp.write_text(b.get("csv", ""), encoding="utf-8")
        have = {c.number for c in S.contacts}
        new = [c for c in msg.import_csv(str(tmp), b.get("cc", "+33")) if c.number not in have]
    finally:
        tmp.unlink(missing_ok=True)
    S.contacts += new
    return {"added": len(new)}


@route("POST", "/api/contacts/optout")
def contacts_optout(b):
    cur = msg.get_optout()
    nums = set(b.get("numbers", []))
    msg.set_optout(cur | nums if b.get("on") else cur - nums)
    return {"ok": True}


@route("POST", "/api/messages/preview")
def messages_preview(b):
    by = {c.number: c for c in S.contacts}
    return [{"name": by[n].name, "text": msg.render(b.get("template", ""), by[n])} for n in b.get("numbers", [])[:5] if n in by]


@route("GET", "/api/messages/info")
def messages_info(_):
    return {"today": msg.sent_today(), "channels": [{"label": k, "id": v} for k, v in msg.CHANNELS.items()]}


@route("POST", "/api/messages/start")
def messages_start(b):
    need_device()
    if S.campaign and S.campaign.thread and S.campaign.thread.is_alive():
        raise ApiError("Un envoi est déjà en cours.")
    by = {c.number: c for c in S.contacts}
    targets = [by[n] for n in b.get("numbers", []) if n in by]
    tpl = (b.get("template") or "").strip()
    if not targets or not tpl:
        raise ApiError("Choisissez des personnes et écrivez un message.")
    dry = bool(b.get("dry", True))
    dmin = max(3.0, num(b.get("dmin"), 8))
    plan = msg.Plan(targets, tpl, b.get("channel", "sms_ui"), dmin, max(dmin, num(b.get("dmax"), 20)),
                    int(num(b.get("cap"), 100)), dry)

    def work(job, log):
        def prog(i, n):
            job["progress"] = i / n
        S.campaign = msg.Campaign(S.adb, plan, log, prog, b.get("cc", "+33"))
        S.campaign._run()
        job["result"] = {"dry": dry, "today": msg.sent_today()}
    return {"job": S.new_job(work, "Envoi de messages")}


@route("POST", "/api/messages/stop")
def messages_stop(_):
    if S.campaign:
        S.campaign.stop()
    return {"ok": True}


# ================================================================ avancé / jobs
@route("GET", "/api/actions")
def actions_list(_):
    return [{"i": i, "cat": a.cat, "name": a.name, "desc": a.desc, "danger": a.danger,
             "params": [{"name": p.name, "label": p.label, "default": p.default, "choices": list(p.choices)} for p in a.params]}
            for i, a in enumerate(CATALOG)]


@route("POST", "/api/actions/run")
def actions_run(b):
    need_device()
    a = CATALOG[int(b["i"])]
    vals = {p.name: str((b.get("values") or {}).get(p.name, p.default)) for p in a.params}
    return {"text": run_action(S.adb, a, vals)}


@route("POST", "/api/shell")
def shell_cmd(b):
    r = sh(b.get("cmd", ""), timeout=120)
    return {"text": r.text}


@route("POST", "/api/job")
def job_get(b):
    j = S.jobs.get(b.get("id"))
    if not j:
        raise ApiError("Tâche inconnue", 404)
    since = int(b.get("since", 0))
    return {"lines": j["lines"][since:], "n": len(j["lines"]), "progress": j["progress"], "done": j["done"],
            "ok": j["ok"], "result": j["result"], "title": j["title"]}


# =================================================================== HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "AndroidTools"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def _send(self, code, ctype, data: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-src http://127.0.0.1:* http://localhost:*; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode())

    def _api(self, method):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if (self.headers.get("X-Token") or (q.get("k") or [""])[0]) != TOKEN:
            return self._json(403, {"error": "Accès refusé"})
        fn = ROUTES.get((method, u.path))
        if not fn:
            return self._json(404, {"error": "Inconnu"})
        body = {k: v[0] for k, v in q.items() if k != "k"} if method == "GET" else {}
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self._json(400, {"error": "JSON invalide"})
        try:
            res = fn(body)
        except ApiError as e:
            return self._json(e.code, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})
        if isinstance(res, tuple):
            return self._send(200, res[0], res[1])
        self._json(200, res)

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "Hôte refusé"})
        u = urlparse(self.path)
        if u.path == "/api/stream.h264":
            if (parse_qs(u.query).get("k") or [""])[0] != TOKEN:
                return self._json(403, {"error": "Accès refusé"})
            from .server_ext import stream_pump
            self.send_response(200)
            self.send_header("Content-Type", "video/h264")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not stream_pump(self.wfile):
                return
            return
        if u.path.startswith("/api/"):
            return self._api("GET")
        name = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (WEB / name).resolve()
        if WEB.resolve() not in f.parents or not f.is_file():
            return self._send(404, "text/plain", b"404")
        data = f.read_bytes()
        if name == "index.html":
            data = data.replace(b"__TOKEN__", TOKEN.encode())
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, ctype, data)

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"error": "Hôte refusé"})
        u = urlparse(self.path)
        if u.path == "/api/upload":
            return self._upload(u)
        self._api("POST")

    def _upload(self, u):
        q = parse_qs(u.query)
        if (self.headers.get("X-Token") or "") != TOKEN:
            return self._json(403, {"error": "Accès refusé"})
        name = os.path.basename((q.get("name") or ["fichier"])[0])
        dest = (q.get("dir") or ["/sdcard/Download/"])[0]
        try:
            need_device()
            _remote_ok(dest)
            tmpdir = Path(tempfile.mkdtemp())
            f = tmpdir / name
            left = int(self.headers.get("Content-Length") or 0)
            with open(f, "wb") as out:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    out.write(chunk)
                    left -= len(chunk)
            if name.lower().endswith(".apk"):
                opts = set((q.get("opts") or ["r"])[0].split(","))
                flags = ["-r"] + [f"-{o}" for o in ("d", "t", "g") if o in opts]
                r = S.adb.run("install", *flags, str(f), timeout=900)
            else:
                r = S.adb.run("push", str(f), dest, timeout=7200)
            shutil.rmtree(tmpdir, ignore_errors=True)
            self._json(200, {"text": r.text, "ok": r.ok})
        except ApiError as e:
            self._json(e.code, {"error": str(e)})


def pick_port(start=8765):
    for p in range(start, start + 30):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return 0


def main(open_browser=True):
    from . import server_ext
    server_ext.start_background()
    port = pick_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{srv.server_port}/"
    print(f"Android Tools : {url}  (Ctrl+C pour quitter)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server_ext.stream_stop()
            from .setup_tools import ws_stop
            ws_stop()
        except Exception:  # noqa: BLE001
            pass
