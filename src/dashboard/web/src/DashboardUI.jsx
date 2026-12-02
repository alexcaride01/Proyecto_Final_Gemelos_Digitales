import { useEffect, useState } from 'react'
import {
  Activity, AlertTriangle, Box, Camera, ChevronRight, Cpu, Download, Eye, Fan, Feather, FlaskConical, Gauge, Ghost, HardDrive, History,
  Lock, MemoryStick, Pause, Play, Rewind, Server, ShieldCheck, SlidersHorizontal, ThermometerSun, Wind, X, Zap,
} from 'lucide-react'
import { api, colorTermico } from './useGemelo'
import { VISTAS } from './PCModelViewer'

const f0 = (x) => (x === null || x === undefined ? '--' : Math.round(x).toString())
const f1 = (x) => (x === null || x === undefined ? '--' : x.toFixed(1))

const ESTADOS = {
  OPTIMO: { texto: 'ÓPTIMO', color: '#34d399', icono: ShieldCheck },
  CARGA_ALTA: { texto: 'CARGA ALTA', color: '#facc15', icono: Activity },
  LIMITANDO: { texto: 'GEMELO LIMITANDO', color: '#ff8a3d', icono: Gauge },
  INMINENTE: { texto: 'THROTTLING INMINENTE', color: '#ff8a3d', icono: AlertTriangle, pulso: true },
  THROTTLING: { texto: 'THROTTLING DETECTADO', color: '#ff2a2a', icono: AlertTriangle, pulso: true },
}

// ---------------------------------------------------------------- piezas comunes
function Tarjeta({ titulo, icono: Icono, activo, children, onClick, className = '' }) {
  return (
    <div onClick={onClick} className={`vidrio p-3 transition-all duration-300 ${activo ? 'vidrio-activo scale-[1.02]' : ''} ${onClick ? 'cursor-pointer hover:border-white/25' : ''} ${className}`}>
      <div className="mb-2 flex items-center gap-1.5">
        {Icono && <Icono size={13} className={activo ? 'text-cian' : 'text-slate-400'} />}
        <span className="etiqueta">{titulo}</span>
      </div>
      {children}
    </div>
  )
}

function Barra({ valor, max, color = '#00f0ff', marca, marcaColor = '#ff2a2a' }) {
  const p = valor === null ? 0 : Math.max(0, Math.min(1, valor / max))
  return (
    <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-white/[0.07]">
      <div className="h-full rounded-full transition-all duration-500" style={{ width: `${p * 100}%`, background: color, boxShadow: `0 0 10px ${color}` }} />
      {marca !== undefined && <div className="absolute top-[-2px] h-[10px] w-[2px]" style={{ left: `${(marca / max) * 100}%`, background: marcaColor }} />}
    </div>
  )
}

function Anillo({ T, T30, max = 100 }) {
  const r = 46, c = 2 * Math.PI * r
  const p = T === null ? 0 : Math.min(1, T / max)
  const a30 = T30 === null ? null : Math.min(1, T30 / max) * 2 * Math.PI - Math.PI / 2
  const col = colorTermico(T)
  return (
    <svg viewBox="0 0 120 120" className="h-[118px] w-[118px] shrink-0">
      <circle cx="60" cy="60" r={r} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth="9" />
      <circle cx="60" cy="60" r={r} fill="none" stroke={col} strokeWidth="9" strokeLinecap="round" strokeDasharray={`${p * c} ${c}`}
        transform="rotate(-90 60 60)" style={{ filter: `drop-shadow(0 0 6px ${col})`, transition: 'stroke-dasharray .6s, stroke .6s' }} />
      {a30 !== null && <circle cx={60 + r * Math.cos(a30)} cy={60 + r * Math.sin(a30)} r="4.5" fill="#000000" stroke="#ff8a3d" strokeWidth="2.5" />}
      <text x="60" y="58" textAnchor="middle" className="fill-slate-100 font-mono" style={{ fontSize: 26, fontWeight: 700 }}>{f0(T)}</text>
      <text x="60" y="76" textAnchor="middle" className="fill-slate-400 font-mono" style={{ fontSize: 10 }}>°C</text>
    </svg>
  )
}

// ---------------------------------------------------------------- gráfica temporal real frente a prevista
// Con un escenario a la vista el eje se alarga hasta el final de su trayectoria (10 min) para dibujarla. La banda
// naranja es el error medio a 30 s del modelo alrededor de la prevista y la curva magenta, lo que habría sin el gemelo.
function Linea({ serie, ventana = 300, maeActual, escenario }) {
  const W = 1000, H = 150, y0 = 30, y1 = 100
  const ahora = serie.length ? serie[serie.length - 1].t : Date.now() / 1000
  const conEsc = escenario?.ok && escenario.t_recibido && escenario.t_recibido + 600 > ahora
  const pasado = conEsc ? 150 : ventana
  const futuroS = conEsc ? Math.max(30, escenario.t_recibido + 600 - ahora) : 30
  const X = (t) => ((t - (ahora - pasado)) / (pasado + futuroS)) * W
  const Y = (v) => H - ((Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0)) * H
  const vis = serie.filter((p) => p.t >= ahora - pasado)
  const pts = (campo, desfase = 0) => vis.filter((p) => p[campo] !== null && p[campo] !== undefined)
    .map((p) => `${X(p.t + desfase).toFixed(1)},${Y(p[campo]).toFixed(1)}`).join(' ')
  const ultimo = serie[serie.length - 1]
  const err = (p) => p.mae ?? maeActual
  const conBanda = vis.filter((p) => typeof p.T30 === 'number' && typeof err(p) === 'number')
  const banda = conBanda.length > 1 ? [
    ...conBanda.map((p) => `${X(p.t + 30).toFixed(1)},${Y(p.T30 + err(p)).toFixed(1)}`),
    ...conBanda.slice().reverse().map((p) => `${X(p.t + 30).toFixed(1)},${Y(p.T30 - err(p)).toFixed(1)}`),
  ].join(' ') : ''
  const fantasma = vis.some((p) => typeof p.Tg === 'number' && typeof p.T === 'number' && p.Tg - p.T > 0.5)
  const ptsEsc = conEsc ? escenario.T.map((y, i) => `${X(escenario.t_recibido + escenario.t[i]).toFixed(1)},${Y(y).toFixed(1)}`).join(' ') : ''
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-full w-full">
      <defs>
        <linearGradient id="relleno" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#00f0ff" stopOpacity="0.25" /><stop offset="1" stopColor="#00f0ff" stopOpacity="0" /></linearGradient>
      </defs>
      {[40, 50, 60, 70, 80, 90].map((v) => <line key={v} x1="0" x2={W} y1={Y(v)} y2={Y(v)} stroke="rgba(148,163,184,0.08)" />)}
      <line x1="0" x2={W} y1={Y(88)} y2={Y(88)} stroke="#ff8a3d" strokeOpacity="0.55" strokeDasharray="6 6" />
      <line x1="0" x2={W} y1={Y(94)} y2={Y(94)} stroke="#ff2a2a" strokeOpacity="0.7" />
      <line x1={X(ahora)} x2={X(ahora)} y1="0" y2={H} stroke="rgba(226,232,240,0.25)" strokeDasharray="2 4" />
      {banda && <polygon points={banda} fill="#ff8a3d" fillOpacity="0.13" stroke="none" />}
      <polyline points={pts('lim')} fill="none" stroke="#a78bfa" strokeOpacity="0.75" strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
      {fantasma && <polyline points={pts('Tg')} fill="none" stroke="#e879f9" strokeWidth="1.8" strokeOpacity="0.9" strokeDasharray="2 4"
        vectorEffect="non-scaling-stroke" style={{ filter: 'drop-shadow(0 0 3px #e879f9)' }} />}
      <polygon points={`${X(ahora - pasado)},${H} ${pts('T')} ${ultimo ? X(ultimo.t) : 0},${H}`} fill="url(#relleno)" />
      <polyline points={pts('T')} fill="none" stroke="#00f0ff" strokeWidth="2.2" vectorEffect="non-scaling-stroke" style={{ filter: 'drop-shadow(0 0 4px #00f0ff)' }} />
      <polyline points={pts('T30', 30)} fill="none" stroke="#ff8a3d" strokeWidth="1.8" strokeDasharray="7 5" vectorEffect="non-scaling-stroke" />
      {conEsc && <polyline points={ptsEsc} fill="none" stroke="#34d399" strokeWidth="2" strokeDasharray="10 4" vectorEffect="non-scaling-stroke"
        style={{ filter: 'drop-shadow(0 0 3px #34d399)' }} />}
    </svg>
  )
}

