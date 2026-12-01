"""Crea config/mosquitto/acl con los permisos de cada servicio sobre el bus (Fase 3, escritura sobre el activo).

Solo el usuario del control puede publicar la orden de límite (gd/pc1/cmd/powerlimit) y solo el conector puede
publicar señales reales y su resultado. Los nombres de usuario se leen de config/.env y no se imprimen.
Uso. .venv\\Scripts\\python.exe src\\infra\\crear_acl_mosquitto.py  (después, docker compose restart mosquitto)
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENV = RAIZ / "config" / ".env"

# servicio, [(permiso, tema)]
PERMISOS = {
    "CONECTOR": [("write", "gd/pc1/tag/#"), ("write", "gd/pc1/latido/conector"), ("write", "gd/pc1/reenvio"),
                 ("write", "gd/pc1/cmd/powerlimit/resultado"), ("write", "gd/pc1/alerta"),
                 ("read", "gd/pc1/cmd/powerlimit"), ("read", "gd/pc1/sistema/#")],
    "REGISTRADOR": [("read", "#"), ("write", "gd/pc1/latido/registrador")],
    "MODELO": [("read", "gd/pc1/tag/#"), ("read", "gd/pc1/cmd/#"), ("read", "gd/pc1/sim/#"), ("read", "gd/pc1/sistema/#"), ("read", "gd/pc1/config"),
               ("read", "gd/pc1/gd/#"), ("write", "gd/pc1/gd/#"), ("write", "gd/pc1/latido/modelo"), ("write", "gd/pc1/alerta")],
    "CONTROL": [("read", "gd/pc1/tag/#"), ("read", "gd/pc1/gd/#"), ("read", "gd/pc1/config"), ("read", "gd/pc1/sistema/#"),
                ("read", "gd/pc1/latido/#"), ("read", "gd/pc1/cmd/powerlimit/resultado"),
                ("write", "gd/pc1/cmd/powerlimit"), ("write", "gd/pc1/gd/#"), ("write", "gd/pc1/evento/control"),
                ("write", "gd/pc1/latido/control"), ("write", "gd/pc1/alerta"),
                ("write", "gd/pc1/sim/cmd/powerlimit"), ("write", "gd/pc1/sim/cmd/fan"), ("read", "gd/pc1/sim/#")],
    "VIGILANTE": [("read", "gd/pc1/latido/#"), ("read", "gd/pc1/tag/#"), ("read", "gd/pc1/sistema/#"),
                  ("write", "gd/pc1/latido/vigilante"), ("write", "gd/pc1/evento/vigilante"), ("write", "gd/pc1/alerta"),
                  ("write", "gd/pc1/gd/#")],
    "DIAGNOSTICO": [("read", "gd/pc1/#"), ("write", "gd/pc1/latido/diagnostico"), ("write", "gd/pc1/sistema/estado"),
                    ("write", "gd/pc1/gd/#"), ("write", "gd/pc1/alerta")],
    "ALERTAS": [("read", "gd/pc1/#"), ("write", "gd/pc1/latido/alertas"), ("write", "gd/pc1/gd/#"), ("write", "gd/pc1/alerta")],
    "ESCENARIOS": [("read", "gd/pc1/#"), ("write", "gd/pc1/latido/escenarios"), ("write", "gd/pc1/escenario/#")],
    "SIMULADOR": [("read", "gd/pc1/#"), ("write", "gd/pc1/tag/#"), ("write", "gd/pc1/gd/#"),
                  ("write", "gd/pc1/latido/simulador"), ("write", "gd/pc1/alerta"),
                  ("write", "gd/pc1/sim/cmd/powerlimit/resultado"), ("write", "gd/pc1/sim/cmd/fan/resultado")],
    "IHM": [("read", "gd/pc1/#"), ("write", "gd/pc1/config"), ("write", "gd/pc1/escenario/#"), ("write", "gd/pc1/sistema/#"),
            ("write", "gd/pc1/latido/ihm"), ("write", "gd/pc1/sim/config"), ("write", "gd/pc1/sim/cmd/fan")],
}


def main():
    env = {}
    for linea in ENV.read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.startswith("#"):
            k, v = linea.split("=", 1)
            env[k.strip()] = v.strip()
    lineas = ["# Lista de control de acceso del bus (UD-03). Generada por src/infra/crear_acl_mosquitto.py.",
              "# Solo el control publica la orden de límite y solo el conector publica señales reales.", ""]
    for servicio, permisos in PERMISOS.items():
        lineas.append(f"user {env['MQTT_USER_' + servicio]}")
        lineas += [f"topic {p} {t}" for p, t in permisos]
        lineas.append("")
    (RAIZ / "config" / "mosquitto" / "acl").write_text("\n".join(lineas), encoding="utf-8", newline="\n")
    conf = RAIZ / "config" / "mosquitto" / "mosquitto.conf"
    texto = conf.read_text(encoding="utf-8")
    if "acl_file" not in texto:
        texto = texto.replace("password_file /mosquitto/config/passwd", "password_file /mosquitto/config/passwd\nacl_file /mosquitto/config/acl")
        conf.write_text(texto, encoding="utf-8", newline="\n")
    print(f"acl creada para {len(PERMISOS)} servicios")


if __name__ == "__main__":
    main()
