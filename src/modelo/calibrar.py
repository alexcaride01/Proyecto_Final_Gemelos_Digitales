"""Calibración de MOD-001 con el ensayo por escalones.

1. Circuito RC de tres nodos (Cj, Cs, Ch, Rjs, Rsh, Rha, Ta) por mínimos cuadrados sobre la simulación libre con la
   potencia y las RPM medidas. Se ajusta también el de dos nodos para compararlos.
2. Política de potencia. PL1 es la media de la potencia en las mesetas de los escalones con turbo, tau la constante
   con la que la media móvil de la potencia vale PL1 en el instante en que acaba cada turbo, y T_lim la temperatura
   máxima a la que el firmware deja llegar al chip.
3. Curva del ventilador (temperaturas de inicio y de saturación y velocidades de cambio) por mínimos cuadrados.
4. Ruido de la medida con la varianza en las mesetas y ruidos de proceso del observador y suavizado de la demanda
   por descenso por coordenadas sobre el error a 30 s en el propio ensayo.

Uso. .venv\\Scripts\\python.exe src\\modelo\\calibrar.py [csv del ensayo] [--version v1.0]
"""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc  # noqa: E402

RAIZ = rc.RAIZ


NOMBRES = {3: ["Cj", "Cs", "Ch", "Rjs", "Rsh", "Rha", "Ta"], 2: ["Cj", "Ch", "Rjs", "Rha", "Ta"]}
COTAS = {"Cj": (0.3, 60), "Cs": (2, 300), "Ch": (30, 3000), "Rjs": (0.05, 3), "Rsh": (0.05, 3), "Rha": (0.1, 3), "Ta": (15, 45)}
ESCALA = {"Cj": 1, "Cs": 10, "Ch": 100, "Rjs": 0.3, "Rsh": 0.3, "Rha": 0.3, "Ta": 5}
INICIO2 = {"Cj": 6.0, "Ch": 240.0, "Rjs": 1.0, "Rha": 0.7, "Ta": 34.0}


def calibrar_rc(df, p):
    """Mínimos cuadrados sobre la simulación libre. Devuelve los parámetros ajustados y el RMSE."""
    nombres = NOMBRES[p.nodos]
    T, P, rpm = df["T"].values, df.P.values, df.rpm.values

    def con(x):
        return p.copia(**dict(zip(nombres, map(float, x))))

    def res(x):
        return rc.Circuito(con(x)).simular(P, rpm, T[0]) - T
    x0 = [getattr(p, k) if p.nodos == 3 else INICIO2[k] for k in nombres]
    sol = least_squares(res, x0, bounds=([COTAS[k][0] for k in nombres], [COTAS[k][1] for k in nombres]),
                        x_scale=[ESCALA[k] for k in nombres])
    return con(sol.x), float(np.sqrt(np.mean(res(sol.x) ** 2)))


def turbos(df):
    """Escalones de carga con turbo, instante en que acaba y potencia de la meseta posterior."""
    out = []
    for fase in [f for f in df.fase.unique() if str(f).startswith("carga")]:
        g = df[df.fase == fase]
        P = g.P.values
        if P[:30].mean() < 28:   # sin turbo (escalón bajo)
            out.append(dict(fase=fase, turbo=False, P_meseta=float(P[150:].mean())))
            continue
        bajo = P < 27
        fin = next(i for i in range(40, len(P) - 5) if bajo[i:i + 5].all())
        out.append(dict(fase=fase, turbo=True, i0=int(g.index[0]), fin=fin, P_meseta=float(P[150:].mean()),
                        P_pico=float(P[:fin].max()), P_media_turbo=float(P[:fin].mean()),
                        T_max=float(g["T"].values[:fin + 5].max())))
    return out


def calibrar_politica(df, tb):
    con = [x for x in tb if x["turbo"]]
    PL1 = float(np.mean([x["P_meseta"] for x in con]))
    P = df.P.values

    def media_al_fin(tau):
        vals = []
        for x in con:
            m = P[x["i0"] - 60:x["i0"]].mean()   # parte del reposo previo
            a = 1 - np.exp(-1 / tau)
            for k in range(x["i0"], x["i0"] + x["fin"]):
                m += a * (P[k] - m)
            vals.append(m)
        return np.array(vals)
    taus = np.arange(30, 200.5, 0.5)
    err = [np.sum((media_al_fin(tau) - PL1) ** 2) for tau in taus]
    tau = float(taus[int(np.argmin(err))])
    T_lim = float(max(x["T_max"] for x in con))
    return PL1, tau, T_lim, media_al_fin(tau)


