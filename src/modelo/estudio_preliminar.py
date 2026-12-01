"""Estudio preliminar por simulacion para dar valores realistas a los TBD de la especificacion de requisitos.

1. Ajusta un modelo termico RC de dos nodos (chip y disipador) con los datos reales de la prueba del caso C
   (docs/fase0_prueba_caso_c.csv) y con el punto de reposo en frio de docs/fase0_sensores_extra.txt.
2. Simula el activo con supuestos realistas (curva de ventilador del controlador embebido, retraso del actuador,
   throttling del firmware, sensor con resolucion de 1 grado C y ruido) y el lazo de control del gemelo.
3. Barre los parametros de control y elige valores que cumplen los requisitos.

No toca el hardware. Uso. python src/modelo/estudio_preliminar.py
Resultados en docs/requisitos/estudio_preliminar.json y figuras en docs/figuras/estudio_*.png
"""
import csv
import itertools
import json
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

RAIZ = Path(__file__).resolve().parents[2]
CSV = RAIZ / "docs" / "fase0_prueba_caso_c.csv"
OUT = RAIZ / "docs" / "requisitos" / "estudio_preliminar.json"
FIG = RAIZ / "docs" / "figuras"
NAVY, CIAN, NAR, GRIS = "#0F172A", "#0E7490", "#EA580C", "#94A3B8"
RNG = np.random.default_rng(7)

# ------------------------------------------------------------------ supuestos fisicos declarados
TA_AJUSTE = 25.0          # temperatura ambiente supuesta durante la prueba (no se mide)
P_REPOSO = 7.0            # W, potencia del paquete en reposo
RPM_REF = 2600.0          # RPM durante la prueba del caso C
EXP_RPM = 0.7             # R_disipador proporcional a (RPM_ref / RPM) ** 0.7 (conveccion forzada)
TJMAX = 100.0
UMBRAL_EVENTO = 98.0      # TBD-04, distancia a TjMax de 2 grados C o menos
RETARDO_ACT = 6.0         # s, retardo puro del actuador (efecto observado entre 8 y 12 s)
TAU_ACT = 6.0             # s, constante de tiempo del actuador


def leer_csv():
    filas = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    t0 = datetime.strptime(filas[0]["hora"], "%H:%M:%S")
    t = np.array([(datetime.strptime(f["hora"], "%H:%M:%S") - t0).total_seconds() for f in filas])
    T = np.array([float(f["T_pkg"].replace(",", ".")) for f in filas])
    P = np.array([float(f["P_pkg"].replace(",", ".")) for f in filas])
    L = np.array([float(f["limite"]) for f in filas])
    F = np.array([float(f["f_pcore"].replace(",", ".")) for f in filas])
    rpm = np.array([float(f["rpm"]) for f in filas])
    # instantes con la misma hora (resolucion de 1 s) se reparten
    for i in range(1, len(t)):
        if t[i] <= t[i - 1]:
            t[i] = t[i - 1] + 0.5
    return t, T, P, L, F, rpm


def r_dis(Rha, rpm):
    return Rha * (RPM_REF / max(rpm, 1500.0)) ** EXP_RPM


def simular_rc(par, t, P, Tj0, rpm, Ta=TA_AJUSTE, dt=0.25):
    Cj, Rjh, Ch, Rha, Th0 = par
    Tj, Th = Tj0, Th0
    out = np.empty(len(t))
    out[0] = Tj
    k = 0
    for i in range(1, len(t)):
        n = max(1, int(round((t[i] - t[i - 1]) / dt)))
        h = (t[i] - t[i - 1]) / n
        for _ in range(n):
            q = (Tj - Th) / Rjh
            Tj += h * (P[i - 1] - q) / Cj
            Th += h * (q - (Th - Ta) / r_dis(Rha, rpm[i - 1])) / Ch
        out[i] = Tj
    return out


