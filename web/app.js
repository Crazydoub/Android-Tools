/* © 2026 Crazydoub — Crazymakers (crazymakers.fr) */
"use strict";
const TOKEN = document.querySelector('meta[name=token]').content;
const $ = (s, r = document) => r.querySelector(s);
const main = $('#main');
// replaceChildren ignore null/false (sinon le navigateur écrit « null »)
(() => { const orig = Element.prototype.replaceChildren; Element.prototype.replaceChildren = function (...k) { return orig.apply(this, k.flat().filter((c) => c != null && c !== false)); }; })();

/* ---------- utilitaires ---------- */
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith('aria-') && typeof v === 'boolean') { e.setAttribute(k, String(v)); continue; }
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'checked' || k === 'value' || k === 'disabled' || k === 'selected') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(c));
  return e;
}
const tech = (t) => h('small', { class: 'tech' }, t);
const techBox = (lines) => h('details', { class: 'techbox' }, h('summary', {}, 'Détails techniques'), h('code', {}, [].concat(lines).join('\n')));

async function api(path, body) {
  const opt = { headers: { 'X-Token': TOKEN } };
  if (body !== undefined) { opt.method = 'POST'; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const code = j.error || 'Erreur';
    const e = new Error(code === 'no_device' ? 'Aucun téléphone connecté.' : code === 'adb_missing' ? 'Les outils ADB ne sont pas installés.' : code);
    e.code = code; throw e;
  }
  return j;
}
function toast(msg, err) {
  const t = h('div', { class: 'toast' + (err ? ' err' : '') }, msg);
  $('#toasts').append(t); setTimeout(() => t.remove(), err ? 6500 : 3500);
}
const fail = (e) => toast(e.message || String(e), true);
function ask(title, text, ok = 'Continuer', danger = false) {
  return new Promise((res) => {
    const d = $('#dlg'); d.replaceChildren(
      h('h2', {}, title), h('p', {}, text),
      h('div', { class: 'actions' },
        h('button', { onclick: () => { d.close(); res(false); } }, 'Annuler'),
        h('button', { class: danger ? 'danger' : 'primary', onclick: () => { d.close(); res(true); } }, ok)));
    d.onclose = () => res(false); d.showModal();
  });
}
function askStrong(title, text, word = 'MODIFIER') {
  return new Promise((res) => {
    const i = h('input', { type: 'text', 'aria-label': `Tapez ${word} pour confirmer`, autocomplete: 'off' }); const d = $('#dlg');
    const ok = h('button', { class: 'danger', disabled: true, onclick: () => { d.close(); res(true); } }, 'Je confirme');
    i.addEventListener('input', () => (ok.disabled = i.value.trim().toUpperCase() !== word));
    d.replaceChildren(h('h2', {}, '⚠ ' + title), h('div', { class: 'notice' }, text), h('p', {}, `Pour continuer, tapez ${word} :`), i,
      h('div', { class: 'actions' }, h('button', { onclick: () => { d.close(); res(false); } }, 'Annuler'), ok));
    d.onclose = () => res(false); d.showModal(); i.focus();
  });
}
function prompt2(title, label, def = '') {
  return new Promise((res) => {
    const i = h('input', { type: 'text', value: def }); const d = $('#dlg');
    const go = () => { d.close(); res(i.value); };
    i.addEventListener('keydown', (e) => e.key === 'Enter' && go());
    d.replaceChildren(h('h2', {}, title), h('label', { class: 'f' }, label, i),
      h('div', { class: 'actions' }, h('button', { onclick: () => { d.close(); res(null); } }, 'Annuler'), h('button', { class: 'primary', onclick: go }, 'OK')));
    d.showModal(); i.focus();
  });
}
const fmtBytes = (n) => n >= 1e9 ? (n / 1e9).toFixed(1) + ' Go' : (n / 1e6).toFixed(0) + ' Mo';
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const busy = (btn, fn) => async (...a) => { btn.disabled = true; try { return await fn(...a); } finally { btn.disabled = false; } };

/* Suivi d'une tâche longue dans une boîte de dialogue */
function trackJob(jobId, title, onDone) {
  const d = $('#dlg'); const bar = h('div', { class: 'bar' }, h('i', { style: 'width:3%' }));
  const log = h('pre', { class: 'out', 'aria-label': 'Détails' }); const status = h('p', {}, h('span', { class: 'spin' }), ' En cours…');
  const close = h('button', { class: 'primary', disabled: true, onclick: () => d.close() }, 'Fermer');
  const actions = h('div', { class: 'actions' }, close);
  d.replaceChildren(h('h2', {}, title), status, bar, h('details', { class: 'techbox', open: false }, h('summary', {}, 'Détails techniques'), log), actions);
  d.onclose = null; d.showModal();
  let since = 0;
  const tick = async () => {
    try {
      const r = await api('/api/job', { id: jobId, since });
      since = r.n; if (r.lines.length) log.textContent += r.lines.join('\n') + '\n';
      bar.firstChild.style.width = Math.max(3, (r.progress || 0.03) * 100) + '%';
      if (r.done) {
        status.textContent = r.ok ? 'Terminé ✔' : 'Terminé avec des erreurs';
        bar.firstChild.style.width = '100%'; close.disabled = false; close.focus();
        onDone && onDone(r, actions); return;
      }
    } catch (e) { status.textContent = e.message; close.disabled = false; return; }
    setTimeout(tick, 600);
  };
  tick();
}

/* ---------- état global ---------- */
const st = { devices: [], current: null, adb: true };
async function refreshStatus() {
  try { const s = await api('/api/status'); Object.assign(st, { devices: s.devices, current: s.current, adb: s.adb }); } catch (e) { /* ignore */ }
  const chip = $('#chip'); if (!chip) return;
  const d = st.devices.find((x) => x.serial === st.current);
  chip.replaceChildren(h('span', { class: 'dot ' + (d ? 'ok' : 'bad') }), d ? (d.model || d.serial).replace(/_/g, ' ') + ' connecté' : st.adb ? 'Aucun téléphone' : 'Outils à installer');
}
setInterval(refreshStatus, 6000);

/* ---------- préférences d'accessibilité ---------- */
const prefs = JSON.parse(localStorage.getItem('prefs') || '{}');
function applyPrefs() {
  document.documentElement.style.setProperty('--fs', (prefs.fs || 16) + 'px');
  if (prefs.theme) document.documentElement.dataset.theme = prefs.theme; else delete document.documentElement.dataset.theme;
  if (prefs.contrast) document.documentElement.dataset.contrast = 'high'; else delete document.documentElement.dataset.contrast;
  document.body.classList.toggle('hide-tech', prefs.tech === false);
  localStorage.setItem('prefs', JSON.stringify(prefs));
}

