"""MOD-001, modelo térmico del paquete del procesador (librería del gemelo).

Contenido
- Parametros. Parámetros calibrados, con lectura y escritura en modelos/MOD-001/<versión>/params.json.
- Circuito RC de tres nodos, chip (Tj), difusor y heatpipe (Ts) y aletas del disipador (Th), con la resistencia del
  disipador al aire dependiente de las RPM. Con nodos = 2 se usa el circuito de dos nodos de los estudios previos.
      Cj dTj/dt = P - (Tj - Ts) / Rjs
      Cs dTs/dt = (Tj - Ts) / Rjs - (Ts - Th) / Rsh
      Ch dTh/dt = (Ts - Th) / Rsh - (Th - Ta) / Rd(rpm),   Rd = Rha (rpm_ref / rpm) ** exp
  Se discretiza de forma exacta (exponencial de matriz) y las matrices se guardan por valor de RPM.
- PoliticaPotencia. Presupuesto de turbo de la plataforma. Media móvil exponencial de la potencia con constante
  tau, se permite superar el límite sostenido PL1 mientras la media esté por debajo y, cuando la alcanza, la
  potencia queda en PL1. Además el firmware no deja pasar al chip de T_lim (frena la frecuencia).
- CurvaVentilador. Curva del controlador embebido (RPM objetivo según la temperatura) con velocidad de cambio
  limitada, para proyectar las RPM durante la predicción.
- Observador. Filtro de Kalman sobre los nodos más b, el desvío lento de la temperatura de referencia (el ambiente
  no se mide y se estima como un paseo aleatorio).
- Predictor. Junta las piezas. En cada segundo recibe la medida, actualiza el observador y la política y devuelve
  la temperatura prevista a 30 y 60 s, el tiempo hasta la temperatura objetivo y si el firmware llegaría a frenar.

Todo es determinista y no toca el hardware.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from scipy.linalg import expm

RAIZ = Path(__file__).resolve().parents[2]
DIR_MODELO = RAIZ / "modelos" / "MOD-001"


# ------------------------------------------------------------------ parámetros
@dataclass
class Parametros:
    nodos: int = 3
    # circuito térmico (valores iniciales del ajuste exploratorio con el ensayo por escalones)
    Cj: float = 1.73         # J/K, chip
    Cs: float = 17.6         # J/K, difusor y heatpipe (solo con 3 nodos)
    Ch: float = 360.0        # J/K, aletas del disipador
    Rjs: float = 0.685       # K/W, chip a difusor (con 2 nodos, chip a disipador)
    Rsh: float = 0.665       # K/W, difusor a aletas (solo con 3 nodos)
    Rha: float = 0.344       # K/W, aletas a ambiente a rpm_ref
    Ta: float = 36.8         # °C, temperatura de referencia efectiva (no se mide)
    rpm_ref: float = 2600.0
    exp_rpm: float = 0.7
    # política de potencia de la plataforma
    PL1: float = 25.0        # W, límite sostenido
    tau_pl: float = 80.0     # s, constante de la media del presupuesto de turbo
    T_lim: float = 94.5      # °C, temperatura a la que el firmware frena la frecuencia
    suav_P: float = 2.0      # s, suavizado de la potencia que se toma como demanda
    # efecto del límite del procesador (estado máximo de todas las clases de núcleo) sobre la potencia
    # ley "lineal" (v1.0, del caso C) P(L) = P(100) (a + (1 - a) L / 100)
    # ley "sin_turbo" (v1.1, caracterización del 24/11) por debajo del 100 % no hay turbo y la frecuencia queda en
    #   L % de la base, P(L) = min(P(100), PL1) L / 100 (14,6 W al 60 %, 18,5 al 75 % y 22,2 al 90 % a plena carga)
    lim_ley: str = "lineal"
    lim_a: float = 0.26      # solo ley lineal, del caso C, al 60 % la potencia baja un 30 %
    lim_retardo: float = 10.0  # s que tarda en notarse un cambio de límite (8 a 12 s en el caso C)
    # v1.2 (26/11). La gráfica integrada comparte encapsulado y su potencia, k_gpu W por punto de PC1.GPU.load, no baja
    # al limitar la CPU (bc5 frente a bc6, 0,10 W por punto). Con memo_pico la demanda que se recuerda al limitar es el
    # pico de potencia de los últimos 30 s sin límite y no la demanda suavizada, que aún subía cuando el gemelo actúa.
    k_gpu: float = 0.0
    memo_pico: bool = False
    # v1.2 (26/11, tras el A/B abB2). La demanda recordada se guarda con la carga de CPU de ese momento y se escala con la
    # carga actual (a igual frecuencia la potencia es casi proporcional a la carga). Solo se olvida con la CPU casi en
    # reposo. Antes se olvidaba cuando bajaba la potencia, que con el límite puesto no indica si la carga pediría turbo,
    # y al volver un bloque de carga fuerte el modelo dejaba subir al 100 % y el turbo llevaba el chip al freno.
    memo_carga: bool = False
    # curva del ventilador del controlador embebido
    fan_T: list = field(default_factory=lambda: [55.0, 80.0])
    fan_rpm: list = field(default_factory=lambda: [2100.0, 4000.0])
    fan_subida: float = 50.0   # RPM/s
    fan_bajada: float = 20.0   # RPM/s
    # observador
    r_med: float = 0.35      # varianza del sensor en °C² (resolución de 1 °C y ruido)
    q_j: float = 1.0         # ruido de proceso del chip, °C²/s
    q_s: float = 0.05        # ruido de proceso del difusor, °C²/s
    q_h: float = 0.005       # ruido de proceso del disipador, °C²/s
    q_b: float = 0.0004      # ruido del desvío de referencia, °C²/s
    # metadatos
    version: str = "v1.0"
    calibrado_con: str = ""
    fecha: str = ""

    def guardar(self, ruta: Path | None = None) -> Path:
        ruta = ruta or DIR_MODELO / self.version / "params.json"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        return ruta

    @classmethod
    def cargar(cls, version: str | None = None) -> "Parametros":
        if version is None:
            versiones = sorted(p.parent.name for p in DIR_MODELO.glob("v*/params.json"))
            if not versiones:
                return cls()
            version = versiones[-1]
        d = json.loads((DIR_MODELO / version / "params.json").read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def copia(self, **cambios) -> "Parametros":
        return Parametros(**{**asdict(self), **cambios})

    def r_dis(self, rpm: float) -> float:
        return self.Rha * (self.rpm_ref / max(rpm, 1500.0)) ** self.exp_rpm

    def r_total(self, rpm: float) -> float:
        return self.Rjs + (self.Rsh if self.nodos == 3 else 0.0) + self.r_dis(rpm)


# ------------------------------------------------------------------ circuito RC
class Circuito:
    """Modelo lineal x' = A(rpm) x + B(rpm) [P, Ta], con x = nodos de temperatura (el primero es el chip)."""

    def __init__(self, p: Parametros):
        self.p = p
        self.n = p.nodos
        self._cache = {}

    def continuas(self, rpm: float):
        p = self.p
        Rd = p.r_dis(rpm)
        if self.n == 2:
            A = np.array([[-1 / (p.Cj * p.Rjs), 1 / (p.Cj * p.Rjs)],
                          [1 / (p.Ch * p.Rjs), -(1 / p.Rjs + 1 / Rd) / p.Ch]])
            B = np.array([[1 / p.Cj, 0.0], [0.0, 1 / (p.Ch * Rd)]])
        else:
            A = np.array([[-1 / (p.Cj * p.Rjs), 1 / (p.Cj * p.Rjs), 0.0],
                          [1 / (p.Cs * p.Rjs), -(1 / p.Rjs + 1 / p.Rsh) / p.Cs, 1 / (p.Cs * p.Rsh)],
                          [0.0, 1 / (p.Ch * p.Rsh), -(1 / p.Rsh + 1 / Rd) / p.Ch]])
            B = np.array([[1 / p.Cj, 0.0], [0.0, 0.0], [0.0, 1 / (p.Ch * Rd)]])
        return A, B

    def discretas(self, rpm: float, dt: float = 1.0):
        clave = (round(rpm, -1), dt)
        m = self._cache.get(clave)
        if m is None:
            A, B = self.continuas(clave[0])
            n = self.n
            M = np.zeros((n + 2, n + 2))
            M[:n, :n], M[:n, n:] = A * dt, B * dt
            E = expm(M)
            m = self._cache[clave] = (E[:n, :n], E[:n, n:])
        return m

    def paso(self, x: np.ndarray, P: float, rpm: float, Ta: float, dt: float = 1.0) -> np.ndarray:
        A, B = self.discretas(rpm, dt)
        return A @ x + B @ np.array([P, Ta])

    def equilibrio_desde_chip(self, Tj: float, P: float) -> np.ndarray:
        """Estado con el chip a Tj y el calor P recorriendo la cadena (aproximación para arrancar)."""
        p = self.p
        if self.n == 2:
            return np.array([Tj, Tj - P * p.Rjs])
        return np.array([Tj, Tj - P * p.Rjs, Tj - P * (p.Rjs + p.Rsh)])

    def simular(self, P, rpm, Tj0: float, Ta: float | None = None, dt: float = 1.0):
        """Simulación libre (sin corregir con la medida) con la potencia y las RPM medidas cada dt."""
        Ta = self.p.Ta if Ta is None else Ta
        x = self.equilibrio_desde_chip(Tj0, P[0])
        out = np.empty(len(P))
        out[0] = Tj0
        for i in range(1, len(P)):
            x = self.paso(x, P[i - 1], rpm[i - 1], Ta, dt)
            out[i] = x[0]
        return out


