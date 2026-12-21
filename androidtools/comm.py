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
    "com.trtf.blue": "TypeApp",
    "com.my.mail": "Mail.ru",
    "com.edison.mail": "Edison Mail",
    "com.tutanota": "Tuta Mail",
    "com.readdle.spark": "Spark",
    "org.kman.AquaMail": "AquaMail",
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
        c = seen.setdefault(r["address"], {"address": r["address"], "name": "", "last": r, "count": 0, "unread": 0})
        c["name"] = c["name"] or r.get("name", "")
        c["count"] += 1
        c["unread"] += 0 if r["read"] or r["type"] != 1 else 1
    return sorted(seen.values(), key=lambda c: -c["last"]["date"])


def key(num: str) -> str:
    """Clé de comparaison tolérante : +33 6 12…, 06 12… et 0033 6 12… donnent la même clé (9 derniers chiffres)."""
    d = re.sub(r"\D", "", num or "")
    return d[-9:] if len(d) >= 9 else d


def link_contacts(rows: list[dict], contacts) -> None:
    """Ajoute le champ « name » aux SMS dont le numéro est dans le répertoire."""
    names = {key(c.number): c.name for c in contacts if key(c.number)}
    for r in rows:
        r["name"] = names.get(key(r["address"]), "") if re.search(r"\d{6}", r["address"]) else ""


# ======================================================================= répertoire
CU = "content://com.android.contacts"
MT_NAME, MT_PHONE, MT_MAIL = "vnd.android.cursor.item/name", "vnd.android.cursor.item/phone_v2", "vnd.android.cursor.item/email_v2"


def account_label(atype: str, aname: str) -> str:
    t = (atype or "").lower()
    if t == "com.google":
        return f"Gmail ({aname})"
    if "samsung" in t or t in ("vnd.sec.contact.phone", "com.osp.app.signin"):
        return "Samsung" + (f" ({aname})" if aname and aname != "vnd.sec.contact.phone" else "")
    if not t or t in ("null", "com.android.local", "vnd.sec.contact.phone"):
        return "Téléphone"
    if "exchange" in t or "outlook" in t:
        return f"Exchange/Outlook ({aname})"
    if "tachyon" in t:
        return "Google Meet"
    if "whatsapp" in t:
        return "WhatsApp"
    return f"{atype} ({aname})" if aname else atype


def _rows(raw: str) -> list[str]:
    return re.split(r"(?m)^Row: \d+ ", raw)[1:]


def load_contacts_full(adb) -> dict:
    raw = adb.shell(f"content query --uri {CU}/raw_contacts --projection _id:account_name:account_type:display_name:starred "
                    "--where " + _q("deleted=0"), timeout=120).out
    people: dict[str, dict] = {}
    for b in _rows(raw):
        m = re.match(r"(?s)_id=(\d+), account_name=(.*?), account_type=(.*?), display_name=(.*?), starred=(\d*)\s*$", b.strip())
        if not m:
            continue
        an, at = ("" if m.group(2) == "NULL" else m.group(2)), ("" if m.group(3) == "NULL" else m.group(3))
        people[m.group(1)] = {"id": m.group(1), "name": "" if m.group(4) == "NULL" else m.group(4).strip(), "account": f"{at}|{an}",
                              "account_label": account_label(at, an), "starred": m.group(5) == "1", "phones": [], "emails": []}
    data = adb.shell(f"content query --uri {CU}/data --projection raw_contact_id:mimetype:data1 "
                     "--where " + _q(f"mimetype='{MT_PHONE}' OR mimetype='{MT_MAIL}'"), timeout=180).out
    for b in _rows(data):
        m = re.match(r"(?s)raw_contact_id=(\d+), mimetype=(.*?), data1=(.*)$", b.strip())
        if not m or m.group(1) not in people or m.group(3) in ("NULL", ""):
            continue
        people[m.group(1)]["phones" if m.group(2) == MT_PHONE else "emails"].append(m.group(3).strip())
    accounts: dict[str, dict] = {}
    for p in people.values():
        a = accounts.setdefault(p["account"], {"key": p["account"], "label": p["account_label"], "count": 0})
        a["count"] += 1
    lst = sorted(people.values(), key=lambda p: (p["name"] or "~").lower())
    return {"contacts": lst, "accounts": sorted(accounts.values(), key=lambda a: -a["count"])}


def _q(s: str) -> str:
    from .adb import sq
    return sq(s)


def _bind(k: str, t: str, v) -> str:
    return "--bind " + _q(f"{k}:{t}:{v}")


def _data_ids(adb, rid: str) -> list[str]:
    out = adb.shell(f"content query --uri {CU}/data --projection _id --where " + _q(f"raw_contact_id={rid} AND (mimetype='{MT_NAME}' OR mimetype='{MT_PHONE}' OR mimetype='{MT_MAIL}')"), timeout=60).out
    return re.findall(r"_id=(\d+)", out)


