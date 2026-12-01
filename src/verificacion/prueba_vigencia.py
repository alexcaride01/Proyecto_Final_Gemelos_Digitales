"""Prueba de REQ-0085, aviso de vigencia del modelo.

Pone temporalmente una fecha de calibración de hace más de 30 días en modelos/MOD-001/<versión>/params.json, reinicia el
contenedor de los servicios de usuario (el diagnóstico comprueba la vigencia al arrancar y después cada hora) y espera la
alerta DIA-MODELO en el bus. Después deja la fecha original pase lo que pase y reinicia otra vez. El servicio del modelo
no se reinicia, así que sus predicciones no cambian en ningún momento.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_vigencia.py
"""
import json
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
import gdbus  # noqa: E402
import rc  # noqa: E402

alertas, cerrojo = [], threading.Lock()


def al_alerta(t, d):
    with cerrojo:
        alertas.append((time.monotonic(), d))


def reiniciar_usuario():
    r = subprocess.run(["docker", "compose", "--env-file", "config/.env", "restart", "usuario"], cwd=RAIZ,
                       capture_output=True, text=True, timeout=120)
    return r.returncode


def main():
    p = rc.Parametros.cargar()
    ruta = RAIZ / "modelos" / "MOD-001" / p.version / "params.json"
    original = ruta.read_text(encoding="utf-8")
    datos = json.loads(original)
    fecha_vieja = (date.today() - timedelta(days=45)).isoformat()
    bus = gdbus.Servicio("prueba-vigencia", "IHM", {"gd/pc1/alerta": al_alerta})
    bus.arrancar()
    res = {"version": p.version, "fecha_original": datos.get("fecha"), "fecha_de_prueba": fecha_vieja}
    try:
        ruta.write_text(json.dumps({**datos, "fecha": fecha_vieja}, ensure_ascii=False, indent=1), encoding="utf-8")
        t0 = time.monotonic()
        res["reinicio_1"] = reiniciar_usuario()
        aviso = None
        while time.monotonic() - t0 < 90 and aviso is None:
            with cerrojo:
                aviso = next((d for t, d in alertas if t >= t0 and d.get("codigo") == "DIA-MODELO"), None)
            time.sleep(0.5)
        res["s_hasta_aviso"] = None if aviso is None else round(time.monotonic() - t0, 1)
        res["aviso"] = aviso
    finally:
        ruta.write_text(original, encoding="utf-8")
        res["fecha_restituida"] = json.loads(ruta.read_text(encoding="utf-8")).get("fecha")
        res["reinicio_2"] = reiniciar_usuario()
    bus.cerrar()
    res["veredicto"] = {"REQ-0085": bool(aviso and "días" in str(aviso.get("texto", "")) and res["fecha_restituida"] == datos.get("fecha"))}
    out = RAIZ / "docs" / "verificacion" / f"prueba_vigencia_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("guardado en", out)


if __name__ == "__main__":
    main()