# ------------------------------------------------------------------ política de potencia
class PoliticaPotencia:
    """Presupuesto de turbo como media móvil exponencial de la potencia (al estilo de PL1 y tau de Intel)."""

    def __init__(self, p: Parametros, P0: float = 6.0):
        self.p = p
        self.media = P0      # media del presupuesto (constante tau_pl)
        self.demanda = P0    # potencia suavizada que se toma como demanda actual

    def actualizar(self, P: float, dt: float = 1.0):
        self.media += (1 - math.exp(-dt / self.p.tau_pl)) * (P - self.media)
        self.demanda += (1 - math.exp(-dt / self.p.suav_P)) * (P - self.demanda)

    @property
    def estado(self) -> str:
        if self.demanda > self.p.PL1 + 2 and self.media < self.p.PL1:
            return "turbo"
        if self.demanda >= self.p.PL1 - 2:
            return "sostenido"
        return "reposo" if self.demanda < 10 else "carga"

    def proyectar(self, n: int, dt: float = 1.0, demanda: float | None = None, factores=None, limites=None,
                  fija: float = 0.0) -> np.ndarray:
        """Potencia prevista en los n intervalos siguientes con la demanda actual constante, multiplicada en cada
        intervalo por el factor del límite del procesador si se indica (ley lineal). Con limites (ley sin_turbo), la
        demanda es la que habría al 100 % y en cada intervalo con límite inferior no hay turbo y la potencia queda en
        fija + min(demanda - fija, PL1 - fija) L / 100, donde fija es la parte que no limita el estado máximo de la CPU
        (la gráfica integrada, v1.2, cero en las versiones anteriores)."""
        dem0 = self.demanda if demanda is None else demanda
        m = self.media
        a = 1 - math.exp(-dt / self.p.tau_pl)
        out = np.empty(n)
        for k in range(n):
            if limites is not None and limites[k] < 100:
                P = fija + max(0.0, min(dem0 - fija, self.p.PL1 - fija)) * limites[k] / 100.0
                out[k] = P
                m += a * (P - m)
                continue
            dem = dem0 * (1.0 if factores is None else factores[k])
            P = dem if m < self.p.PL1 else min(dem, self.p.PL1)
            out[k] = P
            m += a * (P - m)
        return out

    def segundos_de_turbo(self, demanda: float | None = None) -> float:
        """Tiempo que la demanda actual puede seguir por encima de PL1 antes de que la media lo alcance."""
        dem = self.demanda if demanda is None else demanda
        if dem <= self.p.PL1:
            return math.inf
        if self.media >= self.p.PL1:
            return 0.0
        return self.p.tau_pl * math.log((dem - self.media) / (dem - self.p.PL1))


