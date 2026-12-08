// Genera la presentación de la exposición del gemelo digital térmico (docs/Presentacion_Gemelo_Termico_Caride_Alex.pptx)
// con la estética del cuadro de mando: fondo de rejilla, etiquetas monoespaciadas, cifras en neón y esquinas de visor.
// Las cifras se leen de los resultados guardados en docs/ y modelos/, y las figuras salen de figuras_presentacion.py.
// Uso. tools\node\node.exe src\presentacion\generar_presentacion.js [--completa] (con NODE_PATH en src\presentacion\node_modules)
const fs = require('fs')
const path = require('path')
const pptxgen = require('pptxgenjs')

const RAIZ = path.resolve(__dirname, '..', '..')
const leer = (r) => JSON.parse(fs.readFileSync(path.join(RAIZ, r), 'utf8'))
const ultimo = (dir, pref) => fs.readdirSync(path.join(RAIZ, dir)).filter((f) => f.startsWith(pref) && f.endsWith('.json')).sort().pop()
const FIG = (f) => path.join(RAIZ, 'docs', 'figuras', f)
// proporción real de un PNG leída de su cabecera IHDR, para no deformar ninguna figura
const proporcion = (f) => { const b = fs.readFileSync(FIG(f)); return b.readUInt32BE(16) / b.readUInt32BE(20) }
const alto = (f, w) => (f.endsWith('.png') ? w / proporcion(f) : w / 1.778)
const n = (x, d = 1) => (x === null || x === undefined ? '--' : Number(x).toFixed(d).replace('.', ','))

// ---------------------------------------------------------------- datos
const AB = leer(`docs/verificacion/${ultimo('docs/verificacion', 'ab_')}`)
const ind = AB.indicadores
const VAL = leer('modelos/MOD-001/v1.1/validacion.json')
const val = Object.values(VAL.conjuntos).filter((c) => c.rol === 'validacion').map((c) => c.variantes.completo.h30)
const nTr = val.reduce((s, x) => s + x.n_transitorios, 0)
const tm = val.reduce((s, x) => s + x.mae_modelo_transitorios * x.n_transitorios, 0) / nTr
const tp = val.reduce((s, x) => s + x.mae_persistencia_transitorios * x.n_transitorios, 0) / nTr
const BUCLE = leer('docs/ensayos/validacion_bucle_cerrado_v11.json')
const REST = leer(`docs/verificacion/${ultimo('docs/verificacion', 'prueba_restauracion_')}`)
const SERV = leer(`docs/verificacion/${ultimo('docs/verificacion', 'prueba_servicios_ihm_')}`)
const cuenta = leer('docs/verificacion/matriz_resultado.json').cuenta

// ---------------------------------------------------------------- tema y estilo del gemelo
const THEME = {
  name: 'Gemelo termico', headFontFace: 'Segoe UI Semibold', bodyFontFace: 'Segoe UI',
  colors: { dk1: '000000', lt1: 'FFFFFF', dk2: '0B1220', lt2: 'CBD5E1', accent1: '00D4E6', accent2: 'FF8A3D', accent3: '34D399',
    accent4: 'A78BFA', accent5: 'FF2A2A', accent6: '0891B2', hlink: '00D4E6', folHlink: 'A78BFA' },
}
const K = { cian: '00D4E6', naranja: 'FF8A3D', verde: '34D399', violeta: 'A78BFA', rojo: 'FF2A2A', amarillo: 'FACC15', tenue: '64748B', claro: 'CBD5E1', blanco: 'FFFFFF', linea: '1E3A44' }
const MONO = 'Consolas'

const pres = new pptxgen()
pres.layout = 'LAYOUT_16x9'
pres.author = 'Alex Caride'
pres.title = 'Gemelo digital térmico'
pres.subject = 'Proyecto final, Empresa Inteligente y Gemelos Digitales'
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace }
const C = pres.SchemeColor
const FONDO = { path: FIG('pres_fondo.png') }

pres.defineSlideMaster({ title: 'PORTADA', background: { color: '000000' }, objects: [] })
pres.defineSlideMaster({
  title: 'GEMELO', background: FONDO,
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.55, y: 0.52, w: 8.9, h: 0.62, fontSize: 26, color: C.background1, align: 'left', valign: 'top', margin: 0 }, text: '' } },
    { text: { text: 'GEMELO TÉRMICO  ·  PC1', options: { x: 0.55, y: 5.25, w: 4, h: 0.22, fontFace: MONO, fontSize: 8, color: K.tenue, charSpacing: 3, margin: 0 } } },
  ],
  slideNumber: { x: 9.05, y: 5.22, w: 0.4, h: 0.25, fontFace: MONO, fontSize: 8, color: K.tenue, align: 'right' },
})

const T = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, color: C.background2, fontSize: 13, valign: 'top', ...o })
const ceja = (s, t, color = K.cian) => T(s, t, { x: 0.55, y: 0.25, w: 8, h: 0.22, fontFace: MONO, fontSize: 10, color, charSpacing: 4, objectName: 'Etiqueta de sección' })
const brillo = (color, size = 10) => ({ size, opacity: 0.45, color })
// esquinas de visor (HUD) alrededor de una zona, el motivo de toda la presentación
const visor = (s, x, y, w, h, color = K.cian, l = 0.28, nombre = 'Visor') => {
  const linea = { color, width: 1.5 }
  ;[[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]].forEach(([px, py, dx, dy], i) => {
    s.addShape(pres.shapes.LINE, { x: dx > 0 ? px : px - l, y: py, w: l, h: 0, line: linea, objectName: `${nombre} esquina ${i} h` })
    s.addShape(pres.shapes.LINE, { x: px, y: dy > 0 ? py : py - l, w: 0, h: l, line: linea, objectName: `${nombre} esquina ${i} v` })
  })
}
// cifra en neón con su etiqueta monoespaciada debajo, sin caja
const cifra = (s, x, y, w, valor, etiqueta, color, tam = 40, nombre = 'Cifra') => {
  T(s, valor, { x, y, w, h: tam / 72 * 1.15, fontFace: MONO, fontSize: tam, bold: true, color, glow: brillo(color, 12), objectName: `${nombre} valor` })
  T(s, etiqueta.toUpperCase(), { x, y: y + tam / 72 * 1.18, w, h: 0.45, fontFace: MONO, fontSize: 9, color: K.tenue, charSpacing: 2, objectName: `${nombre} etiqueta` })
}
const punto = (s, x, y, color, nombre) => s.addShape(pres.shapes.OVAL, { x, y, w: 0.1, h: 0.1, fill: { color }, line: { color, width: 0 }, objectName: nombre })
const imagen = (s, f, x, y, w, h, nombre, color) => {
  s.addImage({ path: FIG(f), x, y, w, h, altText: nombre, objectName: nombre })
  if (color) visor(s, x - 0.08, y - 0.08, w + 0.16, h + 0.16, color, 0.26, nombre)
}
// Dos versiones. Por defecto la de la exposición, 7 diapositivas y 7 min en total con la demo incluida
// (docs/Presentacion_Gemelo_Termico_Caride_Alex.pptx), y con --completa la de 14 diapositivas, unos 15 min con la demo
// (docs/Presentacion_Gemelo_Termico_Caride_Alex_completa.pptx). Cada diapositiva es una función y cada versión elige
// cuáles y en qué orden. Las secciones y la numeración de las etiquetas se ponen solas.
const CORTA = !process.argv.includes('--completa')
let SECCION = null
let NUM = 0
const diapositiva = (master) => pres.addSlide({ masterName: master, sectionTitle: SECCION })
const nueva = (eyebrow, titulo, colorCeja) => {
  const s = diapositiva('GEMELO')
  ceja(s, `${String(++NUM).padStart(2, '0')}  ·  ${eyebrow}`, colorCeja)
  s.addText(titulo, { placeholder: 'title' })
  return s
}
const D = {}

