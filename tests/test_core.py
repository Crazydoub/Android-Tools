# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from androidtools import messaging as m  # noqa: E402
from androidtools.settings_db import explain  # noqa: E402
from androidtools.tools import CATALOG, run_action  # noqa: E402
from androidtools.adb import Result, sq  # noqa: E402

XML = ('<?xml version="1.0"?><hierarchy><node text="" content-desc="Joindre" clickable="true" enabled="true" '
       'bounds="[0,100][100,200]"/><node text="" content-desc="Envoyer un SMS" clickable="true" enabled="true" '
       'bounds="[900,1800][1000,1900]"/></hierarchy>UI hierarchy dumped to: /dev/tty')


class T(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(m.normalize("06 12 34 56 78"), "+33612345678")
        self.assertEqual(m.normalize("0033 6 12 34 56 78"), "+33612345678")
        self.assertEqual(m.normalize("+1 (555) 123-4567"), "+15551234567")

    def test_parse_contacts(self):
        raw = ("Row: 0 display_name=Jean Dupont, data1=06 11 22 33 44\n"
               "Row: 1 display_name=Dupont, Marie, data1=+33 6 55 44 33 22\n"
               "Row: 2 display_name=Doublon, data1=0611223344\n")
        cs = m.parse_contacts(raw)
        self.assertEqual([c.number for c in cs], ["+33655443322", "+33611223344"])  # tri par nom
        self.assertEqual(cs[1].first, "Jean")

    def test_render(self):
        c = m.Contact("Jean Dupont", "+33611223344")
        self.assertEqual(m.render("Salut {prenom} {nom} !", c), "Salut Jean Dupont!")
        self.assertEqual(m.render("Hello {inconnu}", c), "Hello {inconnu}")

    def test_send_button(self):
        self.assertEqual(m.find_send_button(XML), (950, 1850))
        self.assertIsNone(m.find_send_button("rien"))

    def test_explain(self):
        self.assertTrue(explain("global", "window_animation_scale")[2])
        text, _, known = explain("secure", "foo_wifi_bar", "1")
        self.assertFalse(known)
        self.assertIn("Wi-Fi", text)

    def test_levels_and_sensitive(self):
        from androidtools.settings_db import explain_ex
        from androidtools.settings_more import sensitivity, MORE
        self.assertGreater(len(MORE), 200)
        self.assertEqual(explain_ex("global", "wifi_on", "1")[2], "doc")
        self.assertEqual(explain_ex("global", "sec_wifi_hotspot_auto_off", "1")[2], "inferred")
        self.assertEqual(explain_ex("global", "zzqq", "12")[2], "unknown")
        self.assertIsNotNone(sensitivity("secure", "location_mode"))
        self.assertIsNotNone(sensitivity("global", "adb_enabled"))
        self.assertIsNone(sensitivity("system", "screen_brightness"))

    def test_friendly(self):
        from androidtools.friendly import app_name, RECIPES
        self.assertEqual(app_name("com.whatsapp"), "WhatsApp")
        self.assertEqual(app_name("fr.bank.monapp"), "Monapp")
        self.assertTrue(all(r["steps"] for r in RECIPES))

    def test_sq(self):
        self.assertEqual(sq("l'a"), "'l'\\''a'")

    def test_catalog_formats(self):
        class Fake:
            def shell(self, c, timeout=60):
                return Result(0, c, "")

            def run(self, *a, **k):
                return Result(0, " ".join(a), "")
        for a in CATALOG:
            if a.name == "Capture d'écran":
                continue
            vals = {p.name: (p.choices[0] if p.choices else p.default or "x") for p in a.params}
            self.assertIsInstance(run_action(Fake(), a, vals), str, a.name)

    def test_campaign_dry_run(self):
        logs = []
        plan = m.Plan([m.Contact("A B", "+33611111111")], "Salut {prenom}", dry_run=True)
        c = m.Campaign(None, plan, logs.append, lambda i, n: None)
        c._run()
        self.assertTrue(any("SIMULATION" in x for x in logs))


if __name__ == "__main__":
    unittest.main()


class CommTests(unittest.TestCase):
    def test_parse_sms(self):
        from androidtools import comm
        raw = ("Row: 0 _id=5, address=+33612345678, date=1700000000000, read=0, type=1, body=Salut, ça va ?\nTu viens ?\n"
               "Row: 1 _id=4, address=Banque, date=1699999999000, read=1, type=2, body=ok\n")
        rows = comm.parse_sms(raw)
        self.assertEqual(len(rows), 2)
        self.assertIn("Tu viens", rows[0]["body"])
        self.assertEqual(rows[1]["kind"], "envoyé")
        c = comm.conversations(rows)
        self.assertEqual(c[0]["unread"], 1)


class LinkTests(unittest.TestCase):
    def test_link_contacts(self):
        from androidtools import comm, messaging as m
        rows = [{"address": "0612345678", "read": True, "type": 1, "date": 1, "body": "a"}, {"address": "Banque", "read": True, "type": 1, "date": 2, "body": "b"}]
        comm.link_contacts(rows, [m.Contact("Alice", "+33612345678")])
        self.assertEqual(rows[0]["name"], "Alice")
        self.assertEqual(rows[1]["name"], "")
        self.assertEqual(comm.conversations(rows)[1]["name"], "Alice")


class ContactTests(unittest.TestCase):
    def test_account_label(self):
        from androidtools import comm
        self.assertTrue(comm.account_label("com.google", "a@gmail.com").startswith("Gmail"))
        self.assertEqual(comm.account_label("", ""), "Téléphone")
        self.assertTrue(comm.account_label("com.samsung.android.mobileservice", "x").startswith("Samsung"))


class OfficialTests(unittest.TestCase):
    def test_official_doc(self):
        from androidtools.settings_db import explain_ex, official
        self.assertGreater(len(official()), 500)
        t, v, lvl = explain_ex("system", "end_button_behavior", "0")
        self.assertIn(lvl, ("doc", "official"))
        t, v, lvl = explain_ex("system", "aod_mode_before_psm", "1")
        self.assertEqual(lvl, "inferred")
        self.assertIn("AOD", t)


class MoveTests(unittest.TestCase):
    def test_parse_kv(self):
        from androidtools import comm
        b = "mimetype=vnd.android.cursor.item/note, data1=Salut, ça va, data2=NULL, data3=x"
        r = comm.parse_kv(b, comm.COLS)
        self.assertEqual(r["mimetype"], "vnd.android.cursor.item/note")
        self.assertEqual(r["data1"], "Salut, ça va")
        self.assertEqual(r["data2"], "")
        self.assertEqual(r["data3"], "x")
