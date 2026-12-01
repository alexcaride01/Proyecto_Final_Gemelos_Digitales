"""Cambia el gemelo entre el activo real (conector) y el activo virtual (simulador), sin tocar los demás servicios.

  activar      para el conector de forma ordenada (deja el límite real al 100 %), espera a que deje de emitir
               latido y arranca el contenedor gd-simulador (perfil sim).
  desactivar   para el simulador y vuelve a lanzar la tarea programada del conector (no hace falta administrador).
  estado       indica qué activo está publicando.
Con el simulador activo las órdenes del control van a gd/pc1/sim/cmd/... y nunca llegan al equipo real. El vigilante
sigue en marcha y, como el conector está parado, comprueba que el límite real quede al 100 %.
Uso. .venv\\Scripts\\python.exe src\\infra\\modo_sim.py activar|desactivar|estado
"""
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

latidos = {}


def al_latido(tema, d):
    latidos[tema.rsplit("/", 1)[1]] = (time.time(), d.get("estado"))


def vivo(nombre, s=5):
    t = latidos.get(nombre)
    return t is not None and time.time() - t[0] < s and t[1] not in ("caido", "parado")


def compose(*args):
    return subprocess.run(["docker", "compose", "--env-file", "config/.env", *args], cwd=RAIZ, capture_output=True, text=True)


def main():
    accion = sys.argv[1] if len(sys.argv) > 1 else "estado"
    bus = gdbus.Servicio("modo-sim", "IHM", {"gd/pc1/latido/+": al_latido})
    bus.arrancar()
    time.sleep(3)
    if accion == "activar":
        if vivo("conector"):
            bus.publicar("gd/pc1/sistema/parada/conector", {"motivo": "simulacion"})
            fin = time.time() + 30
            while time.time() < fin and vivo("conector", 3):
                time.sleep(0.5)
            if vivo("conector", 3):
                sys.exit("el conector no se ha parado, no se arranca el simulador")
            print("conector parado")
        r = compose("--profile", "sim", "up", "-d", "simulador")
        print("simulador arrancado" if r.returncode == 0 else r.stderr)
    elif accion == "desactivar":
        r = compose("--profile", "sim", "stop", "simulador")
        print("simulador parado" if r.returncode == 0 else r.stderr)
        subprocess.run(["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName GemeloTermico-Conector"])
        fin = time.time() + 60
        while time.time() < fin and not vivo("conector"):
            time.sleep(1)
        print("conector en marcha" if vivo("conector") else "el conector aún no emite latido, revisar la tarea")
    else:
        print("conector", "activo" if vivo("conector") else "parado", "| simulador", "activo" if vivo("simulador") else "parado",
              "| vigilante", "activo" if vivo("vigilante") else "SIN LATIDO", "| control", "activo" if vivo("control") else "parado")
    bus.cerrar()


if __name__ == "__main__":
    main()
