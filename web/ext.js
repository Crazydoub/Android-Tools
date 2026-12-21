"use strict";
/* Android Tools — extensions : flux vidéo, santé, notifications, automatisation, audit, synchro, palette, installation, à propos.
   © Crazydoub — Crazymakers (crazymakers.fr) */

/* ======================= À propos / copyright ======================= */
async function openAbout() {
  const a = await api('/api/about'); const d = $('#dlg');
  d.replaceChildren(h('h2', {}, '🤖 Android Tools'), h('p', {}, 'Boîte à outils pour configurer, optimiser et contrôler un téléphone Android depuis le PC.'),
    h('div', { class: 'stack' }, h('b', {}, a.copyright),
      h('div', {}, '🌐 ', h('a', { href: a.website, target: '_blank', rel: 'noopener noreferrer' }, a.website.replace('https://', ''))),
      ...a.socials.map((s) => h('div', {}, `${s.name} : `, s.url ? h('a', { href: s.url, target: '_blank', rel: 'noopener noreferrer' }, s.handle) : h('b', {}, s.handle)))),
    h('p', { class: 'tech' }, 'Fonctionne avec adb et scrcpy (logiciels libres de leurs auteurs respectifs).'),
    h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => d.close() }, 'Fermer')));
  d.onclose = null; d.showModal();
}
(async () => { try { const a = await api('/api/about'); document.body.append(h('footer', { class: 'foot' }, a.copyright + ' · ', h('a', { href: a.website, target: '_blank', rel: 'noopener noreferrer' }, a.website.replace('https://', '')),
  ...a.socials.flatMap((x) => [' · ', x.url ? h('a', { href: x.url, target: '_blank', rel: 'noopener noreferrer' }, x.name) : x.name]))); } catch (e) { /* ignore */ } })();

/* ======================= Installation des composants ======================= */
async function setupDialog(force) {
  const s = await api('/api/setup/status');
  if (!force && (!s.missing.length || s.asked)) return;
  const d = $('#dlg'); const checks = {};
  const rows = s.components.map((c) => { const i = h('input', { type: 'checkbox', checked: !c.installed, disabled: c.installed }); checks[c.id] = i;
    return h('label', { class: 'item', style: 'cursor:pointer' }, i, h('div', { class: 'grow' }, h('div', { class: 'name' }, c.title, ' ', h('span', { class: 'pill ' + (c.installed ? 'ok' : 'warn') }, c.installed ? 'Installé' : 'À installer'), ' ', h('span', { class: 'pill' }, c.size)), h('small', { class: 'tech', style: 'font-family:inherit' }, c.desc))); });
  d.replaceChildren(h('h2', {}, '🧰 Préparons votre ordinateur'),
    h('p', {}, 'Pour profiter de toutes les fonctions, quelques outils gratuits doivent être installés. Ils sont téléchargés depuis leurs sites officiels (Google, GitHub, Windows). Une seule confirmation suffit.'),
    h('div', { class: 'list' }, rows), !s.winget ? h('div', { class: 'notice' }, 'winget est introuvable : scrcpy et Node.js devront être installés à la main.') : null,
    h('div', { class: 'actions' }, h('button', { onclick: async () => { await api('/api/setup/skip', {}); d.close(); } }, 'Plus tard'),
      h('button', { class: 'primary', onclick: async () => { const ids = Object.keys(checks).filter((k) => checks[k].checked); if (!ids.length) return d.close();
        const { job } = await api('/api/setup/install', { ids }); trackJob(job, 'Installation des composants', () => { refreshStatus(); toast('Installation terminée'); }); } }, '⬇️ Tout installer')));
  d.onclose = null; d.showModal();
}

/* ======================= Écran : flux vidéo / ws-scrcpy ======================= */
const SCREEN_SIMPLE = PAGE.screen;
async function playH264(canvas, signal, info, diag) {
  if (!('VideoDecoder' in window)) throw new Error('Votre navigateur ne gère pas WebCodecs (utilisez Chrome ou Edge récent).');
  const res = await fetch('/api/stream.h264?k=' + TOKEN, { signal }); if (!res.ok || !res.body) throw new Error('Flux indisponible');
  const reader = res.body.getReader(); const ctx = canvas.getContext('2d');
  let buf = new Uint8Array(0), dec = null, sps = null, pps = null, ts = 0, frames = 0, shown = 0, total = 0, t0 = performance.now(), mode = null, head = '';
  const hex = (n) => n.toString(16).padStart(2, '0');
  const find = (b, from) => { for (let i = from; i + 3 < b.length; i++) if (b[i] === 0 && b[i + 1] === 0 && (b[i + 2] === 1 || (b[i + 2] === 0 && b[i + 3] === 1))) return i; return -1; };
  const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let p = 0; for (const x of a) { o.set(x, p); p += x.length; } return o; };
  const ensureDecoder = (nal, sc) => { if (dec) return;
    dec = new VideoDecoder({ output: (f) => { if (canvas.width !== f.displayWidth) { canvas.width = f.displayWidth; canvas.height = f.displayHeight; } ctx.drawImage(f, 0, 0); f.close(); frames++; shown++; },
      error: (e) => diag('Erreur du décodeur : ' + e.message) });
    const codec = `avc1.${hex(nal[sc + 1])}${hex(nal[sc + 2])}${hex(nal[sc + 3])}`;
    try { dec.configure({ codec, optimizeForLatency: true, avc: { format: 'annexb' } }); diag('Décodeur configuré : ' + codec); } catch (e) { diag('Configuration refusée : ' + e.message); } };
  const handle = (nal) => {                                   // une NAL avec son code de départ
    const sc = nal[2] === 1 ? 3 : 4, type = nal[sc] & 31;
    if (type === 7) { sps = nal; ensureDecoder(nal, sc); } else if (type === 8) pps = nal;
    else if (dec && dec.state === 'configured' && (type === 5 || type === 1)) {
      if (type === 1 && dec.decodeQueueSize > 6) return;
      if (type === 5 && !(sps && pps)) return;
      dec.decode(new EncodedVideoChunk({ type: type === 5 ? 'key' : 'delta', timestamp: (ts += 16667), data: type === 5 ? cat(sps, pps, nal) : nal }));
    }
  };
  const splitNals = (data) => { let s = find(data, 0); while (s >= 0) { const n = find(data, s + 3); handle(n < 0 ? data.slice(s) : data.slice(s, n)); s = n; } };
  const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
  const fpsTimer = setInterval(() => { info(`${Math.round(frames * 1000 / (performance.now() - t0))} images/s · ${(total / 1024).toFixed(0)} Ko reçus`); frames = 0; t0 = performance.now(); }, 2000);
  diag.stats = () => ({ total, shown, mode, head, decoder: dec ? dec.state : 'aucun', sps: !!sps, pps: !!pps });
  try {
    for (;;) {
      const { value, done } = await reader.read(); if (done) break;
      total += value.length; buf = cat(buf, value);
      if (!mode) {                                            // détection du format du flux
        if (buf.length < 80) continue; head = [...buf.slice(0, 16)].map(hex).join(' ');
        const raw = (buf[0] === 0 && buf[1] === 0 && (buf[2] === 1 || (buf[2] === 0 && buf[3] === 1)));
        if (raw) mode = 'brut';
        else { mode = 'cadré'; let o = 0; if (String.fromCharCode(...buf.slice(0, 4)) !== 'h264') o = 64; if (String.fromCharCode(...buf.slice(o, o + 4)) === 'h264') o += 12; buf = buf.slice(o); }
        diag('Format du flux : ' + mode);
      }
      if (mode === 'brut') { for (;;) { const s = find(buf, 0); if (s < 0) { buf = new Uint8Array(0); break; } const n = find(buf, s + 3); if (n < 0) { buf = buf.slice(s); break; } handle(buf.slice(s, n)); buf = buf.slice(n); } }
      else { while (buf.length >= 12) { const size = u32(buf, 8); if (buf.length < 12 + size) break; splitNals(buf.slice(12, 12 + size)); buf = buf.slice(12 + size); } }
    }
  } finally { clearInterval(fpsTimer); try { dec && dec.close(); } catch (e) { /* ignore */ } }
}