// ---------------------------------------------------------------- portada
D.portada = () => {
const s = diapositiva('PORTADA')
s.addImage({ path: FIG('pres_portada.png'), x: 10 - 5.625 * proporcion('pres_portada.png'), y: 0, w: 5.625 * proporcion('pres_portada.png'), h: 5.625, altText: 'Render del portátil en el gemelo con el procesador caliente', objectName: 'Render de portada' })
s.addImage({ path: FIG('pres_velo.png'), x: 0, y: 0, w: 6.6, h: 5.625, altText: 'Velo de lectura', objectName: 'Velo de lectura' })
T(s, 'PROYECTO FINAL  ·  GEMELOS DIGITALES', { x: 0.55, y: 0.55, w: 4.3, h: 0.25, fontFace: MONO, fontSize: 9, color: K.cian, charSpacing: 3, objectName: 'Etiqueta de portada' })
T(s, 'Gemelo digital', { x: 0.55, y: 1.35, w: 4.3, h: 0.7, fontFace: 'Segoe UI Semibold', fontSize: 38, color: C.background1, objectName: 'Título línea 1' })
T(s, 'térmico', { x: 0.55, y: 2.0, w: 4.3, h: 0.7, fontFace: 'Segoe UI Semibold', fontSize: 38, color: K.cian, glow: brillo(K.cian, 14), objectName: 'Título línea 2' })
T(s, 'Predice la temperatura del procesador 30 s por delante y lo limita antes de que el firmware lo frene', { x: 0.55, y: 2.95, w: 3.7, h: 1.0, fontSize: 14, color: K.claro, objectName: 'Lema' })
T(s, [{ text: 'ALEX CARIDE', options: { color: C.background1, breakLine: true } }, { text: 'UIE 2026-2027' }],
  { x: 0.55, y: 4.55, w: 4.2, h: 0.5, fontFace: MONO, fontSize: 9, color: K.tenue, charSpacing: 2, objectName: 'Autoría' })
visor(s, 0.25, 0.25, 9.5, 5.125, K.cian, 0.35, 'Marco de portada')
s.addNotes('Presentación del proyecto. El activo es el propio portátil del alumno, un Lenovo IdeaPad Slim 3 con un i7-13620H y sin gráfica dedicada. El gemelo lee la telemetría que el equipo ya expone, predice la temperatura del procesador 30 y 60 s por delante y, si va a llegar al freno térmico, limita el procesador antes de que ocurra. La imagen es el propio gemelo, el portátil en 3D con el procesador caliente. ' +
  (CORTA ? 'Unos 10 s. Duración total de 7 min con la demostración incluida.' : 'Duración prevista de unos 15 min con la demostración.'))
}

// ---------------------------------------------------------------- problema
D.problema = () => {
const s = nueva('EL PROBLEMA', 'El turbo lleva el chip al freno térmico en segundos')
cifra(s, 0.55, 1.45, 2.8, '94,5 °C', 'el firmware baja la frecuencia', K.rojo, 38, 'Freno')
cifra(s, 0.55, 2.7, 2.8, '47 W', 'de turbo frente a 25 W sostenidos', K.naranja, 38, 'Turbo')
cifra(s, 0.55, 3.95, 2.8, '22 s', 'de 47 a 94 °C al empezar la carga', K.cian, 38, 'Rapidez')
imagen(s, 'pres_fabrica.png', 3.55, 1.3, 5.95, alto('pres_fabrica.png', 5.95), 'Ensayo con el perfil de fábrica')
s.addNotes('El hallazgo de los ensayos. Al empezar una carga intensa la plataforma concede un turbo de hasta 47 W durante 60 a 120 s y el chip llega a 94-95 °C, donde el firmware baja la frecuencia. Ese freno es el throttling que se quiere evitar. Ocurre en unos 20 s, demasiado rápido para reaccionar a un umbral, hace falta prever. La gráfica es el ensayo de 25 min con el perfil de fábrica, arriba la temperatura y abajo la potencia, con cada turbo marcado por encima de PL1.' +
  (CORTA ? ' Unos 45 s. Añadir en una frase que el ventilador no se puede mover desde el software (lo gobierna el controlador de Lenovo), así que el gemelo actúa sobre el estado máximo del procesador.' : ''))
}

// ---------------------------------------------------------------- marco formal
D.marco = () => {
const s = nueva('QUÉ LO HACE GEMELO', 'Un gemelo digital, no un control de ventiladores')
imagen(s, 'pres_planta.png', 0.6, 1.35, 3.3, alto('pres_planta.png', 3.3), 'Portátil visto en planta', K.cian)
const marco = [
  ['S', 'ESTADO FÍSICO', 'Temperatura del chip, el difusor y las aletas', K.cian],
  ['O', 'OBSERVACIONES', '16 señales cada 1 a 5 s con calidad y coherencia', K.cian],
  ['U', 'CONTROL', 'Estado máximo del procesador, de 60 a 100 %', K.naranja],
  ['D', 'ESTADO DIGITAL', 'MOD-001, circuito RC, turbo y observador de Kalman', K.violeta],
  ['Q', 'INTERÉS', 'Temperatura a 30 y 60 s y freno previsto', K.violeta],
  ['R', 'RECOMPENSA', 'Throttling evitado con poca pérdida de trabajo', K.verde],
]
marco.forEach(([l, t, d, col], i) => {
  const y = 1.32 + i * 0.62
  T(s, l, { x: 4.45, y, w: 0.45, h: 0.5, fontFace: MONO, fontSize: 24, bold: true, color: col, glow: brillo(col, 10), objectName: `Marco ${l} letra` })
  T(s, t, { x: 5.05, y: y + 0.02, w: 4.4, h: 0.22, fontFace: MONO, fontSize: 9, color: col, charSpacing: 3, objectName: `Marco ${l} título` })
  T(s, d, { x: 5.05, y: y + 0.24, w: 4.4, h: 0.3, fontSize: 12, color: K.claro, objectName: `Marco ${l} texto` })
})
const yMad = 1.35 + alto('pres_planta.png', 3.3) + 0.3
T(s, 'NIVEL 4 DE 5', { x: 0.6, y: yMad, w: 3.3, h: 0.42, fontFace: MONO, fontSize: 22, bold: true, color: K.cian, glow: brillo(K.cian, 10), objectName: 'Nivel de madurez' })
T(s, 'PRESCRIPTIVO  ·  GEMELO, NO SOMBRA', { x: 0.6, y: yMad + 0.45, w: 3.75, h: 0.22, fontFace: MONO, fontSize: 9, color: K.tenue, charSpacing: 1, objectName: 'Madurez etiqueta' })
s.addNotes('El marco formal de la asignatura aplicado al sistema. Lo que lo hace gemelo y no un simple control es que el modelo predice la temperatura futura en lugar de reaccionar a un umbral, y que el bucle se cierra de forma automática sobre el activo real, con una vuelta a fábrica garantizada si algo falla. En la escala de madurez de la guía es un nivel 4, prescriptivo, porque el gemelo ejecuta la acción. No es una sombra digital, que solo copiaría los datos del activo y dejaría la decisión a una persona, demasiado lenta para un turbo que llega al freno en 20 s. Tampoco es un nivel 5, que exigiría aprendizaje continuo y coordinación entre varios gemelos, el modelo se recalibra fuera de línea con revisión humana.')
}

