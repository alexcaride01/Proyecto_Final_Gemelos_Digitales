"""Validacion del modelo termico con el ensayo de carga larga (datos no usados en la calibracion).

1. Validacion. El modelo calibrado con la prueba corta del caso C (docs/requisitos/estudio_preliminar.json)
   se compara con el ensayo de carga larga en simulacion libre y en prediccion a 30 s, frente a la persistencia
   y a la extrapolacion lineal (REQ-0021).
2. Recalibracion. Se vuelve a ajustar el modelo con los datos del ensayo, que ya permiten identificar la
   dinamica lenta del disipador, y se comprueba al reves contra la prueba del caso C.

Uso. python src/modelo/validar_ensayo.py [ruta del csv]   (por defecto el ensayo mas reciente de data/ensayos)
"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estudio_preliminar as EP  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
FIG = RAIZ / "docs" / "figuras"
OUT = RAIZ / "docs" / "ensayos" / "resultado_carga_larga.json"
NAVY, CIAN, NAR, GRIS = "#0F172A", "#0E7490", "#EA580C", "#94A3B8"
H = 30  # horizonte de prediccion en s


def num(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return np.nan


def leer(ruta):
    filas = list(csv.DictReader(open(ruta, encoding="utf-8-sig")))
    t0 = datetime.fromisoformat(filas[0]["ts_utc"].replace("Z", "+00:00")[:26] + "+00:00")
    t = np.array([(datetime.fromisoformat(f["ts_utc"].replace("Z", "+00:00")[:26] + "+00:00") - t0).total_seconds() for f in filas])
    d = {k: np.array([num(f[k]) for f in filas]) for k in ("T_pkg", "T_max", "dist_tjmax_min", "P_pkg", "f_pcore", "rpm", "T_ssd", "T_ram", "carga")}
    d["t"] = t
    d["fase"] = np.array([f["fase"] for f in filas])
    d["ac"] = np.array([num(f["ac"]) for f in filas])
    d["modo"] = [f["modo"] for f in filas]
    # el sensor de RPM puede fallar alguna lectura, se mantiene el ultimo valor valido
    rpm = d["rpm"]
    for i in range(len(rpm)):
        if not np.isfinite(rpm[i]):
            rpm[i] = rpm[i - 1] if i else 2600.0
    return d


def simular_libre(par, t, P, rpm, T0, Ta=EP.TA_AJUSTE, dt=0.25, Th0=None):
    Cj, Rjh, Ch, Rha = par[:4]
    Tj = T0
    Th = Th0 if Th0 is not None else T0 - P[0] * Rjh
    out = np.empty(len(t))
    out[0] = Tj
    for i in range(1, len(t)):
        n = max(1, int(round((t[i] - t[i - 1]) / dt)))
        h = (t[i] - t[i - 1]) / n
        for _ in range(n):
            q = (Tj - Th) / Rjh
            Tj += h * (P[i - 1] - q) / Cj
            Th += h * (q - (Th - Ta) / EP.r_dis(Rha, rpm[i - 1])) / Ch
        out[i] = Tj
    return out


def predicciones(par, d, Ta=EP.TA_AJUSTE):
    """Prediccion a H s como la haria el gemelo, con la potencia y las RPM del instante constantes."""
    Cj, Rjh, Ch, Rha = par[:4]
    t, T, P, rpm = d["t"], d["T_pkg"], d["P_pkg"], d["rpm"]
    Th = T[0] - P[0] * Rjh
    pred, pers, lin, real = [], [], [], []
    for i in range(1, len(t)):
        dt = t[i] - t[i - 1]
        Th += dt * ((T[i] - Th) / Rjh - (Th - Ta) / EP.r_dis(Rha, rpm[i])) / Ch    # observador del disipador
        j = np.searchsorted(t, t[i] + H)
        if j >= len(t) or abs(t[j] - (t[i] + H)) > 1.5 or i < 10:
            continue
        a, b = T[i], Th
        for _ in range(H * 2):
            q = (a - b) / Rjh
            a += 0.5 * (P[i] - q) / Cj
            b += 0.5 * (q - (b - Ta) / EP.r_dis(Rha, rpm[i])) / Ch
        k = np.searchsorted(t, t[i] - 10)
        pend = (T[i] - T[k]) / max(t[i] - t[k], 1e-6)
        pred.append(a); pers.append(T[i]); lin.append(T[i] + pend * H); real.append(T[j])
    pred, pers, lin, real = map(np.array, (pred, pers, lin, real))
    mae = lambda x, m=slice(None): float(np.mean(np.abs(x[m] - real[m])))
    # transitorios, instantes en que la temperatura cambia 3 grados C o mas en los 30 s siguientes,
    # que son los que importan para anticipar el throttling
    tr = np.abs(real - pers) >= 3
    return dict(mae_modelo=mae(pred), mae_persistencia=mae(pers), mae_lineal=mae(lin), n=int(len(real)),
                p95_modelo=float(np.percentile(np.abs(pred - real), 95)),
                n_transitorios=int(tr.sum()), mae_modelo_transitorios=mae(pred, tr),
                mae_persistencia_transitorios=mae(pers, tr), mae_lineal_transitorios=mae(lin, tr),
                mae_modelo_estable=mae(pred, ~tr), mae_persistencia_estable=mae(pers, ~tr))


def recalibrar(d):
    t, T, P, rpm = d["t"], d["T_pkg"], d["P_pkg"], d["rpm"]

    def res(x):
        return simular_libre(x[:4], t, P, rpm, T[0], Ta=x[4]) - T
    x0 = [11.0, 1.2, 300.0, 0.9, 25.0]
    sol = least_squares(res, x0, bounds=([1, 0.05, 30, 0.2, 15], [200, 3, 3000, 5, 35]))
    rmse = float(np.sqrt(np.mean(res(sol.x) ** 2)))
    return sol.x, rmse


def main():
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((RAIZ / "data" / "ensayos").glob("carga_larga_*.csv"))[-1]
    d = leer(ruta)
    est = json.loads((RAIZ / "docs" / "requisitos" / "estudio_preliminar.json").read_text(encoding="utf-8"))
    a = est["ajuste"]
    par_c = [a["Cj"], a["Rjh"], a["Ch"], a["Rha_2600"]]
    carga = d["fase"] == "carga"

    # 1. validacion con el modelo del caso C
    sim_c = simular_libre(par_c, d["t"], d["P_pkg"], d["rpm"], d["T_pkg"][0])
    rmse_c = float(np.sqrt(np.mean((sim_c - d["T_pkg"]) ** 2)))
    pr_c = predicciones(par_c, d)

    # 2. recalibracion con el ensayo
    x, rmse_r = recalibrar(d)
    par_r, Ta_r = list(x[:4]), float(x[4])
    sim_r = simular_libre(par_r, d["t"], d["P_pkg"], d["rpm"], d["T_pkg"][0], Ta=Ta_r)
    pr_r = predicciones(par_r, d, Ta=Ta_r)
    # comprobacion inversa contra la prueba del caso C
    tc, Tc, Pc, Lc, Fc, rpmc = EP.leer_csv()
    sim_inv = simular_libre(par_r, tc, Pc, rpmc, Tc[0], Ta=Ta_r, Th0=a["Th0"])
    rmse_inv = float(np.sqrt(np.mean((sim_inv - Tc) ** 2)))
    Rtot_r = par_r[1] + EP.r_dis(par_r[3], float(np.nanmean(d["rpm"][carga])))

    res = dict(
        csv=str(ruta.relative_to(RAIZ)), muestras=int(len(d["t"])), duracion_s=float(d["t"][-1]),
        cargador_todo_el_ensayo=bool(np.all(d["ac"] == 1)), modos=sorted(set(d["modo"])),
        carga=dict(Tmax_paquete=float(np.nanmax(d["T_pkg"][carga])), Tmax_nucleo=float(np.nanmax(d["T_max"][carga])),
                   dist_min_tjmax=float(np.nanmin(d["dist_tjmax_min"][carga])),
                   P_media=float(np.nanmean(d["P_pkg"][carga])), P_ultimos_60s=float(np.nanmean(d["P_pkg"][carga][-60:])),
                   P_max=float(np.nanmax(d["P_pkg"][carga])), f_media=float(np.nanmean(d["f_pcore"][carga])),
                   rpm_max=float(np.nanmax(d["rpm"][carga])), T_ssd_max=float(np.nanmax(d["T_ssd"])), T_ram_max=float(np.nanmax(d["T_ram"])),
                   T_final=float(d["T_pkg"][carga][-1]), carga_media=float(np.nanmean(d["carga"][carga]))),
        validacion_modelo_caso_c=dict(rmse_simulacion_libre=rmse_c, **pr_c),
        recalibrado=dict(Cj=par_r[0], Rjh=par_r[1], Ch=par_r[2], Rha_2600=par_r[3], Ta=Ta_r, rmse=rmse_r,
                         tau_disipador_s=par_r[2] * (par_r[1] + par_r[3]), Rtot_carga=Rtot_r,
                         rmse_inverso_caso_c=rmse_inv, **{f"pred_{k}": v for k, v in pr_r.items()}),
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))

    # figura del ensayo
    fig, axs = plt.subplots(2, 1, figsize=(9.5, 6.2), dpi=170, sharex=True, gridspec_kw=dict(height_ratios=[2.3, 1]))
    m = d["t"] / 60
    axs[0].plot(m, d["T_pkg"], ".", ms=2.2, color=GRIS, label="Medida")
    axs[0].plot(m, sim_c, color=NAR, lw=1.5, label=f"Modelo del caso C, sin reajustar (RMSE {rmse_c:.1f} °C)".replace(".", ","))
    axs[0].plot(m, sim_r, color=NAVY, lw=1.8, label=f"Modelo recalibrado con el ensayo (RMSE {rmse_r:.1f} °C)".replace(".", ","))
    axs[0].axhline(90, color=CIAN, lw=0.8, ls="--")
    axs[0].text(0.1, 90.6, "temperatura objetivo 90 °C", fontsize=7, color=CIAN)
    axs[0].set_ylabel("Temperatura del paquete (°C)")
    axs[0].legend(fontsize=7.5, frameon=False, loc="lower right")
    axs[1].plot(m, d["P_pkg"], color=NAR, lw=1)
    axs[1].set_ylabel("Potencia (W)")
    ax2 = axs[1].twinx()
    ax2.plot(m, d["rpm"], color=CIAN, lw=1)
    ax2.set_ylabel("RPM", color=CIAN)
    axs[1].set_xlabel("Tiempo (min)")
    for ax in axs:
        ax.spines[["top"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "ensayo_carga_larga.png", facecolor="white")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.0, 3.2), dpi=170)
    etiquetas = ["Persistencia", "Extrapolación lineal", "Modelo del caso C", "Modelo recalibrado"]
    colores = [GRIS, "#CBD5E1", NAR, NAVY]
    grupos = [("Todos los instantes", ["mae_persistencia", "mae_lineal", "mae_modelo", "mae_modelo"]),
              (f"Transitorios ({pr_c['n_transitorios']} instantes)", ["mae_persistencia_transitorios", "mae_lineal_transitorios",
                                                                      "mae_modelo_transitorios", "mae_modelo_transitorios"])]
    w = 0.2
    for g, (nombre, claves) in enumerate(grupos):
        for k, (et, clave, col) in enumerate(zip(etiquetas, claves, colores)):
            v = (pr_r if k == 3 else pr_c)[clave]
            x = g + (k - 1.5) * w
            ax.bar(x, v, w * 0.92, color=col, label=et if g == 0 else None)
            ax.text(x, v + 0.08, f"{v:.1f}".replace(".", ","), ha="center", fontsize=7.2)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([n for n, _ in grupos], fontsize=8)
    ax.axhline(3, color="#B91C1C", lw=1, ls=":")
    ax.text(1.45, 3.1, "REQ-0021, 3 °C", fontsize=7, color="#B91C1C", ha="right")
    ax.set_ylabel("Error absoluto medio a 30 s (°C)", fontsize=8)
    ax.legend(fontsize=7, frameon=False, ncol=2, loc="upper left")
    ax.tick_params(labelsize=7.5)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "ensayo_error_prediccion.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