// ---------------------------------------------------------------- curva del ventilador
function CurvaVentilador({ modelo, T, rpm, virtual }) {
  const W = 260, H = 120, tx0 = 35, tx1 = 100
  const rmax = modelo?.rpm_max ?? 5400
  const X = (t) => ((t - tx0) / (tx1 - tx0)) * W
  const Y = (pct) => H - (pct / 100) * H
  const [Ta, Tb] = modelo?.fan_T ?? [55, 80]
  const [ra, rb] = modelo?.fan_rpm ?? [2100, 4000]
  const curva = [[tx0, ra], [Ta, ra], [Tb, rb], [tx1, rb]].map(([t, r]) => `${X(t)},${Y((r / rmax) * 100)}`).join(' ')
  const suelo = virtual !== null && virtual !== undefined ? ((1900 + (virtual / 100) * 3500) / rmax) * 100 : null
  return (
    <svg viewBox={`0 0 ${W} ${H + 16}`} className="w-full">
      {[25, 50, 75, 100].map((p) => <line key={p} x1="0" x2={W} y1={Y(p)} y2={Y(p)} stroke="rgba(148,163,184,0.08)" />)}
      <line x1={X(94)} x2={X(94)} y1="0" y2={H} stroke="#ff2a2a" strokeOpacity="0.6" strokeDasharray="3 4" />
      <polyline points={curva} fill="none" stroke="#34d399" strokeWidth="2" style={{ filter: 'drop-shadow(0 0 3px #34d399)' }} />
      {suelo !== null && <line x1="0" x2={W} y1={Y(suelo)} y2={Y(suelo)} stroke="#00f0ff" strokeDasharray="5 4" />}
      {T !== null && rpm !== null && (
        <g>
          <circle cx={X(T)} cy={Y((rpm / rmax) * 100)} r="9" fill={colorTermico(T)} opacity="0.2" className="animate-pulso" />
          <circle cx={X(T)} cy={Y((rpm / rmax) * 100)} r="4" fill={colorTermico(T)} stroke="#000000" strokeWidth="1.5" />
        </g>
      )}
      {[40, 60, 80, 100].map((t) => <text key={t} x={X(t)} y={H + 13} textAnchor="middle" className="fill-slate-500 font-mono" style={{ fontSize: 9 }}>{t} °C</text>)}
    </svg>
  )
}

function recomendacion(m) {
  const s = m.tObjetivo ? `, objetivo en ${Math.round(m.tObjetivo)} s` : ''
  if (m.estadoGeneral === 'THROTTLING') {
    if (m.modo === 'apagado') return 'El firmware está frenando la CPU y el gemelo está en pausa. Reanudarlo evitaría el freno.'
    if (m.modo === 'recomendacion') return `El firmware está frenando la CPU. Recomendación, fijar el límite en el ${f0(m.recomendacion ?? 99)} % para que el chip salga del freno.`
    return 'El firmware está frenando la CPU. El gemelo baja el límite para que el chip salga del freno.'
  }
  if (m.estadoGeneral === 'INMINENTE') {
    if (m.modo === 'automatico') return `Throttling previsto (${f1(m.T30)} °C a 30 s${s}). El gemelo limita el procesador al ${f0(m.lim)} %.`
    if (m.modo === 'recomendacion') return `Throttling previsto (${f1(m.T30)} °C a 30 s${s}). Recomendación, fijar el límite en el ${f0(m.recomendacion ?? 99)} %.`
    return `Throttling previsto (${f1(m.T30)} °C a 30 s) y el gemelo está en pausa.`
  }
  if (m.estadoGeneral === 'LIMITANDO') return `El gemelo mantiene el límite en el ${f0(m.lim)} % mientras la carga pida turbo. Frecuencia máxima ${f0(m.fMax)} MHz.`
  if (m.estadoGeneral === 'CARGA_ALTA') return 'Carga alta sin riesgo de throttling en los próximos 30 s.'
  return 'Sin riesgo de throttling. El procesador trabaja con todo su rendimiento.'
}

// ---------------------------------------------------------------- cajones
// Explicación de una orden del control con el contexto que guarda desde el 25/11 (regla, umbrales, pico previsto).
function porQue(e) {
  const c = e.contexto
  if (e.actuador === 'ventilador') return ['Orden al ventilador virtual del simulador. ' + (e.motivo || '')]
  if (!c) return [`Orden anterior a la explicación detallada. Motivo registrado, ${e.motivo || 'sin motivo'}.`]
  const s = c.s_desde_anterior
  switch (c.regla) {
    case 'bajar': return [
      (typeof c.pico30 === 'number' && c.pico30 > (c.T30 ?? e.T30) + 0.5
        ? `La temperatura a 30 s era de ${f1(c.T30 ?? e.T30)} °C, pero el pico previsto dentro de esos 30 s llegaba a ${f1(c.pico30)} °C, por encima del umbral de actuación de ${f0(c.umbral_bajar)} °C (objetivo de ${f0(c.T_obj)} °C menos el margen). Con turbo a carga parcial el pico llega antes de los 30 s.`
        : `La temperatura prevista a 30 s era de ${f1(c.T30 ?? e.T30)} °C, por encima del umbral de actuación de ${f0(c.umbral_bajar)} °C (objetivo de ${f0(c.T_obj)} °C menos el margen).`),
      c.primera ? 'Era la primera bajada del episodio, así que no esperó el intervalo entre órdenes.' : `Habían pasado ${s === null ? '--' : f0(s)} s desde la orden anterior (el intervalo mínimo es de ${f0(c.intervalo)} s).`,
      `Bajó un escalón de ${f0(c.escalon)} %, sin pasar del mínimo de seguridad del ${f0(c.minimo)} %. Por debajo del 100 % se quita el turbo y la frecuencia queda en ese porcentaje de la base de 2400 MHz.`]
    case 'subir': return [
      `La prevista a 30 s había bajado a ${f1(c.T30 ?? e.T30)} °C, por debajo del umbral de vuelta de ${f0(c.umbral_subir)} °C.`,
      `El pico previsto si subía el límite era de ${f1(c.T30_subir)} °C, también por debajo, así que el turbo no volvería a calentar el chip (REQ-0031).`,
      `Habían pasado ${s === null ? '--' : f0(s)} s desde la orden anterior (mínimo ${f0(c.intervalo)} s). Subió un escalón de ${f0(c.escalon)} %.`]
    case 'predictivo': {
      const lista = Object.entries(c.picos || {}).sort((a, b) => +b[0] - +a[0]).map(([L, v]) => `${L} %, ${f1(v)} °C`).join(' · ')
      return c.sentido === 'subir' ? [
        `Estrategia predictiva. El modelo calculó el pico previsto en los próximos 30 s con cada límite (${lista}).`,
        `Con el ${f0(c.objetivo)} % el pico quedaba por debajo del umbral de vuelta de ${f0(c.umbral_subir)} °C, así que subió ${f0(c.escalon)} puntos de una vez, tras ${s === null ? '--' : f0(s)} s desde la orden anterior (mínimo ${f0(c.intervalo)} s).`]
        : [
        `Estrategia predictiva. El modelo calculó el pico previsto en los próximos 30 s con cada límite (${lista}).`,
        `Eligió el ${f0(c.objetivo)} %, el límite más alto que deja el pico por debajo de ${f0(c.umbral_bajar)} °C, sin pasar del mínimo del ${f0(c.minimo)} %.`,
        c.primera ? 'Era la primera bajada del episodio, así que no esperó el intervalo entre órdenes.' : `Habían pasado ${s === null ? '--' : f0(s)} s desde la orden anterior (el intervalo mínimo es de ${f0(c.intervalo)} s).`]
    }
    case 'apagado': return ['El gemelo se puso en pausa (modo apagado) y devolvió el límite al valor de fábrica.']
    case 'modelo_alarma': return ['El modelo estaba en alarma (su error a 30 s superaba los 5 °C), así que el control dejó de fiarse de sus predicciones y volvió al 100 %.']
    case 'sin_datos': return ['Más de 30 s sin datos del conector, vuelta al 100 % por seguridad.']
    default: return [e.motivo || '']
  }
}

