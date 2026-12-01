"""VERSIÓN ANTERIOR del cuadro de mando (Flet 0.28.3). Sustituida el 24/11 por el cuadro de mando 3D de
src/dashboard/servidor.py y src/dashboard/web (React, Three.js y Tailwind). Se conserva como alternativa ligera.

Cuadro de mando del gemelo digital térmico (UD-12, gd-ihm). Flet 0.28.3, estética cyberpunk.

Pestañas
- Monitor. Anillos de temperatura y carga de la CPU, carga de la gráfica integrada y RPM del ventilador, potencia,
  frecuencia, límite aplicado, temperatura real frente a la prevista a 30 s (la curva prevista va adelantada 30 s) y
  testigo de throttling inminente que parpadea mientras la prevista supera la objetivo menos el margen (REQ-0050).
- Acciones. Historial de las órdenes del gemelo con la predicción que motivó cada una (REQ-0052).
- Escenarios. Qué pasaría en los 10 min siguientes si se mantiene la carga, si se aplica un límite o si el ventilador
  virtual gira un 15 % más rápido, este último marcado como simulado (REQ-0040).
- Sistema. Estado de cada servicio, alertas activas, pausa y reanudación del modo automático con una sola acción
  (la pausa deja el límite al 100 %), ajustes de administrador protegidos con PIN e informe semanal (REQ-0130, REQ-0084).
Una marca permanente indica si los datos son reales o simulados (REQ-0070) y el modo recomendación muestra el límite
propuesto sin aplicarlo (REQ-0035).

Datos. Un cliente MQTT (usuario IHM, solo lectura salvo la configuración, los escenarios y las órdenes de sistema)
recibe los mensajes en su hilo y guarda el último estado. Una tarea asyncio redibuja cada 100 ms solo lo que cambia,
de modo que la interfaz no se congela y las animaciones van a la tasa de la pantalla.
Uso. .venv\\Scripts\\python.exe src\\dashboard\\main.py [--puerto 8550] [--escritorio] [--sin-navegador]
     (por defecto abre el navegador en http://127.0.0.1:8550, solo en la interfaz local, REQ-0120)
"""
import argparse
import asyncio
import collections
import json
import os
import sqlite3
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import flet as ft

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

# ------------------------------------------------------------------ paleta
FONDO = "#0F172A"
FONDO2 = "#0B1120"
CIAN = "#22D3EE"
CIAN_OSC = "#0891B2"
NARANJA = "#EA580C"
NARANJA_NEON = "#FB923C"
ROJO = "#F43F5E"
VERDE = "#34D399"
VIOLETA = "#A78BFA"
AMARILLO = "#FACC15"
TEXTO = "#E2E8F0"
TENUE = "#64748B"
MONO = "Consolas"
SANS = "Segoe UI"
VENTANA_S = 300
UMBRAL_DEF = 88.0


def vidrio(contenido, color=CIAN, padding=16, expand=None, width=None, height=None):
    """Tarjeta de cristal translúcido con borde fino brillante (glassmorphism)."""
    return ft.Container(
        content=contenido, padding=padding, expand=expand, width=width, height=height,
        bgcolor=ft.Colors.with_opacity(0.05, "#FFFFFF"),
        border=ft.border.all(1, ft.Colors.with_opacity(0.35, color)),
        border_radius=ft.border_radius.all(16), blur=ft.Blur(12, 12, ft.BlurTileMode.MIRROR),
        shadow=ft.BoxShadow(blur_radius=24, spread_radius=0, color=ft.Colors.with_opacity(0.18, color)),
        animate=ft.Animation(400, ft.AnimationCurve.EASE_OUT))


def titulo(texto, color=CIAN):
    return ft.Text(texto.upper(), size=11, weight=ft.FontWeight.BOLD, color=color, font_family=MONO,
                   style=ft.TextStyle(letter_spacing=2))


def color_temperatura(T, umbral=UMBRAL_DEF):
    if T is None:
        return TENUE
    if T >= umbral:
        return ROJO
    if T >= umbral - 8:
        return NARANJA_NEON
    return CIAN


# ------------------------------------------------------------------ estado compartido con el hilo MQTT
class Estado:
    def __init__(self):
        self.lock = threading.Lock()
        self.v = {}                    # tag, valor
        self.src = "real"
        self.serie = collections.deque(maxlen=VENTANA_S + 60)   # (epoch, T, T30, rpm, limite)
        self.eventos = collections.deque(maxlen=200)
        self.alertas = []
        self.servicios = {}
        self.config = {}
        self.escenario = None
        self.informe = None
        self.version = 0               # sube con cada cambio, la interfaz solo redibuja si cambia
        self.t_ultimo = 0.0

    def tag(self, tema, d):
        with self.lock:
            t = d.get("t")
            self.v[t] = d.get("v")
            if t == "PC1.CPU.temperature":
                self.src = d.get("src", "real")
                self.t_ultimo = time.time()
                self.serie.append((time.time(), d.get("v"), self.v.get("GD.PC1.temperature.forecast30"),
                                   self.v.get("PC1.FAN1.rpm"), self.v.get("PC1.CPU.powerlimit.command.feedback")))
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
            self.escenario = d
            self.version += 1


