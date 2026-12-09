"""Servidor del cuadro de mando 3D (UD-12, gd-ihm). Puente entre el bus MQTT y el navegador.

Sirve la aplicación web compilada (src/dashboard/web/dist, React, Three.js y Tailwind) en http://127.0.0.1:8550, solo
en la interfaz local (REQ-0120), y la mantiene al día por WebSocket (/ws) con el estado del gemelo dos veces por
segundo. Las credenciales del bus y el PIN de administrador nunca llegan al navegador, el servidor los usa en su nombre.

API
  GET  /api/historia            últimos 10 min de la serie de 1 s (T, T30, T60, P, f, rpm, límite, carga)
  GET  /api/maqueta             maqueta digital (docs/maqueta/maqueta_PC1.json), para enlazar piezas 3D y tags
  GET  /api/modelo              parámetros de MOD-001 que usa la interfaz (curva del ventilador, PL1, freno)
  POST /api/modo                {"modo": "automatico" | "recomendacion" | "apagado"}, la pausa deja el límite al 100 %
  POST /api/escenario           {"tipo": "mantener" | "limite" | "rpm", "valor"}, respuesta por el WebSocket
  POST /api/informe             pide el informe semanal
  POST /api/admin/entrar        {"pin"} y devuelve una ficha de sesión
  POST /api/admin/ajustes       {"ficha", "T_obj", "minimo", "estrategia"} (REQ-0130, solo con el rol de administrador)
  POST /api/sim/config          {"Ta", "carga", "degradacion", "perfil"}, solo con el simulador activo
  POST /api/sim/ventilador      {"v": 0 a 100 o null}, ventilador virtual, solo con el simulador activo
  POST /api/captura?vista=      guarda la imagen de la escena 3D en docs/figuras/escena3d_<vista>.png
  POST /api/maqueta3d           guarda el glTF binario exportado desde la escena en docs/maqueta/maqueta_PC1.glb
  POST /api/avisos              {"activos": true | false}, activa o desactiva los avisos de Windows (avisos.py)
  GET  /api/modelo/recalibracion   último informe de la recalibración automática y versión candidata pendiente
  POST /api/admin/modelo/buscar    {"ficha"}, lanza la recalibración ahora (src/modelo/recalibrar.py)
  POST /api/admin/modelo/aprobar   {"ficha"}, la candidata pasa a versión en servicio y se reinician modelo y usuario
  POST /api/admin/modelo/descartar {"ficha"}, borra la candidata
Uso. .venv\\Scripts\\python.exe src\\dashboard\\servidor.py [--puerto 8550] [--navegador]
"""
import argparse
import asyncio
import collections
import ctypes
import json
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import avisos  # noqa: E402
import gdbus  # noqa: E402
import rc  # noqa: E402

DIST = Path(__file__).resolve().parent / "web" / "dist"
SERIE_S = 600
CAMPOS = {"PC1.CPU.temperature": "T", "GD.PC1.temperature.forecast30": "T30", "GD.PC1.temperature.forecast60": "T60",
          "PC1.CPU.power": "P", "PC1.CPU.clock.pcore": "f", "PC1.FAN1.rpm": "rpm",
          "PC1.CPU.powerlimit.command.feedback": "lim", "PC1.CPU.load": "carga",
          "GD.PC1.model.mae30": "mae", "GD.PC1.temperature.sin_gemelo": "Tg"}
T_FRENO = 94.0


