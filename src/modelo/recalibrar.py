"""Recalibración automática de MOD-001 con los datos de uso real, con aprobación humana (02/12/2026).

Una vez por semana (o a petición del administrador) toma del historian los últimos días de uso real con carga,
reajusta pocos parámetros a partir de la versión en servicio y valida la versión candidata con datos que no ha usado
para ajustarla. El gemelo NUNCA adopta la candidata por su cuenta. Si mejora, la deja en modelos/MOD-001/candidatas y
avisa, y el administrador la aprueba o la descarta en el cuadro de mando con su PIN.

1. Datos. Telemetría real de 1 s de los últimos --dias días, cortada en tramos continuos de 10 min o más con carga
   (alguna muestra con la CPU al 40 % o más). Los más antiguos ajustan y el tercio más reciente valida.
2. Ajuste. Mínimos cuadrados sobre la simulación libre del circuito con la potencia y las RPM medidas. Solo se ajustan la
   temperatura de referencia Ta (±5 °C) y las resistencias Rsh y Rha (±30 %), que son las que cambian con el polvo, la
   pasta térmica, la superficie de apoyo o la estación del año. Capacidades, política de turbo y observador no se tocan.
3. Validación. El predictor completo, segundo a segundo como en vivo, en los tramos de validación y en el ensayo V2
   del 22/11 (conjunto de referencia), con la métrica de REQ-0021 (error a 30 s en los transitorios).
4. Criterio. La candidata se propone si en los tramos recientes mejora el error en transitorios al menos 0,1 °C, lo deja
   por debajo de 3 °C (REQ-0021) y no empeora más de 0,2 °C el conjunto de referencia, con 50 transitorios como mínimo.

Uso. .venv\\Scripts\\python.exe src\\modelo\\recalibrar.py [--dias 7]
Deja el informe en modelos/MOD-001/candidatas/ultimo_informe.json y, si hay candidata, su carpeta con params.json.
"""
import argparse
import json
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import warnings

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rc  # noqa: E402
import validar_mod001 as V  # noqa: E402

RAIZ = rc.RAIZ
DIR_MODELO = RAIZ / "modelos" / "MOD-001"
CANDIDATAS = DIR_MODELO / "candidatas"
REFERENCIA = "variable_v2_*.csv"
LIBRES = ("Ta", "Rsh", "Rha")
MEJORA_MIN, EMPEORA_MAX, REQ_0021, MIN_TRANSITORIOS = 0.10, 0.20, 3.0, 50
MAX_AJUSTE_S = 6 * 3600          # como mucho 6 h de datos para el ajuste, para que tarde poco


def tramos_con_carga(df, minimo=600, carga_min=40.0):
    return [s for s in V.segmentos(df, minimo) if "carga" in s and np.nanmax(s["carga"].values) >= carga_min]


def leer_uso(dias, fin=None):
    """Telemetría real de los últimos días, con el límite aplicado para que el predictor lo conozca."""
    fin = fin or datetime.now(timezone.utc)
    ini = fin - timedelta(days=dias)
    V.TAGS.setdefault("PC1.CPU.powerlimit.command.feedback", "limite")
    V.TAGS.setdefault("PC1.GPU.load", "gpu")
    try:
        from influxdb_client.client.warnings import MissingPivotFunction
        warnings.simplefilter("ignore", MissingPivotFunction)
    except ImportError:
        pass
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / "uso.csv"
        V.exportar_historian(ini.isoformat().replace("+00:00", "Z"), fin.isoformat().replace("+00:00", "Z"), ruta)
        df = V.cargar_crudo(ruta)
    return df, ini, fin


def ajustar(p, tramos):
    """Mínimos cuadrados de Ta, Rsh y Rha sobre la simulación libre, partiendo de p y con cotas estrechas."""
    from scipy.optimize import least_squares
    x0 = np.array([getattr(p, k) for k in LIBRES])
    lo = np.array([p.Ta - 5, p.Rsh * 0.7, p.Rha * 0.7])
    hi = np.array([p.Ta + 5, p.Rsh * 1.3, p.Rha * 1.3])
    datos, total = [], 0
    for s in reversed(tramos):             # los más recientes primero, hasta el máximo de horas
        if total >= MAX_AJUSTE_S:
            break
        datos.append(s)
        total += len(s)

    def res(x):
        q = p.copia(**dict(zip(LIBRES, map(float, x))))
        c = rc.Circuito(q)
        r = []
        for s in datos:
            sim = c.simular(s["P"].values, s["rpm"].values, float(s["T"].values[0]))
            r.append((sim - s["T"].values)[60:])   # el primer minuto depende del estado inicial supuesto
        return np.concatenate(r)
    sol = least_squares(res, x0, bounds=(lo, hi), x_scale=[1.0, 0.1, 0.1], max_nfev=60)
    rmse = lambda x: float(np.sqrt(np.mean(res(x) ** 2)))   # noqa: E731
    return p.copia(**dict(zip(LIBRES, map(float, sol.x)))), {"rmse_libre_antes": rmse(x0), "rmse_libre_despues": rmse(sol.x),
                                                                "segundos_ajuste": int(total)}


def error_transitorios(p, tramos):
    evs = [V.evaluar(s, rc.predecir_serie(p, s)) for s in tramos]
    nt = sum(e["h30"]["n_transitorios"] for e in evs)
    mae = sum((e["h30"]["mae_modelo_transitorios"] or 0) * e["h30"]["n_transitorios"] for e in evs) / nt if nt else None
    pers = sum((e["h30"]["mae_persistencia_transitorios"] or 0) * e["h30"]["n_transitorios"] for e in evs) / nt if nt else None
    return {"n_transitorios": int(nt), "mae_transitorios": mae, "mae_persistencia_transitorios": pers}