// ---------------------------------------------------------------- fase 0
D.fase0 = () => {
const s = nueva('FASE 0, VIABILIDAD', 'Se lee casi todo, pero solo se puede mover el límite')
imagen(s, 'pres_aire.png', 5.25, 1.35, 4.25, alto('pres_aire.png', 4.25), 'Ventiladores y aletas del portátil', K.naranja)
T(s, 'LECTURA', { x: 0.55, y: 1.35, w: 4.3, h: 0.25, fontFace: MONO, fontSize: 10, color: K.verde, charSpacing: 4, objectName: 'Lectura título' })
const leidas = ['Temperatura, potencia y frecuencia con LibreHardwareMonitor y PawnIO', 'RPM del ventilador por la WMI de Lenovo', 'SSD, memoria, batería y modo de energía, cada 1 a 5 s']
leidas.forEach((t, i) => { punto(s, 0.58, 1.78 + i * 0.5, K.verde, `Lectura punto ${i}`); T(s, t, { x: 0.8, y: 1.68 + i * 0.5, w: 4.2, h: 0.46, fontSize: 12, objectName: `Lectura ${i}` }) })
T(s, 'ACTUACIÓN', { x: 0.55, y: 3.35, w: 4.3, h: 0.25, fontFace: MONO, fontSize: 10, color: K.naranja, charSpacing: 4, objectName: 'Actuación título' })
const actua = ['El ventilador lo gobierna el controlador de Lenovo', 'Actuador real, el estado máximo del procesador', 'El ventilador queda como actuador virtual del simulador']
actua.forEach((t, i) => { punto(s, 0.58, 3.78 + i * 0.45, K.naranja, `Actuación punto ${i}`); T(s, t, { x: 0.8, y: 3.68 + i * 0.45, w: 4.2, h: 0.42, fontSize: 12, objectName: `Actuación ${i}` }) })
T(s, 'FAN1 Y FAN2  ·  SOLO LECTURA', { x: 5.25, y: 1.35 + alto('pres_aire.png', 4.25) + 0.2, w: 4.25, h: 0.22, fontFace: MONO, fontSize: 9, color: K.naranja, charSpacing: 2, objectName: 'Etiqueta de los ventiladores' })
s.addNotes('La Fase 0 fue la primera y la más importante, porque en muchos portátiles el ventilador no se puede mover desde el software, y es el caso. Por eso el actuador real es el estado máximo del procesador, que Windows permite cambiar sin administrador. El ventilador, que era la idea del borrador, queda como actuador virtual dentro del simulador.')
}

// ---------------------------------------------------------------- arquitectura
D.arquitectura = () => {
const s = nueva('ARQUITECTURA', 'Todo local, nativo y en contenedores')
const nodo = (x, y, w, h, titulo, sub, color, nombre) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: '000000', transparency: 40 }, line: { color, width: 1.25 }, objectName: `${nombre} borde` })
  T(s, titulo, { x: x + 0.12, y: y + 0.1, w: w - 0.24, h: 0.25, fontFace: MONO, fontSize: 10, bold: true, color, charSpacing: 2, objectName: `${nombre} título` })
  T(s, sub, { x: x + 0.12, y: y + 0.38, w: w - 0.24, h: h - 0.45, fontSize: 10.5, color: K.claro, objectName: `${nombre} texto` })
}
const enlace = (x1, y1, x2, y2, nombre, color = K.linea) => s.addShape(pres.shapes.LINE, { x: x1, y: y1, w: x2 - x1, h: y2 - y1, line: { color, width: 1.25, dashType: 'dash' }, objectName: nombre })
nodo(0.55, 1.5, 1.75, 1.2, 'ACTIVO PC1', 'i7-13620H, sensores y API de energía', K.naranja, 'Activo')
nodo(2.75, 1.5, 1.95, 1.2, 'CONECTOR', 'Nativo, lee 16 señales y escribe solo el límite', K.naranja, 'Conector')
nodo(2.75, 3.05, 1.95, 1.2, 'VIGILANTE', 'SYSTEM, vuelve al 100 % en menos de 4 s', K.rojo, 'Vigilante')
nodo(5.15, 1.5, 1.6, 2.75, 'BUS MQTT', 'Mosquitto en 127.0.0.1 con un usuario y una ACL por servicio', K.cian, 'Bus')
nodo(7.2, 1.5, 2.3, 2.75, 'SERVICIOS', 'Modelo, control, registrador, InfluxDB y simulador en Docker, con alertas, diagnóstico y escenarios juntos en un contenedor', K.cian, 'Servicios')
nodo(7.2, 4.45, 2.3, 0.62, 'CUADRO DE MANDO 3D', '', K.verde, 'Interfaz')
enlace(2.3, 2.1, 2.75, 2.1, 'Enlace activo conector')
enlace(4.7, 2.1, 5.15, 2.1, 'Enlace conector bus')
enlace(4.7, 3.65, 5.15, 3.65, 'Enlace vigilante bus')
enlace(6.75, 2.9, 7.2, 2.9, 'Enlace bus servicios')
enlace(8.35, 4.25, 8.35, 4.45, 'Enlace servicios interfaz')
enlace(3.72, 2.7, 3.72, 3.05, 'Enlace vigilante límite', K.rojo)
T(s, 'Sin nube, sin puertos hacia fuera, credenciales fuera de git', { x: 0.55, y: 4.55, w: 6.3, h: 0.35, fontFace: MONO, fontSize: 9.5, color: K.tenue, charSpacing: 1, objectName: 'Nota de seguridad' })
s.addNotes('Arquitectura híbrida. El conector y el vigilante son procesos nativos de Windows porque necesitan el hardware y la API de energía. El resto corre en Docker Compose sobre WSL2 y se comunica por un bus MQTT local. El vigilante es la red de seguridad, una tarea de SYSTEM que solo puede escribir el 100 % y que restituye el límite si el control o el conector dejan de emitir latido.' +
  (CORTA ? ' Unos 40 s. Decir aquí que es un gemelo y no una sombra, porque el bucle se cierra solo sobre el activo real, y que el vigilante se verá en la demo.' : ''))
}