# ------------------------------------------------------------------ componentes
class Anillo(ft.Stack):
    def __init__(self, etiqueta, unidad, maximo, color=CIAN, tam=150):
        self.maximo, self.unidad = maximo, unidad
        self.anillo = ft.ProgressRing(value=0, stroke_width=11, color=color, width=tam, height=tam,
                                      bgcolor=ft.Colors.with_opacity(0.10, color), stroke_cap=ft.StrokeCap.ROUND)
        self.valor = ft.Text("--", size=30, weight=ft.FontWeight.BOLD, color=TEXTO, font_family=MONO)
        self.sub = ft.Text(unidad, size=11, color=TENUE, font_family=MONO)
        self.etq = ft.Text(etiqueta.upper(), size=10, color=color, font_family=MONO, weight=ft.FontWeight.BOLD)
        centro = ft.Container(ft.Column([self.etq, self.valor, self.sub], spacing=0, alignment=ft.MainAxisAlignment.CENTER,
                                        horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                              alignment=ft.alignment.center, width=tam, height=tam)
        halo = ft.Container(width=tam, height=tam, border_radius=tam, shadow=ft.BoxShadow(blur_radius=30, color=ft.Colors.with_opacity(0.25, color)))
        super().__init__([halo, self.anillo, centro], width=tam, height=tam)
        self.halo = halo

    def poner(self, v, color=None, decimales=0):
        if v is None:
            self.valor.value, self.anillo.value = "--", 0
        else:
            self.valor.value = f"{v:.{decimales}f}"
            self.anillo.value = max(0.0, min(1.0, v / self.maximo))
        if color:
            self.anillo.color = color
            self.anillo.bgcolor = ft.Colors.with_opacity(0.10, color)
            self.etq.color = color
            self.halo.shadow = ft.BoxShadow(blur_radius=30, color=ft.Colors.with_opacity(0.25, color))


def dato(etiqueta, color=CIAN):
    valor = ft.Text("--", size=22, weight=ft.FontWeight.BOLD, color=TEXTO, font_family=MONO)
    tarjeta = vidrio(ft.Column([titulo(etiqueta, color), valor], spacing=4), color=color, padding=12, expand=1)
    return tarjeta, valor


class Dashboard:
    def __init__(self, page: ft.Page, est: Estado, bus: gdbus.Servicio):
        self.page, self.est, self.bus = page, est, bus
        self.version_vista = -1
        self.parpadeo = False
        self.admin = False
        self.pin = gdbus.leer_env().get("IHM_PIN_ADMIN") or os.environ.get("IHM_PIN_ADMIN")
        page.title = "Gemelo térmico PC1"
        page.bgcolor = FONDO
        page.theme_mode = ft.ThemeMode.DARK
        page.theme = ft.Theme(font_family=SANS, color_scheme_seed=CIAN)
        page.padding = 18
        page.decoration = ft.BoxDecoration(gradient=ft.RadialGradient(center=ft.alignment.top_left, radius=1.6,
                                                                       colors=["#111C35", FONDO, FONDO2]))
        page.add(self.construir())

    # -------------------------------------------------------------- estructura
    def construir(self):
        self.badge_src = ft.Container(ft.Text("DATOS REALES", size=11, weight=ft.FontWeight.BOLD, font_family=MONO, color=FONDO),
                                      bgcolor=VERDE, padding=ft.padding.symmetric(4, 10), border_radius=20)
        self.chip_modo = ft.Container(ft.Text("--", size=11, weight=ft.FontWeight.BOLD, font_family=MONO, color=CIAN),
                                      border=ft.border.all(1, CIAN), padding=ft.padding.symmetric(4, 10), border_radius=20)
        self.reloj = ft.Text("", size=12, color=TENUE, font_family=MONO)
        cabecera = ft.Row([
            ft.Column([ft.Text("GEMELO DIGITAL TÉRMICO", size=22, weight=ft.FontWeight.BOLD, color=TEXTO, font_family=MONO,
                               style=ft.TextStyle(letter_spacing=3, shadow=ft.BoxShadow(blur_radius=14, color=CIAN))),
                       ft.Text("PC1  ·  Intel Core i7-13620H  ·  predicción a 30 s y límite anticipado", size=12, color=TENUE, font_family=MONO)],
                      spacing=2),
            ft.Row([self.badge_src, self.chip_modo, self.reloj], spacing=10)],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        tabs = ft.Tabs(selected_index=0, animation_duration=250, expand=1, indicator_color=CIAN, label_color=CIAN,
                       unselected_label_color=TENUE, divider_color=ft.Colors.with_opacity(0.1, CIAN),
                       tabs=[ft.Tab(text="Monitor", icon=ft.Icons.SPEED, content=self.pestana_monitor()),
                             ft.Tab(text="Acciones", icon=ft.Icons.HISTORY, content=self.pestana_acciones()),
                             ft.Tab(text="Escenarios", icon=ft.Icons.SCIENCE, content=self.pestana_escenarios()),
                             ft.Tab(text="Sistema", icon=ft.Icons.MEMORY, content=self.pestana_sistema())])
        return ft.Column([cabecera, tabs], expand=True, spacing=10)

    def pestana_monitor(self):
        self.a_temp = Anillo("CPU temp", "°C", 100)
        self.a_carga = Anillo("CPU carga", "%", 100, VIOLETA)
        self.a_igpu = Anillo("iGPU carga", "%", 100, CIAN_OSC)
        self.a_rpm = Anillo("Ventilador", "RPM", 5400, VERDE)
        anillos = vidrio(ft.Row([self.a_temp, self.a_carga, self.a_igpu, self.a_rpm], alignment=ft.MainAxisAlignment.SPACE_AROUND),
                         padding=18)
        self.c_p, self.t_p = dato("Potencia W")
        self.c_f, self.t_f = dato("Frecuencia MHz", VIOLETA)
        self.c_l, self.t_l = dato("Límite %", NARANJA_NEON)
        self.c_30, self.t_30 = dato("Prevista 30 s °C")
        self.c_60, self.t_60 = dato("Prevista 60 s °C")
        datos = ft.Row([self.c_p, self.c_f, self.c_l, self.c_30, self.c_60], spacing=10)
        # gráfica de líneas
        self.s_real = ft.LineChartData(data_points=[], stroke_width=3, color=CIAN, curved=True, stroke_cap_round=True,
                                       below_line_bgcolor=ft.Colors.with_opacity(0.08, CIAN))
        self.s_pred = ft.LineChartData(data_points=[], stroke_width=2, color=NARANJA_NEON, curved=True, dash_pattern=[6, 4])
        self.s_rpm = ft.LineChartData(data_points=[], stroke_width=1.5, color=ft.Colors.with_opacity(0.7, VERDE), curved=True)
        self.s_lim = ft.LineChartData(data_points=[], stroke_width=1.5, color=ft.Colors.with_opacity(0.8, VIOLETA))
        self.s_umbral = ft.LineChartData(data_points=[], stroke_width=1, color=ft.Colors.with_opacity(0.6, ROJO), dash_pattern=[2, 4])
        self.grafica = ft.LineChart(
            data_series=[self.s_umbral, self.s_rpm, self.s_lim, self.s_real, self.s_pred], min_y=30, max_y=100,
            min_x=-VENTANA_S, max_x=30, expand=True, interactive=False,
            horizontal_grid_lines=ft.ChartGridLines(interval=10, color=ft.Colors.with_opacity(0.06, TEXTO), width=1),
            vertical_grid_lines=ft.ChartGridLines(interval=60, color=ft.Colors.with_opacity(0.06, TEXTO), width=1),
            left_axis=ft.ChartAxis(labels_size=36, labels_interval=10,
                                   labels=[ft.ChartAxisLabel(value=v, label=ft.Text(f"{v}", size=10, color=TENUE, font_family=MONO)) for v in range(30, 101, 10)]),
            bottom_axis=ft.ChartAxis(labels_size=24,
                                     labels=[ft.ChartAxisLabel(value=v, label=ft.Text("ahora" if v == 0 else f"{v:+d} s", size=10, color=TENUE, font_family=MONO))
                                             for v in (-300, -240, -180, -120, -60, 0, 30)]))
        leyenda = ft.Row([self.ley(CIAN, "real °C"), self.ley(NARANJA_NEON, "prevista a 30 s °C"), self.ley(VERDE, "ventilador (RPM / 54)"),
                          self.ley(VIOLETA, "límite %"), self.ley(ROJO, "umbral de actuación")], spacing=16, wrap=True)
        graf = vidrio(ft.Column([titulo("Temperatura real frente a la prevista por el gemelo"), leyenda, self.grafica], expand=True),
                      expand=True)
        # estado del sistema y testigo
        self.testigo = ft.Container(width=46, height=46, border_radius=46, bgcolor=VERDE, animate_opacity=ft.Animation(350, ft.AnimationCurve.EASE_IN_OUT),
                                    shadow=ft.BoxShadow(blur_radius=26, spread_radius=2, color=VERDE))
        self.t_testigo = ft.Text("NOMINAL", size=18, weight=ft.FontWeight.BOLD, color=VERDE, font_family=MONO)
        self.t_testigo2 = ft.Text("sin riesgo de throttling en los próximos 30 s", size=12, color=TENUE)
        self.t_modelo = ft.Text("--", size=12, color=TEXTO, font_family=MONO)
        self.t_control = ft.Text("--", size=12, color=TEXTO, font_family=MONO)
        self.t_recom = ft.Text("", size=12, color=AMARILLO, font_family=MONO)
        self.t_turbo = ft.Text("--", size=12, color=TEXTO, font_family=MONO)
        self.tarjeta_estado = vidrio(ft.Column([
            titulo("Estado del sistema"),
            ft.Row([self.testigo, ft.Column([self.t_testigo, self.t_testigo2], spacing=2, expand=True)], spacing=14),
            ft.Divider(color=ft.Colors.with_opacity(0.1, CIAN)),
            self.fila("Modelo", self.t_modelo), self.fila("Control", self.t_control), self.fila("Turbo", self.t_turbo), self.t_recom],
            spacing=8), width=360)
        return ft.Container(ft.Column([anillos, datos, ft.Row([graf, self.tarjeta_estado], expand=True, spacing=10,
                                                              vertical_alignment=ft.CrossAxisAlignment.STRETCH)],
                                      expand=True, spacing=10), padding=ft.padding.only(top=10), expand=True)

    def pestana_acciones(self):
        self.tabla_ev = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(c, color=CIAN, font_family=MONO, size=12)) for c in ("Hora", "Límite", "Motivo", "T °C", "Prevista 30 s °C", "Modo")],
            rows=[], heading_row_height=36, data_row_min_height=32, column_spacing=24,
            border=ft.border.all(1, ft.Colors.with_opacity(0.2, CIAN)), border_radius=12,
            horizontal_lines=ft.BorderSide(1, ft.Colors.with_opacity(0.06, TEXTO)))
        return ft.Container(vidrio(ft.Column([titulo("Historial de acciones del gemelo"),
                                              ft.Text("Cada cambio del límite del procesador con la predicción que lo motivó", size=12, color=TENUE),
                                              ft.Column([self.tabla_ev], scroll=ft.ScrollMode.AUTO, expand=True)], expand=True), expand=True),
                            padding=ft.padding.only(top=10), expand=True)

    def pestana_escenarios(self):
        self.sl_lim = ft.Slider(min=60, max=100, divisions=8, value=80, label="{value} %", active_color=NARANJA_NEON, width=260)
        b = lambda texto, color, fn: ft.OutlinedButton(texto, on_click=fn, style=ft.ButtonStyle(
            color=color, side=ft.BorderSide(1, color), shape=ft.RoundedRectangleBorder(radius=10), padding=16))
        controles = vidrio(ft.Column([
            titulo("Qué pasaría en los próximos 10 minutos"),
            b("Mantener la carga actual", CIAN, lambda e: self.pedir("mantener", None)),
            ft.Row([b("Aplicar un límite", NARANJA_NEON, lambda e: self.pedir("limite", int(self.sl_lim.value))), self.sl_lim]),
            b("Ventilador un 15 % más rápido (simulado)", VERDE, lambda e: self.pedir("rpm", 15)),
            ft.Text("El ventilador real no se puede mover desde el software. Este caso usa el ventilador virtual del modelo.", size=11, color=TENUE)],
            spacing=14), width=440)
        self.e_serie = ft.LineChartData(data_points=[], stroke_width=3, color=CIAN, curved=True,
                                        below_line_bgcolor=ft.Colors.with_opacity(0.08, CIAN))
        self.e_obj = ft.LineChartData(data_points=[], stroke_width=1, color=ft.Colors.with_opacity(0.7, ROJO), dash_pattern=[3, 4])
        self.e_graf = ft.LineChart(data_series=[self.e_obj, self.e_serie], min_y=30, max_y=100, min_x=0, max_x=600, expand=True,
                                   horizontal_grid_lines=ft.ChartGridLines(interval=10, color=ft.Colors.with_opacity(0.06, TEXTO), width=1),
                                   left_axis=ft.ChartAxis(labels_size=36, labels=[ft.ChartAxisLabel(value=v, label=ft.Text(f"{v}", size=10, color=TENUE)) for v in range(30, 101, 10)]),
                                   bottom_axis=ft.ChartAxis(labels_size=24, labels=[ft.ChartAxisLabel(value=v, label=ft.Text(f"{v // 60} min", size=10, color=TENUE)) for v in range(0, 601, 120)]))
        self.e_res = ft.Text("Elige un escenario", size=14, color=TEXTO, font_family=MONO)
        self.e_nota = ft.Text("", size=12, color=AMARILLO)
        res = vidrio(ft.Column([titulo("Resultado"), self.e_res, self.e_nota, self.e_graf], expand=True), expand=True)
        return ft.Container(ft.Row([controles, res], expand=True, spacing=10, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
                            padding=ft.padding.only(top=10), expand=True)

    def pestana_sistema(self):
        self.tabla_srv = ft.Column(spacing=6)
        self.lista_alertas = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
        self.b_pausa = ft.FilledButton("Pausar el gemelo", icon=ft.Icons.PAUSE_CIRCLE, on_click=self.pausar,
                                       style=ft.ButtonStyle(bgcolor=NARANJA, color=TEXTO, shape=ft.RoundedRectangleBorder(radius=10), padding=18))
        self.pin_campo = ft.TextField(label="PIN de administrador", password=True, can_reveal_password=True, width=220,
                                      border_color=CIAN_OSC, on_submit=self.entrar_admin)
        self.sl_obj = ft.Slider(min=70, max=95, divisions=25, value=90, label="{value} °C", disabled=True, active_color=ROJO, width=300)
        self.sl_min = ft.Slider(min=60, max=100, divisions=8, value=60, label="{value} %", disabled=True, active_color=NARANJA_NEON, width=300)
        self.b_guardar = ft.OutlinedButton("Guardar ajustes", disabled=True, on_click=self.guardar_ajustes)
        self.t_admin = ft.Text("Los ajustes de seguridad solo se pueden cambiar con el rol de administrador", size=11, color=TENUE)
        self.t_informe = ft.Text("", size=12, color=TEXTO, font_family=MONO, selectable=True)
        servicios = vidrio(ft.Column([titulo("Servicios del gemelo"), self.tabla_srv], spacing=10), width=380)
        control = vidrio(ft.Column([
            titulo("Modo automático"), ft.Text("La pausa deja el límite del procesador al 100 % (perfil de fábrica)", size=11, color=TENUE),
            self.b_pausa, ft.Divider(color=ft.Colors.with_opacity(0.1, CIAN)),
            titulo("Administración", NARANJA_NEON), ft.Row([self.pin_campo, ft.OutlinedButton("Entrar", on_click=self.entrar_admin)]),
            self.t_admin, ft.Text("Temperatura objetivo", size=12, color=TEXTO), self.sl_obj,
            ft.Text("Límite mínimo de seguridad", size=12, color=TEXTO), self.sl_min, self.b_guardar], spacing=10), width=420)
        alertas = vidrio(ft.Column([titulo("Alertas activas", ROJO), self.lista_alertas, ft.Divider(color=ft.Colors.with_opacity(0.1, CIAN)),
                                    ft.Row([titulo("Informe semanal"), ft.TextButton("Generar ahora", on_click=self.pedir_informe)]),
                                    self.t_informe], expand=True), color=ROJO, expand=True)
        return ft.Container(ft.Row([servicios, control, alertas], expand=True, spacing=10, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
                            padding=ft.padding.only(top=10), expand=True)

    @staticmethod
    def ley(color, texto):
        return ft.Row([ft.Container(width=14, height=3, bgcolor=color, border_radius=2), ft.Text(texto, size=11, color=TENUE)], spacing=6, tight=True)

    @staticmethod
    def fila(etq, ctrl):
        return ft.Row([ft.Text(etq, size=12, color=TENUE, width=70), ctrl], spacing=8)

    # -------------------------------------------------------------- acciones del usuario
    def publicar_config(self, **cambios):
        with self.est.lock:
            ctl = dict((self.est.config or {}).get("control") or {})
        ctl.update(cambios)
        self.bus.publicar("gd/pc1/config", {**(self.est.config or {}), "control": ctl}, retenido=True)

    def pausar(self, e):
        modo = (self.est.v.get("GD.PC1.control.modo") or "")
        self.publicar_config(modo="automatico" if modo == "apagado" else "apagado")

    def entrar_admin(self, e):
        if self.pin and self.pin_campo.value == self.pin:
            self.admin = True
            self.t_admin.value, self.t_admin.color = "Rol de administrador activo", VERDE
            ctl = (self.est.config or {}).get("control") or {}
            self.sl_obj.value, self.sl_min.value = ctl.get("T_obj", 90), ctl.get("minimo", 60)
        else:
            self.t_admin.value, self.t_admin.color = ("PIN incorrecto" if self.pin else "No hay PIN configurado en config/.env"), ROJO
        for c in (self.sl_obj, self.sl_min, self.b_guardar):
            c.disabled = not self.admin
        self.pin_campo.value = ""
        self.page.update()

    def guardar_ajustes(self, e):
        if self.admin:
            self.publicar_config(T_obj=float(self.sl_obj.value), minimo=int(self.sl_min.value))
            self.t_admin.value = f"Guardado, objetivo {self.sl_obj.value:.0f} °C y mínimo {self.sl_min.value:.0f} %"
            self.page.update()

    def pedir(self, tipo, valor):
        self.e_res.value, self.e_nota.value = "Calculando...", ""
        self.page.update()
        self.bus.publicar("gd/pc1/escenario/peticion", {"id": uuid.uuid4().hex[:8], "tipo": tipo, "valor": valor, "ts": gdbus.ahora_iso()})

    def pedir_informe(self, e):
        self.bus.publicar("gd/pc1/sistema/informe", {"ts": gdbus.ahora_iso()})
        self.t_informe.value = "Generando el informe de los últimos 7 días..."
        self.page.update()

    # -------------------------------------------------------------- redibujo
    def refrescar(self):
        est = self.est
        with est.lock:
            v = dict(est.v)
            serie = list(est.serie)
            eventos = list(est.eventos)[:60]
            alertas = list(est.alertas)
            servicios = dict(est.servicios)
            config = dict(est.config or {})
            escenario = est.escenario
            informe = est.informe
            src = est.src
            t_ultimo = est.t_ultimo
        ctl = config.get("control") or {}
        T_obj = float(ctl.get("T_obj", 90))
        umbral = T_obj - float(ctl.get("margen", 2))
        T, T30, T60 = v.get("PC1.CPU.temperature"), v.get("GD.PC1.temperature.forecast30"), v.get("GD.PC1.temperature.forecast60")
        # cabecera
        sim = src == "sim"
        self.badge_src.bgcolor = AMARILLO if sim else VERDE
        self.badge_src.content.value = "DATOS SIMULADOS" if sim else "DATOS REALES"
        if time.time() - t_ultimo > 5:
            self.badge_src.bgcolor, self.badge_src.content.value = ROJO, "SIN DATOS"
        modo = v.get("GD.PC1.control.modo") or "--"
        col_modo = {"automatico": CIAN, "recomendacion": AMARILLO, "apagado": NARANJA_NEON}.get(modo, TENUE)
        self.chip_modo.content.value, self.chip_modo.content.color = {"automatico": "AUTOMÁTICO", "recomendacion": "RECOMENDACIÓN", "apagado": "EN PAUSA"}.get(modo, modo.upper()), col_modo
        self.chip_modo.border = ft.border.all(1, col_modo)
        self.b_pausa.text = "Reanudar el gemelo" if modo == "apagado" else "Pausar el gemelo"
        self.b_pausa.icon = ft.Icons.PLAY_CIRCLE if modo == "apagado" else ft.Icons.PAUSE_CIRCLE
        self.b_pausa.style.bgcolor = CIAN_OSC if modo == "apagado" else NARANJA
        # anillos y datos
        self.a_temp.poner(T, color_temperatura(T, umbral))
        self.a_carga.poner(v.get("PC1.CPU.load"))
        self.a_igpu.poner(v.get("PC1.GPU.load"))
        self.a_rpm.poner(v.get("PC1.FAN1.rpm"))
        fmt = lambda x, d=1: "--" if x is None else f"{x:.{d}f}"
        self.t_p.value, self.t_f.value = fmt(v.get("PC1.CPU.power")), fmt(v.get("PC1.CPU.clock.pcore"), 0)
        self.t_l.value = fmt(v.get("PC1.CPU.powerlimit.command.feedback"), 0)
        self.t_30.value, self.t_60.value = fmt(T30), fmt(T60)
        self.t_30.color = color_temperatura(T30, umbral)
        self.t_60.color = color_temperatura(T60, umbral)
        # gráfica
        ahora = time.time()
        pts = [(s[0] - ahora, s) for s in serie if ahora - s[0] <= VENTANA_S]
        self.s_real.data_points = [ft.LineChartDataPoint(x, s[1]) for x, s in pts if s[1] is not None]
        self.s_pred.data_points = [ft.LineChartDataPoint(x + 30, s[2]) for x, s in pts[::2] if s[2] is not None]
        self.s_rpm.data_points = [ft.LineChartDataPoint(x, min(100, s[3] / 54)) for x, s in pts[::3] if s[3] is not None]
        self.s_lim.data_points = [ft.LineChartDataPoint(x, s[4]) for x, s in pts[::3] if s[4] is not None]
        self.s_umbral.data_points = [ft.LineChartDataPoint(-VENTANA_S, umbral), ft.LineChartDataPoint(30, umbral)]
        # testigo y estado
        inminente = (T30 is not None and T30 >= umbral) or v.get("GD.PC1.temperature.throttling") == 1
        tt = v.get("GD.PC1.temperature.timetotarget")
        if inminente:
            self.t_testigo.value, self.t_testigo.color = "THROTTLING INMINENTE", ROJO
            self.t_testigo2.value = f"prevista a 30 s {fmt(T30)} °C" + (f", objetivo en {tt:.0f} s" if tt else "")
            self.testigo.bgcolor, self.testigo.shadow = ROJO, ft.BoxShadow(blur_radius=34, spread_radius=4, color=ROJO)
            self.tarjeta_estado.border = ft.border.all(1.5, ROJO)
        else:
            L = v.get("PC1.CPU.powerlimit.command.feedback")
            limitando = L is not None and L < 100
            self.t_testigo.value, self.t_testigo.color = ("LIMITANDO" if limitando else "NOMINAL"), (NARANJA_NEON if limitando else VERDE)
            self.t_testigo2.value = (f"el gemelo mantiene el límite en {L:.0f} %" if limitando else "sin riesgo de throttling en los próximos 30 s")
            c = NARANJA_NEON if limitando else VERDE
            self.testigo.bgcolor, self.testigo.shadow, self.testigo.opacity = c, ft.BoxShadow(blur_radius=26, spread_radius=2, color=c), 1
            self.tarjeta_estado.border = ft.border.all(1, ft.Colors.with_opacity(0.35, CIAN))
        self.inminente = inminente
        mae = v.get("GD.PC1.model.mae30")
        self.t_modelo.value = f"{v.get('GD.PC1.model.estado') or '--'}  ·  {v.get('GD.PC1.model.version') or 'MOD-001'}" + (f"  ·  error {mae:.1f} °C" if mae else "")
        self.t_control.value = f"{v.get('GD.PC1.control.estado') or '--'}"
        self.t_turbo.value = f"{v.get('GD.PC1.model.turbo') or '--'}  ·  ambiente efectivo {fmt(v.get('GD.PC1.model.ta'))} °C"
        rec = v.get("GD.PC1.control.recomendacion")
        self.t_recom.value = f"Recomendación, fijar el límite en {rec:.0f} % (sin aplicar)" if (modo == "recomendacion" and rec is not None) else ""
        # acciones
        filas = []
        for e in eventos:
            hora = datetime.fromisoformat(e["ts"].replace("Z", "+00:00")).astimezone().strftime("%H:%M:%S")
            ant, nue = e.get("anterior"), e.get("nuevo")
            if e.get("actuador") == "ventilador":          # ventilador virtual, None es la curva de fábrica
                txt = f"ventilador {'curva' if ant is None else f'{ant:.0f} %'} a {'curva' if nue is None else f'{nue:.0f} %'}"
                col = VERDE if nue is None else CIAN
            else:
                txt = f"{ant} a {nue} %"
                col = NARANJA_NEON if (ant is not None and nue is not None and nue < ant) else VERDE
            filas.append(ft.DataRow(cells=[ft.DataCell(ft.Text(hora, font_family=MONO, size=12)),
                                           ft.DataCell(ft.Text(txt, color=col, font_family=MONO, size=12, weight=ft.FontWeight.BOLD)),
                                           ft.DataCell(ft.Text(e.get("motivo", ""), size=12)),
                                           ft.DataCell(ft.Text(fmt(e.get("T"), 0), font_family=MONO, size=12)),
                                           ft.DataCell(ft.Text(fmt(e.get("T30")), font_family=MONO, size=12)),
                                           ft.DataCell(ft.Text(e.get("modo", ""), size=12, color=TENUE))]))
        self.tabla_ev.rows = filas
        # sistema
        col_srv = {"activo": VERDE, "sin_latido": AMARILLO, "caido": ROJO, "parado": ROJO}
        self.tabla_srv.controls = [ft.Row([ft.Container(width=10, height=10, border_radius=10, bgcolor=col_srv.get(r["estado"], TENUE),
                                                        shadow=ft.BoxShadow(blur_radius=10, color=col_srv.get(r["estado"], TENUE))),
                                           ft.Text(s, size=13, color=TEXTO, font_family=MONO, width=110),
                                           ft.Text(r["estado"].replace("_", " "), size=12, color=col_srv.get(r["estado"], TENUE)),
                                           ft.Text("" if r.get("hace_s") is None else f"{r['hace_s']:.0f} s", size=11, color=TENUE)], spacing=10)
                                   for s, r in servicios.items()] or [ft.Text("Esperando al servicio de diagnóstico", size=12, color=TENUE)]
        col_al = {"alarma": ROJO, "aviso": NARANJA_NEON, "info": CIAN}
        self.lista_alertas.controls = [ft.Container(ft.Column([ft.Text(f"{a['codigo']}  ·  {a.get('origen', '')}", size=11, color=col_al.get(a["nivel"], TENUE), font_family=MONO, weight=ft.FontWeight.BOLD),
                                                               ft.Text(a["texto"], size=12, color=TEXTO)], spacing=2),
                                                    padding=10, border_radius=10, border=ft.border.all(1, ft.Colors.with_opacity(0.4, col_al.get(a["nivel"], TENUE))),
                                                    bgcolor=ft.Colors.with_opacity(0.06, col_al.get(a["nivel"], TENUE)))
                                       for a in alertas] or [ft.Text("Sin alertas activas", size=12, color=TENUE)]
        if informe:
            thr, ep, rend = informe.get("throttling", {}), informe.get("episodios_del_gemelo", {}), informe.get("rendimiento") or {}
            self.t_informe.value = (f"Últimos 7 días\nsegundos a 94 °C o más  {thr.get('segundos_a_94')}\nepisodios evitados  {ep.get('evitados')} de {ep.get('evitados', 0) + ep.get('no_evitados', 0)}\n"
                                    f"límite activo  {informe.get('limite_activo_h')} h de {informe.get('carga_alta_h')} h con carga alta\n"
                                    f"rendimiento relativo  {rend.get('rendimiento_relativo_estimado', '--')}")
        # escenario
        if escenario:
            if escenario.get("ok"):
                nombres = {"mantener": "Carga actual mantenida", "limite": f"Límite del {escenario.get('valor')} %", "rpm": f"Ventilador un {escenario.get('valor')} % más rápido"}
                self.e_res.value = (f"{nombres.get(escenario['tipo'], escenario['tipo'])}  ·  máxima {escenario['T_max']:.1f} °C  ·  "
                                    f"{escenario['s_sobre_objetivo']} s sobre {escenario['T_obj']:.0f} °C  ·  "
                                    f"{'el firmware frenaría' if escenario['freno_firmware'] else 'sin freno del firmware'}  ·  {escenario['ms_total']:.0f} ms")
                self.e_nota.value = escenario.get("nota") or ""
                self.e_serie.data_points = [ft.LineChartDataPoint(t, y) for t, y in zip(escenario["t"], escenario["T"])]
                self.e_serie.color = VERDE if escenario.get("simulado") else (ROJO if escenario["freno_firmware"] else CIAN)
                self.e_obj.data_points = [ft.LineChartDataPoint(0, escenario["T_obj"]), ft.LineChartDataPoint(600, escenario["T_obj"])]
            else:
                self.e_res.value, self.e_nota.value = "No se pudo calcular", escenario.get("motivo", "")

    async def bucle(self):
        while True:
            self.reloj.value = datetime.now().strftime("%H:%M:%S")
            if self.est.version != self.version_vista:
                self.version_vista = self.est.version
                try:
                    self.refrescar()
                except Exception as e:      # un dato raro no debe tumbar la interfaz
                    print("error al refrescar", e, flush=True)
            if getattr(self, "inminente", False):
                self.parpadeo = not self.parpadeo
                self.testigo.opacity = 1.0 if self.parpadeo else 0.25
            self.page.update()
            await asyncio.sleep(0.25 if getattr(self, "inminente", False) else 0.1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8550)
    ap.add_argument("--escritorio", action="store_true", help="ventana de escritorio en lugar del navegador")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--sin-navegador", action="store_true", help="solo sirve la página, no abre el navegador")
    a = ap.parse_args()
    est = Estado()
    db = RAIZ / "data" / "control" / "eventos.sqlite"
    if db.exists():                    # historial previo a abrir el panel (REQ-0052)
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        for ts, ant, nuevo, motivo, T, T30, modo in reversed(con.execute(
                "select ts, anterior, nuevo, motivo, T, T30, modo from cambios order by ts desc limit 200").fetchall()):
            est.eventos.appendleft(dict(ts=ts, anterior=ant, nuevo=nuevo, motivo=motivo, T=T, T30=T30, modo=modo))
        con.close()
    bus = gdbus.Servicio("ihm", "IHM", {
        "gd/pc1/tag/+": est.tag, "gd/pc1/gd/+": est.tag, "gd/pc1/evento/control": est.evento,
        "gd/pc1/sistema/estado": est.sistema, "gd/pc1/config": est.al_config, "gd/pc1/escenario/resultado": est.resultado})
    bus.arrancar()

    def latido():
        n = 0
        while True:
            time.sleep(1)
            bus.latido(n, "activo", datos=est.src)
            n += 1
    threading.Thread(target=latido, daemon=True).start()

    async def app(page: ft.Page):
        d = Dashboard(page, est, bus)
        page.run_task(d.bucle)

    vista = ft.AppView.FLET_APP if a.escritorio else (None if a.sin_navegador else ft.AppView.WEB_BROWSER)
    ft.app(target=app, view=vista, port=a.puerto, host=a.host)


if __name__ == "__main__":
    main()
