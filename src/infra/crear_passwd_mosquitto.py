"""Crea config/mosquitto/passwd a partir de config/.env usando mosquitto_passwd dentro de la imagen oficial.

Las contraseñas no se imprimen. Uso. python src/infra/crear_passwd_mosquitto.py
"""
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENV = RAIZ / "config" / ".env"
CARPETA = RAIZ / "config" / "mosquitto"
IMAGEN = "eclipse-mosquitto:2.0.20"


def leer_env():
    d = {}
    for linea in ENV.read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.startswith("#"):
            k, v = linea.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def main():
    env = leer_env()
    usuarios = [(env[k], env[k.replace("MQTT_USER_", "MQTT_PASS_")]) for k in env if k.startswith("MQTT_USER_")]
    passwd = CARPETA / "passwd"
    if passwd.exists():
        passwd.unlink()
    for i, (u, p) in enumerate(usuarios):
        args = ["docker", "run", "--rm", "-v", f"{CARPETA}:/m", IMAGEN, "mosquitto_passwd", "-b"]
        if i == 0:
            args.append("-c")
        args += ["/m/passwd", u, p]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"Error creando el usuario {u}, {r.stderr.strip()}")
    print(f"passwd creado con {len(usuarios)} usuarios")


if __name__ == "__main__":
    main()