// ---------------------------------------------------------------- modelo
D.modelo = () => {
const s = nueva('EL MODELO MOD-001', 'Un modelo físico que aprende de los datos')
const nodos = [['CHIP', 'Tj  ·  1,7 J/K', K.rojo], ['DIFUSOR', 'Ts  ·  17,6 J/K', K.naranja], ['ALETAS', 'Th  ·  360 J/K', K.amarillo], ['AIRE', 'Ta  ·  estimada', K.cian]]
nodos.forEach(([t, sub, col], i) => {
  const x = 0.75 + i * 2.35
  s.addShape(pres.shapes.OVAL, { x, y: 1.5, w: 1.1, h: 1.1, fill: { color: '000000', transparency: 30 }, line: { color: col, width: 2 }, shadow: { type: 'outer', color: col, opacity: 0.6, blur: 12, offset: 0, angle: 0 }, objectName: `Nodo ${t}` })
  T(s, t, { x: x - 0.3, y: 2.72, w: 1.7, h: 0.25, fontFace: MONO, fontSize: 10, bold: true, color: col, align: 'center', charSpacing: 2, objectName: `Nodo ${t} nombre` })
  T(s, sub, { x: x - 0.3, y: 2.98, w: 1.7, h: 0.25, fontFace: MONO, fontSize: 9, color: K.tenue, align: 'center', objectName: `Nodo ${t} dato` })
  if (i < 3) {
    s.addShape(pres.shapes.LINE, { x: x + 1.1, y: 2.05, w: 1.25, h: 0, line: { color: K.linea, width: 2 }, objectName: `Resistencia ${i}` })
    T(s, ['Rjs 0,68', 'Rsh 0,67', 'Rd(rpm)'][i], { x: x + 1.1, y: 1.78, w: 1.25, h: 0.22, fontFace: MONO, fontSize: 9, color: K.claro, align: 'center', objectName: `Resistencia ${i} valor` })
  }
})
T(s, 'P', { x: 1.15, y: 1.08, w: 0.3, h: 0.3, fontFace: MONO, fontSize: 14, bold: true, color: K.rojo, align: 'center', objectName: 'Potencia' })
T(s, '+ presupuesto de turbo  ·  ley del límite medida  ·  observador de Kalman', { x: 0.55, y: 3.35, w: 8.9, h: 0.25, fontFace: MONO, fontSize: 9.5, color: K.violeta, charSpacing: 1, align: 'center', objectName: 'Piezas del modelo' })
cifra(s, 0.55, 3.85, 2.9, `${n(tm, 2)} °C`, 'error a 30 s, máx. 3', K.cian, 32, 'Error')
cifra(s, 3.6, 3.85, 2.9, `${Math.round((1 - tm / tp) * 100)} %`, 'menos que la persistencia', K.verde, 32, 'Mejora')
cifra(s, 6.65, 3.85, 2.9, `${n(BUCLE.gemelo_abB_sin_cambio_de_limite['v1.1'].modelo, 2)} °C`, 'con el gemelo actuando', K.violeta, 32, 'Bucle')
s.addNotes('El modelo es un circuito RC de tres nodos, chip, difusor y aletas, con la resistencia del disipador al aire dependiente de las RPM. Lleva además el presupuesto de turbo de la plataforma, la ley del límite medida y un observador de Kalman que corrige la temperatura ambiente efectiva. Se validó con datos no usados al calibrar y mejora a la persistencia justo en los transitorios, que es donde importa. Con el gemelo actuando, el error es de 1,75 °C frente a 3,99 de la persistencia.' +
  (CORTA ? ' Unos 40 s. Lo importante, es físico, se validó con datos que no se usaron al calibrar y prevé el freno entre 13 y 23 s antes.' : ''))
}

// ---------------------------------------------------------------- bucle cerrado
D.bucle = () => {
const s = nueva('CERRAR EL BUCLE', 'Cerrar el bucle obligó a entender el actuador')
imagen(s, 'pres_bucle.png', 0.55, 1.35, 5.2, alto('pres_bucle.png', 5.2), 'Detalle de la prueba bc4')
const pasos = [
  ['01', 'BC1', 'powercfg se colgaba con la CPU saturada', K.rojo],
  ['02', 'CARACTERIZACIÓN', 'Solo se limitaban los núcleos de eficiencia', K.naranja],
  ['03', 'BC3', 'Oscilaba al subir, se mira el pico previsto', K.amarillo],
  ['04', 'BC4', '75 °C con la carga que llegaba a 95', K.verde],
]
s.addShape(pres.shapes.LINE, { x: 6.32, y: 1.5, w: 0, h: 3.3, line: { color: K.linea, width: 1.5 }, objectName: 'Eje de los pasos' })
pasos.forEach(([k, t, d, col], i) => {
  const y = 1.35 + i * 0.88
  punto(s, 6.27, y + 0.12, col, `Paso ${k} punto`)
  T(s, `${k}  ${t}`, { x: 6.5, y, w: 3.0, h: 0.25, fontFace: MONO, fontSize: 10, bold: true, color: col, charSpacing: 2, objectName: `Paso ${k} título` })
  T(s, d, { x: 6.5, y: y + 0.27, w: 3.0, h: 0.5, fontSize: 12, objectName: `Paso ${k} texto` })
})
s.addNotes('Las pruebas de bucle cerrado fueron lo más instructivo. En bc1 la orden no llegó a aplicarse porque powercfg se colgaba con la CPU saturada, se cambió por la API de energía y se subió la prioridad de los procesos nativos. Después se descubrió que el procesador híbrido tiene un estado máximo por clase de núcleo y solo se escribía el de eficiencia. En bc3 el control oscilaba y se corrigió mirando el pico previsto. La gráfica es bc4, la previsión pasa de 88 °C antes de que la temperatura suba, el límite baja al 90 % y la temperatura se queda en unos 65 °C.')
}

