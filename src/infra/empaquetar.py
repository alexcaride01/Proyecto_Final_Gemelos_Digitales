"""Paquete de instalación del gemelo para otra máquina (REQ-0121, condición mínima 7.2 de la guía).

Crea data/paquetes/gemelo_termico_AAAAMMDD_HHMM.zip con lo necesario para instalar y ejecutar el gemelo desde cero, sin
credenciales ni datos de operación. Incluye un manifiesto con el tamaño y la suma SHA-256 de cada fichero, que
src/verificacion/prueba_instalacion.py comprueba en destino.

Entra   src (sin node_modules ni cachés, con la interfaz ya compilada en src/dashboard/web/dist), docker, modelos,
        docs/maqueta, las pruebas automáticas (tests y pytest.ini), config/mosquitto/mosquitto.conf,
        docker-compose.yml, requirements.txt e INSTALAR.txt
No entra config/.env, las contraseñas y la ACL del bus (se generan en destino), data, .venv y tools
Uso. .venv\\Scripts\\python.exe src\\infra\\empaquetar.py
"""
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CARPETAS = ["src", "docker", "modelos", "docs/maqueta", "tests"]
FICHEROS = ["docker-compose.yml", "requirements.txt", "pytest.ini", "config/mosquitto/mosquitto.conf"]
EXCLUIR_PARTES = {"node_modules", "__pycache__", ".vite", "candidatas"}
EXCLUIR_SUFIJOS = {".pyc", ".pyo", ".log"}

INSTRUCCIONES = """Gemelo digital térmico, instalación en otra máquina con el activo virtual (perfil sim)

Requisitos previos
  Windows 10 u 11 de 64 bits, Docker Desktop con WSL2 en marcha y Python 3.12 con el lanzador py (python.org).
  No hacen falta los sensores del portátil PC1, LibreHardwareMonitor, PawnIO ni permisos de administrador.

Pasos (PowerShell en la carpeta descomprimida)
  1. powershell -ExecutionPolicy Bypass -File src\\infra\\instalar.ps1 -Perfil sim -Comprobar
  2. powershell -ExecutionPolicy Bypass -File src\\infra\\instalar.ps1 -Perfil sim
  3. .venv\\Scripts\\python.exe src\\verificacion\\prueba_instalacion.py
     Deja el resultado en docs\\verificacion\\prueba_instalacion_AAAAMMDD_HHMM.json, que se lleva de vuelta al proyecto.
     Opcional, pruebas automáticas sin hardware con .venv\\Scripts\\python.exe -m pytest
  4. Cuadro de mando en http://127.0.0.1:8550

Para desinstalar
  docker compose --env-file config/.env --profile sim down -v y borrar la carpeta.
"""


def incluir(p: Path) -> bool:
    rel = p.relative_to(RAIZ)
    return p.is_file() and not (set(rel.parts) & EXCLUIR_PARTES) and p.suffix not in EXCLUIR_SUFIJOS


def main(carpeta: Path | None = None) -> Path:
    ficheros = [RAIZ / f for f in FICHEROS]
    for c in CARPETAS:
        ficheros += [p for p in sorted((RAIZ / c).rglob("*")) if incluir(p)]
    faltan = [str(f.relative_to(RAIZ)) for f in ficheros if not f.exists()]
    if faltan or not (RAIZ / "src/dashboard/web/dist/index.html").exists():
        raise SystemExit(f"faltan ficheros {faltan or 'src/dashboard/web/dist (compilar la interfaz)'}")
    manifiesto = {"creado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ficheros": {}}
    for f in ficheros:
        datos = f.read_bytes()
        manifiesto["ficheros"][f.relative_to(RAIZ).as_posix()] = {"bytes": len(datos), "sha256": hashlib.sha256(datos).hexdigest()}
    destino = (carpeta or RAIZ / "data" / "paquetes") / f"gemelo_termico_{datetime.now():%Y%m%d_%H%M}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ficheros:
            z.write(f, f.relative_to(RAIZ).as_posix())
        z.writestr("manifiesto.json", json.dumps(manifiesto, ensure_ascii=False, indent=1))
        z.writestr("INSTALAR.txt", INSTRUCCIONES)
    total = sum(x["bytes"] for x in manifiesto["ficheros"].values())
    print(f"{destino}\n{len(ficheros)} ficheros, {total / 1e6:.1f} MB sin comprimir, {destino.stat().st_size / 1e6:.1f} MB el zip")
    return destino


if __name__ == "__main__":
    main()