async function SCREEN_STREAM(body) {
  const canvas = h('canvas', { class: 'phone', width: 360, height: 640, 'aria-label': 'Écran du téléphone en direct. Cliquez pour toucher, glissez pour faire défiler.', tabindex: '0' });
  const status = h('span', { class: 'pill' }, 'Arrêté'); let ctl = null, p0 = null, watch = null;
  const diagBox = h('pre', { class: 'out', hidden: true }); const logLines = [];
  const diag = (t) => { logLines.push(t); diagBox.textContent = logLines.slice(-12).join('\n'); }; diag.stats = null;
  const size = h('select', { 'aria-label': 'Qualité' }, [['720', 'Léger (720)'], ['1080', 'Équilibré (1080)'], ['1280', 'Net (1280)'], ['1920', 'Très net (1920)']].map(([v, l]) => h('option', { value: v, selected: v === '1280' }, l)));
  const stop = async () => { clearTimeout(watch); ctl && ctl.abort(); ctl = null; await api('/api/stream/stop', {}).catch(() => {}); status.textContent = 'Arrêté'; };
  const start = async () => {
    await stop(); status.textContent = 'Démarrage…';
    try { await api('/api/stream/start', { max_size: +size.value }); } catch (e) {
      status.textContent = 'Indisponible';
      if (e.code === 'scrcpy_missing') { if (await ask('scrcpy est nécessaire', 'Le flux vidéo utilise scrcpy. Ouvrir l\'assistant d\'installation ?', 'Ouvrir')) setupDialog(true); } else fail(e); return; }
    api('/api/wake', {}).catch(() => {}); logLines.length = 0; diagBox.hidden = true;
    ctl = new AbortController(); status.textContent = 'En direct';
    playH264(canvas, ctl.signal, (t) => (status.textContent = 'En direct · ' + t), diag).catch((e) => { if (e.name !== 'AbortError') { status.textContent = 'Interrompu'; diag(e.message); diagBox.hidden = false; fail(e); } });
    watch = setTimeout(async () => { const st2 = diag.stats ? diag.stats() : {}; if (st2.shown) return;      // aucune image après 8 s
      const inf = await api('/api/stream/info').catch(() => ({ log: [] })); status.textContent = 'Aucune image';
      diag(`Reçu : ${st2.total || 0} octets · format : ${st2.mode || 'inconnu'} · décodeur : ${st2.decoder} · SPS ${st2.sps} · PPS ${st2.pps}`); diag('Début du flux : ' + (st2.head || '—'));
      diag(`Serveur scrcpy ${inf.version || ''} : ${inf.alive ? 'actif' : 'arrêté'} ` + (inf.log || []).join(' | ')); diagBox.hidden = false; }, 8000);
  };
  const rel = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
  canvas.addEventListener('pointerdown', (e) => { p0 = rel(e); canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointerup', (e) => { if (!p0) return; const p1 = rel(e); const far = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 0.02;
    api('/api/tap', far ? { x: p0[0], y: p0[1], x2: p1[0], y2: p1[1] } : { x: p0[0], y: p0[1] }).catch(fail); p0 = null; });
  const btns = await api('/api/buttons');
  body.append(h('div', { class: 'two' }, h('div', { class: 'card' }, canvas, h('div', { class: 'row', style: 'justify-content:center;margin-top:12px' }, h('button', { class: 'primary', onclick: start }, '▶ Démarrer'), h('button', { onclick: stop }, '■ Arrêter'), size, status)),
    h('div', { class: 'stack' }, h('div', { class: 'card' }, h('h2', {}, 'Boutons du téléphone'), h('div', { class: 'row' }, btns.map((b) => h('button', { onclick: () => api('/api/key', { key: b.key }).catch(fail) }, b.icon + ' ' + b.title)))),
      h('div', { class: 'card' }, h('h2', {}, 'Flux vidéo intégré'), h('p', {}, 'Image fluide (jusqu\'à 60 images/s) affichée directement dans la page, sans fenêtre séparée. Les touchers passent par ADB (légère latence).'), diagBox, h('div', { class: 'row' }, h('button', { class: 'small', onclick: () => api('/api/wake', {}).then(() => toast('Écran réveillé')).catch(fail) }, '☀️ Réveiller l\'écran'), h('button', { class: 'small', onclick: () => { localStorage.setItem('smode', 'simple'); route(); } }, 'Passer en aperçu simple')), techBox('scrcpy-server (H.264) → relais local → WebCodecs')))));
  start();
  return () => stop();
}

async function SCREEN_WS(body) {
  const s = await api('/api/setup/status'); const ws = s.components.find((c) => c.id === 'wsscrcpy');
  const box = h('div', {}); body.append(box);
  if (!ws.installed) { box.append(h('div', { class: 'card' }, h('h2', {}, 'ws-scrcpy n\'est pas installé'), h('p', {}, 'Il demande Node.js et plusieurs minutes de compilation. Le « Flux vidéo » intégré fait la même chose sans rien installer de plus.'),
    h('div', { class: 'row' }, h('button', { class: 'primary', onclick: () => setupDialog(true) }, 'Ouvrir l\'assistant d\'installation'), h('a', { class: 'btn', href: '#screen' }, 'Utiliser le flux intégré')))); return; }
  try { const r = await api('/api/ws/start', {}); await new Promise((x) => setTimeout(x, 2500));
    // lien direct vers le flux (lecteur WebCodecs, ajusté à la fenêtre) : pas de clic dans la liste, le menu de droite de ws-scrcpy est conservé
    const base = `127.0.0.1:${r.port}`, udid = st.current || '';
    const wsUrl = `ws://${base}/?action=proxy-adb&remote=${encodeURIComponent('tcp:8886')}&udid=${encodeURIComponent(udid)}`;
    const hash = '#!' + new URLSearchParams({ action: 'stream', udid, player: 'webcodecs', ws: wsUrl, fitToScreen: 'true' }).toString();
    box.append(h('iframe', { src: `http://${base}/${udid ? hash : ''}`, title: 'ws-scrcpy', allow: 'clipboard-read; clipboard-write', style: 'width:100%;height:82vh;border:1px solid var(--line);border-radius:16px;background:#111' }),
      h('div', { class: 'row', style: 'margin-top:8px' }, h('a', { class: 'btn small', target: '_blank', rel: 'noopener noreferrer', href: `http://${base}/` }, 'Liste des appareils ws-scrcpy'), h('small', {}, 'Le lecteur WebCodecs est lancé automatiquement.'))); } catch (e) { fail(e); }
  return () => api('/api/ws/stop', {}).catch(() => {});
}