// ---------------------------------------------------------------- A/B
D.ab = () => {
const s = nueva('RESULTADO CENTRAL, EXPERIMENTO A/B', 'El mismo perfil de 25 min, de fábrica y con el gemelo')
imagen(s, 'pres_ab.png', 0.55, 1.3, 6.2, alto('pres_ab.png', 6.2), 'Temperatura del experimento A/B')
T(s, 'FRENO TÉRMICO', { x: 7.1, y: 1.35, w: 2.4, h: 0.22, fontFace: MONO, fontSize: 9, color: K.tenue, charSpacing: 3, objectName: 'Freno título' })
T(s, `${ind.segundos_T94.fabrica} s`, { x: 7.1, y: 1.6, w: 2.4, h: 0.55, fontFace: MONO, fontSize: 30, bold: true, color: K.naranja, glow: brillo(K.naranja, 10), objectName: 'Freno de fábrica' })
T(s, 'DE FÁBRICA', { x: 7.1, y: 2.17, w: 2.4, h: 0.2, fontFace: MONO, fontSize: 8, color: K.naranja, charSpacing: 2, objectName: 'Freno de fábrica etiqueta' })
T(s, `${ind.segundos_T94.gemelo} s`, { x: 7.1, y: 2.5, w: 2.4, h: 0.75, fontFace: MONO, fontSize: 48, bold: true, color: K.cian, glow: brillo(K.cian, 16), objectName: 'Freno con el gemelo' })
T(s, 'CON EL GEMELO', { x: 7.1, y: 3.27, w: 2.4, h: 0.2, fontFace: MONO, fontSize: 8, color: K.cian, charSpacing: 2, objectName: 'Freno con el gemelo etiqueta' })
visor(s, 6.95, 1.25, 2.6, 2.35, K.cian, 0.22, 'Visor del resultado')
cifra(s, 7.1, 3.85, 2.4, `${n(-AB.perdida_rendimiento_pct, 0)} %`, 'trabajo, máx. 20 %', K.naranja, 22, 'Rendimiento')
cifra(s, 7.1, 4.55, 2.4, `${n(AB.aumento_rpm_pct, 1)} %`, 'rpm medias del ventilador', K.verde, 22, 'Ruido')
s.addNotes(`Es el resultado central. El mismo perfil de carga variable de 25 min se ejecutó dos veces seguidas, primero con el perfil de fábrica y después con el gemelo. De fábrica hubo ${ind.segundos_T94.fabrica} s de freno térmico en ${ind.episodios_94.fabrica} episodios. Con el gemelo ninguno, la temperatura no pasó de ${n(ind.T_max.gemelo, 0)} °C y estuvo por debajo de 90 °C el ${n(ind.pct_bajo_objetivo.gemelo, 0)} % del tiempo de carga. A cambio se hizo un ${n(AB.perdida_rendimiento_pct, 0)} % menos de trabajo y el ventilador giró igual. Se cumplen REQ-0140, REQ-0141, REQ-0142 y el criterio de éxito del borrador. El 02/12 se repitió con una aplicación real, una codificación de vídeo con ffmpeg, con 39 s de freno de fábrica frente a 0 s con el gemelo y un 11,7 % más de tiempo. También se probó una estrategia predictiva que elige el límite con el modelo, y no mejoró a la regla simple, porque en este portátil lo único que cuenta es quitar el turbo.` +
  (CORTA ? ' Unos 45 s. Lo que se acaba de ver en directo, medido en 25 min. Si hay tiempo, citar la carga real con ffmpeg.' : ''))
}

// ---------------------------------------------------------------- ventilador virtual
D.ventilador = () => {
const s = nueva('EL VENTILADOR VIRTUAL', 'Subir las RPM no frena el turbo, el límite sí')
imagen(s, 'pres_general.png', 0.55, 1.35, 4.6, alto('pres_general.png', 4.6), 'Portátil caliente en el gemelo', K.naranja)
const casos = [
  ['TURBO', 'LÍMITE', `Con el ventilador a 5400 RPM el chip sigue llegando a 93-95 °C. Manda el paso del calor del chip al difusor, así que el control baja el límite.`, K.naranja],
  ['MESETA CALIENTE', 'VENTILADOR', 'Con ambiente de 45 °C y la refrigeración degradada bastó una orden de +15 % (4600 RPM), sin tocar el límite.', K.cian],
]
casos.forEach(([t, a, d, col], i) => {
  const y = 1.35 + i * 1.55
  T(s, t, { x: 5.55, y, w: 2.2, h: 0.25, fontFace: MONO, fontSize: 11, bold: true, color: C.background1, charSpacing: 2, objectName: `Caso ${t} título` })
  T(s, a, { x: 7.75, y, w: 1.75, h: 0.25, fontFace: MONO, fontSize: 11, bold: true, color: col, align: 'right', charSpacing: 2, glow: brillo(col, 8), objectName: `Caso ${t} actuador` })
  T(s, d, { x: 5.55, y: y + 0.35, w: 3.95, h: 1.05, fontSize: 12, objectName: `Caso ${t} texto` })
})
T(s, 'El modelo prevé qué haría cada actuador y el control elige', { x: 5.55, y: 4.5, w: 3.95, h: 0.5, fontSize: 13, color: K.cian, objectName: 'Conclusión del ventilador' })
s.addNotes('El borrador preguntaba qué pasaría si se suben las RPM un 15 %. El simulador lo responde con el mismo modelo. Durante el turbo el ventilador no basta, porque el cuello de botella es el paso del calor del chip al difusor. En una meseta caliente sí basta. El modelo publica qué pasaría con el ventilador al máximo y el control elige el actuador. Todas las pruebas del simulador dejaron el límite real al 100 %.')
}

// ---------------------------------------------------------------- cuadro de mando
D.ihm = () => {
const s = nueva('CUADRO DE MANDO', 'El portátil en 3D como protagonista')
imagen(s, 'ihm3d_gemelo_limitando.jpg', 0.55, 1.35, 6.2, alto('ihm3d_gemelo_limitando.jpg', 6.2), 'Cuadro de mando 3D con el gemelo limitando al 99 % y la estimación sin gemelo', K.cian)
const funciones = [['CALOR', 'Chip por núcleos, heatpipe, aletas y VRM con la temperatura medida', K.rojo],
  ['PREDICCIÓN', 'Halo y curva a 30 s con su banda de error', K.naranja], ['SIN GEMELO', 'Lo que habría pasado sin actuar, estimado por el modelo', 'E879F9'],
  ['POR QUÉ', 'Cada orden explicada con su regla y sus umbrales', K.cian], ['REPETICIÓN', 'Los ensayos guardados, otra vez en 3D', K.verde],
  ['MAQUETA', 'Ficha de cada pieza y exportación a glTF', K.violeta]]
funciones.forEach(([t, d, col], i) => {
  const y = 1.3 + i * 0.62
  T(s, t, { x: 7.1, y, w: 2.4, h: 0.2, fontFace: MONO, fontSize: 9, bold: true, color: col, charSpacing: 3, objectName: `Función ${t} título` })
  T(s, d, { x: 7.1, y: y + 0.21, w: 2.4, h: 0.4, fontSize: 9.5, objectName: `Función ${t} texto` })
})
s.addNotes('El cuadro de mando es una aplicación web local en React y Three.js. El portátil en 3D sale de la maqueta digital, cada pieza enlazada con sus tags, y se exporta a glTF. El calor se pinta con la temperatura medida y un halo alrededor del procesador muestra la prevista. Alrededor, la frecuencia frente a su tope, el margen hasta el freno, la curva del ventilador, la recomendación y la gráfica de temperatura real frente a la prevista.')
}