function EscalaPorQue({ e }) {
  const c = e.contexto || {}
  const W = 320, a = 50, b = 100
  const X = (v) => ((Math.max(a, Math.min(b, v)) - a) / (b - a)) * W
  const marcas = [[c.umbral_subir, '#34d399', 'vuelta'], [c.umbral_bajar, '#ff8a3d', 'actuación'], [94, '#ff2a2a', 'freno']].filter(([v]) => typeof v === 'number')
  return (
    <svg viewBox={`0 0 ${W} 54`} className="mt-1.5 w-full">
      <line x1="0" x2={W} y1="18" y2="18" stroke="rgba(148,163,184,0.25)" strokeWidth="2" />
      {marcas.map(([v, col, t], k) => <g key={t}><line x1={X(v)} x2={X(v)} y1="10" y2={k % 2 ? 40 : 28} stroke={col} strokeWidth="1.5" strokeOpacity="0.8" />
        <text x={X(v)} y={k % 2 ? 50 : 38} textAnchor="middle" className="font-mono" style={{ fontSize: 8, fill: col }}>{t} {f0(v)}</text></g>)}
      {typeof e.T === 'number' && <circle cx={X(e.T)} cy="18" r="4.5" fill="#00f0ff" />}
      {typeof e.T30 === 'number' && <circle cx={X(e.T30)} cy="18" r="4.5" fill="#000000" stroke="#ff8a3d" strokeWidth="2" />}
      {typeof c.T30_subir === 'number' && c.regla === 'subir' && <circle cx={X(c.T30_subir)} cy="18" r="3.5" fill="#000000" stroke="#a78bfa" strokeWidth="2" />}
      <text x="0" y="8" className="font-mono" style={{ fontSize: 8, fill: '#64748b' }}>● real  ○ prevista a 30 s{c.regla === 'subir' ? '  ○ pico con el límite subido' : ''}</text>
    </svg>
  )
}

