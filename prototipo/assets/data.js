/* Datos de ejemplo ficticios para el prototipo. No corresponden a personas reales. */
window.DATA = {
  usuario: { nombre: 'Carlos Mendoza', rol: 'Especialista RRHH' },
  totalEmpleados: 248,

  tiposDocumento: [
    { key: 'contrato', nombre: 'Contrato de trabajo', corto: 'Contrato', icon: 'description', regla: 'Obligatorio', condicion: 'Tipo A o Tipo B (basta uno)', paginas: '2–4', keywords: ['Contrato de trabajo', 'tiempo indeterminado', 'tiempo determinado'], extraer: ['Tipo de contrato', 'Fecha de inicio'], grupo: '', activo: true },
    { key: 'cedula', nombre: 'Cédula de identidad', corto: 'Cédula', icon: 'badge', regla: 'Obligatorio', condicion: '', paginas: '1', keywords: ['Cédula de identidad', 'República Bolivariana de Venezuela'], extraer: ['Cédula', 'Nombre'], grupo: '', activo: true },
    { key: 'ivss', nombre: 'Seguro Social (IVSS)', corto: 'Seguro Social', icon: 'verified_user', regla: 'Obligatorio', condicion: '', paginas: '2', keywords: ['Instituto Venezolano de los Seguros Sociales', 'IVSS', '14-02'], extraer: ['Cédula', 'Fecha de ingreso'], grupo: '', activo: true },
    { key: 'riesgo', nombre: 'Notificación de Riesgo Laboral', corto: 'Riesgo laboral', icon: 'health_and_safety', regla: 'Obligatorio', condicion: '', paginas: '1–2', keywords: ['Notificación de riesgos', 'LOPCYMAT', 'INPSASEL'], extraer: ['Fecha'], grupo: '', activo: true },
    { key: 'rutagrama', nombre: 'Rutagrama', corto: 'Rutagrama', icon: 'route', regla: 'Obligatorio', condicion: '', paginas: '1', keywords: ['Rutagrama', 'ruta', 'domicilio'], extraer: ['Dirección'], grupo: '', activo: true },
    { key: 'vida', nombre: 'Seguro de Vida', corto: 'Seguro de Vida', icon: 'shield', regla: 'Obligatorio', condicion: '', paginas: '1–5', keywords: ['Póliza', 'Seguro de vida', 'beneficiarios'], extraer: ['Beneficiarios'], grupo: 'Paquete Seguro de Vida', activo: true },
    { key: 'matrimonio', nombre: 'Acta de matrimonio', corto: 'Acta matrimonio', icon: 'favorite', regla: 'Condicional', condicion: 'Si estado civil = Casado(a)', paginas: '1–2', keywords: ['Acta de matrimonio', 'Registro Civil', 'contrayentes'], extraer: ['Nombre del cónyuge', 'Cédula del cónyuge', 'Fecha'], grupo: 'Paquete Seguro de Vida', activo: true },
    { key: 'hijos', nombre: 'Partida de nacimiento / CI de hijo', corto: 'Partidas hijos', icon: 'family_restroom', regla: 'Condicional', condicion: 'Uno por cada hijo registrado', paginas: '1', keywords: ['Acta de nacimiento', 'presentado', 'nació'], extraer: ['Nombre del hijo', 'Fecha de nacimiento'], grupo: 'Paquete Seguro de Vida', activo: true }
  ],

  empleados: [
    { id: 'IBM-0482', nombre: 'María Alejandra Pérez Rodríguez', ci: 'V-12.345.678', cargo: 'Sr. Systems Engineer', area: 'Sistemas e Infraestructura', ingreso: '2014-05-12', civil: 'Casada', estado: 'Activo',
      conyuge: { nombre: 'Carlos Silva Méndez', ci: 'V-11.890.342' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'falta', vida: 'ok', matrimonio: 'rev' },
      hijos: [{ nombre: 'Luis Fernando Pérez Silva', nac: '2006-01-14', doc: 'rev' }, { nombre: 'Sofía Pérez Silva', nac: '2011-06-02', doc: 'ok' }] },
    { id: 'IBM-0511', nombre: 'José Gregorio Silva Blanco', ci: 'V-15.981.204', cargo: 'Tech Lead Cloud', area: 'Cloud & AI', ingreso: '2017-02-03', civil: 'Casado', estado: 'Activo',
      conyuge: { nombre: 'Andreína Torres', ci: 'V-16.204.118' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'ok', matrimonio: 'ok' },
      hijos: [{ nombre: 'Samuel Silva Torres', nac: '2014-03-20', doc: 'ok' }] },
    { id: 'IBM-0640', nombre: 'Valentina Mendoza Duarte', ci: 'V-18.420.912', cargo: 'HR Business Partner', area: 'Recursos Humanos', ingreso: '2019-09-18', civil: 'Soltera', estado: 'Activo',
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'rev', riesgo: 'falta', rutagrama: 'ok', vida: 'ok' }, hijos: [] },
    { id: 'IBM-0319', nombre: 'Carlos Eduardo Rivas', ci: 'V-10.892.401', cargo: 'Infrastructure Architect', area: 'Sistemas e Infraestructura', ingreso: '2009-11-01', civil: 'Casado', estado: 'Activo',
      conyuge: { nombre: 'Mariela Ruiz', ci: 'V-11.402.876' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'falta', matrimonio: 'ok' },
      hijos: [{ nombre: 'Diego Rivas Ruiz', nac: '2001-04-10', doc: 'ok' }, { nombre: 'Camila Rivas Ruiz', nac: '2006-02-20', doc: 'ok' }, { nombre: 'Tomás Rivas Ruiz', nac: '2012-09-01', doc: 'ok' }] },
    { id: 'IBM-0588', nombre: 'Elena Coromoto Zambrano', ci: 'V-16.711.025', cargo: 'Data Consultant', area: 'IBM Consulting', ingreso: '2018-07-14', civil: 'Divorciada', estado: 'Activo',
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'falta', riesgo: 'ok', rutagrama: 'falta', vida: 'ok' },
      hijos: [{ nombre: 'Paola Zambrano', nac: '2008-10-05', doc: 'rev' }, { nombre: 'Iván Zambrano', nac: '2013-01-22', doc: 'ok' }] },
    { id: 'IBM-0402', nombre: 'Rafael González Mora', ci: 'V-14.301.882', cargo: 'Arquitecto de Soluciones', area: 'Cloud & AI', ingreso: '2012-03-05', civil: 'Casado', estado: 'Activo',
      conyuge: { nombre: 'Lucía Paredes', ci: 'V-14.998.120' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'ok', matrimonio: 'ok' },
      hijos: [{ nombre: 'Ana Victoria González', nac: '2005-12-10', doc: 'ok' }, { nombre: 'Andrés González', nac: '2003-07-11', doc: 'ok' }] },
    { id: 'IBM-0287', nombre: 'Carmen Yánez Ortega', ci: 'V-11.115.340', cargo: 'Líder Técnico', area: 'IBM Consulting', ingreso: '2008-06-16', civil: 'Casada', estado: 'Activo',
      conyuge: { nombre: 'Héctor Blanco', ci: 'V-10.554.203' },
      docs: { contrato: 'ok', cedula: 'rev', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'ok', matrimonio: 'falta' },
      hijos: [{ nombre: 'José Manuel Yánez', nac: '2006-02-08', doc: 'ok' }] },
    { id: 'IBM-0702', nombre: 'Andrés Felipe Castillo', ci: 'V-19.230.554', cargo: 'Consultor SAP', area: 'IBM Consulting', ingreso: '2021-01-11', civil: 'Soltero', estado: 'Activo',
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'rev', rutagrama: 'ok', vida: 'ok' }, hijos: [] },
    { id: 'IBM-0655', nombre: 'Gabriela Fernández León', ci: 'V-17.654.210', cargo: 'Project Manager', area: 'Operaciones', ingreso: '2020-02-17', civil: 'Casada', estado: 'Activo',
      conyuge: { nombre: 'Ricardo León', ci: 'V-16.887.019' },
      docs: { contrato: 'rev', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'ok', matrimonio: 'ok' },
      hijos: [{ nombre: 'Valeria Fernández', nac: '2005-12-30', doc: 'ok' }] },
    { id: 'IBM-0355', nombre: 'Luis Alberto Márquez', ci: 'V-13.908.776', cargo: 'Gerente de Ventas', area: 'Ventas', ingreso: '2011-08-22', civil: 'Casado', estado: 'Activo',
      conyuge: { nombre: 'Patricia Rondón', ci: 'V-13.110.452' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'falta', rutagrama: 'ok', vida: 'rev', matrimonio: 'ok' },
      hijos: [{ nombre: 'Sebastián Márquez', nac: '1999-05-05', doc: 'ok' }, { nombre: 'Isabella Márquez', nac: '2002-11-02', doc: 'ok' }] },
    { id: 'IBM-0731', nombre: 'Daniela Rojas Paredes', ci: 'V-20.112.983', cargo: 'Analista de Nómina', area: 'Recursos Humanos', ingreso: '2022-04-04', civil: 'Soltera', estado: 'Activo',
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'falta', vida: 'ok' },
      hijos: [{ nombre: 'Martina Rojas', nac: '2019-08-15', doc: 'rev' }] },
    { id: 'IBM-0298', nombre: 'Miguel Ángel Herrera', ci: 'V-12.876.540', cargo: 'Especialista de Seguridad', area: 'Sistemas e Infraestructura', ingreso: '2010-01-18', civil: 'Casado', estado: 'Egresado',
      conyuge: { nombre: 'Rosa Medina', ci: 'V-12.004.771' },
      docs: { contrato: 'ok', cedula: 'ok', ivss: 'ok', riesgo: 'ok', rutagrama: 'ok', vida: 'ok', matrimonio: 'ok' },
      hijos: [{ nombre: 'Gabriel Herrera', nac: '2000-01-01', doc: 'ok' }] }
  ],

  /* Elementos pendientes de la bandeja de revisión */
  bandeja: [
    { id: 'b1', emp: 'IBM-0482', doc: 'Acta de matrimonio', motivo: 'media', conf: 74, detalle: 'Sello del registro poco legible. Confirmar nombre y cédula del cónyuge.', revision: true },
    { id: 'b2', emp: 'IBM-0482', doc: 'Partida de nacimiento', motivo: 'fecha', conf: 78, detalle: 'Confirmar fecha de nacimiento extraída: 14/01/2006 (Luis Fernando Pérez Silva).', revision: true },
    { id: 'b3', emp: 'IBM-0482', doc: 'Página 15 (PDF 2)', motivo: 'desconocido', conf: 31, detalle: 'No coincide con ningún tipo de documento. Elegir tipo o descartar.', revision: true },
    { id: 'b4', emp: 'IBM-0640', doc: 'Seguro Social (IVSS)', motivo: 'media', conf: 68, detalle: 'Escaneo inclinado. Solo se detectó 1 de las 2 páginas esperadas.' },
    { id: 'b5', emp: 'IBM-0655', doc: 'Contrato de trabajo', motivo: 'media', conf: 72, detalle: 'No se pudo determinar si es Tipo A o Tipo B.' },
    { id: 'b6', emp: 'IBM-0588', doc: 'Partida de nacimiento', motivo: 'fecha', conf: 76, detalle: 'Confirmar fecha de nacimiento extraída: 05/10/2008 (Paola Zambrano).' },
    { id: 'b7', emp: 'IBM-0319', doc: 'Página 9 (PDF 1)', motivo: 'desconocido', conf: 28, detalle: 'Página manuscrita sin palabras clave reconocibles.' },
    { id: 'b8', emp: 'IBM-0287', doc: 'Cédula de identidad', motivo: 'media', conf: 71, detalle: 'Número de cédula parcialmente legible: V-11.11?.340.' },
    { id: 'b9', emp: 'IBM-0731', doc: 'Partida de nacimiento', motivo: 'fecha', conf: 80, detalle: 'Confirmar fecha de nacimiento extraída: 15/08/2019 (Martina Rojas).' },
    { id: 'b10', emp: 'IBM-0355', doc: 'Seguro de Vida', motivo: 'media', conf: 70, detalle: 'Se esperaban beneficiarios; la página 3 está cortada.' },
    { id: 'b11', emp: 'IBM-0511', doc: 'Página 3 (PDF 2)', motivo: 'desconocido', conf: 35, detalle: 'Posible documento adicional no catalogado.' },
    { id: 'b12', emp: 'IBM-0702', doc: 'Notificación de Riesgo Laboral', motivo: 'media', conf: 66, detalle: 'Coinciden 1 de 3 palabras clave. Verificar tipo.' }
  ],

  /* Lotes anuales de bonos */
  bonosAnios: [
    { anio: 2018, origen: 'Digital', docs: 4, registros: 212, asignados: 212 },
    { anio: 2019, origen: 'Digital', docs: 5, registros: 220, asignados: 216 },
    { anio: 2020, origen: 'Físico digitalizado', docs: 3, registros: 205, asignados: 197 },
    { anio: 2021, origen: 'Físico pendiente', docs: 0, registros: 0, asignados: 0 },
    { anio: 2022, origen: 'Digital', docs: 6, registros: 231, asignados: 231 },
    { anio: 2023, origen: 'Digital', docs: 6, registros: 238, asignados: 233 },
    { anio: 2024, origen: 'Digital', docs: 7, registros: 244, asignados: 236 },
    { anio: 2025, origen: 'Digital', docs: 7, registros: 247, asignados: 241 },
    { anio: 2026, origen: 'En curso', docs: 3, registros: 120, asignados: 120 }
  ],
  bonosSinAsignar: [
    { id: 's1', anio: 2019, nombre: 'GONZALES M. RAFAEL', ci: 'V-14.301.88?', tipo: 'Bono vacacional', pag: 'Bonos_2019_B.pdf · pág. 41', sugerido: 'IBM-0402', coincide: 88 },
    { id: 's2', anio: 2020, nombre: 'YANES CARMEN', ci: 'Ilegible', tipo: 'Bono de fin de año', pag: 'Bonos_2020.pdf · pág. 12', sugerido: 'IBM-0287', coincide: 81 },
    { id: 's3', anio: 2023, nombre: 'M. PEREZ R.', ci: 'V-12.345.678', tipo: 'Bono de productividad', pag: 'Bonos_2023_C.pdf · pág. 7', sugerido: 'IBM-0482', coincide: 96 },
    { id: 's4', anio: 2024, nombre: 'CASTILLO ANDRES F', ci: 'V-19.23O.554', tipo: 'Bono vacacional', pag: 'Bonos_2024_A.pdf · pág. 63', sugerido: 'IBM-0702', coincide: 90 },
    { id: 's5', anio: 2025, nombre: 'ROJAS P. DANIELA', ci: 'V-20.112.98?', tipo: 'Bono de fin de año', pag: 'Bonos_2025_B.pdf · pág. 19', sugerido: 'IBM-0731', coincide: 86 },
    { id: 's6', anio: 2025, nombre: 'ZAMBRANO E.', ci: 'Ilegible', tipo: 'Bono especial', pag: 'Bonos_2025_D.pdf · pág. 2', sugerido: 'IBM-0588', coincide: 74 }
  ],
  tiposBono: ['Bono vacacional', 'Bono de fin de año', 'Bono de productividad', 'Bono especial'],

  /* Carga de ejemplo: páginas y documentos detectados */
  demoArchivos: [{ nombre: 'Perez_Maria_V12345678_PDF1.pdf', paginas: 11, mb: '8.4' }, { nombre: 'Perez_Maria_V12345678_PDF2.pdf', paginas: 4, mb: '3.1' }],
  demoGrupos: [
    { id: 'g1', tipo: 'contrato', label: 'Contrato de trabajo · Tipo A', pages: [1, 2, 3], conf: 98, fields: [['Tipo de contrato', 'Tipo A'], ['Fecha de inicio', '12/05/2014']] },
    { id: 'g2', tipo: 'ivss', label: 'Seguro Social (IVSS)', pages: [4, 5], conf: 95, fields: [['Cédula', 'V-12.345.678'], ['Fecha de ingreso', '12/05/2014']] },
    { id: 'g3', tipo: 'riesgo', label: 'Notificación de Riesgo Laboral', pages: [6], conf: 92, fields: [['Fecha', '12/05/2014']] },
    { id: 'g4', tipo: 'cedula', label: 'Cédula de identidad', pages: [7], conf: 97, fields: [['Cédula', 'V-12.345.678'], ['Nombre', 'María Alejandra Pérez Rodríguez']] },
    { id: 'g5', tipo: 'vida', label: 'Seguro de Vida', pages: [8, 9, 10, 11], conf: 93, fields: [['Beneficiarios', '3 registrados']] },
    { id: 'g6', tipo: 'matrimonio', label: 'Acta de matrimonio', pages: [12], conf: 74, fields: [['Nombre del cónyuge', 'Carlos Silva Méndez'], ['Cédula del cónyuge', 'V-11.890.342'], ['Fecha', '18/07/2004']], nota: 'Sello del registro poco legible.' },
    { id: 'g7', tipo: 'hijos', label: 'Partida de nacimiento', pages: [13], conf: 78, fields: [['Nombre del hijo', 'Luis Fernando Pérez Silva'], ['Fecha de nacimiento', '14/01/2006']], hijo: true },
    { id: 'g8', tipo: 'hijos', label: 'Partida de nacimiento', pages: [14], conf: 91, fields: [['Nombre del hijo', 'Sofía Pérez Silva'], ['Fecha de nacimiento', '02/06/2011']], hijo: true },
    { id: 'g9', tipo: null, label: 'Página no reconocida', pages: [15], conf: 31, fields: [] }
  ]
};
