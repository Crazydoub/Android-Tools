# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Installation automatique des composants (adb, scrcpy, Node.js, ws-scrcpy) au premier lancement."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from .adb import ROOT, download_platform_tools, find_adb

# npm passe par cmd.exe, qui refuse les chemins réseau (UNC) : on installe sur le disque local
VENDOR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AndroidTools" / "vendor"
WS_DIR = VENDOR / "ws-scrcpy"
WS_URL = "https://github.com/NetrisTV/ws-scrcpy/archive/refs/heads/master.zip"
FLAG = ROOT / "data" / "setup.json"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def node_dir() -> Path | None:
    w = shutil.which("node")
    if w:
        return Path(w).parent
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base and (Path(base) / "nodejs" / "node.exe").is_file():
            return Path(base) / "nodejs"
    return None


def ws_installed() -> bool:
    return (WS_DIR / "dist" / "index.js").is_file()


def components(find_scrcpy) -> list[dict]:
    return [
        {"id": "adb", "title": "Outils ADB (Google)", "desc": "Indispensables pour parler au téléphone.", "size": "≈ 12 Mo", "installed": bool(find_adb())},
        {"id": "scrcpy", "title": "scrcpy", "desc": "Miroir fluide de l'écran (fenêtre dédiée) et serveur vidéo pour la page.", "size": "≈ 30 Mo", "installed": bool(find_scrcpy())},
        {"id": "node", "title": "Node.js (LTS)", "desc": "Nécessaire pour ws-scrcpy (affichage dans la page web).", "size": "≈ 30 Mo", "installed": bool(node_dir())},
        {"id": "wsscrcpy", "title": "ws-scrcpy", "desc": "Écran du téléphone directement dans la page. Si l'installation échoue, le flux intégré est utilisé à la place.", "size": "≈ 200 Mo", "installed": ws_installed()},
    ]


def state() -> dict:
    try:
        return json.loads(FLAG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_state(**kw):
    s = state() | kw
    FLAG.parent.mkdir(parents=True, exist_ok=True)
    FLAG.write_text(json.dumps(s), encoding="utf-8")


def _run(cmd, log, cwd=None, env=None, timeout=1800) -> int:
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NOWIN)
    import threading
    threading.Timer(timeout, p.kill).start()
    for raw in iter(p.stdout.readline, b""):
        line = raw.decode("utf-8", "replace").strip()
        if line and not set(line) <= set("-\\|/ "):
            log(line.split("\r")[-1][:300])
    return p.wait()


def _winget(pkg_id, log) -> bool:
    if not shutil.which("winget"):
        log("winget est introuvable (Windows 10/11 récent requis). Installez ce composant à la main.")
        return False
    # winget renvoie un code non nul si le paquet est déjà à jour : on vérifie le résultat ensuite
    return _run(["winget", "install", "--id", pkg_id, "-e", "--accept-source-agreements", "--accept-package-agreements"], log) == 0


def install(ids: list[str], log, job, find_scrcpy) -> dict:
    results = {}
    n = max(1, len(ids))
    for i, cid in enumerate(ids):
        job["progress"] = i / n
        log(f"━━ {cid} ━━")
        ok = False
        try:
            if cid == "adb":
                download_platform_tools(log)
                ok = bool(find_adb())
            elif cid == "scrcpy":
                _winget("Genymobile.scrcpy", log)
                ok = bool(find_scrcpy())
            elif cid == "node":
                _winget("OpenJS.NodeJS.LTS", log)
                ok = bool(node_dir())
            elif cid == "wsscrcpy":
                ok = _install_ws(log)
        except Exception as e:  # noqa: BLE001
            log(f"Erreur : {e}")
        results[cid] = ok
        log(("✔ " if ok else "✖ ") + cid + (" installé" if ok else " non installé"))
        if cid == "wsscrcpy" and not ok:
            log("ws-scrcpy indisponible : l'écran dans la page utilisera le flux intégré (scrcpy suffit).")
    job["progress"] = 1
    set_state(done=True)
    return results


def _install_ws(log) -> bool:
    nd = node_dir()
    if not nd:
        log("Node.js introuvable : installez-le d'abord.")
        return False
    env = dict(os.environ)
    env["PATH"] = str(nd) + os.pathsep + env.get("PATH", "")
    npm = str(nd / "npm.cmd") if (nd / "npm.cmd").exists() else "npm"
    VENDOR.mkdir(parents=True, exist_ok=True)
    log("Téléchargement de ws-scrcpy (github.com/NetrisTV/ws-scrcpy)…")
    with urllib.request.urlopen(WS_URL, timeout=180) as r:
        data = r.read()
    shutil.rmtree(WS_DIR, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(VENDOR)
    src = next(VENDOR.glob("ws-scrcpy-*"), None)
    if not src:
        return False
    src.rename(WS_DIR)
    log("npm install (plusieurs minutes ; scripts natifs ignorés : le terminal distant de ws-scrcpy sera indisponible)…")
    if _run([npm, "install", "--ignore-scripts", "--no-audit", "--no-fund"], log, cwd=WS_DIR, env=env, timeout=1500) != 0:
        return False
    log("Compilation…")
    if _run([npm, "run", "dist:prod"], log, cwd=WS_DIR, env=env, timeout=1500) != 0:
        return False
    dist = WS_DIR / "dist"
    if (dist / "package.json").exists():
        _run([npm, "install", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], log, cwd=dist, env=env, timeout=1500)
    return ws_installed()


_ws: dict = {}


def bind_local(dist: Path) -> bool:
    """ws-scrcpy écoute par défaut sur toutes les interfaces : n'importe qui sur le réseau pourrait piloter le téléphone.
    On force l'écoute sur 127.0.0.1 dans le fichier compilé."""
    f = dist / "index.js"
    if not f.exists():
        return False
    t = f.read_text(encoding="utf-8", errors="replace")
    if "/*local*/" in t:
        return True
    t2, n = re.subn(r"\.listen\((\w+),\s*(?=function\b|\(\)\s*=>)", r'.listen(\1,"127.0.0.1"/*local*/,', t)
    if n:
        f.write_text(t2, encoding="utf-8")
    return bool(n)


def ws_start(log=print) -> int:
    if _ws.get("p") and _ws["p"].poll() is None:
        return 8000
    nd = node_dir()
    if not nd or not ws_installed():
        raise RuntimeError("ws-scrcpy n'est pas installé.")
    if not bind_local(WS_DIR / "dist"):
        raise RuntimeError("Impossible de restreindre ws-scrcpy à cet ordinateur (sécurité) : démarrage annulé.")
    env = dict(os.environ)
    env["PATH"] = str(nd) + os.pathsep + env.get("PATH", "")
    _ws["p"] = subprocess.Popen([str(nd / "node.exe"), "index.js"], cwd=WS_DIR / "dist", env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=NOWIN)
    return 8000


def ws_stop():
    p = _ws.get("p")
    if p and p.poll() is None:
        p.terminate()
    _ws.clear()
