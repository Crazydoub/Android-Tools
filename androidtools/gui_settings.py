# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Onglet « Réglages » : tous les settings Android, recherche instantanée, édition, explications."""
from __future__ import annotations

import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .adb import ROOT, sq
from .settings_db import NS_HELP, explain

BACKUP = ROOT / "data" / "settings_backup.json"
NSES = ("system", "secure", "global")


class SettingsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self.rows: list[tuple[str, str, str]] = []     # (ns, key, value)
        self.after_id = None
        self.sel: tuple[str, str] | None = None
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Rechercher (Ctrl+F) :").pack(side="left")
        self.q = tk.StringVar()
        self.entry = ttk.Entry(bar, textvariable=self.q, width=34)
        self.entry.pack(side="left", padx=4)
        self.q.trace_add("write", lambda *_: self._debounce())
        self.entry.bind("<Down>", lambda e: self._focus_tree())
        self.entry.bind("<Escape>", lambda e: self.q.set(""))
        self.ns = tk.StringVar(value="all")
        for t, v in (("Tous", "all"), ("system", "system"), ("secure", "secure"), ("global", "global")):
            ttk.Radiobutton(bar, text=t, value=v, variable=self.ns, command=self._apply_filter).pack(side="left", padx=3)
        self.only_known = tk.BooleanVar()
        ttk.Checkbutton(bar, text="Documentés seulement", variable=self.only_known, command=self._apply_filter).pack(side="left", padx=8)
        ttk.Button(bar, text="Charger / Recharger (F5)", command=self.load).pack(side="left")
        ttk.Button(bar, text="Exporter…", command=self.export).pack(side="left", padx=4)
        self.count = ttk.Label(bar, text="")
        self.count.pack(side="right")

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, pady=6)
        lf = ttk.Frame(pw)
        pw.add(lf, weight=3)
        cols = ("ns", "key", "value")
        self.tree = ttk.Treeview(lf, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("ns", "Espace", 70), ("key", "Réglage", 270), ("value", "Valeur", 220)):
            self.tree.heading(c, text=t, command=lambda c=c: self._sort(c))
            self.tree.column(c, width=w, stretch=(c != "ns"))
        sb = ttk.Scrollbar(lf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Return>", lambda e: self.val_entry.focus_set())
        self.tree.bind("<space>", lambda e: self.toggle())

        rf = ttk.LabelFrame(pw, text="Détails", padding=10)
        pw.add(rf, weight=2)
        self.title = ttk.Label(rf, text="Sélectionnez un réglage", font=("Segoe UI", 12, "bold"), wraplength=420)
        self.title.pack(anchor="w")
        self.badge = ttk.Label(rf, text="")
        self.badge.pack(anchor="w")
        ttk.Label(rf, text="Explication", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 0))
        self.expl = ttk.Label(rf, text="", wraplength=420, justify="left")
        self.expl.pack(anchor="w")
        ttk.Label(rf, text="Valeurs possibles", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 0))
        self.vals = ttk.Label(rf, text="", wraplength=420, justify="left")
        self.vals.pack(anchor="w")
        ttk.Label(rf, text="Espace", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 0))
        self.nshelp = ttk.Label(rf, text="", wraplength=420, justify="left")
        self.nshelp.pack(anchor="w")
        ttk.Label(rf, text="Valeur actuelle", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 0))
        self.cur = ttk.Label(rf, text="", wraplength=420)
        self.cur.pack(anchor="w")
        ttk.Label(rf, text="Nouvelle valeur (Entrée = appliquer)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 0))
        self.new = tk.StringVar()
        self.val_entry = ttk.Entry(rf, textvariable=self.new)
        self.val_entry.pack(fill="x")
        self.val_entry.bind("<Return>", lambda e: self.apply())
        row = ttk.Frame(rf)
        row.pack(fill="x", pady=8)
        ttk.Button(row, text="Appliquer", command=self.apply).pack(side="left")
        self.tog_btn = ttk.Button(row, text="Basculer 0/1 (Espace)", command=self.toggle)
        self.tog_btn.pack(side="left", padx=4)
        ttk.Button(row, text="Restaurer l'original", command=self.restore).pack(side="left")
        ttk.Button(row, text="Supprimer", command=self.delete).pack(side="left", padx=4)

        self.bind_all("<Control-f>", lambda e: self._ctrl_f())
        self.bind_all("<F5>", lambda e: self._f5())

    def _active(self) -> bool:
        return self.app.nb.select() == str(self)

    def _ctrl_f(self):
        if self._active():
            self.entry.focus_set()
            self.entry.select_range(0, "end")

    def _f5(self):
        if self._active():
            self.load()

    def _focus_tree(self):
        kids = self.tree.get_children()
        if kids:
            self.tree.focus_set()
            if not self.tree.selection():
                self.tree.selection_set(kids[0])
            self.tree.focus(self.tree.selection()[0])
        return "break"

    # ------------------------------------------------------------- données
    def load(self):
        if not self.app.need_device():
            return
        self.app.log("Lecture de tous les réglages…")

        def job():
            rows = []
            for ns in NSES:
                r = self.app.adb.shell(f"settings list {ns}", timeout=60)
                key = None
                for line in r.out.splitlines():
                    if "=" in line and not line.startswith((" ", "\t")):
                        key, _, val = line.partition("=")
                        rows.append([ns, key, val])
                    elif rows and key is not None and rows[-1][0] == ns:
                        rows[-1][2] += "\n" + line      # valeur multi-lignes
            return [tuple(r) for r in rows]

        def done(rows):
            self.rows = rows
            self.app.log(f"{len(rows)} réglages lus.")
            self._apply_filter()
        self.app.bg(job, done)

    def _debounce(self):
        if self.after_id:
            self.after_cancel(self.after_id)
        self.after_id = self.after(120, self._apply_filter)

    def _apply_filter(self):
        self.after_id = None
        terms = self.q.get().lower().split()
        ns = self.ns.get()
        only = self.only_known.get()
        shown = []
        for n, k, v in self.rows:
            if ns != "all" and n != ns:
                continue
            if only and not explain(n, k, v)[2]:
                continue
            hay = f"{k} {v}".lower() + " " + (explain(n, k, v)[0].lower() if terms else "")
            if all(t in hay for t in terms):
                shown.append((n, k, v))
        self._fill(shown)

    def _fill(self, shown):
        keep = self.sel
        self.tree.delete(*self.tree.get_children())
        for n, k, v in shown[:5000]:
            self.tree.insert("", "end", iid=f"{n}/{k}", values=(n, k, v.replace("\n", " ⏎ ")[:200]))
        self.count.config(text=f"{len(shown)} / {len(self.rows)} réglages")
        if keep and self.tree.exists(f"{keep[0]}/{keep[1]}"):
            self.tree.selection_set(f"{keep[0]}/{keep[1]}")

    def _sort(self, col):
        idx = {"ns": 0, "key": 1, "value": 2}[col]
        self.rows.sort(key=lambda r: r[idx].lower())
        self._apply_filter()

    def _value_of(self, ns, key):
        for n, k, v in self.rows:
            if n == ns and k == key:
                return v
        return ""

    def _on_select(self, _=None):
        s = self.tree.selection()
        if not s:
            return
        ns, key = s[0].split("/", 1)
        self.sel = (ns, key)
        val = self._value_of(ns, key)
        text, vals, known = explain(ns, key, val)
        self.title.config(text=key)
        self.badge.config(text="✔ Documenté" if known else "ℹ Description générique")
        self.expl.config(text=text)
        self.vals.config(text=vals)
        self.nshelp.config(text=f"{ns} — {NS_HELP[ns]}")
        self.cur.config(text=val if val else "(vide)")
        self.new.set(val)

    # ------------------------------------------------------------- écriture
    def _backup(self, ns, key, old):
        try:
            data = json.loads(BACKUP.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data.setdefault(f"{self.app.adb.serial}|{ns}|{key}", old)   # on garde la 1re valeur d'origine
        BACKUP.parent.mkdir(parents=True, exist_ok=True)
        BACKUP.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    def _original(self, ns, key):
        try:
            return json.loads(BACKUP.read_text(encoding="utf-8")).get(f"{self.app.adb.serial}|{ns}|{key}")
        except (OSError, ValueError):
            return None

    def _write(self, ns, key, value):
        def job():
            r = self.app.adb.shell(f"settings put {ns} {sq(key)} {sq(value)}")
            back = self.app.adb.shell(f"settings get {ns} {sq(key)}").out.rstrip("\n")
            return r, back

        def done(res):
            r, back = res
            self.app.log(f"settings put {ns} {key} → {back}  {r.text}")
            self._update_row(ns, key, back)
            self.cur.config(text=back)
        self.app.bg(job, done)

    def _update_row(self, ns, key, val):
        self.rows = [(n, k, val if (n, k) == (ns, key) else v) for n, k, v in self.rows]
        if self.tree.exists(f"{ns}/{key}"):
            self.tree.set(f"{ns}/{key}", "value", val.replace("\n", " ⏎ ")[:200])

    def apply(self):
        if not self.sel or not self.app.need_device():
            return
        ns, key = self.sel
        new = self.new.get()
        old = self._value_of(ns, key)
        if new == old:
            return
        known = explain(ns, key, old)[2]
        if not known and not messagebox.askyesno(
                "Réglage non documenté",
                f"« {key} » n'est pas documenté ici.\nAncienne valeur : {old!r}\nNouvelle valeur : {new!r}\n\n"
                "L'ancienne valeur sera sauvegardée (bouton « Restaurer l'original »). Appliquer ?"):
            return
        self._backup(ns, key, old)
        self._write(ns, key, new)

    def toggle(self):
        if self.sel and self.focus_get() is not self.val_entry:
            cur = self._value_of(*self.sel)
            if cur in ("0", "1"):
                self.new.set("1" if cur == "0" else "0")
                self.apply()
            return "break"

    def restore(self):
        if not self.sel:
            return
        orig = self._original(*self.sel)
        if orig is None:
            messagebox.showinfo("Restaurer", "Aucune valeur d'origine sauvegardée pour ce réglage.")
            return
        self.new.set(orig)
        self._write(*self.sel, orig)

    def delete(self):
        if not self.sel or not self.app.need_device():
            return
        ns, key = self.sel
        if not messagebox.askyesno("Supprimer", f"Supprimer le réglage {ns}/{key} ?\n"
                                   "Android reprendra sa valeur par défaut. L'ancienne valeur est sauvegardée.", icon="warning"):
            return
        self._backup(ns, key, self._value_of(ns, key))
        self.app.sh(f"settings delete {ns} {sq(key)}", done=lambda r: self.load())

    def export(self):
        if not self.rows:
            return
        p = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Texte", "*.txt"), ("JSON", "*.json")])
        if not p:
            return
        if p.endswith(".json"):
            data = [{"ns": n, "key": k, "value": v, "explication": explain(n, k, v)[0]} for n, k, v in self.rows]
            open(p, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=1))
        else:
            open(p, "w", encoding="utf-8").write("\n".join(f"{n}/{k}={v}" for n, k, v in self.rows))
        self.app.log(f"Réglages exportés : {p}")
