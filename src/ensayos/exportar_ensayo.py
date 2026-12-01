"""Exporta un ensayo por escalones desde el historian y lo resume por fases.

Lee el fichero de fases que deja ensayo_escalones.py, consulta en InfluxDB la telemetría de esa ventana, la deja en
una tabla de 1 s con la fase de cada instante (data/ensayos/escalones_<sello>.csv) y genera un resumen por fase y una
figura (docs/figuras/ensayo_escalones.png).
Uso. .venv\\Scripts\\python.exe src\\ensayos\\exportar_ensayo.py [ruta del fichero de fases] [--sin-figura]
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from influxdb_client import InfluxDBClient

RAIZ = Path(__file__).resolve().parents[2]
env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
TAGS = ["PC1.CPU.temperature", "PC1.CPU.temperature.max", "PC1.CPU.tjmax.distance", "PC1.CPU.power", "PC1.CPU.load",
        "PC1.CPU.clock.pcore", "PC1.FAN1.rpm", "PC1.SSD1.temperature", "PC1.RAM2.temperature", "PC1.POWER.source"]
NAVY, CIAN, NAR, GRIS = "#0F172A", "#0E7490", "#EA580C", "#94A3B8"


def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    fases_f = Path(args[0]) if args else sorted((RAIZ / "data" / "ensayos").glob("escalones_*_fases.csv"))[-1]
    fases = pd.read_csv(fases_f, parse_dates=["ts_utc"])
    ini, fin = fases.ts_utc.min(), fases.ts_utc.max()
    filtro = " or ".join(f'r.t == "{t}"' for t in TAGS)
    consulta = f'''from(bucket: "{env["INFLUX_BUCKET"]}")
      |> range(start: {ini.isoformat()}, stop: {(fin + pd.Timedelta(seconds=2)).isoformat()})
      |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.src == "real" and ({filtro}))
      |> keep(columns: ["_time", "_value", "t"])'''
    with InfluxDBClient(url=env["INFLUX_URL"], token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        df = c.query_api().query_data_frame(consulta)
    if isinstance(df, list):
        df = pd.concat(df)
    ancho = df.pivot_table(index="_time", columns="t", values="_value").sort_index()
    ancho = ancho.resample("1s").mean().ffill()
    ancho["fase"] = pd.Series(fases.fase.values, index=fases.ts_utc).reindex(ancho.index, method="ffill")
    ancho.index.name = "ts_utc"
    sello = fases_f.stem.replace("_fases", "")
    out_csv = fases_f.with_name(f"{sello}.csv")
    ancho.to_csv(out_csv)
    resumen = {}
    for fase, g in ancho.groupby("fase", sort=False):
        final = g.tail(60)
        resumen[fase] = dict(segundos=len(g), carga_media=round(g["PC1.CPU.load"].mean(), 1),
                             P_media=round(g["PC1.CPU.power"].mean(), 2), T_inicio=g["PC1.CPU.temperature"].iloc[0],
                             T_ultimo_minuto=round(final["PC1.CPU.temperature"].mean(), 1), T_max=g["PC1.CPU.temperature"].max(),
                             rpm_ultimo_minuto=round(final["PC1.FAN1.rpm"].mean(), 0), f_media=round(g["PC1.CPU.clock.pcore"].mean(), 0))
    (out_csv.with_suffix(".json")).write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(ancho)} s exportados en {out_csv}")
    for f, r in resumen.items():
        print(f"{f:18s} {r}")
    if "--sin-figura" in sys.argv:
        return
    m = (ancho.index - ancho.index[0]).total_seconds() / 60
    fig, axs = plt.subplots(3, 1, figsize=(10, 7.2), dpi=170, sharex=True, gridspec_kw=dict(height_ratios=[2.2, 1.2, 1]))
    axs[0].plot(m, ancho["PC1.CPU.temperature"], color=NAVY, lw=1.2, label="Temperatura del paquete")
    axs[0].plot(m, ancho["PC1.SSD1.temperature"], color=CIAN, lw=1, label="SSD")
    axs[0].plot(m, ancho["PC1.RAM2.temperature"], color=GRIS, lw=1, label="Memoria SODIMM")
    axs[0].set_ylabel("Temperatura (°C)")
    axs[0].legend(fontsize=7.5, frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.01))
    axs[0].set_ylim(30, 100)
    axs[1].plot(m, ancho["PC1.CPU.power"], color=NAR, lw=0.9)
    axs[1].set_ylabel("Potencia (W)")
    ax2 = axs[1].twinx()
    ax2.plot(m, ancho["PC1.CPU.load"], color=GRIS, lw=0.7, alpha=0.7)
    ax2.set_ylabel("Carga (%)", color=GRIS)
    axs[2].plot(m, ancho["PC1.FAN1.rpm"], color=CIAN, lw=1.2)
    axs[2].set_ylabel("RPM")
    axs[2].set_xlabel("Tiempo (min)")
    cambios = ancho["fase"].ne(ancho["fase"].shift())
    for t0, f in zip(m[cambios.values], ancho["fase"][cambios]):
        if str(f).startswith("carga") and sello.startswith("escalones"):
            axs[0].text(t0 + 0.2, 98.5, "carga " + str(f).replace("carga_", "") + " %", fontsize=7.5, color=NAR, va="top", weight="bold")
        for a in axs:
            a.axvline(t0, color="#e2e8f0", lw=0.8, zorder=0)
    for a in axs:
        a.spines[["top"]].set_visible(False)
    fig.tight_layout()
    nombre_fig = "ensayo_escalones.png" if sello.startswith("escalones") else f"ensayo_{sello.rsplit('_', 2)[0]}.png"
    fig.savefig(RAIZ / "docs" / "figuras" / nombre_fig, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
