"""Prueba de los servicios de escenarios, diagnóstico y alertas (REQ-0040, REQ-0084 y parte de REQ-0034).

1. Escenarios. Pide los tres casos (mantener la carga, límite del 70 % y ventilador un 15 % más rápido) y mide el tiempo
   hasta la respuesta, que debe ser menor de 5 s, y que el caso del ventilador venga marcado como simulado.
2. Diagnóstico. Congela el contenedor del control (docker pause), mide cuánto tarda gd/pc1/sistema/estado en marcarlo
   sin latido y si llega la alerta DIA-SERVICIO, y lo reanuda. Desde la decisión D-19 escenarios comparte proceso con
   el diagnóstico, así que se congela otro servicio. El control está en recomendación y el límite al 100 %.
3. Alertas. Comprueba que el servicio de alertas recoge la alerta DIA-SERVICIO y la publica en GD.PC1.alerta.activas.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_servicios_ihm.py
"""
import json
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

resultados, alertas, estados, activas = {}, [], [], []
lock = threading.Lock()


def al_res(t, d):
    with lock:
        resultados[d.get("id")] = (time.perf_counter(), d)


def al_alerta(t, d):
    with lock:
        alertas.append((time.perf_counter(), d))


def al_estado(t, d):
    with lock:
        estados.append((time.perf_counter(), d.get("servicios", {})))


def al_gd(t, d):
    if d.get("t") == "GD.PC1.alerta.activas":
        with lock:
            activas.append((time.perf_counter(), d.get("v") or []))


def main():
    bus = gdbus.Servicio("prueba-ihm", "IHM", {"gd/pc1/escenario/resultado": al_res, "gd/pc1/alerta": al_alerta,
                                                 "gd/pc1/sistema/estado": al_estado, "gd/pc1/gd/+": al_gd})
    bus.arrancar()
    time.sleep(3)
    res = {"escenarios": {}}
    for tipo, valor in (("mantener", None), ("limite", 70), ("rpm", 15)):
        id_ = uuid.uuid4().hex[:8]
        t0 = time.perf_counter()
        bus.publicar("gd/pc1/escenario/peticion", {"id": id_, "tipo": tipo, "valor": valor, "ts": gdbus.ahora_iso()})
        while id_ not in resultados and time.perf_counter() - t0 < 10:
            time.sleep(0.05)
        if id_ in resultados:
            t1, d = resultados[id_]
            res["escenarios"][tipo] = dict(ok=d.get("ok"), s_respuesta=round(t1 - t0, 3), ms_calculo=d.get("ms_calculo"),
                                           T_max=d.get("T_max"), s_sobre_objetivo=d.get("s_sobre_objetivo"),
                                           freno=d.get("freno_firmware"), simulado=d.get("simulado"), puntos=len(d.get("T", [])))
        else:
            res["escenarios"][tipo] = dict(ok=False, s_respuesta=None)
        print(tipo, res["escenarios"][tipo], flush=True)
    # diagnóstico
    n_al, n_est = len(alertas), len(estados)
    t0 = time.perf_counter()
    subprocess.run(["docker", "pause", "gemelo-termico-control-1"], capture_output=True)
    t_sin, t_al, t_act = None, None, None
    while time.perf_counter() - t0 < 20 and None in (t_sin, t_al, t_act):
        with lock:
            for t, s in estados[n_est:]:
                if t_sin is None and s.get("control", {}).get("estado") != "activo":
                    t_sin = t - t0
            for t, a in alertas[n_al:]:
                if t_al is None and a.get("codigo") == "DIA-SERVICIO" and a.get("servicio") == "control":
                    t_al = t - t0
            for t, lista in activas:
                if t_act is None and t > t0 and any(x.get("codigo") == "DIA-SERVICIO" for x in lista):
                    t_act = t - t0
        time.sleep(0.2)
    subprocess.run(["docker", "unpause", "gemelo-termico-control-1"], capture_output=True)
    res["diagnostico"] = dict(s_hasta_sin_latido=None if t_sin is None else round(t_sin, 2),
                              s_hasta_alerta=None if t_al is None else round(t_al, 2))
    res["alertas"] = dict(s_hasta_lista_activas=None if t_act is None else round(t_act, 2))
    time.sleep(8)
    with lock:
        ultimo = estados[-1][1] if estados else {}
    res["servicios_al_final"] = {k: v.get("estado") for k, v in ultimo.items()}
    e = res["escenarios"]
    res["veredicto"] = {"REQ-0040": all(x.get("ok") and x["s_respuesta"] < 5 for x in e.values()) and e.get("rpm", {}).get("simulado") is True,
                        "REQ-0084": t_sin is not None and t_al is not None}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    out = RAIZ / "docs" / "verificacion" / f"prueba_servicios_ihm_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("guardado en", out)
    bus.cerrar()


if __name__ == "__main__":
    main()