# ------------------------------------------------------------------ ventilador
class CurvaVentilador:
    def __init__(self, p: Parametros):
        self.p = p

    def objetivo(self, Tj: float) -> float:
        return float(np.interp(Tj, self.p.fan_T, self.p.fan_rpm))

    def siguiente(self, rpm: float, Tj: float, dt: float = 1.0) -> float:
        obj = self.objetivo(Tj)
        if obj > rpm:
            return min(obj, rpm + self.p.fan_subida * dt)
        return max(obj, rpm - self.p.fan_bajada * dt)


# ------------------------------------------------------------------ observador
class Observador:
    """Filtro de Kalman sobre x = [nodos..., b], con Ta efectiva = Ta + b. Solo se mide el chip."""

    def __init__(self, p: Parametros, Tj0: float, P0: float = 6.0, circuito: Circuito | None = None):
        self.p = p
        self.c = circuito or Circuito(p)
        n = self.c.n
        self.x = np.r_[self.c.equilibrio_desde_chip(Tj0, P0), 0.0]
        self.S = np.diag([1.0] + [25.0] * (n - 1) + [4.0])
        q = [p.q_j, p.q_s, p.q_h] if n == 3 else [p.q_j, p.q_h]
        self.Q = np.diag(q + [p.q_b])

    def predecir(self, P: float, rpm: float, dt: float = 1.0):
        n = self.c.n
        A, B = self.c.discretas(rpm, dt)
        F = np.eye(n + 1)
        F[:n, :n] = A
        F[:n, n] = B[:, 1]     # el desvío b actúa como un cambio de la temperatura de referencia
        self.x = np.r_[A @ self.x[:n] + B @ np.array([P, self.p.Ta + self.x[n]]), self.x[n]]
        self.S = F @ self.S @ F.T + self.Q * dt

    def corregir(self, Tmed: float) -> float:
        y = Tmed - self.x[0]
        s = float(self.S[0, 0] + self.p.r_med)
        K = self.S[:, 0] / s
        self.x = self.x + K * y
        self.S = self.S - np.outer(K, self.S[0, :])
        return y

    @property
    def nodos(self) -> np.ndarray:
        return self.x[:-1].copy()

    @property
    def Tj(self) -> float:
        return float(self.x[0])

    @property
    def Th(self) -> float:
        return float(self.x[-2])

    @property
    def Ta_ef(self) -> float:
        return float(self.p.Ta + self.x[-1])