def ajustar():
    t, T, P, L, F, rpm = leer_csv()
    # punto de reposo en frio (docs/fase0_sensores_extra.txt), 40 grados C con 6,6 W y 2100 RPM aprox
    def res(par):
        Cj, Rjh, Ch, Rha, Th0 = par
        r = simular_rc(par, t, P, T[0], rpm) - T
        reposo = TA_AJUSTE + 6.6 * (Rjh + r_dis(Rha, 2100.0)) - 40.0
        return np.concatenate([r, [3.0 * reposo]])
    # La capacidad del disipador se acota a valores fisicos de un portatil de 1,6 kg (disipador de cobre,
    # heatpipes y parte del chasis, de 80 a 800 J/K). Sin esa cota, 2,5 min de datos no bastan para
    # identificar la dinamica lenta y el ajuste la lleva al extremo.
    x0 = [15.0, 0.6, 300.0, 1.6, 48.0]
    lb = [1.0, 0.05, 80.0, 0.3, 30.0]
    ub = [200.0, 3.0, 800.0, 5.0, 60.0]
    sol = least_squares(res, x0, bounds=(lb, ub))
    Tsim = simular_rc(sol.x, t, P, T[0], rpm)
    rmse = float(np.sqrt(np.mean((Tsim - T) ** 2)))
    # relacion entre el limite y la potencia o la frecuencia (prueba caso C, fases de carga)
    c100 = (L == 100) & (P > 18)
    c60 = (L == 60) & (t > t[np.argmax(L == 60)] + 15)
    p100, p60 = P[c100].mean(), P[c60].mean()
    f100, f60 = F[c100].mean(), F[c60].mean()
    pend_p = (1 - (p60 - P_REPOSO) / (p100 - P_REPOSO)) / 40.0   # fraccion de potencia activa perdida por punto
    pend_f = (1 - f60 / f100) / 40.0
    return dict(par=sol.x.tolist(), rmse=rmse, t=t, T=T, Tsim=Tsim, P=P, L=L,
                p100=p100, p60=p60, f100=f100, f60=f60, pend_p=pend_p, pend_f=pend_f)


# ------------------------------------------------------------------ simulacion del activo y del gemelo
# Curva del ventilador y desfase de la temperatura de referencia. Por defecto son los supuestos de la primera
# version del estudio. Con el modelo recalibrado se usan los observados en el ensayo de carga larga.
CURVA_RPM = ([55, 72, 92], [2100, 2700, 5400])
OFFSET_TA = 0.0   # grados C que la temperatura de referencia efectiva supera al ambiente


def rpm_ec(Tj):
    """Curva del controlador embebido (supuesta o ajustada a lo observado)."""
    return float(np.interp(Tj, *CURVA_RPM))


def escenario(nombre, dur=600):
    t = np.arange(0, dur, 1.0)
    if nombre == "sostenida":       # carga sostenida de 45 W (potencia base del procesador, modo rendimiento)
        Pd = np.where(t >= 30, 45.0, P_REPOSO)
    elif nombre == "actual":        # modo actual del fabricante, limitado a unos 22 W
        Pd = np.where(t >= 30, 22.0, P_REPOSO)
    elif nombre == "picos":         # compilacion, 40 s a 45 W y 20 s a 10 W
        Pd = np.where((t >= 30) & (((t - 30) % 60) < 40), 45.0, 10.0)
    else:
        raise ValueError(nombre)
    return t, Pd


