import { forwardRef, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, Environment, Html, Lightformer, OrbitControls, RoundedBox, useGLTF } from '@react-three/drei'
import { Bloom, EffectComposer, Vignette } from '@react-three/postprocessing'
import * as THREE from 'three'
import { colorTermico } from './useGemelo'

// Maqueta 3D del portátil PC1 (Lenovo IdeaPad Slim 3 15IRH10) vista por dentro, en centímetros.
// Cada pieza lleva en userData el identificador de la maqueta digital (docs/maqueta/maqueta_PC1.json) y sus tags,
// de modo que el glTF exportado queda enlazado con el gemelo. Si existe public/modelo_pc1.glb se carga encima.

export const VISTAS = {
  general: { pos: [0, 31, 33], obj: [0, -1, 1.5], nombre: 'Vista general' },
  cpu: { pos: [-1, 13.5, 5.5], obj: [-2.5, 0.3, -6.4], nombre: 'Procesador' },
  aire: { pos: [0, 9, -27], obj: [0, 0, -8], nombre: 'Flujo de aire' },
  memoria: { pos: [10, 9, 7], obj: [8, 0.2, -1.5], nombre: 'Memoria y SSD' },
  planta: { pos: [0, 38, 0.01], obj: [0, 0, 0], nombre: 'Planta' },
}

// Encuadre de una pieza pulsada, centrado en su caja real y a una distancia según su tamaño, mirando desde delante y
// desde arriba como la vista del procesador. Así cualquier pieza se enfoca sin tener que darle una vista fija.
// Las piezas repartidas por todo el portátil (los tubos y las aletas del disipador van de un ventilador a otro) se
// enfocan en el punto pulsado, no en su centro, que caería en medio, junto al procesador.
const DIRECCION = new THREE.Vector3(0.083, 0.74, 0.667).normalize()
const REPARTIDAS = new Set(['PC1.HSK'])
export function encuadrar(objeto, punto) {
  const caja = new THREE.Box3().setFromObject(objeto)
  if (caja.isEmpty()) return null
  const tam = caja.getSize(new THREE.Vector3())
  const repartida = REPARTIDAS.has(objeto.name) && punto
  const centro = repartida ? punto.clone() : caja.getCenter(new THREE.Vector3())
  const d = repartida ? 18 : THREE.MathUtils.clamp(Math.max(tam.x, tam.z) * 2.6, 16, 42)
  return { obj: centro.toArray(), pos: centro.clone().addScaledVector(DIRECCION, d).toArray() }
}

// Zona de clic invisible que cubre una pieza hecha de trozos sueltos, para que pulsar entre ellos también cuente.
// El raycaster de three.js no mira la visibilidad y el exportador glTF (onlyVisible) la deja fuera.
function ZonaClic({ args, position = [0, 0.25, 0] }) {
  return <mesh position={position} visible={false}><boxGeometry args={args} /><meshBasicMaterial /></mesh>
}
const FAN = { 'PC1.FAN1': [-12.4, -7.1], 'PC1.FAN2': [12.4, -7.1] }
const CPU = [-2, -6.2]

// ---------------------------------------------------------------- material térmico con transición suave
function MaterialTermico({ T, base = '#b87333', metal = 0.85, rugosidad = 0.28, fuerza = 1 }) {
  const ref = useRef()
  const objetivo = useMemo(() => new THREE.Color(), [])
  useFrame((_, dt) => {
    if (!ref.current) return
    objetivo.set(colorTermico(T))
    ref.current.emissive.lerp(objetivo, Math.min(1, dt * 3))
    const calor = T === null ? 0 : THREE.MathUtils.clamp((T - 45) / 50, 0, 1)
    const meta = (0.12 + calor * calor * 1.9) * fuerza
    ref.current.emissiveIntensity += (meta - ref.current.emissiveIntensity) * Math.min(1, dt * 3)
  })
  return <meshStandardMaterial ref={ref} color={base} metalness={metal} roughness={rugosidad} emissive="#00f0ff" emissiveIntensity={0.2} toneMapped={false} />
}