function Acciones({ eventos, abiertoInicial = null }) {
  const [abierto, setAbierto] = useState(abiertoInicial)
  return (
    <div className="space-y-1.5">
      {eventos.length === 0 && <p className="text-xs text-tenue">Sin acciones registradas.</p>}
      {eventos.map((e, i) => {
        const fan = e.actuador === 'ventilador'
        const baja = !fan && e.nuevo !== null && e.anterior !== null && e.nuevo < e.anterior
        const hora = e.ts ? new Date(e.ts).toLocaleTimeString('es-ES') : ''
        const txt = fan ? `ventilador ${e.anterior === null ? 'curva' : Math.round(e.anterior) + ' %'} a ${e.nuevo === null ? 'curva' : Math.round(e.nuevo) + ' %'}` : `límite ${e.anterior ?? '--'} a ${e.nuevo} %`
        const col = fan ? '#00f0ff' : baja ? '#ff8a3d' : '#34d399'
        return (
          <div key={i} onClick={() => setAbierto(abierto === i ? null : i)}
            className={`cursor-pointer rounded-lg border px-2.5 py-2 transition ${abierto === i ? 'border-cian/40 bg-cian/[0.06]' : 'border-white/5 bg-white/[0.03] hover:border-white/15'}`}>
            <div className="flex items-start gap-2">
              <div className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{ background: col, boxShadow: `0 0 8px ${col}` }} />
              <div className="min-w-0 flex-1">
                <div className="flex justify-between gap-2"><span className="cifra text-xs text-slate-100">{txt}</span><span className="font-mono text-[10px] text-tenue">{hora}</span></div>
                <div className="truncate text-[11px] text-slate-400">{e.motivo}</div>
                <div className="font-mono text-[10px] text-tenue">T {f0(e.T)} °C · prevista {f1(e.T30)} °C · {e.modo}{e.src === 'sim' ? ' · simulado' : ''}
                  <span className="ml-1 text-cian">{abierto === i ? '▾ ocultar' : '▸ por qué'}</span></div>
              </div>
            </div>
            {abierto === i && (
              <div className="mt-2 space-y-1.5 border-t border-white/10 pt-2 text-[11px] leading-relaxed text-slate-300">
                {porQue(e).map((l, k) => <p key={k}>{l}</p>)}
                {!fan && <EscalaPorQue e={e} />}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function Escenarios({ escenario, futuro, setFuturo, verEnGrafica, setVerEnGrafica }) {
  const [L, setL] = useState(80)
  const pedir = (tipo, valor) => { setFuturo(null); api('escenario', { tipo, valor }).catch(() => {}) }
  const W = 300, H = 120
  const pts = escenario?.ok ? escenario.T.map((y, i) => `${(escenario.t[i] / 600) * W},${H - ((Math.max(30, Math.min(100, y)) - 30) / 70) * H}`).join(' ') : ''
  // recorrer el escenario en la escena 3D, el instante elegido y la prevista 30 s después
  const recorrer = (seg) => {
    const i = Math.round(seg / escenario.paso_s)
    const T = escenario.T[Math.min(i, escenario.T.length - 1)]
    const T30 = escenario.T[Math.min(i + Math.round(30 / escenario.paso_s), escenario.T.length - 1)]
    setFuturo({ t: seg, T, T30, tipo: escenario.tipo, valor: escenario.valor })
  }
  const xFut = futuro && escenario?.ok ? (futuro.t / 600) * W : null
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-400">Qué pasaría en los próximos 10 minutos según MOD-001, a partir del estado actual.</p>
      <button className="boton w-full justify-center" onClick={() => pedir('mantener', null)}><Activity size={14} /> Mantener la carga actual</button>
      <div className="flex items-center gap-2">
        <button className="boton flex-1 justify-center" onClick={() => pedir('limite', L)}><Gauge size={14} /> Límite del {L} %</button>
        <input type="range" min="60" max="100" step="5" value={L} onChange={(e) => setL(+e.target.value)} className="w-28" />
      </div>
      <button className="boton w-full justify-center" onClick={() => pedir('rpm', 15)}><Fan size={14} /> Ventilador un 15 % más rápido (simulado)</button>
      {escenario && (
        <div className="rounded-xl border border-white/10 bg-black/30 p-3">
          {escenario.ok ? (
            <>
              <div className="cifra text-sm text-slate-100">máx. {f1(escenario.T_max)} °C · {escenario.s_sobre_objetivo} s sobre {f0(escenario.T_obj)} °C</div>
              <div className="mb-1 text-[11px] text-slate-400">{escenario.freno_firmware ? 'El firmware llegaría a frenar' : 'Sin freno del firmware'} · {Math.round(escenario.ms_total)} ms{escenario.nota ? ` · ${escenario.nota}` : ''}</div>
              <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
                <line x1="0" x2={W} y1={H - ((escenario.T_obj - 30) / 70) * H} y2={H - ((escenario.T_obj - 30) / 70) * H} stroke="#ff2a2a" strokeDasharray="4 4" strokeOpacity="0.6" />
                <polyline points={pts} fill="none" stroke={escenario.simulado ? '#34d399' : colorTermico(escenario.T_max)} strokeWidth="2.2" />
                {xFut !== null && <line x1={xFut} x2={xFut} y1="0" y2={H} stroke="#e2e8f0" strokeOpacity="0.7" strokeDasharray="3 3" />}
              </svg>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button className={`boton ${verEnGrafica ? 'boton-on' : ''}`} onClick={() => setVerEnGrafica(!verEnGrafica)}><Activity size={13} /> Ver en la gráfica</button>
                {futuro && <button className="boton" onClick={() => setFuturo(null)}><X size={13} /> Volver al presente</button>}
              </div>
              <label className="mt-2 block text-[11px] text-slate-400">Recorrer en 3D
                <span className="cifra ml-2 text-slate-100">{futuro ? `+${Math.floor(futuro.t / 60)} min ${String(futuro.t % 60).padStart(2, '0')} s · ${f1(futuro.T)} °C` : 'ahora'}</span>
                <input type="range" min="0" max="600" step={escenario.paso_s} value={futuro?.t ?? 0} onChange={(e) => recorrer(+e.target.value)} className="w-full" />
              </label>
            </>
          ) : <div className="text-xs text-rojo">{escenario.motivo}</div>}
        </div>
      )}
    </div>
  )
}

function Sistema({ estado, m }) {
  const [pin, setPin] = useState('')
  const [ficha, setFicha] = useState(null)
  const [msg, setMsg] = useState('')
  const ctl = estado?.config?.control || {}
  const [T_obj, setTobj] = useState(ctl.T_obj ?? 90)
  const [minimo, setMinimo] = useState(ctl.minimo ?? 60)
  const [estrategia, setEstrategia] = useState(ctl.estrategia ?? 'reglas')
  const col = { activo: '#34d399', sin_latido: '#facc15', caido: '#ff2a2a', parado: '#ff2a2a' }
  const inf = estado?.informe
  return (
    <div className="space-y-4">
      <div>
        <div className="etiqueta mb-2">Servicios del gemelo</div>
        <div className="grid grid-cols-2 gap-1.5">
          {Object.entries(estado?.servicios || {}).map(([s, r]) => (
            <div key={s} className="flex items-center gap-2 rounded-md bg-white/[0.03] px-2 py-1">
              <span className="h-2 w-2 rounded-full" style={{ background: col[r.estado] || '#64748b', boxShadow: `0 0 6px ${col[r.estado] || '#64748b'}` }} />
              <span className="font-mono text-[11px] text-slate-200">{s}</span>
              <span className="ml-auto text-[10px]" style={{ color: col[r.estado] || '#64748b' }}>{r.estado.replace('_', ' ')}</span>
            </div>
          ))}
        </div>
      </div>
      <div>
        <div className="etiqueta mb-2 flex items-center gap-1.5"><Lock size={11} /> Administración</div>
        {!ficha ? (
          <div className="flex gap-2">
            <input type="password" value={pin} onChange={(e) => setPin(e.target.value)} placeholder="PIN"
              className="w-28 rounded-lg border border-white/10 bg-black/40 px-2 py-1.5 font-mono text-sm text-slate-100 outline-none focus:border-cian/60" />
            <button className="boton" onClick={() => api('admin/entrar', { pin }).then((d) => { setFicha(d.ficha); setMsg('Rol de administrador activo') }).catch((e) => setMsg(e.message)).finally(() => setPin(''))}>Entrar</button>
          </div>
        ) : (
          <div className="space-y-2">
            <label className="block text-xs text-slate-300">Temperatura objetivo <span className="cifra text-cian">{T_obj} °C</span>
              <input type="range" min="70" max="95" value={T_obj} onChange={(e) => setTobj(+e.target.value)} className="w-full" /></label>
            <label className="block text-xs text-slate-300">Límite mínimo de seguridad <span className="cifra text-naranja">{minimo} %</span>
              <input type="range" min="60" max="100" step="5" value={minimo} onChange={(e) => setMinimo(+e.target.value)} className="w-full" /></label>
            <div className="flex items-center gap-2 text-xs text-slate-300">Estrategia
              {['reglas', 'predictivo'].map((e) => <button key={e} className={`boton ${estrategia === e ? 'boton-on' : ''}`} onClick={() => setEstrategia(e)}>{e === 'reglas' ? 'Reglas' : 'Predictiva'}</button>)}
            </div>
            <button className="boton boton-on" onClick={() => api('admin/ajustes', { ficha, T_obj, minimo, estrategia }).then(() => setMsg(`Guardado, objetivo ${T_obj} °C, mínimo ${minimo} % y estrategia ${estrategia}`)).catch((e) => setMsg(e.message))}>Guardar ajustes</button>
          </div>
        )}
        {msg && <p className="mt-1.5 text-[11px] text-slate-400">{msg}</p>}
        <p className="mt-1 text-[10px] text-tenue">La temperatura objetivo, el mínimo y la estrategia (por reglas o predictiva) solo se cambian con el rol de administrador. Estrategia actual, {ctl.estrategia === 'predictivo' ? 'predictiva' : 'por reglas'}.</p>
      </div>
      <div>
        <div className="etiqueta mb-2">Recalibración del modelo</div>
        {(() => {
          const r = estado?.recalibracion || {}
          const c = r.candidata
          const est = { candidata: 'hay una versión candidata', sin_mejora: 'sin mejora, sigue la versión en servicio', sin_datos_suficientes: 'sin datos suficientes' }
          return (
            <div className="space-y-1.5 text-xs text-slate-300">
              <p>{r.buscando ? 'Buscando una versión mejor con los datos de uso real...' : r.fecha ? `Última búsqueda ${new Date(r.fecha).toLocaleDateString()}, ${est[r.estado] || r.estado}${r.motivo && r.estado !== 'candidata' ? ` (${r.motivo})` : ''}.` : 'Todavía no se ha buscado ninguna versión.'}</p>
              {r.mensaje && !r.buscando && <p className="text-[11px] text-slate-400">{r.mensaje}</p>}
              {c && (
                <div className="rounded-lg border border-cian/30 bg-cian/5 p-2">
                  <div className="font-mono text-[11px] text-cian">Candidata {c.version}, error a 30 s en transitorios {c.actual} a {c.nueva} °C</div>
                  <div className="text-[10px] text-slate-400">{Object.entries(c.parametros || {}).map(([k, v]) => `${k} ${v.actual} a ${v.candidata}`).join(' · ')}</div>
                  {ficha && (
                    <div className="mt-1.5 flex gap-2">
                      <button className="boton boton-on" onClick={() => api('admin/modelo/aprobar', { ficha }).then((d) => setMsg(`Aprobada ${d.version}, se valida y se reinician los servicios del modelo`)).catch((e) => setMsg(e.message))}>Aprobar</button>
                      <button className="boton" onClick={() => api('admin/modelo/descartar', { ficha }).then(() => setMsg('Candidata descartada')).catch((e) => setMsg(e.message))}>Descartar</button>
                    </div>
                  )}
                </div>
              )}
              {ficha && !r.buscando && <button className="boton" onClick={() => api('admin/modelo/buscar', { ficha }).then(() => setMsg('Buscando, tarda un par de minutos')).catch((e) => setMsg(e.message))}>Buscar ahora</button>}
              <p className="text-[10px] text-tenue">Cada semana el gemelo reajusta el modelo con el uso real y solo propone la versión nueva si predice mejor. Nunca la adopta sola, la aprueba o la descarta el administrador.</p>
            </div>
          )
        })()}
      </div>
      <div>
        <div className="etiqueta mb-2">Avisos de Windows</div>
        <button className={`boton ${estado?.avisos !== false ? 'boton-on' : ''}`} onClick={() => api('avisos', { activos: estado?.avisos === false })}>
          {estado?.avisos !== false ? 'Activados' : 'Desactivados'}
        </button>
        <p className="mt-1 text-[10px] text-tenue">Avisa cuando el gemelo limita el procesador o lo devuelve al 100 % y con las alertas importantes, aunque el cuadro de mando esté cerrado.</p>
      </div>
      <div>
        <div className="etiqueta mb-2">Estado de la refrigeración</div>
        <Mantenimiento t={estado?.v?.['GD.PC1.diag.mantenimiento']} />
      </div>
      <div>
        <div className="etiqueta mb-2 flex items-center justify-between">Informe semanal <button className="text-[10px] text-cian hover:underline" onClick={() => api('informe', {})}>generar ahora</button></div>
        {inf ? (
          <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
            <Dato k="s a 94 °C o más" v={inf.throttling?.segundos_a_94} />
            <Dato k="episodios evitados" v={`${inf.episodios_del_gemelo?.evitados} de ${(inf.episodios_del_gemelo?.evitados ?? 0) + (inf.episodios_del_gemelo?.no_evitados ?? 0)}`} />
            <Dato k="horas con límite" v={inf.limite_activo_h} />
            <Dato k="rendimiento relativo" v={inf.rendimiento?.rendimiento_relativo_estimado ?? '--'} />
          </div>
        ) : <p className="text-xs text-tenue">Sin informe todavía.</p>}
      </div>
      <div className="text-[10px] text-tenue">Modelo {m.version || 'MOD-001'} · estado {m.modeloEstado || '--'}{m.mae ? ` · error a 30 s ${m.mae.toFixed(1)} °C` : ''}</div>
    </div>
  )
}
const Dato = ({ k, v }) => <div className="rounded-md bg-white/[0.03] px-2 py-1.5"><div className="text-[9px] uppercase tracking-wider text-tenue">{k}</div><div className="text-slate-100">{v ?? '--'}</div></div>

// ---------------------------------------------------------------- mantenimiento predictivo de la refrigeración (26/11)
const ESTADO_MANT = { sin_datos: ['sin medidas todavía', '#64748b'], sin_datos_suficientes: ['midiendo, aún sin tendencia', '#94a3b8'],
  estable: ['estable', '#34d399'], vigilar: ['planificar limpieza', '#facc15'], mantenimiento: ['limpiar o cambiar pasta', '#ff8a3d'] }
const pct = (x) => (typeof x === 'number' ? `${x >= 0 ? '+' : ''}${(x * 100).toFixed(1)} %` : '--')
function Mantenimiento({ t }) {
  if (!t) return <p className="text-[11px] text-tenue">El diagnóstico aún no ha publicado el estado de la refrigeración.</p>
  const [txt, col] = ESTADO_MANT[t.estado] || [t.estado, '#94a3b8']
  return (
    <div className="space-y-1 text-[11px]">
      <div className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: col, boxShadow: `0 0 6px ${col}` }} />
        <span style={{ color: col }}>{txt}</span></div>
      <div className="grid grid-cols-2 gap-1.5 font-mono text-[10px]">
        <Dato k="último desvío" v={pct(t.desvio_ultimo)} /><Dato k="desvío medio" v={pct(t.desvio_medio)} />
        <Dato k="medidas" v={`${t.n ?? 0} en ${t.dias ?? 0} días`} /><Dato k="tendencia" v={typeof t.pendiente_pct_semana === 'number' ? `${t.pendiente_pct_semana >= 0 ? '+' : ''}${t.pendiente_pct_semana} %/semana` : '--'} />
      </div>
      <p className="text-[10px] leading-snug text-tenue">
        {t.fecha_prevista ? `Al ritmo actual llegaría al 15 % de desvío hacia el ${new Date(t.fecha_prevista).toLocaleDateString('es-ES')}. ` : ''}
        {t.motivo ? `Sin tendencia, ${t.motivo}. ` : ''}Resistencia térmica medida en cada carga sostenida frente a la del modelo (REQ-0060). Sube con el polvo o la pasta degradada.
      </p>
    </div>
  )
}

// ---------------------------------------------------------------- ficha de una pieza (maqueta digital, as-built y as-maintained)
const NOMBRE_NUCLEO = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'E1', 'E2', 'E3', 'E4']
function valorTag(v) {
  if (v === null || v === undefined) return '--'
  if (Array.isArray(v)) {
    const n = v.filter((x) => typeof x === 'number')
    return n.length ? `${Math.min(...n)} a ${Math.max(...n)} (${n.length} valores)` : '--'
  }
  return typeof v === 'number' ? (Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)) : String(v)
}
function FichaPieza({ id, maqueta, estado, m, cerrar }) {
  if (!maqueta) return null
  const el = maqueta.elementos.find((e) => e.id === id)
  if (!el) return null
  const padre = maqueta.elementos.find((e) => e.id === el.padre)
  const rel = maqueta.relaciones_termicas.filter((r) => r.desde === id || r.hasta === id)
  const nombre = (x) => maqueta.elementos.find((e) => e.id === x)?.nombre || x
  const hist = maqueta.historial.filter((h) => h.elemento === id)
  const v = estado?.v || {}
  return (
    <div className="vidrio pointer-events-auto max-h-[52vh] w-[400px] overflow-y-auto border-cian/30 p-3">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-cian">{el.id} · {el.nivel}</div>
          <div className="text-sm font-semibold text-slate-100">{el.nombre}</div>
          {padre && <div className="text-[10px] text-tenue">dentro de {padre.nombre}</div>}
        </div>
        <button onClick={cerrar} className="text-slate-400 hover:text-white"><X size={14} /></button>
      </div>
      <div className="mb-2 grid grid-cols-2 gap-1.5 font-mono text-[10px]">
        <div className="rounded-md bg-white/[0.04] px-2 py-1"><span className="text-tenue">sensor </span>{el.sensor}</div>
        <div className="rounded-md bg-white/[0.04] px-2 py-1"><span className="text-tenue">actuador </span>{el.actuador}</div>
      </div>
      {Object.keys(el.atributos || {}).length > 0 && (
        <table className="mb-2 w-full text-[11px]"><tbody>
          {Object.entries(el.atributos).map(([k, x]) => (
            <tr key={k} className="border-b border-white/5"><td className="py-0.5 pr-2 align-top text-tenue">{k.replaceAll('_', ' ')}</td><td className="py-0.5 text-slate-200">{String(x)}</td></tr>
          ))}
        </tbody></table>
      )}
      {el.tags?.length > 0 && (
        <div className="mb-2">
          <div className="etiqueta mb-1">Señales en vivo</div>
          {el.tags.map((t) => <div key={t} className="flex justify-between font-mono text-[10px]"><span className="text-slate-400">{t}</span><span className="text-slate-100">{valorTag(v[t])}</span></div>)}
          {id === 'PC1.CPU' && m.nucleos && (
            <div className="mt-1 grid grid-cols-5 gap-1">
              {m.nucleos.map((x, i) => <div key={i} className="rounded bg-white/[0.04] py-0.5 text-center font-mono text-[10px]" style={{ color: colorTermico(x) }}>{NOMBRE_NUCLEO[i]} {f0(x)}</div>)}
            </div>
          )}
        </div>
      )}
      {rel.length > 0 && (
        <div className="mb-2">
          <div className="etiqueta mb-1">Relaciones térmicas</div>
          {rel.map((r, i) => <div key={i} className="text-[11px] text-slate-300">{r.tipo} {r.desde === id ? `hacia ${nombre(r.hasta)}` : `desde ${nombre(r.desde)}`} <span className="text-tenue">· {r.estado}</span></div>)}
        </div>
      )}
      {(id === 'PC1.HSK' || id === 'PC1.FAN1' || id === 'PC1.FAN2') && (
        <div className="mb-2">
          <div className="etiqueta mb-1">Estado de la refrigeración</div>
          <Mantenimiento t={v['GD.PC1.diag.mantenimiento']} />
        </div>
      )}
      <div>
        <div className="etiqueta mb-1">Historial de mantenimiento</div>
        {hist.length === 0 ? <p className="text-[11px] text-tenue">Sin intervenciones registradas en la maqueta.</p>
          : hist.map((h, i) => <div key={i} className="text-[11px] text-slate-300"><span className="font-mono text-tenue">{h.fecha || 'sin fecha'}</span> · {h.evento}</div>)}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- repetición de episodios del historian
const aLocal = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
function Repeticion({ cargarEpisodio }) {
  const [lista, setLista] = useState([])
  const [desde, setDesde] = useState(aLocal(new Date(Date.now() - 15 * 60000)))
  const [hasta, setHasta] = useState(aLocal(new Date()))
  const [msg, setMsg] = useState('')
  const [cargando, setCargando] = useState(false)
  useEffect(() => { api('episodios').then(setLista).catch(() => {}) }, [])
  const cargar = (a, b, nombre) => {
    setCargando(true); setMsg('Consultando el historian...')
    cargarEpisodio(a, b, nombre).then(() => setMsg('')).catch((e) => setMsg(e.message)).finally(() => setCargando(false))
  }
  const ultimos = (min) => cargar(new Date(Date.now() - min * 60000).toISOString(), new Date().toISOString(), `Últimos ${min} min`)
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-400">Reproduce un tramo guardado en InfluxDB en la escena 3D, los paneles y la gráfica, con las órdenes que dio el gemelo.</p>
      <div>
        <div className="etiqueta mb-1.5">Ensayos guardados</div>
        <div className="space-y-1">
          {lista.map((e) => (
            <button key={e.id} disabled={cargando} className="flex w-full items-center justify-between rounded-lg border border-white/5 bg-white/[0.03] px-2.5 py-1.5 text-left hover:border-cian/40"
              onClick={() => cargar(e.desde, e.hasta, e.nombre)}>
              <span className="text-xs text-slate-200">{e.nombre}</span>
              <span className="font-mono text-[10px] text-tenue">{new Date(e.desde).toLocaleString('es-ES', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="flex gap-2">
        <button className="boton flex-1 justify-center" disabled={cargando} onClick={() => ultimos(15)}>Últimos 15 min</button>
        <button className="boton flex-1 justify-center" disabled={cargando} onClick={() => ultimos(60)}>Última hora</button>
      </div>
      <div className="space-y-1.5">
        <div className="etiqueta">Tramo a medida (hasta 3 h)</div>
        <input type="datetime-local" value={desde} onChange={(e) => setDesde(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-2 py-1 font-mono text-xs text-slate-100" />
        <input type="datetime-local" value={hasta} onChange={(e) => setHasta(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-2 py-1 font-mono text-xs text-slate-100" />
        <button className="boton w-full justify-center" disabled={cargando} onClick={() => cargar(new Date(desde).toISOString(), new Date(hasta).toISOString(), 'Tramo a medida')}><Play size={13} /> Reproducir</button>
      </div>
      {msg && <p className="text-[11px] text-slate-400">{msg}</p>}
    </div>
  )
}

function BarraRepeticion({ rep, setRep }) {
  const p = rep.puntos[Math.floor(rep.i)]
  const fecha = new Date(p.t * 1000)
  return (
    <div className="vidrio pointer-events-auto flex w-[640px] items-center gap-3 border-violet-400/40 px-3 py-2">
      <span className="rounded-full bg-violeta px-2 py-0.5 font-mono text-[10px] font-bold text-black">REPETICIÓN</span>
      <div className="min-w-0">
        <div className="truncate text-xs text-slate-100">{rep.nombre}</div>
        <div className="font-mono text-[10px] text-tenue">{fecha.toLocaleDateString('es-ES')} {fecha.toLocaleTimeString('es-ES')}</div>
      </div>
      <button className="boton" onClick={() => setRep({ ...rep, play: !rep.play, i: rep.i >= rep.puntos.length - 1 ? 0 : rep.i })}>{rep.play ? <Pause size={13} /> : <Play size={13} />}</button>
      {[1, 5, 10, 30].map((v) => <button key={v} className={`boton px-2 ${rep.vel === v ? 'boton-on' : ''}`} onClick={() => setRep({ ...rep, vel: v })}>{v}x</button>)}
      <input type="range" min="0" max={rep.puntos.length - 1} value={Math.floor(rep.i)} onChange={(e) => setRep({ ...rep, i: +e.target.value })} className="flex-1" />
      <button className="boton" onClick={() => setRep(null)}><X size={13} /> Salir</button>
    </div>
  )
}

// ---------------------------------------------------------------- interfaz completa
export default function DashboardUI({ estado, serie, conectado, modelo, m, vista, setVista, foco, previa, setPrevia,
  cubierta, setCubierta, aire, setAire, exportar, capturar, pieza, setPieza, futuro, setFuturo, rep, setRep, cargarEpisodio,
  ligero, setLigero }) {
  const [cajon, setCajonBase] = useState(null)
  const [aviso, setAviso] = useState('')
  const [verEsc, setVerEsc] = useState(true)        // trayectoria del último escenario en la gráfica
  const [porQueAbierto, setPorQueAbierto] = useState(null)
  const [maqueta, setMaqueta] = useState(null)
  useEffect(() => { api('maqueta').then(setMaqueta).catch(() => {}) }, [])
  const setCajon = (c, abrirPrimero = false) => { setPorQueAbierto(abrirPrimero ? 0 : null); setCajonBase(c) }
  const ultima = (estado?.eventos || [])[0]
  const est = ESTADOS[m.estadoGeneral] || ESTADOS.OPTIMO
  const Icono = est.icono
  const sim = m.src === 'sim'
  const enFoco = (...ids) => ids.includes(foco)
  const freno = m.frenoFirmware
  const pausar = () => api('modo', { modo: m.modo === 'apagado' ? 'automatico' : 'apagado' }).catch(() => {})
  const alertas = estado?.alertas || []
  const cajones = { acciones: ['Acciones del gemelo', History], escenarios: ['Escenarios', FlaskConical],
    repeticion: ['Repetición de episodios', Rewind], sistema: ['Sistema', Server] }
  const fuente = m.repeticion ? ['REPETICIÓN', '#a78bfa'] : m.sinDatos ? ['SIN DATOS', '#ff2a2a'] : sim ? ['DATOS SIMULADOS', '#facc15'] : ['DATOS REALES', '#34d399']
  const conFantasma = m.Tg !== null && m.T !== null && m.Tg - m.T > 0.5
  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col p-3 text-slate-200">
      {/* barra superior */}
      <header className="vidrio pointer-events-auto flex items-center gap-3 px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <div className="grid h-8 w-8 place-items-center rounded-lg bg-cian/10 ring-1 ring-cian/40"><ThermometerSun size={17} className="text-cian" /></div>
          <div>
            <div className="font-mono text-sm font-bold tracking-[0.22em] text-slate-100">GEMELO TÉRMICO</div>
            <div className="text-[10px] text-tenue">PC1 · Lenovo IdeaPad Slim 3 · i7-13620H</div>
          </div>
        </div>
        <div className={`ml-2 flex items-center gap-2 rounded-full border px-3 py-1 ${est.pulso ? 'animate-pulso' : ''}`} style={{ borderColor: `${est.color}80`, background: `${est.color}14`, boxShadow: `0 0 18px ${est.color}40` }}>
          <Icono size={14} style={{ color: est.color }} />
          <span className="font-mono text-xs font-bold tracking-widest" style={{ color: est.color }}>{est.texto}</span>
        </div>
        <span className="rounded-full px-2.5 py-0.5 font-mono text-[10px] font-bold" style={{ background: fuente[1], color: '#000000' }}>{fuente[0]}</span>
        {!conectado && <span className="font-mono text-[10px] text-rojo">sin conexión con el servidor</span>}
        <div className="mx-auto flex items-center gap-1">
          <Camera size={13} className="mr-1 text-tenue" />
          {Object.entries(VISTAS).filter(([, v]) => !v.oculta).map(([k, v]) => (
            <button key={k} className={`boton ${vista.split('|')[0] === k ? 'boton-on' : ''}`} onClick={() => setVista(`${k}|${Date.now()}`)}>{v.nombre}</button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <button className={`boton ${ligero ? 'boton-on' : ''}`} onClick={() => setLigero(!ligero)}
            title="Modo ligero. La escena 3D conserva sus efectos pero se dibuja a 12 fotogramas por segundo y los paneles sin desenfoque, para no cargar la gráfica integrada (que comparte chip con la CPU) durante una prueba de carga o la demo"><Feather size={14} /></button>
          <button className={`boton ${aire ? 'boton-on' : ''}`} onClick={() => setAire(!aire)} title="Flujo de aire"><Wind size={14} /></button>
          <button className={`boton ${cubierta ? 'boton-on' : ''}`} onClick={() => setCubierta(!cubierta)} title="Cubierta de cristal"><Eye size={14} /></button>
          <button className={`boton ${previa.activa ? 'boton-on' : ''}`} onClick={() => setPrevia({ ...previa, activa: !previa.activa })}><SlidersHorizontal size={14} /> Vista previa</button>
          {Object.entries(cajones).map(([k, [t, I]]) => (
            <button key={k} className={`boton ${cajon === k ? 'boton-on' : ''}`} onClick={() => setCajon(cajon === k ? null : k)}><I size={14} /> {t.split(' ')[0]}</button>
          ))}
          <button className="boton" title="Guardar la imagen de la escena 3D en docs/figuras"
            onClick={() => capturar().then((r) => setAviso(`Imagen guardada en ${r.fichero}`)).catch((e) => setAviso(`No se pudo guardar la imagen, ${e.message}`))
              .finally(() => setTimeout(() => setAviso(''), 5000))}><Camera size={14} /></button>
          <button className="boton" title="Guardar la maqueta 3D en glTF (docs/maqueta/maqueta_PC1.glb)"
            onClick={() => exportar().then((r) => setAviso(`Maqueta 3D guardada en ${r.fichero} (${Math.round(r.bytes / 1024)} kB)`))
              .catch((e) => setAviso(`No se pudo guardar la maqueta, ${e.message}`)).finally(() => setTimeout(() => setAviso(''), 6000))}><Download size={14} /></button>
          <button onClick={pausar} className="ml-1 inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-noche transition"
            style={{ background: m.modo === 'apagado' ? '#00f0ff' : '#ff8a3d' }}>
            {m.modo === 'apagado' ? <><Play size={14} /> Reanudar</> : <><Pause size={14} /> Pausar</>}
          </button>
          <span className="ml-1 rounded-md border border-white/10 px-2 py-1 font-mono text-[10px] uppercase text-slate-300">{m.modo || '--'}</span>
        </div>
      </header>

      <div className="mt-3 flex min-h-0 flex-1 gap-3">
        {/* panel izquierdo, sensores */}
        <aside className="pointer-events-auto flex w-[280px] flex-col gap-2.5 overflow-y-auto pr-1">
          <Tarjeta titulo="Temperatura del procesador" icono={Cpu} activo={enFoco('PC1.CPU')} onClick={() => setVista(`cpu|${Date.now()}`)}>
            <div className="flex items-center gap-3">
              <Anillo T={m.T} T30={m.T30} />
              <div className="space-y-1.5 font-mono text-[11px]">
                <div><span className="text-tenue">a 30 s </span><span className="cifra text-sm" style={{ color: colorTermico(m.T30) }}>{f1(m.T30)}</span></div>
                <div><span className="text-tenue">a 60 s </span><span className="cifra" style={{ color: colorTermico(m.T60) }}>{f1(m.T60)}</span></div>
                <div><span className="text-tenue">TjMax </span><span className="cifra">100</span></div>
                <div className="flex items-center gap-1 text-[10px] text-naranja"><span className="inline-block h-2 w-2 rounded-full border-2 border-naranja" /> prevista</div>
              </div>
            </div>
          </Tarjeta>
          <Tarjeta titulo="Frecuencia de los núcleos P" icono={Zap} activo={enFoco('PC1.CPU')}>
            <div className="mb-1.5 flex items-baseline justify-between">
              <span className="cifra text-2xl text-slate-100">{f0(m.f)}<span className="ml-1 text-xs text-tenue">MHz</span></span>
              <span className="font-mono text-[11px] text-tenue">tope {f0(m.fMax)}</span>
            </div>
            <Barra valor={m.f} max={3400} color={freno ? '#ff2a2a' : m.lim < 100 ? '#a78bfa' : '#00f0ff'} marca={m.fMax} marcaColor="#e2e8f0" />
            <div className="mt-1.5 text-[11px]" style={{ color: freno ? '#ff2a2a' : m.lim < 100 ? '#a78bfa' : '#64748b' }}>
              {freno ? 'Freno térmico del firmware' : m.lim < 100 ? `Limitada por el gemelo al ${f0(m.lim)} %` : 'Sin limitación'}
            </div>
          </Tarjeta>
          <Tarjeta titulo="Potencia del paquete" icono={Activity} activo={enFoco('PC1.CPU', 'PC1.VRM')}>
            <div className="mb-1.5 flex items-baseline justify-between">
              <span className="cifra text-2xl text-slate-100">{f1(m.P)}<span className="ml-1 text-xs text-tenue">W</span></span>
              <span className="font-mono text-[11px]" style={{ color: m.turbo === 'turbo' ? '#ff8a3d' : '#64748b' }}>{m.turbo === 'turbo' ? 'TURBO' : `PL1 ${f0(modelo?.PL1)} W`}</span>
            </div>
            <Barra valor={m.P} max={48} color={m.P > (modelo?.PL1 ?? 25) ? '#ff8a3d' : '#00f0ff'} marca={modelo?.PL1 ?? 25} marcaColor="#facc15" />
          </Tarjeta>
          <Tarjeta titulo="Carga" icono={Gauge}>
            <div className="space-y-2 font-mono text-[11px]">
              <div><div className="mb-1 flex justify-between"><span className="text-tenue">CPU</span><span>{f0(m.carga)} %</span></div><Barra valor={m.carga} max={100} color="#a78bfa" /></div>
              <div><div className="mb-1 flex justify-between"><span className="text-tenue">gráfica integrada</span><span>{f0(m.igpu)} %</span></div><Barra valor={m.igpu} max={100} color="#0891b2" /></div>
            </div>
          </Tarjeta>
          <Tarjeta titulo="Ventiladores" icono={Fan} activo={enFoco('PC1.FAN1', 'PC1.FAN2')} onClick={() => setVista(`aire|${Date.now()}`)}>
            <div className="mb-1.5 flex items-baseline justify-between">
              <span className="cifra text-2xl text-slate-100">{f0(m.rpm)}<span className="ml-1 text-xs text-tenue">RPM</span></span>
              <span className="font-mono text-[11px] text-tenue">1900 a 5400</span>
            </div>
            <Barra valor={m.rpm} max={5400} color="#34d399" />
            {sim && <div className="mt-1.5 text-[11px] text-cian">Ventilador virtual {m.ventiladorVirtual === null ? 'en la curva de fábrica' : `al ${f0(m.ventiladorVirtual)} %`}</div>}
          </Tarjeta>
          <Tarjeta titulo="Memoria y almacenamiento" icono={HardDrive} activo={enFoco('PC1.SSD1', 'PC1.RAM2', 'PC1.RAM1')} onClick={() => setVista(`memoria|${Date.now()}`)}>
            <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
              <div className="flex items-center gap-1.5"><MemoryStick size={13} className="text-tenue" /><span style={{ color: colorTermico(m.ram) }}>{f1(m.ram)} °C</span></div>
              <div className="flex items-center gap-1.5"><HardDrive size={13} className="text-tenue" /><span style={{ color: colorTermico(m.ssd) }}>{f0(m.ssd)} °C</span></div>
            </div>
          </Tarjeta>
        </aside>

        {/* centro libre para la escena, con avisos de vista previa y simulador */}
        <main className="relative flex min-w-0 flex-1 flex-col justify-between">
          {/* la ficha va a un lado para no tapar la pieza enfocada, que queda en el centro */}
          {pieza && <div className="absolute left-0 top-0 z-10"><FichaPieza id={pieza} maqueta={maqueta} estado={estado} m={m} cerrar={() => setPieza(null)} /></div>}
          <div className="flex flex-wrap items-start justify-center gap-2">
            {rep && <BarraRepeticion rep={rep} setRep={setRep} />}
            {futuro && !rep && (
              <div className="vidrio pointer-events-auto flex items-center gap-3 border-emerald-400/40 px-3 py-2">
                <span className="rounded-full bg-emerald-400 px-2 py-0.5 font-mono text-[10px] font-bold text-black">ESCENARIO</span>
                <span className="text-xs text-slate-200">+{Math.floor(futuro.t / 60)} min {String(futuro.t % 60).padStart(2, '0')} s · {futuro.tipo === 'limite' ? `límite del ${futuro.valor} %` : futuro.tipo === 'rpm' ? 'ventilador +15 % (simulado)' : 'carga mantenida'} · {f1(futuro.T)} °C</span>
                <button className="boton" onClick={() => setFuturo(null)}><X size={13} /> Volver al presente</button>
              </div>
            )}
            {previa.activa && (
              <div className="vidrio pointer-events-auto w-[380px] p-3">
                <div className="etiqueta mb-2 text-amber-300">Vista previa local, no afecta al gemelo ni al equipo</div>
                {[['T', 'Temperatura', 30, 100, '°C'], ['carga', 'Carga', 0, 100, '%'], ['rpm', 'Ventilador', 1900, 5400, 'RPM']].map(([k, t, a, b, u]) => (
                  <label key={k} className="mb-1 flex items-center gap-2 text-xs"><span className="w-24 text-slate-400">{t}</span>
                    <input type="range" min={a} max={b} value={previa[k]} onChange={(e) => setPrevia({ ...previa, [k]: +e.target.value })} className="flex-1" />
                    <span className="cifra w-16 text-right">{previa[k]} {u}</span></label>
                ))}
              </div>
            )}
            {sim && <SimControles />}
          </div>
          {/* gráfica temporal */}
          <div className="vidrio pointer-events-auto h-[190px] px-4 pb-2 pt-3">
            <div className="mb-1 flex items-center gap-4">
              <span className="etiqueta">Temperatura real frente a la prevista a 30 s</span>
              <Leyenda color="#00f0ff" t="real" /><Leyenda color="#ff8a3d" t="prevista +30 s" discontinua />
              {m.mae !== null && <Leyenda color="#ff8a3d" t={`error ±${f1(m.mae)} °C`} banda />}
              <Leyenda color="#a78bfa" t="límite %" /><Leyenda color="#ff8a3d" t="actuación 88 °C" discontinua tenue /><Leyenda color="#ff2a2a" t="freno 94 °C" />
              {serie.some((p) => typeof p.Tg === 'number' && typeof p.T === 'number' && p.Tg - p.T > 0.5) && <Leyenda color="#e879f9" t="sin gemelo (estimado)" discontinua />}
              {verEsc && estado?.escenario?.ok && <Leyenda color="#34d399" t="escenario" discontinua />}
            </div>
            <div className="relative h-[140px]">
              <Linea serie={serie} maeActual={m.mae} escenario={verEsc ? estado?.escenario : null} />
              <div className="pointer-events-none absolute inset-y-0 left-0 flex flex-col justify-between py-0.5 font-mono text-[9px] text-tenue"><span>100</span><span>65</span><span>30</span></div>
              <div className="pointer-events-none absolute bottom-0 right-1 font-mono text-[9px] text-tenue">ahora +30 s</div>
            </div>
          </div>
        </main>

        {/* panel derecho, prevención */}
        <aside className="pointer-events-auto flex w-[300px] flex-col gap-2.5 overflow-y-auto pl-1">
          <Tarjeta titulo="Margen hasta el freno térmico" icono={ThermometerSun} activo={m.inminente}>
            <div className="flex items-end justify-between">
              <div>
                <div className="cifra text-4xl leading-none" style={{ color: colorTermico(m.holgura === null ? null : 94 - m.holgura) }}>{m.holgura === null ? '--' : m.holgura.toFixed(0)}<span className="ml-1 text-base text-tenue">°C</span></div>
                <div className="mt-1 text-[11px] text-tenue">ahora, hasta {f0(m.T_freno)} °C</div>
              </div>
              <div className="text-right">
                <div className="cifra text-xl" style={{ color: colorTermico(m.T30) }}>{m.holgura30 === null ? '--' : m.holgura30.toFixed(1)} °C</div>
                <div className="text-[11px] text-tenue">en 30 s</div>
              </div>
            </div>
            <div className="mt-2.5"><Barra valor={m.T === null ? null : m.T - 30} max={64} color={colorTermico(m.T)} marca={m.umbral - 30} marcaColor="#ff8a3d" /></div>
          </Tarjeta>
          <Tarjeta titulo="Prevención del throttling" icono={ShieldCheck} activo={m.inminente || m.lim < 100}>
            <div className="mb-2 grid grid-cols-3 gap-2 text-center font-mono">
              <div className="rounded-lg bg-white/[0.04] py-1.5"><div className="text-lg font-bold text-violeta">{f0(m.lim)}%</div><div className="text-[9px] text-tenue">límite</div></div>
              <div className="rounded-lg bg-white/[0.04] py-1.5"><div className="text-lg font-bold text-slate-100">{m.tObjetivo ? `${f0(m.tObjetivo)}s` : '--'}</div><div className="text-[9px] text-tenue">al objetivo</div></div>
              <div className="rounded-lg bg-white/[0.04] py-1.5"><div className="text-lg font-bold" style={{ color: m.modeloEstado === 'ok' ? '#34d399' : '#facc15' }}>{m.modeloEstado || '--'}</div><div className="text-[9px] text-tenue">modelo</div></div>
            </div>
            <p className="rounded-lg border px-2.5 py-2 text-xs leading-relaxed" style={{ borderColor: `${est.color}55`, background: `${est.color}0d`, color: '#e2e8f0' }}>{recomendacion(m)}</p>
            {conFantasma && (
              <div className="mt-2 flex items-center gap-2 rounded-lg border border-fuchsia-400/40 bg-fuchsia-400/[0.06] px-2.5 py-1.5">
                <Ghost size={14} className="shrink-0 text-fuchsia-300" />
                <div className="text-[11px] leading-snug text-slate-200">Sin el gemelo el chip estaría a <span className="cifra text-fuchsia-300">{f1(m.Tg)} °C</span>
                  {m.Tg >= 94 ? ', en el freno del firmware' : ''} (estimado, {f1(m.Tg - m.T)} °C más)</div>
              </div>
            )}
            {m.fantasma?.evitado_s > 0 && (
              <div className="mt-1.5 font-mono text-[10px] text-fuchsia-300/80">freno evitado {f0(m.fantasma.evitado_s)} s desde las {new Date(m.fantasma.desde * 1000).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}</div>
            )}
            {ultima && (
              <button className="mt-2 w-full text-left text-[11px] text-slate-400 hover:text-slate-200" onClick={() => setCajon('acciones', true)}>
                Última acción {ultima.actuador === 'ventilador' ? 'del ventilador virtual' : `límite ${ultima.anterior ?? '--'} a ${ultima.nuevo} %`}
                <span className="text-tenue"> · {ultima.ts ? new Date(ultima.ts).toLocaleTimeString('es-ES') : ''}</span> <span className="text-cian">▸ por qué</span>
              </button>
            )}
          </Tarjeta>
          <Tarjeta titulo="Curva del ventilador (EC de Lenovo)" icono={Fan} activo={enFoco('PC1.FAN1', 'PC1.FAN2', 'PC1.HSK')}>
            <CurvaVentilador modelo={modelo} T={m.T} rpm={m.rpm} virtual={sim ? m.ventiladorVirtual : null} />
            <div className="mt-1 text-[10px] text-tenue">Curva estimada con los ensayos. El ventilador real no se puede mover, el gemelo actúa sobre el límite del procesador.</div>
          </Tarjeta>
          <Tarjeta titulo={`Alertas activas (${alertas.length})`} icono={AlertTriangle} activo={alertas.some((a) => a.nivel === 'alarma')}>
            {alertas.length === 0 ? <p className="text-xs text-tenue">Sin alertas.</p> : alertas.map((a, i) => (
              <div key={i} className="mb-1.5 rounded-lg border px-2 py-1.5 text-[11px]" style={{ borderColor: a.nivel === 'alarma' ? '#ff2a2a80' : '#ff8a3d60' }}>
                <div className="font-mono text-[10px] font-bold" style={{ color: a.nivel === 'alarma' ? '#ff2a2a' : '#ff8a3d' }}>{a.codigo}</div>{a.texto}
              </div>
            ))}
          </Tarjeta>
        </aside>
      </div>

      {aviso && <div className="vidrio pointer-events-none absolute left-1/2 top-[76px] z-30 -translate-x-1/2 px-4 py-2 font-mono text-xs text-cian">{aviso}</div>}
      {/* cajón lateral */}
      {cajon && (
        <div className="vidrio pointer-events-auto absolute bottom-3 right-3 top-[76px] z-20 flex w-[400px] flex-col border-cian/30 bg-black/85 p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 font-mono text-sm font-bold tracking-widest text-cian">{(() => { const I = cajones[cajon][1]; return <I size={16} /> })()} {cajones[cajon][0].toUpperCase()}</div>
            <button className="boton" onClick={() => setCajon(null)}><X size={14} /></button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            {cajon === 'acciones' && <Acciones key={porQueAbierto} eventos={estado?.eventos || []} abiertoInicial={porQueAbierto} />}
            {cajon === 'escenarios' && <Escenarios escenario={estado?.escenario} futuro={futuro} setFuturo={setFuturo} verEnGrafica={verEsc} setVerEnGrafica={setVerEsc} />}
            {cajon === 'repeticion' && <Repeticion cargarEpisodio={(a, b, n) => cargarEpisodio(a, b, n).then(() => setCajon(null))} />}
            {cajon === 'sistema' && <Sistema estado={estado} m={m} />}
          </div>
        </div>
      )}
      <div className="pointer-events-none absolute bottom-[214px] left-1/2 -translate-x-1/2 font-mono text-[10px] text-tenue">
        <Box size={10} className="mr-1 inline" />arrastra para girar · rueda para acercar · pasa el ratón por las piezas <ChevronRight size={10} className="inline" />
      </div>
    </div>
  )
}

const Leyenda = ({ color, t, discontinua, tenue, banda }) => (
  <span className="flex items-center gap-1.5 text-[10px] text-slate-400">
    {banda ? <span className="inline-block h-2 w-4 rounded-sm" style={{ background: color, opacity: 0.3 }} />
      : <span className="inline-block h-0 w-4" style={{ borderTop: `2px ${discontinua ? 'dashed' : 'solid'} ${color}`, opacity: tenue ? 0.6 : 1 }} />}{t}
  </span>
)

function SimControles() {
  const [abierto, setAbierto] = useState(false)
  const [c, setC] = useState({ Ta: 37, carga: 0, degradacion: 1.0 })
  const [fan, setFan] = useState(null)
  const enviar = (n) => { setC(n); api('sim/config', n).catch(() => {}) }
  if (!abierto) return (
    <button className="vidrio pointer-events-auto flex items-center gap-2 border-amber-400/40 px-3 py-1.5 font-mono text-[11px] text-amber-300" onClick={() => setAbierto(true)}>
      <FlaskConical size={13} /> Controles del activo virtual <ChevronRight size={13} />
    </button>
  )
  return (
    <div className="vidrio pointer-events-auto w-[400px] border-amber-400/30 p-3">
      <div className="etiqueta mb-2 flex items-center justify-between text-amber-300">Activo virtual (gd-simulador)
        <button onClick={() => setAbierto(false)} className="text-slate-400 hover:text-white"><X size={13} /></button></div>
      {[['Ta', 'Ambiente', 20, 50, 1, '°C'], ['carga', 'Carga', 0, 100, 5, '%'], ['degradacion', 'Degradación', 0.8, 2, 0.1, 'x']].map(([k, t, a, b, s, u]) => (
        <label key={k} className="mb-1 flex items-center gap-2 text-xs"><span className="w-24 text-slate-400">{t}</span>
          <input type="range" min={a} max={b} step={s} value={c[k]} onChange={(e) => enviar({ ...c, [k]: +e.target.value })} className="flex-1" />
          <span className="cifra w-14 text-right">{c[k]} {u}</span></label>
      ))}
      <label className="flex items-center gap-2 text-xs"><span className="w-24 text-slate-400">Ventilador</span>
        <input type="range" min="0" max="100" step="5" value={fan ?? 0} onChange={(e) => { setFan(+e.target.value); api('sim/ventilador', { v: +e.target.value }).catch(() => {}) }} className="flex-1" />
        <button className="boton px-2 py-0.5" onClick={() => { setFan(null); api('sim/ventilador', { v: null }).catch(() => {}) }}>curva</button></label>
    </div>
  )
}
