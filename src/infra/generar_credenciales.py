"""Genera config/.env con credenciales aleatorias para el bus MQTT y el historian (no se imprimen).

Si config/.env ya existe no lo toca, salvo con --forzar. Uso. python src/infra/generar_credenciales.py
"""
import secrets
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENV = RAIZ / "config" / ".env"
USUARIOS_MQTT = ["conector", "registrador", "modelo", "control", "vigilante", "diagnostico", "alertas", "escenarios", "simulador", "ihm"]


def main():
    if ENV.exists() and "--forzar" not in sys.argv:
        print(f"{ENV} ya existe, no se modifica")
        return
    ENV.parent.mkdir(parents=True, exist_ok=True)
    lineas = [
        "# Credenciales locales del gemelo digital, generadas automáticamente. No subir a git.",
        "MQTT_HOST=127.0.0.1",
        "MQTT_PORT=1883",
        "INFLUX_URL=http://127.0.0.1:8086",
        "INFLUX_ORG=gd",
        "INFLUX_BUCKET=telemetria",
        "INFLUX_RETENTION=2880h",
        "INFLUX_ADMIN_USER=gdadmin",
        f"INFLUX_ADMIN_PASSWORD={secrets.token_urlsafe(18)}",
        f"INFLUX_TOKEN={secrets.token_urlsafe(32)}",
    ]
    for u in USUARIOS_MQTT:
        lineas.append(f"MQTT_USER_{u.upper()}={u}")
        lineas.append(f"MQTT_PASS_{u.upper()}={secrets.token_urlsafe(18)}")
    ENV.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Credenciales generadas en {ENV} ({len(USUARIOS_MQTT)} usuarios MQTT)")


if __name__ == "__main__":
    main()