class Estado:
    def __init__(self):
        self.lock = threading.Lock()
        self.v, self.src, self.t_ultimo = {}, "real", 0.0
        self.serie = collections.deque(maxlen=SERIE_S)
        self.eventos = collections.deque(maxlen=100)
        self.alertas, self.servicios, self.config = [], {}, {}
        self.escenario, self.informe = None, None
        self.version = 0
        # fantasma, segundos en que sin el gemelo el chip habría estado en el freno del firmware y con él no lo está
        self.fantasma = {"evitado_s": 0, "desde": time.time(), "Tg_max": None}
        db = RAIZ / "data" / "control" / "eventos.sqlite"
        if db.exists():
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            cols = {c[1] for c in con.execute("pragma table_info(cambios)")}
            extra = ", contexto" if "contexto" in cols else ", null"
            for ts, ant, nue, mot, T, T30, modo, ctx in con.execute(
                    f"select ts, anterior, nuevo, motivo, T, T30, modo{extra} from cambios order by ts desc limit 100").fetchall():
                self.eventos.append(dict(ts=ts, anterior=ant, nuevo=nue, motivo=mot, T=T, T30=T30, modo=modo, actuador="limite",
                                         contexto=json.loads(ctx) if ctx else None))
            con.close()

    def tag(self, tema, d):
        with self.lock:
            t = d.get("t")
            self.v[t] = d.get("v")
            if t == "PC1.CPU.temperature":
                self.src, self.t_ultimo = d.get("src", "real"), time.time()
                punto = {"t": round(time.time(), 1), **{c: self.v.get(k) for k, c in CAMPOS.items()}}
                self.serie.append(punto)
                Tg, T = punto.get("Tg"), punto.get("T")
                if isinstance(Tg, (int, float)) and isinstance(T, (int, float)):
                    if Tg >= T_FRENO and T < T_FRENO:
                        self.fantasma["evitado_s"] += 1
                    self.fantasma["Tg_max"] = max(Tg, self.fantasma["Tg_max"] or Tg)
            elif t == "GD.PC1.alerta.activas":
                self.alertas = d.get("v") or []
            elif t == "GD.PC1.informe.semanal":
                self.informe = d.get("v")
            self.version += 1

    def evento(self, tema, d):
        with self.lock:
            self.eventos.appendleft(d)
            self.version += 1

    def sistema(self, tema, d):
        with self.lock:
            self.servicios = d.get("servicios", {})
            self.version += 1

    def al_config(self, tema, d):
        with self.lock:
            self.config = d or {}
            self.version += 1

    def resultado(self, tema, d):
        with self.lock:
            self.escenario = dict(d, t_recibido=round(time.time(), 1))   # la trayectoria empieza en este instante
            self.version += 1

    def instantanea(self):
        with self.lock:
            return {"tipo": "estado", "t": time.time(), "v": dict(self.v), "src": self.src,
                    "datos_s": round(time.time() - self.t_ultimo, 1) if self.t_ultimo else None,
                    "servicios": self.servicios, "alertas": self.alertas, "config": self.config,
                    "eventos": list(self.eventos)[:40], "escenario": self.escenario, "informe": self.informe,
                    "fantasma": dict(self.fantasma), "avisos": avisador.activos, "recalibracion": recal.resumen(),
                    "punto": self.serie[-1] if self.serie else None}


est = Estado()
avisador = avisos.Avisador(RAIZ / "data" / "ihm" / "ajustes.json")


def al_evento(tema, d):
    est.evento(tema, d)
    avisador.evento_control(d)


bus = gdbus.Servicio("ihm", "IHM", {
    "gd/pc1/tag/+": est.tag, "gd/pc1/gd/+": est.tag, "gd/pc1/evento/control": al_evento,
    "gd/pc1/alerta": lambda tema, d: avisador.alerta(d),
    "gd/pc1/sistema/estado": est.sistema, "gd/pc1/config": est.al_config, "gd/pc1/escenario/resultado": est.resultado})
