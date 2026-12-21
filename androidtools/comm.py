# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""SMS et e-mails : détection des applications installées, lecture des SMS, brouillons.

Ce qui est possible par adb (sans root) :
- SMS : lecture via le fournisseur de contenu content://sms (selon version d'Android et constructeur) ;
  écriture : brouillon ouvert dans l'application SMS choisie, envoi par appui automatique sur « Envoyer ».
- E-mails : Android ne donne PAS accès aux messages des applications mail par adb. On peut ouvrir un
  brouillon pré-rempli dans l'application choisie et lire les notifications de ces applications.
"""
from __future__ import annotations

import re

SMS_APPS = {
    "com.google.android.apps.messaging": "Messages (Google)",
    "com.samsung.android.messaging": "Messages (Samsung)",
    "com.android.mms": "Messages (Android)",
    "com.oneplus.mms": "Messages (OnePlus)",
    "com.miui.mms": "Messages (Xiaomi)",
    "com.textra": "Textra",
    "org.thoughtcrime.securesms": "Signal",
}
MAIL_APPS = {
    "com.google.android.gm": "Gmail",
    "com.microsoft.office.outlook": "Outlook",
    "com.samsung.android.email.provider": "Samsung Email",
    "com.yahoo.mobile.client.android.mail": "Yahoo Mail",
    "ch.protonmail.android": "Proton Mail",
    "com.fsck.k9": "K-9 Mail",
    "net.thunderbird.android": "Thunderbird",
    "com.google.android.apps.inbox": "Inbox",
    "fr.laposte.lapostemail": "La Poste Mail",
    "com.orange.mail": "Orange Mail",
    "com.android.email": "E-mail (Android)",
    "com.my.mail": "Mail.ru",
    "me.bluemail.mail": "BlueMail",
    "com.fsck.k9.material": "K-9 Mail",
}
TYPES = {1: "reçu", 2: "envoyé", 3: "brouillon", 4: "à envoyer", 5: "échec", 6: "en file"}


def installed(adb) -> set[str]:
    return set(re.findall(r"package:(\S+)", adb.shell("pm list packages").out))


def detect(adb) -> dict:
    pk = installed(adb)
    default = adb.shell("settings get secure sms_default_application").out.strip()
    sms = [{"pkg": p, "name": n, "default": p == default} for p, n in SMS_APPS.items() if p in pk]
    if default and default != "null" and default in pk and not any(a["pkg"] == default for a in sms):
        sms.insert(0, {"pkg": default, "name": default, "default": True})
    mail = [{"pkg": p, "name": n} for p, n in MAIL_APPS.items() if p in pk]
    return {"sms": sms, "mail": mail, "default_sms": default}


def parse_sms(raw: str) -> list[dict]:
    """Analyse la sortie de `content query` (les corps de SMS peuvent contenir virgules et retours à la ligne)."""
    out = []
    for blk in re.split(r"(?m)^Row: \d+ ", raw)[1:]:
        m = re.match(r"(?s)_id=(\d*), address=(.*?), date=(\d*), read=(\d*), type=(\d*), body=(.*)$", blk.rstrip("\r\n"))
        if not m:
            continue
        out.append({"id": m.group(1), "address": m.group(2), "date": int(m.group(3) or 0), "read": m.group(4) == "1",
                    "type": int(m.group(5) or 0), "kind": TYPES.get(int(m.group(5) or 0), "?"), "body": m.group(6).strip()})
    return out


def list_sms(adb, box: str = "inbox", limit: int = 60) -> tuple[list[dict], str]:
    uri = {"inbox": "content://sms/inbox", "sent": "content://sms/sent", "all": "content://sms"}.get(box, "content://sms/inbox")
    r = adb.shell(f"content query --uri {uri} --projection _id:address:date:read:type:body --sort \"date DESC\"", timeout=90)
    rows = parse_sms(r.out)
    if not rows:
        low = r.text.lower()
        if "permission" in low or "denied" in low or "securityexception" in low:
            return [], "Ce téléphone refuse la lecture des SMS par adb (restriction du constructeur ou d'Android)."
        if "no result" in low or not r.text.strip():
            return [], ""
        return [], r.text.strip()[:200]
    return rows[:limit], ""


def conversations(rows: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for r in rows:
        c = seen.setdefault(r["address"], {"address": r["address"], "last": r, "count": 0, "unread": 0})
        c["count"] += 1
        c["unread"] += 0 if r["read"] or r["type"] != 1 else 1
    return sorted(seen.values(), key=lambda c: -c["last"]["date"])