PAGE.screen = async (body) => {
  let mode = localStorage.getItem('smode') || 'stream', clean = null; const inner = h('div', {}); const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Mode d\'affichage' });
  const MODES = [['stream', 'Flux vidéo (fluide)'], ['simple', 'Aperçu simple'], ['ws', 'ws-scrcpy']];
  const render = async () => { if (clean) { await clean(); clean = null; } inner.replaceChildren(); localStorage.setItem('smode', mode);
    seg.replaceChildren(...MODES.map(([k, l]) => h('button', { 'aria-pressed': k === mode, onclick: () => { mode = k; render(); } }, l)));
    try { clean = await ({ stream: SCREEN_STREAM, simple: SCREEN_SIMPLE, ws: SCREEN_WS }[mode])(inner); } catch (e) { inner.append(h('div', { class: 'notice' }, e.message)); } };
  let recording = false; const recBtn = h('button', { onclick: async () => { try {
    if (!recording) { await api('/api/record/start', {}); recording = true; recBtn.textContent = '■ Arrêter l\'enregistrement'; toast('Enregistrement lancé (3 min max)'); }
    else { recBtn.disabled = true; const r = await api('/api/record/stop', {}); recording = false; recBtn.textContent = '🎥 Enregistrer la vidéo'; toast('Vidéo : ' + r.name); showFile(r); } } catch (e) { fail(e); } finally { recBtn.disabled = false; } } }, '🎥 Enregistrer la vidéo');
  const showFile = (r) => { const d = $('#dlg'); const url = `/api/outfile?k=${TOKEN}&name=${encodeURIComponent(r.name)}`;
    d.replaceChildren(h('h2', {}, r.name), r.name.endsWith('.mp4') ? h('video', { src: url, controls: true, style: 'max-width:100%;max-height:60vh' }) : h('img', { src: url, alt: 'Capture', style: 'max-width:100%;max-height:60vh' }), tech(r.path),
      h('div', { class: 'actions' }, h('button', { onclick: () => api('/api/open_folder', { path: r.path.replace(/[\\/][^\\/]+$/, '') }) }, '📂 Ouvrir le dossier'), h('button', { class: 'primary', onclick: () => d.close() }, 'Fermer'))); d.onclose = null; d.showModal(); };
  body.append(h('div', { class: 'row sticky' }, seg, h('button', { onclick: async () => { try { showFile(await api('/api/capture', {})); } catch (e) { fail(e); } } }, '📸 Capture d\'écran'), recBtn), inner);
  await render();
  return () => clean && clean();
};