function Pieza({ id, tags = [], foco, setFoco, onSeleccion, etiqueta, children, ...props }) {
  const activo = foco === id
  return (
    <group {...props} userData={{ id, tags }} name={id}
      onPointerOver={(e) => { e.stopPropagation(); setFoco(id); document.body.style.cursor = 'pointer' }}
      onPointerOut={() => { setFoco(null); document.body.style.cursor = 'auto' }}
      onClick={(e) => { e.stopPropagation(); onSeleccion?.(id, encuadrar(e.eventObject, e.point)) }}>
      {children}
      {activo && etiqueta && (
        <Html position={[0, 1.6, 0]} center distanceFactor={18} zIndexRange={[20, 0]}>
          <div className="pointer-events-none whitespace-nowrap rounded-lg border border-cian/50 bg-black/85 px-3 py-2 font-mono text-[11px] text-slate-100 shadow-[0_0_18px_rgba(0,240,255,0.35)]">
            <div className="mb-0.5 text-[9px] uppercase tracking-[0.2em] text-cian">{id}</div>
            {etiqueta}
          </div>
        </Html>
      )}
    </group>
  )
}

// ---------------------------------------------------------------- núcleos del procesador
// El die (2,1 x 1,5 cm en la escena) se divide en 6 celdas de P-cores (2 filas de 3) y un bloque de 4 E-cores (2 x 2),
// cada una con su temperatura (PC1.CPU.cores.temperature, en el orden P1..P6, E1..E4).
const NOMBRES_NUCLEO = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'E1', 'E2', 'E3', 'E4']
const CELDAS = [
  ...[0, 1].flatMap((fila) => [0, 1, 2].map((col) => [-1.27 + col * 0.46, fila === 0 ? -0.37 : 0.37, 0.43, 0.7])),
  ...[0, 1].flatMap((fila) => [0, 1].map((col) => [0.1 + col * 0.32, fila === 0 ? -0.37 : 0.37, 0.29, 0.7])),
]
function nucleoMax(n) {
  let i = -1
  n.forEach((x, k) => { if (typeof x === 'number' && (i < 0 || x > n[i])) i = k })
  return i < 0 ? '--' : `${NOMBRES_NUCLEO[i]} ${Math.round(n[i])} °C`
}
function Nucleos({ nucleos }) {
  return (
    <group position={[0, 0.32, 0]}>
      <mesh position={[-0.45, -0.01, 0]}><boxGeometry args={[2.14, 0.1, 1.54]} /><meshStandardMaterial color="#0b0d12" roughness={0.4} /></mesh>
      {CELDAS.map(([x, z, w, d], i) => (
        <mesh key={i} position={[x, 0.01, z]} castShadow>
          <boxGeometry args={[w, 0.12, d]} />
          <MaterialTermico T={nucleos[i]} base="#2a2f3a" metal={0.4} rugosidad={0.2} fuerza={1.4} />
        </mesh>
      ))}
    </group>
  )
}

// ---------------------------------------------------------------- ventilador centrífugo
function Ventilador({ id, rpm, T, ...p }) {
  const rotor = useRef()
  useFrame((_, dt) => { if (rotor.current) rotor.current.rotation.y -= ((rpm || 0) / 60) * 2 * Math.PI * 0.07 * dt })
  const palas = useMemo(() => Array.from({ length: 13 }, (_, i) => (i / 13) * Math.PI * 2), [])
  return (
    <Pieza id={id} tags={id === 'PC1.FAN1' ? ['PC1.FAN1.rpm', 'SIM.PC1.FAN1.command'] : []} {...p}
      etiqueta={<span>{rpm ? `${Math.round(rpm)} RPM` : 'sin lectura'}{id === 'PC1.FAN2' ? ' (gemelo del 1)' : ''}</span>}>
      <mesh castShadow receiveShadow>
        <cylinderGeometry args={[3.15, 3.15, 0.95, 56, 1, true]} />
        <meshStandardMaterial color="#1c2230" metalness={0.4} roughness={0.5} side={THREE.DoubleSide} />
      </mesh>
      <mesh position={[0, -0.46, 0]} receiveShadow>
        <cylinderGeometry args={[3.15, 3.15, 0.04, 56]} />
        <meshStandardMaterial color="#111722" metalness={0.5} roughness={0.6} />
      </mesh>
      <group ref={rotor}>
        <mesh castShadow>
          <cylinderGeometry args={[0.95, 0.95, 0.7, 32]} />
          <meshStandardMaterial color="#0f141d" metalness={0.6} roughness={0.35} />
        </mesh>
        <mesh position={[0, 0.36, 0]}>
          <torusGeometry args={[0.62, 0.05, 8, 48]} />
          <meshStandardMaterial color="#00f0ff" emissive="#00f0ff" emissiveIntensity={2} toneMapped={false} />
        </mesh>
        {palas.map((a, i) => (
          <group key={i} rotation={[0, a, 0]}>
            <mesh position={[0, 0, 1.95]} rotation={[0, 0.5, 0]} castShadow>
              <boxGeometry args={[0.07, 0.62, 1.7]} />
              <meshStandardMaterial color="#232c3b" metalness={0.35} roughness={0.4} />
            </mesh>
          </group>
        ))}
      </group>
    </Pieza>
  )
}