# ------------------------------------------------------------------ predictor
@dataclass
class Prediccion:
    T30: float
    T60: float
    t_objetivo: float           # s hasta la temperatura objetivo sin freno del firmware, inf si no llega en el horizonte
    throttling_previsto: bool   # la trayectoria sin freno superaría T_lim dentro del horizonte
    T60_sin_freno: float
    estado_politica: str
    turbo_restante: float
    Th: float
    Ta_ef: float
    trayectoria: np.ndarray | None = None
    Tmax30: float = float("nan")  # máximo de la trayectoria sin freno en los 30 s siguientes (pico dentro del horizonte)


class Predictor:
    def __init__(self, p: Parametros | None = None, T_obj: float = 90.0, horizonte: int = 60,
                 ventilador: bool = True, politica: bool = True, observador: bool = True):
        self.p = p or Parametros.cargar()
        self.c = Circuito(self.p)
        self.T_obj = T_obj
        self.horizonte = horizonte
        self.usa_ventilador, self.usa_politica, self.usa_observador = ventilador, politica, observador
        self.obs: Observador | None = None
        self.pol: PoliticaPotencia | None = None
        self.fan = CurvaVentilador(self.p)
        self.ultimo = None   # (P, rpm) del instante anterior
        self.L_ef = 100.0    # límite que ya refleja la potencia medida
        self.L_pend = None   # límite ordenado que aún no se nota en la potencia
        self.t_pend = 0.0    # s desde la orden pendiente
        self.dem_memo = None  # demanda al 100 % justo antes de limitar (ley sin_turbo), para prever la vuelta del turbo
        self.t_bajo = 0.0     # s seguidos con la potencia por debajo de la esperable con el límite
        self.fan_minimo = None  # RPM mínimas impuestas por el ventilador virtual (solo con el simulador)
        self.Pg = 0.0           # W estimados de la gráfica integrada (v1.2), suavizados como la demanda
        self.recientes = []     # (potencia de la CPU sin la gráfica, carga) en los últimos 30 s sin límite (v1.2)
        self.carga = None       # carga de CPU suavizada (v1.2, memo_carga)
        self.carga_memo = None  # carga de CPU cuando se tomó la demanda recordada
        self.L_orden = None     # último límite ordenado y segundos desde la orden, para descartar realimentación caducada
        self.t_orden = 1e9

    def g(self, L: float) -> float:
        return self.p.lim_a + (1 - self.p.lim_a) * L / 100.0

    def orden(self, L: float):
        """Avisa al predictor de que se acaba de ordenar el límite L (la potencia cambiará tras el retardo)."""
        self.L_orden, self.t_orden = float(L), 0.0
        if L != (self.L_pend if self.L_pend is not None else self.L_ef):
            if self.L_ef >= 100 and self.L_pend is None and self.pol is not None:
                self.dem_memo, self.carga_memo = self.pol.demanda, self.carga
                if self.p.memo_pico and self.recientes:   # el pico reciente, la demanda suavizada aún estaba subiendo
                    Pcpu, carga = max(self.recientes, key=lambda x: x[0])
                    if Pcpu + self.Pg > self.dem_memo:
                        self.dem_memo, self.carga_memo = Pcpu + self.Pg, carga
            self.L_pend, self.t_pend = float(L), 0.0

    def realimentacion(self, L: float):
        """Límite aplicado leído del equipo. Si no hay orden pendiente es el que ya refleja la potencia.
        Una lectura que contradice una orden de hace menos de 6 s se descarta. El conector lee el límite cada 5 s en un
        hilo aparte y vacía esa cola una vez por segundo, así que una lectura tomada justo antes de aplicar la orden puede
        llegar después de ella (A/B abB2, 26/11). Tomarla por buena hacía creer que se había vuelto al 100 % y borraba la
        demanda recordada, y el control dejaba subir el límite con la carga aún alta."""
        if self.L_orden is not None and abs(float(L) - self.L_orden) > 0.5 and self.t_orden < 6.0:
            return
        if self.L_pend is None:
            self.L_ef = float(L)

    def limites(self, L_hip: float | None = None) -> np.ndarray | None:
        """Límite en vigor en cada segundo del horizonte (ley sin_turbo), o None si es el 100 % todo el horizonte."""
        n = self.horizonte
        L = np.full(n, self.L_ef)
        if L_hip is not None:
            L[int(self.p.lim_retardo):] = L_hip
        elif self.L_pend is not None:
            L[max(0, int(self.p.lim_retardo - self.t_pend)):] = self.L_pend
        return None if np.all(L >= 100) else L

    def demanda_al_100(self) -> float:
        """Demanda que habría sin límite. Con límite se deduce de P = min(demanda, PL1) L / 100, que no deja ver si la
        carga pediría turbo. Por eso se usa la demanda recordada de antes de limitar mientras la potencia medida siga en
        el nivel esperable con el límite, y se olvida cuando cae claramente por debajo (la carga ha bajado)."""
        if self.L_ef >= 100:
            return self.pol.demanda
        # la parte de la gráfica integrada (Pg, v1.2) no escala con el límite, solo la de la CPU
        deducida = self.Pg + max(0.0, self.pol.demanda - self.Pg) * 100.0 / self.L_ef
        if self.dem_memo is None:
            return deducida
        memo = self.dem_memo
        if self.p.memo_carga and self.carga_memo and self.carga is not None:
            # la demanda de la CPU recordada escala con la carga actual frente a la de entonces (v1.2)
            memo = self.Pg + max(0.0, self.dem_memo - self.Pg) * min(1.25, self.carga / max(self.carga_memo, 1.0))
        return max(deducida, memo)

    def _vigilar_memoria(self, dt: float):
        """Olvida la demanda recordada al volver al 100 % o cuando la potencia queda por debajo del 75 % de la esperable
        con el límite durante 5 s seguidos. Una caída breve de la potencia no basta (prueba bc3, 24/11)."""
        if self.dem_memo is None:
            return
        if self.L_ef >= 100 and self.L_pend is None:
            self.dem_memo, self.t_bajo = None, 0.0
            return
        if self.L_ef >= 100:
            return
        if self.p.memo_carga and self.carga is not None:
            # con el límite la potencia no dice si la carga pediría turbo, se olvida solo con la CPU casi en reposo (v1.2)
            self.t_bajo = self.t_bajo + dt if self.carga < 15.0 else 0.0
            if self.t_bajo >= 5.0:
                self.dem_memo, self.carga_memo, self.t_bajo = None, None, 0.0
            return
        esperada = self.Pg + max(0.0, min(self.dem_memo - self.Pg, self.p.PL1 - self.Pg)) * self.L_ef / 100.0
        self.t_bajo = self.t_bajo + dt if self.pol.demanda < 0.75 * esperada else 0.0
        if self.t_bajo >= 5.0:
            self.dem_memo, self.t_bajo = None, 0.0

    def factores(self, L_hip: float | None = None) -> np.ndarray | None:
        """Factor de la potencia en cada segundo del horizonte por las órdenes pendientes o por un límite hipotético."""
        n = self.horizonte
        if L_hip is not None:
            f = np.ones(n)
            f[int(self.p.lim_retardo):] = self.g(L_hip) / self.g(self.L_ef)
            return f
        if self.L_pend is None:
            return None
        f = np.ones(n)
        f[max(0, int(self.p.lim_retardo - self.t_pend)):] = self.g(self.L_pend) / self.g(self.L_ef)
        return f

    def actualizar(self, Tmed: float, P: float, rpm: float, dt: float = 1.0, gpu: float | None = None,
                   carga: float | None = None):
        """gpu es la carga de la gráfica integrada en % (PC1.GPU.load), solo se usa si k_gpu no es cero, y carga la
        carga de CPU en % (PC1.CPU.load), solo con memo_carga (v1.2)."""
        if self.p.k_gpu and gpu is not None and math.isfinite(gpu):
            self.Pg += (1 - math.exp(-dt / self.p.suav_P)) * (self.p.k_gpu * gpu - self.Pg)
        self.t_orden += dt
        if carga is not None and math.isfinite(carga):
            a = 1 - math.exp(-dt / self.p.suav_P)
            self.carga = carga if self.carga is None else self.carga + a * (carga - self.carga)
        if self.L_ef >= 100 and self.L_pend is None:
            self.recientes = (self.recientes + [(P - self.Pg, self.carga)])[-30:]
        if self.obs is None:
            self.obs = Observador(self.p, Tmed, P, self.c)
            self.pol = PoliticaPotencia(self.p, P)
        else:
            Pp, rp = self.ultimo
            self.obs.predecir(Pp, rp, dt)
            if self.usa_observador:
                self.obs.corregir(Tmed)
            else:   # sin observador, el chip se iguala a la medida y el resto sigue en lazo abierto
                self.obs.x[0] = Tmed
        self.pol.actualizar(P, dt)
        self.ultimo = (P, rpm)
        if self.L_pend is not None:
            self.t_pend += dt
            if self.t_pend >= self.p.lim_retardo:
                self.L_ef, self.L_pend = self.L_pend, None
        if self.p.lim_ley == "sin_turbo":
            self._vigilar_memoria(dt)

    def prever(self, guardar_trayectoria: bool = False, limite_hipotetico: float | None = None) -> Prediccion:
        """Predicción con la carga actual. Con limite_hipotetico, la que habría si ahora se ordenara ese límite."""
        p, n, c = self.p, self.horizonte, self.c
        if self.p.lim_ley == "sin_turbo":
            lims = self.limites(limite_hipotetico)
            dem = self.demanda_al_100()
            if self.usa_politica:
                Ppr = self.pol.proyectar(n, demanda=dem, limites=lims, fija=self.Pg)
            else:
                Ppr = dem * (np.ones(n) if lims is None else np.where(lims < 100, lims / 100.0, 1.0))
        else:
            fac = self.factores(limite_hipotetico)
            Ppr = self.pol.proyectar(n, factores=fac) if self.usa_politica else self.pol.demanda * (np.ones(n) if fac is None else fac)
        Ta = self.obs.Ta_ef
        x = self.obs.nodos
        xl = x.copy()                         # trayectoria sin freno térmico del firmware
        rpm = rpml = self.ultimo[1]
        tray = np.empty(n + 1)
        tray[0] = x[0]
        t_obj = 0.0 if x[0] >= self.T_obj else math.inf
        maximo_libre = x[0]
        max30 = x[0]
        for k in range(n):
            Pk = Ppr[k]
            if self.usa_politica and x[0] >= p.T_lim - 0.5:
                # el firmware recorta la potencia para no pasar de T_lim, aproximado con el calor que sale del chip
                Pk = min(Pk, (x[0] - x[1]) / p.Rjs)
            x = c.paso(x, Pk, rpm, Ta)
            if self.usa_politica and x[0] > p.T_lim:
                x[0] = p.T_lim
            xl = c.paso(xl, Ppr[k], rpml, Ta)
            maximo_libre = max(maximo_libre, xl[0])
            if k < 30:
                max30 = max(max30, xl[0])
            if self.usa_ventilador:
                rpm = self.fan.siguiente(rpm, x[0])
                rpml = self.fan.siguiente(rpml, xl[0])
                if self.fan_minimo:
                    rpm, rpml = max(rpm, self.fan_minimo), max(rpml, self.fan_minimo)
            tray[k + 1] = x[0]
            if t_obj == math.inf and xl[0] >= self.T_obj:
                t_obj = float(k + 1)
        return Prediccion(T30=float(tray[min(30, n)]), T60=float(tray[n]), t_objetivo=t_obj,
                          throttling_previsto=bool(maximo_libre >= p.T_lim), T60_sin_freno=float(xl[0]),
                          estado_politica=self.pol.estado, turbo_restante=self.pol.segundos_de_turbo(),
                          Th=self.obs.Th, Ta_ef=Ta, trayectoria=tray if guardar_trayectoria else None, Tmax30=float(max30))