/* ---------- navigation ---------- */
const PAGES = [
  ['home', '🏠', 'Accueil'], ['quick', '🎛️', 'Réglages rapides'], ['apps', '📱', 'Applications'], ['files', '📁', 'Photos et fichiers'],
  ['screen', '🖥️', 'Écran à distance'], ['health', '❤️', 'Santé du téléphone'], ['notifs', '🔔', 'Notifications'], ['comm', '✉️', 'SMS et e-mails'], ['ctc', '👥', 'Répertoire'], ['msgs', '💬', 'Messages automatiques'],
  ['auto', '⏱️', 'Automatisation'], ['audit', '🔐', 'Sécurité et vie privée'], ['root', '🛡️', 'Root et bootloader'], null,
  ['settings', '🔎', 'Tous les réglages'], ['adv', '🧰', 'Outils avancés'], ['connect', '🔌', 'Connexion'],
];
const EXPERT = new Set(['settings', 'adv']);
function buildNav() {
  const nav = $('#nav');
  nav.replaceChildren(h('div', { class: 'brand' }, h('span', { class: 'logo' }, '🤖'), 'Android Tools'),
    ...PAGES.filter((p) => !p || prefs.expert || !EXPERT.has(p[0])).map((p) => p ? h('a', { href: '#' + p[0], 'data-p': p[0] }, h('span', { class: 'ic', 'aria-hidden': 'true' }, p[1]), p[2]) : h('div', { class: 'sep' })),
    h('div', { class: 'a11y', role: 'group', 'aria-label': 'Confort de lecture' },
      h('div', { class: 'row' }, h('b', {}, 'Texte'),
        h('button', { class: 'small', 'aria-label': 'Réduire le texte', onclick: () => { prefs.fs = Math.max(12, (prefs.fs || 16) - 1); applyPrefs(); } }, 'A−'),
        h('button', { class: 'small', 'aria-label': 'Agrandir le texte', onclick: () => { prefs.fs = Math.min(26, (prefs.fs || 16) + 1); applyPrefs(); } }, 'A+')),
      h('div', { class: 'row' }, h('button', { class: 'small', onclick: () => { prefs.theme = prefs.theme === 'dark' ? 'light' : 'dark'; applyPrefs(); } }, '🌓 Clair/Sombre'),
        h('button', { class: 'small', 'aria-pressed': !!prefs.contrast, onclick: (e) => { prefs.contrast = !prefs.contrast; e.target.setAttribute('aria-pressed', prefs.contrast); applyPrefs(); } }, 'Contraste')),
      h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: !!prefs.expert, onchange: (e) => { prefs.expert = e.target.checked; applyPrefs(); buildNav(); route(); } }), 'Mode expert'),
      h('button', { class: 'small', onclick: () => window.openPalette && openPalette() }, '🔍 Recherche (Ctrl+K)'),
      h('button', { class: 'small', onclick: () => window.openAbout && openAbout() }, 'ℹ️ À propos'),
      h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: prefs.tech !== false, onchange: (e) => { prefs.tech = e.target.checked; applyPrefs(); } }), 'Détails techniques')));
}
let cleanup = null, curSub = '';
async function route() {
  let [id, sub] = (location.hash || '#home').slice(1).split('/');
  if (id === 'apk' || id === 'perms') { location.hash = '#apps/' + id; return; }
  curSub = sub || '';
  const page = PAGES.find((p) => p && p[0] === id) || PAGES[0];
  document.querySelectorAll('nav.side a').forEach((a) => a.toggleAttribute('aria-current', a.dataset.p === page[0]) || (a.dataset.p !== page[0] && a.removeAttribute('aria-current')));
  document.querySelectorAll('nav.side a').forEach((a) => a.dataset.p === page[0] ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (cleanup) { cleanup(); cleanup = null; }
  document.title = page[2] + ' — Android Tools';
  const head = h('header', { class: 'top' }, h('h1', {}, page[1] + ' ' + page[2]), h('span', { class: 'chip', id: 'chip' }, '…'));
  const body = h('div', { class: 'fade' });
  main.replaceChildren(head, body); main.focus({ preventScroll: true });
  await refreshStatus();
  const needsDevice = !['connect', 'adv'].includes(page[0]) || false;
  if (needsDevice && !st.current) return body.append(setupGuide());
  const sp = h('div', { class: 'empty', role: 'status' }, h('span', { class: 'spin' }), ' Chargement…'); body.append(sp);
  try { cleanup = (await PAGE[page[0]](body)) || null; } catch (e) { body.append(h('div', { class: 'notice' }, e.message)); }
  sp.remove();
}
window.addEventListener('hashchange', route);

function setupGuide() {
  return h('div', { class: 'stack' },
    h('div', { class: 'card' }, h('div', { class: 'big' }, '🔌'), h('h2', {}, st.adb ? 'Branchons votre téléphone' : 'Une petite installation d\'abord'),
      st.adb ? h('ol', { class: 'steps' },
        h('li', {}, h('div', {}, h('b', {}, 'Activez le mode développeur'), h('p', {}, 'Réglages → À propos du téléphone → touchez 7 fois « Numéro de build ».'))),
        h('li', {}, h('div', {}, h('b', {}, 'Activez le débogage USB'), h('p', {}, 'Réglages → Options pour les développeurs → Débogage USB.'), tech('adb_enabled=1'))),
        h('li', {}, h('div', {}, h('b', {}, 'Branchez le câble USB'), h('p', {}, 'Sur le téléphone, appuyez sur « Toujours autoriser » quand la question s\'affiche.'))))
      : h('div', {}, h('p', {}, 'Pour parler à votre téléphone, il faut les outils officiels de Google (environ 12 Mo).'),
        h('button', { class: 'primary', onclick: () => installAdb() }, 'Installer les outils')),
      h('div', { class: 'row' }, h('button', { class: 'primary', onclick: async () => { await refreshStatus(); route(); } }, 'J\'ai branché, vérifier'),
        h('a', { class: 'btn', href: '#connect' }, 'Connexion sans fil'))));
}
async function installAdb() {
  if (!await ask('Télécharger les outils ?', 'Téléchargement depuis dl.google.com (environ 12 Mo), enregistré dans le dossier du programme.', 'Télécharger')) return;
  const { job } = await api('/api/adb/download', {}); trackJob(job, 'Installation des outils', () => route());
}

/* =================== PAGES =================== */
const PAGE = {};

/* ---- Accueil ---- */
PAGE.home = async (body) => {
  const [s, recipes] = await Promise.all([api('/api/summary'), api('/api/recipes')]);
  const meter = (label, used, total, note) => {
    const p = Math.round(used / total * 100);
    return h('div', { class: 'card' }, h('h3', {}, label), h('div', { class: 'big' }, p + ' %'),
      h('div', { class: 'bar' + (p > 90 ? ' low' : ''), role: 'img', 'aria-label': `${label} ${p} pour cent` }, h('i', { style: `width:${p}%` })), h('p', {}, note));
  };
  const cards = [h('div', { class: 'card' }, h('div', { class: 'big' }, '📱'), h('h3', {}, `${s.brand} ${s.model}`), h('p', {}, `Android ${s.android}` + (s.screen ? ` · écran ${s.screen}` : '')),
    s.patch ? h('span', { class: 'pill' }, 'Sécurité du ' + s.patch) : null)];
  if (s.battery != null) cards.push(h('div', { class: 'card' }, h('h3', {}, s.charging ? '🔌 Batterie (en charge)' : '🔋 Batterie'), h('div', { class: 'big' }, s.battery + ' %'),
    h('div', { class: 'bar' + (s.battery < 20 ? ' low' : ''), role: 'img', 'aria-label': `Batterie ${s.battery} pour cent` }, h('i', { style: `width:${s.battery}%` })), h('p', {}, s.temp ? `Température ${s.temp} °C` : ''), tech('dumpsys battery')));
  if (s.storage_total) cards.push(meter('💾 Stockage', s.storage_used, s.storage_total, `${fmtBytes(s.storage_total - s.storage_used)} libres sur ${fmtBytes(s.storage_total)}`));
  if (s.ram_total) cards.push(meter('🧠 Mémoire en cours d\'utilisation', s.ram_total - s.ram_free, s.ram_total, `${fmtBytes(s.ram_free)} disponibles`));
  const rg = h('div', { class: 'grid' });
  const run = (r, undo, btn) => async () => {
    if (r.id === 'reset' && !await ask('Tout remettre normal ?', r.desc, 'Remettre')) return;
    const { job } = await api('/api/recipe/run', { id: r.id, undo }); trackJob(job, r.title);
  };
  recipes.forEach((r) => rg.append(h('div', { class: 'card' }, h('div', { class: 'big' }, r.icon), h('h3', {}, r.title), h('p', {}, r.desc),
    h('div', { class: 'row' }, h('button', { class: 'primary', onclick: run(r, false) }, r.long ? 'Lancer' : 'Appliquer'),
      r.can_undo ? h('button', { onclick: run(r, true) }, 'Annuler') : null), techBox(r.tech))));
  body.append(h('p', { class: 'lead' }, 'L\'essentiel de votre téléphone en un coup d\'œil, et des actions prêtes à l\'emploi.'),
    h('div', { class: 'grid' }, cards), h('section', { class: 'block', style: 'margin-top:26px' }, h('h2', {}, 'Actions en un clic'), rg));
};

/* ---- Réglages rapides ---- */
const SETTINGS_LINKS = [['Réglages', 'android.settings.SETTINGS'], ['Wi-Fi', 'android.settings.WIFI_SETTINGS'], ['Bluetooth', 'android.settings.BLUETOOTH_SETTINGS'],
  ['Batterie', 'android.settings.BATTERY_SAVER_SETTINGS'], ['Stockage', 'android.settings.INTERNAL_STORAGE_SETTINGS'], ['Affichage', 'android.settings.DISPLAY_SETTINGS'],
  ['Accessibilité', 'android.settings.ACCESSIBILITY_SETTINGS'], ['Applications', 'android.settings.APPLICATION_SETTINGS'], ['À propos', 'android.settings.DEVICE_INFO_SETTINGS']];
PAGE.quick = async (body) => {
  const [c, power] = await Promise.all([api('/api/controls'), api('/api/power')]);
  const sw = h('div', { class: 'card' }, h('h2', {}, 'Interrupteurs'));
  c.toggles.forEach((t) => {
    const i = h('input', { type: 'checkbox', role: 'switch', id: 'sw-' + t.id, checked: t.on, onchange: async () => {
      try { const r = await api('/api/toggle', { id: t.id, on: i.checked }); i.checked = r.on; } catch (e) { i.checked = !i.checked; fail(e); } } });
    sw.append(h('div', { class: 'switch' }, h('label', { class: 't', for: 'sw-' + t.id }, h('span', { class: 'ic', 'aria-hidden': 'true' }, t.icon), h('span', {}, t.title, tech(t.tech))), i));
  });
  const sl = h('div', { class: 'card' }, h('h2', {}, 'Réglages fins'));
  c.sliders.forEach((s) => {
    const out = h('output', {}, s.value); const r = h('input', { type: 'range', id: 'sl-' + s.id, min: s.min, max: s.max, value: s.value,
      oninput: () => (out.textContent = r.value), onchange: () => api('/api/slider', { id: s.id, value: +r.value }).catch(fail) });
    sl.append(h('div', { class: 'stack', style: 'padding:10px 0' }, h('div', { class: 'row spread' }, h('label', { for: 'sl-' + s.id }, h('b', {}, s.icon + ' ' + s.title), tech(s.tech)), out), r));
  });
  c.choices.forEach((x) => {
    const sel = h('select', { id: 'ch-' + x.id, onchange: () => api('/api/choice', { id: x.id, value: sel.value }).then(() => toast('Réglé ✔')).catch(fail) },
      !x.value ? h('option', { value: '' }, `Personnalisé (${x.raw})`) : null, x.options.map(([v, l]) => h('option', { value: v, selected: v === x.value }, l)));
    sl.append(h('label', { class: 'f', style: 'padding:10px 0' }, `${x.icon} ${x.title}`, tech(x.tech), sel));
  });
  const pw = h('div', { class: 'card' }, h('h2', {}, 'Alimentation'), h('div', { class: 'row' }, power.map((p) => h('button', { class: p.danger ? 'danger' : '', onclick: async () => {
    if ((p.danger || p.id === 'reboot') && !await ask(p.title + ' ?', 'Le téléphone va être interrompu.', 'Confirmer', p.danger)) return;
    api('/api/power', { id: p.id }).then(() => toast(p.title + ' ✔')).catch(fail); } }, p.icon + ' ' + p.title))));
  const sets = h('div', { class: 'card' }, h('h2', {}, 'Ouvrir un écran du téléphone'), h('div', { class: 'row' }, SETTINGS_LINKS.map(([l, a]) =>
    h('button', { class: 'small', onclick: () => api('/api/open_settings', { action: a }).then(() => toast('Ouvert sur le téléphone')).catch(fail) }, l))));
  body.append(h('div', { class: 'two' }, sw, h('div', { class: 'stack' }, sl, pw, sets)));
};

/* ---- Applications ---- */
/* Onglets par lettre (applications, répertoire) */
const letterOf = (n) => { const c = (n || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim()[0] || '#'; return /[A-Za-z]/.test(c) ? c.toUpperCase() : '#'; };
function letterBar(names, cur, pick) {
  const cnt = {}; names.forEach((n) => { const l = letterOf(n); cnt[l] = (cnt[l] || 0) + 1; });
  const mk = (k, label, n) => h('button', { class: 'small', 'aria-pressed': cur === k, disabled: !n && k !== '', 'aria-label': (label === 'Tous' ? 'Toutes les lettres' : 'Lettre ' + label) + (n ? ` (${n})` : ''), title: n ? n + ' élément(s)' : 'Aucun', onclick: () => pick(k) }, label);
  return h('div', { class: 'letters', role: 'group', 'aria-label': 'Filtrer par lettre' }, mk('', 'Tous', names.length), ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ#'.split('').map((l) => mk(l, l, cnt[l] || 0)));
}
const APPS_LIST = async (body) => {
  let scope = 'mine', items = [], open = null, letter = '';
  const list = h('div', { class: 'list card', style: 'padding:6px' }), q = h('input', { type: 'search', placeholder: 'Rechercher une application…', 'aria-label': 'Rechercher une application' });
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Type d\'applications' }); let lbar = h('div', {});
  const SC = [['mine', 'Mes applications'], ['system', 'Système'], ['paused', 'En pause']];
  const draw = () => {
    seg.replaceChildren(...SC.map(([k, l]) => h('button', { 'aria-pressed': k === scope, onclick: () => { scope = k; load(); } }, l)));
    const t = q.value.toLowerCase(); const f0 = items.filter((a) => a.name.toLowerCase().includes(t) || a.pkg.includes(t)); const f = f0.filter((a) => !letter || letterOf(a.name) === letter);
    if (letter && !f.length) letter = '';
    lbar.replaceWith(lbar = letterBar(f0.map((a) => a.name), letter, (k) => { letter = k; draw(); }));
    list.replaceChildren(...(f.length ? f.map(row) : [h('div', { class: 'empty' }, h('div', { class: 'big' }, '🗂️'), 'Aucune application.')]));
  };
  const act = (a, kind, label, danger, msg) => h('button', { class: 'small ' + (danger ? 'danger' : ''), onclick: async () => {
    if (msg && !await ask(label + ' ?', msg, label, danger)) return;
    try { const r = await api('/api/app/do', { pkg: a.pkg, kind }); toast(kind === 'info' ? r.text : (r.ok === false ? r.text : label + ' ✔'), r.ok === false); if (['uninstall', 'pause', 'resume', 'restore'].includes(kind)) load(); } catch (e) { fail(e); } } }, label);
  const row = (a) => {
    const exp = open === a.pkg;
    return h('div', { class: 'item' + (exp ? ' sel' : ''), style: exp ? 'flex-wrap:wrap' : '' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, a.name[0].toUpperCase()),
      h('div', { class: 'grow' }, h('div', { class: 'name' }, a.name), tech(a.pkg)),
      h('button', { class: 'small', 'aria-expanded': exp, onclick: () => { open = exp ? null : a.pkg; draw(); } }, exp ? 'Fermer le menu' : 'Actions'),
      exp ? h('div', { class: 'row', style: 'width:100%;padding:6px 0 4px 52px' },
        act(a, 'open', 'Ouvrir'), act(a, 'stop', 'Forcer l\'arrêt'),
        scope === 'paused' ? act(a, 'resume', 'Réactiver') : act(a, 'pause', 'Mettre en pause', false, 'L\'application disparaît et ne tourne plus. Vous pourrez la réactiver.'),
        act(a, 'reset', 'Remettre à zéro', true, 'Efface toutes les données de l\'application (comptes, réglages, fichiers internes).'),
        act(a, 'backup', 'Copier l\'APK sur le PC'), act(a, 'info', 'Informations'),
        scope === 'system' ? act(a, 'restore', 'Réinstaller') : null,
        act(a, 'uninstall', 'Désinstaller', true, scope === 'system' ? 'Application système : elle sera retirée pour votre profil (réinstallable). Faites attention.' : 'L\'application sera retirée du téléphone.')) : null);
  };
  const load = async () => { list.replaceChildren(h('div', { class: 'empty' }, h('span', { class: 'spin' }))); items = await api('/api/apps', { scope }); draw(); };
  q.addEventListener('input', debounce(draw, 100));
  const file = h('input', { type: 'file', accept: '.apk', hidden: true, onchange: async () => { for (const f of file.files) await upload(f, '/sdcard/Download/'); } });
  body.append(h('p', { class: 'lead' }, 'Retrouvez vos applications par leur nom. Les identifiants techniques sont affichés en petit dessous.'),
    h('div', { class: 'row sticky' }, seg, h('div', { style: 'flex:1;min-width:200px' }, q), h('button', { onclick: () => file.click() }, '➕ Installer un APK'), file), lbar, list);
  dropZone(list, (f) => f.name.endsWith('.apk') && upload(f, '/sdcard/Download/'));
  load();
};
async function upload(f, dir) {
  toast(`Envoi de ${f.name}…`);
  const r = await fetch(`/api/upload?name=${encodeURIComponent(f.name)}&dir=${encodeURIComponent(dir)}`, { method: 'POST', headers: { 'X-Token': TOKEN }, body: f });
  const j = await r.json(); toast(j.ok ? `${f.name} ✔` : (j.error || j.text), !j.ok);
}
function dropZone(el, fn) {
  el.addEventListener('dragover', (e) => { e.preventDefault(); el.classList.add('over'); });
  el.addEventListener('dragleave', () => el.classList.remove('over'));
  el.addEventListener('drop', async (e) => { e.preventDefault(); el.classList.remove('over'); for (const f of e.dataTransfer.files) await fn(f); });
}

/* ---- Installer / désinstaller (APK) ---- */
const APPS_APK = async (body) => {
  const opts = { r: true, d: false, t: false, g: false }; const queue = h('div', { class: 'list' }), mine = h('div', { class: 'list card', style: 'padding:6px;max-height:460px;overflow:auto' });
  const q = h('input', { type: 'search', placeholder: 'Rechercher parmi mes applications…', 'aria-label': 'Rechercher une application' }); let items = [], keep = false;
  const install = async (f) => {
    const row = h('div', { class: 'item' }, h('span', { class: 'spin' }), h('div', { class: 'grow' }, f.name, tech(fmtBytes(f.size))), h('span', { class: 'pill' }, 'En cours…')); queue.prepend(row);
    const o = Object.keys(opts).filter((k) => opts[k]).join(',');
    try { const r = await fetch(`/api/upload?name=${encodeURIComponent(f.name)}&dir=/sdcard/Download/&opts=${o}`, { method: 'POST', headers: { 'X-Token': TOKEN }, body: f }); const j = await r.json();
      const ok = j.ok && /Success/i.test(j.text || ''); row.replaceChildren(h('span', {}, ok ? '✅' : '❌'), h('div', { class: 'grow' }, f.name, tech((j.text || j.error || '').trim().slice(0, 200))), h('span', { class: 'pill ' + (ok ? 'ok' : 'warn') }, ok ? 'Installé' : 'Échec'));
      if (ok) loadMine(); } catch (e) { row.replaceChildren('❌ ' + f.name + ' : ' + e.message); }
  };
  const pick = h('input', { type: 'file', accept: '.apk', multiple: true, hidden: true, onchange: async () => { for (const f of pick.files) await install(f); pick.value = ''; } });
  const drop = h('div', { class: 'drop', tabindex: '0', role: 'button', 'aria-label': 'Choisir des fichiers APK', onclick: () => pick.click(), onkeydown: (e) => (e.key === 'Enter' || e.key === ' ') && pick.click() },
    h('div', { class: 'big' }, '📦'), h('b', {}, 'Glissez vos fichiers .apk ici'), h('div', {}, 'ou cliquez pour les choisir (plusieurs possibles)'), pick);
  dropZone(drop, (f) => f.name.toLowerCase().endsWith('.apk') ? install(f) : toast(f.name + ' : seuls les .apk sont acceptés', true));
  const OPT = [['r', 'Mettre à jour si déjà installée', '-r'], ['d', 'Autoriser le retour à une version plus ancienne', '-d'], ['t', 'Accepter les APK de test', '-t'], ['g', 'Accorder toutes les permissions', '-g']];
  const draw = () => { const t = q.value.toLowerCase(); const f = items.filter((a) => a.name.toLowerCase().includes(t) || a.pkg.includes(t));
    mine.replaceChildren(...(f.length ? f.map((a) => h('div', { class: 'item' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, a.name[0].toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'name' }, a.name), tech(a.pkg)),
      h('button', { class: 'small', onclick: async () => { const r = await api('/api/app/do', { pkg: a.pkg, kind: 'backup' }); toast('Copie enregistrée'); } }, 'Extraire l\'APK'),
      h('button', { class: 'small danger', onclick: async () => { if (!await ask('Désinstaller ' + a.name + ' ?', keep ? 'L\'application sera retirée mais ses données seront conservées.' : 'L\'application et ses données seront supprimées.', 'Désinstaller', true)) return;
        const r = await api('/api/app/do', { pkg: a.pkg, kind: keep ? 'uninstall_keep' : 'uninstall' }); toast(r.ok === false ? r.text : a.name + ' désinstallée', r.ok === false); loadMine(); } }, 'Désinstaller'))) : [h('div', { class: 'empty' }, 'Aucune application.')])); };
  const loadMine = async () => { items = await api('/api/apps', { scope: 'mine' }); draw(); };
  q.addEventListener('input', debounce(draw, 100));
  body.append(h('p', { class: 'lead' }, 'Installez des applications depuis votre PC et retirez celles dont vous ne voulez plus.'),
    h('div', { class: 'two' }, h('div', { class: 'stack' }, h('div', { class: 'card' }, h('h2', {}, '⬇️ Installer'), drop,
      h('div', { class: 'stack', style: 'margin-top:12px' }, OPT.map(([k, l, f]) => h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: opts[k], disabled: k === 'r', onchange: (e) => (opts[k] = e.target.checked) }), h('span', {}, l, tech('adb install ' + f))))),
      h('div', { class: 'notice', style: 'margin-top:12px' }, 'N\'installez que des APK de sources fiables : une application piégée peut voler vos données.')), queue),
      h('div', { class: 'card' }, h('h2', {}, '🗑️ Désinstaller et sauvegarder'), h('div', { class: 'row', style: 'margin:8px 0' }, h('div', { style: 'flex:1;min-width:180px' }, q),
        h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: (e) => (keep = e.target.checked) }), 'Garder les données')),
      h('button', { style: 'margin-bottom:10px', onclick: async () => { const { job } = await api('/api/apk/backup_all', {}); trackJob(job, 'Sauvegarde de toutes mes applications', (r, a) => { if (r.result) a.prepend(h('button', { onclick: () => api('/api/open_folder', { path: r.result }) }, '📂 Ouvrir le dossier')); }); } }, '💾 Sauvegarder tous mes APK sur le PC'), mine)));
  loadMine();
};

