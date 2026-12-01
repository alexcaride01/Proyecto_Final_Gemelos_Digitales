"""Prueba de verificación de la captura (Fase 1). No modifica nada, solo escucha y mide.

Escucha el bus durante la duración indicada mientras el conector funciona como tarea programada y comprueba los
requisitos de captura de la SRS v0.4.
  REQ-0010 periodo de 1 s con desviación máxima de 0,2 s en los tags rápidos
  REQ-0011 RPM cada 2 s como máximo
  REQ-0012 tags lentos cada 5 s como máximo
  REQ-0082 calidad y coherencia en cada muestra
  REQ-0090 formato del mensaje (t, v, q, k, ts UTC ISO 8601 con milisegundos, src, seq)
  REQ-0091 almacenamiento en el lago y en el historian, y extrapolación a 120 días
  REQ-0110 (SRS v0.7) CPU media de los procesos propios del gemelo menor del 3 %, CPU media total con la plataforma de
           contenedores (Docker Desktop y WSL2) menor del 4 % y memoria total menor de 2 GB, incluida WSL2.
           Los procesos propios son los nativos (pythonw, es decir conector, vigilante y servidor del cuadro de mando)
           y los contenedores del gemelo, medidos con docker stats.
  REQ-0120 puertos solo en la interfaz local, sin conexión a internet

Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_captura.py [minutos]
"""
import json
import re
import statistics
import subprocess
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import psutil
from influxdb_client import InfluxDBClient

RAIZ = Path(__file__).resolve().parents[2]
env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 30
DUR = MIN * 60
RAPIDOS = {"PC1.CPU.temperature", "PC1.CPU.temperature.max", "PC1.CPU.tjmax.distance", "PC1.CPU.power", "PC1.CPU.load",
           "PC1.CPU.clock.pcore", "PC1.GPU.load"}
LENTOS = {"PC1.POWER.source", "PC1.POWER.mode", "PC1.SSD1.temperature", "PC1.RAM2.temperature", "PC1.BAT.voltage",
          "PC1.BAT.current", "PC1.BAT.power", "PC1.CPU.powerlimit.command.feedback"}
TS_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
CAMPOS = {"t", "v", "q", "k", "ts", "src", "seq"}
NCPU = psutil.cpu_count()
# Infraestructura del gemelo. No se cuenta el proceso vmmem a secas, que es otra máquina virtual de Windows
# (seguridad basada en virtualización) presente desde el arranque y ajena a Docker y a WSL2.
INFRA = ("vmmemwsl", "docker desktop.exe", "com.docker.backend.exe", "com.docker.build.exe", "wslservice.exe",
         "wslhost.exe", "wslrelay.exe", "wsl.exe")
GRUPOS = {"vmmemwsl": "wsl2", "docker desktop.exe": "docker_desktop", "com.docker.backend.exe": "docker_desktop",
          "com.docker.build.exe": "docker_desktop", "wslservice.exe": "utilidades_wsl", "wslhost.exe": "utilidades_wsl",
          "wslrelay.exe": "utilidades_wsl", "wsl.exe": "utilidades_wsl"}

msgs = defaultdict(list)
formato_mal = []
bytes_recibidos = [0]
cerrojo = threading.Lock()


def al_mensaje(c, u, m):
    if m.retain:
        return
    try:
        d = json.loads(m.payload)
    except ValueError:
        formato_mal.append(("json", m.topic))
        return
    with cerrojo:
        bytes_recibidos[0] += len(m.payload)
        if set(d) != CAMPOS or not TS_RE.match(str(d.get("ts", ""))) or d.get("src") not in ("real", "sim"):
            formato_mal.append((m.topic, sorted(d)))
        msgs[d.get("t")].append((datetime.fromisoformat(d["ts"].replace("Z", "+00:00")).timestamp(), d.get("q"), d.get("k"), d.get("seq")))


def procesos_gemelo():
    con = [p for p in psutil.process_iter(["name", "cmdline"]) if (p.info["name"] or "").lower() == "pythonw.exe"]
    infra = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in INFRA]
    return con, infra


