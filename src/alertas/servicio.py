"""Servicio de alertas (UD-09, gd-alertas). Punto único de avisos al usuario e informe semanal.

- Reúne todas las alertas que publican los servicios en gd/pc1/alerta y las guarda en data/alertas/alertas.sqlite.
- Reglas propias, evaluadas con cada predicción.
    ALE-MINIMO (alarma, REQ-0034). El límite está en el mínimo de seguridad y la temperatura prevista a 30 s sigue por
      encima de la objetivo. Se emite en el mismo ciclo en que se cumple, es decir, en menos de 2 s.
    ALE-FRENO (aviso). El paquete llega a 94 °C o más, un evento de throttling según la SRS v0.6 (REQ-0140).
    ALE-MODELO (aviso). El modelo pasa a alarma y el control vuelve a fábrica.
  Cada alerta propia queda activa mientras dura la condición y se da por resuelta tras 10 s sin cumplirse.
- Publica la lista de alertas activas en el tag retenido GD.PC1.alerta.activas para el cuadro de mando.
- Informe semanal (REQ-0061). Eventos de throttling evitados, tiempo con límite activo y rendimiento relativo de los
  últimos 7 días, a partir de InfluxDB y del registro de cambios del control. Se genera los lunes a las 8 (hora local),
  al arrancar si el último tiene más de 7 días y a petición en gd/pc1/sistema/informe. Sale en data/informes.
Uso. python src/alertas/servicio.py (en el contenedor gd-alertas)
"""
import json
import logging
import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
import gdbus  # noqa: E402

RAIZ = gdbus.RAIZ
DB = RAIZ / "data" / "alertas" / "alertas.sqlite"
DB_CONTROL = RAIZ / "data" / "control" / "eventos.sqlite"
INFORMES = RAIZ / "data" / "informes"
T_FRENO = 94.0
RESUELTA_S = 10.0