/* ---- Permissions ---- */
const APPS_PERMS = async (body) => {
  let items = [], cur = null; const q = h('input', { type: 'search', placeholder: 'Choisir une application…', 'aria-label': 'Rechercher une application' });
  const list = h('div', { class: 'list card', style: 'padding:6px;max-height:68vh;overflow:auto' }), detail = h('div', { class: 'card', 'aria-live': 'polite' }, h('p', {}, 'Choisissez une application à gauche.'));
  const draw = () => { const t = q.value.toLowerCase(); list.replaceChildren(...items.filter((a) => a.name.toLowerCase().includes(t) || a.pkg.includes(t)).slice(0, 300).map((a) => h('button', { class: 'item' + (cur === a.pkg ? ' sel' : ''), style: 'width:100%;text-align:left;border:0;border-radius:10px',
    onclick: () => show(a) }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, a.name[0].toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'name' }, a.name), tech(a.pkg))))); };
  const show = async (a) => { cur = a.pkg; draw(); detail.replaceChildren(h('span', { class: 'spin' }));
    const r = await api('/api/perms', { pkg: a.pkg });
    detail.replaceChildren(h('h2', {}, r.name), tech(r.pkg), h('p', {}, r.items.length ? 'Ce que cette application a le droit de faire :' : 'Aucune autorisation à gérer pour cette application.'),
      ...r.items.map((p) => { const i = h('input', { type: 'checkbox', role: 'switch', id: 'p-' + p.short, checked: p.granted, onchange: async () => { try { const x = await api('/api/perm/set', { pkg: r.pkg, perm: p.perm, grant: i.checked }); if (!x.ok) { i.checked = !i.checked; toast(x.text || 'Refusé par Android', true); } } catch (e) { i.checked = !i.checked; fail(e); } } });
        return h('div', { class: 'switch' }, h('label', { for: 'p-' + p.short }, h('b', {}, p.label), tech(p.perm)), i); })); };
  q.addEventListener('input', debounce(draw, 100));
  body.append(h('p', { class: 'lead' }, 'Voyez et changez ce que chaque application peut utiliser : caméra, micro, position, contacts, photos…'), h('div', { class: 'row sticky' }, h('div', { style: 'flex:1' }, q)),
    h('div', { class: 'two' }, list, detail));
  items = await api('/api/apps', { scope: 'mine' }); draw();
};