PIN = gdbus.leer_env().get("IHM_PIN_ADMIN")
fichas = set()
app = FastAPI(title="Gemelo térmico PC1", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def sin_cache_en_la_pagina(request: Request, call_next):
    """La página principal se revalida siempre. Los ficheros de assets llevan un hash en el nombre y cambian con cada
    compilación, pero si el navegador guarda index.html sigue pidiendo los antiguos (25/11, tras un npm run build)."""
    r = await call_next(request)
    if request.url.path in ("/", "/index.html"):
        r.headers["Cache-Control"] = "no-cache"
    return r



def publicar_config(**cambios):
    with est.lock:
        cfg = dict(est.config or {})
    ctl = dict(cfg.get("control") or {})
    ctl.update(cambios)
    bus.publicar("gd/pc1/config", {**cfg, "control": ctl}, retenido=True)


def exigir_sim():
    if est.src != "sim":
        raise HTTPException(409, "el simulador no está activo, los controles virtuales solo actúan sobre el activo virtual")


@app.get("/api/historia")
def historia():
    with est.lock:
        return list(est.serie)


@app.get("/api/maqueta")
def maqueta():
    return JSONResponse(json.loads((RAIZ / "docs" / "maqueta" / "maqueta_PC1.json").read_text(encoding="utf-8")))


@app.get("/api/modelo")
def modelo():
    p = rc.Parametros.cargar()
    return {"version": p.version, "fecha": p.fecha, "fan_T": p.fan_T, "fan_rpm": p.fan_rpm, "rpm_min": 1900, "rpm_max": 5400,
            "PL1": p.PL1, "T_lim": p.T_lim, "T_freno": 94.0, "TjMax": 100.0, "f_turbo": 3220.0, "f_base": 2400.0}


@app.post("/api/modo")
def modo(d: dict):
    if d.get("modo") not in ("automatico", "recomendacion", "apagado"):
        raise HTTPException(400, "modo no válido")
    publicar_config(modo=d["modo"])
    return {"ok": True}


@app.post("/api/escenario")
def escenario(d: dict):
    if d.get("tipo") not in ("mantener", "limite", "rpm"):
        raise HTTPException(400, "tipo de escenario no válido")
    id_ = uuid.uuid4().hex[:8]
    bus.publicar("gd/pc1/escenario/peticion", {"id": id_, "tipo": d["tipo"], "valor": d.get("valor"), "ts": gdbus.ahora_iso()})
    return {"ok": True, "id": id_}


@app.post("/api/informe")
def informe():
    bus.publicar("gd/pc1/sistema/informe", {"ts": gdbus.ahora_iso()})
    return {"ok": True}


@app.post("/api/admin/entrar")
def entrar(d: dict):
    global PIN
    time.sleep(0.5)                       # frena los intentos repetidos
    actual = gdbus.leer_env().get("IHM_PIN_ADMIN")   # se lee cada vez, así un cambio con crear_pin_ihm.py --cambiar vale al momento
    if actual != PIN:
        PIN = actual
        fichas.clear()                    # el PIN ha cambiado, se cierran las sesiones de administrador abiertas
    if not PIN:
        raise HTTPException(503, "no hay PIN de administrador en config/.env")
    if not secrets.compare_digest(str(d.get("pin", "")), PIN):
        raise HTTPException(403, "PIN incorrecto")
    f = secrets.token_urlsafe(16)
    fichas.add(f)
    return {"ficha": f}


@app.post("/api/admin/ajustes")
def ajustes(d: dict):
    if d.get("ficha") not in fichas:
        raise HTTPException(403, "hace falta el rol de administrador")
    T_obj, minimo, estrategia = d.get("T_obj"), d.get("minimo"), d.get("estrategia")
    if not (isinstance(T_obj, (int, float)) and 70 <= T_obj <= 95 and isinstance(minimo, int) and 60 <= minimo <= 100):
        raise HTTPException(400, "valores fuera de rango (objetivo de 70 a 95 °C, mínimo de 60 a 100 %)")
    if estrategia is not None and estrategia not in ("reglas", "predictivo"):
        raise HTTPException(400, "la estrategia es reglas o predictivo")
    publicar_config(T_obj=float(T_obj), minimo=int(minimo), **({"estrategia": estrategia} if estrategia else {}))
    return {"ok": True}


@app.post("/api/avisos")
def activar_avisos(d: dict):
    if not isinstance(d.get("activos"), bool):
        raise HTTPException(400, "activos tiene que ser true o false")
    avisador.activar(d["activos"])
    return {"ok": True, "activos": avisador.activos}


class Recalibracion:
    """Recalibración automática del modelo (src/modelo/recalibrar.py). Busca una candidata cada 7 días con los datos de
    uso real y nunca la adopta sola, la aprueba o la descarta el administrador con su PIN."""
    CADA_S = 7 * 86400

    def __init__(self):
        self.lock = threading.Lock()
        self.buscando = False
        self.mensaje = ""

    def modulo(self):
        import recalibrar          # se importa al usarlo, carga pandas y scipy
        return recalibrar

    def informe(self):
        f = RAIZ / "modelos" / "MOD-001" / "candidatas" / "ultimo_informe.json"
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def candidata(self):
        c = sorted((RAIZ / "modelos" / "MOD-001" / "candidatas").glob("v*/informe.json"))
        return json.loads(c[-1].read_text(encoding="utf-8")) if c else None

    def resumen(self):
        inf, cand = self.informe(), self.candidata()
        r = lambda x: None if x is None else round(x, 2)   # noqa: E731
        return {"buscando": self.buscando, "mensaje": self.mensaje, "fecha": inf and inf.get("fecha"), "estado": inf and inf.get("estado"),
                "motivo": inf and inf.get("motivo"), "version_actual": inf and inf.get("version_actual"),
                "candidata": cand and {"version": cand.get("version_candidata"), "mejora": cand.get("mejora_reciente"),
                                       "actual": r(cand["validacion_reciente"]["actual"]["mae_transitorios"]),
                                       "nueva": r(cand["validacion_reciente"]["candidata"]["mae_transitorios"]),
                                       "parametros": cand.get("parametros")}}

    def buscar(self):
        with self.lock:
            if self.buscando:
                return False
            self.buscando, self.mensaje = True, "buscando una versión mejor con los datos de uso real"

        def tarea():
            try:
                inf = self.modulo().proponer(7)
                self.mensaje = {"candidata": f"hay una versión candidata, {inf.get('version_candidata')}",
                                "sin_mejora": "sin mejora, se mantiene la versión en servicio"}.get(inf["estado"], inf.get("motivo", ""))
                if inf["estado"] == "candidata":
                    avisador.alerta({"codigo": "MOD-CANDIDATA", "nivel": "aviso",
                                     "texto": f"Hay una versión candidata del modelo ({inf['version_candidata']}) que mejora el error a 30 s en {inf['mejora_reciente']:.2f} °C. Apruébala o descártala en el cajón Sistema."})
            except Exception as e:  # noqa: BLE001
                self.mensaje = f"la recalibración falló ({e.__class__.__name__}, {e})"
            finally:
                self.buscando = False
        threading.Thread(target=tarea, daemon=True).start()
        return True

    def periodica(self):
        """Hilo del servidor, comprueba cada hora si toca buscar (más de 7 días desde el último informe)."""
        while True:
            inf = self.informe()
            try:
                desde = time.time() - datetime.fromisoformat(inf["fecha"]).timestamp() if inf else None
            except (KeyError, ValueError):
                desde = None
            if desde is None or desde > self.CADA_S:
                self.buscar()
            time.sleep(3600)

    def reiniciar_servicios(self):
        subprocess.run(["docker", "compose", "--env-file", "config/.env", "restart", "modelo", "usuario"], cwd=RAIZ,
                       capture_output=True, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def aprobar(self):
        c = sorted((RAIZ / "modelos" / "MOD-001" / "candidatas").glob("v*/params.json"))
        if not c:
            return None
        destino = self.modulo().aprobar(c[-1].parent)

        def validar_y_reiniciar():
            self.mensaje = f"{destino.name} aprobada, validando y reiniciando los servicios del modelo"
            subprocess.run([sys.executable, str(RAIZ / "src" / "modelo" / "validar_mod001.py"), "--version", destino.name], cwd=RAIZ,
                           capture_output=True, timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.reiniciar_servicios()
            self.mensaje = f"{destino.name} en servicio"
        threading.Thread(target=validar_y_reiniciar, daemon=True).start()
        return destino.name

    def descartar(self):
        c = sorted((RAIZ / "modelos" / "MOD-001" / "candidatas").glob("v*/params.json"))
        if not c:
            return None
        self.modulo().descartar(c[-1].parent)
        self.mensaje = "candidata descartada, se mantiene la versión en servicio"
        return True


recal = Recalibracion()


def exigir_admin(d):
    if d.get("ficha") not in fichas:
        raise HTTPException(403, "hace falta el rol de administrador")


@app.get("/api/modelo/recalibracion")
def ver_recalibracion():
    return {**recal.resumen(), "informe": recal.informe()}


@app.post("/api/admin/modelo/buscar")
def buscar_candidata(d: dict):
    exigir_admin(d)
    if not recal.buscar():
        raise HTTPException(409, "ya hay una búsqueda en marcha")
    return {"ok": True}


@app.post("/api/admin/modelo/aprobar")
def aprobar_candidata(d: dict):
    exigir_admin(d)
    v = recal.aprobar()
    if v is None:
        raise HTTPException(404, "no hay ninguna versión candidata")
    return {"ok": True, "version": v}


@app.post("/api/admin/modelo/descartar")
def descartar_candidata(d: dict):
    exigir_admin(d)
    if recal.descartar() is None:
        raise HTTPException(404, "no hay ninguna versión candidata")
    return {"ok": True}


@app.post("/api/sim/config")
def sim_config(d: dict):
    exigir_sim()
    cfg = {k: d[k] for k in ("Ta", "carga", "degradacion", "perfil", "semilla") if k in d}
    bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "carga": 0, "degradacion": 1.0, "perfil": None, **cfg}, retenido=True)
    return {"ok": True}


@app.post("/api/sim/ventilador")
def sim_ventilador(d: dict):
    exigir_sim()
    v = d.get("v")
    if v is not None and not (isinstance(v, (int, float)) and 0 <= v <= 100):
        raise HTTPException(400, "el ventilador virtual va de 0 a 100 %")
    bus.publicar("gd/pc1/sim/cmd/fan", {"v": v, "id": uuid.uuid4().hex[:8], "ts": gdbus.ahora_iso(), "motivo": "manual desde el cuadro de mando"})
    return {"ok": True}


# ---------------------------------------------------------------- repetición de episodios (historian)
# Señales que se reproducen, con su nombre corto en la interfaz. Las de texto llegan en el campo v_txt de InfluxDB.
EPISODIO = {"PC1.CPU.temperature": "T", "GD.PC1.temperature.forecast30": "T30", "GD.PC1.temperature.forecast60": "T60",
            "PC1.CPU.power": "P", "PC1.CPU.clock.pcore": "f", "PC1.FAN1.rpm": "rpm", "PC1.CPU.powerlimit.command.feedback": "lim",
            "PC1.CPU.load": "carga", "PC1.GPU.load": "igpu", "PC1.SSD1.temperature": "ssd", "PC1.RAM2.temperature": "ram",
            "GD.PC1.temperature.sin_gemelo": "Tg", "GD.PC1.model.mae30": "mae", "PC1.CPU.cores.temperature": "nuc",
            "GD.PC1.control.modo": "modo", "GD.PC1.model.turbo": "turbo", "GD.PC1.temperature.timetotarget": "tobj"}
NOMBRES_ENSAYO = {"abA": "A/B, perfil de fábrica (sin gemelo)", "abB": "A/B, con el gemelo en automático",
                  "bc1": "Bucle cerrado bc1 (fallido, powercfg colgado)", "bc2": "Bucle cerrado bc2 (límite sin efecto)",
                  "bc3": "Bucle cerrado bc3 (oscilación)", "bc4": "Bucle cerrado bc4 (funciona)"}


@app.get("/api/episodios")
def episodios():
    """Episodios preparados, los ensayos de bucle cerrado guardados en data/ensayos (hora de la primera y la última fila)."""
    out = []
    for f in sorted((RAIZ / "data" / "ensayos").glob("bucle_*.csv")):
        try:
            lineas = f.read_text(encoding="utf-8").strip().splitlines()
            ini, fin = lineas[1].split(",")[0], lineas[-1].split(",")[0]
        except (OSError, IndexError):
            continue
        etiqueta = f.stem.split("_")[1]
        out.append({"id": f.stem, "nombre": NOMBRES_ENSAYO.get(etiqueta, etiqueta), "desde": ini, "hasta": fin})
    return out


@app.get("/api/episodio")
def episodio(desde: str, hasta: str):
    """Serie de 1 s de un tramo del historian (InfluxDB) con las órdenes del control de ese tramo. Como mucho 3 h."""
    from datetime import datetime, timezone
    try:
        t0 = datetime.fromisoformat(desde.replace("Z", "+00:00")).astimezone(timezone.utc)
        t1 = datetime.fromisoformat(hasta.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        raise HTTPException(400, "fechas no válidas, formato ISO 8601")
    if not 0 < (t1 - t0).total_seconds() <= 3 * 3600:
        raise HTTPException(400, "el tramo debe durar entre 1 s y 3 h")
    import ast
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    conjunto = ", ".join(f'"{t}"' for t in EPISODIO)
    consulta = f'''from(bucket: "{env["INFLUX_BUCKET"]}")
      |> range(start: {t0.isoformat()}, stop: {t1.isoformat()})
      |> filter(fn: (r) => r._measurement == "tag" and (r._field == "v" or r._field == "v_txt"))
      |> filter(fn: (r) => contains(value: r.t, set: [{conjunto}]))
      |> keep(columns: ["_time", "_value", "_field", "t"])'''
    # sin aggregateWindow, que tardaba 15 s en 25 min. Los datos ya llegan cada 1, 2 o 5 s y se agrupan aquí por segundo
    filas = {}
    try:
        with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"],
                            timeout=60_000) as c:
            for tabla in c.query_api().query(consulta):
                for r in tabla.records:
                    clave, v = EPISODIO[r.values["t"]], r.get_value()
                    if r.get_field() == "v_txt" and clave == "nuc":
                        try:
                            v = ast.literal_eval(v)
                        except (ValueError, SyntaxError):
                            v = None
                    filas.setdefault(int(r.get_time().timestamp()), {})[clave] = v
    except Exception as e:
        raise HTTPException(503, f"no se pudo consultar el historian, {e}")
    puntos, ult = [], {}
    for t in sorted(filas):                      # las señales lentas (cada 2 o 5 s) se arrastran hasta el siguiente valor
        ult.update({k: v for k, v in filas[t].items() if v is not None})
        if "T" in filas[t]:
            puntos.append({"t": float(t), **ult})
    eventos = []
    db = RAIZ / "data" / "control" / "eventos.sqlite"
    if db.exists():
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        cols = {c[1] for c in con.execute("pragma table_info(cambios)")}
        extra = ", contexto" if "contexto" in cols else ", null"
        a, b = t0.strftime("%Y-%m-%dT%H:%M:%S"), t1.strftime("%Y-%m-%dT%H:%M:%S")
        for ts, ant, nue, mot, T, T30, modo, ctx in con.execute(
                f"select ts, anterior, nuevo, motivo, T, T30, modo{extra} from cambios where ts >= ? and ts <= ? order by ts", (a, b + "Z")):
            eventos.append(dict(ts=ts, anterior=ant, nuevo=nue, motivo=mot, T=T, T30=T30, modo=modo, actuador="limite",
                                contexto=json.loads(ctx) if ctx else None))
        con.close()
    return {"desde": t0.isoformat(), "hasta": t1.isoformat(), "puntos": puntos, "eventos": eventos}


@app.post("/api/maqueta3d")
async def maqueta3d(peticion: Request):
    datos = await peticion.body()
    if not datos.startswith(b"glTF") or len(datos) > 30_000_000:
        raise HTTPException(400, "no es un glTF binario válido")
    destino = RAIZ / "docs" / "maqueta" / "maqueta_PC1.glb"
    destino.write_bytes(datos)
    return {"ok": True, "bytes": len(datos), "fichero": "docs/maqueta/maqueta_PC1.glb"}


@app.post("/api/captura")
async def captura(peticion: Request, vista: str = "general"):
    datos = await peticion.body()
    if not datos.startswith(bytes([0x89]) + b"PNG") or len(datos) > 40_000_000:
        raise HTTPException(400, "no es una imagen PNG válida")
    nombre = "".join(c for c in vista if c.isalnum()) or "escena"
    destino = RAIZ / "docs" / "figuras" / f"escena3d_{nombre}.png"
    destino.write_bytes(datos)
    return {"ok": True, "bytes": len(datos), "fichero": f"docs/figuras/{destino.name}"}


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    try:
        while True:
            await sock.send_text(json.dumps(est.instantanea(), ensure_ascii=False, default=str))
            await asyncio.sleep(0.5)
    except (WebSocketDisconnect, RuntimeError):
        pass


def latido():
    n = 0
    while True:
        time.sleep(1)
        bus.latido(n, "activo", datos=est.src)
        n += 1


def ya_en_marcha(puerto):
    """None si el puerto está libre, True si lo ocupa otro cuadro de mando del gemelo y False si lo ocupa otro programa."""
    import socket
    import urllib.request
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", puerto)) != 0:
            return None
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/modelo", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8550)
    ap.add_argument("--navegador", action="store_true", help="abre el navegador al arrancar")
    a = ap.parse_args()
    if sys.stderr is None:                # con pythonw no hay consola, uvicorn necesita dónde escribir
        (RAIZ / "data" / "logs").mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(RAIZ / "data" / "logs" / "servidor_ihm.log", "a", encoding="utf-8", buffering=1)
    if not DIST.exists():
        sys.exit("falta compilar la interfaz, ejecutar npm run build en src/dashboard/web")
    otro = ya_en_marcha(a.puerto)
    if otro is True:                      # lo arrancó gemelo.ps1 o la tarea de arranque, no hace falta otro
        print(f"El cuadro de mando ya está en marcha en http://127.0.0.1:{a.puerto}")
        if a.navegador:
            webbrowser.open(f"http://127.0.0.1:{a.puerto}")
        return
    if otro is False:
        sys.exit(f"El puerto {a.puerto} lo ocupa otro programa, se puede usar otro con --puerto")
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
    # prioridad por encima de lo normal, como el conector y el vigilante (que van en alta). Con la CPU al 100 % el
    # servidor perdía su latido 2-4 s y los avisos llegaban tarde (09/12)
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), avisos.POR_ENCIMA_DE_NORMAL)
    avisos.NOTIFICADOR.preparar()          # PowerShell de los avisos abierto desde el principio
    bus.arrancar()
    threading.Thread(target=latido, daemon=True).start()
    threading.Thread(target=recal.periodica, daemon=True).start()      # recalibración semanal del modelo (02/12)
    if a.navegador:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{a.puerto}")).start()
    uvicorn.run(app, host="127.0.0.1", port=a.puerto, log_level="warning")


if __name__ == "__main__":
    main()