# ------------------------------------------------------------------ escalones del límite (control y modelo)
# Desde el 26/11 el control no baja de 10 en 10. Cualquier valor por debajo del 100 % ya quita el turbo, que es lo que
# lleva el chip al freno, así que la primera bajada va al 99 % (la frecuencia queda en el 99 % de la base de 2400 MHz,
# unos 25 W, el PL1) y solo si la prevista sigue alta se pasa a 90, 80, 70 y 60 %. Así se pierde mucho menos
# rendimiento que yendo directamente al 90 %. El control y el modelo usan la misma tabla.
ESCALONES_LIMITE = (100, 99, 90, 80, 70, 60)


def escalon_abajo(L: float, minimo: float = 60) -> float:
    """Siguiente escalón por debajo de L, sin pasar del mínimo."""
    menores = [e for e in ESCALONES_LIMITE if e < L - 0.5]
    return float(max(minimo, menores[0] if menores else minimo))


def escalon_arriba(L: float) -> float:
    """Siguiente escalón por encima de L (100 como mucho)."""
    mayores = [e for e in reversed(ESCALONES_LIMITE) if e > L + 0.5]
    return float(mayores[0] if mayores else 100)


# ------------------------------------------------------------------ fantasma (lo que habría pasado sin el gemelo)
class Fantasma:
    """Temperatura que tendría el chip si el gemelo no actuara (límite siempre al 100 %), para enseñar lo que evita.

    Sigue a un Predictor sincronizado con la telemetría. Mientras el límite lleva al 100 % al menos `sincronia` segundos
    copia su estado (el fantasma y el chip real coinciden). Cuando el gemelo limita, simula por su cuenta el circuito RC
    con la demanda que habría sin límite (Predictor.demanda_al_100, que recuerda la de antes de limitar), su propio
    presupuesto de turbo, el freno térmico del firmware a T_lim y la curva del ventilador. Al quitar el límite sigue
    simulando con la demanda medida hasta volver a sincronizarse, porque el disipador del fantasma tarda en enfriarse.
    Es una estimación, no una medida, la carga que se habría ejecutado sin límite no se puede observar.

    Demanda de turbo. El gemelo actúa al empezar un escalón de carga, cuando la demanda suavizada aún sube, y con el
    límite puesto no hay turbo, así que la potencia medida no deja ver cuánto pediría la carga. Por eso el fantasma
    recuerda el pico de potencia medida de los últimos `ventana` segundos sin límite y lo usa mientras la carga siga
    saturando el límite (la potencia medida cerca de min(demanda, PL1) L / 100). Cada vez que el gemelo suelta el
    límite el turbo vuelve a verse y el recuerdo se refresca. Si la potencia cae claramente (la carga ha bajado) se
    olvida. Validado con el A/B del 24/11 (src/modelo/validar_fantasma.py).
    """

    def __init__(self, p: Parametros, sincronia: float = 180.0, ventana: int = 30):
        self.p, self.c, self.fan = p, Circuito(p), CurvaVentilador(p)
        self.sincronia = sincronia
        self.x = None          # nodos del circuito del fantasma
        self.media = None      # media del presupuesto de turbo del fantasma
        self.rpm = None
        self.t_libre = 0.0     # s seguidos con el límite real al 100 %
        self.recientes = []    # potencia medida en los últimos segundos sin límite
        self.ventana = ventana
        self.pico = None       # pico de potencia sin límite que se recuerda mientras dura el límite
        self.t_bajo = 0.0
        self.ha_limitado = False  # el gemelo ha limitado desde la última sincronización (si no, fantasma = medida)

    @property
    def sincronizado(self) -> bool:
        return self.x is not None and self.t_libre >= self.sincronia

    def actualizar(self, pr: "Predictor", Tmed: float | None = None, Pmed: float | None = None, dt: float = 1.0) -> float | None:
        if pr.obs is None or pr.ultimo is None:
            return None
        p = self.p
        Pm = pr.ultimo[0] if Pmed is None else Pmed
        libre = pr.L_ef >= 100 and pr.L_pend is None
        self.t_libre = self.t_libre + dt if libre else 0.0
        if libre:
            self.recientes = (self.recientes + [Pm])[-self.ventana:]
            self.pico, self.t_bajo = None, 0.0
        elif self.pico is None and self.recientes:
            self.pico = max(self.recientes)
        if not libre:
            self.ha_limitado = True
        if self.x is None or self.t_libre >= self.sincronia or not self.ha_limitado:
            self.x, self.media, self.rpm = pr.obs.nodos, pr.pol.media, pr.ultimo[1]
            self.ha_limitado = False
            return float(Tmed) if Tmed is not None else float(self.x[0])
        dem = pr.demanda_al_100()
        if not libre and self.pico is not None:
            saturada = Pm >= 0.8 * min(self.pico, p.PL1) * pr.L_ef / 100.0
            self.t_bajo = 0.0 if saturada else self.t_bajo + dt
            if self.t_bajo >= 5.0:
                self.pico = None
            else:
                dem = max(dem, self.pico)
        P = dem if self.media < p.PL1 else min(dem, p.PL1)
        if self.x[0] >= p.T_lim - 0.5:      # el firmware recorta la potencia para no pasar de T_lim
            P = min(P, max(0.0, (self.x[0] - self.x[1]) / p.Rjs))
        self.media += (1 - math.exp(-dt / p.tau_pl)) * (P - self.media)
        self.x = self.c.paso(self.x, P, self.rpm, pr.obs.Ta_ef, dt)
        if self.x[0] > p.T_lim:
            self.x[0] = p.T_lim
        self.rpm = self.fan.siguiente(self.rpm, self.x[0], dt)
        return float(self.x[0])