/* ---- Applications : page unique à trois onglets ---- */
PAGE.apps = async (body) => {
  const TABS = [['', 'Mes applications', APPS_LIST], ['apk', 'Installer un APK', APPS_APK], ['perms', 'Permissions', APPS_PERMS]];
  const t = TABS.find((x) => x[0] === curSub) || TABS[0];
  const inner = h('div', {});
  body.append(h('div', { class: 'seg', role: 'tablist', 'aria-label': 'Sections applications', style: 'margin-bottom:16px' },
    TABS.map(([k, l]) => h('button', { role: 'tab', 'aria-selected': k === t[0], 'aria-pressed': k === t[0], onclick: () => { location.hash = '#apps' + (k ? '/' + k : ''); } }, l))), inner);
  return t[2](inner);
};

/* ---- Photos et fichiers ---- */
PAGE.files = async (body) => {
  const spots = await api('/api/files/spots'); let path = '/sdcard/', items = [], sel = new Set();
  const crumbs = h('div', { class: 'row' }), list = h('div', { class: 'list card', style: 'padding:6px' });
  const folderFinish = (r, actions) => { if (r.result) actions.prepend(h('button', { onclick: () => api('/api/open_folder', { path: r.result }) }, '📂 Ouvrir le dossier')); };
  const go = async (p) => {
    try { const r = await api('/api/files/list', { path: p }); path = r.path; items = r.items; sel.clear(); draw(); } catch (e) { fail(e); }
  };
  const draw = () => {
    const parts = path.split('/').filter(Boolean); crumbs.replaceChildren(...parts.map((p, i) => h('button', { class: 'small', onclick: () => go('/' + parts.slice(0, i + 1).join('/') + '/') }, i === 0 && p === 'sdcard' ? '📱 Téléphone' : p)));
    list.replaceChildren(...(items.length ? items.map((it) => {
      const full = path + it.name + (it.dir ? '/' : '');
      return h('div', { class: 'item' + (sel.has(full) ? ' sel' : '') }, h('input', { type: 'checkbox', 'aria-label': 'Sélectionner ' + it.name, checked: sel.has(full), onchange: (e) => { e.target.checked ? sel.add(full) : sel.delete(full); draw(); } }),
        h('span', { 'aria-hidden': 'true' }, it.dir ? '📁' : '📄'), h('div', { class: 'grow' }, it.dir ? h('button', { class: 'small', style: 'border:0;padding:0;background:none;font-size:1rem', onclick: () => go(full) }, it.name) : it.name));
    }) : [h('div', { class: 'empty' }, 'Dossier vide.')]));
    $('#fcount').textContent = sel.size ? `${sel.size} sélectionné(s)` : '';
  };
  const bk = h('div', { class: 'card' }, h('div', { class: 'big' }, '🛟'), h('h2', {}, 'Sauvegarder mes photos sur le PC'), h('p', {}, 'Copie les dossiers Photos/Vidéos et Images du téléphone vers Documents\\AndroidTools. Les originaux ne sont pas touchés.'),
    h('button', { class: 'primary', onclick: async () => { const { job } = await api('/api/backup', {}); trackJob(job, 'Sauvegarde des photos', folderFinish); } }, 'Lancer la sauvegarde'), techBox('adb pull /sdcard/DCIM/ /sdcard/Pictures/'));
  const up = h('input', { type: 'file', multiple: true, hidden: true, onchange: async () => { for (const f of up.files) await upload(f, path); go(path); } });
  const drop = h('div', { class: 'drop' }, 'Glissez des fichiers ici pour les envoyer dans le dossier affiché, ou ', h('button', { class: 'small', onclick: () => up.click() }, 'choisir des fichiers'), up);
  dropZone(drop, async (f) => { await upload(f, path); go(path); });
  body.append(h('div', { class: 'grid' }, bk, ...spots.map((s) => h('button', { class: 'card', style: 'text-align:left', onclick: () => go(s.path) }, h('div', { class: 'big' }, s.icon), h('b', {}, s.title), tech(s.path)))),
    h('section', { class: 'block', style: 'margin-top:26px' }, h('h2', {}, 'Explorer'), crumbs,
      h('div', { class: 'row sticky' }, h('button', { onclick: async () => { if (!sel.size) return toast('Cochez d\'abord des éléments.', true); const { job } = await api('/api/files/download', { paths: [...sel] }); trackJob(job, 'Copie vers le PC', folderFinish); } }, '⬇️ Copier vers le PC'),
        h('button', { onclick: async () => { const n = await prompt2('Nouveau dossier', 'Nom'); if (n) { await api('/api/files/mkdir', { path: path + n }).catch(fail); go(path); } } }, '➕ Nouveau dossier'),
        h('button', { class: 'danger', onclick: async () => { if (!sel.size) return toast('Cochez d\'abord des éléments.', true); if (await ask('Supprimer définitivement ?', [...sel].join('\n'), 'Supprimer', true)) { await api('/api/files/delete', { paths: [...sel] }).catch(fail); go(path); } } }, '🗑️ Supprimer'),
        h('span', { id: 'fcount', class: 'pill' })), list, h('div', { style: 'margin-top:14px' }, drop)));
  go(path);
};

