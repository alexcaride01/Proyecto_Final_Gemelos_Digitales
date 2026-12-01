"""Validación de MOD-001 con datos no usados al calibrar.

Para cada conjunto ejecuta el predictor segundo a segundo como lo haría el gemelo en vivo y lo compara con la
persistencia y con la extrapolación lineal de los últimos 10 s. También ejecuta variantes del modelo para ver qué
aporta cada pieza (circuito solo, con observador, con ventilador, completo y el circuito de dos nodos anterior).

Métricas
- Error absoluto medio a 30 y 60 s en todos los instantes y percentil 95.
- Transitorios (REQ-0021). Instantes en que la temperatura real cambia 3 °C o más en los 30 s siguientes, sin contar
  aquellos en que la carga de la CPU cambia en ese intervalo (cambio de 15 puntos o más en la media de 5 s), porque
  ningún predictor puede conocer de antemano lo que va a hacer el usuario.
- Anticipación. Episodios en que la temperatura llega a 88 °C o más y si el gemelo lo había previsto (T30 de 88 °C
  o más, o freno del firmware previsto) entre 30 y 5 s antes. Falsas alarmas, previsiones de 88 °C o más sin que la
  temperatura real llegue a 88 °C en los 35 s siguientes.

Uso. .venv\\Scripts\\python.exe src\\modelo\\validar_mod001.py [--version v1.0] [--uso INICIO FIN] (UTC ISO)
Resultados en modelos/MOD-001/<versión>/validacion.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc  # noqa: E402

RAIZ = rc.RAIZ
UMBRAL_ANTICIPAR = 88.0
TAGS = {"PC1.CPU.temperature": "T", "PC1.CPU.power": "P", "PC1.FAN1.rpm": "rpm", "PC1.CPU.load": "carga",
        "PC1.CPU.clock.pcore": "f", "PC1.POWER.source": "ac"}


def env():
    return dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines()
                if "=" in l and not l.startswith("#"))


def exportar_historian(inicio, fin, ruta, excluir=()):
    """Exporta del historian una ventana de telemetría real en el formato de los ensayos (1 s)."""
    from influxdb_client import InfluxDBClient
    e = env()
    filtro = " or ".join(f'r.t == "{t}"' for t in TAGS)
    q = f'''from(bucket: "{e["INFLUX_BUCKET"]}")
      |> range(start: {inicio}, stop: {fin})
      |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.src == "real" and ({filtro}))
      |> keep(columns: ["_time", "_value", "t"])'''
    with InfluxDBClient(url=e["INFLUX_URL"], token=e["INFLUX_TOKEN"], org=e["INFLUX_ORG"], timeout=120_000) as c:
        df = c.query_api().query_data_frame(q)
    if isinstance(df, list):
        df = pd.concat(df)
    ancho = df.pivot_table(index="_time", columns="t", values="_value").sort_index().resample("1s").mean()
    for a, b in excluir:
        ancho.loc[pd.Timestamp(a):pd.Timestamp(b)] = np.nan
    ancho.index.name = "ts_utc"
    ancho["fase"] = ""
    ancho.to_csv(ruta)
    return ruta


def segmentos(df, minimo=300):
    """Trozos continuos con datos (los huecos largos del historian cortan la serie)."""
    ok = df[["T", "P", "rpm"]].notna().all(axis=1).values
    cortes = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    return [df.iloc[i:j].reset_index(drop=True) for i, j in zip(cortes[::2], cortes[1::2]) if j - i >= minimo]


def cargar_crudo(ruta):
    """Como rc.cargar_ensayo pero sin rellenar huecos largos (para el uso diario)."""
    d = pd.read_csv(ruta, parse_dates=["ts_utc"])
    out = pd.DataFrame({"t": np.arange(len(d), dtype=float)})
    for tag, nombre in TAGS.items():
        if tag in d:
            out[nombre] = d[tag].interpolate(limit=5).values
    out["fase"] = ""
    return out


def evaluar(df, s):
    T = df["T"].values
    n = len(T)
    r = {}
    for h in (30, 60):
        real = np.r_[T[h:], [np.nan] * h]
        pend = np.r_[[np.nan] * 10, (T[10:] - T[:-10]) / 10]
        pred = s[f"T{h}"].values
        pers, lin = T, T + pend * h
        m = ~np.isnan(real) & ~np.isnan(lin)
        m[:30] = False
        carga = pd.Series(df["carga"].values if "carga" in df else np.zeros(n)).rolling(5, min_periods=1).mean().values
        cambio = np.array([np.nanmax(np.abs(carga[i:i + h + 1] - carga[i])) if i + h < n else np.nan for i in range(n)])
        tr = m & (np.abs(real - pers) >= 3) & (cambio < 15)
        mae = lambda x, mm: float(np.mean(np.abs(x[mm] - real[mm]))) if mm.any() else None  # noqa: E731
        r[f"h{h}"] = dict(n=int(m.sum()), mae_modelo=mae(pred, m), mae_persistencia=mae(pers, m), mae_lineal=mae(lin, m),
                          p95_modelo=float(np.percentile(np.abs(pred[m] - real[m]), 95)), sesgo_modelo=float(np.mean(pred[m] - real[m])),
                          n_transitorios=int(tr.sum()), mae_modelo_transitorios=mae(pred, tr),
                          mae_persistencia_transitorios=mae(pers, tr), mae_lineal_transitorios=mae(lin, tr),
                          n_cambio_carga=int((m & (cambio >= 15)).sum()))
    # anticipación de temperaturas altas
    alto = T >= UMBRAL_ANTICIPAR
    inicios = [i for i in range(1, n) if alto[i] and not alto[max(0, i - 60):i].any()]
    aviso = (s.T30.values >= UMBRAL_ANTICIPAR) | s.throttling.values.astype(bool)
    previstos = [i for i in inicios if aviso[max(0, i - 30):max(0, i - 4)].any()]
    falsas = 0
    i = 0
    while i < n:
        if aviso[i] and not alto[i]:
            if not alto[i:i + 36].any():
                falsas += 1
                i += 36
                continue
        i += 1
    antel = [i - next(j for j in range(max(0, i - 30), i) if aviso[j]) for i in previstos]
    r["anticipacion"] = dict(episodios=len(inicios), previstos=len(previstos), falsas_alarmas=falsas,
                             antelacion_media_s=float(np.mean(antel)) if antel else None,
                             T_max=float(np.nanmax(T)), segundos=int(n))
    return r


VARIANTES = {
    "completo": {},
    "sin_politica": dict(politica=False),
    "sin_ventilador": dict(ventilador=False),
    "solo_circuito": dict(politica=False, ventilador=False, observador=False),
}


def main():
    version = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else None
    p = rc.Parametros.cargar(version)
    dir_v = rc.DIR_MODELO / p.version
    cal = json.loads((dir_v / "calibracion.json").read_text(encoding="utf-8"))
    p2 = p.copia(nodos=2, **{k: v for k, v in cal["dos_nodos"].items() if k != "rmse_simulacion_libre"})

    conjuntos = {
        "escalones (calibración)": ("calibracion", RAIZ / "data" / "ensayos" / "escalones_20261122_1447.csv"),
        "carga larga 18/11": ("validacion", RAIZ / "data" / "ensayos" / "carga_larga_20261118_1619.csv"),
        "caso C, fase 0": ("validacion", RAIZ / "docs" / "fase0_prueba_caso_c.csv"),
    }
    for f in sorted((RAIZ / "data" / "ensayos").glob("variable_*.csv")):
        if not f.stem.endswith("_fases"):
            etiqueta = f.stem[9:].split("_")[0]
            conjuntos["carga variable " + etiqueta.upper().replace("CORTE", " cortado")] = ("validacion", f)
    if "--uso" in sys.argv:
        a, b = sys.argv[sys.argv.index("--uso") + 1:sys.argv.index("--uso") + 3]
        ruta = RAIZ / "data" / "ensayos" / f"uso_{a[:10].replace('-', '')}.csv"
        excl = [("2026-11-22T13:47:00Z", "2026-11-22T14:43:00Z")] + \
               [(pd.read_csv(f).ts_utc.min(), pd.read_csv(f).ts_utc.max()) for f in (RAIZ / "data" / "ensayos").glob("variable_*_fases.csv")]
        exportar_historian(a, b, ruta, excl)
        print("uso exportado en", ruta)
    for f in sorted((RAIZ / "data" / "ensayos").glob("uso_*.csv")):
        conjuntos[f"uso diario {f.stem[4:]}"] = ("validacion", f)

    res = dict(version=p.version, umbral_anticipacion=UMBRAL_ANTICIPAR, conjuntos={})
    for nombre, (rol, ruta) in conjuntos.items():
        if nombre.startswith("uso"):
            trozos = segmentos(cargar_crudo(ruta))
        else:
            trozos = [rc.cargar_ensayo(ruta)]
        if not trozos:
            continue
        r = dict(rol=rol, fichero=str(ruta.relative_to(RAIZ)), segundos=int(sum(len(t) for t in trozos)), variantes={})
        variantes = dict(VARIANTES, dos_nodos=None)
        for var, op in variantes.items():
            sal = [rc.predecir_serie(p2 if var == "dos_nodos" else p, t, **(op or {})) for t in trozos]
            if len(trozos) == 1:
                ev = evaluar(trozos[0], sal[0])
            else:   # se evalúa cada trozo y se juntan los errores ponderando por instantes
                evs = [evaluar(t, s) for t, s in zip(trozos, sal)]
                ev = combinar(evs)
            r["variantes"][var] = ev
            h = ev["h30"]
            print(f"{nombre:28s} {var:15s} MAE30 {h['mae_modelo']:.2f} pers {h['mae_persistencia']:.2f} lin {h['mae_lineal']:.2f} | "
                  f"trans {h['n_transitorios']:4d} {fmt(h['mae_modelo_transitorios'])} pers {fmt(h['mae_persistencia_transitorios'])} "
                  f"lin {fmt(h['mae_lineal_transitorios'])} | MAE60 {ev['h60']['mae_modelo']:.2f} pers {ev['h60']['mae_persistencia']:.2f} | "
                  f"antic {ev['anticipacion']['previstos']}/{ev['anticipacion']['episodios']} falsas {ev['anticipacion']['falsas_alarmas']}", flush=True)
        res["conjuntos"][nombre] = r
    (dir_v / "validacion.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("guardado en", dir_v / "validacion.json")


def fmt(x):
    return "  -  " if x is None else f"{x:5.2f}"


def combinar(evs):
    out = {}
    for h in ("h30", "h60"):
        n = sum(e[h]["n"] for e in evs)
        nt = sum(e[h]["n_transitorios"] for e in evs)
        d = dict(n=n, n_transitorios=nt, n_cambio_carga=sum(e[h]["n_cambio_carga"] for e in evs),
                 p95_modelo=max(e[h]["p95_modelo"] for e in evs))
        for k in ("mae_modelo", "mae_persistencia", "mae_lineal", "sesgo_modelo"):
            d[k] = sum(e[h][k] * e[h]["n"] for e in evs) / n
        for k in ("mae_modelo_transitorios", "mae_persistencia_transitorios", "mae_lineal_transitorios"):
            d[k] = sum((e[h][k] or 0) * e[h]["n_transitorios"] for e in evs) / nt if nt else None
        out[h] = d
    a = [e["anticipacion"] for e in evs]
    ant = [x["antelacion_media_s"] * x["previstos"] for x in a if x["antelacion_media_s"] is not None]
    prev = sum(x["previstos"] for x in a)
    out["anticipacion"] = dict(episodios=sum(x["episodios"] for x in a), previstos=prev,
                               falsas_alarmas=sum(x["falsas_alarmas"] for x in a),
                               antelacion_media_s=sum(ant) / prev if prev else None,
                               T_max=max(x["T_max"] for x in a), segundos=sum(x["segundos"] for x in a))
    return out


if __name__ == "__main__":
    main()