def _insert_data(adb, rid: str, name: str, phones: list[str], emails: list[str]) -> str:
    err = ""
    jobs = []
    if name:
        first, _, rest = name.partition(" ")
        jobs.append((MT_NAME, [_bind("data1", "s", name), _bind("data2", "s", first)] + ([_bind("data3", "s", rest)] if rest else [])))
    for p in phones:
        jobs.append((MT_PHONE, [_bind("data1", "s", p), _bind("data2", "i", 2)]))
    for e in emails:
        jobs.append((MT_MAIL, [_bind("data1", "s", e), _bind("data2", "i", 1)]))
    for mt, binds in jobs:
        r = adb.shell(f"content insert --uri {CU}/data {_bind('raw_contact_id', 'i', rid)} {_bind('mimetype', 's', mt)} " + " ".join(binds), timeout=30)
        if "Exception" in r.text or "Error" in r.text:
            err = r.text.strip()[:200]
    return err


def save_contact(adb, cid: str, name: str, phones: list[str], emails: list[str], account: str = "") -> tuple[str, str]:
    name = name.strip()
    phones = [re.sub(r"[^\d+*#]", "", p) for p in phones if p.strip()]
    emails = [e.strip() for e in emails if e.strip()]
    if not name and not phones and not emails:
        raise ValueError("Contact vide")
    if cid:
        if not cid.isdigit():
            raise ValueError("Identifiant invalide")
        old = _data_ids(adb, cid)
        err = _insert_data(adb, cid, name, phones, emails)
        if err:
            return cid, "Modification refusée par le téléphone : " + err      # les anciennes données sont conservées
        if old:
            adb.shell(f"content delete --uri {CU}/data --where " + _q("_id IN (" + ",".join(old) + ")"), timeout=60)
        return cid, ""
    at, _, an = account.partition("|")
    binds = (_bind("account_type", "s", at) + " " + _bind("account_name", "s", an)) if at else ""
    r = adb.shell(f"content insert --uri {CU}/raw_contacts {binds}".strip(), timeout=30)
    if "Exception" in r.text or "Error" in r.text:
        return "", "Création refusée par le téléphone : " + r.text.strip()[:200]
    out = adb.shell(f"content query --uri {CU}/raw_contacts --projection _id --sort \"_id DESC\"", timeout=60).out
    m = re.search(r"_id=(\d+)", out)
    if not m:
        return "", "Contact créé mais introuvable."
    return m.group(1), _insert_data(adb, m.group(1), name, phones, emails)


def delete_contact(adb, cid: str) -> str:
    if not cid.isdigit():
        raise ValueError("Identifiant invalide")
    r = adb.shell(f"content delete --uri {CU}/raw_contacts --where " + _q(f"_id={cid}"), timeout=60)
    return "" if "Exception" not in r.text else r.text.strip()[:200]


# ======================================================================= état root / bootloader (lecture seule)
def root_status(adb) -> dict:
    def prop(k):
        return adb.shell(f"getprop {k}").out.strip()
    p = {k: prop(k) for k in ("ro.product.brand", "ro.product.model", "ro.build.version.release", "ro.build.version.security_patch", "ro.boot.verifiedbootstate",
                              "ro.boot.flash.locked", "ro.boot.vbmeta.device_state", "ro.boot.warranty_bit", "ro.warranty_bit", "ro.build.tags", "ro.debuggable", "ro.secure")}
    su = adb.shell("ls /system/xbin/su /system/bin/su /sbin/su /system/sbin/su /vendor/bin/su /su/bin/su 2>/dev/null").out.strip()
    pk = installed(adb)
    managers = [n for k, n in (("com.topjohnwu.magisk", "Magisk"), ("io.github.vvb2060.magisk", "Magisk"), ("me.weishu.kernelsu", "KernelSU"), ("eu.chainfire.supersu", "SuperSU"),
                               ("com.noshufou.android.su", "Superuser")) if k in pk]
    oem = adb.shell("settings get global oem_unlock_allowed").out.strip()
    locked = p["ro.boot.flash.locked"] == "1" or p["ro.boot.vbmeta.device_state"] == "locked" or p["ro.boot.verifiedbootstate"] == "green"
    unlocked = p["ro.boot.flash.locked"] == "0" or p["ro.boot.vbmeta.device_state"] == "unlocked" or p["ro.boot.verifiedbootstate"] == "orange"
    rooted = bool(su) or bool(managers) or p["ro.debuggable"] == "1" and p["ro.secure"] == "0"
    brand = p["ro.product.brand"].lower()
    knox = p["ro.boot.warranty_bit"] or p["ro.warranty_bit"]
    return {"props": p, "brand": p["ro.product.brand"], "model": p["ro.product.model"], "android": p["ro.build.version.release"], "patch": p["ro.build.version.security_patch"],
            "rooted": rooted, "su": su, "managers": managers,
            "bootloader": "verrouillé" if locked and not unlocked else "déverrouillé" if unlocked else "inconnu",
            "oem_unlock_allowed": {"1": True, "0": False}.get(oem),
            "samsung": brand == "samsung", "knox_tripped": knox == "1" if knox else None}
