# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Enrobage autour du binaire adb (sans dependance externe)."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL_PT = ROOT / "platform-tools"
PT_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class Result:
    rc: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.rc == 0

    @property
    def text(self) -> str:
        return (self.out + ("\n" + self.err if self.err.strip() else "")).strip()


def sq(s: str) -> str:
    """Quote shell (cote appareil)."""
    return "'" + str(s).replace("'", "'\\''") + "'"


def find_adb(custom: str | None = None) -> str | None:
    exe = "adb.exe" if os.name == "nt" else "adb"
    cands = []
    if custom:
        cands.append(Path(custom))
    cands.append(LOCAL_PT / exe)
    w = shutil.which("adb")
    if w:
        cands.append(Path(w))
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(env):
            cands.append(Path(os.environ[env]) / "platform-tools" / exe)
    if os.environ.get("LOCALAPPDATA"):
        cands.append(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk" / "platform-tools" / exe)
    for c in cands:
        if c.is_file():
            return str(c)
    return None


def download_platform_tools(progress=None) -> str:
    """Telecharge les platform-tools officiels de Google dans ./platform-tools."""
    with urllib.request.urlopen(PT_URL, timeout=120) as r:
        data = r.read()
    if progress:
        progress(f"{len(data) // 1024} Ko telecharges, extraction...")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(ROOT)
    path = find_adb()
    if not path:
        raise RuntimeError("adb introuvable apres extraction")
    return path


class ADB:
    def __init__(self, path: str | None = None):
        self.path = find_adb(path)
        self.serial: str | None = None

    @property
    def available(self) -> bool:
        return bool(self.path)

    def _base(self) -> list[str]:
        cmd = [self.path or "adb"]
        if self.serial:
            cmd += ["-s", self.serial]
        return cmd

    def run(self, *args: str, timeout: float = 60, raw: bool = False, global_cmd: bool = False):
        """Execute adb <args>. raw=True -> retourne les octets de stdout."""
        if not self.path:
            return Result(127, "", "adb introuvable (voir onglet Appareil).")
        cmd = ([self.path] if global_cmd else self._base()) + list(args)
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return Result(124, "", f"Delai depasse ({timeout}s)")
        except OSError as e:
            return Result(126, "", str(e))
        if raw:
            return p.returncode, p.stdout, p.stderr
        dec = lambda b: b.decode("utf-8", "replace").replace("\r\n", "\n")
        return Result(p.returncode, dec(p.stdout), dec(p.stderr))

    def shell(self, cmd: str, timeout: float = 60) -> Result:
        return self.run("shell", cmd, timeout=timeout)

    def getprop(self, key: str) -> str:
        return self.shell(f"getprop {key}").out.strip()

    def devices(self) -> list[dict]:
        r = self.run("devices", "-l", global_cmd=True, timeout=15)
        devs = []
        for line in r.out.splitlines()[1:]:
            m = re.match(r"(\S+)\s+(device|unauthorized|offline|recovery|sideload|bootloader)\b(.*)", line)
            if m:
                model = re.search(r"model:(\S+)", m.group(3))
                devs.append({"serial": m.group(1), "state": m.group(2),
                             "model": model.group(1) if model else ""})
        return devs

    def screencap_png(self) -> bytes | None:
        res = self.run("exec-out", "screencap", "-p", raw=True, timeout=30)
        if isinstance(res, Result):
            return None
        rc, out, _ = res
        return out if rc == 0 and out[:4] == b"\x89PNG" else None

    def screen_size(self) -> tuple[int, int]:
        m = re.search(r"(\d+)x(\d+)", self.shell("wm size").out.splitlines()[-1] if self.shell("wm size").out else "")
        return (int(m.group(1)), int(m.group(2))) if m else (1080, 1920)

    def android_version(self) -> int:
        try:
            return int(self.getprop("ro.build.version.release").split(".")[0])
        except ValueError:
            return 0
