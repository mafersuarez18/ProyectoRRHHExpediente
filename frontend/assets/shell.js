/* Marco común: encabezado, menú lateral, utilidades, animaciones, toasts y paneles. */
(function () {
  const App = (window.App = {});
  let D = null; // datos cargados desde /api/bootstrap

  /* ---------- Sesión y API ---------- */
  const TK = 'rrhh_token';
  App.token = () => { try { return localStorage.getItem(TK); } catch (e) { return null; } };
  App.setToken = t => { try { t ? localStorage.setItem(TK, t) : localStorage.removeItem(TK); } catch (e) {} };
  App.salir = () => { App.setToken(null); location.href = 'index.html'; };

  /** Llama a la API. opts: {method, body (objeto → JSON), form (FormData), raw (devuelve Response), quiet} */
  App.api = async (path, opts = {}) => {
    const headers = {};
    const t = App.token(); if (t) headers.Authorization = 'Bearer ' + t;
    let body;
    if (opts.form) body = opts.form;
    else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body); }
    let r;
    try { r = await fetch(path, { method: opts.method || (body ? 'POST' : 'GET'), headers, body }); }
    catch (e) { if (!opts.quiet) App.toast('No hay conexión con el servidor', 'er', 'Verifique que el servicio esté encendido.'); throw e; }
    if (r.status === 401 && !path.startsWith('/api/auth/login')) { App.salir(); throw Object.assign(new Error('Sesión vencida'), { status: 401 }); }
    if (!r.ok) {
      let msg = 'Error ' + r.status, detail = null;
      try { const j = await r.json(); detail = j.detail; msg = typeof j.detail === 'string' ? j.detail : j.detail && j.detail.mensaje ? j.detail.mensaje : (j.detail || []).map(d => d.msg).join(' · ') || msg; } catch (e) {}
      if (!opts.quiet) App.toast(msg, 'er');
      throw Object.assign(new Error(msg), { status: r.status, detail });
    }
    if (opts.raw) return r;
    return r.status === 204 ? null : r.json();
  };
  /** URL con token para <img>/<iframe>, que no pueden enviar encabezados */
  App.url = path => path + (path.includes('?') ? '&' : '?') + 't=' + encodeURIComponent(App.token() || '');
  /** Descarga un archivo de la API con el nombre que envía el servidor */
  App.download = async (path, nombre) => {
    const r = await App.api(path, { raw: true });
    const m = /filename="?([^";]+)"?/.exec(r.headers.get('Content-Disposition') || '');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob()); a.download = m ? m[1] : nombre || 'archivo';
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  };

  /** Carga los datos del sistema, dibuja el marco y ejecuta la pantalla */
  App.ready = fn => {
    if (!App.token()) { App.salir(); return; }
    (async () => {
      try { D = window.DATA = await App.api('/api/bootstrap'); }
      catch (e) { if (e.status !== 401) document.body.insertAdjacentHTML('afterbegin', '<div class="p-6 text-er-tx">No se pudieron cargar los datos. Recargue la página.</div>'); return; }
      App.buildShell();
      try { await fn(D); } finally { App.animate(); }
    })();
  };
  /** Vuelve a pedir los datos (después de guardar algo) */
  App.reload = async () => { D = window.DATA = await App.api('/api/bootstrap'); App.updateBadge(); return D; };

  /* ---------- Utilidades ---------- */
  App.esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  App.qs = k => new URLSearchParams(location.search).get(k);
  App.today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  App.parse = iso => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
  App.fmt = iso => { if (!iso) return '—'; const [y, m, d] = iso.split('-'); return `${d}/${m}/${y}`; };
  App.fmtD = d => d.toLocaleDateString('es-VE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  App.fromDMY = s => { const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec((s || '').trim()); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : null; };
  /** Acciones y bonos: basta el año (aaaa) o la fecha completa (dd/mm/aaaa) */
  /** Bonos: solo el año (aaaa). anioDe saca el año de "2019" o de "15/07/2019" */
  App.soloAnio = s => { const v = (s || '').trim(); return /^\d{4}$/.test(v) && +v >= 1950 && +v <= new Date().getFullYear() + 1; };
  App.anioDe = s => { const m = String(s || '').match(/\b(19[5-9]\d|20\d\d)\b/); return m ? m[1] : ''; };
  App.anioOFecha = s => { const v = (s || '').trim(), y = new Date().getFullYear(); return /^\d{4}$/.test(v) ? +v >= 1950 && +v <= y + 1 : !!App.fromDMY(v); };
  App.age = iso => { const b = App.parse(iso), t = App.today(); let a = t.getFullYear() - b.getFullYear(); if (t < new Date(t.getFullYear(), b.getMonth(), b.getDate())) a--; return a; };
  App.d21 = iso => { const b = App.parse(iso); return new Date(b.getFullYear() + 23, b.getMonth(), b.getDate()); };
  App.days21 = iso => Math.round((App.d21(iso) - App.today()) / 864e5);
  App.antig = iso => { if (!iso) return '—'; const b = App.parse(iso), t = App.today(); let m = (t.getFullYear() - b.getFullYear()) * 12 + t.getMonth() - b.getMonth(); if (t.getDate() < b.getDate()) m--; return `${Math.floor(m / 12)}a ${m % 12}m`; };
  App.initials = n => { const p = n.split(' ').filter(Boolean); return (p[0][0] + (p.length >= 4 ? p[2][0] : p[p.length - 1][0])).toUpperCase(); };
  App.sinNum = e => /^SN-/.test(e.id);
  /** N° de empleado para mostrar (los provisionales se ven como "Sin N°") */
  App.num = e => App.sinNum(e) ? 'Sin N°' : e.id;
  App.emp = id => D.empleados.find(e => e.id === id);
  /** Texto en minúsculas y sin acentos, para comparar ("María" = "maria") */
  App.norm = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  /** ¿El texto contiene todas las palabras buscadas? Sin importar acentos, orden ni puntos de la cédula. */
  App.coincide = (texto, q) => {
    const t = App.norm(texto), dig = String(texto).replace(/\D/g, '');
    return App.norm(q).split(/\s+/).filter(Boolean).every(w => t.includes(w) || (/\d/.test(w) && w.replace(/\D/g, '').length >= 3 && dig.includes(w.replace(/\D/g, ''))));
  };
  /* ---------- ¿Ya está registrado? Parecidos por nombre, cédula o N° (para no registrar dos veces) ---------- */
  const VACIAS = new Set(['de', 'del', 'la', 'las', 'los', 'y', 'e']);
  const palabras = n => App.norm(n).split(/[^a-zñ]+/).filter(p => p.length >= 2 && !VACIAS.has(p));
  const distancia = (a, b) => { // Levenshtein (nombres cortos)
    const d = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) { let prev = d[0]; d[0] = i; for (let j = 1; j <= b.length; j++) { const t = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = t; } }
    return d[b.length];
  };
  const igualPalabra = (a, b) => a === b || (a.length >= 4 && b.length >= 4 && (a.startsWith(b) || b.startsWith(a) || distancia(a, b) <= (Math.min(a.length, b.length) >= 7 ? 2 : 1)));
  const digitos = s => String(s || '').replace(/\D/g, '');
  /** [{e, motivo, nota}] de empleados registrados que podrían ser la misma persona.
   *  Mientras se escribe (por defecto) basta con un nombre o apellido, y la última palabra cuenta aunque esté a medias.
   *  estricto = datos ya completos (p. ej. leídos de un documento): hacen falta dos palabras en común. */
  App.similares = ({ nombre = '', cedula = '', id = '' } = {}, lista = D.empleados, { estricto = false } = {}) => {
    const A = palabras(nombre), ci = digitos(cedula), num = App.norm(id).trim();
    const ultima = estricto ? -1 : A.length - 1;
    return lista.map(e => {
      if (ci.length >= 6 && digitos(e.ci) === ci) return { e, nota: 100, motivo: 'misma cédula' };
      if (num && App.norm(e.id) === num) return { e, nota: 99, motivo: 'mismo N° de empleado' };
      const B = palabras(e.nombre);
      if (!A.length || !B.length) return null;
      const iguales = A.filter((a, k) => B.some(b => igualPalabra(a, b) || (k === ultima && a.length >= 3 && b.startsWith(a)))).length;
      const nota = Math.round(iguales / Math.max(A.length, B.length) * 90);
      const basta = estricto ? iguales >= 2 && iguales / Math.min(A.length, B.length) >= 0.5
        : A.length === 1 ? iguales === 1 && A[0].length >= 3 : iguales >= 2 || iguales / A.length >= 0.5;
      return basta ? { e, nota, motivo: iguales === Math.max(A.length, B.length) ? 'mismo nombre' : 'nombre parecido' } : null;
    }).filter(Boolean).sort((x, y) => y.nota - x.nota || x.e.nombre.localeCompare(y.e.nombre)).slice(0, 5);
  };
  /** Aviso en vivo bajo un formulario de registro. accion = {texto, icono, alElegir(emp)} (opcional: si no, solo enlaza al expediente) */
  App.avisoExistentes = (form, caja, accion = null) => {
    const campo = n => form.querySelector(`[name="${n}"]`);
    const pintar = () => {
      const ms = App.similares({ nombre: (campo('nombre') || {}).value, cedula: (campo('cedula') || {}).value, id: (campo('id') || {}).value });
      caja.innerHTML = ms.length ? `<div class="bg-wr-bg p-3 text-sm"><div class="font-semibold text-wr-tx flex items-center gap-1.5 mb-2"><span class="ms text-[18px]">group</span>¿Ya está registrado? ${ms.length === 1 ? 'Hay un empleado' : `Hay ${ms.length} empleados`} con datos parecidos</div>
        <div class="space-y-1.5">${ms.map(({ e, motivo }) => `<div class="flex items-center gap-2 flex-wrap bg-white px-2.5 py-2"><div class="flex-1 min-w-[10rem]"><div class="font-medium text-sm">${App.esc(e.nombre)}</div><div class="text-[11px] text-cg-60"><span class="mono">${App.esc(e.ci || 'sin cédula')}</span> · <span class="mono">${App.esc(App.num ? App.num(e) : e.id)}</span> · ${motivo}</div></div>
          <a href="expediente.html?id=${encodeURIComponent(e.id)}" target="_blank" rel="noopener" class="text-xs text-ib-60 hover:underline">Ver expediente</a>${accion ? `<button type="button" data-existente="${App.esc(e.id)}" class="h-8 px-3 bg-ib-60 hover:bg-ib-hover text-white text-xs font-semibold inline-flex items-center gap-1"><span class="ms text-[15px]">${accion.icono || 'link'}</span>${accion.texto}</button>` : ''}</div>`).join('')}</div>
        <p class="text-[11px] text-cg-70 mt-2">Si es la misma persona, no la registre otra vez${accion ? ': use el botón de arriba' : ''}.</p></div>` : '';
    };
    let t; form.addEventListener('input', () => { clearTimeout(t); t = setTimeout(pintar, 200); });
    if (accion) caja.addEventListener('click', ev => { const b = ev.target.closest('[data-existente]'); if (b) { b.disabled = true; Promise.resolve(accion.alElegir(App.emp(b.dataset.existente))).finally(() => { b.disabled = false; }); } });
    pintar();
    return pintar;
  };
  App.buscarEmp = (q, lista = D.empleados) => lista.filter(e => !q || App.coincide(`${e.nombre} ${e.ci} ${e.id} ${e.cargo} ${e.area}`, q));
  App.tipo = k => D.tiposDocumento.find(t => t.key === k);
  App.casado = e => /^(casad|concub)/i.test(e.civil) || !!e.conyuge;
  App.saludo = () => { const h = new Date().getHours(); return h < 12 ? 'Buenos días' : h < 19 ? 'Buenas tardes' : 'Buenas noches'; };
  App.hash = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };

  /* Estado del seguro de un hijo */
  App.kidState = iso => { if (!iso) return 'sinfecha'; const a = App.age(iso), d = App.days21(iso); return a >= 23 ? 'mayor' : d <= 90 ? 'pronto' : 'menor'; };
  App.kidTag = iso => {
    const s = App.kidState(iso);
    if (s === 'sinfecha') return '<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-cg-10 text-cg-70 text-[11px] font-semibold"><span class="ms text-[13px]">help</span>Sin fecha de nacimiento</span>';
    const d = App.days21(iso);
    if (s === 'mayor') return '<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-cg-20 text-cg-70 text-[11px] font-semibold"><span class="ms text-[13px]">person</span>23 años o más</span>';
    if (s === 'pronto') return `<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-wr-bg text-wr-tx text-[11px] font-semibold"><span class="ms text-[13px]">schedule</span>Cumple 23 en ${d} días</span>`;
    return '<span class="inline-flex items-center gap-1 px-2 py-0.5 bg-ok-bg text-ok-tx text-[11px] font-semibold"><span class="ms text-[13px]">verified</span>Menor de 23</span>';
  };

  /* Estado documental de un empleado */
  App.stats = e => {
    const items = e.items.map(i => ({ ...i, idx: i.hijo_id != null ? e.hijos.findIndex(h => h.id === i.hijo_id) : undefined }));
    const ok = items.filter(i => i.st === 'ok').length;
    return { items, ok, total: items.length, pct: e.pct, faltan: items.filter(i => i.st === 'falta'), rev: items.filter(i => i.st === 'rev') };
  };
  App.cell = (e, k) => e.cells[k] || 'na';
  App.tiposActivos = () => D.tiposDocumento.filter(t => t.activo);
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

  /* ---------- Página escaneada simulada ---------- */
  const TIT = {
    contrato: ['IBM de Venezuela', 'CONTRATO INDIVIDUAL DE TRABAJO'],
    cedula: ['República Bolivariana de Venezuela', 'CÉDULA DE IDENTIDAD'],
    ivss: ['Instituto Venezolano de los Seguros Sociales', 'REGISTRO DE ASEGURADO · FORMA 14-02'],
    riesgo: ['Seguridad y Salud Laboral', 'NOTIFICACIÓN DE RIESGOS'],
    rutagrama: ['Seguridad y Salud Laboral', 'RUTAGRAMA'],
    vida: ['Póliza colectiva', 'SEGURO DE VIDA · BENEFICIARIOS'],
    matrimonio: ['Registro Civil', 'ACTA DE MATRIMONIO'],
    cedula_conyuge: ['República Bolivariana de Venezuela', 'CÉDULA DE IDENTIDAD'],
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
  App.toast = (msg, type = 'ok', sub = '', ms = 3800) => {
    let w = document.querySelector('.toast-wrap');
    if (!w) { w = document.createElement('div'); w.className = 'toast-wrap'; document.body.appendChild(w); }
    const col = { ok: ['#24a148', 'check_circle'], info: ['#0f62fe', 'info'], wr: ['#f1c21b', 'warning'], er: ['#da1e28', 'error'] }[type];
    const el = document.createElement('div');
    el.className = 'toast bg-white shadow-lg w-80 flex gap-3 items-start px-4 py-3';
    el.style.borderLeft = `4px solid ${col[0]}`;
    el.innerHTML = `<span class="ms fill" style="color:${col[0]}">${col[1]}</span><div class="flex-1"><div class="text-sm font-semibold">${msg}</div>${sub ? `<div class="text-xs text-cg-70 mt-0.5">${sub}</div>` : ''}</div>`;
    w.appendChild(el);
    setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 250); }, ms);
  };

  /* ---------- Lecturas en segundo plano: se ven en la barra superior y avisan al terminar ---------- */
  App.tareas = (() => {
    const CLAVE = 'rrhh_tareas_en_curso';
    let lista = [], timer = null, abierto = false;
    const leer = () => { try { return JSON.parse(localStorage.getItem(CLAVE) || '[]'); } catch (e) { return []; } };
    const guardar = v => { try { localStorage.setItem(CLAVE, JSON.stringify(v)); } catch (e) {} };
    const pct = t => t.total ? Math.min(100, Math.round(t.procesadas / t.total * 100)) : 0;
    const e = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const pintar = () => {
      const btn = document.getElementById('tareas-btn'), pan = document.getElementById('tareas-pan');
      if (!btn) return;
      const activas = lista.filter(t => t.estado === 'procesando');
      btn.hidden = !activas.length && !abierto;
      document.getElementById('tareas-txt').textContent = activas.length === 1 ? `Leyendo… ${pct(activas[0])}%` : activas.length ? `${activas.length} lecturas en curso` : 'Lecturas';
      pan.hidden = !abierto;
      if (!abierto) return;
      pan.innerHTML = `<div class="px-4 py-3 border-b border-cg-20 flex items-center justify-between"><span class="font-semibold text-sm">Lecturas en segundo plano</span><button data-tcerrar class="p-1 hover:bg-cg-10"><span class="ms text-[18px]">close</span></button></div>
        <p class="px-4 pt-3 text-xs text-cg-70">Puede seguir usando el sistema mientras tanto. Le avisaremos aquí al terminar.</p>
        <div class="max-h-[60vh] overflow-y-auto divide-y divide-cg-20">${lista.length ? lista.map(t => `<a href="${e(t.url)}" class="block px-4 py-3 hover:bg-cg-10">
          <div class="flex items-center gap-2"><span class="ms text-[16px] ${t.estado === 'procesando' ? 'text-ib-60' : t.estado === 'error' ? 'text-er' : 'text-ok-tx'}">${t.estado === 'procesando' ? 'hourglass_top' : t.estado === 'error' ? 'error' : 'check_circle'}</span><span class="text-sm font-medium flex-1 truncate">${e(t.titulo)}</span>${t.estado === 'procesando' ? `<span class="mono text-xs">${pct(t)}%</span>` : ''}</div>
          ${t.estado === 'procesando' ? `<div class="h-1.5 bg-cg-10 mt-2"><div class="h-full bg-ib-60" style="width:${pct(t)}%"></div></div><div class="text-[11px] text-cg-60 mt-1">${t.procesadas} de ${t.total || '…'} páginas</div>`
            : `<div class="text-xs ${t.estado === 'error' ? 'text-er-tx' : 'text-cg-70'} mt-1 pl-6">${e(t.estado === 'error' ? t.error || 'Hubo un error al leer' : t.resultado || 'Terminado')} · <span class="text-ib-60">ver en ${e(t.donde)}</span></div>`}</a>`).join('') : '<p class="px-4 py-4 text-sm text-cg-60">No hay lecturas recientes.</p>'}</div>`;
    };
    const avisar = t => {
      const link = `<a href="${e(t.url)}" class="text-ib-60 font-semibold hover:underline">Consultar en ${e(t.donde)}</a>`;
      if (t.estado === 'error') App.toast(`No se pudo terminar: ${e(t.titulo)}`, 'er', `${e(t.error)} ${link}`, 12000);
      else App.toast(`Listo: ${e(t.titulo)}`, 'ok', `${e(t.resultado || 'Se cargó con éxito.')} ${link}`, 12000);
    };
    const refrescar = async () => {
      clearTimeout(timer);
      try {
        const r = await App.api('/api/tareas', { quiet: true });
        lista = r.tareas;
        const antes = leer(), ahora = lista.filter(t => t.estado === 'procesando').map(t => t.clave);
        lista.filter(t => antes.includes(t.clave) && t.estado !== 'procesando').forEach(avisar);
        guardar(ahora);
        pintar();
        timer = setTimeout(refrescar, ahora.length ? 3000 : 20000);
      } catch (err) { timer = setTimeout(refrescar, 30000); }
    };
    const iniciar = () => {
      document.addEventListener('click', ev => {
        if (ev.target.closest('#tareas-btn')) { abierto = !abierto; pintar(); return; }
        if (ev.target.closest('[data-tcerrar]') || (abierto && !ev.target.closest('#tareas-pan'))) { abierto = false; pintar(); }
      });
      refrescar();
    };
    /** La pantalla que lanzó la lectura ya mostró el resultado: no repetir el aviso */
    const visto = clave => guardar(leer().filter(k => k !== clave));
    return { iniciar, refrescar, visto };
  })();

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

  /* ---------- Visor de documento (modal) ----------
     doc: documento de la API ({id, tiene_archivo, tipo}) o null. src: URL directa de un PDF (opcional). */
  App.openDoc = (doc, titulo, meta = '', src = null) => {
    const real = src || (doc && doc.tiene_archivo ? App.url(`/api/documentos/${doc.id}/pdf`) : null);
    const ov = document.createElement('div');
    ov.className = 'overlay fixed inset-0 bg-cg-100/80 z-[70] flex flex-col';
    ov.innerHTML = `<div class="h-12 bg-cg-100 text-white flex items-center justify-between px-4 shrink-0">
        <div class="flex items-center gap-3 min-w-0"><span class="ms text-ib-40">picture_as_pdf</span><span class="font-semibold text-sm truncate">${App.esc(titulo)}</span><span class="mono text-xs text-cg-30 truncate">${App.esc(meta)}</span></div>
        <div class="flex items-center gap-1">${real ? `<a href="${real}" target="_blank" rel="noopener" class="p-1.5 hover:bg-cg-80" title="Abrir en otra pestaña"><span class="ms">open_in_new</span></a><span class="w-px h-5 bg-cg-70 mx-1"></span>` : ''}<button data-close class="p-1.5 hover:bg-cg-80"><span class="ms">close</span></button></div></div>
      <div class="flex-1 overflow-auto flex items-start justify-center ${real ? '' : 'p-8'}">${real
        ? `<iframe src="${real}" class="w-full h-full bg-white" title="${App.esc(titulo)}"></iframe>`
        : `<div class="flex flex-col items-center gap-4"><div class="bg-wr-bg text-wr-tx text-xs px-3 py-2 flex items-center gap-2"><span class="ms text-[16px]">info</span>Este registro no tiene PDF digital (dato de demostración o documento físico).</div>${App.mockPage(doc ? doc.tipo : null, [], { highlight: false, pg: 'Pág. 1' })}</div>`}</div>`;
    document.body.appendChild(ov);
    ov.addEventListener('click', e => { if (e.target.closest('[data-close]') || e.target === ov) { ov.classList.remove('open'); setTimeout(() => ov.remove(), 200); } });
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
  App.updateBadge = n => { if (n === undefined) n = D ? D.bandejaCount : 0; else if (D) D.bandejaCount = n; document.querySelectorAll('[data-badge]').forEach(b => { b.textContent = n; b.hidden = n === 0; }); };
  App.buildShell = () => {
    const page = document.body.dataset.page;
    const active = { expediente: 'empleados', adjuntar: 'empleados', revision: 'empleados' }[page] || page;
    const NAV = [
      ['inicio', 'Inicio', 'dashboard', 'inicio.html'],
      ['empleados', 'Empleados', 'group', 'empleados.html'],
      ['bonos', 'Bonos', 'payments', 'bonos.html'],
      ['acciones', 'Acciones', 'trending_up', 'acciones.html'],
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
        <div class="relative"><button id="tareas-btn" hidden class="h-8 px-2.5 bg-cg-90 hover:bg-cg-80 text-xs flex items-center gap-1.5" title="Lecturas en segundo plano"><span class="ms text-[17px] animate-spin text-ib-40">progress_activity</span><span id="tareas-txt"></span></button>
          <div id="tareas-pan" hidden class="absolute right-0 top-10 w-[22rem] max-w-[calc(100vw-2rem)] bg-white text-cg-100 shadow-2xl z-[70]"></div></div>
        <a href="bandeja.html" class="relative p-1 hover:bg-cg-80" title="Pendientes de revisión"><span class="ms">notifications</span><span data-badge class="absolute -top-0.5 -right-0.5 bg-er text-white text-[10px] font-bold min-w-[16px] h-4 px-1 flex items-center justify-center"></span></a>
        <div class="hidden sm:flex flex-col text-right leading-tight"><span class="text-xs font-medium">${u.nombre}</span><span class="text-[11px] text-cg-50">${App.ROLES[u.rol] || u.rol}</span></div>
        <button id="btn-salir" class="w-8 h-8 rounded-full bg-ib-60 hover:bg-ib-hover flex items-center justify-center text-xs font-semibold" title="Cerrar sesión">${App.initials(u.nombre)}</button>
      </div></header>`;
    const aside = `<aside class="fixed left-0 top-12 bottom-0 w-60 bg-white border-r border-cg-20 z-40 hidden lg:flex flex-col justify-between">
      <nav class="py-3 flex flex-col">${NAV.map(n => `<a href="${n[3]}" class="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors ${n[0] === active ? 'bg-ib-60 text-white font-semibold' : 'text-cg-70 hover:bg-cg-10 hover:text-cg-100'}"><span class="ms text-[19px]">${n[2]}</span><span class="flex-1">${n[1]}</span>${n[0] === 'bandeja' ? `<span data-badge class="${n[0] === active ? 'bg-white text-ib-60' : 'bg-er text-white'} text-[11px] font-bold px-1.5"></span>` : ''}</a>`).join('')}</nav>
      <div class="p-4 border-t border-cg-20 text-[11px] text-cg-60 space-y-1"><div class="flex items-center gap-1.5 text-ok-tx font-medium"><span class="ms text-[15px]">dns</span>Servidor interno · Sin nube</div><div class="mono">v${D.version || ""} · local</div></div></aside>`;
    document.body.insertAdjacentHTML('afterbegin', header + aside);
    App.tareas.iniciar();
    const main = document.getElementById('main');
    if (main) main.classList.add('lg:ml-60', 'pt-12', 'min-h-screen');
    document.getElementById('gsearch').addEventListener('submit', e => {
      e.preventDefault();
      const q = e.target.q.value.trim(), m = q ? App.buscarEmp(q) : [];
      // Un solo resultado: ir directo al expediente
      location.href = m.length === 1 ? 'expediente.html?id=' + encodeURIComponent(m[0].id) : 'empleados.html' + (q ? '?q=' + encodeURIComponent(q) : '');
    });
    document.getElementById('btn-salir').onclick = async () => { try { await App.api('/api/auth/logout', { method: 'POST', quiet: true }); } catch (e) {} App.salir(); };
    if (u.rol !== 'admin') document.querySelectorAll('aside a[href="configuracion.html"]').forEach(a => a.hidden = true);
    App.updateBadge();
  };
  App.ROLES = { admin: 'Administrador', rrhh: 'Recursos Humanos', consulta: 'Solo consulta' };
  App.puedeEditar = () => D && D.usuario.rol !== 'consulta';

  /* Registrar un bono (o un documento de acciones) individual. empId = null permite elegir el empleado. onDone se llama al guardar. */
  App.bonoIndividual = (empId, onDone, clase = 'bono') => {
    const y = new Date().getFullYear(), esc = App.esc, acc = clase === 'accion', tipos = acc ? D.tiposAccion : D.tiposBono;
    const ov = App.drawer(acc ? 'Registrar documento de acciones' : 'Registrar bono individual', `<form id="bi" class="space-y-4">
      ${empId ? `<div class="bg-cg-10 p-3 text-sm"><span class="text-cg-60 text-xs block">Empleado</span>${esc(App.emp(empId).nombre)}</div>`
        : `<div><label class="block text-xs text-cg-70 mb-1">Empleado *</label><input id="bi-q" list="bi-l" required class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm" placeholder="Escriba nombre o cédula…"/><datalist id="bi-l">${D.empleados.map(e => `<option value="${esc(e.nombre)} · ${esc(e.ci)}">`).join('')}</datalist></div>`}
      <div class="grid grid-cols-2 gap-4"><div><label class="block text-xs text-cg-70 mb-1">${acc ? 'Año(s) *' : 'Año(s)'}</label><input name="anio" value="${acc ? y : ''}" ${acc ? 'required' : ''} class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm mono" placeholder="${acc ? '2019, 2021 o 2015-2018' : 'Vacío: se identifica en el PDF'}"/></div>
        ${acc ? `<div id="bi-fw"><label class="block text-xs text-cg-70 mb-1">Fecha</label><input name="fecha" type="date" class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm"/></div>` : ''}</div>
      <p id="bi-an" class="text-[11px] text-cg-60 -mt-2">Si el mismo soporte cubre varios años, escríbalos todos: <span class="mono">2016, 2018</span> o <span class="mono">2015-2019</span>. Se registra uno por año y, si el PDF trae recibos de varios años, cada año se queda solo con sus hojas.${acc ? '' : ' Si lo deja vacío, el sistema lee el PDF e identifica los años.'}</p>
      <div><label class="block text-xs text-cg-70 mb-1">${acc ? 'Tipo de documento' : 'Tipo de bono'} *</label><input name="tipo_bono" list="bi-t" required class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm" value="${esc(tipos[0])}"/><datalist id="bi-t">${tipos.map(t => `<option value="${esc(t)}">`).join('')}</datalist></div>
      <div><label class="block text-xs text-cg-70 mb-1">Soporte en PDF (opcional)</label><input name="archivo" type="file" accept="application/pdf" class="w-full text-sm file:mr-3 file:h-9 file:px-3 file:border-0 file:bg-cg-20 file:text-sm"/><p class="text-[11px] text-cg-60 mt-1">Si el recibo solo está en físico, puede registrarse sin PDF y adjuntarlo luego.</p></div></form>`,
      `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cancelar</button><button id="bi-ok" class="h-10 px-5 bg-ib-60 text-white text-sm">${acc ? 'Guardar' : 'Guardar bono'}</button>`);
    const varios = () => /\d{4}\D+\d{4}/.test(ov.querySelector('[name="anio"]').value);
    ov.querySelector('[name="anio"]').addEventListener('input', () => { const v = varios(), fw = ov.querySelector('#bi-fw'); if (!fw) return; fw.hidden = v; if (v) ov.querySelector('[name="fecha"]').value = ''; });
    ov.querySelector('#bi-ok').onclick = async () => {
      const fm = ov.querySelector('#bi'); if (!fm.reportValidity()) return;
      let id = empId;
      if (!id) { const v = ov.querySelector('#bi-q').value; const e = D.empleados.find(x => `${x.nombre} · ${x.ci}` === v || x.ci === v.trim() || x.id === v.trim()); if (!e) { App.toast('Elija un empleado de la lista', 'wr'); return; } id = e.id; }
      const sinAnio = !acc && !fm.anio.value.trim();
      if (sinAnio && !fm.archivo.files.length) { App.toast('Escriba el año o suba el PDF para identificarlo', 'wr'); return; }
      const fd = new FormData(fm); fd.append('empleado_id', id);
      if (!fm.archivo.files.length) fd.delete('archivo');
      const ok = ov.querySelector('#bi-ok'), txt = ok.textContent;
      if (fm.archivo.files.length && (varios() || sinAnio)) { ok.disabled = true; ok.textContent = sinAnio ? 'Leyendo el PDF para identificar los años…' : 'Leyendo el PDF para repartirlo por año…'; }
      try {
        const r = await App.api(`/api/${acc ? 'acciones' : 'bonos'}/individual`, { form: fd }), n = (r.anios || []).length;
        const reparto = r.reparto ? Object.entries(r.reparto).map(([a, ps]) => `${a}: ${ps.length ? (ps.length > 1 ? 'págs. ' : 'pág. ') + ps.join(', ') : 'sin hojas (queda sin PDF)'}`).join(' · ') : '';
        App.closeDrawer();
        App.toast(acc ? 'Documento de acciones registrado' : n > 1 ? 'Bonos registrados' : 'Bono registrado', r.sin_repartir ? 'wr' : 'ok',
          r.sin_repartir ? `No se reconoció el año en las hojas: el PDF completo quedó en los ${n} años.` : `${App.emp(id).nombre}${r.identificados ? ` · año${n > 1 ? 's' : ''} identificado${n > 1 ? 's' : ''} en el PDF: ${r.anios.join(', ')}` : n > 1 ? ` · ${n} años: ${r.anios.join(', ')}` : ''}${reparto ? ` · ${reparto}` : ''}`);
        if (onDone) onDone();
      } catch (e) { ok.disabled = false; ok.textContent = txt; }
    };
  };

  App.btnDetectar = `<a href="adjuntar.html?nuevo=1" class="flex items-center gap-3 p-3 mb-3 bg-ib-10 text-ib-80 hover:bg-ib-20"><span class="ms">person_add</span><span class="flex-1 text-sm"><strong class="block">Empleado nuevo o sin identificar</strong><span class="text-xs">Subir los PDF y registrar al empleado con los datos leídos</span></span><span class="ms">chevron_right</span></a>`;

  /* ---------- Documentos que ya existen ---------- */
  /** Pregunta qué hacer. Devuelve 'reemplazar' | 'conservar' | 'historial' | null (cancelar) */
  App.preguntarRepetido = info => new Promise(res => {
    const b = (v, ic, t, d) => `<button data-r="${v}" class="w-full text-left flex gap-3 p-4 bg-cg-10 hover:bg-ib-10"><span class="ms text-ib-60">${ic}</span><span><span class="block text-sm font-semibold">${t}</span><span class="block text-xs text-cg-70">${d}</span></span></button>`;
    const ov = document.createElement('div');
    ov.className = 'overlay fixed inset-0 bg-cg-100/60 z-[80] flex items-center justify-center p-4';
    ov.innerHTML = `<div class="bg-white w-full max-w-md shadow-2xl" role="dialog"><div class="px-5 py-4 bg-wr-bg text-wr-tx font-semibold flex items-center gap-2"><span class="ms">content_copy</span>${App.esc(info.mensaje)}</div>
      <div class="p-5 space-y-2"><ul class="text-sm mb-3 space-y-1">${info.existentes.map((x, i) => `<li>• ${App.esc(x.detalle)}${x.tiene_archivo ? ` <button data-v="${i}" class="text-ib-60 hover:underline text-xs">Ver</button>` : ''}</li>`).join('')}</ul>
      ${info.historial ? b('historial', 'history', 'Es una renovación', 'Los dos se conservan: el más reciente queda vigente y el otro pasa al historial.') : ''}
      ${b('reemplazar', 'published_with_changes', 'Reemplazar el anterior', 'El nuevo queda en el expediente.')}${b('conservar', 'block', 'Dejar el viejo', 'El nuevo no se guarda.')}
      <button data-r="" class="w-full h-10 text-sm text-cg-70 hover:bg-cg-10">Cancelar</button></div></div>`;
    document.body.appendChild(ov); requestAnimationFrame(() => ov.classList.add('open'));
    ov.addEventListener('click', ev => {
      const v = ev.target.closest('[data-v]'); if (v) { const x = info.existentes[+v.dataset.v]; App.openDoc(x, x.detalle); document.body.lastElementChild.style.zIndex = 90; return; }
      const r = ev.target.closest('[data-r]'); if (r) { ov.remove(); res(r.dataset.r || null); }
    });
  });
  /** Valida un documento; si ya existe uno igual, pregunta. Devuelve null si se canceló. */
  App.validarDoc = async (id, body) => {
    const ruta = `/api/documentos/${id}/validar`;
    try { return await App.api(ruta, { body, quiet: true }); }
    catch (err) {
      if (err.status !== 409 || !err.detail || !err.detail.existentes) { App.toast(err.message, 'er'); throw err; }
      const repetido = await App.preguntarRepetido(err.detail);
      return repetido ? App.api(ruta, { body: { ...body, repetido } }) : null;
    }
  };

  /* ---------- Alertas de soportes por solicitar ---------- */
  /** Copia el mensaje para el empleado y deja constancia en su historial. Devuelve true si se registró. */
  App.solicitar = async (e, alerta) => {
    const doc = (App.tipo(alerta.tipo) || {}).nombre || 'Acta de matrimonio o concubinato';
    const txt = alerta.clave === 'contrato' ? `Estimado(a) ${e.nombre}:\n\n${alerta.detalle}\nPor favor, comuníquese con Recursos Humanos para la renovación de su contrato de trabajo.\n\nGracias.` : `Estimado(a) ${e.nombre}:\n\nEn su expediente está la cédula de su cónyuge o concubino(a)${e.conyuge ? ` (${e.conyuge.nombre})` : ''}, pero falta el soporte de la unión.\nPor favor, envíe a Recursos Humanos copia de: ${doc}.\n\nGracias.`;
    return App.copiarSolicitud(e, txt, doc);
  };
  /* Lo que se le puede pedir al empleado: lo que le falta, salvo lo que se firma en la empresa (contrato, rutagrama, riesgos) */
  App.NO_SE_SOLICITA = ['contrato', 'rutagrama', 'riesgo', 'vida', 'ivss'];
  App.porSolicitar = e => {
    const hijos = Object.fromEntries((e.hijos || []).map(h => [h.id, h.nombre]));
    return (e.items || []).filter(i => i.st === 'falta' && !App.NO_SE_SOLICITA.includes(i.key)).map(i => {
      const t = App.tipo(i.key) || {};
      return i.hijo_id != null ? `${t.nombre || 'Partida de nacimiento'} de su hijo(a) ${hijos[i.hijo_id] || ''}`.trim() : (t.nombre || i.label);
    });
  };
  /** Un solo mensaje con todos los documentos que le faltan (los de porSolicitar) */
  App.solicitarFaltantes = e => {
    const docs = App.porSolicitar(e);
    if (!docs.length) { App.toast('No hay documentos por solicitar', 'info', 'Al empleado no le falta nada que deba entregar él.'); return Promise.resolve(false); }
    const txt = `Estimado(a) ${e.nombre}:\n\nPara completar su expediente en Recursos Humanos, le agradecemos enviar copia de ${docs.length === 1 ? 'el siguiente documento' : 'los siguientes documentos'}:\n\n${docs.map(d => `• ${d}`).join('\n')}\n\nGracias.`;
    return App.copiarSolicitud(e, txt, docs.join(', ').slice(0, 160));
  };
  /** Copia el texto (o lo muestra si el navegador no deja copiar) y deja constancia en el historial */
  App.copiarSolicitud = async (e, txt, doc) => {
    let copiado = true;
    try { await navigator.clipboard.writeText(txt); } catch (err) { copiado = false; }
    if (!copiado) { App.drawer('Solicitud para el empleado', `<p class="text-sm text-cg-70 mb-3">Copie este texto y envíelo al empleado:</p><textarea rows="9" class="w-full p-3 bg-cg-10 text-sm">${App.esc(txt)}</textarea>`); }
    try { await App.api(`/api/empleados/${encodeURIComponent(e.id)}/solicitudes`, { body: { documento: doc } }); } catch (err) { return false; }
    App.toast(copiado ? 'Solicitud copiada' : 'Solicitud registrada', 'ok', copiado ? 'Pégala en un correo o mensaje. Quedó anotada en el historial.' : 'Quedó anotada en el historial.');
    return true;
  };

  /* Selector de empleado para "Adjuntar documentos" */
  App.pickEmployee = () => {
    const list = q => App.buscarEmp(q).map(e => `<a href="adjuntar.html?id=${encodeURIComponent(e.id)}" class="flex items-center gap-3 p-3 hover:bg-cg-10 border-b border-cg-20"><div class="w-9 h-9 bg-ib-10 text-ib-70 flex items-center justify-center text-xs font-bold">${App.initials(e.nombre)}</div><div class="flex-1"><div class="text-sm font-medium">${App.esc(e.nombre)}</div><div class="mono text-xs text-cg-60">${App.esc(e.ci)} · ${App.esc(App.num(e))}</div></div><span class="ms text-cg-50">chevron_right</span></a>`).join('');
    const ov = App.drawer('Adjuntar documentos · Elegir empleado', `<p class="text-sm text-cg-70 mb-3">Elija el empleado, o suba los PDF directamente y el sistema propone de quién son.</p>${App.btnDetectar}<input id="pk" class="w-full h-10 px-3 bg-cg-10 text-sm mb-3" placeholder="Buscar por nombre, cédula o N° de empleado…"/><div id="pkl">${list('')}</div>`);
    const i = ov.querySelector('#pk'); i.focus(); i.addEventListener('input', () => ov.querySelector('#pkl').innerHTML = list(i.value));
  };

  if (document.body.dataset.shell === 'none') window.addEventListener('DOMContentLoaded', () => App.animate());
})();
