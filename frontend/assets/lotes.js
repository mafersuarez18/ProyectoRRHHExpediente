/* Pantalla de lotes anuales. La usan bonos.html y acciones.html: misma lógica, distinta API y textos. */
const C = {
  bonos: { api: '/api/bonos', tipos: 'tiposBono', clase: 'bono', Plural: 'Bonos', plural: 'bonos', uno: 'Bono', Todos: 'Todos los bonos están asociados', ok: 'Bono asignado', tipo: 'Tipo de bono' },
  acciones: { api: '/api/acciones', tipos: 'tiposAccion', clase: 'accion', Plural: 'Acciones', plural: 'acciones', uno: 'Documento', Todos: 'Todos los documentos de acciones están asociados', ok: 'Documento asignado', tipo: 'Tipo de documento' }
}[document.body.dataset.page];
App.ready(async D => {
  const $ = id => document.getElementById(id), esc = App.esc;
  const editar = App.puedeEditar();
  if (!editar) { $('cargar').hidden = true; $('indiv').hidden = true; }
  let anios = [], sin = [];
  const cargarDatos = async () => { [anios, sin] = await Promise.all([App.api(C.api + '/anios'), App.api(C.api + '/sin-asignar')]); };
  await cargarDatos();

  const kpis = () => {
    const reg = anios.reduce((a, b) => a + b.registros, 0), asi = anios.reduce((a, b) => a + b.asignados, 0);
    const fis = anios.filter(b => b.origen === 'Físico pendiente');
    const kpi = (l, v, sub, c) => `<div class="anim bg-white p-5 relative"><div class="text-[11px] uppercase tracking-wider text-cg-70">${l}</div><div class="text-[36px] font-light leading-tight" data-count="${v}">0</div><div class="text-xs text-cg-70">${sub}</div><div class="absolute bottom-0 inset-x-0 h-[3px]" style="background:${c}"></div></div>`;
    $('kpis').innerHTML = kpi('Años cubiertos', anios.length, `${anios[0].anio} – ${anios[anios.length - 1].anio}`, '#0f62fe') + kpi('Registros leídos', reg, 'en todos los documentos', '#0f62fe')
      + kpi('Asociados a un empleado', asi, reg ? `${(asi / reg * 100).toFixed(1)}% del total` : '—', '#24a148') + kpi('Carpetas en físico', fis.length, fis.length ? `Pendiente: ${fis.map(b => b.anio).join(', ')}` : 'Todo digitalizado', '#da1e28');
    App.animate($('kpis'));
  };

  const origen = o => ({ 'Digital': ['bg-ib-10 text-ib-70', 'cloud_done'], 'Físico digitalizado': ['bg-ok-bg text-ok-tx', 'scanner'], 'Físico pendiente': ['bg-er-bg text-er-tx', 'inventory_2'], 'En curso': ['bg-cg-20 text-cg-70', 'pending'] }[o] || ['bg-cg-20 text-cg-70', 'folder']);
  const opcionesEmp = sug => D.empleados.map(e => `<option value="${esc(e.id)}" ${e.id === sug ? 'selected' : ''}>${esc(e.nombre)} · ${esc(e.ci)}</option>`).join('');
  const P = {
    anios: () => `<div class="grid sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5 gap-3">${anios.slice().reverse().map(b => { const p = b.registros ? Math.round(b.asignados / b.registros * 100) : 0, o = origen(b.origen); return `
      <button data-y="${b.anio}" class="lift anim text-left bg-cg-10 hover:bg-white hover:ring-1 hover:ring-cg-20 p-5 flex flex-col gap-3">
        <div class="flex items-start justify-between"><span class="text-3xl font-light">${b.anio}</span><span class="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold ${o[0]}"><span class="ms text-[13px]">${o[1]}</span>${esc(b.origen)}</span></div>
        ${b.registros ? `<div class="grid grid-cols-2 text-xs"><div><div class="text-cg-60">Documentos</div><div class="font-semibold">${b.docs}</div></div><div><div class="text-cg-60">Registros</div><div class="font-semibold">${b.registros}</div></div></div>
        <div><div class="flex justify-between text-xs mb-1"><span class="text-cg-70">Asociados</span><span class="mono font-semibold">${p}%</span></div><div class="h-2 bg-cg-20"><div class="bar h-full ${p === 100 ? 'bg-ok' : 'bg-ib-60'}" data-w="${p}"></div></div></div>
        ${b.registros - b.asignados ? `<span class="text-[11px] text-er-tx">${b.registros - b.asignados} sin asignar</span>` : '<span class="text-[11px] text-ok-tx">Todos asociados</span>'}`
        : `<div class="text-xs text-er-tx bg-er-bg/60 p-2">${b.nota ? esc(b.nota) + '. ' : ''}Sin documentos digitales todavía.</div>${editar ? '<span class="text-xs text-ib-60 font-medium flex items-center gap-1"><span class="ms text-[15px]">upload_file</span>Cargar ahora</span>' : ''}`}
      </button>`; }).join('')}</div>`,
    sin: () => sin.length ? `<p class="text-sm text-cg-70 mb-4">Registros en los que el sistema no pudo leer la cédula con seguridad. Se propone el empleado más parecido; confirma o elige otro.</p>
      <div class="overflow-x-auto"><table class="w-full text-sm min-w-[960px]"><thead><tr class="bg-cg-20/70 text-[11px] uppercase tracking-wider h-10 text-left"><th class="px-3">Página</th><th class="px-3">Datos leídos</th><th class="px-3">${C.uno}</th><th class="px-3 w-[340px]">Asignar a</th><th class="px-3 text-right">Acción</th></tr></thead>
      <tbody class="divide-y divide-cg-20">${sin.map(s => `<tr data-r="${s.id}" class="anim hover:bg-cg-10 transition-colors">
        <td class="px-3 py-3"><button data-pv="${s.id}" class="flex items-center gap-2 hover:text-ib-60">${s.tiene_archivo ? `<img src="${App.url(`${C.api}/lotes/${s.lote_id}/pagina/${s.pagina}.png`)}" class="w-10 h-12 object-cover object-top border border-cg-20" loading="lazy" alt=""/>` : App.thumb('vida', 'w-10 h-12')}<span class="text-xs text-left">${esc(s.pag)}</span></button></td>
        <td class="px-3 py-3"><div class="mono text-xs font-semibold">${esc(s.nombre)}</div><div class="mono text-xs ${/\?|Ilegible|O/.test(s.ci) ? 'text-er-tx' : 'text-cg-60'}">${esc(s.ci)}</div></td>
        <td class="px-3 py-3"><div>${esc(s.tipo)}</div><div class="text-xs text-cg-60">${s.anio}</div></td>
        <td class="px-3 py-3"><select data-sel="${s.id}" class="w-full h-9 px-2 bg-cg-10 text-sm border-b-2 border-ib-60">${s.sugerido ? '' : '<option value="">Elegir empleado…</option>'}${opcionesEmp(s.sugerido)}</select><div class="text-[11px] mt-1 ${s.coincide >= 85 ? 'text-ok-tx' : 'text-wr-tx'}">${s.sugerido ? `Sugerido por coincidencia: ${s.coincide}%` : 'Sin sugerencia'}</div></td>
        <td class="px-3 py-3 text-right">${editar ? `<button data-ok="${s.id}" class="h-9 px-4 bg-ib-60 hover:bg-ib-hover text-white text-xs font-semibold inline-flex items-center gap-1"><span class="ms text-[15px]">check</span>Confirmar</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`
      : `<div class="py-16 text-center pop"><span class="ms fill text-ok text-[48px]">task_alt</span><div class="font-semibold mt-2">${C.Todos}</div><div class="text-sm text-cg-60">No quedan registros por asignar.</div></div>`
  };
  let actual = App.qs('tab') === 'sin' ? 'sin' : 'anios';
  const show = t => { actual = t; document.querySelectorAll('[role=tab]').forEach(b => b.setAttribute('aria-selected', b.dataset.t === t)); $('panel').innerHTML = P[t](); $('sin-n').textContent = sin.length; $('sin-n').hidden = !sin.length; App.animate($('panel')); };
  document.querySelector('[role=tablist]').addEventListener('click', ev => { const b = ev.target.closest('[data-t]'); if (b) show(b.dataset.t); });

  const detalle = async y => {
    const b = anios.find(x => x.anio === y);
    if (!b.registros && editar) return cargar(y);
    const d = await App.api(C.api + '/anios/' + y);
    const ov = App.drawer(`${C.Plural} ${y}`, `<div class="text-sm text-cg-70 mb-4">${b.docs} documentos · ${b.registros} registros · origen: ${esc(b.origen)}</div>
      <table class="w-full text-sm"><thead><tr class="bg-cg-10 text-[11px] uppercase h-9 text-left"><th class="px-3">${C.tipo}</th><th class="px-3 text-right">Registros</th></tr></thead><tbody class="divide-y divide-cg-20">${Object.entries(d.por_tipo).map(r => `<tr><td class="px-3 py-2.5">${esc(r[0])}</td><td class="px-3 text-right mono">${r[1]}</td></tr>`).join('') || '<tr><td colspan="2" class="px-3 py-4 text-cg-60">Sin registros.</td></tr>'}</tbody></table>
      <h3 class="font-semibold text-sm mt-6 mb-2">Documentos fuente</h3><div class="space-y-2">${d.lotes.map(l => `<div class="flex items-center gap-3 bg-cg-10 p-2"><span class="ms text-er">picture_as_pdf</span><span class="text-sm flex-1">${esc(l.nombre_archivo)} <span class="text-xs text-cg-60">· ${esc(l.tipo_bono)}</span></span><span class="mono text-xs text-cg-60">${l.paginas ? l.paginas + ' págs' : 'sin archivo'}</span>${l.tiene_archivo ? `<button data-lote="${l.id}" class="p-1 text-ib-60 hover:bg-cg-20" title="Ver PDF"><span class="ms text-[18px]">visibility</span></button>` : ''}</div>`).join('') || '<p class="text-sm text-cg-60">No hay documentos cargados.</p>'}</div>
      ${editar ? `<div class="mt-6 flex items-center gap-2"><label class="text-xs text-cg-70">Origen del año:</label><select id="org" class="h-9 px-2 bg-cg-10 text-sm">${['Digital', 'Físico digitalizado', 'Físico pendiente', 'En curso'].map(o => `<option ${o === b.origen ? 'selected' : ''}>${o}</option>`).join('')}</select></div>` : ''}`,
      editar ? `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cerrar</button><button id="mas" class="h-10 px-5 bg-ib-60 text-white text-sm">Cargar más PDF de ${y}</button>` : '');
    ov.addEventListener('click', ev => { const l = ev.target.closest('[data-lote]'); if (l) App.openDoc(null, `${C.Plural} ${y}`, '', App.url(`${C.api}/lotes/${l.dataset.lote}/pdf`)); });
    const org = ov.querySelector('#org');
    if (org) org.onchange = async () => { await App.api(`${C.api}/anios/${y}`, { method: 'PUT', body: { origen: org.value, nota: b.nota || '' } }); App.toast('Origen actualizado', 'ok'); await cargarDatos(); kpis(); show(actual); };
    const mas = ov.querySelector('#mas'); if (mas) mas.onclick = () => cargar(y);
  };

  const cargar = anio => {
    const ov = App.drawer(`Cargar ${C.plural} de un año`, `
      <div class="grid grid-cols-2 gap-4 mb-4"><div><label class="block text-xs text-cg-70 mb-1">Año</label><select id="by" class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm">${anios.map(b => `<option ${b.anio === (anio || anios[anios.length - 1].anio) ? 'selected' : ''}>${b.anio}</option>`).join('')}</select></div>
      <div><label class="block text-xs text-cg-70 mb-1">${C.tipo}</label><select id="bt" class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm">${D[C.tipos].map(t => `<option>${esc(t)}</option>`).join('')}</select></div>
      <div class="col-span-2"><label class="block text-xs text-cg-70 mb-1">Origen</label><select id="bo" class="w-full h-10 px-3 bg-cg-10 border-b border-cg-50 text-sm"><option value="Físico digitalizado">Escaneo de carpeta física</option><option value="Digital">Carpeta digital existente</option></select></div></div>
      <label id="bdrop" class="block border-2 border-dashed border-ib-60 p-8 text-center cursor-pointer hover:bg-ib-10 transition-colors"><span class="ms text-ib-60 text-[36px]">upload_file</span><div class="font-medium mt-2" id="bnames">Haz clic o arrastra aquí los PDF de ${C.plural}</div><div class="text-xs text-cg-60 mt-1">Pueden contener ${C.plural} de muchos empleados; el sistema los asocia por cédula${C.clase === 'accion' ? ' o N° de empleado' : ''}.</div><input id="bf" type="file" multiple accept="application/pdf" class="hidden"/></label>
      <div id="bp" class="mt-5 hidden"><div class="flex justify-between text-sm mb-1"><span id="bpt">Subiendo…</span><span id="bpp" class="mono text-xs">0%</span></div><div class="h-2 bg-cg-10"><div id="bpb" class="h-full bg-ib-60" style="width:0;transition:width .2s linear"></div></div></div>
      <div id="br" class="mt-5"></div>`,
      `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cerrar</button><button id="bgo" class="h-10 px-5 bg-ib-60 text-white text-sm disabled:opacity-40" disabled>Procesar</button>`);
    let fs = [];
    const go = ov.querySelector('#bgo'), drop = ov.querySelector('#bdrop');
    const pick = list => { fs = [...list].filter(f => /\.pdf$/i.test(f.name)); ov.querySelector('#bnames').textContent = fs.length ? fs.map(f => f.name).join(', ') : `Haz clic o arrastra aquí los PDF de ${C.plural}`; go.disabled = !fs.length; };
    ov.querySelector('#bf').onchange = ev => pick(ev.target.files);
    drop.addEventListener('dragover', ev => ev.preventDefault());
    drop.addEventListener('drop', ev => { ev.preventDefault(); pick(ev.dataTransfer.files); });
    go.onclick = async () => {
      go.disabled = true;
      const y = ov.querySelector('#by').value, fd = new FormData();
      fd.append('anio', y); fd.append('tipo_bono', ov.querySelector('#bt').value); fd.append('origen', ov.querySelector('#bo').value);
      fs.forEach(f => fd.append('archivos', f));
      ov.querySelector('#bp').classList.remove('hidden');
      let lotes;
      try { lotes = await App.api(C.api + '/lotes', { form: fd }); } catch (err) { go.disabled = false; return; }
      const total = lotes.reduce((a, l) => a + l.paginas, 0) || 1;
      ov.querySelector('#bpt').textContent = 'Leyendo páginas y buscando cédulas…';
      while (true) {
        lotes = await Promise.all(lotes.map(l => App.api(C.api + '/lotes/' + l.id)));
        const hechas = lotes.reduce((a, l) => a + l.procesadas, 0), pct = Math.round(hechas / total * 100);
        ov.querySelector('#bpb').style.width = pct + '%'; ov.querySelector('#bpp').textContent = pct + '%';
        if (lotes.every(l => l.estado !== 'procesando')) break;
        await new Promise(r => setTimeout(r, 700));
      }
      const err = lotes.find(l => l.estado === 'error');
      ov.querySelector('#bpb').classList.replace('bg-ib-60', err ? 'bg-er' : 'bg-ok');
      const antesSin = sin.length;
      await cargarDatos(); kpis(); show(actual);
      const nuevosSin = sin.length - antesSin;
      ov.querySelector('#br').innerHTML = err ? `<div class="bg-er-bg text-er-tx p-4 text-sm">Error en ${esc(err.nombre_archivo)}: ${esc(err.error)}</div>`
        : `<div class="pop bg-ok-bg text-ok-tx p-4 flex gap-3"><span class="ms fill">task_alt</span><div class="text-sm"><strong>${C.Plural} ${y}: PDF procesados.</strong><br/>${total} páginas leídas · ${nuevosSin} enviadas a "Sin asignar".</div></div>`;
      if (!err) App.toast(`${C.Plural} ${y}: PDF procesados`, 'ok', `${nuevosSin} registros por asignar`);
    };
  };
  $('cargar').onclick = () => cargar();
  $('indiv').onclick = () => App.bonoIndividual(null, async () => { await cargarDatos(); kpis(); show(actual); }, C.clase);
  $('panel').addEventListener('click', async ev => {
    const y = ev.target.closest('[data-y]'); if (y) return detalle(+y.dataset.y);
    const pv = ev.target.closest('[data-pv]'); if (pv) { const s = sin.find(x => x.id === +pv.dataset.pv); return App.openDoc(null, `${s.tipo} ${s.anio}`, s.pag, s.tiene_archivo ? App.url(`${C.api}/lotes/${s.lote_id}/pdf`) + `#page=${s.pagina}` : null); }
    const ok = ev.target.closest('[data-ok]'); if (ok) {
      const id = +ok.dataset.ok, empId = document.querySelector(`[data-sel="${id}"]`).value;
      if (!empId) { App.toast('Elija un empleado', 'wr'); return; }
      try { await App.api(`${C.api}/${id}/asignar`, { body: { empleado_id: empId } }); } catch (err) { return; }
      document.querySelector(`[data-r="${id}"]`).classList.add('row-out');
      sin = sin.filter(s => s.id !== id);
      App.toast(C.ok, 'ok', App.emp(empId).nombre);
      setTimeout(async () => { await cargarDatos(); kpis(); show('sin'); }, 300);
    }
  });
  kpis(); show(actual);
});
