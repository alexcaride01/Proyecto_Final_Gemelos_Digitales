import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js'
import PCModelViewer from './PCModelViewer'
import DashboardUI from './DashboardUI'
import { api, useGemelo, useMagnitudes } from './useGemelo'

// Nombre corto de cada señal en un episodio del historian (servidor, /api/episodio) y su tag en el estado en vivo.
const TAGS_EPISODIO = {
  T: 'PC1.CPU.temperature', T30: 'GD.PC1.temperature.forecast30', T60: 'GD.PC1.temperature.forecast60', P: 'PC1.CPU.power',
  f: 'PC1.CPU.clock.pcore', rpm: 'PC1.FAN1.rpm', lim: 'PC1.CPU.powerlimit.command.feedback', carga: 'PC1.CPU.load',
  igpu: 'PC1.GPU.load', ssd: 'PC1.SSD1.temperature', ram: 'PC1.RAM2.temperature', Tg: 'GD.PC1.temperature.sin_gemelo',
  mae: 'GD.PC1.model.mae30', nuc: 'PC1.CPU.cores.temperature', modo: 'GD.PC1.control.modo', turbo: 'GD.PC1.model.turbo',
  tobj: 'GD.PC1.temperature.timetotarget',
}

export default function App() {
  const { estado, serie, conectado, modelo } = useGemelo()
  const [previa, setPrevia] = useState({ activa: false, T: 70, carga: 60, rpm: 3200 })
  const [vista, setVista] = useState('general|0')
  const [enfoque, setEnfoque] = useState(null)       // encuadre de la última pieza pulsada en la escena
  const [pieza, setPieza] = useState(null)           // pieza cuya ficha de la maqueta se muestra
  const [futuro, setFuturo] = useState(null)         // instante de un escenario que se está recorriendo en 3D
  const [rep, setRep] = useState(null)               // repetición de un episodio del historian
  const [foco, setFoco] = useState(null)
  const [cubierta, setCubierta] = useState(true)
  const [aire, setAire] = useState(true)
  // modo ligero de la escena 3D (menos consumo de la gráfica integrada), recordado en este navegador
  const [ligero, setLigeroBase] = useState(() => { try { return localStorage.getItem('gemelo.ligero') === '1' } catch { return false } })
  const setLigero = useCallback((v) => { setLigeroBase(v); try { localStorage.setItem('gemelo.ligero', v ? '1' : '0') } catch { /* sin almacenamiento */ } }, [])
  const escena = useRef()

  // ---------------------------------------------------------------- repetición
  const cargarEpisodio = useCallback(async (desde, hasta, nombre) => {
    const q = `episodio?desde=${encodeURIComponent(desde)}&hasta=${encodeURIComponent(hasta)}`
    const d = await api(q)
    if (!d.puntos?.length) throw new Error('no hay datos en ese tramo')
    setFuturo(null)
    setRep({ nombre, puntos: d.puntos, eventos: d.eventos || [], i: 0, play: true, vel: 10 })
  }, [])
  useEffect(() => {
    if (!rep?.play) return
    const id = setInterval(() => setRep((r) => {
      if (!r) return r
      const i = Math.min(r.puntos.length - 1, r.i + r.vel / 4)
      return { ...r, i, play: i < r.puntos.length - 1 }
    }), 250)
    return () => clearInterval(id)
  }, [rep?.play, rep?.vel])
  const iRep = rep ? Math.floor(rep.i) : 0
  // con repetición, cada punto del episodio se convierte en el mismo estado que llega en vivo, y el resto no cambia
  const estadoVista = useMemo(() => {
    if (!rep) return estado
    const p = rep.puntos[iRep]
    const v = {}
    for (const [k, tag] of Object.entries(TAGS_EPISODIO)) if (p[k] !== undefined) v[tag] = p[k]
    const ms = p.t * 1000
    return { ...(estado || {}), v, src: 'real', datos_s: 0, punto: p, alertas: [], repeticion: true, fantasma: null,
      eventos: rep.eventos.filter((e) => Date.parse(e.ts) <= ms).reverse() }
  }, [rep, iRep, estado])
  const serieVista = useMemo(() => (rep ? rep.puntos.slice(Math.max(0, iRep - 600), iRep + 1) : serie), [rep, iRep, serie])
  const m = useMagnitudes(estadoVista, modelo, previa, rep ? null : futuro)

  // Al pulsar una pieza la cámara se centra en ella y se abre su ficha. El chasis (y la placa, que queda encima) no
  // mueve la cámara, así un clic que cae entre piezas no saca de la vista actual. Para volver está la vista general.
  const seleccionar = useCallback((id, encuadre) => {
    if (id === 'PC1.CHA' || !encuadre) return
    setEnfoque({ ...encuadre, id })
    setVista(`pieza|${Date.now()}`)
    setPieza(id)
  }, [])

  // Exporta la maqueta 3D en glTF binario. Cada nodo lleva en extras el identificador de la maqueta y sus tags.
  // El servidor lo guarda en docs/maqueta/maqueta_PC1.glb, dentro del proyecto.
  const exportar = useCallback(() => new Promise((ok, mal) => {
    if (!escena.current) return mal(new Error('la escena aún no está lista'))
    new GLTFExporter().parse(escena.current, (glb) => {
      fetch('./api/maqueta3d', { method: 'POST', body: glb }).then((r) => r.json()).then(ok).catch(mal)
    }, mal, { binary: true, onlyVisible: true })
  }), [])

  // Guarda la escena 3D tal como se ve (sin los paneles) en docs/figuras, para la memoria y la presentación.
  const capturar = useCallback(() => new Promise((ok, mal) => {
    const lienzo = document.querySelector('canvas')
    if (!lienzo) return mal(new Error('no hay escena'))
    const clave = vista.split('|')[0]
    const nombre = clave === 'pieza' && enfoque ? enfoque.id : clave
    lienzo.toBlob((b) => fetch(`./api/captura?vista=${encodeURIComponent(nombre)}`, { method: 'POST', body: b })
      .then((r) => r.json()).then(ok).catch(mal), 'image/png')
  }), [vista, enfoque])

  return (
    <div className={`relative h-full w-full ${ligero ? 'ligero' : ''}`}>
      <div className="absolute inset-0">
        <PCModelViewer ref={escena} m={m} vista={vista} enfoque={enfoque} foco={foco} setFoco={setFoco}
          onSeleccion={seleccionar}
          mostrarCubierta={cubierta} mostrarAire={aire} ligero={ligero} />
      </div>
      <DashboardUI estado={estadoVista} serie={serieVista} conectado={conectado} modelo={modelo} m={m} vista={vista} setVista={setVista}
        foco={foco} previa={previa} setPrevia={setPrevia} cubierta={cubierta} setCubierta={setCubierta} aire={aire} setAire={setAire}
        exportar={exportar} capturar={capturar} pieza={pieza} setPieza={setPieza} futuro={futuro} setFuturo={setFuturo}
        rep={rep} setRep={setRep} cargarEpisodio={cargarEpisodio} ligero={ligero} setLigero={setLigero} />
    </div>
  )
}