def siguiente_version():
    vs = sorted(int(p.parent.name.split(".")[1]) for p in DIR_MODELO.glob("v1.*/params.json"))
    return f"v1.{(vs[-1] if vs else 0) + 1}"


def proponer(dias=7, df=None, referencia=None, ahora=None):
    """Hace todo el proceso y devuelve el informe. df y referencia permiten probarlo sin historian."""
    ahora = ahora or datetime.now(timezone.utc)
    actual = rc.Parametros.cargar()
    if df is None:
        df, ini, fin = leer_uso(dias, ahora)
    else:
        ini, fin = ahora - timedelta(days=dias), ahora
    informe = {"fecha": ahora.isoformat(timespec="seconds"), "version_actual": actual.version, "dias": dias,
               "desde": ini.isoformat(timespec="seconds"), "hasta": fin.isoformat(timespec="seconds")}
    tramos = tramos_con_carga(df)
    informe["tramos"] = len(tramos)
    if len(tramos) < 3:
        return {**informe, "estado": "sin_datos_suficientes", "motivo": f"{len(tramos)} tramos con carga, hacen falta 3"}
    corte = max(1, len(tramos) * 2 // 3)
    ajuste_t, valid_t = tramos[:corte], tramos[corte:]
    cand, info_ajuste = ajustar(actual, ajuste_t)
    if referencia is None:
        refs = sorted(r for r in (RAIZ / "data" / "ensayos").glob(REFERENCIA) if not r.name.endswith("_fases.csv"))
        referencia = [rc.cargar_ensayo(refs[-1])] if refs else []
    e_act, e_can = error_transitorios(actual, valid_t), error_transitorios(cand, valid_t)
    r_act = error_transitorios(actual, referencia) if referencia else None
    r_can = error_transitorios(cand, referencia) if referencia else None
    informe.update(ajuste=info_ajuste, parametros={k: {"actual": round(getattr(actual, k), 4), "candidata": round(getattr(cand, k), 4)} for k in LIBRES},
                   validacion_reciente={"actual": e_act, "candidata": e_can}, referencia={"actual": r_act, "candidata": r_can})
    if e_act["n_transitorios"] < MIN_TRANSITORIOS:
        return {**informe, "estado": "sin_datos_suficientes", "motivo": f"{e_act['n_transitorios']} transitorios en la validación, hacen falta {MIN_TRANSITORIOS}"}
    mejora = e_act["mae_transitorios"] - e_can["mae_transitorios"]
    empeora = (r_can["mae_transitorios"] - r_act["mae_transitorios"]) if r_act and r_act["mae_transitorios"] is not None else 0.0
    informe["mejora_reciente"] = round(mejora, 3)
    informe["cambio_referencia"] = round(empeora, 3)
    if mejora >= MEJORA_MIN and e_can["mae_transitorios"] < REQ_0021 and empeora <= EMPEORA_MAX:
        version = siguiente_version()
        cand = cand.copia(version=version, fecha=ahora.date().isoformat(),
                          calibrado_con=f"recalibración automática de {', '.join(LIBRES)} con el uso real del {ini.date()} al {fin.date()}, sobre {actual.version}")
        carpeta = CANDIDATAS / f"{version}_{ahora:%Y%m%d}"
        cand.guardar(carpeta / "params.json")
        informe.update(estado="candidata", version_candidata=version, carpeta=str(carpeta.relative_to(RAIZ) if carpeta.is_relative_to(RAIZ) else carpeta).replace("\\", "/"))
        (carpeta / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        motivos = []
        if mejora < MEJORA_MIN:
            motivos.append(f"mejora de {mejora:.2f} °C, menos de {MEJORA_MIN}")
        if e_can["mae_transitorios"] >= REQ_0021:
            motivos.append("no cumpliría REQ-0021")
        if empeora > EMPEORA_MAX:
            motivos.append(f"empeora {empeora:.2f} °C el conjunto de referencia")
        informe.update(estado="sin_mejora", motivo=", ".join(motivos))
    CANDIDATAS.mkdir(parents=True, exist_ok=True)
    (CANDIDATAS / "ultimo_informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    return informe


def candidata_pendiente():
    cs = sorted(CANDIDATAS.glob("v*/params.json")) if CANDIDATAS.exists() else []
    return cs[-1].parent if cs else None


def aprobar(carpeta: Path):
    """Pasa la candidata a versión en servicio (modelos/MOD-001/vX.Y) con su informe. La valida después
    validar_mod001.py para tener la validación completa en el mismo formato que las demás versiones."""
    params = json.loads((carpeta / "params.json").read_text(encoding="utf-8"))
    destino = DIR_MODELO / params["version"]
    if destino.exists():
        raise FileExistsError(f"la versión {params['version']} ya existe")
    destino.mkdir(parents=True)
    shutil.copy(carpeta / "params.json", destino / "params.json")
    shutil.copy(carpeta / "informe.json", destino / "recalibracion.json")
    anterior = sorted(p for p in DIR_MODELO.glob("v*/calibracion.json") if p.parent != destino)
    if anterior:
        shutil.copy(anterior[-1], destino / "calibracion.json")
    shutil.rmtree(carpeta)
    return destino


def descartar(carpeta: Path):
    shutil.rmtree(carpeta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=7)
    a = ap.parse_args()
    inf = proponer(a.dias)
    print(json.dumps({k: inf.get(k) for k in ("estado", "motivo", "tramos", "mejora_reciente", "cambio_referencia", "version_candidata",
                                               "parametros", "validacion_reciente", "ajuste")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