# ------------------------------------------------------------------ datos de los ensayos
COLUMNAS = {  # nombre normalizado y posibles nombres en los ficheros
    "T": ["PC1.CPU.temperature", "T_pkg"],
    "P": ["PC1.CPU.power", "P_pkg"],
    "rpm": ["PC1.FAN1.rpm", "rpm"],
    "carga": ["PC1.CPU.load", "carga"],
    "f": ["PC1.CPU.clock.pcore", "f_pcore"],
    "ac": ["PC1.POWER.source", "ac"],
    "limite": ["PC1.CPU.powerlimit.command.feedback", "limite"],
    "fase": ["fase"],
}


def cargar_ensayo(ruta):
    """Lee un ensayo (formato del historian, del ensayo de carga larga o de la prueba del caso C) en un DataFrame
    de 1 s con las columnas normalizadas t, T, P, rpm, carga, f, ac y fase."""
    import pandas as pd
    ruta = Path(ruta)
    df = pd.read_csv(ruta, encoding="utf-8-sig", dtype=str)
    out = pd.DataFrame()
    if "ts_utc" in df:
        ts = pd.to_datetime(df["ts_utc"], utc=True, format="mixed")
        out["t"] = (ts - ts.iloc[0]).dt.total_seconds().round()
    else:   # prueba del caso C, solo la hora con resolución de 1 s
        ts = pd.to_datetime(df["hora"], format="%H:%M:%S")
        out["t"] = (ts - ts.iloc[0]).dt.total_seconds()
    for nombre, opciones in COLUMNAS.items():
        col = next((c for c in opciones if c in df.columns), None)
        if col is None:
            continue
        if nombre == "fase":
            out[nombre] = df[col].fillna("").values
        else:
            out[nombre] = pd.to_numeric(df[col].str.replace(",", "."), errors="coerce").values
    out = out.groupby("t").agg({c: ("last" if c == "fase" else "mean") for c in out.columns if c != "t"})
    out = out.reindex(np.arange(out.index.min(), out.index.max() + 1))
    num = [c for c in out.columns if c != "fase"]
    out[num] = out[num].interpolate(limit_direction="both")
    if "fase" in out:
        out["fase"] = out["fase"].replace("", np.nan).ffill().bfill().fillna("")
    out.index.name = "t"
    return out.reset_index()