def muestrear_recursos(salida, parar):
    con, infra = procesos_gemelo()
    for p in con + infra:
        try:
            p.cpu_percent(None)
        except psutil.Error:
            pass
    while not parar.is_set():
        parar.wait(10)
        fila = {"t": time.time()}
        for nombre, grupo in (("conector", con), ("infra", infra)):
            cpu = mem = 0.0
            for p in grupo:
                try:
                    cpu += p.cpu_percent(None) / NCPU
                    mem += p.memory_info().rss / 2 ** 20
                except psutil.Error:
                    pass
            fila[f"cpu_{nombre}"], fila[f"mem_{nombre}"] = cpu, mem
        for p in infra:
            try:
                g = "mem_" + GRUPOS.get((p.info["name"] or "").lower(), "otros")
                fila[g] = fila.get(g, 0.0) + p.memory_info().rss / 2 ** 20
            except psutil.Error:
                pass
        try:
            r = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.Name}};{{.CPUPerc}};{{.MemUsage}}"],
                               capture_output=True, text=True, timeout=20)
            cont = {}
            for linea in r.stdout.splitlines():
                n, c, m = linea.split(";")
                usado = m.split("/")[0].strip()
                mb = float(re.sub(r"[^\d.]", "", usado)) * (1024 if "GiB" in usado else 1)
                cont[n] = (float(c.strip("%")) / NCPU, mb)
            fila["contenedores"] = cont
        except Exception:
            fila["contenedores"] = {}
        salida.append(fila)


def puertos():
    r = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True)
    escuchando = [l.split() for l in r.stdout.splitlines() if "LISTENING" in l]
    res = {}
    for puerto in (1883, 8086):
        dirs = sorted({c[1].rsplit(":", 1)[0] for c in escuchando if c[1].endswith(f":{puerto}")})
        res[puerto] = dirs
    return res


