# © 2026 Crazydoub — Crazymakers (crazymakers.fr)
"""Interface Tkinter de la boite a outils."""
from __future__ import annotations

import base64
import json
import queue
import re
import shlex
import shutil
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import messaging as msg
from .gui_settings import SettingsTab
from .adb import ADB, ROOT, download_platform_tools, sq
from .tools import ACTIVITY_SHORTCUTS, CATALOG, CATEGORIES, KEYS, OUT, run_action

CONFIG = ROOT / "data" / "config.json"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Android Tools — boîte à outils ADB")
        self.geometry("1180x780")
        self.minsize(980, 640)
        self.cfg = self._load_cfg()
        self.adb = ADB(self.cfg.get("adb_path"))
        self.q: queue.Queue = queue.Queue()
        self.campaign: msg.Campaign | None = None
        self.contacts: list[msg.Contact] = []
        self.logcat_proc = None
        self.devs: list[dict] = []
        st = ttk.Style(self)
        st.theme_use("vista" if "vista" in st.theme_names() else "clam")
        self._build()
        self.after(100, self._pump)
        self.after(300, self.refresh_devices)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ---------------------------------------------------------- utilitaires
    def _load_cfg(self):
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(self.cfg, indent=1), encoding="utf-8")

    def log(self, text: str):
        self.q.put(("log", text))

    def call_ui(self, fn):
        self.q.put(("call", fn))

    def bg(self, fn, done=None):
        def work():
            try:
                res = fn()
            except Exception as e:  # noqa: BLE001
                self.log(f"Erreur : {e}")
                return
            if done:
                self.call_ui(lambda: done(res))
        threading.Thread(target=work, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.console.configure(state="normal")
                    self.console.insert("end", str(val).rstrip() + "\n")
                    self.console.see("end")
                    self.console.configure(state="disabled")
                else:
                    val()
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def need_device(self) -> bool:
        if not self.adb.available:
            messagebox.showwarning("adb", "adb est introuvable. Onglet Appareil → Télécharger adb.")
            return False
        if not self.adb.serial:
            messagebox.showwarning("Appareil", "Aucun appareil sélectionné.")
            return False
        return True

    def sh(self, cmd: str, timeout=60, show=True, done=None):
        if not self.need_device():
            return

        def job():
            r = self.adb.shell(cmd, timeout=timeout)
            if show:
                self.log(f"$ {cmd}\n{r.text}")
            return r
        self.bg(job, done)

    # ------------------------------------------------------------ squelette
    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Appareil :").pack(side="left")
        self.dev_var = tk.StringVar()
        self.dev_cb = ttk.Combobox(top, textvariable=self.dev_var, state="readonly", width=42)
        self.dev_cb.pack(side="left", padx=4)
        self.dev_cb.bind("<<ComboboxSelected>>", lambda e: self._select_device())
        ttk.Button(top, text="Actualiser", command=self.refresh_devices).pack(side="left")
        self.status = ttk.Label(top, text="")
        self.status.pack(side="left", padx=12)
        ttk.Button(top, text="Contraste élevé", command=self.toggle_contrast).pack(side="right")
        ttk.Button(top, text="A+", width=3, command=lambda: self.set_font(+1)).pack(side="right", padx=2)
        ttk.Button(top, text="A−", width=3, command=lambda: self.set_font(-1)).pack(side="right")
        ttk.Label(top, text="Taille :").pack(side="right", padx=4)

        pw = ttk.PanedWindow(self, orient="vertical")
        pw.pack(fill="both", expand=True)
        self.nb = ttk.Notebook(pw)
        pw.add(self.nb, weight=4)
        cf = ttk.Frame(pw)
        pw.add(cf, weight=1)
        self.console = tk.Text(cf, height=8, state="disabled", bg="#101418", fg="#d6e2ee",
                               font=("Consolas", 9), wrap="word")
        sb = ttk.Scrollbar(cf, command=self.console.yview)
        self.console.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.console.pack(fill="both", expand=True)
        ttk.Button(cf, text="Effacer", command=self._clear_console).place(relx=1.0, x=-24, y=2, anchor="ne")

        for name, builder in (("Appareil", self._tab_device), ("Réglages Android", None), ("Actions", self._tab_actions),
                              ("Applications", self._tab_apps), ("Fichiers", self._tab_files),
                              ("Contrôle", self._tab_control), ("Terminal", self._tab_terminal),
                              ("Messages auto", self._tab_messages)):
            if builder is None:
                self.settings_tab = SettingsTab(self.nb, self)
                self.nb.add(self.settings_tab, text=name)
                continue
            f = ttk.Frame(self.nb, padding=8)
            self.nb.add(f, text=name)
            builder(f)
        self.nb.enable_traversal()
        self.apply_font(self.cfg.get("font", 10))
        if self.cfg.get("contrast"):
            self.apply_contrast(True)

    # --------------------------------------------------------- accessibilité
    def apply_font(self, size: int):
        self.font_size = max(8, min(22, size))
        for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(n).configure(size=self.font_size)
        tkfont.nametofont("TkFixedFont").configure(size=self.font_size)
        st = ttk.Style(self)
        st.configure("Treeview", rowheight=int(self.font_size * 2.2))
        st.configure("TNotebook.Tab", padding=(10, 5))
        for w in (self.console, getattr(self, "lc_text", None), getattr(self, "info", None)):
            if w is not None:
                w.configure(font=("Consolas", self.font_size))
        for w in (getattr(self, "app_list", None), getattr(self, "file_list", None)):
            if w is not None:
                w.configure(font=("Consolas", self.font_size))
        self.cfg["font"] = self.font_size
        self._save_cfg()

    def set_font(self, d: int):
        self.apply_font(self.font_size + d)

    def toggle_contrast(self):
        self.apply_contrast(not self.cfg.get("contrast", False))

    def apply_contrast(self, on: bool):
        self.cfg["contrast"] = on
        st = ttk.Style(self)
        if on:
            st.theme_use("clam")
            bg, fg = "#000000", "#ffffff"
            st.configure(".", background=bg, foreground=fg, fieldbackground="#111111", bordercolor=fg)
            st.map(".", foreground=[("disabled", "#aaaaaa")])
            st.configure("Treeview", background=bg, fieldbackground=bg, foreground=fg)
            st.map("Treeview", background=[("selected", "#ffff00")], foreground=[("selected", "#000000")])
            st.configure("TButton", background="#222222", foreground=fg, bordercolor=fg)
            st.map("TButton", background=[("active", "#ffff00")], foreground=[("active", "#000000")])
            st.configure("TNotebook.Tab", background="#222222", foreground=fg)
            st.map("TNotebook.Tab", background=[("selected", "#ffff00")], foreground=[("selected", "#000000")])
            self.configure(bg=bg)
            for w in (self.console, getattr(self, "lc_text", None), getattr(self, "info", None)):
                if w is not None:
                    w.configure(bg=bg, fg="#ffffff")
        else:
            st.theme_use("vista" if "vista" in st.theme_names() else "default")
            st.configure("Treeview", rowheight=int(self.font_size * 2.2))
            for w in (self.console, getattr(self, "lc_text", None)):
                if w is not None:
                    w.configure(bg="#101418", fg="#d6e2ee")
            if getattr(self, "info", None) is not None:
                self.info.configure(bg="white", fg="black")
        self._save_cfg()

    def _clear_console(self):
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    # ------------------------------------------------------------- appareil
    def refresh_devices(self):
        if not self.adb.available:
            self.status.config(text="adb introuvable")
            return

        def job():
            self.adb.run("start-server", global_cmd=True)
            return self.adb.devices()

        def done(devs):
            self.devs = devs
            labels = [f"{d['serial']}  [{d['state']}] {d['model']}" for d in devs]
            self.dev_cb["values"] = labels
            if labels:
                keep = [i for i, d in enumerate(devs) if d["serial"] == self.adb.serial]
                self.dev_cb.current(keep[0] if keep else 0)
                self._select_device()
            else:
                self.adb.serial = None
                self.dev_cb.set("")
                self.status.config(text="Aucun appareil (débogage USB activé ?)")
        self.bg(job, done)

    def _select_device(self):
        i = self.dev_cb.current()
        if i < 0:
            return
        d = self.devs[i]
        self.adb.serial = d["serial"]
        self.status.config(text=("✔ " if d["state"] == "device" else "⚠ ") + d["state"])
        if d["state"] == "device":
            self.show_info()

    def _tab_device(self, f):
        row = ttk.Frame(f)
        row.pack(fill="x")
        ttk.Button(row, text="Télécharger adb (platform-tools Google)", command=self.dl_adb).pack(side="left")
        ttk.Button(row, text="Choisir adb.exe…", command=self.pick_adb).pack(side="left", padx=6)
        self.adb_lbl = ttk.Label(row, text=f"adb : {self.adb.path or 'introuvable'}")
        self.adb_lbl.pack(side="left", padx=8)
        row2 = ttk.LabelFrame(f, text="Connexion sans fil", padding=6)
        row2.pack(fill="x", pady=8)
        self.ip_var = tk.StringVar(value=self.cfg.get("last_ip", "192.168.1.20:5555"))
        ttk.Entry(row2, textvariable=self.ip_var, width=24).pack(side="left")
        ttk.Button(row2, text="Connecter", command=self.wifi_connect).pack(side="left", padx=4)
        ttk.Button(row2, text="Activer tcpip (USB requis)", command=lambda: self._adb_run("tcpip", "5555")).pack(side="left")
        ttk.Button(row2, text="Déconnecter tout", command=lambda: self._adb_run("disconnect", g=True)).pack(side="left", padx=4)
        self.info = tk.Text(f, height=18, font=("Consolas", 10), state="disabled")
        self.info.pack(fill="both", expand=True)
        ttk.Button(f, text="Rafraîchir les infos", command=self.show_info).pack(anchor="w", pady=4)

    def _adb_run(self, *a, g=False):
        self.bg(lambda: self.adb.run(*a, global_cmd=g).text, lambda t: self.log(f"$ adb {' '.join(a)}\n{t}"))

    def dl_adb(self):
        if not messagebox.askyesno("Téléchargement", "Télécharger platform-tools (~12 Mo) depuis dl.google.com\n"
                                   "dans le dossier du programme ?"):
            return

        def done(p):
            self.adb = ADB(p)
            self.adb_lbl.config(text=f"adb : {p}")
            self.refresh_devices()
        self.bg(lambda: download_platform_tools(self.log), done)

    def pick_adb(self):
        p = filedialog.askopenfilename(title="adb.exe", filetypes=[("adb", "adb*"), ("Tous", "*")])
        if p:
            self.cfg["adb_path"] = p
            self._save_cfg()
            self.adb = ADB(p)
            self.adb_lbl.config(text=f"adb : {self.adb.path}")
            self.refresh_devices()

    def wifi_connect(self):
        self.cfg["last_ip"] = self.ip_var.get()
        self._save_cfg()
        self.bg(lambda: self.adb.run("connect", self.ip_var.get(), global_cmd=True).text,
                lambda t: (self.log(t), self.refresh_devices()))

    def show_info(self):
        keys = [("Fabricant", "ro.product.manufacturer"), ("Modèle", "ro.product.model"),
                ("Android", "ro.build.version.release"), ("SDK", "ro.build.version.sdk"),
                ("Build", "ro.build.display.id"), ("Patch sécurité", "ro.build.version.security_patch"),
                ("Architecture", "ro.product.cpu.abi"), ("Série", "ro.serialno"), ("Opérateur", "gsm.operator.alpha")]

        def job():
            d = [f"{n:<16}: {self.adb.getprop(k)}" for n, k in keys]
            bat = self.adb.shell("dumpsys battery | grep -E 'level|status|temperature'").out
            d.append(f"{'Batterie':<16}: " + " ".join(bat.split()))
            d.append(f"{'Écran':<16}: " + self.adb.shell("wm size").out.strip().replace("\n", " | "))
            d.append(f"{'Stockage':<16}: " + self.adb.shell("df -h /data | tail -n1").out.strip())
            return "\n".join(d)

        def done(t):
            self.info.configure(state="normal")
            self.info.delete("1.0", "end")
            self.info.insert("end", t)
            self.info.configure(state="disabled")
        if self.adb.serial:
            self.bg(job, done)

    # -------------------------------------------------------------- actions
    def _tab_actions(self, f):
        self.cur_action = None
        self.param_vars = {}
        self.act_map = {}
        left = ttk.Frame(f)
        left.pack(side="left", fill="y")
        self.act_filter = tk.StringVar()
        e = ttk.Entry(left, textvariable=self.act_filter)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda ev: self._fill_actions())
        self.act_tree = ttk.Treeview(left, show="tree", selectmode="browse", height=22)
        self.act_tree.column("#0", width=330)
        self.act_tree.pack(fill="y", expand=True)
        self.act_tree.bind("<<TreeviewSelect>>", self._act_select)
        self.act_tree.bind("<Double-1>", lambda e: self.run_selected())
        self._fill_actions()
        right = ttk.Frame(f, padding=(12, 0))
        right.pack(side="left", fill="both", expand=True)
        self.act_title = ttk.Label(right, text="Sélectionnez une action", font=("Segoe UI", 12, "bold"))
        self.act_title.pack(anchor="w")
        self.act_desc = ttk.Label(right, text="", wraplength=500)
        self.act_desc.pack(anchor="w", pady=4)
        self.param_frame = ttk.Frame(right)
        self.param_frame.pack(fill="x")
        self.act_btn = ttk.Button(right, text="Exécuter", command=self.run_selected, state="disabled")
        self.act_btn.pack(anchor="w", pady=10)
        ttk.Label(right, text="Raccourcis Réglages Android :").pack(anchor="w", pady=(16, 2))
        g = ttk.Frame(right)
        g.pack(anchor="w")
        for i, (n, a) in enumerate(ACTIVITY_SHORTCUTS):
            ttk.Button(g, text=n, command=lambda a=a: self.sh(f"am start -a {a}", show=False)).grid(
                row=i // 4, column=i % 4, padx=2, pady=2)

    def _fill_actions(self):
        flt = self.act_filter.get().lower()
        self.act_tree.delete(*self.act_tree.get_children())
        self.act_map.clear()
        for cat in CATEGORIES:
            items = [a for a in CATALOG if a.cat == cat and (flt in a.name.lower() or flt in a.desc.lower())]
            if not items:
                continue
            node = self.act_tree.insert("", "end", text=f"{cat} ({len(items)})", open=bool(flt))
            for a in items:
                self.act_map[self.act_tree.insert(node, "end", text=("⚠ " if a.danger else "") + a.name)] = a

    def _act_select(self, _):
        sel = self.act_tree.selection()
        a = self.act_map.get(sel[0]) if sel else None
        if not a:
            return
        self.cur_action = a
        self.act_title.config(text=a.name)
        self.act_desc.config(text=a.desc)
        for w in self.param_frame.winfo_children():
            w.destroy()
        self.param_vars = {}
        for i, p in enumerate(a.params):
            ttk.Label(self.param_frame, text=p.label).grid(row=i, column=0, sticky="w", pady=2)
            v = tk.StringVar(value=p.default)
            self.param_vars[p.name] = v
            if p.kind == "choice":
                ttk.Combobox(self.param_frame, textvariable=v, values=p.choices, state="readonly",
                             width=30).grid(row=i, column=1, padx=6)
            else:
                ttk.Entry(self.param_frame, textvariable=v, width=34).grid(row=i, column=1, padx=6)
        self.act_btn.config(state="normal")

    def run_selected(self):
        a = self.cur_action
        if not a or not self.need_device():
            return
        if a.danger and not messagebox.askyesno(
                "Confirmation", f"« {a.name} » peut être irréversible ou perturbant.\nContinuer ?", icon="warning"):
            return
        vals = {k: v.get() for k, v in self.param_vars.items()}
        self.log(f"▶ {a.name}")
        self.bg(lambda: run_action(self.adb, a, vals), self.log)

    # --------------------------------------------------------- applications
    def _tab_apps(self, f):
        self.all_apps: list[str] = []
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.app_scope = tk.StringVar(value="3")
        for t, v in (("Utilisateur", "3"), ("Système", "s"), ("Tous", "a"), ("Désactivées", "d")):
            ttk.Radiobutton(bar, text=t, variable=self.app_scope, value=v, command=self.load_apps).pack(side="left", padx=3)
        self.app_filter = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.app_filter, width=28)
        e.pack(side="left", padx=8)
        e.bind("<KeyRelease>", lambda ev: self._filter_apps())
        ttk.Button(bar, text="Charger", command=self.load_apps).pack(side="left")
        ttk.Button(bar, text="Installer APK…", command=self.install_apk).pack(side="right")
        self.app_list = tk.Listbox(f, selectmode="extended", font=("Consolas", 10), exportselection=False)
        self.app_list.pack(fill="both", expand=True, pady=6)
        btns = ttk.Frame(f)
        btns.pack(fill="x")
        for t, k in (("Lancer", "launch"), ("Forcer l'arrêt", "force-stop"), ("Vider données", "clear"),
                     ("Désactiver", "disable"), ("Activer", "enable"), ("Désinstaller", "uninstall"),
                     ("Désinstaller (garder données)", "uninstall-keep"), ("Extraire APK", "pull"),
                     ("Infos", "info"), ("Permissions", "perms"), ("Réinstaller (système)", "reinstall")):
            ttk.Button(btns, text=t, command=lambda k=k: self.app_do(k)).pack(side="left", padx=2, pady=2)

    def load_apps(self):
        flag = {"3": "-3", "s": "-s", "a": "", "d": "-d"}[self.app_scope.get()]

        def done(r):
            self.all_apps = sorted(l.split("package:")[-1].strip() for l in r.out.splitlines() if l.startswith("package:"))
            self._filter_apps()
            self.log(f"{len(self.all_apps)} application(s).")
        self.sh(f"pm list packages {flag}", show=False, done=done)

    def _filter_apps(self):
        t = self.app_filter.get().lower()
        self.app_list.delete(0, "end")
        for a in self.all_apps:
            if t in a.lower():
                self.app_list.insert("end", a)

    def install_apk(self):
        if not self.need_device():
            return
        for p in filedialog.askopenfilenames(filetypes=[("APK", "*.apk"), ("Tous", "*")]):
            self.bg(lambda p=p: self.adb.run("install", "-r", "-d", p, timeout=600).text,
                    lambda t, p=p: self.log(f"install {Path(p).name}: {t}"))

    def app_do(self, kind):
        pk = [self.app_list.get(i) for i in self.app_list.curselection()]
        if not pk or not self.need_device():
            return
        if kind in ("uninstall", "uninstall-keep", "clear", "disable") and not messagebox.askyesno(
                "Confirmation", f"{kind} sur {len(pk)} application(s) ?\n\n" + "\n".join(pk[:10]), icon="warning"):
            return
        cmds = {
            "launch": "monkey -p {p} -c android.intent.category.LAUNCHER 1",
            "force-stop": "am force-stop {p}",
            "clear": "pm clear {p}",
            "disable": "pm disable-user --user 0 {p}",
            "enable": "pm enable {p}",
            "uninstall": "pm uninstall --user 0 {p}",
            "uninstall-keep": "pm uninstall -k --user 0 {p}",
            "reinstall": "cmd package install-existing {p}",
            "info": "dumpsys package {p} | grep -E 'versionName|versionCode|firstInstallTime|lastUpdateTime|installerPackageName'",
            "perms": "dumpsys package {p} | grep -E 'permission.*granted='",
        }

        def job():
            out = []
            for p in pk:
                if kind == "pull":
                    path = self.adb.shell(f"pm path {sq(p)}").out.split("package:")[-1].strip().splitlines()
                    OUT.mkdir(parents=True, exist_ok=True)
                    txt = self.adb.run("pull", path[0], str(OUT / f"{p}.apk"), timeout=300).text if path else "APK introuvable"
                else:
                    txt = self.adb.shell(cmds[kind].format(p=sq(p))).text
                out.append(f"{p} [{kind}] {txt}")
            return "\n".join(out)
        self.bg(job, self.log)

    # -------------------------------------------------------------- fichiers
    def _tab_files(self, f):
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.path_var = tk.StringVar(value="/sdcard/")
        e = ttk.Entry(bar, textvariable=self.path_var)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<Return>", lambda ev: self.ls())
        for t, fn in (("Aller", self.ls), ("↑ Parent", self.up), ("Envoyer fichier…", self.push),
                      ("Envoyer dossier…", self.push_dir), ("Télécharger", self.pull),
                      ("Nouveau dossier", self.mkdir), ("Supprimer", self.rm)):
            ttk.Button(bar, text=t, command=fn).pack(side="left", padx=2)
        self.file_list = tk.Listbox(f, selectmode="extended", font=("Consolas", 10), exportselection=False)
        self.file_list.pack(fill="both", expand=True, pady=6)
        self.file_list.bind("<Double-1>", self.open_item)

    def ls(self):
        def done(r):
            self.file_list.delete(0, "end")
            for line in r.out.splitlines():
                if line.strip() and not line.startswith("total"):
                    self.file_list.insert("end", line)
        self.sh(f"ls -la {sq(self.path_var.get())}", show=False, done=done)

    @staticmethod
    def _item_name(line):
        m = re.match(r"^\S+\s+\d+\s+\S+\s+\S+\s+(?:\d+\s+)?\d{4}-\d\d-\d\d \d\d:\d\d (.+)$", line)
        return m.group(1).split(" -> ")[0] if m else None

    def open_item(self, _):
        sel = self.file_list.curselection()
        if not sel:
            return
        line = self.file_list.get(sel[0])
        n = self._item_name(line)
        if not n or line[0] not in "dl":
            return
        if n == "..":
            self.up()
        elif n != ".":
            self.path_var.set(self.path_var.get().rstrip("/") + "/" + n + "/")
            self.ls()

    def up(self):
        self.path_var.set(self.path_var.get().rstrip("/").rsplit("/", 1)[0] + "/")
        self.ls()

    def _selected_remote(self):
        base = self.path_var.get().rstrip("/") + "/"
        names = [self._item_name(self.file_list.get(i)) for i in self.file_list.curselection()]
        return [base + n for n in names if n not in (None, ".", "..")]

    def push(self):
        if not self.need_device():
            return
        for p in filedialog.askopenfilenames():
            self.bg(lambda p=p: self.adb.run("push", p, self.path_var.get(), timeout=3600).text,
                    lambda t: (self.log(t), self.ls()))

    def push_dir(self):
        if not self.need_device():
            return
        d = filedialog.askdirectory()
        if d:
            self.bg(lambda: self.adb.run("push", d, self.path_var.get(), timeout=3600).text,
                    lambda t: (self.log(t), self.ls()))

    def pull(self):
        if not self.need_device():
            return
        items = self._selected_remote()
        dest = filedialog.askdirectory(title="Dossier de destination", initialdir=str(OUT)) if items else None
        for it in items if dest else []:
            self.bg(lambda it=it: self.adb.run("pull", it, dest, timeout=3600).text, self.log)

    def mkdir(self):
        n = simpledialog.askstring("Dossier", "Nom du dossier :")
        if n:
            self.sh(f"mkdir -p {sq(self.path_var.get().rstrip('/') + '/' + n)}", done=lambda r: self.ls())

    def rm(self):
        items = self._selected_remote()
        if items and messagebox.askyesno("Suppression définitive", "Supprimer définitivement ?\n\n" + "\n".join(items[:10]),
                                         icon="warning"):
            self.sh("rm -rf " + " ".join(sq(i) for i in items), done=lambda r: self.ls())

    # -------------------------------------------------------------- contrôle
    def _tab_control(self, f):
        self._img = None
        self._scale = 1
        self._p0 = (0, 0)
        left = ttk.Frame(f)
        left.pack(side="left", fill="y")
        keys = ttk.LabelFrame(left, text="Touches", padding=4)
        keys.pack(fill="x")
        for i, (n, k) in enumerate(KEYS):
            ttk.Button(keys, text=n, width=14, command=lambda k=k: self.key(k)).grid(row=i // 2, column=i % 2, padx=1, pady=1)
        txt = ttk.LabelFrame(left, text="Saisie de texte", padding=4)
        txt.pack(fill="x", pady=6)
        self.text_var = tk.StringVar()
        ttk.Entry(txt, textvariable=self.text_var, width=26).pack(side="left")
        ttk.Button(txt, text="Envoyer", command=self.type_text).pack(side="left", padx=3)
        ttk.Label(left, text="ASCII natif ; accents via ADBKeyboard", font=("Segoe UI", 8)).pack(anchor="w")
        mir = ttk.LabelFrame(left, text="Miroir", padding=4)
        mir.pack(fill="x", pady=6)
        ttk.Button(mir, text="Lancer scrcpy", command=self.scrcpy).pack(side="left")
        self.live = tk.BooleanVar()
        ttk.Checkbutton(mir, text="Aperçu auto (1/s)", variable=self.live, command=self._live_tick).pack(side="left", padx=6)
        right = ttk.Frame(f)
        right.pack(side="left", fill="both", expand=True, padx=10)
        ttk.Button(right, text="Capturer l'écran (clic = toucher, glisser = swipe)", command=self.snap).pack(anchor="w")
        self.screen = tk.Canvas(right, bg="#222", width=360, height=640, highlightthickness=0)
        self.screen.pack(pady=6)
        self.screen.bind("<ButtonPress-1>", lambda e: setattr(self, "_p0", (e.x, e.y)))
        self.screen.bind("<ButtonRelease-1>", self._screen_release)

    def key(self, k):
        if k == "__notif":
            self.sh("cmd statusbar expand-notifications", show=False)
        elif k == "__quick":
            self.sh("cmd statusbar expand-settings", show=False)
        else:
            self.sh(f"input keyevent {k}", show=False)

    def type_text(self):
        t = self.text_var.get()
        if not t:
            return
        if t.isascii():
            self.sh("input text " + sq(t.replace(" ", "%s")), show=False)
        else:
            self.sh("am broadcast -a ADB_INPUT_TEXT --es msg " + sq(t))

    def scrcpy(self):
        exe = shutil.which("scrcpy") or (str(ROOT / "scrcpy" / "scrcpy.exe") if (ROOT / "scrcpy" / "scrcpy.exe").exists() else None)
        if not exe:
            messagebox.showinfo("scrcpy", "scrcpy introuvable. Installez-le (winget install Genymobile.scrcpy).")
            return
        subprocess.Popen([exe] + (["-s", self.adb.serial] if self.adb.serial else []))

    def snap(self):
        if not self.need_device():
            return

        def done(png):
            if not png:
                self.log("Capture impossible.")
                return
            img = tk.PhotoImage(data=base64.b64encode(png))
            f = max(1, round(img.height() / 640))
            self._img = img.subsample(f) if f > 1 else img
            self._scale = f
            self.screen.config(width=self._img.width(), height=self._img.height())
            self.screen.delete("all")
            self.screen.create_image(0, 0, anchor="nw", image=self._img)
        self.bg(self.adb.screencap_png, done)

    def _live_tick(self):
        if self.live.get():
            if self.adb.serial:
                self.snap()
            self.after(1000, self._live_tick)

    def _screen_release(self, e):
        if not self._img or not self.adb.serial:
            return
        s = self._scale
        x0, y0, x1, y1 = (int(v * s) for v in (*self._p0, e.x, e.y))
        if abs(x1 - x0) + abs(y1 - y0) < 12 * s:
            self.sh(f"input tap {x0} {y0}", show=False)
        else:
            self.sh(f"input swipe {x0} {y0} {x1} {y1} 300", show=False)
        self.after(900, self.snap)

    # -------------------------------------------------------------- terminal
    def _tab_terminal(self, f):
        self.hist: list[str] = []
        self.hist_i = 0
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Label(bar, text="adb shell $").pack(side="left")
        self.cmd_var = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.cmd_var, font=("Consolas", 10))
        e.pack(side="left", fill="x", expand=True, padx=4)
        e.bind("<Return>", lambda ev: self.run_cmd())
        e.bind("<Up>", lambda ev: self._hist(-1))
        e.bind("<Down>", lambda ev: self._hist(1))
        ttk.Button(bar, text="Exécuter", command=self.run_cmd).pack(side="left")
        bar2 = ttk.Frame(f)
        bar2.pack(fill="x", pady=6)
        ttk.Label(bar2, text="Commande adb brute :").pack(side="left")
        self.raw_var = tk.StringVar()
        e2 = ttk.Entry(bar2, textvariable=self.raw_var, font=("Consolas", 10))
        e2.pack(side="left", fill="x", expand=True, padx=4)
        e2.bind("<Return>", lambda ev: self.run_raw())
        ttk.Button(bar2, text="Lancer", command=self.run_raw).pack(side="left")
        lc = ttk.LabelFrame(f, text="Logcat en direct (filtre texte)", padding=6)
        lc.pack(fill="both", expand=True, pady=6)
        ctl = ttk.Frame(lc)
        ctl.pack(fill="x")
        self.lc_filter = tk.StringVar()
        ttk.Entry(ctl, textvariable=self.lc_filter, width=30).pack(side="left")
        ttk.Button(ctl, text="Démarrer", command=self.logcat_start).pack(side="left", padx=4)
        ttk.Button(ctl, text="Arrêter", command=self.logcat_stop).pack(side="left")
        self.lc_text = tk.Text(lc, height=12, font=("Consolas", 9), state="disabled", bg="#101418", fg="#c8d3dd")
        self.lc_text.pack(fill="both", expand=True, pady=4)

    def _hist(self, d):
        if self.hist:
            self.hist_i = max(0, min(len(self.hist) - 1, self.hist_i + d))
            self.cmd_var.set(self.hist[self.hist_i])

    def run_cmd(self):
        c = self.cmd_var.get().strip()
        if c:
            self.hist.append(c)
            self.hist_i = len(self.hist)
            self.sh(c, timeout=120)
            self.cmd_var.set("")

    def run_raw(self):
        if not self.need_device():
            return
        a = [x.strip('"') for x in shlex.split(self.raw_var.get(), posix=False)]
        self.bg(lambda: self.adb.run(*a, timeout=300).text, lambda t: self.log(f"$ adb {' '.join(a)}\n{t}"))

    def logcat_start(self):
        if not self.need_device() or self.logcat_proc:
            return
        proc = subprocess.Popen(self.adb._base() + ["logcat", "-v", "time"], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        self.logcat_proc = proc
        flt = self.lc_filter.get().lower()

        def reader():
            for raw in iter(proc.stdout.readline, b""):
                line = raw.decode("utf-8", "replace")
                if flt in line.lower():
                    self.call_ui(lambda l=line: self._lc_add(l))
        threading.Thread(target=reader, daemon=True).start()

    def _lc_add(self, line):
        self.lc_text.configure(state="normal")
        self.lc_text.insert("end", line)
        if int(self.lc_text.index("end-1c").split(".")[0]) > 3000:
            self.lc_text.delete("1.0", "500.0")
        self.lc_text.see("end")
        self.lc_text.configure(state="disabled")

    def logcat_stop(self):
        if self.logcat_proc:
            self.logcat_proc.terminate()
            self.logcat_proc = None

    # -------------------------------------------------------------- messages
    def _tab_messages(self, f):
        note = ("Envoi automatique de messages à vos contacts, depuis VOTRE téléphone. N'écrivez qu'à des personnes "
                "qui s'attendent à vous lire (vœux, informations, rendez-vous…). Les envois en masse non sollicités "
                "peuvent enfreindre la loi et faire bloquer votre numéro ou votre compte.")
        ttk.Label(f, text=note, wraplength=1100, foreground="#8a4b00").pack(anchor="w", pady=(0, 6))
        pane = ttk.Frame(f)
        pane.pack(fill="both", expand=True)
        L = ttk.LabelFrame(pane, text="1. Destinataires", padding=6)
        L.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(L)
        bar.pack(fill="x")
        ttk.Button(bar, text="Lire les contacts du téléphone", command=self.read_contacts).pack(side="left")
        ttk.Button(bar, text="Import CSV", command=self.imp_csv).pack(side="left", padx=3)
        ttk.Button(bar, text="Export CSV", command=self.exp_csv).pack(side="left")
        ttk.Label(bar, text=" Préfixe pays :").pack(side="left")
        self.cc_var = tk.StringVar(value=self.cfg.get("cc", "+33"))
        ttk.Entry(bar, textvariable=self.cc_var, width=5).pack(side="left")
        bar2 = ttk.Frame(L)
        bar2.pack(fill="x", pady=4)
        self.c_filter = tk.StringVar()
        e = ttk.Entry(bar2, textvariable=self.c_filter, width=22)
        e.pack(side="left")
        e.bind("<KeyRelease>", lambda ev: self._fill_contacts())
        ttk.Button(bar2, text="Tout", command=lambda: self.c_tree.selection_set(self.c_tree.get_children())).pack(side="left", padx=3)
        ttk.Button(bar2, text="Aucun", command=lambda: self.c_tree.selection_remove(self.c_tree.get_children())).pack(side="left")
        ttk.Button(bar2, text="Ajouter un numéro…", command=self.add_number).pack(side="left", padx=3)
        ttk.Button(bar2, text="Exclure (opposition)", command=self.add_optout).pack(side="left")
        ttk.Button(bar2, text="Réinclure", command=self.remove_optout).pack(side="left", padx=3)
        self.c_tree = ttk.Treeview(L, columns=("name", "num", "x"), show="headings", selectmode="extended", height=14)
        for c, t, w in (("name", "Nom", 200), ("num", "Numéro", 130), ("x", "", 60)):
            self.c_tree.heading(c, text=t)
            self.c_tree.column(c, width=w)
        self.c_tree.pack(fill="both", expand=True)
        self.c_count = ttk.Label(L, text="0 contact")
        self.c_count.pack(anchor="w")

        R = ttk.LabelFrame(pane, text="2. Message & envoi", padding=6)
        R.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ttk.Label(R, text="Variables : {prenom} {nom} {nom_complet} {date} {heure}").pack(anchor="w")
        self.m_text = tk.Text(R, height=7, wrap="word", font=("Segoe UI", 10))
        self.m_text.pack(fill="x", pady=4)
        self.m_text.insert("1.0", self.cfg.get("template", "Bonjour {prenom}, "))
        row = ttk.Frame(R)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Canal :").pack(side="left")
        chan = self.cfg.get("chan")
        self.chan = tk.StringVar(value=chan if chan in msg.CHANNELS else list(msg.CHANNELS)[0])
        ttk.Combobox(row, textvariable=self.chan, values=list(msg.CHANNELS), state="readonly", width=40).pack(side="left", padx=4)
        row = ttk.Frame(R)
        row.pack(fill="x", pady=2)
        self.dmin = tk.StringVar(value=str(self.cfg.get("dmin", 8)))
        self.dmax = tk.StringVar(value=str(self.cfg.get("dmax", 20)))
        self.cap = tk.StringVar(value=str(self.cfg.get("cap", 100)))
        for lab, var, w in (("Délai min (s)", self.dmin, 4), ("max", self.dmax, 4), ("Plafond/jour", self.cap, 5)):
            ttk.Label(row, text=lab).pack(side="left")
            ttk.Entry(row, textvariable=var, width=w).pack(side="left", padx=(2, 8))
        row = ttk.Frame(R)
        row.pack(fill="x", pady=2)
        self.dry = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Simulation (aucun envoi réel)", variable=self.dry).pack(side="left")
        ttk.Label(row, text="   Programmer à (HH:MM) :").pack(side="left")
        self.sched = tk.StringVar()
        ttk.Entry(row, textvariable=self.sched, width=6).pack(side="left")
        row = ttk.Frame(R)
        row.pack(fill="x", pady=6)
        ttk.Button(row, text="Aperçu", command=self.preview).pack(side="left")
        ttk.Button(row, text="▶ Lancer", command=self.start_campaign).pack(side="left", padx=4)
        ttk.Button(row, text="■ Arrêter", command=self.stop_campaign).pack(side="left")
        self.pbar = ttk.Progressbar(R, maximum=100)
        self.pbar.pack(fill="x", pady=4)
        self.m_state = ttk.Label(R, text=f"Envoyés aujourd'hui : {msg.sent_today()}")
        self.m_state.pack(anchor="w")
        ttk.Label(R, text="Le téléphone doit rester branché, sans verrouillage par code (ou déverrouillé), écran actif.\n"
                          "Journaux d'envoi : dossier logs/.", font=("Segoe UI", 8)).pack(anchor="w", pady=6)

    def _fill_contacts(self):
        t = self.c_filter.get().lower()
        opt = msg.get_optout()
        self.c_tree.delete(*self.c_tree.get_children())
        for c in self.contacts:
            if t in c.name.lower() or t in c.number:
                self.c_tree.insert("", "end", iid=c.number, values=(c.name, c.number, "exclu" if c.number in opt else ""))
        self.c_count.config(text=f"{len(self.contacts)} contact(s)")

    def read_contacts(self):
        if not self.need_device():
            return
        cc = self.cc_var.get()

        def done(res):
            cs, err = res
            self.contacts = cs
            self._fill_contacts()
            self.log(f"{len(cs)} contact(s) lu(s)." + (f"\n{err}" if err else ""))
        self.bg(lambda: msg.load_contacts(self.adb, cc), done)

    def imp_csv(self):
        p = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if p:
            have = {c.number for c in self.contacts}
            self.contacts += [c for c in msg.import_csv(p, self.cc_var.get()) if c.number not in have]
            self._fill_contacts()

    def exp_csv(self):
        p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if p:
            msg.export_csv(p, self.contacts)

    def add_number(self):
        n = simpledialog.askstring("Numéro", "Numéro (ex. 06 12 34 56 78) :")
        if n:
            name = simpledialog.askstring("Nom", "Nom du contact :") or n
            self.contacts.append(msg.Contact(name, msg.normalize(n, self.cc_var.get())))
            self._fill_contacts()

    def add_optout(self):
        sel = set(self.c_tree.selection())
        if sel:
            msg.set_optout(msg.get_optout() | sel)
            self._fill_contacts()

    def remove_optout(self):
        sel = set(self.c_tree.selection())
        if sel:
            msg.set_optout(msg.get_optout() - sel)
            self._fill_contacts()

    def _selected_contacts(self):
        sel = set(self.c_tree.selection())
        return [c for c in self.contacts if c.number in sel]

    def _template(self):
        return self.m_text.get("1.0", "end").strip()

    def preview(self):
        cs = self._selected_contacts()[:5] or self.contacts[:3]
        if not cs:
            messagebox.showinfo("Aperçu", "Aucun contact.")
            return
        messagebox.showinfo("Aperçu", "\n\n".join(f"→ {c.name}\n{msg.render(self._template(), c)}" for c in cs))

    def stop_campaign(self):
        if self.campaign:
            self.campaign.stop()
        self._sched_cancel = True

    def start_campaign(self):
        cs = self._selected_contacts()
        tpl = self._template()
        if not cs or not tpl:
            messagebox.showwarning("Messages", "Sélectionnez des contacts et écrivez un message.")
            return
        if self.campaign and self.campaign.thread and self.campaign.thread.is_alive():
            messagebox.showwarning("Messages", "Une campagne est déjà en cours.")
            return
        try:
            dmin, dmax, cap = float(self.dmin.get()), float(self.dmax.get()), int(self.cap.get())
        except ValueError:
            messagebox.showwarning("Messages", "Délais/plafond invalides.")
            return
        if not self.dry.get():
            if dmin < 3:
                messagebox.showwarning("Messages", "Délai minimum : 3 s.")
                return
            if not self.need_device():
                return
            if not messagebox.askyesno(
                    "Confirmer l'envoi réel",
                    f"{len(cs)} message(s) vont être RÉELLEMENT envoyés depuis ce téléphone via « {self.chan.get()} ».\n\n"
                    f"Exemple pour {cs[0].name} :\n« {msg.render(tpl, cs[0])} »\n\n"
                    "Tous les destinataires s'attendent-ils à ce message ?", icon="warning"):
                return
        self.cfg.update(template=tpl, chan=self.chan.get(), dmin=dmin, dmax=dmax, cap=cap, cc=self.cc_var.get())
        self._save_cfg()
        plan = msg.Plan(cs, tpl, msg.CHANNELS[self.chan.get()], dmin, dmax, cap, self.dry.get())
        self._sched_cancel = False

        def progress(i, n):
            self.call_ui(lambda: (self.pbar.config(value=100 * i / n),
                                  self.m_state.config(text=f"Envoyés aujourd'hui : {msg.sent_today()} — {i}/{n}")))

        def go():
            if self._sched_cancel:
                self.log("Campagne programmée annulée.")
                return
            self.campaign = msg.Campaign(self.adb, plan, self.log, progress, self.cc_var.get())
            self.campaign.start()

        s = self.sched.get().strip()
        if re.fullmatch(r"\d{1,2}:\d\d", s):
            h, m = map(int, s.split(":"))
            now = datetime.now()
            t = now.replace(hour=h % 24, minute=m % 60, second=0, microsecond=0)
            if t <= now:
                t += timedelta(days=1)
            self.log(f"Campagne programmée le {t:%d/%m à %H:%M} (laissez l'application ouverte).")
            self.after(int((t - now).total_seconds() * 1000), go)
        else:
            go()

    def _close(self):
        self.logcat_stop()
        if self.campaign:
            self.campaign.stop()
        self.destroy()


def main():
    App().mainloop()