// ---------------------------------------------------------------- bloque de aletas del disipador
function Aletas({ T, ...p }) {
  const n = 26
  return (
    <group {...p}>
      {Array.from({ length: n }, (_, i) => (
        <mesh key={i} position={[(i - (n - 1) / 2) * 0.24, 0, 0]} castShadow>
          <boxGeometry args={[0.05, 0.9, 1.5]} />
          <MaterialTermico T={T} base="#9aa3ad" metal={0.9} rugosidad={0.22} fuerza={0.55} />
        </mesh>
      ))}
      <mesh position={[0, 0.47, 0]}><boxGeometry args={[n * 0.24, 0.04, 1.55]} /><meshStandardMaterial color="#6b7280" metalness={0.9} roughness={0.3} /></mesh>
    </group>
  )
}

function Heatpipe({ puntos, T }) {
  const geo = useMemo(() => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(puntos.map((q) => new THREE.Vector3(...q))), 64, 0.15, 12, false), [puntos])
  return <mesh geometry={geo} castShadow><MaterialTermico T={T} base="#b87333" metal={0.95} rugosidad={0.18} fuerza={0.32} /></mesh>
}

// ---------------------------------------------------------------- flujo de aire con partículas
function FlujoAire({ rpm, T, visible }) {
  const N = 110
  const malla = useRef()
  const datos = useMemo(() => Array.from({ length: N }, (_, i) => {
    const lado = i % 2 ? 'PC1.FAN2' : 'PC1.FAN1'
    const [fx, fz] = FAN[lado]
    const desv = (Math.random() - 0.5) * 3.6
    const curva = new THREE.CatmullRomCurve3([
      new THREE.Vector3(fx + desv * 0.5, -3.2, fz + 1.5 + Math.random()),
      new THREE.Vector3(fx + desv * 0.4, -0.4, fz + 0.4),
      new THREE.Vector3(fx + desv * 0.6, 0.5, fz - 1.2),
      new THREE.Vector3(fx + desv, 0.65, -10.6),
      new THREE.Vector3(fx + desv * 1.3, 0.9 + Math.random() * 0.5, -15.5),
    ])
    return { curva, s: Math.random(), v: 0.75 + Math.random() * 0.5 }
  }), [])
  const tmp = useMemo(() => new THREE.Object3D(), [])
  const frio = useMemo(() => new THREE.Color('#00f0ff'), [])
  const col = useMemo(() => new THREE.Color(), [])
  useFrame((_, dt) => {
    if (!malla.current) return
    const vel = 0.06 + ((rpm || 2000) / 4000) * 0.22
    const caliente = new THREE.Color(colorTermico(T !== null ? Math.max(70, T) : 70))
    datos.forEach((d, i) => {
      d.s = (d.s + dt * vel * d.v) % 1
      const p = d.curva.getPointAt(d.s)
      tmp.position.copy(p)
      const esc = (0.45 + Math.sin(d.s * Math.PI) * 0.55) * (1 - THREE.MathUtils.smoothstep(d.s, 0.85, 1))
      tmp.scale.setScalar(esc)
      tmp.updateMatrix()
      malla.current.setMatrixAt(i, tmp.matrix)
      col.copy(frio).lerp(caliente, THREE.MathUtils.smoothstep(d.s, 0.45, 0.8)).multiplyScalar(1.6)
      malla.current.setColorAt(i, col)
    })
    malla.current.instanceMatrix.needsUpdate = true
    if (malla.current.instanceColor) malla.current.instanceColor.needsUpdate = true
  })
  return (
    <instancedMesh ref={malla} args={[null, null, N]} visible={visible}>
      <sphereGeometry args={[0.09, 8, 8]} />
      <meshBasicMaterial toneMapped={false} transparent opacity={0.85} />
    </instancedMesh>
  )
}

