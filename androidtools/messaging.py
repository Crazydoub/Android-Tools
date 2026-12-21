# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Contacts + envoi de messages automatiques (SMS / WhatsApp) pilotes par adb."""
from __future__ import annotations

import csv
import json
import random
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .adb import ADB, ROOT, sq

DATA = ROOT / "data"
LOGS = ROOT / "logs"
OPTOUT_FILE = DATA / "optout.json"
COUNTER_FILE = DATA / "daily_counter.json"

CHANNELS = {
    "SMS (appli Messages + clic Envoyer)": "sms_ui",
    "SMS direct (service isms, expérimental)": "sms_direct",
    "WhatsApp (clic Envoyer)": "whatsapp",
}


@dataclass
class Contact:
    name: str
    number: str

    @property
    def first(self) -> str:
        return self.name.split()[0] if self.name and not self.name.startswith("+") else ""

    @property
    def last(self) -> str:
        parts = self.name.split()
        return " ".join(parts[1:]) if len(parts) > 1 else ""


# ------------------------------------------------------------------ contacts
def normalize(number: str, default_cc: str = "+33") -> str:
    n = re.sub(r"[^\d+]", "", number or "")
    if n.startswith("00"):
        n = "+" + n[2:]
    if n.startswith("0") and default_cc:
        n = default_cc + n[1:]
    return n


def parse_contacts(raw: str, default_cc: str = "+33") -> list[Contact]:
    seen, out = set(), []
    for line in raw.splitlines():
        m = re.search(r"display_name=(.*?), data1=(.*)$", line.strip())
        if not m:
            continue
        num = normalize(m.group(2), default_cc)
        if len(num) < 6 or num in seen:
            continue
        seen.add(num)
        out.append(Contact(m.group(1).strip() or num, num))
    return sorted(out, key=lambda c: c.name.lower())


def load_contacts(adb: ADB, default_cc: str = "+33") -> tuple[list[Contact], str]:
    r = adb.shell("content query --uri content://com.android.contacts/data/phones "
                  "--projection display_name:data1", timeout=120)
    contacts = parse_contacts(r.out, default_cc)
    err = "" if contacts else (r.text or "Aucun contact renvoyé (permission refusée ? importez un CSV).")
    return contacts, err


def import_csv(path: str, default_cc: str = "+33") -> list[Contact]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].lower() not in ("nom", "name"):
                n = normalize(row[1], default_cc)
                if len(n) >= 6:
                    out.append(Contact(row[0].strip() or n, n))
    return out


def export_csv(path: str, contacts: list[Contact]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["nom", "numero"])
        for c in contacts:
            w.writerow([c.name, c.number])


# ------------------------------------------------------------- opt-out / quota
def _load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def get_optout() -> set[str]:
    return set(_load(OPTOUT_FILE, []))


def set_optout(numbers) -> None:
    _save(OPTOUT_FILE, sorted(set(numbers)))


def sent_today() -> int:
    d = _load(COUNTER_FILE, {})
    return d.get("n", 0) if d.get("date") == datetime.now().strftime("%Y-%m-%d") else 0


def add_sent_today(k: int = 1) -> None:
    _save(COUNTER_FILE, {"date": datetime.now().strftime("%Y-%m-%d"), "n": sent_today() + k})


# ------------------------------------------------------------------ modèle
def render(template: str, c: Contact) -> str:
    vals = {"prenom": c.first, "nom": c.last, "nom_complet": c.name, "numero": c.number,
            "date": datetime.now().strftime("%d/%m/%Y"), "heure": datetime.now().strftime("%H:%M")}
    txt = re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), template)
    return re.sub(r"[ \t]+([,!.])", r"\1", re.sub(r"[ \t]{2,}", " ", txt)).strip()


# --------------------------------------------------------------- UI automation
_SEND_RE = re.compile(r"^\s*(send|envoyer|senden|enviar|invia|verzenden)\b", re.I)
_BAD_RE = re.compile(r"attach|joindre|pi[eè]ce|media|emoji|sticker|camera|cam[ée]ra|voice|vocal|micro", re.I)


