"""Prueba de los servicios de backend (REQ-0020, REQ-0023 y latidos de la Fase 3).

Escucha el bus durante los minutos indicados y mide, para cada salida del modelo y para los latidos de los servicios,
cuántos mensajes llegan, el periodo medio y máximo entre mensajes y la latencia desde la marca temporal de la muestra
hasta que llega el mensaje. REQ-0020 pide T30 y T60 al menos una vez por segundo y REQ-0023 el tiempo hasta la
temperatura objetivo con la misma frecuencia. Se considera cumplido si el 99 % de los periodos son de 1,5 s o menos.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_servicios.py [minutos]
"""
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

SALIDAS = ["GD.PC1.temperature.forecast30", "GD.PC1.temperature.forecast60", "GD.PC1.temperature.timetotarget",
           "GD.PC1.temperature.throttling", "GD.PC1.model.estado", "GD.PC1.control.estado"]
LATIDOS = ["conector", "modelo", "control", "vigilante", "registrador"]
llegadas = {k: [] for k in SALIDAS + [f"latido/{s}" for s in LATIDOS]}
lock = threading.Lock()


def instante(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() if ts else None


def al_gd(tema, d):
    t = d.get("t")
    if t in llegadas:
        with lock:
            llegadas[t].append((time.time(), instante(d.get("ts")), d.get("v")))


def al_latido(tema, d):
    k = "latido/" + tema.rsplit("/", 1)[1]
    if k in llegadas:
        with lock:
            llegadas[k].append((time.time(), instante(d.get("ts")), d.get("estado")))


def resumir(serie):
    if len(serie) < 3:
        return dict(n=len(serie))
    rx = [x[0] for x in serie]
    per = sorted(b - a for a, b in zip(rx, rx[1:]))
    lat = [x[0] - x[1] for x in serie if x[1] is not None]
    return dict(n=len(serie), periodo_medio=round(sum(per) / len(per), 3), periodo_p99=round(per[int(0.99 * (len(per) - 1))], 3),
                periodo_max=round(per[-1], 3), latencia_media=round(sum(lat) / len(lat), 3) if lat else None,
                latencia_max=round(max(lat), 3) if lat else None, nulos=sum(1 for x in serie if x[2] is None))


def main():
    minutos = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    import potencia
    potencia.subir_prioridad()           # que el oyente no mida sus propios retrasos si hay carga
    bus =gdbus.Servicio("prueba-servicios", "IHM", {"gd/pc1/gd/#": al_gd, "gd/pc1/latido/#": al_latido})
    bus.arrancar()
    time.sleep(2)
    with lock:
        for v in llegadas.values():
            v.clear()                    # descarta los retenidos
    inicio = datetime.now(timezone.utc)
    print(f"escuchando {minutos} min desde {inicio.isoformat(timespec='seconds')}", flush=True)
    time.sleep(minutos * 60)
    with lock:
        res = {k: resumir(v) for k, v in llegadas.items()}
    ok = lambda k: res[k].get("periodo_p99", 99) <= 1.5
    veredicto = {"REQ-0020": ok("GD.PC1.temperature.forecast30") and ok("GD.PC1.temperature.forecast60"),
                 "REQ-0023": ok("GD.PC1.temperature.timetotarget")}
    out = RAIZ / "docs" / "verificacion" / f"prueba_servicios_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(dict(inicio_utc=inicio.isoformat(), duracion_min=minutos, senales=res, veredicto=veredicto),
                              ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in res.items():
        print(f"{k:36s} {v}")
    print("veredicto", veredicto)
    print("guardado en", out)
    bus.cerrar()


if __name__ == "__main__":
    main()