def calibrar_ventilador(df, p):
    T, rpm = df["T"].values, df.rpm.values

    def sim(x):
        q = p.copia(fan_T=[x[0], x[1]], fan_rpm=[x[2], 4000.0], fan_subida=x[3], fan_bajada=x[4])
        f = rc.CurvaVentilador(q)
        r = np.empty(len(T))
        r[0] = rpm[0]
        for i in range(1, len(T)):
            r[i] = f.siguiente(r[i - 1], T[i - 1])
        return r
    sol = least_squares(lambda x: (sim(x) - rpm) / 100, [55, 80, 2100, 50, 20],
                        bounds=([40, 60, 1900, 5, 2], [70, 95, 2600, 300, 200]))
    r = sim(sol.x)
    return sol.x, float(np.sqrt(np.mean((r - rpm) ** 2)))


def mae30(p, df):
    s = rc.predecir_serie(p, df)
    T = df["T"].values
    real = np.r_[T[30:], [np.nan] * 30]
    e = np.abs(s.T30.values - real)[10:]
    return float(np.nanmean(e))


def ajustar_observador(df, p):
    rejilla = {"q_j": [0.3, 1, 3, 10], "q_s": [0.005, 0.05, 0.5], "q_h": [0.0005, 0.005, 0.05],
               "q_b": [0.0001, 0.0004, 0.002, 0.01], "suav_P": [1, 2, 3, 5]}
    mejor = mae30(p, df)
    historial = [("inicio", mejor)]
    for _ in range(2):
        for k, vals in rejilla.items():
            for v in vals:
                if v == getattr(p, k):
                    continue
                e = mae30(p.copia(**{k: v}), df)
                if e < mejor - 0.005:
                    mejor, p = e, p.copia(**{k: v})
                    historial.append((f"{k}={v}", e))
    return p, mejor, historial


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    version = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else "v1.0"
    args = [a for a in args if a != version]
    ruta = Path(args[0]) if args else RAIZ / "data" / "ensayos" / "escalones_20261122_1447.csv"
    df = rc.cargar_ensayo(ruta)
    df = df[df.fase != "fin"].reset_index(drop=True)
    p = rc.Parametros()

    p2, rmse2 = calibrar_rc(df, rc.Parametros(nodos=2))
    p, rmse = calibrar_rc(df, p)
    tb = turbos(df)
    p.PL1, p.tau_pl, p.T_lim, medias = calibrar_politica(df, tb)
    xf, rmse_fan = calibrar_ventilador(df, p)
    p.fan_T, p.fan_rpm, p.fan_subida, p.fan_bajada = [float(xf[0]), float(xf[1])], [float(xf[2]), 4000.0], float(xf[3]), float(xf[4])

    # ruido de la medida, varianza del residuo frente a una media móvil de 15 s en las mesetas
    T = df["T"].values
    suave = np.convolve(T, np.ones(15) / 15, mode="same")
    meseta = np.zeros(len(T), bool)
    for fase in df.fase.unique():
        idx = np.where(df.fase.values == fase)[0]
        meseta[idx[180:-5]] = True
    p.r_med = float(max(np.var((T - suave)[meseta]), 1 / 12))

    p, mae_cal, hist = ajustar_observador(df, p)
    p.version, p.calibrado_con, p.fecha = version, str(ruta.relative_to(RAIZ)), date.today().isoformat()
    ruta_p = p.guardar()
    informe = dict(version=version, csv=p.calibrado_con, muestras=len(df), rmse_simulacion_libre=rmse,
                   tau_chip_s=p.Cj * p.Rjs, tau_difusor_s=p.Cs * (p.Rjs + p.Rsh), tau_disipador_s=p.Ch * (p.Rsh + p.r_dis(4000)),
                   Rtot_4000=p.r_total(4000), Rtot_2600=p.r_total(2600),
                   dos_nodos=dict(rmse_simulacion_libre=rmse2, **{k: getattr(p2, k) for k in NOMBRES[2]}),
                   turbos=tb, media_al_fin_del_turbo=[float(v) for v in medias], rmse_ventilador=rmse_fan, mae30_calibracion=mae_cal, ajuste_observador=hist,
                   parametros=dict(p.__dict__))
    (ruta_p.parent / "calibracion.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(informe, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