def simular(par, ap, nombre, Ta, gemelo=True, Tobj=85.0, margen=3.0, hist=3.0, intervalo=10.0, paso=10.0,
            Lmin=50.0, err_modelo=0.10, dt=0.5, horizonte=30.0):
    Cj, Rjh, Ch, Rha, Th0 = par
    t, Pd = escenario(nombre)
    Ta = Ta + OFFSET_TA                                 # temperatura de referencia efectiva
    rpm = float(CURVA_RPM[1][0])
    Tj = Ta + P_REPOSO * (Rjh + r_dis(Rha, rpm))      # reposo estacionario
    Th = Ta + P_REPOSO * r_dis(Rha, rpm)
    L_cmd, L_eff = 100.0, 100.0
    cola = []                      # retardo puro del actuador
    fw = False
    ult_cambio = -1e9
    # modelo interno del gemelo con error de parametros
    Cj_m, Rjh_m, Ch_m, Rha_m = Cj * (1 - err_modelo), Rjh * (1 + err_modelo), Ch * (1 - err_modelo), Rha * (1 + err_modelo)
    Th_m = Th
    reg = {k: [] for k in ("t", "Tj", "Tmed", "Tpred", "L", "P", "rpm", "perf", "fw")}
    eventos, en_evento, cambios = 0, False, 0
    Tpred = np.nan
    for i, ti in enumerate(t):
        # sensor (1 s), resolucion 1 grado C y ruido
        Tmed = float(np.round(Tj + RNG.normal(0, 0.3)))
        Pmed = None
        # actuador con retardo y primer orden
        cola.append(L_cmd)
        L_obj = cola[-int(RETARDO_ACT)] if len(cola) >= int(RETARDO_ACT) else 100.0
        g_ap = 1 - ap["pend_p"] * (100 - L_eff)
        perf = 1 - ap["pend_f"] * (100 - L_eff)
        if fw:
            g_ap *= 0.55
            perf *= 0.75
        P = P_REPOSO + (Pd[i] - P_REPOSO) * max(g_ap, 0.0)
        Pmed = P
        # gemelo, prediccion a 30 s con potencia y RPM constantes
        if gemelo:
            q = (Tmed - Th_m) / Rjh_m
            Th_m += 1.0 * (q - (Th_m - (25.0 + OFFSET_TA)) / r_dis(Rha_m, rpm)) / Ch_m
            a, b = Tmed, Th_m
            for _ in range(int(horizonte)):
                qq = (a - b) / Rjh_m
                a += (Pmed - qq) / Cj_m
                b += (qq - (b - (25.0 + OFFSET_TA)) / r_dis(Rha_m, rpm)) / Ch_m
            Tpred = a
            if ti - ult_cambio >= intervalo:
                if Tpred > Tobj - margen and L_cmd > Lmin:
                    L_cmd, ult_cambio, cambios = max(Lmin, L_cmd - paso), ti, cambios + 1
                elif Tpred < Tobj - margen - hist and L_cmd < 100:
                    L_cmd, ult_cambio, cambios = min(100.0, L_cmd + paso), ti, cambios + 1
        # integracion fisica durante 1 s
        n = int(1.0 / dt)
        for _ in range(n):
            L_eff += dt * (L_obj - L_eff) / TAU_ACT
            rpm += dt * (rpm_ec(Tj) - rpm) / 5.0
            q = (Tj - Th) / Rjh
            Tj += dt * (P - q) / Cj
            Th += dt * (q - (Th - Ta) / r_dis(Rha, rpm)) / Ch
        # throttling del firmware con histeresis
        if Tj >= TJMAX:
            fw = True
        elif Tj < TJMAX - 3:
            fw = False
        if Tj >= UMBRAL_EVENTO and not en_evento:
            eventos += 1
        en_evento = Tj >= UMBRAL_EVENTO
        for k, v in (("t", ti), ("Tj", Tj), ("Tmed", Tmed), ("Tpred", Tpred), ("L", L_eff), ("P", P), ("rpm", rpm), ("perf", perf), ("fw", fw)):
            reg[k].append(v)
    reg = {k: np.array(v) for k, v in reg.items()}
    carga = reg["t"] >= 30
    sobre = np.nonzero(reg["Tj"] >= UMBRAL_EVENTO)[0]
    m = dict(Tmax=float(reg["Tj"][carga].max()), eventos=int(eventos),
             t_primer_evento=float(reg["t"][sobre[0]] - 30) if len(sobre) else None,
             pct_bajo_obj=float(np.mean(reg["Tj"][carga] <= Tobj) * 100),
             perf=float(reg["perf"][carga].mean()), cambios=int(cambios), Lmin_alcanzado=float(reg["L"][carga].min()))
    return m, reg


