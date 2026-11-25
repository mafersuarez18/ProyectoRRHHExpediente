/* Marco común: encabezado, menú lateral, utilidades, animaciones, toasts y paneles. */
(function () {
  const D = window.DATA;
  const App = (window.App = {});

  /* ---------- Almacenamiento local (solo para simular el flujo de la demo) ---------- */
  App.store = {
    get(k, def) { try { const v = localStorage.getItem('rrhh_' + k); return v == null ? def : JSON.parse(v); } catch (e) { return def; } },
    set(k, v) { try { localStorage.setItem('rrhh_' + k, JSON.stringify(v)); } catch (e) {} },
    reset() { try { Object.keys(localStorage).filter(k => k.startsWith('rrhh_')).forEach(k => localStorage.removeItem(k)); } catch (e) {} }
  };

  // Aplica lo que se haya confirmado durante la demo
  if (App.store.get('rev_done', false)) {
    const m = D.empleados.find(e => e.id === 'IBM-0482');
    m.docs.matrimonio = 'ok'; m.hijos[0].doc = 'ok';
    if (App.store.get('ruta', false)) m.docs.rutagrama = 'ok';
  }
  App.bandejaDone = () => App.store.get('bandeja_done', []);
  App.bandejaPend = () => D.bandeja.filter(b => !App.bandejaDone().includes(b.id));

  /* ---------- Utilidades ---------- */
  App.esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  App.qs = k => new URLSearchParams(location.search).get(k);
  App.today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  App.parse = iso => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  App.fmt = iso => { const [y, m, d] = iso.split('-'); return `${d}/${m}/${y}`; };
  App.fmtD = d => d.toLocaleDateString('es-VE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  App.fromDMY = s => { const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec((s || '').trim()); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : null; };
  App.age = iso => { const b = App.parse(iso), t = App.today(); let a = t.getFullYear() - b.getFullYear(); if (t < new Date(t.getFullYear(), b.getMonth(), b.getDate())) a--; return a; };
  App.d21 = iso => { const b = App.parse(iso); return new Date(b.getFullYear() + 21, b.getMonth(), b.getDate()); };
  App.days21 = iso => Math.round((App.d21(iso) - App.today()) / 864e5);
  App.antig = iso => { const b = App.parse(iso), t = App.today(); let m = (t.getFullYear() - b.getFullYear()) * 12 + t.getMonth() - b.getMonth(); if (t.getDate() < b.getDate()) m--; return `${Math.floor(m / 12)}a ${m % 12}m`; };
  App.initials = n => { const p = n.split(' ').filter(Boolean); return (p[0][0] + (p.length >= 4 ? p[2][0] : p[p.length - 1][0])).toUpperCase(); };
  App.emp = id => D.empleados.find(e => e.id === id);
  App.tipo = k => D.tiposDocumento.find(t => t.key === k);
  App.casado = e => /^casad/i.test(e.civil);
  App.saludo = () => { const h = new Date().getHours(); return h < 12 ? 'Buenos días' : h < 19 ? 'Buenas tardes' : 'Buenas noches'; };
  App.hash = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };

  /* Estado del seguro de un hijo */
  App.kidState = iso => { const a = App.age(iso), d = App.days21(iso); return a >= 21 ? 'mayor' : d <= 90 ? 'pronto' : 'menor'; };
  App.kidTag = iso => {
    const s = App.kidState(iso), d = App.days21(iso);
    if (s === 'mayor') return '<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-cg-20 text-cg-70 text-[11px] font-semibold"><span class="ms text-[13px]">person</span>21 años o más</span>';
    if (s === 'pronto') return `<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-wr-bg text-wr-tx text-[11px] font-semibold"><span class="ms text-[13px]">schedule</span>Cumple 21 en ${d} días</span>`;
    return '<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-ok-bg text-ok-tx text-[11px] font-semibold"><span class="ms text-[13px]">verified</span>Menor de 21</span>';
  };

  /* Estado documental de un empleado */
  App.stats = e => {
    const items = [];
    ['contrato', 'cedula', 'ivss', 'riesgo', 'rutagrama', 'vida'].forEach(k => items.push({ key: k, label: App.tipo(k).nombre, icon: App.tipo(k).icon, st: e.docs[k] || 'falta' }));
    if (App.casado(e)) items.push({ key: 'matrimonio', label: 'Acta de matrimonio', icon: 'favorite', st: e.docs.matrimonio || 'falta' });
    e.hijos.forEach((h, i) => items.push({ key: 'hijos', idx: i, label: 'Partida / CI · ' + h.nombre.split(' ').slice(0, 2).join(' '), icon: 'family_restroom', st: h.doc }));
    const ok = items.filter(i => i.st === 'ok').length;
    return { items, ok, total: items.length, pct: Math.round(ok / items.length * 100), faltan: items.filter(i => i.st === 'falta'), rev: items.filter(i => i.st === 'rev') };
  };
  App.cell = (e, k) => {
    if (k === 'matrimonio') return App.casado(e) ? (e.docs.matrimonio || 'falta') : 'na';
    if (k === 'hijos') { if (!e.hijos.length) return 'na'; const s = e.hijos.map(h => h.doc); return s.includes('falta') ? 'falta' : s.includes('rev') ? 'rev' : 'ok'; }
    return e.docs[k] || 'falta';
  };
  const CH = { ok: ['Cargado', 'bg-ok-bg text-ok-tx', 'check_circle'], rev: ['Por revisar', 'bg-wr-bg text-wr-tx', 'schedule'], falta: ['Falta', 'bg-er-bg text-er-tx', 'cancel'], na: ['No aplica', 'bg-cg-10 text-cg-60', 'remove'] };
  App.chip = st => { const c = CH[st]; return `<span class="inline-flex items-center gap-1 px-2 py-0.5 ${c[1]} text-[11px] font-semibold uppercase tracking-wide"><span class="ms text-[13px]">${c[2]}</span>${c[0]}</span>`; };
  App.pctColor = p => p >= 100 ? '#24a148' : p >= 70 ? '#f1c21b' : '#da1e28';
  App.confChip = c => c >= 90 ? `<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-ok-bg text-ok-tx mono text-[11px] font-semibold"><span class="ms text-[13px]">verified</span>ALTA ${c}%</span>`
    : c >= 60 ? `<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-wr-bg text-wr-tx mono text-[11px] font-semibold"><span class="ms text-[13px]">rule</span>MEDIA ${c}%</span>`
    : `<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-er-bg text-er-tx mono text-[11px] font-semibold"><span class="ms text-[13px]">help</span>NO RECONOCIDO ${c}%</span>`;

  /* Anillo de progreso */
  App.ring = (pct, size = 64, sw = 6, color = '#0f62fe', label = pct + '%', cls = 'text-base') => {
    const r = (size - sw) / 2, c = 2 * Math.PI * r;
    return `<div class="relative shrink-0" style="width:${size}px;height:${size}px"><svg width="${size}" height="${size}" class="-rotate-90"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#e0e0e0" stroke-width="${sw}"/><circle class="ring-fg" data-pct="${pct}" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${color}" stroke-width="${sw}" style="stroke-dasharray:${c};stroke-dashoffset:${c}"/></svg><span class="absolute inset-0 flex items-center justify-center font-semibold ${cls}">${label}</span></div>`;
  };

  /* Bonos de un empleado (ejemplo generado) */
  App.bonosDe = e => {
    const out = [], y0 = Math.max(2018, +e.ingreso.slice(0, 4));
    for (let y = y0; y <= 2026; y++) {
      if (y === 2021) { out.push({ anio: y, pendiente: true }); continue; }
      const h = App.hash(e.id + y);
      out.push({ anio: y, tipo: 'Bono vacacional', fecha: `${y}-07-15`, pag: `Bonos_${y}.pdf · pág. ${(h % 60) + 3}` });
      if (y < 2026) out.push({ anio: y, tipo: 'Bono de fin de año', fecha: `${y}-12-10`, pag: `Bonos_${y}_B.pdf · pág. ${(h % 45) + 2}` });
      if (y === 2023 || y === 2025) out.push({ anio: y, tipo: 'Bono de productividad', fecha: `${y}-03-30`, pag: `Bonos_${y}_C.pdf · pág. ${(h % 20) + 1}` });
    }
    return out;
  };

  /* ---------- Página escaneada simulada ---------- */
  const TIT = {
    contrato: ['IBM de Venezuela', 'CONTRATO INDIVIDUAL DE TRABAJO'],
    cedula: ['República Bolivariana de Venezuela', 'CÉDULA DE IDENTIDAD'],
    ivss: ['Instituto Venezolano de los Seguros Sociales', 'REGISTRO DE ASEGURADO · FORMA 14-02'],
    riesgo: ['Seguridad y Salud Laboral', 'NOTIFICACIÓN DE RIESGOS'],
    rutagrama: ['Seguridad y Salud Laboral', 'RUTAGRAMA'],
    vida: ['Póliza colectiva', 'SEGURO DE VIDA · BENEFICIARIOS'],
    matrimonio: ['Registro Civil', 'ACTA DE MATRIMONIO'],
    hijos: ['Registro Civil', 'ACTA DE NACIMIENTO'],
    null: ['', '']
  };
  const W = [92, 100, 86, 97, 74, 100, 90, 63, 95, 88, 100, 70, 84, 96, 58];
  const lines = (n, off = 0, h = 6, gap = 7) => Array.from({ length: n }, (_, i) => `<div class="bg-cg-30/70" style="height:${h}px;margin-bottom:${gap}px;width:${W[(i + off) % W.length]}%"></div>`).join('');
  App.mockPage = (tipo, fields = [], opt = {}) => {
    const t = TIT[tipo] || TIT.null, hl = opt.highlight !== false;
    const box = (f, i) => `<div class="relative ${hl ? 'border-2 border-ib-60 bg-ib-60/10' : 'border-2 border-transparent'} px-2 py-1.5 my-3 transition-colors">
        ${hl ? `<span class="absolute -top-2.5 left-2 bg-ib-60 text-white mono text-[9px] px-1">${App.esc(f[0])}</span>` : ''}
        <span class="mono text-[12px] font-semibold text-cg-100">${App.esc(f[1])}</span></div>`;
    let body;
    if (!tipo) body = `<div class="pt-10">${Array.from({ length: 9 }, (_, i) => `<svg viewBox="0 0 300 14" class="w-full h-4 mb-3 opacity-60"><path d="M2 ${7 + (i % 3)} q 12 -${4 + i % 4} 24 0 t 24 0 t 24 0 t 24 0 t 24 0 t 24 0 t 24 0 t 24 ${i % 2 ? 2 : -2} t 24 0 t 24 0" stroke="#393939" fill="none" stroke-width="1.3"/></svg>`).join('')}</div>`;
    else if (tipo === 'rutagrama') body = `${lines(3)}<svg viewBox="0 0 300 170" class="w-full my-3 border border-cg-30"><g stroke="#c6c6c6"><path d="M0 40h300M0 95h300M0 140h300M60 0v170M150 0v170M235 0v170"/></g><path d="M30 140 L60 140 L60 95 L150 95 L150 40 L250 40" stroke="#0f62fe" stroke-width="3" fill="none" stroke-dasharray="6 4"/><circle cx="30" cy="140" r="6" fill="#da1e28"/><circle cx="250" cy="40" r="6" fill="#24a148"/><text x="14" y="160" font-size="9" fill="#525252">Domicilio</text><text x="226" y="30" font-size="9" fill="#525252">Empresa</text></svg>${fields.map(box).join('')}${lines(2, 4)}`;
    else if (tipo === 'cedula') body = `<div class="border border-cg-30 p-3 flex gap-3 mt-4"><div class="w-20 h-24 bg-cg-20 flex items-center justify-center"><span class="ms text-cg-50 text-[40px]">person</span></div><div class="flex-1">${fields.map(box).join('')}${lines(2, 3, 5, 5)}</div></div>${lines(3, 6)}`;
    else body = `${lines(4)}${fields.slice(0, 1).map(box).join('')}${lines(5, 4)}${fields.slice(1).map(box).join('')}${lines(4, 9)}`;
    return `<div class="bg-[#fcfbf8] shadow-2xl text-cg-100 relative ${opt.cls || 'w-full max-w-[520px] min-h-[680px] p-8'}" style="${opt.rot ? `transform:rotate(${opt.rot}deg)` : ''}">
      ${t[0] ? `<div class="text-center mb-5"><div class="mono text-[9px] tracking-[.2em] uppercase text-cg-60">${t[0]}</div><div class="font-bold text-[15px] tracking-tight mt-1">${t[1]}</div></div>` : ''}
      ${body}
      ${tipo ? `<div class="flex justify-between items-end mt-8"><div class="w-28 border-b border-dashed border-cg-50 h-8"></div><div class="w-16 h-16 rounded-full border-2 border-ib-60/40 rotate-[-12deg]"></div><div class="w-28 border-b border-dashed border-cg-50 h-8"></div></div>` : ''}
      ${opt.pg ? `<div class="absolute bottom-2 right-3 mono text-[10px] text-cg-50">${opt.pg}</div>` : ''}
    </div>`;
  };
  App.thumb = (tipo, cls = 'w-16 h-20') => `<div class="${cls} bg-white border border-cg-20 p-1.5 overflow-hidden shrink-0">${tipo !== null && tipo !== undefined ? `<div class="h-1.5 w-2/3 mx-auto bg-cg-60 mb-1.5"></div>` : ''}${Array.from({ length: 7 }, (_, i) => `<div class="bg-cg-30" style="height:2px;margin-bottom:3px;width:${W[i]}%"></div>`).join('')}</div>`;

  /* ---------- Toasts ---------- */
  App.toast = (msg, type = 'ok', sub = '') => {
    let w = document.querySelector('.toast-wrap');
    if (!w) { w = document.createElement('div'); w.className = 'toast-wrap'; document.body.appendChild(w); }
    const col = { ok: ['#24a148', 'check_circle'], info: ['#0f62fe', 'info'], wr: ['#f1c21b', 'warning'], er: ['#da1e28', 'error'] }[type];
    const el = document.createElement('div');
    el.className = 'toast bg-white shadow-lg w-80 flex gap-3 items-start px-4 py-3';
    el.style.borderLeft = `4px solid ${col[0]}`;
    el.innerHTML = `<span class="ms fill" style="color:${col[0]}">${col[1]}</span><div class="flex-1"><div class="text-sm font-semibold">${msg}</div>${sub ? `<div class="text-xs text-cg-70 mt-0.5">${sub}</div>` : ''}</div>`;
    w.appendChild(el);
    setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 250); }, 3800);
  };

  /* ---------- Panel lateral ---------- */
  App.drawer = (title, body, foot = '', width = 'max-w-xl') => {
    App.closeDrawer();
    const ov = document.createElement('div');
    ov.id = 'drawer-ov';
    ov.className = 'overlay fixed inset-0 bg-cg-100/50 z-[60]';
    ov.innerHTML = `<aside class="drawer fixed inset-y-0 right-0 w-full ${width} bg-white shadow-2xl flex flex-col">
      <div class="h-14 px-5 bg-cg-100 text-white flex items-center justify-between shrink-0"><h2 class="font-semibold">${title}</h2><button data-close class="p-1 hover:bg-cg-80"><span class="ms">close</span></button></div>
      <div class="flex-1 overflow-y-auto p-5" id="drawer-body">${body}</div>
      ${foot ? `<div class="p-4 bg-cg-10 border-t border-cg-20 flex justify-end gap-2 shrink-0">${foot}</div>` : ''}
    </aside>`;
    document.body.appendChild(ov);
    ov.addEventListener('click', e => { if (e.target === ov || e.target.closest('[data-close]')) App.closeDrawer(); });
    requestAnimationFrame(() => { ov.classList.add('open'); ov.firstElementChild.classList.add('open'); });
    return ov;
  };
  App.closeDrawer = () => { const ov = document.getElementById('drawer-ov'); if (!ov) return; ov.classList.remove('open'); ov.firstElementChild.classList.remove('open'); setTimeout(() => ov.remove(), 260); };

  /* ---------- Visor de documento (modal) ---------- */
  App.openDoc = (tipo, titulo, fields = [], meta = '') => {
    const ov = document.createElement('div');
    ov.className = 'overlay fixed inset-0 bg-cg-100/80 z-[70] flex flex-col';
    ov.innerHTML = `<div class="h-12 bg-cg-100 text-white flex items-center justify-between px-4 shrink-0">
        <div class="flex items-center gap-3"><span class="ms text-ib-40">picture_as_pdf</span><span class="font-semibold text-sm">${App.esc(titulo)}</span><span class="mono text-xs text-cg-30">${App.esc(meta)}</span></div>
        <div class="flex items-center gap-1"><button data-z="1" class="p-1.5 hover:bg-cg-80" title="Acercar"><span class="ms">zoom_in</span></button><button data-z="-1" class="p-1.5 hover:bg-cg-80" title="Alejar"><span class="ms">zoom_out</span></button><button data-dl class="p-1.5 hover:bg-cg-80" title="Descargar"><span class="ms">download</span></button><span class="w-px h-5 bg-cg-70 mx-1"></span><button data-close class="p-1.5 hover:bg-cg-80"><span class="ms">close</span></button></div></div>
      <div class="flex-1 overflow-auto flex items-start justify-center p-8"><div id="docz" class="transition-transform origin-top">${App.mockPage(tipo, fields, { highlight: false, pg: 'Pág. 1' })}</div></div>`;
    document.body.appendChild(ov);
    let z = 1;
    ov.addEventListener('click', e => {
      if (e.target.closest('[data-close]') || e.target === ov) { ov.classList.remove('open'); setTimeout(() => ov.remove(), 200); }
      const zb = e.target.closest('[data-z]'); if (zb) { z = Math.min(1.8, Math.max(.6, z + .15 * +zb.dataset.z)); ov.querySelector('#docz').style.transform = `scale(${z})`; }
      if (e.target.closest('[data-dl]')) App.toast('Descarga preparada', 'info', 'En el sistema real se descargará el PDF original con marca de agua.');
    });
    requestAnimationFrame(() => ov.classList.add('open'));
  };
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { App.closeDrawer(); document.querySelectorAll('.overlay.open').forEach(o => { if (o.id !== 'drawer-ov') { o.classList.remove('open'); setTimeout(() => o.remove(), 200); } }); } });

  /* ---------- Animaciones ---------- */
  App.animate = (root = document) => {
    root.querySelectorAll('.anim:not(.in)').forEach((el, i) => { el.style.animationDelay = Math.min(i * 45, 600) + 'ms'; el.classList.add('in'); });
    root.querySelectorAll('[data-count]:not([data-done])').forEach(el => {
      el.dataset.done = 1;
      const to = +el.dataset.count, t0 = performance.now(), dur = 1000;
      const step = t => { const p = Math.min((t - t0) / dur, 1); el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3))) + (el.dataset.suffix || ''); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    });
    setTimeout(() => {
      root.querySelectorAll('[data-w]').forEach(el => el.style.width = el.dataset.w + '%');
      root.querySelectorAll('.ring-fg[data-pct]').forEach(el => { const r = +el.getAttribute('r'), c = 2 * Math.PI * r; el.style.strokeDashoffset = c * (1 - el.dataset.pct / 100); });
    }, 120);
  };

  /* ---------- Encabezado y menú ---------- */
  App.updateBadge = () => { const n = App.bandejaPend().length; document.querySelectorAll('[data-badge]').forEach(b => { b.textContent = n; b.hidden = n === 0; }); };
  App.buildShell = () => {
    const page = document.body.dataset.page;
    const active = { expediente: 'empleados', adjuntar: 'empleados', revision: 'empleados' }[page] || page;
    const NAV = [
      ['inicio', 'Inicio', 'dashboard', 'inicio.html'],
      ['empleados', 'Empleados', 'group', 'empleados.html'],
      ['bonos', 'Bonos', 'payments', 'bonos.html'],
      ['indicadores', 'Indicadores de seguro', 'health_and_safety', 'indicadores.html'],
      ['faltantes', 'Documentos faltantes', 'assignment_late', 'faltantes.html'],
      ['bandeja', 'Bandeja de revisión', 'fact_check', 'bandeja.html'],
      ['configuracion', 'Configuración', 'settings', 'configuracion.html']
    ];
    const u = D.usuario;
    const header = `<header class="fixed top-0 inset-x-0 h-12 bg-cg-100 text-white z-50 flex items-center gap-4 px-4">
      <a href="inicio.html" class="flex items-center gap-2 shrink-0"><span class="ms text-ib-40">folder_managed</span><span class="font-semibold text-sm">Expedientes RRHH</span><span class="text-cg-60">|</span><span class="text-sm text-cg-30">IBM Venezuela</span></a>
      <span class="hidden xl:inline-flex items-center gap-1.5 px-2 py-0.5 bg-[#1f3024] text-[#42be65] text-[11px] font-medium" title="La base de datos y los archivos se guardan en un servidor interno. No se usa la nube."><span class="ms text-[14px]">lock</span>Datos almacenados localmente</span>
      <form id="gsearch" class="flex-1 max-w-xl mx-auto hidden md:block"><div class="relative"><span class="ms absolute left-2 top-1.5 text-cg-50 text-[18px]">search</span><input name="q" class="w-full h-8 pl-8 pr-3 bg-cg-90 text-white placeholder:text-cg-50 text-sm border-0" placeholder="Buscar por nombre, cédula o N° de empleado…" autocomplete="off"/></div></form>
      <div class="flex items-center gap-3 ml-auto">
        <a href="bandeja.html" class="relative p-1 hover:bg-cg-80" title="Pendientes de revisión"><span class="ms">notifications</span><span data-badge class="absolute -top-0.5 -right-0.5 bg-er text-white text-[10px] font-bold min-w-[16px] h-4 px-1 flex items-center justify-center"></span></a>
        <div class="hidden sm:flex flex-col text-right leading-tight"><span class="text-xs font-medium">${u.nombre}</span><span class="text-[11px] text-cg-50">${u.rol}</span></div>
        <a href="index.html" class="w-8 h-8 rounded-full bg-ib-60 flex items-center justify-center text-xs font-semibold" title="Cerrar sesión">${App.initials(u.nombre)}</a>
      </div></header>`;
    const aside = `<aside class="fixed left-0 top-12 bottom-0 w-60 bg-white border-r border-cg-20 z-40 hidden lg:flex flex-col justify-between">
      <nav class="py-3 flex flex-col">${NAV.map(n => `<a href="${n[3]}" class="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors ${n[0] === active ? 'bg-ib-60 text-white font-semibold' : 'text-cg-70 hover:bg-cg-10 hover:text-cg-100'}"><span class="ms text-[19px]">${n[2]}</span><span class="flex-1">${n[1]}</span>${n[0] === 'bandeja' ? `<span data-badge class="${n[0] === active ? 'bg-white text-ib-60' : 'bg-er text-white'} text-[11px] font-bold px-1.5"></span>` : ''}</a>`).join('')}</nav>
      <div class="p-4 border-t border-cg-20 text-[11px] text-cg-60 space-y-1"><div class="flex items-center gap-1.5 text-ok-tx font-medium"><span class="ms text-[15px]">dns</span>Servidor interno · Sin nube</div><div class="mono">Prototipo v0.1</div></div></aside>`;
    document.body.insertAdjacentHTML('afterbegin', header + aside);
    const main = document.getElementById('main');
    if (main) main.classList.add('lg:ml-60', 'pt-12', 'min-h-screen');
    document.getElementById('gsearch').addEventListener('submit', e => { e.preventDefault(); const q = e.target.q.value.trim(); location.href = 'empleados.html' + (q ? '?q=' + encodeURIComponent(q) : ''); });
    App.updateBadge();
  };

  /* Selector de empleado para "Adjuntar documentos" */
  App.pickEmployee = () => {
    const list = q => D.empleados.filter(e => !q || (e.nombre + e.ci + e.id).toLowerCase().includes(q.toLowerCase())).map(e => `<a href="adjuntar.html?id=${e.id}" class="flex items-center gap-3 p-3 hover:bg-cg-10 border-b border-cg-20"><div class="w-9 h-9 bg-ib-10 text-ib-70 flex items-center justify-center text-xs font-bold">${App.initials(e.nombre)}</div><div class="flex-1"><div class="text-sm font-medium">${e.nombre}</div><div class="mono text-xs text-cg-60">${e.ci} · ${e.id}</div></div><span class="ms text-cg-50">chevron_right</span></a>`).join('');
    const ov = App.drawer('Adjuntar documentos · Elegir empleado', `<p class="text-sm text-cg-70 mb-3">Los documentos se cargan siempre desde el expediente de un empleado.</p><input id="pk" class="w-full h-10 px-3 bg-cg-10 text-sm mb-3" placeholder="Buscar por nombre, cédula o N° de empleado…"/><div id="pkl">${list('')}</div>`);
    const i = ov.querySelector('#pk'); i.focus(); i.addEventListener('input', () => ov.querySelector('#pkl').innerHTML = list(i.value));
  };

  if (document.body.dataset.shell !== 'none') App.buildShell();
  window.addEventListener('DOMContentLoaded', () => App.animate());
})();
