import { useEffect, useMemo, useRef, useState } from 'react'

// Conexión con el servidor del gemelo (src/dashboard/servidor.py). El estado llega por WebSocket dos veces por segundo.
export const api = (ruta, cuerpo) =>
  fetch(`./api/${ruta}`, cuerpo === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo),
  }).then(async (r) => {
    const d = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(d.detail || `error ${r.status}`)
    return d
  })

const MAX_PUNTOS = 600

export function useGemelo() {
  const [estado, setEstado] = useState(null)
  const [serie, setSerie] = useState([])
  const [conectado, setConectado] = useState(false)
  const [modelo, setModelo] = useState(null)
  const ultimoT = useRef(0)

  useEffect(() => {
    api('modelo').then(setModelo).catch(() => {})
    api('historia').then((h) => {
      setSerie(h.slice(-MAX_PUNTOS))
      ultimoT.current = h.length ? h[h.length - 1].t : 0
    }).catch(() => {})
    let ws, vivo = true, reintento
    const conectar = () => {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${location.host}/ws`)
      ws.onopen = () => setConectado(true)
      ws.onclose = () => { setConectado(false); if (vivo) reintento = setTimeout(conectar, 1500) }
      ws.onmessage = (m) => {
        const d = JSON.parse(m.data)
        setEstado(d)
        const p = d.punto
        if (p && p.t !== ultimoT.current) {
          ultimoT.current = p.t
          setSerie((s) => (s.length >= MAX_PUNTOS ? [...s.slice(1 - MAX_PUNTOS), p] : [...s, p]))
        }
      }
    }
    conectar()
    return () => { vivo = false; clearTimeout(reintento); ws && ws.close() }
  }, [])
  return { estado, serie, conectado, modelo }
}

// Magnitudes que usa la interfaz. Con vista previa los deslizadores sustituyen a los valores medidos (solo en pantalla).
// Con futuro (recorrer un escenario) la temperatura es la prevista por el escenario en el instante elegido.
export function useMagnitudes(estado, modelo, previa, futuro) {
  return useMemo(() => {
    const v = estado?.v || {}
    const num = (x) => (typeof x === 'number' && isFinite(x) ? x : null)
    let T = num(v['PC1.CPU.temperature'])
    let carga = num(v['PC1.CPU.load'])
    let rpm = num(v['PC1.FAN1.rpm'])
    let T30 = num(v['GD.PC1.temperature.forecast30'])
    const nuc = v['PC1.CPU.cores.temperature']
    let nucleos = Array.isArray(nuc) && nuc.length === 10 ? nuc.map(num) : null
    if (previa?.activa) {
      T = previa.T; carga = previa.carga; rpm = previa.rpm
      T30 = previa.T + (previa.carga > 70 ? 4 : -1)
      nucleos = null
    } else if (futuro) {
      T = futuro.T; T30 = futuro.T30 ?? futuro.T
      nucleos = null
    }
    const ctl = estado?.config?.control || {}
    const T_obj = num(ctl.T_obj) ?? 90
    const margen = num(ctl.margen) ?? 2
    const umbral = T_obj - margen
    const T_freno = modelo?.T_freno ?? 94
    const lim = num(v['PC1.CPU.powerlimit.command.feedback']) ?? 100
    const f = num(v['PC1.CPU.clock.pcore'])
    const fMax = lim < 100 ? (modelo?.f_base ?? 2400) * lim / 100 : (modelo?.f_turbo ?? 3220)
    const frenoFirmware = T !== null && T >= T_freno - 0.5 && f !== null && f < 2600 && lim >= 100
    const inminente = (T30 !== null && T30 >= umbral) || v['GD.PC1.temperature.throttling'] === 1
    let estadoGeneral = 'OPTIMO'
    if (frenoFirmware || (T !== null && T >= T_freno)) estadoGeneral = 'THROTTLING'
    else if (inminente) estadoGeneral = 'INMINENTE'
    else if (lim < 100) estadoGeneral = 'LIMITANDO'
    else if ((carga ?? 0) >= 60 || (T ?? 0) >= 75) estadoGeneral = 'CARGA_ALTA'
    return {
      T, T30, T60: num(v['GD.PC1.temperature.forecast60']), carga, rpm, f, fMax, lim,
      P: previa?.activa ? 5 + (previa.carga / 100) * 37 : num(v['PC1.CPU.power']),
      igpu: num(v['PC1.GPU.load']), ssd: num(v['PC1.SSD1.temperature']), ram: num(v['PC1.RAM2.temperature']),
      bat: num(v['PC1.BAT.power']), ac: v['PC1.POWER.source'], modoEnergia: v['PC1.POWER.mode'],
      tObjetivo: num(v['GD.PC1.temperature.timetotarget']), turbo: v['GD.PC1.model.turbo'], ta: num(v['GD.PC1.model.ta']),
      modeloEstado: v['GD.PC1.model.estado'], mae: num(v['GD.PC1.model.mae30']), version: v['GD.PC1.model.version'],
      controlEstado: v['GD.PC1.control.estado'], modo: v['GD.PC1.control.modo'] || ctl.modo,
      recomendacion: num(v['GD.PC1.control.recomendacion']), ventiladorVirtual: num(v['SIM.PC1.FAN1.command']),
      T_obj, umbral, T_freno, frenoFirmware, inminente, estadoGeneral,
      holgura: T !== null ? T_freno - T : null, holgura30: T30 !== null ? T_freno - T30 : null,
      src: estado?.src || 'real', sinDatos: !estado || (estado.datos_s ?? 99) > 5,
      Tg: previa?.activa || futuro ? null : num(v['GD.PC1.temperature.sin_gemelo']), nucleos,
      fantasma: estado?.fantasma || null, futuro: futuro || null, repeticion: !!estado?.repeticion,
    }
  }, [estado, modelo, previa, futuro])
}

// Escala térmica del encargo, de azul frío a rojo crítico, con interpolación suave.
const PARADAS = [[40, [0, 240, 255]], [65, [52, 211, 153]], [78, [250, 204, 21]], [88, [255, 138, 61]], [94, [255, 42, 42]]]
export function colorTermico(T) {
  if (T === null || T === undefined) return '#475569'
  if (T <= PARADAS[0][0]) return rgb(PARADAS[0][1])
  for (let i = 1; i < PARADAS.length; i++) {
    if (T <= PARADAS[i][0]) {
      const [t0, c0] = PARADAS[i - 1], [t1, c1] = PARADAS[i]
      const a = (T - t0) / (t1 - t0)
      return rgb(c0.map((x, k) => x + (c1[k] - x) * a))
    }
  }
  return rgb(PARADAS[PARADAS.length - 1][1])
}
const rgb = (c) => `rgb(${c.map((x) => Math.round(x)).join(',')})`