/* ======================= Santé ======================= */
function spark(vals, label, unit, color) {
  const v = vals.filter((x) => x != null); if (v.length < 2) return h('div', { class: 'card' }, h('h3', {}, label), h('p', {}, 'Pas encore assez de mesures (1 par minute).'));
  const min = Math.min(...v), max = Math.max(...v), w = 280, hh = 70, rng = max - min || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(hh - 6 - (x - min) / rng * (hh - 12)).toFixed(1)}`).join(' ');
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('viewBox', `0 0 ${w} ${hh}`); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `${label} : de ${min}${unit} à ${max}${unit}`); svg.style.width = '100%';
  const pl = document.createElementNS('http://www.w3.org/2000/svg', 'polyline'); pl.setAttribute('points', pts); pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', color); pl.setAttribute('stroke-width', '2.5'); pl.setAttribute('stroke-linejoin', 'round'); svg.append(pl);
  return h('div', { class: 'card' }, h('h3', {}, label), h('div', { class: 'big' }, v[v.length - 1] + unit), svg, h('p', {}, `min ${min}${unit} · max ${max}${unit}`));
}
PAGE.health = async (body) => {
  const r = await api('/api/health'); const sc = r.score; const col = sc >= 80 ? 'var(--ok)' : sc >= 55 ? 'var(--warn)' : 'var(--danger)';
  const hs = r.history; const usage = h('div', { class: 'stack' });
  body.append(h('div', { class: 'grid' },
    h('div', { class: 'card' }, h('h3', {}, 'Note de santé'), h('div', { class: 'big', style: `color:${col};font-size:3rem` }, sc + ' / 100'), h('div', { class: 'bar', role: 'img', 'aria-label': `Santé ${sc} sur 100` }, h('i', { style: `width:${sc}%` }))),
    h('div', { class: 'card' }, h('h3', {}, r.alerts.length ? '⚠ Alertes' : '✅ Aucune alerte'), ...r.alerts.map((a) => h('p', { style: 'color:var(--danger)' }, a))),
    h('div', { class: 'card' }, h('h3', {}, '💡 Conseils'), ...r.tips.map((t) => h('p', { style: 'color:var(--text)' }, '• ' + t)))),
    h('section', { class: 'block', style: 'margin-top:22px' }, h('h2', {}, 'Historique (mesure chaque minute tant que l\'application est ouverte)'),
      h('div', { class: 'grid' }, spark(hs.map((x) => x.battery), '🔋 Batterie', ' %', 'var(--accent)'), spark(hs.map((x) => x.temp), '🌡️ Température', ' °C', 'var(--danger)'),
        spark(hs.map((x) => x.storage), '💾 Stockage utilisé', ' %', 'var(--warn)'), spark(hs.map((x) => x.ram), '🧠 Mémoire utilisée', ' %', 'var(--ok)'))),
    h('section', { class: 'block' }, h('h2', {}, 'Applications gourmandes'), h('button', { class: 'primary', onclick: async (e) => { e.target.disabled = true; usage.replaceChildren(h('span', { class: 'spin' })); try { const u = await api('/api/usage');
      const tbl = (title, rows, key, unit) => h('div', { class: 'card' }, h('h3', {}, title), rows.length ? h('div', { class: 'list' }, rows.map((x) => h('div', { class: 'item' }, h('div', { class: 'grow' }, h('div', { class: 'name' }, x.name), tech(x.pkg)), h('b', {}, x[key] + unit)))) : h('p', {}, 'Données indisponibles sur ce téléphone.'));
      usage.replaceChildren(h('div', { class: 'grid' }, tbl('🔋 Consommation de batterie (depuis la dernière charge)', u.battery, 'mah', ' mAh'), tbl('🧠 Mémoire utilisée', u.ram, 'mb', ' Mo'))); } catch (er) { usage.replaceChildren(); fail(er); } finally { e.target.disabled = false; } } }, 'Analyser'), usage),
    h('div', { class: 'row', style: 'margin-top:14px' }, h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: Notification.permission === 'granted', onchange: async (e) => { if (e.target.checked) { const p = await Notification.requestPermission(); e.target.checked = p === 'granted'; } } }), 'M\'alerter par une notification du navigateur')));
};
let lastAlert = '';
setInterval(async () => { try { if (!st.current) return; const r = await api('/api/alerts'); const t = r.alerts.join('|'); if (t && t !== lastAlert) { lastAlert = t; toast('⚠ ' + r.alerts[0], true);
  if ('Notification' in window && Notification.permission === 'granted') new Notification('Android Tools', { body: r.alerts[0] }); } if (!t) lastAlert = ''; } catch (e) { /* ignore */ } }, 60000);

/* ======================= Notifications ======================= */
PAGE.notifs = async (body) => {
  let auto = true, known = new Set(), first = true; const list = h('div', { class: 'list card', style: 'padding:6px' }), cnt = h('span', { class: 'pill' });
  const load = async () => { try { const r = await api('/api/notifs');
    list.replaceChildren(...(r.length ? r.map((n) => h('div', { class: 'item' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, n.name[0].toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'name' }, n.title || n.name), h('div', {}, n.text), tech(n.name + ' · ' + n.pkg)),
      h('button', { class: 'small', onclick: () => api('/api/app/do', { pkg: n.pkg, kind: 'open' }).catch(fail) }, 'Ouvrir sur le téléphone'))) : [h('div', { class: 'empty' }, h('div', { class: 'big' }, '🔕'), 'Aucune notification.')])); cnt.textContent = r.length + ' notification(s)';
    if (!first && 'Notification' in window && Notification.permission === 'granted') r.forEach((n) => { const k = n.pkg + n.title + n.text; if (!known.has(k)) new Notification(n.title || n.name, { body: n.text }); });
    r.forEach((n) => known.add(n.pkg + n.title + n.text)); first = false; } catch (e) { fail(e); } };
  body.append(h('p', { class: 'lead' }, 'Les notifications de votre téléphone, sur votre PC. Pour répondre, ouvrez l\'application sur le téléphone (ou utilisez l\'écran à distance).'),
    h('div', { class: 'row sticky' }, h('button', { onclick: load }, '🔄 Actualiser'), h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: true, onchange: (e) => (auto = e.target.checked) }), 'Actualisation automatique (5 s)'),
      h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: Notification.permission === 'granted', onchange: async (e) => { if (e.target.checked) e.target.checked = (await Notification.requestPermission()) === 'granted'; } }), 'Notifier sur le PC'), cnt), list);
  await load(); const iv = setInterval(() => auto && !document.hidden && load(), 5000); return () => clearInterval(iv);
};

/* ======================= Automatisation ======================= */
PAGE.auto = async (body) => {
  const c = await api('/api/auto'); const DAYS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
  const editProfile = (p) => { p = p || { id: '', icon: '⭐', name: '', steps: [] }; const d = $('#dlg'); const name = h('input', { type: 'text', value: p.name, 'aria-label': 'Nom du profil' }), icon = h('input', { type: 'text', value: p.icon, style: 'width:70px', 'aria-label': 'Icône' });
    const tg = {}, sl = {}, rc = {}; const get = (t, id) => p.steps.find((s) => s.type === t && s.id === id);
    const tgRows = c.toggles.map((t) => { const cur = get('toggle', t.id); const sel = h('select', { 'aria-label': t.title }, [['', 'Ne rien changer'], ['1', 'Activer'], ['0', 'Désactiver']].map(([v, l]) => h('option', { value: v, selected: v === (cur ? (cur.on ? '1' : '0') : '') }, l))); tg[t.id] = sel;
      return h('label', { class: 'f' }, t.icon + ' ' + t.title, sel); });
    const slRows = c.sliders.map((s) => { const cur = get('slider', s.id); const i = h('input', { type: 'number', min: s.min, max: s.max, placeholder: `${s.min}–${s.max}`, value: cur ? cur.value : '', 'aria-label': s.title }); sl[s.id] = i; return h('label', { class: 'f' }, s.title, i); });
    const rcRows = c.recipes.map((r) => { const i = h('input', { type: 'checkbox', checked: !!get('recipe', r.id) }); rc[r.id] = i; return h('label', { class: 'row' }, i, r.title); });
    const sh = h('textarea', { style: 'min-height:60px', placeholder: 'Commandes adb shell (une par ligne) — avancé' }, p.steps.filter((s) => s.type === 'shell').map((s) => s.cmd).join('\n'));
    d.replaceChildren(h('h2', {}, p.id ? 'Modifier le profil' : 'Nouveau profil'), h('div', { class: 'row' }, icon, h('div', { style: 'flex:1' }, name)), h('div', { style: 'max-height:52vh;overflow:auto', class: 'stack' }, h('b', {}, 'Interrupteurs'), h('div', { class: 'grid', style: 'grid-template-columns:repeat(auto-fill,minmax(210px,1fr))' }, tgRows),
      h('b', {}, 'Réglages'), h('div', { class: 'row' }, slRows), h('b', {}, 'Actions en un clic'), h('div', { class: 'stack' }, rcRows), prefs.expert ? sh : null),
      h('div', { class: 'actions' }, h('button', { onclick: () => d.close() }, 'Annuler'), h('button', { class: 'primary', onclick: async () => { const steps = [];
        Object.entries(tg).forEach(([id, s]) => s.value !== '' && steps.push({ type: 'toggle', id, on: s.value === '1' })); Object.entries(sl).forEach(([id, i]) => i.value !== '' && steps.push({ type: 'slider', id, value: +i.value }));
        Object.entries(rc).forEach(([id, i]) => i.checked && steps.push({ type: 'recipe', id })); sh.value.split('\n').filter(Boolean).forEach((cmd) => steps.push({ type: 'shell', cmd }));
        if (!name.value.trim()) return toast('Donnez un nom au profil.', true); await api('/api/auto/profile/save', { id: p.id, name: name.value, icon: icon.value, steps }); d.close(); route(); } }, 'Enregistrer'))); d.onclose = null; d.showModal(); };
  const pcards = c.profiles.map((p) => h('div', { class: 'card' }, h('div', { class: 'big' }, p.icon), h('h3', {}, p.name), h('p', {}, `${p.steps.length} réglage(s)`),
    h('div', { class: 'row' }, h('button', { class: 'primary', onclick: async () => { const { job } = await api('/api/auto/profile/run', { id: p.id }); trackJob(job, 'Profil « ' + p.name + ' »'); } }, 'Activer'), h('button', { onclick: () => editProfile(p) }, 'Modifier'),
      h('button', { class: 'danger', onclick: async () => { if (await ask('Supprimer ce profil ?', p.name, 'Supprimer', true)) { await api('/api/auto/profile/delete', { id: p.id }); route(); } } }, '🗑'))));
  const actions = [['sync', '📷 Synchroniser les photos'], ['backup', '🛟 Sauvegarder les photos'], ...c.recipes.map((r) => ['recipe:' + r.id, '⚡ ' + r.title]), ...c.profiles.map((p) => ['profile:' + p.id, p.icon + ' Profil ' + p.name])];
  const aname = (a) => (actions.find((x) => x[0] === a) || [a, a])[1];
  const taskForm = () => { const d = $('#dlg'); const name = h('input', { type: 'text', value: '', placeholder: 'Ex. Mode nuit' }), time = h('input', { type: 'time', value: '22:00' }), act = h('select', {}, actions.map(([v, l]) => h('option', { value: v }, l)));
    const days = DAYS.map((x, i) => h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: true, 'data-d': i }), x));
    d.replaceChildren(h('h2', {}, 'Nouvelle tâche planifiée'), h('div', { class: 'stack' }, h('label', { class: 'f' }, 'Nom', name), h('label', { class: 'f' }, 'Heure', time), h('label', { class: 'f' }, 'Action', act), h('div', { class: 'row' }, days),
      h('div', { class: 'notice' }, 'La tâche s\'exécute tant que cette application est ouverte et le téléphone branché.')),
      h('div', { class: 'actions' }, h('button', { onclick: () => d.close() }, 'Annuler'), h('button', { class: 'primary', onclick: async () => { try { await api('/api/auto/task/save', { name: name.value || aname(act.value), time: time.value, action: act.value, days: days.map((l) => l.firstChild).filter((i) => i.checked).map((i) => +i.dataset.d) }); d.close(); route(); } catch (e) { fail(e); } } }, 'Ajouter'))); d.onclose = null; d.showModal(); };
  body.append(h('p', { class: 'lead' }, 'Créez des profils (Travail, Nuit, Voyage…) et planifiez des actions automatiques.'),
    h('section', { class: 'block' }, h('div', { class: 'row spread' }, h('h2', {}, 'Profils'), h('button', { class: 'primary', onclick: () => editProfile() }, '➕ Nouveau profil')), h('div', { class: 'grid' }, pcards)),
    h('section', { class: 'block' }, h('div', { class: 'row spread' }, h('h2', {}, 'Tâches planifiées'), h('button', { class: 'primary', onclick: taskForm }, '➕ Nouvelle tâche')),
      h('div', { class: 'list card' }, c.tasks.length ? c.tasks.map((t) => h('div', { class: 'item' }, h('div', { class: 'grow' }, h('div', { class: 'name' }, t.name), tech(`${t.time} · ${t.days.map((d) => DAYS[d]).join(' ')} · ${aname(t.action)}`), h('small', {}, `${t.time} — ${aname(t.action)}`)),
        h('input', { type: 'checkbox', role: 'switch', checked: t.enabled, 'aria-label': 'Activer ' + t.name, onchange: (e) => api('/api/auto/task/save', { ...t, enabled: e.target.checked }).catch(fail) }),
        h('button', { class: 'small danger', onclick: async () => { await api('/api/auto/task/delete', { id: t.id }); route(); } }, 'Supprimer'))) : [h('div', { class: 'empty' }, 'Aucune tâche planifiée.')])));
};

/* ======================= SMS et e-mails ======================= */
PAGE.comm = async (body) => {
  const apps = await api('/api/comm/apps'); const tab = h('div', { class: 'seg', role: 'group', 'aria-label': 'Type' }); const inner = h('div', {});
  let cur = localStorage.getItem('ctab') || 'sms';
  const appSel = (list, lab) => h('select', { 'aria-label': lab }, h('option', { value: '' }, list.length ? 'Application par défaut' : 'Aucune application détectée'), ...list.map((a) => h('option', { value: a.pkg, selected: !!a.default }, a.name + (a.default ? ' (par défaut)' : ''))));
  const SMS = async () => {
    const sel = appSel(apps.sms, 'Application SMS'); const dl = h('datalist', { id: 'ctc' }); const num = h('input', { type: 'tel', list: 'ctc', placeholder: 'Numéro ou nom du contact', 'aria-label': 'Numéro ou contact' });
    api('/api/contacts').then((cs) => dl.replaceChildren(...cs.map((c) => h('option', { value: c.number }, c.name)))).catch(() => {}); const txt = h('textarea', { placeholder: 'Votre message…', 'aria-label': 'Message' });
    const conv = h('div', { class: 'list card', style: 'padding:6px;max-height:60vh;overflow:auto' }); const thread = h('div', { class: 'card', style: 'max-height:60vh;overflow:auto' }, h('div', { class: 'empty' }, 'Choisissez une conversation.'));
    let data = null; const d = (t) => new Date(t).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
    const open = (c) => { num.value = c.address; thread.replaceChildren(h('h3', {}, c.name || c.address, c.name ? h('small', { style: 'margin-left:8px' }, c.address) : null), ...data.messages.filter((m) => m.address === c.address).reverse().map((m) =>
      h('div', { class: 'item', style: 'flex-direction:column;align-items:' + (m.type === 1 ? 'flex-start' : 'flex-end') }, h('div', { style: 'max-width:80%;padding:8px 12px;border-radius:14px;background:' + (m.type === 1 ? 'var(--panel2)' : 'var(--accent)') + ';color:' + (m.type === 1 ? 'var(--text)' : '#fff') + ';white-space:pre-wrap' }, m.body), h('small', {}, d(m.date) + ' · ' + m.kind)))); thread.scrollTop = thread.scrollHeight; };
    const load = async () => { try { data = await api('/api/sms?box=all&limit=300'); } catch (e) { return fail(e); }
      conv.replaceChildren(...(data.conversations.length ? data.conversations.map((c) => h('button', { class: 'item', style: 'width:100%;text-align:left;border:0', onclick: () => open(c) }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, '💬'),
        h('div', { class: 'grow' }, h('div', { class: 'name' }, c.name || c.address, c.unread ? h('span', { class: 'pill warn', style: 'margin-left:6px' }, c.unread + ' non lu(s)') : null), h('small', {}, (c.name ? c.address + ' · ' : '') + c.last.body.slice(0, 70))))) : [h('div', { class: 'empty' }, data.error ? h('div', { class: 'notice' }, data.error + ' Vous pouvez quand même écrire un message ci-contre.') : 'Aucun SMS.')])); };
    const go = async (send) => { if (!num.value.trim() || !txt.value.trim()) return toast('Numéro et message requis.', true);
      if (send && !await ask('Envoyer ce SMS ?', `À ${num.value} : « ${txt.value.slice(0, 120)} »`, 'Envoyer')) return;
      try { const r = await api('/api/sms/compose', { number: num.value, text: txt.value, pkg: sel.value, send }); toast(send ? (r.sent ? 'SMS envoyé' : r.note) : 'Brouillon ouvert sur le téléphone'); if (r.sent) { txt.value = ''; setTimeout(load, 2500); } } catch (e) { fail(e); } };
    inner.replaceChildren(h('p', { class: 'lead' }, 'Lisez vos SMS sur le PC et écrivez avec l\'application SMS de votre choix. Pour des envois en série, utilisez « Messages automatiques ».'),
      h('div', { class: 'two' }, h('div', { class: 'stack' }, h('div', { class: 'row' }, h('button', { onclick: load }, '🔄 Actualiser')), conv),
        h('div', { class: 'stack' }, thread, h('div', { class: 'card stack' }, h('h3', {}, 'Écrire'), h('label', { class: 'f' }, 'Application', sel), num, dl, txt,
          h('div', { class: 'row' }, h('button', { onclick: () => go(false) }, 'Ouvrir le brouillon sur le téléphone'), h('button', { class: 'primary', onclick: () => go(true) }, 'Envoyer'))))),
      h('div', { class: 'notice' }, 'La lecture dépend du téléphone : certains constructeurs bloquent l\'accès aux SMS par adb. L\'envoi simule un appui sur « Envoyer » : le téléphone doit être déverrouillé.'));
    load();
  };
  const MAIL = async () => {
    const sel = appSel(apps.mail, 'Application e-mail'); const to = h('input', { type: 'email', placeholder: 'destinataire@exemple.fr', 'aria-label': 'Destinataire' }); const sub = h('input', { type: 'text', placeholder: 'Objet', 'aria-label': 'Objet' }); const txt = h('textarea', { placeholder: 'Votre message…', 'aria-label': 'Message' });
    const nl = h('div', { class: 'list card', style: 'padding:6px' });
    const load = async () => { try { const r = await api('/api/mail/notifs'); nl.replaceChildren(...(r.length ? r.map((n) => h('div', { class: 'item' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, '✉️'), h('div', { class: 'grow' }, h('div', { class: 'name' }, n.title || n.name), h('div', {}, n.text), tech(n.name)),
      h('button', { class: 'small', onclick: () => api('/api/app/do', { pkg: n.pkg, kind: 'open' }).catch(fail) }, 'Ouvrir'))) : [h('div', { class: 'empty' }, 'Aucune notification e-mail en ce moment.')])); } catch (e) { fail(e); } };
    inner.replaceChildren(h('div', { class: 'notice' }, 'Android ne permet pas de lire le contenu des e-mails depuis le PC. Ici : brouillon pré-rempli dans l\'application de votre choix, et notifications e-mail du téléphone.'),
      h('div', { class: 'two', style: 'margin-top:14px' }, h('div', { class: 'card stack' }, h('h3', {}, 'Nouvel e-mail'), h('label', { class: 'f' }, 'Application', sel), to, sub, txt,
        h('button', { class: 'primary', onclick: async () => { try { await api('/api/mail/compose', { to: to.value, subject: sub.value, text: txt.value, pkg: sel.value }); toast('Brouillon ouvert : envoyez-le depuis le téléphone'); } catch (e) { fail(e); } } }, 'Ouvrir le brouillon sur le téléphone')),
        h('div', { class: 'stack' }, h('div', { class: 'row' }, h('h3', {}, 'Dernières notifications'), h('button', { class: 'small', onclick: load }, '🔄')), nl)));
    load();
  };
  const draw = async () => { localStorage.setItem('ctab', cur); tab.replaceChildren(h('button', { 'aria-pressed': cur === 'sms', onclick: () => { cur = 'sms'; draw(); } }, `SMS (${apps.sms.length} appli)`), h('button', { 'aria-pressed': cur === 'mail', onclick: () => { cur = 'mail'; draw(); } }, `E-mails (${apps.mail.length} appli)`)); await (cur === 'sms' ? SMS : MAIL)(); };
  body.append(h('div', { class: 'row sticky' }, tab), inner); await draw();
};

/* ======================= Répertoire ======================= */
const isLocal = (k) => k === '|' || k.startsWith('vnd.sec.contact.phone') || k.startsWith('com.android.local');
PAGE.ctc = async (body) => {
  let data = await api('/api/ctc'); let acc = localStorage.getItem('cacc') || ''; let q = '';
  const list = h('div', { class: 'list card', style: 'padding:6px' }), cnt = h('span', { class: 'pill' }); const accSel = h('select', { 'aria-label': 'Compte' });
  const edit = (c) => { const d = $('#dlg'); c = c || { id: '', name: '', phones: [''], emails: [] };
    const name = h('input', { type: 'text', value: c.name, placeholder: 'Nom', 'aria-label': 'Nom' }); const ph = h('textarea', { style: 'min-height:60px', placeholder: 'Téléphones (un par ligne)', 'aria-label': 'Téléphones' }, c.phones.join('\n'));
    const em = h('textarea', { style: 'min-height:50px', placeholder: 'E-mails (un par ligne)', 'aria-label': 'E-mails' }, c.emails.join('\n'));
    const SYS = ['com.whatsapp', 'com.google.android.apps.tachyon', 'com.facebook', 'org.thoughtcrime', 'com.skype']; const sel = h('select', { 'aria-label': 'Emplacement de stockage' }, h('option', { value: '', selected: c.id && isLocal(c.account) }, 'Téléphone (local, non synchronisé)'), ...data.accounts.filter((a) => !isLocal(a.key) && !SYS.some((s) => a.key.startsWith(s))).map((a) => h('option', { value: a.key, selected: c.id ? a.key === c.account : a.key === acc }, a.label)));
    if (c.id && SYS.some((s) => c.account.startsWith(s))) { sel.disabled = true; sel.prepend(h('option', { value: c.account, selected: true }, c.account_label + ' (géré par l\'application)')); }
    d.replaceChildren(h('h2', {}, c.id ? 'Modifier le contact' : 'Nouveau contact'), h('div', { class: 'stack' }, name, ph, em, h('label', { class: 'f' }, c.id ? 'Emplacement de stockage' : 'Enregistrer dans', sel)),
      h('div', { class: 'actions' }, h('button', { onclick: () => d.close() }, 'Annuler'), h('button', { class: 'primary', onclick: async () => { try {
        const moving = c.id && !sel.disabled && sel.value !== (isLocal(c.account) ? '' : c.account);
        if (moving && !await ask('Changer l\'emplacement du contact ?', 'Le contact sera recopié dans « ' + sel.options[sel.selectedIndex].text + ' » puis supprimé de son emplacement actuel, seulement si la copie réussit. La photo et les groupes ne sont pas conservés.', 'Déplacer', true)) return;
        const r = await api('/api/ctc/save', { id: c.id, name: name.value, phones: ph.value.split('\n'), emails: em.value.split('\n'), account: sel.value });
        if (moving) { const m = await api('/api/ctc/move', { id: r.id, account: sel.value }); if (m.lost.length) toast('Non conservé : ' + m.lost.join(', ')); }
        d.close(); toast('Contact enregistré'); data = await api('/api/ctc'); draw(); } catch (e) { fail(e); } } }, 'Enregistrer'))); d.onclose = null; d.showModal(); };
  const del = async (c) => { if (!await ask('Supprimer ce contact ?', `« ${c.name || c.phones[0] || 'Sans nom'} » (${c.account_label}) sera supprimé du téléphone et de son compte synchronisé.`, 'Supprimer', true)) return;
    try { await api('/api/ctc/delete', { id: c.id }); toast('Contact supprimé'); data = await api('/api/ctc'); draw(); } catch (e) { fail(e); } };
  const sys = (c) => ['com.whatsapp', 'com.google.android.apps.tachyon', 'com.facebook', 'org.thoughtcrime', 'com.skype'].some((x) => c.account.startsWith(x));
  const sel = new Set(); let letter = ''; let lbar = h('div', {}); const mbtn = h('button', { class: 'primary', hidden: true }, '');
  const pkey = (n) => { const d = n.replace(/\D/g, ''); return d.length >= 9 ? d.slice(-9) : d; };
  const dups = () => {                                  // regroupe les contacts qui partagent un numéro, un e-mail ou le même nom
    const cs = data.contacts.filter((c) => !sys(c)), par = new Map(cs.map((c) => [c.id, c.id])); const root = (x) => { while (par.get(x) !== x) x = par.get(x); return x; };
    const seen = new Map(); const link = (k, id) => { if (!k) return; if (seen.has(k)) par.set(root(id), root(seen.get(k))); else seen.set(k, id); };
    cs.forEach((c) => { c.phones.forEach((p) => link('p' + pkey(p), c.id)); c.emails.forEach((e) => link('e' + e.toLowerCase(), c.id)); if (c.name) link('n' + c.name.trim().toLowerCase(), c.id); });
    const g = {}; cs.forEach((c) => (g[root(c.id)] = g[root(c.id)] || []).push(c)); return Object.values(g).filter((x) => x.length > 1);
  };
  const mergeDlg = () => { const chosen = data.contacts.filter((c) => sel.has(c.id)); if (chosen.length < 2) return toast('Sélectionnez au moins 2 contacts.', true);
    const d = $('#dlg'); let prim = chosen.reduce((m, c) => (c.phones.length + c.emails.length > m.phones.length + m.emails.length ? c : m), chosen[0]);
    const union = (k) => [...new Set(chosen.flatMap((c) => c[k]).map((v) => v.trim()))];
    const radios = chosen.map((c) => h('label', { class: 'item', style: 'cursor:pointer' }, h('input', { type: 'radio', name: 'prim', checked: c.id === prim.id, onchange: () => (prim = c) }),
      h('div', { class: 'grow' }, h('div', { class: 'name' }, c.name || '(sans nom)', ' ', h('span', { class: 'pill' }, c.account_label)), h('small', {}, [...c.phones, ...c.emails].join(' · ') || 'aucune coordonnée'))));
    d.replaceChildren(h('h2', {}, `Fusionner ${chosen.length} contacts`), h('p', {}, 'Choisissez le contact à conserver : il garde son nom, sa photo et son compte, et reçoit les numéros et e-mails des autres (sans doublon).'), h('div', { class: 'list' }, radios),
      h('div', { class: 'notice' }, `Résultat : ${union('phones').length} numéro(s) et ${union('emails').length} e-mail(s) au total. Les autres contacts seront supprimés (corbeille Google/Samsung pendant 30 jours si le compte le propose), mais seulement après vérification de la copie. Photo, groupes et notes des autres contacts ne sont pas conservés.`),
      h('div', { class: 'actions' }, h('button', { onclick: () => d.close() }, 'Annuler'), h('button', { class: 'danger', onclick: async () => { try { const r = await api('/api/ctc/merge', { primary: prim.id, others: chosen.filter((c) => c.id !== prim.id).map((c) => c.id) });
        d.close(); sel.clear(); toast(`Fusion faite : ${r.added} élément(s) ajouté(s), ${r.deleted} contact(s) supprimé(s)` + (r.skipped.length ? ' · non conservé : ' + r.skipped.join(', ') : ''), !!r.errors.length); data = await api('/api/ctc'); draw(); } catch (e) { fail(e); } } }, 'Fusionner'))); d.onclose = null; d.showModal(); };
  const dupDlg = () => { const g = dups(); const d = $('#dlg');
    d.replaceChildren(h('h2', {}, g.length ? `${g.length} groupe(s) de doublons possibles` : 'Aucun doublon trouvé'), h('p', {}, 'Contacts qui partagent le même numéro, la même adresse e-mail ou le même nom. WhatsApp et Meet sont ignorés.'),
      h('div', { class: 'list', style: 'max-height:55vh;overflow:auto' }, g.slice(0, 200).map((grp) => h('div', { class: 'item' }, h('div', { class: 'grow' }, grp.map((c) => h('div', { class: 'dupc' }, h('b', {}, c.name || '(sans nom)'), h('small', {}, c.account_label + ' · ' + ([...c.phones, ...c.emails].slice(0, 2).join(' · ') || 'aucune coordonnée'))))),
        h('button', { class: 'small primary', onclick: () => { sel.clear(); grp.forEach((c) => sel.add(c.id)); d.close(); draw(); mergeDlg(); } }, 'Fusionner')))), h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => d.close() }, 'Fermer'))); d.onclose = null; d.showModal(); };
  const draw = () => { const t = q.toLowerCase();
    accSel.replaceChildren(h('option', { value: '' }, `Tous les comptes (${data.contacts.length})`), ...data.accounts.map((a) => h('option', { value: a.key, selected: a.key === acc }, `${a.label} (${a.count})`)));
    const rows0 = data.contacts.filter((c) => (!acc || c.account === acc) && (!t || (c.name + ' ' + c.phones.join(' ') + ' ' + c.emails.join(' ')).toLowerCase().includes(t)));
    const rows = rows0.filter((c) => !letter || letterOf(c.name || c.phones[0] || '') === letter); if (letter && !rows.length) letter = '';
    lbar.replaceWith(lbar = letterBar(rows0.map((c) => c.name || c.phones[0] || ''), letter, (k) => { letter = k; draw(); }));
    cnt.textContent = rows.length + ' contact(s)'; mbtn.hidden = sel.size < 2; mbtn.textContent = `🔀 Fusionner la sélection (${sel.size})`;
    list.replaceChildren(...(rows.length ? rows.map((c) => h('div', { class: 'item' + (sel.has(c.id) ? ' sel' : '') }, h('input', { type: 'checkbox', 'aria-label': 'Sélectionner ' + (c.name || 'ce contact'), disabled: sys(c), title: sys(c) ? 'Géré par une application : non modifiable' : '', checked: sel.has(c.id), onchange: (e) => { e.target.checked ? sel.add(c.id) : sel.delete(c.id); draw(); } }),
      h('div', { class: 'avatar', 'aria-hidden': 'true' }, (c.name || '?')[0].toUpperCase()),
      h('div', { class: 'grow' }, h('div', { class: 'name' }, c.name || '(sans nom)', c.starred ? ' ⭐' : '', ' ', h('span', { class: 'pill' }, c.account_label)), h('div', {}, [...c.phones, ...c.emails].join(' · ')), tech('id ' + c.id)),
      h('button', { class: 'small', disabled: sys(c), onclick: () => edit(c) }, 'Modifier'), h('button', { class: 'small danger', disabled: sys(c), onclick: () => del(c) }, '🗑'))) : [h('div', { class: 'empty' }, 'Aucun contact.')])); };
  mbtn.onclick = mergeDlg;
  accSel.onchange = () => { acc = accSel.value; localStorage.setItem('cacc', acc); letter = ''; draw(); };
  body.append(h('p', { class: 'lead' }, 'Votre répertoire, par compte (Gmail, Samsung, téléphone…). Les modifications sont appliquées directement sur le téléphone et se synchronisent avec le compte.'),
    h('div', { class: 'row sticky' }, accSel, h('input', { type: 'search', placeholder: 'Rechercher un nom, numéro, e-mail…', 'aria-label': 'Rechercher', oninput: (e) => { q = e.target.value; draw(); }, style: 'flex:1;min-width:200px' }), cnt, h('button', { onclick: dupDlg }, '🔎 Doublons'), mbtn, h('button', { class: 'primary', onclick: () => edit() }, '➕ Nouveau')),
    lbar, list, h('div', { class: 'notice', style: 'margin-top:12px' }, 'Cochez au moins 2 contacts pour les fusionner. Selon le constructeur, Android peut refuser une modification : un message l\'indique et rien n\'est perdu.'));
  draw();
};

/* ======================= Root et bootloader (information seulement) ======================= */
PAGE.root = async (body) => {
  const r = await api('/api/root'); const row = (k, v, cls) => h('div', { class: 'item' }, h('div', { class: 'grow' }, h('div', { class: 'name' }, k)), h('span', { class: 'pill ' + (cls || '') }, v));
  const oem = r.oem_unlock_allowed === true ? 'Activé' : r.oem_unlock_allowed === false ? 'Désactivé' : 'Inconnu / absent';
  body.append(h('div', { class: 'notice' }, 'Page d\'information uniquement : Android Tools ne déverrouille rien et ne modifie rien. Rooter est une opération risquée, à faire seulement en connaissance de cause.'),
    h('div', { class: 'card', style: 'margin-top:14px' }, h('h2', {}, `${r.brand} ${r.model}`), h('div', { class: 'list' },
      row('Android', r.android + (r.patch ? ' · correctif ' + r.patch : '')), row('Root', r.rooted ? 'Déjà rooté' + (r.managers.length ? ' (' + r.managers.join(', ') + ')' : '') : 'Non rooté', r.rooted ? 'warn' : 'ok'),
      row('Bootloader', r.bootloader, r.bootloader === 'verrouillé' ? 'ok' : 'warn'), row('« Déverrouillage OEM » (options pour développeurs)', oem),
      r.samsung ? row('Knox (garantie Samsung)', r.knox_tripped === null ? 'Inconnu' : r.knox_tripped ? 'Déjà déclenché (0x1)' : 'Intact (0x0)', r.knox_tripped ? 'warn' : 'ok') : null)),
    h('div', { class: 'card', style: 'margin-top:14px' }, h('h2', {}, 'Ce que ça implique'),
      ...['Déverrouiller le bootloader efface toutes les données du téléphone (sauvegardez avant).', 'Certaines applications refusent de fonctionner sur un téléphone rooté ou déverrouillé : banque, paiement sans contact, France Identité, Netflix HD, certains jeux.',
        'Garantie : le constructeur peut la refuser. Sur Samsung, le déverrouillage déclenche Knox de façon définitive : Samsung Pay et Samsung Health peuvent cesser de fonctionner pour toujours.', 'Une mauvaise manipulation peut rendre le téléphone inutilisable (« brique »), et le root diminue la sécurité (applications malveillantes, mises à jour plus difficiles).',
        'Il n\'existe pas de méthode universelle : elle dépend du modèle, de la version d\'Android et parfois de l\'opérateur (certains modèles Samsung achetés chez un opérateur ne sont pas déverrouillables).'].map((t) => h('p', { style: 'color:var(--text)' }, '• ' + t))),
    h('div', { class: 'card', style: 'margin-top:14px' }, h('h2', {}, 'Si vous voulez vraiment le faire'),
      h('p', {}, 'Cherchez la procédure de votre modèle exact sur un forum reconnu (XDA) et suivez-la à la lettre, pas à pas, avec une sauvegarde complète. Rien de tout cela n\'est automatisé ici.'),
      h('a', { class: 'btn', target: '_blank', rel: 'noopener noreferrer', href: 'https://www.google.com/search?q=' + encodeURIComponent(`${r.brand} ${r.model} root bootloader xda`) }, '🔎 Chercher la procédure de mon modèle')));
};

/* ======================= Sécurité et vie privée ======================= */
PAGE.audit = async (body) => {
  const out = h('div', {}); const sel = h('select', { 'aria-label': 'Filtrer par autorisation' });
  const run = async (btn) => { btn.disabled = true; out.replaceChildren(h('div', { class: 'empty' }, h('span', { class: 'spin' }), ' Analyse des applications…'));
    try { const r = await api('/api/audit', {}); const draw = () => { const f = sel.value; const apps = r.apps.filter((a) => !f || a.perms.includes(f));
      out.replaceChildren(h('p', { class: 'lead' }, `${apps.length} application(s)${f ? ' ayant « ' + r.dangerous[f] + ' »' : ' avec des autorisations sensibles'}.`),
        h('div', { class: 'list card' }, apps.length ? apps.map((a) => h('div', { class: 'item', style: 'flex-wrap:wrap' }, h('div', { class: 'avatar', 'aria-hidden': 'true' }, a.name[0].toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'name' }, a.name, ' ', h('span', { class: 'pill ' + (a.risk >= 7 ? 'warn' : '') }, 'risque ' + (a.risk >= 7 ? 'élevé' : a.risk >= 4 ? 'moyen' : 'faible'))), h('div', { class: 'chips', style: 'margin-top:4px' }, a.labels.map((l) => h('span', { class: 'pill' }, l))), tech(a.pkg)),
          h('a', { class: 'btn small', href: '#apps/perms' }, 'Gérer'))) : [h('div', { class: 'empty' }, 'Rien à signaler 🎉')])); };
      sel.replaceChildren(h('option', { value: '' }, 'Toutes les autorisations'), ...Object.entries(r.dangerous).map(([k, v]) => h('option', { value: k }, 'Qui utilise : ' + v))); sel.onchange = draw; draw(); } catch (e) { out.replaceChildren(); fail(e); } finally { btn.disabled = false; } };
  const b = h('button', { class: 'primary', onclick: (e) => run(e.target) }, '🔍 Lancer l\'analyse');
  body.append(h('p', { class: 'lead' }, 'Repérez les applications qui peuvent utiliser la caméra, le micro, votre position, vos contacts ou vos SMS. Aucune donnée ne quitte votre PC.'), h('div', { class: 'row sticky' }, b, h('div', { style: 'min-width:260px' }, sel)), out);
};

/* ======================= Synchro photos, sauvegarde des réglages, composants ======================= */
const FILES0 = PAGE.files;
PAGE.files = async (body) => {
  const clean = await FILES0(body); const s = await api('/api/sync'); const en = h('input', { type: 'checkbox', role: 'switch', id: 'syn', checked: s.enabled, onchange: (e) => api('/api/sync/set', { enabled: e.target.checked }).then(() => toast(e.target.checked ? 'Synchronisation automatique activée' : 'Désactivée')).catch(fail) });
  body.prepend(h('div', { class: 'card', style: 'margin-bottom:16px' }, h('h2', {}, '🔄 Synchronisation des photos'), h('p', {}, `Copie uniquement les nouvelles photos vers ${s.dest}. ` + (s.last ? 'Dernière synchro : ' + s.last : '')),
    h('div', { class: 'switch' }, h('label', { for: 'syn' }, h('b', {}, 'Synchroniser automatiquement quand je branche le téléphone'), tech(s.folders.join(', '))), en),
    h('button', { class: 'primary', onclick: async () => { const { job } = await api('/api/sync/run', {}); trackJob(job, 'Synchronisation des photos', (r, a) => r.result && a.prepend(h('button', { onclick: () => api('/api/open_folder', { path: r.result }) }, '📂 Ouvrir'))); } }, 'Synchroniser maintenant')));
  return clean;
};
const SET0 = PAGE.settings;
PAGE.settings = async (body) => {
  const clean = await SET0(body); const file = h('input', { type: 'file', accept: '.json', hidden: true, onchange: async () => { try { const data = JSON.parse(await file.files[0].text()); const r = await api('/api/settings/diff', { data }); file.value = '';
    const d = $('#dlg'); const chk = r.diff.map((x) => h('label', { class: 'item' }, h('input', { type: 'checkbox', checked: false, 'data-id': x.id }), h('div', { class: 'grow' }, h('div', { class: 'name' }, x.id.split('/')[1]), tech(`${x.id} : ${x.current ?? '∅'} → ${x.other}`))));
    d.replaceChildren(h('h2', {}, `${r.total} différence(s)`), h('p', {}, 'Cochez ce que vous voulez appliquer à ce téléphone.'), h('div', { class: 'list', style: 'max-height:50vh;overflow:auto' }, chk.length ? chk : [h('div', { class: 'empty' }, 'Identique.')]),
      h('div', { class: 'actions' }, h('button', { onclick: () => d.close() }, 'Fermer'), h('button', { class: 'danger', onclick: async () => { const items = r.diff.filter((x) => d.querySelector(`[data-id="${CSS.escape(x.id)}"]`)?.checked); if (!items.length) return;
        d.close(); if (!await askStrong('Appliquer des réglages', `${items.length} réglage(s) vont être modifiés, certains peuvent être sensibles.`)) return; const a = await api('/api/settings/apply', { items }); toast(a.applied + ' réglage(s) appliqué(s)'); } }, 'Appliquer la sélection'))); d.onclose = null; d.showModal(); } catch (e) { fail(e); } } });
  body.prepend(h('div', { class: 'row', style: 'margin-bottom:12px' }, h('button', { onclick: async () => { try { const r = await fetch('/api/settings/export', { headers: { 'X-Token': TOKEN } }); if (!r.ok) throw new Error((await r.json()).error); const a = h('a', { href: URL.createObjectURL(await r.blob()), download: 'reglages_android.json' }); document.body.append(a); a.click(); a.remove(); } catch (e) { fail(e); } } }, '💾 Exporter tous les réglages'),
    h('button', { onclick: () => file.click() }, '🔀 Comparer avec un export…'), file));
  return clean;
};
const CONN0 = PAGE.connect;
PAGE.connect = async (body) => { await CONN0(body); const s = await api('/api/setup/status');
  body.append(h('div', { class: 'card', style: 'margin-top:16px' }, h('h2', {}, '🧰 Composants'), h('div', { class: 'list' }, s.components.map((c) => h('div', { class: 'item' }, h('div', { class: 'grow' }, h('div', { class: 'name' }, c.title), h('small', { class: 'tech', style: 'font-family:inherit' }, c.desc)), h('span', { class: 'pill ' + (c.installed ? 'ok' : 'warn') }, c.installed ? 'Installé' : 'Manquant')))),
    s.missing.length ? h('button', { class: 'primary', style: 'margin-top:10px', onclick: () => setupDialog(true) }, 'Installer les composants manquants') : null)); };

/* ======================= Palette de recherche (Ctrl+K) ======================= */
let paletteCache = null;
async function openPalette() {
  const d = $('#dlg'); const q = h('input', { type: 'search', placeholder: 'Que voulez-vous faire ? (page, action, profil…)', 'aria-label': 'Recherche globale' }); const list = h('div', { class: 'list', role: 'listbox', style: 'max-height:50vh;overflow:auto;margin-top:10px' });
  if (!paletteCache) { paletteCache = PAGES.filter(Boolean).map(([id, ic, t]) => ({ t: ic + ' ' + t, k: 'Page', run: () => (location.hash = '#' + id) }));
    try { const [rec, au] = await Promise.all([api('/api/recipes'), api('/api/auto')]);
      rec.forEach((r) => paletteCache.push({ t: r.icon + ' ' + r.title, k: 'Action', run: async () => { const { job } = await api('/api/recipe/run', { id: r.id }); trackJob(job, r.title); } }));
      au.profiles.forEach((p) => paletteCache.push({ t: p.icon + ' Profil ' + p.name, k: 'Profil', run: async () => { const { job } = await api('/api/auto/profile/run', { id: p.id }); trackJob(job, p.name); } }));
      (await api('/api/actions')).forEach((a) => paletteCache.push({ t: a.name, k: a.cat, hint: a.desc, run: () => { location.hash = '#adv'; toast('Ouvrez « ' + a.name + ' » dans Outils avancés'); } })); } catch (e) { /* hors connexion */ } }
  let idx = 0, shown = [];
  const draw = () => { const t = q.value.toLowerCase().split(' ').filter(Boolean); shown = paletteCache.filter((x) => t.every((w) => (x.t + ' ' + x.k + ' ' + (x.hint || '')).toLowerCase().includes(w))).slice(0, 30); idx = Math.min(idx, Math.max(0, shown.length - 1));
    list.replaceChildren(...shown.map((x, i) => h('button', { role: 'option', 'aria-selected': i === idx, class: 'item' + (i === idx ? ' sel' : ''), style: 'width:100%;text-align:left;border:0;border-radius:10px', onclick: () => go(x) }, h('div', { class: 'grow' }, x.t, tech(x.hint || '')), h('span', { class: 'pill' }, x.k)))); };
  const go = (x) => { d.close(); x.run(); };
  q.addEventListener('input', () => { idx = 0; draw(); });
  q.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { idx = Math.min(shown.length - 1, idx + 1); draw(); e.preventDefault(); } else if (e.key === 'ArrowUp') { idx = Math.max(0, idx - 1); draw(); e.preventDefault(); } else if (e.key === 'Enter' && shown[idx]) go(shown[idx]); });
  d.replaceChildren(h('h2', {}, '🔍 Recherche'), q, list); d.onclose = null; d.showModal(); draw(); q.focus();
}
document.addEventListener('keydown', (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openPalette(); } });

/* ======================= Démarrage ======================= */
boot();
setupDialog(false).catch(() => {});