def predecir_serie(p: Parametros, df, **opciones):
    """Ejecuta el predictor segundo a segundo sobre un ensayo como lo haría el gemelo en vivo."""
    import pandas as pd
    pr = Predictor(p, **opciones)
    filas = []
    n = len(df)
    limites = df["limite"].values if "limite" in df else [None] * n
    # carga de la gráfica integrada y de la CPU, entradas de la v1.2 que el servicio en vivo sí le pasa (02/12)
    gpus = df["gpu"].values if "gpu" in df else [None] * n
    cargas = df["carga"].values if "carga" in df else [None] * n
    for T, P, rpm, L, g, c in zip(df["T"].values, df["P"].values, df["rpm"].values, limites, gpus, cargas):
        if L is not None and np.isfinite(L):
            pr.orden(float(L))
        pr.actualizar(float(T), float(P), float(rpm), gpu=None if g is None or not np.isfinite(g) else float(g),
                      carga=None if c is None or not np.isfinite(c) else float(c))
        r = pr.prever()
        filas.append((r.T30, r.T60, r.t_objetivo, r.throttling_previsto, pr.obs.Tj, r.Th, r.Ta_ef, r.estado_politica))
    return pd.DataFrame(filas, columns=["T30", "T60", "t_obj", "throttling", "Tj_est", "Th_est", "Ta_ef", "estado"])