def find_send_button(xml: str) -> tuple[int, int] | None:
    i, j = xml.find("<?xml"), xml.rfind("</hierarchy>")
    if i < 0 or j < 0:
        return None
    try:
        root = ET.fromstring(xml[i:j + len("</hierarchy>")])
    except ET.ParseError:
        return None
    best, best_score = None, 0
    for n in root.iter("node"):
        if n.get("enabled") == "false":
            continue
        desc, text, rid = n.get("content-desc", ""), n.get("text", ""), n.get("resource-id", "")
        label = desc or text
        score = 0
        if label and _SEND_RE.match(label) and not _BAD_RE.search(label):
            score = 3
        elif re.search(r"send(_button|_btn|button)?\d*$|Draft:Send|btn_send", rid, re.I) and not _BAD_RE.search(rid):
            score = 2
        if score and n.get("clickable") == "true":
            score += 1
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        if score > best_score and m:
            x1, y1, x2, y2 = map(int, m.groups())
            best, best_score = ((x1 + x2) // 2, (y1 + y2) // 2), score
    return best


class Sender:
    def __init__(self, adb: ADB, default_cc: str = "+33"):
        self.adb = adb
        self.cc = default_cc

    def wake(self):
        self.adb.shell("input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard")
        time.sleep(0.8)

    def _tap_send(self, wait: float = 2.5) -> bool:
        time.sleep(wait)
        for _ in range(3):
            r = self.adb.shell("uiautomator dump /dev/tty", timeout=30)
            pos = find_send_button(r.out)
            if pos:
                self.adb.shell(f"input tap {pos[0]} {pos[1]}")
                time.sleep(1.2)
                return True
            time.sleep(1.5)
        return False

    def send(self, c: Contact, text: str, channel: str) -> tuple[bool, str]:
        self.wake()
        if channel == "sms_direct":
            r = self.adb.shell("service call isms 5 i32 0 s16 com.android.mms.service s16 null "
                               f"s16 {sq(c.number)} s16 null s16 {sq(text)} s16 null s16 null i32 0 i64 0")
            ok = r.ok and "Exception" not in r.out and "Parcel" in r.out
            return ok, ("envoyé (isms)" if ok else "isms a échoué: " + r.text[:120])
        if channel == "whatsapp":
            num = re.sub(r"\D", "", normalize(c.number, self.cc))
            url = f"https://wa.me/{num}?text={urllib.parse.quote(text)}"
            r = self.adb.shell(f"am start -a android.intent.action.VIEW -d {sq(url)} -p com.whatsapp", timeout=30)
            if "Error" in r.text:
                return False, "WhatsApp indisponible: " + r.text[:100]
            ok = self._tap_send(wait=4)
            self.adb.shell("input keyevent KEYCODE_BACK")
            return ok, "envoyé (WhatsApp)" if ok else "bouton Envoyer introuvable"
        # sms_ui
        r = self.adb.shell("am start -a android.intent.action.SENDTO "
                           f"-d {sq('sms:' + c.number)} --es sms_body {sq(text)} --ez exit_on_sent true", timeout=30)
        if "Error" in r.text:
            return False, "Appli SMS indisponible: " + r.text[:100]
        ok = self._tap_send()
        return ok, "envoyé (SMS)" if ok else "bouton Envoyer introuvable"


# ---------------------------------------------------------------- campagne
@dataclass
class Plan:
    contacts: list[Contact]
    template: str
    channel: str = "sms_ui"
    delay_min: float = 8
    delay_max: float = 20
    daily_cap: int = 100
    dry_run: bool = True


class Campaign:
    def __init__(self, adb: ADB, plan: Plan, log: Callable[[str], None],
                 progress: Callable[[int, int], None], default_cc: str = "+33"):
        self.adb, self.plan, self.log, self.progress = adb, plan, log, progress
        self.sender = Sender(adb, default_cc)
        self.stop_evt = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_evt.set()

    def _run(self):
        p, optout = self.plan, get_optout()
        targets = [c for c in p.contacts if c.number not in optout]
        skipped = len(p.contacts) - len(targets)
        if skipped:
            self.log(f"{skipped} contact(s) exclu(s) (liste d'opposition).")
        LOGS.mkdir(parents=True, exist_ok=True)
        logf = LOGS / f"envois_{datetime.now():%Y%m%d_%H%M%S}.csv"
        ok_n = ko_n = 0
        with open(logf, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["horodatage", "nom", "numero", "statut", "detail", "message"])
            for i, c in enumerate(targets, 1):
                if self.stop_evt.is_set():
                    self.log("Arrêt demandé.")
                    break
                if not p.dry_run and sent_today() >= p.daily_cap:
                    self.log(f"Plafond quotidien atteint ({p.daily_cap}). Arrêt.")
                    break
                msg = render(p.template, c)
                if p.dry_run:
                    st, det = "SIMULATION", "non envoyé"
                else:
                    try:
                        good, det = self.sender.send(c, msg, p.channel)
                    except Exception as e:  # noqa: BLE001
                        good, det = False, f"erreur: {e}"
                    st = "OK" if good else "ECHEC"
                    if good:
                        add_sent_today()
                        ok_n += 1
                    else:
                        ko_n += 1
                w.writerow([datetime.now().isoformat(timespec="seconds"), c.name, c.number, st, det, msg])
                f.flush()
                self.log(f"[{i}/{len(targets)}] {c.name} ({c.number}) → {st} {det}")
                self.progress(i, len(targets))
                if i < len(targets) and not p.dry_run:
                    d = random.uniform(p.delay_min, max(p.delay_min, p.delay_max))
                    if self.stop_evt.wait(d):
                        self.log("Arrêt demandé.")
                        break
        self.log(f"Terminé — OK: {ok_n}, échecs: {ko_n}. Journal: {logf}")