// ---------------------------------------------------------------- halo de la predicción a 30 s
function HaloPrediccion({ T30, inminente }) {
  const ref = useRef()
  useFrame(({ clock }) => {
    if (!ref.current) return
    ref.current.material.color.set(colorTermico(T30))
    const pulso = inminente ? 0.55 + 0.45 * Math.sin(clock.elapsedTime * 7) : 0.5
    ref.current.material.opacity = pulso
    ref.current.rotation.z = clock.elapsedTime * 0.4
  })
  return (
    <mesh ref={ref} position={[CPU[0], 1.25, CPU[1]]} rotation={[-Math.PI / 2, 0, 0]}>
      <torusGeometry args={[2.6, 0.035, 8, 96]} />
      <meshBasicMaterial transparent toneMapped={false} color="#00f0ff" />
    </mesh>
  )
}

// ---------------------------------------------------------------- portátil completo
function Portatil({ m, foco, setFoco, onSeleccion, mostrarCubierta, mostrarAire }) {
  const T = m.T, Th = m.T !== null ? (m.ta ?? 36) + (m.T - (m.ta ?? 36)) * 0.62 : null
  const Tvrm = m.P !== null ? 40 + m.P * 1.05 : null
  const comun = { foco, setFoco, onSeleccion }
  const v = (x, d = 0) => (x === null || x === undefined ? '--' : x.toFixed(d))
  return (
    <group>
      {/* chasis inferior de aluminio */}
      <Pieza id="PC1.CHA" {...comun}>
        <RoundedBox args={[36, 1.1, 24]} radius={0.55} smoothness={4} position={[0, -0.62, 0]} receiveShadow castShadow>
          <meshStandardMaterial color="#1a1a1c" metalness={0.75} roughness={0.32} />
        </RoundedBox>
        <mesh position={[0, -0.04, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <planeGeometry args={[34.6, 22.6]} />
          <meshStandardMaterial color="#202022" metalness={0.55} roughness={0.55} />
        </mesh>
        <mesh position={[0, 0.55, -12.3]} rotation={[0, 0, Math.PI / 2]} castShadow>
          <cylinderGeometry args={[0.55, 0.55, 30, 24]} />
          <meshStandardMaterial color="#121214" metalness={0.8} roughness={0.3} />
        </mesh>
        {[-12.4, 12.4].map((x) => Array.from({ length: 11 }, (_, i) => (
          <mesh key={`${x}${i}`} position={[x + (i - 5) * 0.55, 0.15, -11.95]}>
            <boxGeometry args={[0.28, 0.5, 0.15]} />
            <meshStandardMaterial color="#000000" />
          </mesh>
        )))}
      </Pieza>

      {/* placa base */}
      <mesh position={[0, 0.06, -6.3]} receiveShadow castShadow>
        <boxGeometry args={[27, 0.12, 9.6]} />
        <meshStandardMaterial color="#0b2b22" metalness={0.25} roughness={0.55} />
      </mesh>
      {Array.from({ length: 40 }, (_, i) => (
        <mesh key={i} position={[-12.5 + (i % 10) * 2.7 + (i % 3) * 0.3, 0.13, -10.4 + Math.floor(i / 10) * 2.6]}>
          <cylinderGeometry args={[0.12, 0.12, 0.18, 10]} />
          <meshStandardMaterial color={i % 4 ? '#8a94a3' : '#c9a227'} metalness={0.8} roughness={0.3} />
        </mesh>
      ))}

      {/* procesador con iGPU y chipset en el mismo encapsulado */}
      <Pieza id="PC1.CPU" tags={['PC1.CPU.temperature', 'PC1.CPU.power', 'PC1.CPU.clock.pcore', 'PC1.GPU.load']} position={[CPU[0], 0, CPU[1]]} {...comun}
        etiqueta={<span>{v(T)} °C ahora, {v(m.T30)} °C a 30 s<br />{v(m.P, 1)} W · {v(m.f)} MHz · iGPU {v(m.igpu)} %
          {m.nucleos && <><br />núcleo más caliente {nucleoMax(m.nucleos)}</>}</span>}>
        <mesh position={[0, 0.2, 0]} castShadow><boxGeometry args={[4.6, 0.12, 3.6]} /><meshStandardMaterial color="#0f4a35" roughness={0.5} /></mesh>
        {m.nucleos ? <Nucleos nucleos={m.nucleos} /> : (
          <mesh position={[-0.45, 0.32, 0]} castShadow><boxGeometry args={[2.1, 0.12, 1.5]} /><MaterialTermico T={T} base="#2a2f3a" metal={0.4} rugosidad={0.2} fuerza={1.4} /></mesh>
        )}
        <mesh position={[1.25, 0.31, 0.2]}><boxGeometry args={[0.9, 0.1, 1.0]} /><MaterialTermico T={T !== null ? T - 6 : null} base="#2a2f3a" metal={0.4} rugosidad={0.25} fuerza={0.8} /></mesh>
        <mesh position={[0, 0.52, 0]} castShadow><boxGeometry args={[3.4, 0.22, 2.8]} /><meshStandardMaterial color="#c07a45" metalness={0.95} roughness={0.2} transparent opacity={0.55} /></mesh>
      </Pieza>
      <HaloPrediccion T30={m.T30} inminente={m.inminente} />

      {/* heatpipes y aletas */}
      <Pieza id="PC1.HSK" {...comun} etiqueta={<span>aletas ≈ {v(Th)} °C (estimado por MOD-001)</span>}>
        <Heatpipe T={T !== null ? T - 4 : null} puntos={[[CPU[0] + 0.5, 0.66, CPU[1]], [-6, 0.66, -6.6], [-10.6, 0.7, -9.8], [-12.4, 0.75, -10.75]]} />
        <Heatpipe T={T !== null ? T - 4 : null} puntos={[[CPU[0] - 0.4, 0.66, CPU[1] + 0.6], [3, 0.66, -5.4], [9.5, 0.7, -9.6], [12.4, 0.75, -10.75]]} />
        <Aletas T={Th} position={[-12.4, 0.5, -10.95]} />
        <Aletas T={Th} position={[12.4, 0.5, -10.95]} />
      </Pieza>

      {Object.keys(FAN).map((id) => (
        <Ventilador key={id} id={id} rpm={m.rpm} T={T} position={[FAN[id][0], 0.55, FAN[id][1]]} {...comun} />
      ))}

      {/* reguladores de tensión (temperatura estimada por la potencia, sin sensor) */}
      <Pieza id="PC1.VRM" position={[4.6, 0, -9.3]} {...comun} etiqueta={<span>≈ {v(Tvrm)} °C estimado ({v(m.P, 1)} W)</span>}>
        <ZonaClic args={[6.2, 0.5, 1.0]} position={[0, 0.38, 0]} />
        {Array.from({ length: 6 }, (_, i) => (
          <mesh key={i} position={[(i - 2.5) * 1.05, 0.38, 0]} castShadow>
            <boxGeometry args={[0.8, 0.5, 0.8]} />
            <MaterialTermico T={Tvrm} base="#3b4250" metal={0.7} rugosidad={0.35} fuerza={0.7} />
          </mesh>
        ))}
      </Pieza>

      {/* memoria */}
      <Pieza id="PC1.RAM1" position={[-8.2, 0, -3.4]} {...comun} etiqueta={<span>8 GB soldados, sin sensor</span>}>
        <ZonaClic args={[3.2, 0.2, 2.6]} position={[-0.8, 0.2, 0]} />
        {[[-1.6, -0.7], [0, -0.7], [-1.6, 0.7], [0, 0.7]].map(([x, z], i) => (
          <mesh key={i} position={[x, 0.2, z]} castShadow><boxGeometry args={[1.4, 0.12, 1.1]} /><meshStandardMaterial color="#111318" metalness={0.3} roughness={0.4} /></mesh>
        ))}
      </Pieza>
      <Pieza id="PC1.RAM2" tags={['PC1.RAM2.temperature']} position={[6.6, 0, -3.2]} {...comun} etiqueta={<span>SODIMM DDR5 · {v(m.ram, 1)} °C</span>}>
        <mesh position={[0, 0.3, 0]} castShadow><boxGeometry args={[6.8, 0.08, 3.0]} /><meshStandardMaterial color="#0d3b2a" roughness={0.5} /></mesh>
        {[-2.4, -0.8, 0.8, 2.4].map((x) => <mesh key={x} position={[x, 0.4, 0]} castShadow><boxGeometry args={[1.2, 0.1, 1.6]} /><meshStandardMaterial color="#0e1015" roughness={0.35} /></mesh>)}
        <mesh position={[0, 0.36, 1.45]}><boxGeometry args={[6.6, 0.03, 0.08]} /><MaterialTermico T={m.ram} base="#c9a227" metal={0.9} rugosidad={0.2} fuerza={0.9} /></mesh>
      </Pieza>

      {/* almacenamiento y comunicaciones */}
      <Pieza id="PC1.SSD1" tags={['PC1.SSD1.temperature']} position={[11, 0, 0.9]} {...comun} etiqueta={<span>NVMe 1 TB · {v(m.ssd)} °C</span>}>
        <mesh position={[0, 0.25, 0]} castShadow><boxGeometry args={[4.2, 0.08, 2.2]} /><meshStandardMaterial color="#0b0f14" roughness={0.4} /></mesh>
        <mesh position={[-0.8, 0.34, 0]}><boxGeometry args={[1.3, 0.1, 1.3]} /><MaterialTermico T={m.ssd !== null ? m.ssd + 10 : null} base="#1f2530" metal={0.5} rugosidad={0.3} fuerza={0.9} /></mesh>
        <mesh position={[1.0, 0.33, 0]}><boxGeometry args={[1.6, 0.08, 1.6]} /><meshStandardMaterial color="#1b1f27" roughness={0.35} /></mesh>
      </Pieza>
      <Pieza id="PC1.SSD2" position={[11, 0, 4.0]} {...comun} etiqueta={<span>segunda ranura M.2 libre</span>}>
        <ZonaClic args={[4.2, 0.1, 2.2]} position={[0, 0.2, 0]} />
        <mesh position={[-2.0, 0.2, 0]}><boxGeometry args={[0.4, 0.3, 1.8]} /><meshStandardMaterial color="#1a1f29" /></mesh>
      </Pieza>
      <Pieza id="PC1.WLAN" position={[15.2, 0, -4.2]} {...comun} etiqueta={<span>Wi-Fi 6 Realtek, sin sensor</span>}>
        <mesh position={[0, 0.24, 0]} castShadow><boxGeometry args={[2.2, 0.08, 3.0]} /><meshStandardMaterial color="#0d2e3b" roughness={0.5} /></mesh>
        <mesh position={[0, 0.32, -0.4]}><boxGeometry args={[1.2, 0.1, 1.2]} /><meshStandardMaterial color="#9aa3ad" metalness={0.9} roughness={0.25} /></mesh>
      </Pieza>

      {/* batería */}
      <Pieza id="PC1.BAT" tags={['PC1.BAT.voltage', 'PC1.BAT.current', 'PC1.BAT.power']} position={[0, 0, 6.3]} {...comun}
        etiqueta={<span>50 Wh · {m.bat === null ? '--' : `${m.bat > 0 ? 'descarga' : 'carga'} ${Math.abs(m.bat).toFixed(1)} W`}</span>}>
        <RoundedBox args={[27, 0.8, 8.4]} radius={0.25} smoothness={3} position={[0, 0.42, 0]} castShadow receiveShadow>
          <meshStandardMaterial color="#1c1d21" metalness={0.35} roughness={0.55} />
        </RoundedBox>
        {[-9, -3, 3, 9].map((x) => <mesh key={x} position={[x, 0.83, 0]}><boxGeometry args={[5.4, 0.02, 7.2]} /><meshStandardMaterial color="#26272c" metalness={0.3} roughness={0.6} /></mesh>)}
        <mesh position={[11.8, 0.84, -3.4]}><boxGeometry args={[2.4, 0.02, 0.5]} /><meshStandardMaterial color={m.ac === 1 ? '#34d399' : '#facc15'} emissive={m.ac === 1 ? '#34d399' : '#facc15'} emissiveIntensity={1.8} toneMapped={false} /></mesh>
      </Pieza>
      {[-15.6, 15.6].map((x) => <mesh key={x} position={[x, 0.35, 7.5]} castShadow><boxGeometry args={[2.6, 0.6, 5.2]} /><meshStandardMaterial color="#141416" roughness={0.6} /></mesh>)}

      {/* cubierta translúcida (el reposamanos visto como cristal) */}
      {mostrarCubierta && (
        <RoundedBox args={[35.8, 0.12, 23.8]} radius={0.06} smoothness={2} position={[0, 2.25, 0]}>
          <meshPhysicalMaterial color="#9fd8ff" transparent opacity={0.07} roughness={0.05} metalness={0} clearcoat={1} depthWrite={false} />
        </RoundedBox>
      )}
      <FlujoAire rpm={m.rpm} T={T} visible={mostrarAire} />
    </group>
  )
}

// ---------------------------------------------------------------- cámara con vistas rápidas
function Camara({ vista, enfoque, controles }) {
  const { camera } = useThree()
  const destino = useRef(null)
  useEffect(() => {
    const clave = String(vista).split('|')[0]
    destino.current = clave === 'pieza' && enfoque ? enfoque : VISTAS[clave] || VISTAS.general
  }, [vista, enfoque])
  const invalidate = useThree((s) => s.invalidate)
  useEffect(() => { invalidate() }, [vista, enfoque, invalidate])
  useFrame((_, dt) => {
    const d = destino.current
    if (!d || !controles.current) return
    const k = Math.min(1, Math.min(dt, 0.05) * 2.6)
    camera.position.lerp(new THREE.Vector3(...d.pos), k)
    controles.current.target.lerp(new THREE.Vector3(...d.obj), k)
    controles.current.update()
    if (camera.position.distanceTo(new THREE.Vector3(...d.pos)) < 0.05) destino.current = null
    else invalidate()           // en modo ligero (frameloop demand) el viaje de la cámara pide sus propios fotogramas
  })
  return null
}

// En modo ligero la escena se dibuja a un ritmo fijo (FPS_LIGERO) en lugar de a 60 fotogramas por segundo.
// Medido el 26/11 con la escena en reposo (potencia del paquete sobre 6,3 W con el navegador en una página de texto).
// Modo completo +11,8 W, todos los efectos a 24 fps +4,6 W, a 12 fps +2,5 W, a 2 fps +1,8 W, solo los paneles +0,8 W.
export const FPS_LIGERO = 12
function Ritmo({ fps }) {
  const invalidate = useThree((s) => s.invalidate)
  useEffect(() => {
    const id = setInterval(() => invalidate(), 1000 / fps)
    return () => clearInterval(id)
  }, [fps, invalidate])
  return null
}

// Las sombras son de piezas que no se mueven, así que en modo ligero el mapa de sombras se recalcula cada 2 s y no
// en cada fotograma (los rotores de los ventiladores giran, pero su sombra apenas cambia).
function SombrasEstaticas() {
  const gl = useThree((s) => s.gl)
  useEffect(() => {
    gl.shadowMap.autoUpdate = false
    gl.shadowMap.needsUpdate = true
    const id = setInterval(() => { gl.shadowMap.needsUpdate = true }, 2000)
    return () => { clearInterval(id); gl.shadowMap.autoUpdate = true }
  }, [gl])
  return null
}

function ModeloGLB({ url }) {
  const { scene } = useGLTF(url)
  return <primitive object={scene} />
}

// Modo ligero (25/11, revisado el 26/11). La gráfica integrada va en el mismo encapsulado que la CPU y la escena
// animada a 60 fotogramas por segundo le cuesta unos 6 W, que el modelo atribuye a la CPU (prueba bc5). El modo ligero
// conserva todos los efectos (brillo, sombras, partículas) pero dibuja a FPS_LIGERO, a resolución 1x, sin inercia de
// cámara y con las sombras de la escena estática calculadas de vez en cuando. Los paneles pierden el desenfoque de
// fondo y los latidos continuos (clase ligero en index.css), que obligaban a recomponer la página en cada fotograma.
const PCModelViewer = forwardRef(function PCModelViewer({ m, vista, enfoque, foco, setFoco, onSeleccion, mostrarCubierta = true, mostrarAire = true, ligero = false }, ref) {
  const controles = useRef()
  const [glb, setGlb] = useState(false)
  useEffect(() => { fetch('./modelo_pc1.glb', { method: 'HEAD' }).then((r) => setGlb(r.ok && r.headers.get('content-type')?.includes('gltf'))).catch(() => {}) }, [])
  return (
    <Canvas key={ligero ? 'ligero' : 'completo'} shadows frameloop={ligero ? 'demand' : 'always'} dpr={ligero ? 1 : [1, 1.75]}
      camera={{ position: [0, 42, 48], fov: 34, near: 0.1, far: 300 }} gl={{ antialias: true, preserveDrawingBuffer: true }}
      onPointerMissed={() => setFoco(null)}>
      {ligero && <><Ritmo fps={FPS_LIGERO} /><SombrasEstaticas /></>}
      <color attach="background" args={['#000000']} />
      <fog attach="fog" args={['#000000', 55, 110]} />
      <ambientLight intensity={0.22} />
      <directionalLight position={[12, 26, 14]} intensity={1.6} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004}>
        <orthographicCamera attach="shadow-camera" args={[-26, 26, 26, -26, 1, 80]} />
      </directionalLight>
      <spotLight position={[-22, 14, -18]} angle={0.5} penumbra={0.8} intensity={60} color="#00f0ff" />
      <spotLight position={[22, 10, 20]} angle={0.6} penumbra={1} intensity={35} color="#ff8a3d" />
      <Environment resolution={256} frames={1}>
        <Lightformer form="rect" intensity={2.2} position={[0, 12, -14]} scale={[30, 6, 1]} color="#cfe8ff" />
        <Lightformer form="rect" intensity={1.2} position={[-16, 6, 8]} rotation-y={Math.PI / 2} scale={[20, 4, 1]} color="#00f0ff" />
        <Lightformer form="ring" intensity={1.5} position={[14, 8, 6]} scale={6} color="#ffffff" />
        <Lightformer form="rect" intensity={0.6} position={[0, -6, 0]} rotation-x={Math.PI / 2} scale={[40, 40, 1]} color="#202020" />
      </Environment>
      <group ref={ref} name="PC1">
        <Portatil m={m} foco={foco} setFoco={setFoco} onSeleccion={onSeleccion} mostrarCubierta={mostrarCubierta} mostrarAire={mostrarAire} />
        {glb && <Suspense fallback={null}><ModeloGLB url="./modelo_pc1.glb" /></Suspense>}
      </group>
      {/* la sombra de contacto es de un portátil que no se mueve, en modo ligero se calcula una sola vez */}
      <ContactShadows position={[0, -1.25, 0]} opacity={0.55} scale={70} blur={2.6} far={12} frames={ligero ? 1 : Infinity} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.27, 0]} receiveShadow>
        <circleGeometry args={[70, 64]} />
        <meshStandardMaterial color="#030303" metalness={0.2} roughness={0.9} />
      </mesh>
      <gridHelper args={[140, 70, '#1f1f1f', '#0c0c0c']} position={[0, -1.26, 0]} />
      {/* sin inercia en modo ligero, con ella el viaje de la cámara no terminaba nunca y pedía fotogramas sin parar */}
      <OrbitControls ref={controles} makeDefault enableDamping={!ligero} dampingFactor={0.08} minDistance={6} maxDistance={80} maxPolarAngle={Math.PI * 0.49} />
      <Camara vista={vista} enfoque={enfoque} controles={controles} />
      <EffectComposer multisampling={4}>
        <Bloom mipmapBlur luminanceThreshold={1} intensity={0.55} radius={0.55} />
        <Vignette eskil={false} offset={0.18} darkness={0.75} />
      </EffectComposer>
    </Canvas>
  )
})

export default PCModelViewer