/* ---- Écran à distance ---- */
PAGE.screen = async (body) => {
  const btns = await api('/api/buttons'); let auto = true, alive = true, p0 = null, busyImg = false;
  const img = h('img', { class: 'phone', alt: 'Écran du téléphone. Cliquez pour toucher, glissez pour faire défiler.', draggable: 'false' });
  const refresh = () => { if (busyImg) return; busyImg = true; const n = new Image(); n.onload = () => { img.src = n.src; busyImg = false; checkBlack(n); }; n.onerror = () => { busyImg = false; }; n.src = `/api/screen.png?k=${TOKEN}&t=${Date.now()}`; };
  const hint = h('div', { class: 'notice', hidden: true, role: 'status' }, 'L\'écran semble noir : le téléphone est éteint, verrouillé, ou l\'application affichée interdit les captures (banque, vidéo protégée). ',
    h('button', { class: 'small', onclick: () => api('/api/wake', {}).then(() => { toast('Écran réveillé'); setTimeout(refresh, 800); }).catch(fail) }, '☀️ Réveiller l\'écran'));
  const checkBlack = (im) => { try { const c = document.createElement('canvas'); c.width = c.height = 24; const x = c.getContext('2d'); x.drawImage(im, 0, 0, 24, 24); const d = x.getImageData(0, 0, 24, 24).data; let sum = 0; for (let i = 0; i < d.length; i += 4) sum += d[i] + d[i + 1] + d[i + 2]; hint.hidden = sum / (d.length / 4 * 3) > 4; } catch (e) { /* ignore */ } };
  const rel = (e) => { const r = img.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
  img.addEventListener('pointerdown', (e) => { p0 = rel(e); img.setPointerCapture(e.pointerId); });
  img.addEventListener('pointerup', async (e) => { if (!p0) return; const p1 = rel(e); const far = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 0.02;
    await api('/api/tap', far ? { x: p0[0], y: p0[1], x2: p1[0], y2: p1[1] } : { x: p0[0], y: p0[1] }).catch(fail); p0 = null; setTimeout(refresh, 500); });
  const mirror = h('div', { class: 'card' });
  const drawMirror = async () => {
    const m = await api('/api/scrcpy/status');
    mirror.replaceChildren(h('h2', {}, '⚡ Miroir fluide'), h('p', {}, 'Affichage en temps réel, avec souris et clavier, dans une fenêtre dédiée (outil gratuit scrcpy).'),
      m.found ? h('div', { class: 'row' }, h('button', { class: 'primary', onclick: () => api('/api/scrcpy/launch', {}).then(() => toast('Fenêtre ouverte')).catch(fail) }, '▶ Lancer le miroir fluide'),
        h('button', { onclick: () => api('/api/scrcpy/launch', { stay_awake: true }).then(() => toast('Fenêtre ouverte')).catch(fail) }, 'Garder l\'écran allumé'))
      : h('div', { class: 'stack' }, h('button', { class: 'primary', onclick: async () => {
          if (!await ask('Installer le miroir fluide ?', 'Cela télécharge et installe scrcpy (gratuit, open source) depuis Internet via Windows (winget). Environ 30 Mo.', 'Installer')) return;
          try { const { job } = await api('/api/scrcpy/install', {}); trackJob(job, 'Installation du miroir fluide', () => drawMirror()); } catch (e) { fail(e); } } }, '⬇️ Installer le miroir fluide'),
        h('p', {}, 'Non installé pour l\'instant. L\'installation est faite pour vous, avec votre accord.')),
      techBox(m.found ? m.found : 'winget install Genymobile.scrcpy'));
  };
  drawMirror().catch(fail);
  const txt = h('input', { type: 'text', placeholder: 'Taper du texte sur le téléphone…', 'aria-label': 'Texte à saisir' });
  const send = async () => { if (!txt.value) return; try { const r = await api('/api/text', { text: txt.value }); if (r.text) toast(r.text, !r.ok); txt.value = ''; } catch (e) { fail(e); } };
  txt.addEventListener('keydown', (e) => e.key === 'Enter' && send());
  api('/api/wake', {}).catch(() => {});
  body.append(h('p', { class: 'lead' }, 'Voyez et pilotez votre téléphone depuis le PC : cliquez pour toucher, glissez pour faire défiler.'), hint,
    h('div', { class: 'two' }, h('div', { class: 'card' }, img, h('div', { class: 'row', style: 'justify-content:center;margin-top:12px' }, h('button', { onclick: refresh }, '🔄 Actualiser'),
      h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => (auto = e.target.checked) }), 'Actualisation automatique'))),
      h('div', { class: 'stack' }, h('div', { class: 'card' }, h('h2', {}, 'Boutons du téléphone'), h('div', { class: 'row' }, btns.map((b) => h('button', { 'aria-label': b.title, title: b.title,
        onclick: () => api('/api/key', { key: b.key }).then(() => setTimeout(refresh, 500)).catch(fail) }, b.icon + ' ' + b.title)))),
        h('div', { class: 'card' }, h('h2', {}, 'Saisie de texte'), h('div', { class: 'row' }, h('div', { style: 'flex:1' }, txt), h('button', { class: 'primary', onclick: send }, 'Envoyer')),
          h('p', {}, 'Les accents nécessitent le clavier gratuit ADBKeyboard sur le téléphone.'), tech('input text / ADB_INPUT_TEXT')),
        mirror)));
  refresh(); const iv = setInterval(() => auto && alive && !document.hidden && refresh(), 1500);
  return () => { alive = false; clearInterval(iv); };
};

