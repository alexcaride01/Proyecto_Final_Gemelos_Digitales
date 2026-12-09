"""Avisos de Windows del gemelo (servicio al usuario, 02/12/2026).

El servidor del cuadro de mando, que corre de forma nativa en la sesión del usuario y escucha el bus, enseña una
notificación de Windows cuando pasa algo que el usuario debe saber aunque no tenga abierto el cuadro de mando.

- El gemelo empieza a limitar el procesador (primera bajada de un episodio) y cuando lo devuelve al 100 %. Una vez por
  episodio, no en cada escalón.
- Las alertas importantes (límite en el mínimo, mantenimiento de la refrigeración, servicio caído, vuelta a fábrica del
  vigilante, modelo que hay que revalidar y versión candidata del modelo).

Para no molestar, cada código avisa como mucho una vez cada 10 min y nunca hay dos avisos en menos de 20 s, salvo los
del límite, que son pocos (uno al empezar y otro al terminar cada episodio) y no se pueden perder. Los avisos se pueden
desactivar desde el cuadro de mando (data/ihm/ajustes.json).
La notificación usa la API de notificaciones de Windows desde PowerShell, sin instalar nada. Un solo PowerShell queda
abierto y preparado desde que arranca el servidor, con prioridad por encima de lo normal, y recibe cada aviso como una
línea de datos (JSON en base64) por su entrada estándar. Antes se abría un PowerShell por aviso, y con la CPU al 100 %,
justo cuando el gemelo empieza a limitar, tardaba más de 20 s y el aviso se cancelaba (09/12). El texto nunca va dentro
del código de PowerShell, para que un mensaje del bus no pueda inyectar órdenes.
"""
import base64
import json
import subprocess
import threading
import time
from pathlib import Path

ALERTAS = {"CTL-MINIMO", "DIA-MANTENIMIENTO", "DIA-SERVICIO", "VIG-RESTITUCION", "DIA-RESISTENCIA", "DIA-MODELO",
           "MOD-CANDIDATA"}
MIN_ENTRE_AVISOS_S = 20.0
MIN_MISMO_CODIGO_S = 600.0
POR_ENCIMA_DE_NORMAL = 0x00008000
POWERSHELL = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$aumid = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
$notificador = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($aumid)
while ($null -ne ($linea = [Console]::In.ReadLine())) {
    try {
        $d = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($linea)) | ConvertFrom-Json
        $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $t = $xml.GetElementsByTagName('text')
        $t.Item(0).AppendChild($xml.CreateTextNode([string]$d.titulo)) | Out-Null
        $t.Item(1).AppendChild($xml.CreateTextNode([string]$d.texto)) | Out-Null
        $notificador.Show([Windows.UI.Notifications.ToastNotification]::new($xml))
    } catch { }
}
"""


class Notificador:
    """PowerShell abierto que enseña las notificaciones que le llegan por la entrada estándar, sin abrir ventanas."""

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()

    def _arrancar(self):
        cod = base64.b64encode(POWERSHELL.encode("utf-16-le")).decode("ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | POR_ENCIMA_DE_NORMAL
        self.proc = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", cod],
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=flags)

    def preparar(self):
        """Arranca el PowerShell al iniciar el servidor, para que el primer aviso no espere a que cargue."""
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self._arrancar()

    def mostrar(self, titulo, texto):
        linea = base64.b64encode(json.dumps({"titulo": titulo[:120], "texto": texto[:300]}).encode("utf-8")) + b"\n"
        with self.lock:
            for _ in range(2):                         # si el PowerShell se cerró, se arranca otro y se reintenta
                if self.proc is None or self.proc.poll() is not None:
                    self._arrancar()
                try:
                    self.proc.stdin.write(linea)
                    self.proc.stdin.flush()
                    return True
                except OSError:
                    self.proc = None
        return False


NOTIFICADOR = Notificador()


class Avisador:
    def __init__(self, ajustes: Path, mostrar=None, reloj=time.monotonic):
        self.ajustes = ajustes
        self.mostrar = mostrar or NOTIFICADOR.mostrar
        self.reloj = reloj
        self.t_ultimo = -1e9
        self.t_codigo = {}
        self.limitando = False
        self.enviados = []          # (titulo, texto), para el cuadro de mando y las pruebas

    # ---------------------------------------------------------------- ajustes
    @property
    def activos(self) -> bool:
        try:
            return bool(json.loads(self.ajustes.read_text(encoding="utf-8")).get("avisos", True))
        except (OSError, ValueError):
            return True

    def activar(self, activos: bool):
        self.ajustes.parent.mkdir(parents=True, exist_ok=True)
        self.ajustes.write_text(json.dumps({"avisos": bool(activos)}), encoding="utf-8")

    # ---------------------------------------------------------------- decisión
    def _enviar(self, codigo, titulo, texto, forzar=False):
        ahora = self.reloj()
        if not self.activos:
            return False
        if not forzar and ahora - self.t_codigo.get(codigo, -1e9) < MIN_MISMO_CODIGO_S:
            return False
        if not forzar and ahora - self.t_ultimo < MIN_ENTRE_AVISOS_S:
            return False
        self.t_ultimo, self.t_codigo[codigo] = ahora, ahora
        self.enviados.append((titulo, texto))
        self.mostrar(titulo, texto)
        return True

    def evento_control(self, d: dict):
        """Orden del control (gd/pc1/evento/control). Avisa al empezar y al terminar cada episodio de límite."""
        if d.get("actuador", "limite") != "limite" or not isinstance(d.get("nuevo"), (int, float)):
            return False
        nuevo, ant = d["nuevo"], d.get("anterior")
        prefijo = "Activo virtual. " if d.get("src") == "sim" else ""
        ctx = d.get("contexto") or {}
        # una bajada desde el 100 % empieza un episodio nuevo aunque el anterior no terminara con una orden del control
        # (el vigilante pudo devolver el 100 % por su cuenta, demo del 09/12). Los escalones siguientes no avisan
        if nuevo < 100 and (ant is None or ant >= 100):
            self.limitando = True
            pico = ctx.get("pico30") or d.get("T30")
            previsto = f"se preveían {pico:.0f} °C en los próximos 30 s" if isinstance(pico, (int, float)) else "el modelo prevé calor"
            return self._enviar("LIMITE", "El gemelo limita el procesador",
                                f"{prefijo}Límite al {nuevo:.0f} % porque {previsto}. Así se evita el freno térmico.", forzar=True)
        if nuevo >= 100 and self.limitando:
            self.limitando = False
            return self._enviar("FIN-LIMITE", "Procesador de nuevo al 100 %", f"{prefijo}{d.get('motivo') or 'El riesgo ha pasado'}.",
                                forzar=True)
        return False

    def alerta(self, d: dict):
        """Alerta de un servicio (gd/pc1/alerta). Solo las importantes, de nivel aviso o alarma."""
        codigo = d.get("codigo")
        if codigo == "VIG-RESTITUCION":
            self.limitando = False                  # el vigilante dejó el 100 %, el episodio de límite ha terminado
        if codigo not in ALERTAS or d.get("nivel") not in ("aviso", "alarma"):
            return False
        if d.get("servicio") == "ihm":              # este mismo servidor, no tiene sentido que avise de sí mismo
            return False
        titulo = "Alarma del gemelo térmico" if d.get("nivel") == "alarma" else "Aviso del gemelo térmico"
        return self._enviar(codigo, titulo, str(d.get("texto") or codigo))