// ---------------------------------------------------------------- verificación
D.verificacion = () => {
const s = nueva('VERIFICACIÓN Y OPERACIÓN', cuenta.Cumple === cuenta.total ? `Los ${cuenta.total} requisitos cumplen` : `${cuenta.Cumple} de ${cuenta.total} requisitos cumplen y el resto en parte`)
const partes = [['Cumple', cuenta.Cumple, K.verde], ['Cumple en parte', cuenta['Cumple en parte'], K.naranja], ['Pendiente', cuenta.Pendiente + cuenta['No cumple'], '475569']].filter((p) => p[1] > 0)
s.addChart(pres.charts.DOUGHNUT, [{ name: 'Requisitos', labels: partes.map((p) => p[0]), values: partes.map((p) => p[1]) }],
  { x: 0.4, y: 1.25, w: 3.6, h: 3.75, holeSize: 72, chartColors: partes.map((p) => p[2]), showValue: false, showPercent: false,
    showLegend: true, legendPos: 'b', legendColor: K.claro, legendFontSize: 10, legendFontFace: MONO, dataBorder: { pt: 1, color: '000000' }, objectName: 'Gráfica de verificación' })
T(s, `${cuenta.Cumple}/${cuenta.total}`, { x: 0.4, y: 2.38, w: 3.6, h: 0.6, fontFace: MONO, fontSize: 30, bold: true, color: K.verde, align: 'center', glow: brillo(K.verde, 10), objectName: 'Recuento central' })
cifra(s, 4.5, 1.35, 2.4, '18 s', 'arranque completo', K.cian, 28, 'Arranque')
cifra(s, 7.1, 1.35, 2.4, '13 s', 'parada con el 100 %', K.cian, 28, 'Parada')
cifra(s, 4.5, 2.6, 2.4, `${n(REST.puntos_restaurados / 1e6, 2)} M`, 'puntos de la copia restaurados', K.verde, 28, 'Copia')
cifra(s, 7.1, 2.6, 2.4, `${n(SERV.escenarios.mantener.s_respuesta, 1)} s`, 'por escenario de 10 min', K.violeta, 28, 'Escenarios')
T(s, 'SOSTENIMIENTO', { x: 4.5, y: 3.95, w: 5, h: 0.22, fontFace: MONO, fontSize: 9, color: K.verde, charSpacing: 3, objectName: 'Sostenimiento título' })
T(s, 'Recalibración semanal del modelo con aprobación y mantenimiento predictivo de la refrigeración', { x: 4.5, y: 4.2, w: 5, h: 0.6, fontSize: 12, objectName: 'Sostenimiento' })
s.addNotes(`La matriz de verificación se genera desde un JSON y vuelve a leer el veredicto de cada prueba, de modo que no puede quedar desfasada. Cumplen ${cuenta.Cumple} requisitos y ${cuenta['Cumple en parte']} en parte. La operación está automatizada, con arranque, parada ordenada, copia de seguridad y restauración probada en un contenedor aparte, y hay un plan de sostenimiento con la revalidación del modelo. El código tiene además 150 pruebas automáticas que pasan en menos de medio minuto sin tocar el hardware, y el gemelo se instala desde cero con un paquete de menos de 1 MB.`)
}

// ---------------------------------------------------------------- demo
D.demo = () => {
const s = nueva('DEMOSTRACIÓN EN DIRECTO', 'Del aviso a la acción en un segundo')
imagen(s, 'pres_cpu.png', 5.4, 1.35, 4.1, alto('pres_cpu.png', 4.1), 'Procesador caliente con el halo de predicción', K.rojo)
const demo = ['Cuadro de mando con datos reales, gemelo en automático', 'Carga intensa, la previsión sube antes que la temperatura', 'El gemelo limita al 99 % y el turbo desaparece', 'Fallo provocado, el control se congela y el vigilante vuelve a fábrica']
if (!CORTA) demo.push('Qué pasaría si la carga sigue 10 min', 'Pausa del gemelo y vuelta a fábrica')
const paso = CORTA ? 0.75 : 0.6
demo.forEach((t, i) => {
  const y = 1.3 + i * paso
  T(s, `0${i + 1}`, { x: 0.55, y, w: 0.6, h: 0.45, fontFace: MONO, fontSize: 20, bold: true, color: K.cian, glow: brillo(K.cian, 8), objectName: `Demo ${i + 1} número` })
  T(s, t, { x: 1.2, y: y + 0.06, w: 3.95, h: 0.45, fontSize: 13, color: C.background1, objectName: `Demo ${i + 1} texto` })
})
T(s, 'PLAN B  ·  ACTIVO VIRTUAL', { x: 5.4, y: 4.15, w: 4.1, h: 0.22, fontFace: MONO, fontSize: 9, color: K.tenue, charSpacing: 2, objectName: 'Plan B' })
if (CORTA) {
  s.addNotes('Guion de la demostración, unos 2 min 30 s. Antes de clase, portátil enchufado, gemelo.ps1 estado, cuadro de mando abierto en 127.0.0.1, puerto 8550, en modo ligero (botón de la pluma), AUTOMÁTICO y DATOS REALES arriba, y PowerShell en una franja lateral con los tres comandos escritos. ' +
    'Paso 1 (20 s). Señalar el estado ÓPTIMO, DATOS REALES, la escena 3D y la gráfica, la línea cian es la real y la naranja la prevista a 30 s. ' +
    'Paso 2 (30 s). Lanzar .venv\\Scripts\\python.exe src\\ensayos\\ensayo_escalones.py --niveles 100 --reposo 10 --meseta 90 --enfriamiento 30 --corte-sostenido 10. La previsión sube antes que la temperatura y el estado pasa a THROTTLING INMINENTE. ' +
    'Paso 3 (40 s). En un segundo, GEMELO LIMITANDO al 99 %, frecuencia de unos 2376 MHz y unos 25 W. Señalar la curva magenta, lo que habría pasado sin el gemelo. ' +
    'Paso 4 (40 s). Fallo provocado con docker pause gemelo-termico-control-1. A los 3 o 4 s el vigilante devuelve el 100 %, vuelve el turbo y sale el aviso del servicio caído. A los 10 o 15 s, docker unpause gemelo-termico-control-1 y el control vuelve a limitar. ' +
    'Paso 5 (10 s). Cierre, es el lazo completo con una red de seguridad. ' +
    'Si algo falla, pasar al vídeo grabado sin perder el hilo. Sin cargador, src\\infra\\modo_sim.py activar y el activo virtual.')
  return
}
s.addNotes('Guion de la demostración, unos 5 min. Antes de empezar, el portátil enchufado, el gemelo arrancado con src\\infra\\gemelo.ps1 arrancar y el cuadro de mando abierto en el navegador en 127.0.0.1, puerto 8550, y el modo ligero activado (botón de la pluma) antes de lanzar la carga. La gráfica integrada comparte chip con la CPU y el modo completo le añade casi 12 W que el modelo no conoce (en bc5 el chip tocó el freno 4 s), el ligero se ve igual y añade 2,5 W. ' +
  'Paso 1. Mostrar el portátil en 3D, el estado ÓPTIMO, la marca de datos reales y el halo de predicción. Pulsar Reanudar si el gemelo está en pausa para dejarlo en automático. ' +
  'Paso 2. Lanzar una carga con .venv\\Scripts\\python.exe src\\ensayos\\ensayo_escalones.py --niveles 100 --reposo 10 --meseta 120 --enfriamiento 30 --corte-sostenido 10. Señalar que la línea naranja de la previsión sube antes que la temperatura y que el estado pasa a THROTTLING INMINENTE. ' +
  'Paso 3. En 1 s el gemelo baja el límite al 99 %, sin turbo la frecuencia queda en unos 2376 MHz y la potencia en unos 25 W, y la temperatura no pasa de unos 80 °C. Abrir el cajón de Acciones y desplegar el porqué de la orden, y señalar en la gráfica la curva magenta de lo que habría pasado sin el gemelo. ' +
  'Paso 4, fallo provocado. Con el límite al 99 % y la carga en marcha, congelar el control con docker pause gemelo-termico-control-1. El control deja de emitir latido sin desconectarse, el vigilante lo detecta a los 3,5 s y devuelve el límite al 100 % (2,95 s en la prueba del vigilante), el turbo vuelve y el cuadro de mando muestra el aviso del servicio caído a los pocos segundos. Reanudar con docker unpause gemelo-termico-control-1, el control vuelve a bajar el límite. Si la carga ya terminó, lanzarla de nuevo antes. ' +
  'Paso 5. En el cajón de Escenarios pedir mantener la carga 10 min y compararlo con el límite del 80 % y con el ventilador un 15 % más rápido, simulado. ' +
  'Paso 6. Pulsar Pausar. El límite vuelve al 100 % y el turbo reaparece. Al terminar, Reanudar. ' +
  'Plan B si el equipo no puede cargarse. src\\infra\\modo_sim.py activar y usar los controles del activo virtual en el cuadro de mando. Al terminar, modo_sim.py desactivar.')
}