/* ---- Messages automatiques ---- */
PAGE.msgs = async (body) => {
  const info = await api('/api/messages/info'); let contacts = [], sel = new Set(), cc = '+33';
  const list = h('div', { class: 'list', style: 'max-height:420px;overflow:auto' }), q = h('input', { type: 'search', placeholder: 'Rechercher un contact…', 'aria-label': 'Rechercher un contact' });
  const cnt = h('span', { class: 'pill' }), tpl = h('textarea', { 'aria-label': 'Votre message', placeholder: 'Bonjour {prenom}, …' });
  tpl.value = localStorage.getItem('tpl') || 'Bonjour {prenom}, ';
  const draw = () => {
    const t = q.value.toLowerCase(); const f = contacts.filter((c) => c.name.toLowerCase().includes(t) || c.number.includes(t));
    list.replaceChildren(...(f.length ? f.slice(0, 500).map((c) => h('label', { class: 'item' + (sel.has(c.number) ? ' sel' : ''), style: 'cursor:pointer' },
      h('input', { type: 'checkbox', checked: sel.has(c.number), disabled: c.optout, onchange: (e) => { e.target.checked ? sel.add(c.number) : sel.delete(c.number); draw(); } }),
      h('div', { class: 'avatar', 'aria-hidden': 'true' }, (c.name[0] || '#').toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'name' }, c.name), tech(c.number)),
      c.optout ? h('span', { class: 'pill warn' }, 'Ne plus contacter') : null))
      : [h('div', { class: 'empty' }, h('div', { class: 'big' }, '👥'), 'Aucun contact. Lisez ceux du téléphone ou importez un fichier CSV.')]));
    cnt.textContent = `${sel.size} choisi(s) sur ${contacts.length}`;
  };
  const loadC = async () => { contacts = await api('/api/contacts'); draw(); };
  const readPhone = async (b) => { const r = await api('/api/contacts/load', { cc }); if (r.error) toast(r.error, true); await loadC(); };
  q.addEventListener('input', debounce(draw, 100));
  const csv = h('input', { type: 'file', accept: '.csv', hidden: true, onchange: async () => { const r = await api('/api/contacts/import', { csv: await csv.files[0].text(), cc }); toast(r.added + ' contact(s) ajouté(s)'); loadC(); } });
  const channel = h('select', { 'aria-label': 'Façon d\'envoyer' }, info.channels.map((c) => h('option', { value: c.id }, c.label)));
  const dry = h('input', { type: 'checkbox', checked: true, id: 'dry' }), dmin = h('input', { type: 'number', value: 8, min: 3 }), dmax = h('input', { type: 'number', value: 20, min: 3 }), cap = h('input', { type: 'number', value: 100, min: 1 });
  const payload = () => ({ numbers: [...sel], template: tpl.value, channel: channel.value, dry: dry.checked, dmin: dmin.value, dmax: dmax.value, cap: cap.value, cc });
  const chips = h('div', { class: 'chips' }, ['{prenom}', '{nom}', '{nom_complet}', '{date}', '{heure}'].map((v) => h('button', { class: 'small', onclick: () => { tpl.setRangeText(v, tpl.selectionStart, tpl.selectionEnd, 'end'); tpl.focus(); } }, v)));
  let tplList = [], groups = {};
  const tplSel = h('select', { 'aria-label': 'Modèles enregistrés', onchange: () => { const t = tplList.find((x) => x.name === tplSel.value); if (t) tpl.value = t.text; } });
  const grpSel = h('select', { 'aria-label': 'Groupes de contacts', onchange: () => { const g = groups[grpSel.value]; if (g) { sel = new Set(g.filter((n) => contacts.some((c) => c.number === n))); draw(); } } });
  const loadTpl = async () => { const r = await api('/api/templates'); tplList = r.templates; groups = r.groups;
    tplSel.replaceChildren(h('option', { value: '' }, '— Modèles —'), ...tplList.map((t) => h('option', { value: t.name }, t.name)));
    grpSel.replaceChildren(h('option', { value: '' }, '— Groupes —'), ...Object.keys(groups).map((g) => h('option', { value: g }, `${g} (${groups[g].length})`))); };
  const testNum = h('input', { type: 'text', placeholder: 'Votre numéro pour un test (facultatif)', 'aria-label': 'Numéro de test' });
  const hist = async () => { const r = await api('/api/messages/history'); const d = $('#dlg');
    d.replaceChildren(h('h2', {}, '📜 Historique des envois'), h('div', { class: 'list', style: 'max-height:55vh;overflow:auto' }, r.length ? r.map((x) => h('div', { class: 'item' }, h('span', { class: 'pill ' + (x.statut === 'OK' ? 'ok' : 'warn') }, x.statut),
      h('div', { class: 'grow' }, h('div', { class: 'name' }, x.nom), tech(`${x.date} · ${x.numero}`), h('div', {}, (x.message || '').slice(0, 120))))) : [h('div', { class: 'empty' }, 'Aucun envoi enregistré.')]),
      h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => d.close() }, 'Fermer'))); d.onclose = null; d.showModal(); };
  const preview = h('div', { class: 'stack' });
  const doPreview = async () => { localStorage.setItem('tpl', tpl.value); const r = await api('/api/messages/preview', { numbers: [...sel], template: tpl.value });
    preview.replaceChildren(...(r.length ? r.map((x) => h('div', { class: 'card', style: 'background:var(--panel2)' }, h('b', {}, '→ ' + x.name), h('p', { style: 'color:var(--text);white-space:pre-wrap;margin:4px 0 0' }, x.text))) : [h('p', {}, 'Choisissez des contacts pour voir un aperçu.')])); };
  const start = async () => {
    const p = payload(); localStorage.setItem('tpl', p.template);
    if (testNum.value.trim()) { const r = await api('/api/contacts/add', { number: testNum.value, name: 'Test (moi)', cc }).catch(fail); if (!r) return; p.numbers = [r.number]; toast('Mode test : un seul message vers ' + r.number); }
    if (!p.numbers.length || !p.template.trim()) return toast('Choisissez des personnes et écrivez un message.', true);
    if (!p.dry && !await ask('Envoyer pour de vrai ?', `${p.numbers.length} message(s) vont être envoyés depuis votre téléphone. Toutes ces personnes s'attendent-elles à recevoir ce message ?`, 'Oui, envoyer', true)) return;
    const { job } = await api('/api/messages/start', p); trackJob(job, p.dry ? 'Essai à blanc' : 'Envoi des messages', (r, actions) => {});
    $('#dlg').querySelector('.actions').prepend(h('button', { class: 'danger', onclick: () => api('/api/messages/stop', {}) }, '■ Arrêter'));
  };
  body.append(h('div', { class: 'notice' }, 'N\'écrivez qu\'à des personnes qui s\'attendent à vous lire (vœux, informations, rendez-vous…). Les envois en masse non sollicités peuvent être illégaux et faire bloquer votre numéro ou votre compte.'),
    h('div', { class: 'two', style: 'margin-top:16px' },
      h('div', { class: 'card' }, h('h2', {}, '① Qui ?'), h('div', { class: 'row' }, h('button', { class: 'primary', onclick: readPhone }, '📇 Lire les contacts du téléphone'), h('button', { onclick: () => csv.click() }, 'Importer un CSV'), csv,
        h('button', { onclick: async () => { const n = await prompt2('Ajouter un numéro', 'Numéro (ex. 06 12 34 56 78)'); if (!n) return; const name = await prompt2('Nom', 'Nom du contact', n); await api('/api/contacts/add', { number: n, name, cc }).catch(fail); loadC(); } }, '➕ Ajouter')),
        h('div', { class: 'row', style: 'margin:10px 0' }, h('div', { style: 'flex:1;min-width:160px' }, q),
          h('button', { class: 'small', onclick: () => { const t = q.value.toLowerCase(); contacts.filter((c) => !c.optout && (c.name.toLowerCase().includes(t) || c.number.includes(t))).forEach((c) => sel.add(c.number)); draw(); } }, 'Tout cocher'),
          h('button', { class: 'small', onclick: () => { sel.clear(); draw(); } }, 'Décocher'), cnt),
        h('div', { class: 'row', style: 'margin-bottom:8px' }, h('div', { style: 'flex:1;min-width:150px' }, grpSel), h('button', { class: 'small', onclick: async () => { if (!sel.size) return toast('Cochez des contacts d\'abord.', true); const n = await prompt2('Nouveau groupe', 'Nom du groupe'); if (n) { await api('/api/groups/save', { name: n, numbers: [...sel] }); loadTpl(); } } }, '👥 Enregistrer la sélection'),
          h('button', { class: 'small', onclick: async () => { if (grpSel.value) { await api('/api/groups/save', { name: grpSel.value, delete: true }); loadTpl(); } } }, '🗑')),
        list, h('div', { class: 'row', style: 'margin-top:10px' }, h('button', { class: 'small', onclick: async () => { await api('/api/contacts/optout', { numbers: [...sel], on: true }); sel.clear(); loadC(); } }, '🚫 Ne plus contacter'),
          h('button', { class: 'small', onclick: async () => { await api('/api/contacts/optout', { numbers: contacts.filter((c) => c.optout).map((c) => c.number), on: false }); loadC(); } }, 'Réautoriser tous'))),
      h('div', { class: 'stack' },
        h('div', { class: 'card' }, h('h2', {}, '② Quoi ?'), h('div', { class: 'row' }, h('div', { style: 'flex:1;min-width:150px' }, tplSel), h('button', { class: 'small', onclick: async () => { const n = await prompt2('Enregistrer le modèle', 'Nom du modèle'); if (n) { await api('/api/templates/save', { name: n, text: tpl.value }); loadTpl(); toast('Modèle enregistré'); } } }, '💾 Enregistrer'),
        h('button', { class: 'small', onclick: async () => { if (tplSel.value) { await api('/api/templates/delete', { name: tplSel.value }); loadTpl(); } } }, '🗑')), h('label', { class: 'f' }, 'Votre message', tpl), chips, h('div', { class: 'row', style: 'margin-top:10px' }, h('button', { onclick: doPreview }, '👁️ Aperçu')), preview),
        h('div', { class: 'card' }, h('h2', {}, '③ Envoyer'),
          h('label', { class: 'row', for: 'dry' }, dry, h('span', {}, h('b', {}, 'Essai à blanc'), ' — rien n\'est envoyé, on vérifie juste le résultat')),
          h('details', { style: 'margin:12px 0' }, h('summary', {}, 'Options d\'envoi'), h('div', { class: 'stack', style: 'margin-top:10px' },
            h('label', { class: 'f' }, 'Façon d\'envoyer', channel), h('div', { class: 'row' }, h('label', { class: 'f' }, 'Pause min (s)', dmin), h('label', { class: 'f' }, 'Pause max (s)', dmax), h('label', { class: 'f' }, 'Maximum par jour', cap)),
            h('p', {}, `Déjà envoyés aujourd'hui : ${info.today}. Le téléphone doit rester allumé et déverrouillé (sans code), écran actif.`))),
          h('label', { class: 'f', style: 'margin:10px 0' }, 'Test d\'abord ?', testNum), h('div', { class: 'row' }, h('button', { class: 'primary', onclick: start }, '▶ Lancer'), h('button', { onclick: hist }, '📜 Historique')), techBox('am start -a android.intent.action.SENDTO -d sms:<numéro> --es sms_body …\nuiautomator dump → input tap (bouton Envoyer)')))));
  loadC(); loadTpl();
};

