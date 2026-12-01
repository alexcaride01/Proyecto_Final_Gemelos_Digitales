"""PIN del rol de administrador del cuadro de mando (REQ-0130), guardado en config/.env (variable IHM_PIN_ADMIN).

Sin argumentos añade un PIN de 6 cifras al azar si aún no existe. Con --cambiar pide un PIN nuevo elegido por el usuario
(de 4 a 8 cifras, dos veces y sin mostrarlo en pantalla) y sustituye el anterior. El PIN nunca se imprime. El servidor
del cuadro de mando lo lee en cada intento de entrada, así que el cambio vale al momento y cierra las sesiones de
administrador abiertas con el PIN anterior.
Uso. .venv\\Scripts\\python.exe src\\infra\\crear_pin_ihm.py [--cambiar]
"""
import getpass
import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[2] / "config" / ".env"
CLAVE = "IHM_PIN_ADMIN="


def pedir_pin():
    for _ in range(3):
        pin = getpass.getpass("PIN nuevo (de 4 a 8 cifras, no se verá al escribir) ").strip()
        if not (pin.isdigit() and 4 <= len(pin) <= 8):
            print("tiene que tener de 4 a 8 cifras, sin letras ni espacios")
            continue
        if len(set(pin)) == 1:
            print("no puede ser la misma cifra repetida")
            continue
        if getpass.getpass("Repite el PIN ").strip() != pin:
            print("no coinciden, otra vez")
            continue
        return pin
    sys.exit("PIN no cambiado")


def main():
    texto = ENV.read_text(encoding="utf-8")
    lineas = texto.splitlines()
    existe = any(l.startswith(CLAVE) for l in lineas)
    if "--cambiar" in sys.argv:
        pin = pedir_pin()
        if existe:
            lineas = [CLAVE + pin if l.startswith(CLAVE) else l for l in lineas]
        else:
            lineas += ["# PIN del rol de administrador del cuadro de mando", CLAVE + pin]
        ENV.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        print("PIN de administrador cambiado en config/.env, ya vale en el cuadro de mando")
        return
    if existe:
        print("ya hay un PIN de administrador en config/.env, no se cambia (para elegir otro, usar --cambiar)")
        return
    pin = f"{secrets.randbelow(10**6):06d}"
    sep = "" if texto.endswith("\n") else "\n"
    ENV.write_text(texto + sep + "# PIN del rol de administrador del cuadro de mando\n" + CLAVE + pin + "\n", encoding="utf-8")
    print("PIN de administrador creado en config/.env (variable IHM_PIN_ADMIN)")


if __name__ == "__main__":
    main()
