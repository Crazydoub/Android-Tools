# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Extensions du serveur : santé, notifications, captures, synchro photos, automatisation, audit, messages, flux vidéo."""
from __future__ import annotations

import json
import os
import random
import re
import socket
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from . import comm
from . import friendly as fr
from . import messaging as msg
from .adb import ADB, ROOT, sq
from .server import ApiError, S, find_scrcpy, need_device, route, sh
from .tools import OUT

DATA = ROOT / "data"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def jload(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def jsave(name, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# =================================================================== santé
HIST: list[dict] = jload("history.json", [])
_SAMPLE_CMD = ("dumpsys battery; echo ===DF; df -k /data | tail -n 1; echo ===MEM; "
               "grep -E 'MemTotal|MemAvailable' /proc/meminfo")


def sample(adb: ADB) -> dict | None:
    r = adb.shell(_SAMPLE_CMD, timeout=30)
    if not r.ok and not r.out:
        return None
    bat, _, rest = r.out.partition("===DF")
    df, _, mem = rest.partition("===MEM")
    lvl = re.search(r"level:\s*(\d+)", bat)
    tmp = re.search(r"temperature:\s*(\d+)", bat)
    st = re.search(r"status:\s*(\d+)", bat)
    nums = [int(x) for x in df.split() if x.isdigit()]
    t = re.search(r"MemTotal:\s+(\d+)", mem)
    a = re.search(r"MemAvailable:\s+(\d+)", mem)
    if not lvl:
        return None
    return {"t": int(time.time()), "battery": int(lvl.group(1)), "temp": round(int(tmp.group(1)) / 10, 1) if tmp else None,
            "charging": bool(st and st.group(1) == "2"),
            "storage": round(nums[1] / nums[0] * 100) if len(nums) >= 2 and nums[0] else None,
            "ram": round((1 - int(a.group(1)) / int(t.group(1))) * 100) if t and a else None}


def evaluate(cur: dict) -> dict:
    score, tips, alerts = 100, [], []
    if cur.get("temp") is not None:
        if cur["temp"] >= 45:
            score -= 25; alerts.append(f"Le téléphone chauffe beaucoup ({cur['temp']} °C). Débranchez-le et fermez les applications."); tips.append("Évitez la charge rapide au soleil ou sous une coque épaisse.")
        elif cur["temp"] >= 40:
            score -= 10; alerts.append(f"Le téléphone est chaud ({cur['temp']} °C).")
    if cur.get("storage") is not None:
        if cur["storage"] >= 90:
            score -= 25; alerts.append(f"Stockage presque plein ({cur['storage']} %)."); tips.append("Utilisez « Libérer de l'espace » et sauvegardez vos photos sur le PC.")
        elif cur["storage"] >= 80:
            score -= 10; tips.append("Le stockage se remplit : pensez à sauvegarder vos photos.")
    if cur.get("ram") is not None and cur["ram"] >= 90:
        score -= 10; tips.append("Mémoire très sollicitée : fermez des applications ou redémarrez.")
    if cur.get("battery", 100) <= 15 and not cur.get("charging"):
        score -= 10; alerts.append(f"Batterie faible ({cur['battery']} %).")
    if not tips and not alerts:
        tips.append("Tout va bien. Rien à faire.")
    return {"score": max(0, score), "alerts": alerts, "tips": tips}


@route("GET", "/api/health")
def health(_):
    need_device()
    cur = sample(S.adb) or {}
    return {"now": cur, **evaluate(cur), "history": HIST[-720:]}


@route("GET", "/api/alerts")
def alerts(_):
    if not S.adb.serial or not HIST:
        return {"alerts": []}
    return {"alerts": evaluate(HIST[-1])["alerts"]}


@route("GET", "/api/usage")
def usage(_):
    need_device()
    uidmap = {}
    for m in re.finditer(r"package:(\S+)\s+uid:(\d+)", S.adb.shell("pm list packages -U").out):
        uidmap.setdefault(int(m.group(2)), m.group(1))
    bs = S.adb.shell("dumpsys batterystats", timeout=90).out
    bat = []
    sec = bs.split("Estimated power use (mAh):", 1)
    if len(sec) == 2:
        for m in re.finditer(r"^\s+Uid (u\d+a\d+|\d+): ([\d.]+)", sec[1][:6000], re.M):
            u = m.group(1)
            uid = int(u) if u.isdigit() else 10000 + int(u.split("a")[1])
            pkg = uidmap.get(uid, u)
            bat.append({"pkg": pkg, "name": fr.app_name(pkg), "mah": float(m.group(2))})
    ram = []
    mi = S.adb.shell("dumpsys meminfo", timeout=90).out.split("Total PSS by process:", 1)
    if len(mi) == 2:
        for m in re.finditer(r"^\s+([\d,]+)K: (\S+)", mi[1][:5000], re.M):
            pkg = m.group(2)
            ram.append({"pkg": pkg, "name": fr.app_name(pkg), "mb": round(int(m.group(1).replace(",", "")) / 1024)})
    return {"battery": sorted(bat, key=lambda x: -x["mah"])[:15], "ram": sorted(ram, key=lambda x: -x["mb"])[:15]}


# ============================================================== notifications
@route("GET", "/api/notifs")
def notifs(_):
    need_device()
    out = S.adb.shell("dumpsys notification --noredact", timeout=60).out
    items, seen = [], set()
    for blk in out.split("NotificationRecord(")[1:]:
        pkg = re.search(r"pkg=(\S+)", blk)
        if not pkg:
            continue

        def grab(k):
            m = re.search(rf"android\.{k}=(?:String \()?([^\n]*?)\)?\s*$", blk, re.M)
            return (m.group(1).strip() if m else "")
        title, text = grab("title"), grab("text")
        if not (title or text) or (pkg.group(1), title, text) in seen:
            continue
        seen.add((pkg.group(1), title, text))
        items.append({"pkg": pkg.group(1), "name": fr.app_name(pkg.group(1)), "title": title, "text": text})
    return items[:80]


# ====================================================== captures et enregistrement
@route("POST", "/api/capture")
def capture(_):
    need_device()
    png = S.adb.screencap_png()
    if not png:
        raise ApiError("Capture impossible", 500)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"capture_{time.strftime('%Y%m%d_%H%M%S')}.png"
    f.write_bytes(png)
    return {"path": str(f), "name": f.name}


@route("GET", "/api/outfile")
def outfile(b):
    p = (OUT / b.get("name", "")).resolve()
    if OUT.resolve() not in p.parents or not p.is_file():
        raise ApiError("Fichier introuvable", 404)
    ct = {".png": "image/png", ".mp4": "video/mp4"}.get(p.suffix.lower(), "application/octet-stream")
    return (ct, p.read_bytes())


_rec: dict = {}


@route("POST", "/api/record/start")
def rec_start(b):
    need_device()
    if _rec.get("proc") and _rec["proc"].poll() is None:
        raise ApiError("Un enregistrement est déjà en cours.")
    S.adb.shell("rm -f /sdcard/at_rec.mp4")
    _rec["proc"] = subprocess.Popen(S.adb._base() + ["shell", "screenrecord", "--time-limit", "180", "/sdcard/at_rec.mp4"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)
    _rec["t0"] = time.time()
    return {"ok": True}


@route("POST", "/api/record/stop")
def rec_stop(_):
    need_device()
    S.adb.shell("pkill -2 screenrecord")
    p = _rec.get("proc")
    if p:
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
    time.sleep(1)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"video_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    r = S.adb.run("pull", "/sdcard/at_rec.mp4", str(f), timeout=300)
    S.adb.shell("rm -f /sdcard/at_rec.mp4")
    if not r.ok:
        raise ApiError("Aucune vidéo récupérée : " + r.text)
    return {"path": str(f), "name": f.name}


# ============================================================ synchro photos
SYNC_DEFAULT = {"enabled": False, "folders": ["/sdcard/DCIM/Camera/"], "seen_devices": []}


@route("GET", "/api/sync")
def sync_get(_):
    c = SYNC_DEFAULT | jload("sync.json", {})
    return {"enabled": c["enabled"], "folders": c["folders"], "dest": str(OUT / "Photos_synchronisees"), "last": c.get("last")}


@route("POST", "/api/sync/set")
def sync_set(b):
    c = SYNC_DEFAULT | jload("sync.json", {})
    c["enabled"] = bool(b.get("enabled"))
    if b.get("folders"):
        c["folders"] = [f if f.endswith("/") else f + "/" for f in b["folders"] if f.startswith("/sdcard/")]
    jsave("sync.json", c)
    return {"ok": True}


def do_sync(adb: ADB, log, job=None):
    c = SYNC_DEFAULT | jload("sync.json", {})
    total = 0
    for folder in c["folders"]:
        dest = OUT / "Photos_synchronisees" / (folder.strip("/").replace("/", "_"))
        dest.mkdir(parents=True, exist_ok=True)
        have = {p.name for p in dest.iterdir()}
        names = [n for n in adb.shell(f"ls -1p {sq(folder)}").out.splitlines() if n and not n.endswith("/") and n not in have]
        log(f"{folder} : {len(names)} nouveau(x) fichier(s)")
        for i, n in enumerate(names, 1):
            r = adb.run("pull", folder + n, str(dest / n), timeout=600)
            total += 1 if r.ok else 0
            if job:
                job["progress"] = i / max(1, len(names))
    c["last"] = datetime.now().strftime("%d/%m/%Y %H:%M")
    jsave("sync.json", c)
    log(f"Synchronisation terminée : {total} fichier(s) copié(s) vers {OUT / 'Photos_synchronisees'}")
    return str(OUT / "Photos_synchronisees")


@route("POST", "/api/sync/run")
def sync_run(_):
    need_device()
    return {"job": S.new_job(lambda job, log: job.update(result=do_sync(S.adb, log, job)) or None, "Synchronisation des photos")}


# ============================================================ automatisation
BUILTIN_PROFILES = [
    {"id": "work", "icon": "💼", "name": "Travail", "steps": [{"type": "toggle", "id": "wifi", "on": True}, {"type": "toggle", "id": "bluetooth", "on": False},
                          {"type": "choice", "id": "sleep", "value": "120000"}, {"type": "shell", "cmd": "cmd notification set_dnd priority"}]},
    {"id": "night", "icon": "🌙", "name": "Nuit", "steps": [{"type": "toggle", "id": "dark", "on": True}, {"type": "slider", "id": "brightness", "value": 20},
                       {"type": "shell", "cmd": "cmd notification set_dnd priority"}, {"type": "toggle", "id": "saver", "on": True}]},
    {"id": "travel", "icon": "🧳", "name": "Voyage", "steps": [{"type": "toggle", "id": "location", "on": True}, {"type": "toggle", "id": "saver", "on": True},
                          {"type": "toggle", "id": "data", "on": True}, {"type": "toggle", "id": "wifi", "on": True}]},
    {"id": "day", "icon": "☀️", "name": "Journée normale", "steps": [{"type": "toggle", "id": "dark", "on": False}, {"type": "slider", "id": "brightness", "value": 140},
                                  {"type": "shell", "cmd": "cmd notification set_dnd off"}, {"type": "toggle", "id": "saver", "on": False}]},
]


def auto_cfg():
    c = jload("automation.json", None)
    if c is None:
        c = {"profiles": BUILTIN_PROFILES, "tasks": []}
        jsave("automation.json", c)
    return c


def run_steps(adb: ADB, steps, log=lambda t: None):
    tg = {t["id"]: t for t in fr.TOGGLES}
    sl = {t["id"]: t for t in fr.SLIDERS}
    ch = {t["id"]: t for t in fr.CHOICES}
    for st in steps:
        try:
            if st["type"] == "toggle" and st["id"] in tg:
                adb.shell(tg[st["id"]]["set_on"] if st.get("on") else tg[st["id"]]["set_off"])
                log(f"{tg[st['id']]['title']} → {'oui' if st.get('on') else 'non'}")
            elif st["type"] == "slider" and st["id"] in sl:
                for c in sl[st["id"]]["set"]:
                    adb.shell(c.format(v=int(st["value"])))
                log(f"{sl[st['id']]['title']} → {st['value']}")
            elif st["type"] == "choice" and st["id"] in ch:
                for c in ([ch[st["id"]]["set"]] if isinstance(ch[st["id"]]["set"], str) else ch[st["id"]]["set"]):
                    adb.shell(c.format(v=st["value"]))
                log(f"{ch[st['id']]['title']} → {st['value']}")
            elif st["type"] == "recipe":
                r = next((x for x in fr.RECIPES if x["id"] == st["id"]), None)
                for c in (r["steps"] if r else []):
                    adb.shell(c, timeout=1800)
                log(f"Recette « {r['title']} » appliquée" if r else "Recette inconnue")
            elif st["type"] == "shell" and st.get("cmd"):
                adb.shell(st["cmd"])
                log("$ " + st["cmd"])
        except Exception as e:  # noqa: BLE001
            log(f"Erreur : {e}")


@route("GET", "/api/auto")
def auto_get(_):
    c = auto_cfg()
    return {**c, "toggles": [{"id": t["id"], "title": t["title"], "icon": t["icon"]} for t in fr.TOGGLES],
            "recipes": [{"id": r["id"], "title": r["title"]} for r in fr.RECIPES],
            "sliders": [{"id": s["id"], "title": s["title"], "min": s["min"], "max": s["max"]} for s in fr.SLIDERS]}


@route("POST", "/api/auto/profile/save")
def profile_save(b):
    c = auto_cfg()
    p = {"id": b.get("id") or "p" + os.urandom(3).hex(), "icon": b.get("icon") or "⭐", "name": (b.get("name") or "Sans nom")[:40],
         "steps": [s for s in b.get("steps", []) if s.get("type") in ("toggle", "slider", "choice", "recipe", "shell")]}
    c["profiles"] = [x for x in c["profiles"] if x["id"] != p["id"]] + [p]
    jsave("automation.json", c)
    return {"id": p["id"]}


@route("POST", "/api/auto/profile/delete")
def profile_delete(b):
    c = auto_cfg()
    c["profiles"] = [x for x in c["profiles"] if x["id"] != b.get("id")]
    c["tasks"] = [t for t in c["tasks"] if t.get("action") != "profile:" + str(b.get("id"))]
    jsave("automation.json", c)
    return {"ok": True}


@route("POST", "/api/auto/profile/run")
def profile_run(b):
    need_device()
    p = next((x for x in auto_cfg()["profiles"] if x["id"] == b.get("id")), None)
    if not p:
        raise ApiError("Profil inconnu")
    return {"job": S.new_job(lambda job, log: run_steps(S.adb, p["steps"], log), "Profil « " + p["name"] + " »")}


@route("POST", "/api/auto/task/save")
def task_save(b):
    c = auto_cfg()
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", b.get("time", "")):
        raise ApiError("Heure invalide (HH:MM)")
    t = {"id": b.get("id") or "t" + os.urandom(3).hex(), "name": (b.get("name") or "Tâche")[:40], "time": b["time"],
         "days": [int(d) for d in b.get("days", range(7)) if 0 <= int(d) <= 6], "action": b.get("action", "sync"), "enabled": bool(b.get("enabled", True)), "last": ""}
    c["tasks"] = [x for x in c["tasks"] if x["id"] != t["id"]] + [t]
    jsave("automation.json", c)
    return {"id": t["id"]}


@route("POST", "/api/auto/task/delete")
def task_delete(b):
    c = auto_cfg()
    c["tasks"] = [t for t in c["tasks"] if t["id"] != b.get("id")]
    jsave("automation.json", c)
    return {"ok": True}


def exec_action(action: str, log=lambda t: None):
    kind, _, arg = action.partition(":")
    if kind == "profile":
        p = next((x for x in auto_cfg()["profiles"] if x["id"] == arg), None)
        if p:
            run_steps(S.adb, p["steps"], log)
    elif kind == "recipe":
        run_steps(S.adb, [{"type": "recipe", "id": arg}], log)
    elif kind == "sync":
        do_sync(S.adb, log)
    elif kind == "backup":
        dest = OUT / f"Sauvegarde_{time.strftime('%Y%m%d_%H%M%S')}"
        dest.mkdir(parents=True, exist_ok=True)
        for f in ("/sdcard/DCIM/", "/sdcard/Pictures/"):
            S.adb.run("pull", f, str(dest), timeout=24 * 3600)
        log("Sauvegarde terminée : " + str(dest))


def scheduler_tick(now: datetime | None = None):
    now = now or datetime.now()
    c = auto_cfg()
    hm = f"{now.hour}:{now.minute:02d}"
    stamp = now.strftime("%Y-%m-%d ") + hm
    changed = False
    for t in c["tasks"]:
        h, m = t["time"].split(":")
        if t.get("enabled") and f"{int(h)}:{m}" == hm and now.weekday() in t.get("days", range(7)) and t.get("last") != stamp:
            t["last"] = stamp
            changed = True
            if S.adb.serial:
                S.new_job(lambda job, log, a=t["action"]: exec_action(a, log), "Tâche : " + t["name"])
    if changed:
        jsave("automation.json", c)


# ======================================================== audit sécurité / vie privée
DANGEROUS = {"CAMERA": "Caméra", "RECORD_AUDIO": "Micro", "ACCESS_FINE_LOCATION": "Position précise", "ACCESS_BACKGROUND_LOCATION": "Position en arrière-plan",
             "READ_CONTACTS": "Contacts", "READ_SMS": "SMS", "SEND_SMS": "Envoi de SMS", "READ_CALL_LOG": "Journal d'appels", "READ_CALENDAR": "Agenda",
             "READ_PHONE_STATE": "État du téléphone", "BODY_SENSORS": "Capteurs corporels", "READ_EXTERNAL_STORAGE": "Stockage", "READ_MEDIA_IMAGES": "Photos"}
WEIGHT = {"ACCESS_BACKGROUND_LOCATION": 4, "RECORD_AUDIO": 3, "CAMERA": 3, "READ_SMS": 3, "SEND_SMS": 3, "READ_CONTACTS": 2, "READ_CALL_LOG": 2,
          "ACCESS_FINE_LOCATION": 2, "READ_CALENDAR": 1, "READ_PHONE_STATE": 1, "BODY_SENSORS": 1, "READ_EXTERNAL_STORAGE": 1, "READ_MEDIA_IMAGES": 1}


def parse_audit(out: str) -> list[dict]:
    res = []
    for blk in out.split("##")[1:]:
        pkg, _, rest = blk.partition("\n")
        pkg = pkg.strip()
        perms = sorted({m.group(1).split(".")[-1] for m in re.finditer(r"([\w.]+): granted=true", rest)} & set(DANGEROUS))
        if perms:
            res.append({"pkg": pkg, "name": fr.app_name(pkg), "perms": perms, "labels": [DANGEROUS[p] for p in perms],
                        "risk": sum(WEIGHT.get(p, 1) for p in perms)})
    return sorted(res, key=lambda x: -x["risk"])


@route("POST", "/api/audit")
def audit(_):
    need_device()
    cmd = "for p in $(pm list packages -3 | cut -d: -f2); do echo \"##$p\"; dumpsys package $p | grep 'granted=true'; done"
    return {"apps": parse_audit(S.adb.shell(cmd, timeout=240).out), "dangerous": DANGEROUS}


# ======================================================= sauvegarde des réglages
@route("GET", "/api/settings/export")
def settings_export(_):
    need_device()
    if not S.settings_rows:
        raise ApiError("Ouvrez d'abord « Tous les réglages » pour les charger.")
    data = {"device": S.adb.getprop("ro.product.model"), "date": datetime.now().isoformat(timespec="seconds"),
            "settings": {f"{n}/{k}": v for n, k, v in S.settings_rows}}
    return ("application/json", json.dumps(data, ensure_ascii=False, indent=1).encode())


@route("POST", "/api/settings/diff")
def settings_diff(b):
    other = (b.get("data") or {}).get("settings", {})
    cur = {f"{n}/{k}": v for n, k, v in S.settings_rows}
    diff = [{"id": k, "current": cur.get(k), "other": v} for k, v in other.items() if cur.get(k) != v]
    return {"diff": diff[:2000], "total": len(diff), "only_here": len([k for k in cur if k not in other])}


@route("POST", "/api/settings/apply")
def settings_apply(b):
    from .server import settings_set
    done = 0
    for it in b.get("items", [])[:200]:
        ns, _, key = it["id"].partition("/")
        if it.get("other") is None:
            continue
        settings_set({"ns": ns, "key": key, "value": it["other"]})
        done += 1
    return {"applied": done}


# ====================================================== messages : modèles et groupes
@route("GET", "/api/templates")
def templates_get(_):
    return {"templates": jload("templates.json", []), "groups": jload("groups.json", {})}


@route("POST", "/api/templates/save")
def templates_save(b):
    t = [x for x in jload("templates.json", []) if x["name"] != b.get("name")]
    t.append({"name": (b.get("name") or "Modèle")[:40], "text": b.get("text", "")})
    jsave("templates.json", t)
    return {"ok": True}


@route("POST", "/api/templates/delete")
def templates_delete(b):
    jsave("templates.json", [x for x in jload("templates.json", []) if x["name"] != b.get("name")])
    return {"ok": True}


@route("POST", "/api/groups/save")
def groups_save(b):
    g = jload("groups.json", {})
    if b.get("delete"):
        g.pop(b.get("name"), None)
    else:
        g[(b.get("name") or "Groupe")[:40]] = list(b.get("numbers", []))
    jsave("groups.json", g)
    return {"ok": True}


@route("GET", "/api/messages/history")
def messages_history(_):
    import csv
    rows = []
    for f in sorted((ROOT / "logs").glob("envois_*.csv"), reverse=True)[:20]:
        try:
            with open(f, newline="", encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    rows.append({"date": r.get("horodatage"), "nom": r.get("nom"), "numero": r.get("numero"), "statut": r.get("statut"), "message": r.get("message")})
        except OSError:
            pass
    return rows[:500]


# ================================================================ flux vidéo
class Stream:
    sock: socket.socket | None = None
    proc: subprocess.Popen | None = None
    port = 0
    log: list = []
    version = ""
    sent = 0


STREAM = Stream()


def scrcpy_server_file(exe: str) -> Path | None:
    d = Path(exe).parent
    for n in ("scrcpy-server", "scrcpy-server.jar"):
        if (d / n).is_file():
            return d / n
    return None


def stream_stop():
    for s in (STREAM.sock,):
        try:
            s and s.close()
        except OSError:
            pass
    if STREAM.proc and STREAM.proc.poll() is None:
        STREAM.proc.terminate()
    if STREAM.port and S.adb.serial:
        S.adb.run("forward", "--remove", f"tcp:{STREAM.port}")
    STREAM.sock = STREAM.proc = None
    STREAM.port = 0


@route("POST", "/api/stream/start")
def stream_start(b):
    need_device()
    stream_stop()
    exe = find_scrcpy()
    if not exe:
        raise ApiError("scrcpy_missing")
    srv = scrcpy_server_file(exe)
    if not srv:
        raise ApiError("Fichier scrcpy-server introuvable à côté de scrcpy.")
    v = subprocess.run([exe, "--version"], capture_output=True, text=True, creationflags=NOWIN, timeout=15).stdout
    m = re.search(r"scrcpy\s+(\d+(?:\.\d+)+)", v)
    if not m:
        raise ApiError("Version de scrcpy illisible.")
    version = m.group(1)
    r = S.adb.run("push", str(srv), "/data/local/tmp/scrcpy-server.jar", timeout=60)
    if not r.ok:
        raise ApiError("Envoi du serveur scrcpy impossible : " + r.text)
    scid = f"{random.randint(0, 0x7FFFFFFF):08x}"
    s0 = socket.socket()
    s0.bind(("127.0.0.1", 0))
    port = s0.getsockname()[1]
    s0.close()
    S.adb.run("forward", f"tcp:{port}", f"localabstract:scrcpy_{scid}")
    size, br, fps = int(b.get("max_size", 1280)), int(b.get("bitrate", 8_000_000)), int(b.get("fps", 60))
    cmd = (f"CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server {version} scid={scid} "
           f"log_level=warn audio=false control=false video_codec=h264 max_size={size} video_bit_rate={br} max_fps={fps} "
           "tunnel_forward=true")   # options par défaut : certaines combinaisons font planter le serveur sur Samsung
    STREAM.log, STREAM.version, STREAM.sent = [], version, 0
    STREAM.proc = subprocess.Popen(S.adb._base() + ["shell", cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NOWIN)
    STREAM.port = port

    def _collect(p=STREAM.proc):
        for raw in iter(p.stdout.readline, b""):
            STREAM.log.append(raw.decode("utf-8", "replace").strip()[:300])
            del STREAM.log[:-60]
    threading.Thread(target=_collect, daemon=True).start()
    sock = None
    for _ in range(40):
        time.sleep(0.25)
        if STREAM.proc.poll() is not None:
            time.sleep(0.3)
            err = " | ".join(STREAM.log[-6:])[:500]
            stream_stop()
            raise ApiError("Le serveur scrcpy s'est arrêté : " + err)
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=2)
            if sock.recv(1) != b"":
                break
            sock.close()
            sock = None
        except OSError:
            sock = None
    if not sock:
        stream_stop()
        raise ApiError("Connexion au flux impossible (scrcpy trop ancien ou incompatible ?).")
    sock.settimeout(None)
    STREAM.sock = sock
    return {"ok": True, "version": version}


@route("POST", "/api/stream/stop")
def stream_stop_route(_):
    stream_stop()
    return {"ok": True}


def stream_pump(wfile):
    """Appelée par le handler HTTP : lit le flux scrcpy (octet factice, nom de l'appareil, codec, puis images
    précédées de 12 octets d'en-tête) et envoie au navigateur du H.264 Annex-B brut."""
    s = STREAM.sock
    if not s:
        return False
    buf = bytearray()

    def need(n):
        while len(buf) < n:
            d = s.recv(65536)
            if not d:
                raise OSError("fin du flux")
            buf.extend(d)
    try:
        need(64 + 4)                           # nom de l'appareil + identifiant du codec ; l'octet factice est déjà lu
        STREAM.log.append("Appareil : " + bytes(buf[0:64]).split(b"\0")[0].decode("utf-8", "replace") + " · codec " + bytes(buf[64:68]).decode("ascii", "replace"))
        del buf[:68]
        while True:
            need(12)
            if buf[0] & 0x80:                  # paquet « session » : largeur et hauteur, sans données
                STREAM.log.append(f"Session {int.from_bytes(buf[4:8], 'big')}x{int.from_bytes(buf[8:12], 'big')}")
                del buf[:12]
                continue
            size = int.from_bytes(buf[8:12], "big") & 0x3FFFFFFF
            need(12 + size)
            data = bytes(buf[12:12 + size])
            del buf[:12 + size]
            wfile.write(data)
            wfile.flush()
            STREAM.sent += len(data)
    except OSError:
        pass
    return True


# ============================================================ tâches de fond
def background():
    last_hist = 0.0
    seen: set[str] = set()
    while True:
        time.sleep(5)
        try:
            now = time.time()
            if S.adb.available:
                devs = {d["serial"] for d in S.adb.devices() if d["state"] == "device"}
                cfg = SYNC_DEFAULT | jload("sync.json", {})
                new = devs - seen
                seen = devs
                if new and cfg["enabled"] and S.adb.serial:
                    S.new_job(lambda job, log: do_sync(S.adb, log, job), "Synchronisation automatique des photos")
            if S.adb.serial and now - last_hist >= 60:
                last_hist = now
                s = sample(S.adb)
                if s:
                    HIST.append(s)
                    del HIST[:-1440]
                    if len(HIST) % 5 == 0:
                        jsave("history.json", HIST)
            scheduler_tick()
        except Exception:  # noqa: BLE001
            pass


def start_background():
    threading.Thread(target=background, daemon=True).start()


# ============================================================ installation / à propos
from . import about  # noqa: E402
from . import setup_tools as st  # noqa: E402


@route("GET", "/api/about")
def about_info(_):
    return {"copyright": about.COPYRIGHT, "owner": about.OWNER, "brand": about.BRAND, "website": about.WEBSITE, "socials": about.SOCIALS}


@route("GET", "/api/setup/status")
def setup_status(_):
    comps = st.components(find_scrcpy)
    return {"components": comps, "missing": [c["id"] for c in comps if not c["installed"]], "asked": bool(st.state().get("asked")),
            "winget": bool(__import__("shutil").which("winget"))}


@route("POST", "/api/setup/skip")
def setup_skip(_):
    st.set_state(asked=True)
    return {"ok": True}


@route("POST", "/api/setup/install")
def setup_install(b):
    ids = [i for i in b.get("ids", []) if i in ("adb", "scrcpy", "node", "wsscrcpy")]
    if not ids:
        raise ApiError("Rien à installer.")
    st.set_state(asked=True)

    def work(job, log):
        res = st.install(ids, log, job, find_scrcpy)
        if res.get("adb"):
            from .adb import find_adb
            S.adb.path = find_adb()
        job["result"] = res
    return {"job": S.new_job(work, "Installation des composants")}


@route("POST", "/api/ws/start")
def ws_start_route(_):
    try:
        return {"port": st.ws_start()}
    except RuntimeError as e:
        raise ApiError(str(e))


@route("POST", "/api/ws/stop")
def ws_stop_route(_):
    st.ws_stop()
    return {"ok": True}


@route("GET", "/api/stream/info")
def stream_info(_):
    return {"alive": bool(STREAM.proc and STREAM.proc.poll() is None), "version": STREAM.version, "sent": STREAM.sent, "log": STREAM.log[-12:]}


@route("POST", "/api/wake")
def wake(_):
    need_device()
    S.adb.shell("input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard")
    return {"ok": True}


# ============================================================= SMS et e-mails
@route("GET", "/api/comm/apps")
def comm_apps(_):
    need_device()
    return comm.detect(S.adb)


@route("GET", "/api/sms")
def sms_list(q):
    need_device()
    rows, err = comm.list_sms(S.adb, q.get("box", "all"), int(q.get("limit", 200)))
    if not S.contacts:
        try:
            S.contacts, _ = msg.load_contacts(S.adb)
        except Exception:
            pass
    comm.link_contacts(rows, S.contacts)
    return {"conversations": comm.conversations(rows), "messages": rows, "error": err}


def _pkg_ok(pkg: str, allowed: dict) -> str:
    if pkg and pkg not in allowed and not re.fullmatch(r"[A-Za-z0-9_.]+", pkg):
        raise ApiError("Application invalide")
    return pkg


@route("POST", "/api/sms/compose")
def sms_compose(b):
    """Ouvre un brouillon SMS sur le téléphone ; envoie seulement si send=true (appui automatique sur Envoyer)."""
    need_device()
    num = re.sub(r"[^\d+]", "", b.get("number", ""))
    if len(num) < 3:
        raise ApiError("Numéro invalide")
    text = b.get("text", "")
    pkg = _pkg_ok(b.get("pkg", ""), comm.SMS_APPS)
    sender = msg.Sender(S.adb)
    sender.wake()
    pk = f" -p {pkg}" if pkg else ""
    r = S.adb.shell(f"am start -a android.intent.action.SENDTO -d {sq('sms:' + num)} --es sms_body {sq(text)}{pk}", timeout=30)
    if "Error" in r.text:
        raise ApiError("Application SMS indisponible : " + r.text[:100])
    if b.get("send"):
        if msg.normalize(num, b.get("cc", "+33")) in msg.get_optout():
            raise ApiError("Ce numéro est dans la liste « ne plus écrire ».")
        ok = sender._tap_send()
        return {"ok": ok, "sent": ok, "note": "" if ok else "Bouton Envoyer introuvable : le brouillon est ouvert sur le téléphone."}
    return {"ok": True, "sent": False}


@route("POST", "/api/mail/compose")
def mail_compose(b):
    """Brouillon d'e-mail pré-rempli dans l'application choisie (l'envoi se fait sur le téléphone)."""
    need_device()
    to = b.get("to", "").strip()
    if to and not re.fullmatch(r"[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+", to):
        raise ApiError("Adresse e-mail invalide")
    pkg = _pkg_ok(b.get("pkg", ""), comm.MAIL_APPS)
    S.adb.shell("input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard")
    pk = f" -p {pkg}" if pkg else ""
    r = S.adb.shell(f"am start -a android.intent.action.SENDTO -d {sq('mailto:' + to)} --es android.intent.extra.SUBJECT {sq(b.get('subject', ''))} "
                    f"--es android.intent.extra.TEXT {sq(b.get('text', ''))}{pk}", timeout=30)
    if "Error" in r.text:
        raise ApiError("Application e-mail indisponible : " + r.text[:100])
    return {"ok": True}


@route("GET", "/api/mail/notifs")
def mail_notifs(_):
    """Seul moyen de « lire » les e-mails sans accès aux applications : leurs notifications actuelles."""
    need_device()
    return [n for n in notifs({}) if n["pkg"] in comm.MAIL_APPS]


# ================================================================== répertoire
@route("GET", "/api/ctc")
def ctc_list(_):
    need_device()
    return comm.load_contacts_full(S.adb)


@route("POST", "/api/ctc/save")
def ctc_save(b):
    need_device()
    try:
        cid, err = comm.save_contact(S.adb, str(b.get("id", "")), b.get("name", ""), list(b.get("phones", [])), list(b.get("emails", [])), b.get("account", ""))
    except ValueError as e:
        raise ApiError(str(e))
    if err:
        raise ApiError(err, 500)
    S.contacts = []          # le répertoire de la page Messages sera relu
    return {"ok": True, "id": cid}


@route("POST", "/api/ctc/delete")
def ctc_delete(b):
    need_device()
    try:
        err = comm.delete_contact(S.adb, str(b.get("id", "")))
    except ValueError as e:
        raise ApiError(str(e))
    if err:
        raise ApiError("Suppression refusée par le téléphone : " + err, 500)
    S.contacts = []
    return {"ok": True}


@route("GET", "/api/root")
def root_info(_):
    need_device()
    return comm.root_status(S.adb)


@route("POST", "/api/ctc/move")
def ctc_move(b):
    need_device()
    try:
        nid, err, lost = comm.move_contact(S.adb, str(b.get("id", "")), b.get("account", ""))
    except ValueError as e:
        raise ApiError(str(e))
    if err:
        raise ApiError(err, 500)
    S.contacts = []
    return {"ok": True, "id": nid, "lost": lost}


@route("POST", "/api/ctc/merge")
def ctc_merge(b):
    need_device()
    try:
        r = comm.merge_contacts(S.adb, str(b.get("primary", "")), [str(x) for x in b.get("others", [])])
    except ValueError as e:
        raise ApiError(str(e))
    except RuntimeError as e:
        raise ApiError(str(e), 500)
    S.contacts = []
    return {"ok": True, **r}