class Alertas:
    def __init__(self):
        self.cfg = {"T_obj": 90.0, "minimo": 60}
        self.v = {}
        self.activas = {}                  # código, dict con nivel, texto, desde, visto (monotonic)
        DB.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(DB, check_same_thread=False)
        self.db.execute("create table if not exists alertas (ts text, origen text, nivel text, codigo text, texto text, extra text)")
        self.db.commit()
        self.bus = gdbus.Servicio("alertas", "ALERTAS", {
            "gd/pc1/alerta": self.al_alerta,
            "gd/pc1/gd/+": self.al_valor,
            "gd/pc1/tag/PC1.CPU.temperature": self.al_valor,
            "gd/pc1/config": self.al_config,
            "gd/pc1/sistema/informe": self.al_peticion_informe,
        })
        self.pedir_informe = False

    # ------------------------------------------------------------ entradas
    def al_config(self, tema, d):
        for k in ("T_obj", "minimo"):
            v = (d.get("control") or {}).get(k)
            if isinstance(v, (int, float)):
                self.cfg[k] = v

    def al_alerta(self, tema, d):
        extra = {k: v for k, v in d.items() if k not in ("ts", "origen", "nivel", "codigo", "texto")}
        self.db.execute("insert into alertas values (?,?,?,?,?,?)", (d.get("ts"), d.get("origen"), d.get("nivel"),
                                                                     d.get("codigo"), d.get("texto"), json.dumps(extra, ensure_ascii=False)))
        self.db.commit()
        if d.get("origen") != "alertas" and d.get("nivel") in ("aviso", "alarma"):   # 60 s como activas, las informativas no
            self.activas[d.get("codigo")] = dict(nivel=d.get("nivel"), texto=d.get("texto"), origen=d.get("origen"),
                                                 desde=d.get("ts"), visto=time.monotonic(), dura=60.0)
            self.publicar_activas()

    def al_peticion_informe(self, tema, d):
        self.pedir_informe = True

    def al_valor(self, tema, d):
        t = d.get("t")
        self.v[t] = d.get("v")
        if t == "GD.PC1.temperature.forecast30":
            self.evaluar()
        elif t == "PC1.CPU.temperature" and d.get("v") is not None and d["v"] >= T_FRENO:
            self.activar("ALE-FRENO", "aviso", f"El procesador ha llegado a {d['v']:.0f} °C y el firmware lo está frenando")

    # ------------------------------------------------------------ reglas
    def activar(self, codigo, nivel, texto, **extra):
        nueva = codigo not in self.activas
        self.activas[codigo] = dict(nivel=nivel, texto=texto, origen="alertas", desde=self.activas.get(codigo, {}).get("desde", gdbus.ahora_iso()),
                                    visto=time.monotonic(), dura=RESUELTA_S)
        if nueva:
            self.bus.alerta(nivel, codigo, texto, **extra)       # también la recibe al_alerta y queda guardada
            logging.warning("alerta %s, %s", codigo, texto)
            self.publicar_activas()

    def evaluar(self):
        T30, L = self.v.get("GD.PC1.temperature.forecast30"), self.v.get("GD.PC1.control.limite")
        if T30 is not None and L is not None and L <= self.cfg["minimo"] and T30 > self.cfg["T_obj"]:
            self.activar("ALE-MINIMO", "alarma", f"El límite está en el mínimo ({L:.0f} %) y la temperatura prevista es de {T30:.1f} °C, "
                                                  "el gemelo no puede evitar el freno térmico", T30=T30, limite=L)
        if self.v.get("GD.PC1.model.estado") == "alarma":
            self.activar("ALE-MODELO", "aviso", "El error del modelo supera los 5 °C, el control ha vuelto al perfil de fábrica")

    def caducar(self):
        ahora = time.monotonic()
        fuera = [c for c, a in self.activas.items() if ahora - a["visto"] > a["dura"]]
        for c in fuera:
            del self.activas[c]
        if fuera:
            logging.info("alertas resueltas %s", fuera)
            self.publicar_activas()

    def publicar_activas(self):
        lista = [dict(codigo=c, nivel=a["nivel"], texto=a["texto"], origen=a["origen"], desde=a["desde"]) for c, a in self.activas.items()]
        self.bus.tag("GD.PC1.alerta.activas", lista)

    # ------------------------------------------------------------ informe semanal
    def informe(self, dias=7):
        from influxdb_client import InfluxDBClient
        env = self.bus.env
        fin = datetime.now(timezone.utc)
        ini = fin - timedelta(days=dias)
        rango = f'range(start: {ini.isoformat()}, stop: {fin.isoformat()})'
        base = f'from(bucket: "{env["INFLUX_BUCKET"]}") |> {rango} |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.src == "real"'
        url = os.environ.get("INFLUX_URL_INTERNA") or env["INFLUX_URL"]
        with InfluxDBClient(url=url, token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"], timeout=120_000) as c:
            q = c.query_api()

            def escalar(flux):
                tablas = q.query(flux)
                return sum(r.get_value() or 0 for t in tablas for r in t.records)
            s_freno = escalar(base + ' and r.t == "PC1.CPU.temperature") |> filter(fn: (r) => r._value >= 94.0) |> count()')
            min_freno = escalar(base + ' and r.t == "PC1.CPU.temperature") |> aggregateWindow(every: 1m, fn: max, createEmpty: false)'
                                       ' |> filter(fn: (r) => r._value >= 94.0) |> count()')
            n_lim = escalar(base + ' and r.t == "PC1.CPU.powerlimit.command.feedback") |> filter(fn: (r) => r._value < 100.0) |> count()')
            n_carga = escalar(base + ' and r.t == "PC1.CPU.load") |> filter(fn: (r) => r._value >= 50.0) |> count()')
            # frecuencia media de los minutos de carga alta, con y sin límite
            filas = q.query(base + ' and (r.t == "PC1.CPU.clock.pcore" or r.t == "PC1.CPU.load" or r.t == "PC1.CPU.powerlimit.command.feedback"))'
                                   ' |> aggregateWindow(every: 1m, fn: mean, createEmpty: false) |> pivot(rowKey: ["_time"], columnKey: ["t"], valueColumn: "_value")')
            f_lib, f_lim = [], []
            for t in filas:
                for r in t.records:
                    f, cg, lim = r.values.get("PC1.CPU.clock.pcore"), r.values.get("PC1.CPU.load"), r.values.get("PC1.CPU.powerlimit.command.feedback")
                    if f is None or cg is None or lim is None or cg < 80:
                        continue
                    (f_lib if lim >= 99.5 else f_lim).append(f)
            # episodios del control, cada bajada desde el 100 % y si en los 60 s siguientes se llegó al freno
            evitados, no_evitados = 0, 0
            if DB_CONTROL.exists():
                cdb = sqlite3.connect(DB_CONTROL)
                ordenes = cdb.execute("select ts from cambios where anterior = 100 and nuevo < 100 and modo = 'automatico' and ok = 1 and ts >= ?",
                                      (ini.isoformat().replace("+00:00", "Z"),)).fetchall()
                cdb.close()
                for (ts,) in ordenes:
                    t0 = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    tmax = escalar(f'from(bucket: "{env["INFLUX_BUCKET"]}") |> range(start: {t0.isoformat()}, stop: {(t0 + timedelta(seconds=60)).isoformat()})'
                                   ' |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.t == "PC1.CPU.temperature") |> max()')
                    if tmax and tmax >= T_FRENO:
                        no_evitados += 1
                    else:
                        evitados += 1
        rend = None
        if f_lib and f_lim:
            rel_lim = (sum(f_lim) / len(f_lim)) / (sum(f_lib) / len(f_lib))
            frac = len(f_lim) / (len(f_lim) + len(f_lib))
            rend = dict(frecuencia_relativa_limitado=round(rel_lim, 3), fraccion_carga_limitada=round(frac, 3),
                        rendimiento_relativo_estimado=round(1 - frac * (1 - rel_lim), 3))
        res = dict(desde=ini.isoformat(timespec="seconds"), hasta=fin.isoformat(timespec="seconds"),
                   throttling=dict(segundos_a_94=int(s_freno), minutos_con_freno=int(min_freno)),
                   episodios_del_gemelo=dict(evitados=evitados, no_evitados=no_evitados),
                   limite_activo_h=round(n_lim * 5 / 3600, 2), carga_alta_h=round(n_carga / 3600, 2), rendimiento=rend,
                   nota="El límite se lee cada 5 s, de ahí el factor 5. Un episodio del gemelo cuenta como evitado si en los 60 s siguientes a la bajada desde el 100 % el paquete no llega a 94 °C. El rendimiento relativo compara la frecuencia media de los minutos con carga del 80 % o más con y sin límite.")
        INFORMES.mkdir(parents=True, exist_ok=True)
        f = INFORMES / f"informe_semanal_{fin.astimezone().strftime('%Y-%m-%d')}.json"
        f.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        self.bus.publicar("gd/pc1/gd/GD.PC1.informe.semanal", {"t": "GD.PC1.informe.semanal", "v": res, "q": 0, "k": 0,
                                                              "ts": gdbus.ahora_iso(), "src": "real", "seq": 1}, retenido=True)
        logging.info("informe semanal en %s", f)
        return res

    def toca_informe(self):
        ahora = datetime.now()
        hechos = sorted(INFORMES.glob("informe_semanal_*.json"))
        if not hechos:
            return True
        ultimo = datetime.strptime(hechos[-1].stem.rsplit("_", 1)[1], "%Y-%m-%d")
        if (ahora - ultimo).days >= 7:
            return True
        return ahora.weekday() == 0 and ahora.hour == 8 and ultimo.date() < ahora.date()

    def ejecutar(self):
        self.bus.arrancar()
        logging.info("alertas en marcha")
        ciclo, t_inf = 0, 0.0
        while not self.bus.parada.wait(1.0):
            self.caducar()
            if self.pedir_informe or (time.monotonic() - t_inf > 600 and self.toca_informe()):
                t_inf, self.pedir_informe = time.monotonic(), False
                try:
                    self.informe()
                except Exception:
                    logging.exception("no se pudo generar el informe semanal")
            self.bus.latido(ciclo, "activo", activas=len(self.activas))
            ciclo += 1
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("alertas")
    Alertas().ejecutar()
