/* Pantalla de lotes anuales. La usan bonos.html y acciones.html: misma lógica, distinta API y textos. */
const C = {
  bonos: { api: '/api/bonos', tipos: 'tiposBono', clase: 'bono', Plural: 'Bonos', plural: 'bonos', uno: 'Bono', Todos: 'Todos los bonos están asociados', ok: 'Bono asignado', tipo: 'Tipo de bono' },
  acciones: { api: '/api/acciones', tipos: 'tiposAccion', clase: 'accion', Plural: 'Acciones', plural: 'acciones', uno: 'Documento', Todos: 'Todos los documentos de acciones están asociados', ok: 'Documento asignado', tipo: 'Tipo de documento' }
}[document.body.dataset.page];
App.ready(async D => {
  const $ = id => document.getElementById(id), esc = App.esc;
  const editar = App.puedeEditar(), admin = D.usuario.rol === 'admin';
  /* Aviso: las hojas del PDF parecen de otro año que el elegido al subirlo */
  const avisoAnio = l => l.anio_leido ? `<div class="bg-wr-bg text-wr-tx text-xs p-2 flex flex-wrap items-center gap-2"><span class="ms text-[16px]">warning</span><span class="flex-1 min-w-[180px]">Se subió en <strong>${l.anio}</strong>, pero las hojas parecen de <strong>${l.anio_leido}</strong>.</span>${editar ? `<button data-anio-lote="${l.id}" data-a="${l.anio_leido}" class="h-7 px-2 bg-wr-tx text-white font-semibold">Pasar a ${l.anio_leido}</button><button data-anio-lote="${l.id}" data-a="${l.anio}" class="h-7 px-2 bg-white/60 hover:bg-white font-semibold">Es de ${l.anio}</button>` : ''}</div>` : '';
  const cambiarAnioLote = async (id, a) => {
    const l = await App.api(`${C.api}/lotes/${id}/anio`, { method: 'PUT', body: { anio: +a } });
    await cargarDatos(); kpis(); show(actual);
    return l;
  };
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
  const opcionesEmp = sug => window.DATA.empleados.map(e => `<option value="${esc(e.id)}" ${e.id === sug ? 'selected' : ''}>${esc(e.nombre)} · ${esc(e.ci)}</option>`).join('');
  const P = {
    anios: () => `${editar ? `<div class="flex items-center gap-2 flex-wrap mb-4 text-sm"><span class="ms text-[18px] text-cg-60">date_range</span><label for="desde" class="text-cg-70">Mostrar los años desde</label>
        <input id="desde" type="number" min="1950" max="${new Date().getFullYear()}" value="${anios.length ? anios[0].anio : 2018}" class="w-24 h-9 px-2 bg-cg-10 border-b border-cg-50 mono"/>
        <button id="desde-ok" class="h-9 px-3 bg-cg-10 hover:bg-cg-20 text-xs font-semibold">Aplicar</button>
        <span class="text-xs text-cg-60">Si se carga un documento de un año anterior, ese año aparece solo.</span></div>` : ''}<div class="grid sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5 gap-3">${anios.slice().reverse().map(b => { const p = b.registros ? Math.round(b.asignados / b.registros * 100) : 0, o = origen(b.origen); return `
      <button data-y="${b.anio}" class="lift anim text-left bg-cg-10 hover:bg-white hover:ring-1 hover:ring-cg-20 p-5 flex flex-col gap-3">
        <div class="flex items-start justify-between"><span class="text-3xl font-light">${b.anio}</span><span class="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold ${o[0]}"><span class="ms text-[13px]">${o[1]}</span>${esc(b.origen)}</span></div>
        ${b.registros ? `<div class="grid grid-cols-2 text-xs"><div><div class="text-cg-60">Documentos</div><div class="font-semibold">${b.docs}</div></div><div><div class="text-cg-60">Registros</div><div class="font-semibold">${b.registros}</div></div></div>
        <div><div class="flex justify-between text-xs mb-1"><span class="text-cg-70">Asociados</span><span class="mono font-semibold">${p}%</span></div><div class="h-2 bg-cg-20"><div class="bar h-full ${p === 100 ? 'bg-ok' : 'bg-ib-60'}" data-w="${p}"></div></div></div>
        ${b.registros - b.asignados ? `<span class="text-[11px] text-er-tx">${b.registros - b.asignados} sin asignar</span>` : '<span class="text-[11px] text-ok-tx">Todos asociados</span>'}`
        : `<div class="text-xs text-er-tx bg-er-bg/60 p-2">${b.nota ? esc(b.nota) + '. ' : ''}Sin documentos digitales todavía.</div>${editar ? '<span class="text-xs text-ib-60 font-medium flex items-center gap-1"><span class="ms text-[15px]">upload_file</span>Cargar ahora</span>' : ''}`}
      </button>`; }).join('')}</div>`,
    sin: () => sin.length ? `<div class="flex flex-wrap items-start justify-between gap-3 mb-4"><p class="text-sm text-cg-70 max-w-3xl">Registros que el sistema no pudo asociar con seguridad. Si la persona ya está registrada, elígela y confirma. Si <strong>no está registrada</strong>, el sistema propone sus datos (leídos de la hoja, incluso escritos a mano) para registrarla con un clic.</p>
      ${editar && nuevos().length ? `<button id="reg-todos" class="h-10 px-4 bg-ib-60 hover:bg-ib-hover text-white text-sm flex items-center gap-2 shrink-0"><span class="ms text-[18px]">group_add</span>Registrar los ${nuevos().length} nuevos</button>` : ''}</div>
      <div class="overflow-x-auto"><table class="w-full text-sm min-w-[960px]"><thead><tr class="bg-cg-20/70 text-[11px] uppercase tracking-wider h-10 text-left"><th class="px-3 w-[150px]">Página</th><th class="px-3 min-w-[230px]">Datos leídos</th><th class="px-3 w-[170px]">${C.uno}</th><th class="px-3 w-[340px]">Asignar a</th><th class="px-3 text-right">Acción</th></tr></thead>
      <tbody class="divide-y divide-cg-20">${sin.map(s => `<tr data-r="${s.id}" class="anim hover:bg-cg-10 transition-colors">
        <td class="px-3 py-3 align-top"><button data-pv="${s.id}" title="${esc(s.pag)}" class="flex items-start gap-2 hover:text-ib-60 text-left">${s.tiene_archivo ? `<img src="${App.url(`${C.api}/lotes/${s.lote_id}/pagina/${s.pagina}.png`)}" class="w-10 h-12 shrink-0 object-cover object-top border border-cg-20" loading="lazy" alt=""/>` : App.thumb('vida', 'w-10 h-12 shrink-0')}<span class="min-w-0"><span class="block text-sm font-semibold whitespace-nowrap">${esc(s.paginas || s.pag)}</span>${s.archivo ? `<span class="block text-[11px] text-cg-60 truncate max-w-[90px]">${esc(s.archivo)}</span>` : ''}</span></button></td>
        <td class="px-3 py-3 align-top"><div class="text-sm font-semibold leading-snug">${esc(s.nombre)}</div><div class="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs"><span class="mono whitespace-nowrap ${/\?|Ilegible|O/.test(s.ci) ? 'text-er-tx' : 'text-cg-70'}"><span class="text-cg-60">C.I.</span> ${esc(s.ci)}</span>${s.codigo ? `<span class="mono whitespace-nowrap text-cg-70"><span class="text-cg-60">N°</span> ${esc(s.codigo)}</span>` : ''}</div>${s.propuesta && s.propuesta.fuente === 'listado impreso' ? '<div class="mt-1.5 inline-flex items-center gap-1 px-1.5 py-0.5 bg-ok-bg text-ok-tx text-[11px] whitespace-nowrap"><span class="ms text-[13px]">verified</span>Confirmado con el listado impreso</div>' : ''}</td>
        <td class="px-3 py-3 align-top"><div class="leading-snug">${esc(s.tipo)}</div><div class="text-xs text-cg-60">${s.anio}</div></td>
        <td class="px-3 py-3 align-top"><select data-sel="${s.id}" class="w-full h-9 px-2 bg-cg-10 text-sm border-b-2 border-ib-60">${s.sugerido ? '' : '<option value="">Elegir empleado registrado…</option>'}${opcionesEmp(s.sugerido)}</select><div class="text-[11px] mt-1 ${s.coincide >= 85 ? 'text-ok-tx' : 'text-wr-tx'}">${s.sugerido ? `Sugerido por coincidencia: ${s.coincide}%` : s.nuevo ? '<span class="inline-flex items-center gap-1 px-1.5 bg-wr-bg text-wr-tx font-semibold"><span class="ms text-[13px]">person_off</span>No está registrado</span>' : 'Sin sugerencia'}</div></td>
        <td class="px-3 py-3 align-top text-right whitespace-nowrap">${editar ? `${s.nuevo || !s.sugerido ? `<button data-reg="${s.id}" class="h-9 px-3 ${s.nuevo ? 'bg-ib-60 hover:bg-ib-hover text-white' : 'bg-cg-10 hover:bg-cg-20'} text-xs font-semibold inline-flex items-center gap-1 mr-1"><span class="ms text-[15px]">person_add</span>Registrar empleado</button>` : ''}<button data-ok="${s.id}" class="h-9 px-4 ${s.nuevo ? 'bg-cg-10 hover:bg-cg-20' : 'bg-ib-60 hover:bg-ib-hover text-white'} text-xs font-semibold inline-flex items-center gap-1"><span class="ms text-[15px]">check</span>Asignar</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`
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
      <h3 class="font-semibold text-sm mt-6 mb-2">Documentos fuente</h3><div class="space-y-2">${d.lotes.map(l => `<div class="flex items-center gap-3 bg-cg-10 p-2"><span class="ms text-er">picture_as_pdf</span><span class="text-sm flex-1">${esc(l.nombre_archivo)} <span class="text-xs text-cg-60">· ${esc(l.tipo_bono)}</span></span><span class="mono text-xs text-cg-60">${l.paginas ? l.paginas + ' págs' : 'sin archivo'}</span>${l.tiene_archivo ? `<button data-lote="${l.id}" class="p-1 text-ib-60 hover:bg-cg-20" title="Ver PDF"><span class="ms text-[18px]">visibility</span></button>${editar ? `<button data-releer="${l.id}" class="p-1 text-ib-60 hover:bg-cg-20" title="Volver a leer (lo ya asignado no se toca)"><span class="ms text-[18px]">refresh</span></button>` : ''}` : ''}${editar ? `<button data-cam="${l.id}" class="p-1 text-ib-60 hover:bg-cg-20" title="Cambiar el año de este PDF (con todos sus registros)"><span class="ms text-[18px]">edit_calendar</span></button>` : ''}${admin ? `<button data-borrar-lote="${l.id}" class="p-1 text-er hover:bg-cg-20" title="Eliminar este PDF y todos sus registros"><span class="ms text-[18px]">delete</span></button>` : ''}</div>${avisoAnio(l)}<div data-cam-box="${l.id}" hidden class="bg-cg-10 px-2 pb-2 -mt-1 flex flex-wrap items-center gap-2 text-xs"><label class="text-cg-70">Pasar todo este PDF al año</label><input type="number" min="1950" max="${new Date().getFullYear()}" value="${l.anio_leido || l.anio}" class="w-20 h-8 px-2 bg-white border-b border-cg-50 mono"/><button data-cam-ok="${l.id}" class="h-8 px-3 bg-ib-60 text-white font-semibold">Cambiar año</button></div><div data-prog="${l.id}" class="hidden px-2 pb-2 -mt-1 bg-cg-10"><div class="flex justify-between text-[11px] text-cg-70 mb-1"><span>Leyendo páginas (también lo escrito a mano)…</span><span data-pp class="mono">0%</span></div><div class="h-1.5 bg-white"><div data-pb class="h-full bg-ib-60" style="width:0;transition:width .2s"></div></div></div>`).join('') || '<p class="text-sm text-cg-60">No hay documentos cargados.</p>'}</div>
      ${editar ? `<div class="mt-6 flex items-center gap-2"><label class="text-xs text-cg-70">Origen del año:</label><select id="org" class="h-9 px-2 bg-cg-10 text-sm">${['Digital', 'Físico digitalizado', 'Físico pendiente', 'En curso'].map(o => `<option ${o === b.origen ? 'selected' : ''}>${o}</option>`).join('')}</select></div>` : ''}`,
      editar ? `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cerrar</button><button id="mas" class="h-10 px-5 bg-ib-60 text-white text-sm">Cargar más PDF de ${y}</button>` : '');
    ov.addEventListener('click', async ev => {
      const l = ev.target.closest('[data-lote]'); if (l) App.openDoc(null, `${C.Plural} ${y}`, '', App.url(`${C.api}/lotes/${l.dataset.lote}/pdf`));
      const cam = ev.target.closest('[data-cam]'); if (cam) { const bx = ov.querySelector(`[data-cam-box="${cam.dataset.cam}"]`); bx.hidden = !bx.hidden; return; }
      const al = ev.target.closest('[data-anio-lote]'), co = ev.target.closest('[data-cam-ok]');
      if (al || co) {
        const id = al ? al.dataset.anioLote : co.dataset.camOk, a = al ? al.dataset.a : ov.querySelector(`[data-cam-box="${id}"] input`).value;
        if (!/^\d{4}$/.test(a)) { App.toast('Escriba el año (aaaa)', 'wr'); return; }
        try { await cambiarAnioLote(id, a); } catch (err) { return; }
        App.closeDrawer();
        App.toast(+a === y ? 'Aviso descartado' : `PDF pasado a ${a}`, 'ok', +a === y ? `El PDF se queda en ${y}.` : `Todos sus registros quedaron en ${a}.`);
        return;
      }
      const bl = ev.target.closest('[data-borrar-lote]'); if (bl) {
        if (!bl.dataset.seguro) { bl.dataset.seguro = 1; bl.innerHTML = '<span class="text-xs font-semibold px-1">¿Eliminar? Clic otra vez</span>'; bl.classList.add('bg-er-bg'); return; }
        try { const r = await App.api(`${C.api}/lotes/${bl.dataset.borrarLote}`, { method: 'DELETE' }); App.closeDrawer(); App.toast('PDF eliminado', 'info', `Se quitaron ${r.registros} registros. El PDF quedó en la carpeta de descartados.`); await cargarDatos(); kpis(); show(actual); } catch (err) {}
        return;
      }
      const r = ev.target.closest('[data-releer]'); if (r) {
        r.disabled = true;
        let lote;
        try { lote = await App.api(`${C.api}/lotes/${r.dataset.releer}/reprocesar`, { method: 'POST' }); } catch (err) { r.disabled = false; return; }
        const box = ov.querySelector(`[data-prog="${lote.id}"]`); box.classList.remove('hidden');
        while (lote.estado === 'procesando') {
          await new Promise(res => setTimeout(res, 1500));
          lote = await App.api(`${C.api}/lotes/${lote.id}`);
          const pct = Math.round(lote.procesadas / (lote.paginas || 1) * 100);
          box.querySelector('[data-pb]').style.width = pct + '%'; box.querySelector('[data-pp]').textContent = pct + '%';
        }
        await cargarDatos(); kpis(); show(actual);
        if (lote.estado === 'error') App.toast('No se pudo leer el PDF', 'er', lote.error);
        else { App.closeDrawer(); App.toast('Lectura terminada', 'ok', `${sin.length} registros por revisar en "Sin asignar"`); show('sin'); }
      }
    });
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
      ov.querySelector('#bp').insertAdjacentHTML('beforeend', '<p class="text-xs text-cg-70 mt-2 flex gap-1.5"><span class="ms text-[15px] text-ib-60">info</span>Puede cerrar esta ventana y seguir usando el sistema: la lectura continúa y le avisaremos al terminar (el avance se ve arriba, junto a la campana).</p>');
      App.tareas.refrescar();
      while (true) {
        if (!document.body.contains(ov)) return; // cerró la ventana: avisa el indicador de arriba
        lotes = await Promise.all(lotes.map(l => App.api(C.api + '/lotes/' + l.id)));
        const hechas = lotes.reduce((a, l) => a + l.procesadas, 0), pct = Math.round(hechas / total * 100);
        ov.querySelector('#bpb').style.width = pct + '%'; ov.querySelector('#bpp').textContent = pct + '%';
        if (lotes.every(l => l.estado !== 'procesando')) break;
        await new Promise(r => setTimeout(r, 700));
      }
      const err = lotes.find(l => l.estado === 'error');
      lotes.forEach(l => App.tareas.visto(`${C.plural}-${l.id}`));
      ov.querySelector('#bpb').classList.replace('bg-ib-60', err ? 'bg-er' : 'bg-ok');
      const antesSin = sin.length;
      await cargarDatos(); kpis(); show(actual);
      const nuevosSin = sin.length - antesSin;
      ov.querySelector('#br').innerHTML = err ? `<div class="bg-er-bg text-er-tx p-4 text-sm">Error en ${esc(err.nombre_archivo)}: ${esc(err.error)}</div>`
        : `<div class="pop bg-ok-bg text-ok-tx p-4 flex gap-3"><span class="ms fill">task_alt</span><div class="text-sm"><strong>${C.Plural} ${y}: PDF procesados.</strong><br/>${total} páginas leídas · ${nuevosSin} enviadas a "Sin asignar".</div></div>`;
      const otros = lotes.filter(l => l.anio_leido);
      if (otros.length) {
        ov.querySelector('#br').insertAdjacentHTML('beforeend', `<div class="pop mt-3 bg-wr-bg text-wr-tx p-4 space-y-2"><div class="font-semibold flex items-center gap-2"><span class="ms">warning</span>Revise el año</div>${otros.map(l => `<div class="text-sm"><strong>${esc(l.nombre_archivo)}</strong>: usted eligió ${l.anio}, pero las hojas parecen de <strong>${l.anio_leido}</strong>.<div class="flex gap-2 mt-1.5"><button data-fix="${l.id}" data-a="${l.anio_leido}" class="h-8 px-3 bg-wr-tx text-white text-xs font-semibold">Pasar a ${l.anio_leido}</button><button data-fix="${l.id}" data-a="${l.anio}" class="h-8 px-3 bg-white/60 hover:bg-white text-xs font-semibold">Es de ${l.anio}</button></div></div>`).join('')}</div>`);
        ov.querySelectorAll('[data-fix]').forEach(b => b.onclick = async () => {
          try { await cambiarAnioLote(b.dataset.fix, b.dataset.a); } catch (e) { return; }
          b.parentElement.innerHTML = `<span class="text-xs font-semibold">Queda en ${b.dataset.a}.</span>`;
        });
      }
      if (!err) App.toast(`${C.Plural} ${y}: PDF procesados`, otros.length ? 'wr' : 'ok', otros.length ? 'Revise el año: las hojas parecen de otro año' : `${nuevosSin} registros por asignar`);
    };
  };
  const nuevos = () => sin.filter(s => s.nuevo && s.propuesta);
  const prop = s => s.propuesta || {};
  const recargar = async () => { await App.reload(); await cargarDatos(); kpis(); show('sin'); };

  /** Formulario de registro con los datos leídos: se revisan y corrigen al lado de las páginas, y luego se confirma */
  const registrar = s => {
    const p = prop(s), impreso = p.fuente === 'listado impreso';
    const origen = (ok, txt) => `<span class="inline-flex items-center gap-1 text-[11px] ${ok ? 'text-ok-tx' : 'text-wr-tx'}"><span class="ms text-[13px]">${ok ? 'verified' : 'draw'}</span>${txt}</span>`;
    const f = (n, l, v, nota = '', extra = '') => `<div><div class="flex items-center justify-between gap-2 mb-1"><label for="rf-${n}" class="text-xs text-cg-70">${l}</label>${nota}</div><input id="rf-${n}" name="${n}" value="${esc(v || '')}" ${extra} class="w-full h-10 px-3 bg-cg-10 border-b-2 border-ib-60 text-sm focus:bg-white"/></div>`;
    const pags = []; for (let n = s.pagina; n <= (s.pagina_fin || s.pagina); n++) pags.push(n);
    const ov = App.drawer('Revisar datos y registrar al empleado', `
      <div class="grid md:grid-cols-2 gap-5">
        <div class="space-y-4 md:sticky md:top-0 self-start">
          <div class="bg-ib-10 text-ib-80 text-xs p-3 flex gap-2"><span class="ms text-[16px]">edit_note</span><span>Estos son los datos que el sistema leyó. Compárelos con las páginas de la derecha, <strong>corrija lo que esté mal</strong> y pulse <strong>Confirmar y registrar</strong>.</span></div>
          <form id="rf" class="space-y-4">
            ${f('nombre', 'Nombre completo *', p.nombre || (s.nombre !== 'Ilegible' ? s.nombre : ''), origen(impreso, impreso ? 'del listado impreso' : 'escrito a mano: verifíquelo'), 'required minlength="3" autocomplete="off"')}
            <div id="rf-existe"></div>
            <div class="grid grid-cols-2 gap-4">
              ${f('cedula', 'Cédula', p.cedula || (s.ci !== 'Ilegible' ? s.ci : ''), origen(false, 'a mano: verifíquela'), 'placeholder="Vacía si no se lee" autocomplete="off"')}
              ${f('id', 'N° de empleado', p.codigo || s.codigo, p.codigo ? origen(impreso, impreso ? 'del listado' : 'a mano') : '', 'placeholder="Vacío = provisional" autocomplete="off"')}
            </div>
            <div class="grid grid-cols-2 gap-4">${f('cargo', 'Cargo', '')}${f('area', 'Área', '')}</div>
          </form>
          <p class="text-[11px] text-cg-60 flex gap-1"><span class="ms text-[14px]">info</span>Si la cédula no se lee o no aparece, déjela vacía: se registra igual y el sistema le recordará completarla.</p>
          ${p.correo ? `<p class="text-[11px] text-cg-60">Correo leído: <span class="mono">${esc(p.correo)}</span></p>` : ''}
        </div>
        <div class="space-y-3">
          <div class="text-xs text-cg-70 flex items-center justify-between"><span>${esc(s.paginas || s.pag)} del documento</span>${s.tiene_archivo ? '<button id="rf-pdf" class="text-ib-60 hover:underline">Abrir en PDF</button>' : ''}</div>
          ${s.tiene_archivo ? pags.map(n => `<img src="${App.url(`${C.api}/lotes/${s.lote_id}/pagina/${n}.png`)}" alt="Página ${n}" class="w-full bg-white border border-cg-20" loading="lazy"/>`).join('') : '<div class="bg-cg-10 p-6 text-sm text-cg-60 text-center">Sin archivo</div>'}
        </div>
      </div>`,
      `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cancelar</button><button id="rf-ok" class="h-10 px-5 bg-ib-60 hover:bg-ib-hover text-white text-sm font-semibold inline-flex items-center gap-2"><span class="ms text-[18px]">how_to_reg</span>Confirmar y registrar</button>`, 'max-w-5xl');
    const pdfBtn = ov.querySelector('#rf-pdf');
    if (pdfBtn) pdfBtn.onclick = () => App.openDoc(null, `${s.tipo} ${s.anio}`, s.pag, App.url(`${C.api}/${s.id}/pdf`));
    setTimeout(() => { const i = ov.querySelector('#rf-nombre'); if (i) { i.focus(); i.select(); } }, 80);
    // ¿Ya está registrado? En vez de registrarlo dos veces, se le asigna este documento
    App.avisoExistentes(ov.querySelector('#rf'), ov.querySelector('#rf-existe'), { texto: 'Es este: asignarle el documento', icono: 'link', alElegir: async emp => {
      try { await App.api(`${C.api}/${s.id}/asignar`, { body: { empleado_id: emp.id } }); } catch (err) { return; }
      App.closeDrawer(); App.toast(C.ok, 'ok', `Asociado a ${emp.nombre} (ya estaba registrado)`);
      await recargar();
    } });
    ov.querySelector('#rf-ok').onclick = async () => {
      const fm = ov.querySelector('#rf'); if (!fm.reportValidity()) return;
      try {
        const r = await App.api(`${C.api}/${s.id}/registrar-empleado`, { body: Object.fromEntries(new FormData(fm)) });
        App.closeDrawer(); App.toast('Empleado registrado', 'ok', `${r.nombre} · ${r.asignados} documento(s) asociado(s)`);
        await recargar();
      } catch (err) {}
    };
  };

  /** Revisión en bloque: tabla editable con todas las personas nuevas */
  const registrarTodos = () => {
    const lista = nuevos();
    const ov = App.drawer(`Registrar ${lista.length} empleados nuevos`, `
      <p class="text-sm text-cg-70 mb-3">Revise los datos leídos (algunos escritos a mano). Puede corregirlos aquí o desmarcar a quien no quiera registrar todavía. Haga clic en la página para ver el documento.</p>
      <div class="overflow-x-auto"><table class="w-full text-sm min-w-[760px]"><thead><tr class="bg-cg-10 text-[11px] uppercase h-9 text-left"><th class="px-2 w-8"><input type="checkbox" id="rt-all" checked/></th><th class="px-2">Pág.</th><th class="px-2">Nombre completo</th><th class="px-2 w-40">Cédula</th><th class="px-2 w-32">N° empleado</th></tr></thead>
      <tbody class="divide-y divide-cg-20">${lista.map(s => { const p = prop(s), falta = !p.nombre; return `<tr data-rt="${s.id}" class="${falta ? 'bg-wr-bg/40' : ''}">
        <td class="px-2"><input type="checkbox" data-chk ${falta ? '' : 'checked'}/></td><td class="px-2"><button data-ver="${s.id}" class="text-ib-60 hover:underline mono text-xs whitespace-nowrap">${esc(s.pag.split('·').pop().trim())}</button></td>
        <td class="px-2 py-1.5"><input data-k="nombre" value="${esc(p.nombre || '')}" class="w-full h-8 px-2 bg-cg-10 text-sm"/><div data-dup></div></td>
        <td class="px-2"><input data-k="cedula" value="${esc(p.cedula || '')}" placeholder="Falta (se pedirá luego)" title="Puede registrarlo sin cédula: el sistema le recordará completarla" class="w-full h-8 px-2 bg-cg-10 mono text-xs ${p.cedula ? '' : 'ring-1 ring-wr'}"/></td>
        <td class="px-2"><input data-k="id" value="${esc(p.codigo || '')}" class="w-full h-8 px-2 bg-cg-10 mono text-xs"/></td></tr>`; }).join('')}</tbody></table></div>
      <div id="rt-res" class="mt-4"></div>`,
      `<button data-close class="h-10 px-4 bg-cg-20 text-sm">Cancelar</button><button id="rt-ok" class="h-10 px-5 bg-ib-60 text-white text-sm">Registrar seleccionados</button>`, 'max-w-4xl');
    // ¿Alguno ya está registrado? Se avisa en su fila, se desmarca y se puede asignar al existente
    const revisarFila = (tr, inicial = false) => {
      const v = k => (tr.querySelector(`[data-k="${k}"]`) || {}).value || '';
      const m = App.similares({ nombre: v('nombre'), cedula: v('cedula'), id: v('id') }, undefined, { estricto: inicial })[0];
      tr.querySelector('[data-dup]').innerHTML = m ? `<div class="mt-1 flex items-center gap-2 flex-wrap text-[11px] text-wr-tx"><span class="ms text-[14px]">group</span>¿Ya registrado? <a href="expediente.html?id=${encodeURIComponent(m.e.id)}" target="_blank" rel="noopener" class="font-semibold underline">${esc(m.e.nombre)}</a> <span class="mono">${esc(m.e.ci || 'sin cédula')}</span> (${m.motivo})<button type="button" data-asig="${esc(m.e.id)}" class="h-6 px-2 bg-ib-60 text-white font-semibold">Asignar a este</button></div>` : '';
      if (m && inicial) tr.querySelector('[data-chk]').checked = false;
    };
    ov.querySelectorAll('[data-rt]').forEach(tr => revisarFila(tr, true));
    ov.addEventListener('input', ev => { const tr = ev.target.closest('[data-rt]'); if (tr && ev.target.dataset.k) revisarFila(tr); });
    ov.addEventListener('click', async ev => {
      const b = ev.target.closest('[data-asig]'); if (!b) return;
      const tr = b.closest('[data-rt]'), emp = App.emp(b.dataset.asig); b.disabled = true;
      try { await App.api(`${C.api}/${tr.dataset.rt}/asignar`, { body: { empleado_id: emp.id } }); } catch (err) { b.disabled = false; return; }
      tr.classList.add('bg-ok-bg'); tr.querySelector('[data-chk]').checked = false; tr.querySelector('[data-chk]').disabled = true;
      tr.querySelector('[data-dup]').innerHTML = `<div class="mt-1 text-[11px] text-ok-tx">Asignado a ${esc(emp.nombre)}</div>`;
      recargar();
    });
    ov.querySelector('#rt-all').onchange = ev => ov.querySelectorAll('[data-chk]:not(:disabled)').forEach(c => c.checked = ev.target.checked);
    ov.addEventListener('click', ev => { const v = ev.target.closest('[data-ver]'); if (v) { const s = sin.find(x => x.id === +v.dataset.ver); App.openDoc(null, `${s.tipo} ${s.anio}`, s.pag, App.url(`${C.api}/${s.id}/pdf`)); } });
    ov.querySelector('#rt-ok').onclick = async () => {
      const filas = [...ov.querySelectorAll('[data-rt]')].filter(tr => tr.querySelector('[data-chk]').checked);
      if (!filas.length) { App.toast('No hay nadie seleccionado', 'wr'); return; }
      const ok = ov.querySelector('#rt-ok'); ok.disabled = true;
      let hechos = 0, docs = 0; const errores = [];
      for (const tr of filas) {
        const body = Object.fromEntries([...tr.querySelectorAll('[data-k]')].map(i => [i.dataset.k, i.value.trim()]));
        ok.textContent = `Registrando ${hechos + errores.length + 1} de ${filas.length}…`;
        try { const r = await App.api(`${C.api}/${tr.dataset.rt}/registrar-empleado`, { body, quiet: true }); hechos++; docs += r.asignados; tr.classList.add('bg-ok-bg'); tr.querySelector('[data-chk]').checked = false; }
        catch (err) { errores.push(`${body.nombre || 'Sin nombre'}: ${err.message}`); tr.classList.add('bg-er-bg'); }
      }
      ov.querySelector('#rt-res').innerHTML = `<div class="bg-ok-bg text-ok-tx p-3 text-sm"><strong>${hechos}</strong> empleados registrados · <strong>${docs}</strong> documentos asociados</div>${errores.length ? `<div class="bg-er-bg text-er-tx p-3 text-xs mt-2 max-h-40 overflow-auto">${errores.map(esc).join('<br/>')}</div>` : ''}`;
      ok.textContent = 'Registrar seleccionados'; ok.disabled = false;
      App.toast(`${hechos} empleados registrados`, hechos ? 'ok' : 'wr', errores.length ? `${errores.length} con problemas: revíselos` : '');
      await recargar();
    };
  };

  $('cargar').onclick = () => cargar();
  $('indiv').onclick = () => App.bonoIndividual(null, async () => { await cargarDatos(); kpis(); show(actual); }, C.clase);
  $('panel').addEventListener('click', async ev => {
    const y = ev.target.closest('[data-y]'); if (y) return detalle(+y.dataset.y);
    if (ev.target.closest('#reg-todos')) return registrarTodos();
    if (ev.target.closest('#desde-ok')) {
      const a = +$('desde').value, max = new Date().getFullYear();
      if (!(a >= 1950 && a <= max)) { App.toast(`Escriba un año entre 1950 y ${max}`, 'wr'); return; }
      const r = await App.api(`${C.api}/primer-anio`, { method: 'PUT', body: { anio: a } });
      await cargarDatos(); kpis(); show(actual);
      App.toast(`Años desde ${r.primer_anio}`, 'ok', r.primer_anio < a ? `Hay documentos desde ${r.primer_anio}, por eso se muestran también.` : '');
      return;
    }
    const rg = ev.target.closest('[data-reg]'); if (rg) return registrar(sin.find(x => x.id === +rg.dataset.reg));
    const pv = ev.target.closest('[data-pv]'); if (pv) { const s = sin.find(x => x.id === +pv.dataset.pv); return App.openDoc(null, `${s.tipo} ${s.anio}`, s.pag, s.tiene_archivo ? App.url(`${C.api}/${s.id}/pdf`) : null); }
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