// ---------------------------------------------------------------- límites y lecciones
D.limites = () => {
const s = nueva('LÍMITES Y LECCIONES', 'Lo que falta por demostrar y lo aprendido')
const columna = (x, titulo, color, filas, nombre) => {
  T(s, titulo, { x, y: 1.35, w: 4.2, h: 0.25, fontFace: MONO, fontSize: 10, bold: true, color, charSpacing: 4, objectName: `${nombre} título` })
  filas.forEach((t, i) => {
    punto(s, x + 0.03, 1.82 + i * 0.62, color, `${nombre} punto ${i}`)
    T(s, t, { x: x + 0.25, y: 1.72 + i * 0.62, w: 3.95, h: 0.58, fontSize: 11.5, objectName: `${nombre} ${i}` })
  })
}
columna(0.55, 'LÍMITES', K.naranja, ['Instalación limpia desde el paquete probada en el mismo equipo, falta otra máquina física',
  'Con vídeo real la pérdida es del 12 %, pero del 27 % en las ráfagas cortas',
  'Solo se ha calibrado en el modo de máxima eficiencia de Lenovo',
  'La tendencia de la refrigeración necesita semanas de uso para dar una fecha',
  'La gráfica integrada comparte chip, el cuadro de mando debe ir en modo ligero'], 'Límite')
columna(5.3, 'ERRORES QUE ENSEÑARON', K.cian, ['Se atribuyó el turbo a la batería y era la intensidad de la carga',
  'Se creyó en una zona muerta del límite y solo se escribía una clase de núcleo',
  'powercfg se colgaba con la CPU saturada, se pasó a la API de energía',
  'Una lectura caducada del límite borraba la memoria del modelo',
  'Cada error salió de una prueba en el equipo real, nunca de la simulación'], 'Lección')
s.addNotes('Antes de cerrar, lo que no está resuelto y lo que costó aprender. La guía pide un despliegue reproducible en otra máquina. El gemelo se empaqueta en un zip de menos de 1 MB y se instala desde cero con el activo virtual, y la prueba automática pasó sus 13 comprobaciones en una instalación limpia, pero en el mismo equipo, porque no hay otro disponible. Con una codificación de vídeo real la misma tarea tardó un 11,7 % más, pero en las ráfagas cortas un 27 %, porque ahí el turbo es más útil y el gemelo lo quita para no llegar al freno. El modelo solo está calibrado en el modo de máxima eficiencia. El mantenimiento predictivo funciona, pero con tres medidas todavía no da tendencia. Y la gráfica integrada comparte encapsulado con la CPU, por eso la demo usa el modo ligero. En la columna derecha, cuatro errores que solo se descubrieron al medir sobre el equipo real y que cambiaron el diseño.')
}

// ---------------------------------------------------------------- conclusiones
D.conclusiones = () => {
const s = nueva('CONCLUSIONES', 'Predecir, actuar y medir antes de creer')
const concl = [
  ['PREDECIR FUNCIONA', `Anticipa el freno 13 a 23 s antes con ${n(tm, 2)} °C de error en los transitorios`, K.cian],
  ['ACTUAR FUNCIONA', `Cero segundos de throttling a cambio de un ${n(AB.perdida_rendimiento_pct, 0)} % de trabajo`, K.verde],
  ['MEDIR ANTES DE CREER', 'El turbo, las clases de núcleo y una lectura caducada solo aparecieron al cerrar el bucle', K.naranja],
]
concl.forEach(([t, d, col], i) => {
  const y = 1.4 + i * 1.08
  T(s, t, { x: 0.55, y, w: 5.6, h: 0.3, fontFace: MONO, fontSize: 13, bold: true, color: col, charSpacing: 3, glow: brillo(col, 8), objectName: `Conclusión ${i + 1} título` })
  T(s, d, { x: 0.55, y: y + 0.36, w: 5.6, h: 0.45, fontSize: 13, objectName: `Conclusión ${i + 1} texto` })
})
T(s, 'SIGUIENTES PASOS', { x: 6.6, y: 1.4, w: 2.9, h: 0.25, fontFace: MONO, fontSize: 10, color: K.tenue, charSpacing: 3, objectName: 'Siguientes título' })
;['Más semanas de uso diario', 'Tendencia de la refrigeración', 'Aprobar recalibraciones'].forEach((t, i) => {
  punto(s, 6.62, 1.86 + i * 0.4, K.cian, `Siguiente punto ${i}`)
  T(s, t, { x: 6.85, y: 1.76 + i * 0.4, w: 2.65, h: 0.32, fontSize: 12, objectName: `Siguiente ${i}` })
})
T(s, 'GRACIAS', { x: 6.6, y: 3.55, w: 2.9, h: 0.7, fontFace: MONO, fontSize: 36, bold: true, color: C.background1, align: 'center', charSpacing: 6, glow: brillo(K.cian, 14), objectName: 'Gracias' })
visor(s, 6.55, 3.4, 3.0, 1.0, K.cian, 0.22, 'Visor final')
s.addNotes('Tres ideas para cerrar. Predecir funciona, actuar funciona y hay que medir antes de creer, porque los hallazgos que más cambiaron el diseño, el turbo, las clases de núcleo y una lectura del límite que llegaba tarde y borraba la memoria del modelo, solo salieron al probar sobre el equipo real. Los siguientes pasos son acumular semanas de uso diario, dejar que el mantenimiento predictivo saque la tendencia de la refrigeración y aprobar las versiones del modelo que el propio gemelo proponga cada semana con el uso real.')
}

