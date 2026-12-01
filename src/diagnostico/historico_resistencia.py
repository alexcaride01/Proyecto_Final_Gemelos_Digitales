"""Reconstruye el histórico de la resistencia térmica a partir del historian (mantenimiento predictivo, 26/11).

El diagnóstico solo guarda las medidas que calcula en vivo desde el 26/11. Este script recorre InfluxDB (por defecto
los últimos 14 días, en tramos de 6 h), busca ventanas de 120 s con el mismo criterio de carga sostenida que el
diagnóstico (tendencia.estable) y se queda con una medida por cada carga sostenida (la última ventana estable de cada
tramo seguido, separadas al menos 10 min). Calcula el desvío frente al modelo vigente y escribe
data/diagnostico/resistencias.jsonl (sustituye las medidas reconstruidas y conserva las tomadas en vivo).
Uso. .venv\\Scripts\\python.exe src\\diagnostico\\historico_resistencia.py [días]
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gdbus  # noqa: E402
import rc  # noqa: E402
import tendencia  # noqa: E402

TAGS = {"PC1.CPU.temperature": "T", "PC1.CPU.power": "P", "PC1.FAN1.rpm": "rpm", "PC1.CPU.load": "carga"}
VENTANA, PASO, SEPARACION = 120, 30, 600


def serie(cliente, bucket, t0, t1):
    conjunto = ", ".join(f'"{t}"' for t in TAGS)
    q = f'''from(bucket: "{bucket}") |> range(start: {t0.isoformat()}, stop: {t1.isoformat()})
      |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.src == "real")
      |> filter(fn: (r) => contains(value: r.t, set: [{conjunto}]))
      |> keep(columns: ["_time", "_value", "t"])'''
    filas = {}
    for tabla in cliente.query_api().query(q):
        for r in tabla.records:
            filas.setdefault(int(r.get_time().timestamp()), {})[TAGS[r.values["t"]]] = r.get_value()
    puntos, ult = [], {}
    for t in sorted(filas):
        ult.update(filas[t])
        if "T" in filas[t] and len(ult) == 4:
            puntos.append((t, ult["T"], ult["P"], ult["rpm"], ult["carga"]))
    return puntos


def main():
    dias = float(sys.argv[1]) if len(sys.argv) > 1 else 14
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    p = rc.Parametros.cargar()
    fin = datetime.now(timezone.utc)
    t = fin - timedelta(days=dias)
    medidas, ultima = [], -1e18
    with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"],
                        timeout=120_000) as c:
        while t < fin:
            t1 = min(fin, t + timedelta(hours=6))
            pts = serie(c, env["INFLUX_BUCKET"], t, t1)
            candidato = None
            i = 0
            while i + VENTANA <= len(pts):
                v = pts[i:i + VENTANA]
                continuo = v[-1][0] - v[0][0] <= VENTANA + 5
                T, P, rpm, carga = ([x[k] for x in v] for k in (1, 2, 3, 4))
                if continuo and tendencia.estable(T, P, carga):
                    candidato = v                      # la última ventana estable de la carga sostenida
                elif candidato is not None:
                    ultima = guardar_candidato(candidato, p, medidas, ultima)
                    candidato = None
                i += PASO
            if candidato is not None:
                ultima = guardar_candidato(candidato, p, medidas, ultima)
            print(f"{t:%d/%m %H:%M} a {t1:%H:%M}, {len(pts)} s, medidas {len(medidas)}", flush=True)
            t = t1
    vivas = [m for m in tendencia.leer() if m.get("origen") == "en_vivo"]
    tendencia.HISTORICO.parent.mkdir(parents=True, exist_ok=True)
    todas = sorted(medidas + vivas, key=lambda m: m["ts"])
    tendencia.HISTORICO.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in todas), encoding="utf-8")
    print(json.dumps({"reconstruidas": len(medidas), "en_vivo": len(vivas), "tendencia": tendencia.tendencia(todas)}, ensure_ascii=False, indent=1))


def guardar_candidato(v, p, medidas, ultima):
    t_fin = v[-1][0]
    if t_fin - ultima < SEPARACION:
        return ultima
    T, P, rpm = ([x[k] for x in v] for k in (1, 2, 3))
    Tm, Pm, rm = sum(T) / len(T), sum(P) / len(P), sum(rpm) / len(rpm)
    R_med, R_ref = (Tm - p.Ta) / Pm, p.r_total(rm)
    medidas.append({"ts": datetime.fromtimestamp(t_fin, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "R_medida": round(R_med, 4), "R_modelo": round(R_ref, 4), "desvio": round(R_med / R_ref - 1, 4),
                    "T": round(Tm, 1), "P": round(Pm, 1), "rpm": round(rm), "src": "real", "modelo": p.version,
                    "origen": "historian"})
    return t_fin


if __name__ == "__main__":
    main()
