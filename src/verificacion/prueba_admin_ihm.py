"""Prueba de REQ-0130 a través del servidor del cuadro de mando (las mismas llamadas que hacen los botones).

1. Pausa con una sola acción (POST /api/modo apagado). El control pasa a apagado y el límite queda al 100 %.
2. Reanuda (vuelve al modo que había antes de la prueba).
3. Un PIN incorrecto se rechaza (403) y sin ficha de administrador no se pueden cambiar los ajustes (403).
4. Con el PIN de config/.env (que nunca se imprime) se entra como administrador, se cambia la temperatura objetivo a
   89 °C, se comprueba que llega al control por gd/pc1/config y se devuelve al valor anterior.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_admin_ihm.py   (con el gemelo y el cuadro de mando en marcha)
"""
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402
import potencia  # noqa: E402

URL = "http://127.0.0.1:8550/api/"
estado = {"config": None, "modo_tag": None}
cerrojo = threading.Lock()


def post(ruta, cuerpo):
    r = urllib.request.Request(URL + ruta, json.dumps(cuerpo).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=10) as x:
            return x.status, json.load(x)
    except urllib.error.HTTPError as e:
        return e.code, {}


def al_config(t, d):
    with cerrojo:
        estado["config"] = d


def al_gd(t, d):
    if d.get("t") == "GD.PC1.control.modo":
        with cerrojo:
            estado["modo_tag"] = d.get("v")


def esperar(cond, max_s=15):
    t0 = time.monotonic()
    while time.monotonic() - t0 < max_s:
        with cerrojo:
            if cond():
                return round(time.monotonic() - t0, 2)
        time.sleep(0.1)
    return None


def main():
    bus = gdbus.Servicio("prueba-admin", "IHM", {"gd/pc1/config": al_config, "gd/pc1/gd/+": al_gd})
    bus.arrancar()
    esperar(lambda: estado["config"] is not None, 5)
    ctl0 = dict((estado["config"] or {}).get("control") or {})
    modo0, T_obj0 = ctl0.get("modo", "recomendacion"), ctl0.get("T_obj", 90.0)
    res = {"modo_inicial": modo0, "T_obj_inicial": T_obj0}

    # 1 y 2, pausa y reanudación
    s, _ = post("modo", {"modo": "apagado"})
    res["pausa_http"] = s
    res["s_hasta_modo_apagado"] = esperar(lambda: estado["modo_tag"] == "apagado")
    time.sleep(4)
    res["limite_en_pausa"] = list(potencia.leer_limite())
    s, _ = post("modo", {"modo": modo0})
    res["reanudar_http"] = s
    res["s_hasta_modo_inicial"] = esperar(lambda: estado["modo_tag"] == modo0)

    # 3, rechazos
    res["pin_incorrecto_http"], _ = post("admin/entrar", {"pin": "000000"})
    res["ajuste_sin_ficha_http"], _ = post("admin/ajustes", {"ficha": "falsa", "T_obj": 89, "minimo": 60})

    # 4, ajuste con el rol de administrador (PIN leído de config/.env, nunca se imprime)
    s, d = post("admin/entrar", {"pin": gdbus.leer_env().get("IHM_PIN_ADMIN", "")})
    res["pin_correcto_http"] = s
    ficha = d.get("ficha")
    minimo = int(ctl0.get("minimo", 60))
    s, _ = post("admin/ajustes", {"ficha": ficha, "T_obj": 89, "minimo": minimo})
    res["ajuste_http"] = s
    res["s_hasta_T_obj_89_en_el_control"] = esperar(lambda: ((estado["config"] or {}).get("control") or {}).get("T_obj") == 89)
    s, _ = post("admin/ajustes", {"ficha": ficha, "T_obj": T_obj0, "minimo": minimo})
    res["restituido_http"] = s
    res["s_hasta_T_obj_restituido"] = esperar(lambda: ((estado["config"] or {}).get("control") or {}).get("T_obj") == T_obj0)

    res["veredicto"] = {"REQ-0130": bool(
        res["pausa_http"] == 200 and res["s_hasta_modo_apagado"] is not None and res["limite_en_pausa"] == [100, 100]
        and res["s_hasta_modo_inicial"] is not None and res["pin_incorrecto_http"] == 403 and res["ajuste_sin_ficha_http"] == 403
        and res["pin_correcto_http"] == 200 and res["s_hasta_T_obj_89_en_el_control"] is not None
        and res["s_hasta_T_obj_restituido"] is not None)}
    bus.cerrar()
    out = RAIZ / "docs" / "verificacion" / f"prueba_admin_ihm_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("guardado en", out)


if __name__ == "__main__":
    main()