// ---------------------------------------------------------------- cierre de la versión corta (conclusiones, madurez, verificación y límites)
D.cierre = () => {
const s = nueva('CONCLUSIONES', 'Predecir, actuar y medir antes de creer')
const ideas = [
  ['PREDECIR FUNCIONA', `Anticipa el freno 13 a 23 s antes con ${n(tm, 2)} °C de error en los transitorios`, K.cian],
  ['ACTUAR FUNCIONA', `Cero segundos de throttling a cambio de un ${n(AB.perdida_rendimiento_pct, 0)} % de trabajo, y vuelta a fábrica si falla`, K.verde],
  ['MEDIR ANTES DE CREER', 'El turbo, las clases de núcleo y una lectura caducada solo aparecieron al cerrar el bucle sobre el equipo real', K.naranja],
]
ideas.forEach(([t, d, col], i) => {
  const y = 1.35 + i * 1.12
  T(s, t, { x: 0.55, y, w: 5.3, h: 0.3, fontFace: MONO, fontSize: 13, bold: true, color: col, charSpacing: 3, glow: brillo(col, 8), objectName: `Conclusión ${i + 1} título` })
  T(s, d, { x: 0.55, y: y + 0.36, w: 5.3, h: 0.62, fontSize: 13, objectName: `Conclusión ${i + 1} texto` })
})
T(s, 'NIVEL 4 DE 5', { x: 6.35, y: 1.3, w: 3.15, h: 0.42, fontFace: MONO, fontSize: 22, bold: true, color: K.cian, glow: brillo(K.cian, 10), objectName: 'Nivel de madurez' })
T(s, 'PRESCRIPTIVO  ·  GEMELO, NO SOMBRA', { x: 6.35, y: 1.74, w: 3.15, h: 0.22, fontFace: MONO, fontSize: 8.5, color: K.tenue, charSpacing: 1, objectName: 'Madurez etiqueta' })
T(s, `${cuenta.Cumple}/${cuenta.total}`, { x: 6.35, y: 2.1, w: 3.15, h: 0.42, fontFace: MONO, fontSize: 22, bold: true, color: K.verde, glow: brillo(K.verde, 10), objectName: 'Requisitos' })
T(s, 'REQUISITOS VERIFICADOS', { x: 6.35, y: 2.54, w: 3.15, h: 0.22, fontFace: MONO, fontSize: 8.5, color: K.tenue, charSpacing: 1, objectName: 'Requisitos etiqueta' })
T(s, 'LÍMITES', { x: 6.35, y: 2.95, w: 3.15, h: 0.22, fontFace: MONO, fontSize: 9, bold: true, color: K.naranja, charSpacing: 3, objectName: 'Límites título' })
;['Falta probarlo en otra máquina física', 'En ráfagas cortas cuesta un 27 % de tiempo'].forEach((t, i) => {
  punto(s, 6.37, 3.36 + i * 0.36, K.naranja, `Límite punto ${i}`)
  T(s, t, { x: 6.57, y: 3.26 + i * 0.36, w: 2.95, h: 0.32, fontSize: 11, objectName: `Límite ${i}` })
})
T(s, 'GRACIAS', { x: 6.35, y: 4.18, w: 3.15, h: 0.55, fontFace: MONO, fontSize: 28, bold: true, color: C.background1, align: 'center', charSpacing: 6, glow: brillo(K.cian, 14), objectName: 'Gracias' })
visor(s, 6.3, 4.05, 3.25, 0.8, K.cian, 0.2, 'Visor final')
s.addNotes(`Unos 45 s. Tres ideas para cerrar. Predecir funciona, actuar funciona y hay que medir antes de creer, porque los hallazgos que más cambiaron el diseño solo salieron al probar sobre el equipo real. Es un nivel 4 de madurez, prescriptivo, y un gemelo y no una sombra, porque decide y actúa solo sobre el activo con una red de seguridad. Los ${cuenta.total} requisitos están verificados. Límites, no se ha probado en otra máquina física (sí en una instalación limpia desde el paquete en el mismo equipo) y en las ráfagas cortas cuesta un 27 % de tiempo, porque ahí el turbo era más útil. Siguientes pasos, más semanas de uso para la tendencia de la refrigeración y aprobar las recalibraciones que proponga el gemelo.`)
}

// ---------------------------------------------------------------- versiones
const ORDEN = CORTA
  ? [['Inicio', ['portada']], ['Problema', ['problema']], ['Gemelo', ['arquitectura', 'modelo']], ['Demostración', ['demo']],
    ['Resultados', ['ab']], ['Cierre', ['cierre']]]
  : [['Inicio', ['portada']], ['Problema y planteamiento', ['problema', 'marco', 'fase0']], ['Gemelo', ['arquitectura', 'modelo']],
    ['Resultados', ['bucle', 'ab', 'ventilador', 'ihm']], ['Cierre', ['verificacion', 'demo', 'limites', 'conclusiones']]]
for (const [seccion, ids] of ORDEN) {
  SECCION = seccion
  pres.addSection({ title: seccion })
  ids.forEach((id) => D[id]())
}

// ---------------------------------------------------------------- escritura
const OUT = path.join(RAIZ, 'docs', CORTA ? 'Presentacion_Gemelo_Termico_Caride_Alex.pptx' : 'Presentacion_Gemelo_Termico_Caride_Alex_completa.pptx')
const SKILL = process.env.PPTX_SKILL
pres.writeFile({ fileName: OUT }).then(async () => {
  if (SKILL) {
    const { applyTheme } = require(path.join(SKILL, 'scripts', 'apply_theme.js'))
    await applyTheme(OUT, THEME)
  }
  console.log('escrito', OUT)
})