/* ---- Tous les réglages ---- */
PAGE.settings = async (body) => {
  let ns = 'all', known = false, rows = [], cur = null, cat = '';
  const catSel = h('select', { 'aria-label': 'Catégorie de réglages', onchange: () => { cat = catSel.value; search(); } });
  const LV = { doc: ['ok', 'Documenté'], official: ['ok', 'Doc officielle Android (anglais)'], inferred: ['warn', 'Déduit du nom'], unknown: ['', 'Non documenté'] };
  const q = h('input', { type: 'search', placeholder: 'Rechercher : luminosité, wifi, batterie, animation…', 'aria-label': 'Rechercher un réglage' });
  const list = h('div', { class: 'list card', style: 'padding:4px;max-height:70vh;overflow:auto', role: 'listbox', 'aria-label': 'Réglages' });
  const detail = h('div', { class: 'card', style: 'position:sticky;top:12px', 'aria-live': 'polite' }, h('p', {}, 'Choisissez un réglage dans la liste.'));
  const count = h('span', { class: 'pill' }), seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Catégorie' });
  const NS = [['all', 'Tous'], ['system', 'Utilisateur'], ['secure', 'Sécurité'], ['global', 'Système']];
  const title = (x) => x.level === 'doc' ? x.about.split('.')[0] : x.key.replace(/[_.]+/g, ' ');
  const search = async () => {
    const r = await api('/api/settings/search', { q: q.value, ns, known, cat }); rows = r.rows;
    catSel.replaceChildren(h('option', { value: '' }, 'Toutes les catégories'), ...Object.entries(r.cats).map(([c, n]) => h('option', { value: c, selected: c === cat }, `${c} (${n})`)));
    count.textContent = `${r.total} sur ${r.all}`;
    seg.replaceChildren(...NS.map(([k, l]) => h('button', { 'aria-pressed': k === ns, onclick: () => { ns = k; search(); } }, l)));
    list.replaceChildren(...(rows.length ? rows.map((x, i) => h('button', { role: 'option', 'aria-selected': cur && cur.ns === x.ns && cur.key === x.key, class: 'item' + (cur && cur.key === x.key && cur.ns === x.ns ? ' sel' : ''),
      style: 'width:100%;text-align:left;border:0;border-radius:10px', onclick: () => show(x), onkeydown: (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); e.target.nextElementSibling?.focus(); } if (e.key === 'ArrowUp') { e.preventDefault(); (e.target.previousElementSibling || q).focus(); } } },
      h('div', { class: 'grow' }, h('div', { class: 'name' }, (x.sensitive ? '⚠ ' : '') + title(x)), tech(`${x.ns}/${x.key} = ${x.value.slice(0, 60)}`)))) : [h('div', { class: 'empty' }, 'Aucun résultat.')]));
  };
  const show = async (x) => {
    cur = x; const orig = (await api('/api/settings/original', { ns: x.ns, key: x.key })).original;
    const isBool = x.value === '0' || x.value === '1';
    const val = h('input', { type: 'text', value: x.value, 'aria-label': 'Valeur' });
    const guard = async (what) => !x.sensitive || await askStrong('Réglage sensible', x.sensitive + '\n\nRéglage : ' + x.ns + '/' + x.key + '\nAction : ' + what);
    const apply = async (v, del) => { if (!await guard(del ? 'suppression' : 'nouvelle valeur « ' + v + ' »')) return; try { const r = await api('/api/settings/set', { ns: x.ns, key: x.key, value: v, delete: del }); x.value = r.value; toast(del ? 'Réglage supprimé' : 'Appliqué ✔'); show(x); search(); } catch (e) { fail(e); } };
    detail.replaceChildren(h('h2', {}, title(x)), h('div', { class: 'row' }, h('span', { class: 'pill ' + LV[x.level][0] }, LV[x.level][1]), h('span', { class: 'pill' }, x.cat)),
      x.sensitive ? h('div', { class: 'notice', role: 'alert' }, h('b', {}, '⚠ Réglage sensible. '), x.sensitive) : null,
      h('p', {}, x.about), h('p', {}, h('b', {}, 'Valeurs possibles : '), x.values), tech(`${x.ns}/${x.key}`),
      x.level === 'official' ? h('a', { class: 'btn small', href: 'https://translate.google.com/?sl=en&tl=fr&op=translate&text=' + encodeURIComponent(x.about.replace(/^[^:]*: /, '').slice(0, 700)), target: '_blank', rel: 'noopener noreferrer' }, '🌐 Traduire en français') : null,
      x.level === 'doc' ? null : h('div', { class: 'row' }, h('a', { class: 'btn small', href: 'https://www.google.com/search?q=' + encodeURIComponent('android settings ' + x.key), target: '_blank', rel: 'noopener noreferrer' }, '🔍 Chercher en ligne'),
        h('button', { class: 'small', onclick: async () => { const q2 = `Que fait le réglage Android « ${x.key} » (table ${x.ns}) sur un téléphone ${st.devices.find((d) => d.serial === st.current)?.model?.replace(/_/g, ' ') || 'Android'} ? Valeurs possibles, effets, risques et comment le modifier.`;
          try { await navigator.clipboard.writeText(q2); toast('Question copiée : collez-la dans l\'IA de votre choix'); } catch (e) { /* ignore */ } window.open('https://gemini.google.com/app', '_blank', 'noopener,noreferrer'); } }, '🤖 Demander à une IA')),
      h('details', { class: 'techbox' }, h('summary', {}, 'À propos de cet espace'), h('code', {}, x.ns_help || '')),
      isBool ? h('div', { class: 'switch' }, h('label', { for: 'bool' }, h('b', {}, 'Activé')), h('input', { type: 'checkbox', role: 'switch', id: 'bool', checked: x.value === '1', onchange: (e) => apply(e.target.checked ? '1' : '0') })) : null,
      h('label', { class: 'f', style: 'margin-top:10px' }, 'Valeur actuelle', val),
      h('div', { class: 'row', style: 'margin-top:12px' }, h('button', { class: 'primary', onclick: async () => { if (!x.known && !await ask('Réglage non documenté', `Ancienne valeur : ${x.value}\nNouvelle valeur : ${val.value}\n\nL'ancienne valeur sera conservée pour pouvoir la restaurer.`, 'Appliquer', true)) return; apply(val.value); } }, 'Appliquer'),
        orig != null ? h('button', { onclick: () => apply(orig) }, '↩ Restaurer l\'original') : null,
        h('button', { class: 'danger', onclick: async () => { if (await ask('Supprimer ce réglage ?', 'Android reprendra sa valeur par défaut.', 'Supprimer', true)) apply('', true); } }, 'Supprimer')));
    list.querySelectorAll('[role=option]').forEach((b, i) => { const r = rows[i]; const on = r.ns === x.ns && r.key === x.key; b.classList.toggle('sel', on); b.setAttribute('aria-selected', on); });
  };
  q.addEventListener('input', debounce(search, 120));
  q.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); list.firstElementChild?.focus(); } });
  document.addEventListener('keydown', kd); function kd(e) { if (e.ctrlKey && e.key === 'f' && location.hash === '#settings') { e.preventDefault(); q.focus(); } }
  body.append(h('p', { class: 'lead' }, 'Tous les réglages Android, expliqués en français. Chaque modification est sauvegardée pour pouvoir revenir en arrière. Astuce : Ctrl+F pour chercher, flèches pour naviguer.'),
    h('div', { class: 'row sticky' }, h('div', { style: 'flex:1;min-width:240px' }, q), seg, h('div', { style: 'min-width:200px' }, catSel), h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: (e) => { known = e.target.checked; search(); } }), 'Documentés seulement'), count));
  body.append(h('div', { class: 'two', style: 'margin-top:10px' }, list, detail));
  list.replaceChildren(h('div', { class: 'empty' }, h('span', { class: 'spin' }), ' Lecture des réglages…'));
  await api('/api/settings/load', {}); await search(); q.focus();
  return () => document.removeEventListener('keydown', kd);
};