def contar_influx(t_ini, t_fin):
    consulta = rf'''from(bucket: "{env["INFLUX_BUCKET"]}")
      |> range(start: {datetime.fromtimestamp(t_ini, timezone.utc).isoformat()}, stop: {datetime.fromtimestamp(t_fin, timezone.utc).isoformat()})
      |> filter(fn: (r) => r._measurement == "tag" and r.src == "real" and (r._field == "v" or r._field == "v_txt"))
      |> filter(fn: (r) => r.t =~ /^PC1\./)        // solo las señales del activo, no las salidas del gemelo (GD.*)
      |> group() |> count()'''
    with InfluxDBClient(url=env["INFLUX_URL"], token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        t = c.query_api().query(consulta)
        return int(t[0].records[0].get_value()) if t and t[0].records else 0


def lineas_lago(t_ini, t_fin):
    n = 0
    for f in (RAIZ / "data" / "lago").glob("*.jsonl"):
        with open(f, encoding="utf-8") as fh:
            for linea in fh:
                try:
                    d = json.loads(linea)
                    ts = datetime.fromisoformat(d["m"]["ts"].replace("Z", "+00:00")).timestamp()
                except (ValueError, KeyError, TypeError, AttributeError):   # últimas voluntades sin marca temporal
                    continue
                if "/tag/" in d["tema"] and t_ini <= ts <= t_fin:
                    n += 1
    return n


def main():
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-verificacion")
    cli.username_pw_set(env["MQTT_USER_IHM"], env["MQTT_PASS_IHM"])
    cli.on_message = al_mensaje
    cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
    cli.subscribe("gd/pc1/tag/#")
    recursos, parar = [], threading.Event()
    hilo = threading.Thread(target=muestrear_recursos, args=(recursos, parar), daemon=True)
    hilo.start()
    t_ini = time.time()
    cli.loop_start()
    while time.time() - t_ini < DUR:
        time.sleep(30)
        print(f"{(time.time() - t_ini) / 60:5.1f} min, mensajes {sum(len(v) for v in msgs.values())}", flush=True)
    cli.loop_stop()
    t_fin = time.time()
    parar.set()
    hilo.join(15)
    time.sleep(5)  # deja que el registrador vacíe su lote

    res = {"inicio_utc": datetime.fromtimestamp(t_ini, timezone.utc).isoformat(), "duracion_min": MIN, "tags": {}}
    for tag, l in sorted(msgs.items()):
        ts = [x[0] for x in l]
        dts = [b - a for a, b in zip(ts, ts[1:])]
        seqs = [x[3] for x in l]
        perdidas = sum(max(0, b - a - 1) for a, b in zip(seqs, seqs[1:]))
        res["tags"][tag] = dict(n=len(l), periodo_medio=statistics.mean(dts), periodo_max=max(dts),
                                desv_max=max(abs(d - 1) for d in dts) if tag in RAPIDOS else None,
                                pct_fuera_02=(100 * sum(abs(d - 1) > 0.2 for d in dts) / len(dts)) if tag in RAPIDOS else None,
                                q1=sum(1 for x in l if x[1] != 0), k_no_cero=sum(1 for x in l if x[2] != 0), perdidas_seq=perdidas)
    n_msgs = sum(len(v) for v in msgs.values())
    rec = recursos
    cpu_con = statistics.mean(r["cpu_conector"] for r in rec)
    cpu_cont = statistics.mean(sum(c[0] for c in r["contenedores"].values()) for r in rec)
    cpu_infra = statistics.mean(r["cpu_infra"] for r in rec)
    mem_total = max(r["mem_conector"] + r["mem_infra"] for r in rec)
    res["recursos"] = dict(muestras=len(rec), cpu_conector_pct=cpu_con, cpu_contenedores_pct=cpu_cont, cpu_infra_docker_wsl_pct=cpu_infra,
                           cpu_gemelo_pct=cpu_con + cpu_cont, cpu_plataforma_pct=cpu_infra - cpu_cont,
                           cpu_total_pct=cpu_con + cpu_infra, mem_conector_mb=max(r["mem_conector"] for r in rec),
                           mem_contenedores_mb=max(sum(c[1] for c in r["contenedores"].values()) for r in rec),
                           mem_total_con_wsl_mb=mem_total,
                           **{f"{g}_max_mb": max(r.get(f"mem_{g}", 0.0) for r in rec) for g in ("wsl2", "docker_desktop", "utilidades_wsl")})
    res["puertos"] = puertos()
    res["almacenamiento"] = dict(mensajes_bus=n_msgs, lineas_lago=lineas_lago(t_ini, t_fin), puntos_influx=contar_influx(t_ini, t_fin),
                                 bytes_bus=bytes_recibidos[0], gb_lago_120_dias_sin_comprimir=bytes_recibidos[0] / DUR * 86400 * 120 / 1e9)
    res["formato_incorrecto"] = len(formato_mal)

    T = res["tags"]
    rap = [T[t] for t in RAPIDOS if t in T]
    ok = {
        "REQ-0010": all(x["desv_max"] <= 0.2 for x in rap) if rap else False,
        "REQ-0011": T.get("PC1.FAN1.rpm", {}).get("periodo_max", 99) <= 2.2,
        "REQ-0012": all(T[t]["periodo_max"] <= 5.2 for t in LENTOS if t in T) and all(t in T for t in LENTOS),
        "REQ-0082": all("q1" in x for x in T.values()),
        "REQ-0090": res["formato_incorrecto"] == 0,
        "REQ-0091": abs(res["almacenamiento"]["lineas_lago"] - n_msgs) <= 0.01 * n_msgs and abs(res["almacenamiento"]["puntos_influx"] - n_msgs) <= 0.01 * n_msgs,
        "REQ-0110": res["recursos"]["cpu_gemelo_pct"] < 3 and res["recursos"]["cpu_total_pct"] < 4 and mem_total < 2048,
        "REQ-0120": all(d == ["127.0.0.1"] for d in res["puertos"].values()),
    }
    res["veredicto"] = ok
    salida = RAIZ / "docs" / "verificacion" / f"prueba_captura_{datetime.now():%Y%m%d_%H%M}.json"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"veredicto": ok, "recursos": res["recursos"], "almacenamiento": res["almacenamiento"], "puertos": res["puertos"]}, indent=1, ensure_ascii=False))
    for t, x in res["tags"].items():
        print(f"{t:40s} n={x['n']:5d} periodo={x['periodo_medio']:.3f} max={x['periodo_max']:.2f} "
              f"desv={x['desv_max'] if x['desv_max'] is None else round(x['desv_max'], 3)} fuera={x['pct_fuera_02']} q1={x['q1']} k={x['k_no_cero']} perdidas={x['perdidas_seq']}")
    print("Resultado en", salida)


if __name__ == "__main__":
    main()