def main():
    global CURVA_RPM, OFFSET_TA
    aj = ajustar()
    par_c = aj["par"]
    print("Ajuste caso C", [round(v, 3) for v in par_c], "RMSE", round(aj["rmse"], 2))
    # Si existe el ensayo de carga larga, la simulacion usa el modelo recalibrado con el, la curva de ventilador
    # observada y el desfase de la temperatura de referencia que estima el ajuste (calor de otras piezas del equipo).
    rec_f = RAIZ / "docs" / "ensayos" / "resultado_carga_larga.json"
    origen = "caso C"
    par = par_c
    if rec_f.exists() and "--caso-c" not in __import__("sys").argv:
        rc = json.loads(rec_f.read_text(encoding="utf-8"))["recalibrado"]
        par = [rc["Cj"], rc["Rjh"], rc["Ch"], rc["Rha_2600"], par_c[4]]
        OFFSET_TA = rc["Ta"] - TA_AJUSTE
        CURVA_RPM = ([50, 60, 80, 92], [2600, 4000, 4000, 5400])
        origen = "recalibrado con el ensayo de carga larga"
    Cj, Rjh, Ch, Rha, Th0 = par
    print("Modelo usado", origen, [round(v, 3) for v in par], "desfase", round(OFFSET_TA, 2))

    # figura del ajuste
    fig, ax = plt.subplots(figsize=(9, 3.6), dpi=170)
    ax.plot(aj["t"], aj["T"], "o", ms=3, color=GRIS, label="Medida (caso C)")
    ax.plot(aj["t"], aj["Tsim"], color=NAVY, lw=2, label=f"Modelo RC de dos nodos (RMSE {aj['rmse']:.2f} °C)")
    ax2 = ax.twinx()
    ax2.step(aj["t"], aj["P"], where="post", color=NAR, lw=1, alpha=0.6)
    ax2.set_ylabel("Potencia (W)", color=NAR)
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Temperatura del paquete (°C)")
    ax.legend(loc="lower center", fontsize=8, frameon=False)
    ax.spines[["top"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "estudio_ajuste_rc.png", facecolor="white")
    plt.close(fig)

    # linea base sin gemelo
    base = {}
    for esc, Ta in itertools.product(("sostenida", "picos", "actual"), (25.0, 32.0)):
        base[f"{esc}_{int(Ta)}"] = simular(par, aj, esc, Ta, gemelo=False)[0]

    # barrido de parametros del control
    rejilla = list(itertools.product((80.0, 85.0, 90.0), (0.0, 2.0, 4.0), (1.0, 3.0, 5.0), (5.0, 10.0, 20.0)))
    filas = []
    for Tobj, margen, hist, inter in rejilla:
        res = {}
        for esc, Ta, err in itertools.product(("sostenida", "picos"), (25.0, 32.0), (0.10, 0.25)):
            res[f"{esc}_{int(Ta)}_{err}"] = simular(par, aj, esc, Ta, Tobj=Tobj, margen=margen, hist=hist,
                                                    intervalo=inter, err_modelo=err)[0]
        ok = all(r["eventos"] == 0 and r["pct_bajo_obj"] >= 95 for r in res.values())
        perf = float(np.mean([r["perf"] for r in res.values()]))
        cambios = int(sum(r["cambios"] for r in res.values()))
        filas.append(dict(Tobj=Tobj, margen=margen, hist=hist, intervalo=inter, ok=ok, perf=perf, cambios=cambios,
                          Tmax=max(r["Tmax"] for r in res.values()), pct=min(r["pct_bajo_obj"] for r in res.values())))
    validas = [f for f in filas if f["ok"]]
    # Se exige ademas un colchon de al menos 8 grados C hasta el umbral de evento en el peor caso. Entre las que
    # cumplen se prefiere el mayor rendimiento y, a igualdad (diferencia menor de 0,5 puntos), menos cambios del limite.
    validas = [f for f in validas if f["Tmax"] <= UMBRAL_EVENTO - 8]
    mejor = max(f["perf"] for f in validas) if validas else 0
    elegida = sorted([f for f in validas if f["perf"] >= mejor - 0.005], key=lambda f: (f["cambios"], f["margen"]))[0] if validas else None
    print("Combinaciones validas", len(validas), "de", len(filas), "elegida", elegida)

    sel = dict(Tobj=elegida["Tobj"], margen=elegida["margen"], hist=elegida["hist"], intervalo=elegida["intervalo"])
    final = {}
    regs = {}
    for esc, Ta in itertools.product(("sostenida", "picos", "actual"), (25.0, 32.0)):
        m, reg = simular(par, aj, esc, Ta, **sel)
        final[f"{esc}_{int(Ta)}"] = m
        regs[f"{esc}_{int(Ta)}"] = reg

    # limite minimo necesario y perdida de rendimiento
    lmin_nec = min(m["Lmin_alcanzado"] for m in final.values())
    perdida = {k: (1 - final[k]["perf"] / base[k]["perf"]) * 100 for k in final}

    # sensibilidad de la deriva de la resistencia termica, aumento de temperatura a 22 W con R un 15 % mayor
    rpm_carga = 4000.0 if OFFSET_TA else 2700.0
    Rtot = Rjh + r_dis(Rha, rpm_carga)
    dT15 = 22.0 * 0.15 * r_dis(Rha, rpm_carga)

    # figura del escenario sostenido a 25 grados C, sin gemelo frente a con gemelo
    _, rb = simular(par, aj, "sostenida", 25.0, gemelo=False)
    rg = regs["sostenida_25"]
    fig, axs = plt.subplots(2, 1, figsize=(9, 5.6), dpi=170, sharex=True, gridspec_kw=dict(height_ratios=[2.2, 1]))
    axs[0].axhline(UMBRAL_EVENTO, color="#B91C1C", lw=0.8, ls=":")
    axs[0].text(5, UMBRAL_EVENTO + 0.6, "umbral de evento (TjMax menos 2 °C)", fontsize=7, color="#B91C1C")
    axs[0].axhline(sel["Tobj"], color=CIAN, lw=0.8, ls="--")
    axs[0].text(5, sel["Tobj"] + 0.6, f"temperatura objetivo {sel['Tobj']:.0f} °C", fontsize=7, color=CIAN)
    axs[0].plot(rb["t"], rb["Tj"], color=GRIS, lw=1.6, label="Sin gemelo (firmware de fábrica)")
    axs[0].plot(rg["t"], rg["Tj"], color=NAVY, lw=1.8, label="Con gemelo")
    axs[0].plot(rg["t"], rg["Tpred"], color=NAR, lw=0.9, alpha=0.8, label="Predicción del gemelo a 30 s")
    axs[0].set_ylabel("Temperatura (°C)")
    axs[0].legend(fontsize=7.5, frameon=False, loc="lower right")
    axs[1].plot(rg["t"], rg["L"], color=NAR, lw=1.6, label="Límite aplicado por el gemelo")
    axs[1].set_ylabel("Límite (%)")
    axs[1].set_xlabel("Tiempo (s)")
    axs[1].set_ylim(40, 105)
    for a in axs:
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "estudio_lazo_sostenida.png", facecolor="white")
    plt.close(fig)

    salida = dict(
        fecha="2026-11-18",
        supuestos=dict(Ta_ajuste=TA_AJUSTE, P_reposo=P_REPOSO, exponente_rpm=EXP_RPM, retardo_actuador_s=RETARDO_ACT,
                       tau_actuador_s=TAU_ACT, error_modelo_interno=0.10, sensor="1 °C de resolución y ruido de 0,3 °C",
                       curva_ventilador=("2600 RPM hasta 50 °C, 4000 entre 60 y 80 °C y 5400 a 92 °C, según el ensayo de carga larga"
                                         if OFFSET_TA else "2100 RPM hasta 55 °C, 2700 a 72 °C y 5400 a 92 °C"),
                       throttling_firmware="potencia al 55 % al llegar a 100 °C, hasta bajar de 97 °C"),
        ajuste=dict(Cj=par_c[0], Rjh=par_c[1], Ch=par_c[2], Rha_2600=par_c[3], Th0=par_c[4], rmse=aj["rmse"],
                    tau_chip_s=par_c[0] * par_c[1], tau_disipador_s=par_c[2] * (par_c[1] + par_c[3]),
                    pend_potencia=aj["pend_p"], pend_frecuencia=aj["pend_f"]),
        modelo_simulacion=dict(origen=origen, Cj=Cj, Rjh=Rjh, Ch=Ch, Rha_2600=Rha, desfase_Ta=OFFSET_TA,
                               tau_chip_s=Cj * Rjh, tau_disipador_s=Ch * (Rjh + Rha), Rtot_carga=Rtot,
                               T_estacionaria_22W_25C=25.0 + OFFSET_TA + 22.0 * Rtot),
        linea_base=base, eleccion=elegida, resultado=final, limite_minimo_alcanzado=lmin_nec,
        perdida_rendimiento_pct=perdida, deriva_R15_dT_22W=dT15,
        barrido=dict(combinaciones=len(filas), validas=len(validas)),
    )
    OUT.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: salida[k] for k in ("ajuste", "eleccion", "limite_minimo_alcanzado", "perdida_rendimiento_pct", "deriva_R15_dT_22W")}, indent=1, ensure_ascii=False))
    print("Linea base", json.dumps(base, indent=1))
    print("Con gemelo", json.dumps(final, indent=1))


if __name__ == "__main__":
    main()