/* ---- Outils avancés ---- */
PAGE.adv = async (body) => {
  const acts = await api('/api/actions'); const cats = [...new Set(acts.map((a) => a.cat))];
  const q = h('input', { type: 'search', placeholder: 'Filtrer les actions…', 'aria-label': 'Filtrer les actions' }), out = h('pre', { class: 'out' }, 'Le résultat s\'affichera ici.');
  const holder = h('div', { class: 'stack' });
  const draw = () => {
    const t = q.value.toLowerCase();
    holder.replaceChildren(...cats.map((c) => { const f = acts.filter((a) => a.cat === c && (a.name + a.desc).toLowerCase().includes(t)); if (!f.length) return null;
      return h('details', { class: 'card', open: !!t }, h('summary', { style: 'cursor:pointer;font-weight:700' }, `${c} (${f.length})`), h('div', { class: 'list' }, f.map(rowA))); }));
  };
  const rowA = (a) => { const vals = {}; const fields = a.params.map((p) => { const el = p.choices.length ? h('select', {}, p.choices.map((c) => h('option', { selected: c === p.default }, c))) : h('input', { type: 'text', value: p.default, 'aria-label': p.label });
      vals[p.name] = el; return h('label', { class: 'f', style: 'min-width:140px' }, p.label, el); });
    return h('div', { class: 'item', style: 'flex-wrap:wrap' }, h('div', { class: 'grow' }, h('div', { class: 'name' }, (a.danger ? '⚠ ' : '') + a.name), h('small', { class: 'tech' }, a.desc)), ...fields,
      h('button', { class: 'small primary', onclick: async () => { if (a.danger && !await ask(a.name + ' ?', 'Cette action peut être irréversible ou perturbante.', 'Exécuter', true)) return;
        try { const r = await api('/api/actions/run', { i: a.i, values: Object.fromEntries(Object.entries(vals).map(([k, v]) => [k, v.value])) }); out.textContent = r.text; out.scrollIntoView({ block: 'nearest' }); } catch (e) { fail(e); } } }, 'Exécuter')); };
  q.addEventListener('input', debounce(draw, 100));
  const cmd = h('input', { type: 'text', placeholder: 'ex. getprop ro.product.model', 'aria-label': 'Commande shell' });
  const runCmd = async () => { if (!cmd.value.trim()) return; try { out.textContent = '$ ' + cmd.value + '\n' + (await api('/api/shell', { cmd: cmd.value })).text; } catch (e) { fail(e); } };
  cmd.addEventListener('keydown', (e) => e.key === 'Enter' && runCmd());
  body.append(h('p', { class: 'lead' }, 'Pour les utilisateurs avertis : le catalogue complet d\'actions ADB et un terminal. Rien ici n\'est nécessaire pour un usage courant.'),
    h('div', { class: 'card' }, h('h2', {}, 'Terminal (adb shell)'), h('div', { class: 'row' }, h('div', { style: 'flex:1;min-width:240px' }, cmd), h('button', { class: 'primary', onclick: runCmd }, 'Exécuter'))),
    h('div', { style: 'margin:16px 0' }, q), holder, h('div', { class: 'card', style: 'margin-top:16px' }, h('h2', {}, 'Résultat'), out));
  draw();
};

/* ---- Connexion ---- */
PAGE.connect = async (body) => {
  const s = await api('/api/status'); const addr = h('input', { type: 'text', value: localStorage.getItem('addr') || '192.168.1.20:5555', 'aria-label': 'Adresse du téléphone' });
  const res = h('pre', { class: 'out', hidden: true });
  const show = (r) => { res.hidden = false; res.textContent = r.text || 'OK'; refreshStatus(); };
  body.append(h('div', { class: 'two' }, h('div', { class: 'card' }, h('h2', {}, 'Téléphones détectés'),
    h('div', { class: 'list' }, s.devices.length ? s.devices.map((d) => h('div', { class: 'item' }, h('span', { class: 'dot ' + (d.state === 'device' ? 'ok' : 'bad') }),
      h('div', { class: 'grow' }, h('div', { class: 'name' }, d.model || 'Téléphone'), tech(d.serial + ' · ' + d.state)),
      h('button', { class: 'small', 'aria-pressed': d.serial === s.current, onclick: async () => { await api('/api/device', { serial: d.serial }); route(); } }, d.serial === s.current ? 'Utilisé' : 'Utiliser'))) : [h('div', { class: 'empty' }, 'Aucun téléphone détecté.')]),
    h('button', { style: 'margin-top:10px', onclick: route }, '🔄 Actualiser')),
    h('div', { class: 'stack' }, h('div', { class: 'card' }, h('h2', {}, 'Sans câble (Wi-Fi)'), h('p', {}, 'Branchez une première fois en USB, activez le mode sans fil, puis entrez l\'adresse affichée dans les options développeur.'),
      h('div', { class: 'row' }, h('button', { onclick: () => api('/api/wifi/enable', {}).then(show).catch(fail) }, 'Activer le mode sans fil (USB requis)')),
      h('div', { class: 'row', style: 'margin-top:10px' }, h('div', { style: 'flex:1' }, addr), h('button', { class: 'primary', onclick: () => { localStorage.setItem('addr', addr.value); api('/api/wifi/connect', { addr: addr.value }).then((r) => { show(r); route(); }).catch(fail); } }, 'Connecter')), res, tech('adb tcpip 5555 ; adb connect IP:5555')),
      h('div', { class: 'card' }, h('h2', {}, 'Outils ADB'), h('p', {}, s.adb ? 'Installés.' : 'Non installés.'), tech(s.adb_path || ''), h('div', { class: 'row' }, h('button', { onclick: installAdb }, 'Télécharger les outils Google'))))));
};

/* ---------- démarrage ---------- */
window.boot = () => { applyPrefs(); buildNav(); route(); };
