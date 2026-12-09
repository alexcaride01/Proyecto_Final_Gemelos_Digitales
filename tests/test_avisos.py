"""Avisos de Windows (src/dashboard/avisos.py). Qué avisa, una vez por episodio y sin saturar al usuario."""
import pytest

from conftest import cargar

av = cargar("src/dashboard/avisos.py", "avisos")


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def a(tmp_path):
    reloj = Reloj()
    obj = av.Avisador(tmp_path / "ajustes.json", mostrar=lambda t, x: None, reloj=reloj)
    obj.reloj_prueba = reloj
    return obj


def orden(anterior, nuevo, **extra):
    return {"actuador": "limite", "anterior": anterior, "nuevo": nuevo, "T30": 86.0, "contexto": {"pico30": 89.4}, **extra}


def test_avisa_al_empezar_y_al_terminar_el_episodio(a):
    assert a.evento_control(orden(100, 99))
    a.reloj_prueba.t += 30
    assert not a.evento_control(orden(99, 90))          # bajar otro escalón no vuelve a avisar
    a.reloj_prueba.t += 60
    assert a.evento_control(orden(90, 100, motivo="T30 70 °C por debajo de 83 °C"))
    titulos = [t for t, _ in a.enviados]
    assert titulos == ["El gemelo limita el procesador", "Procesador de nuevo al 100 %"]
    assert "89 °C" in a.enviados[0][1] and "99 %" in a.enviados[0][1]


def test_el_simulador_se_identifica(a):
    a.evento_control(orden(100, 99, src="sim"))
    assert a.enviados[0][1].startswith("Activo virtual.")


def test_ignora_el_ventilador_virtual_y_las_ordenes_raras(a):
    assert not a.evento_control({"actuador": "ventilador", "anterior": None, "nuevo": 40})
    assert not a.evento_control({"actuador": "limite", "nuevo": None})
    assert a.enviados == []


def test_solo_alertas_importantes(a):
    assert not a.alerta({"codigo": "CTL-ORDEN", "nivel": "aviso", "texto": "x"})
    assert not a.alerta({"codigo": "DIA-SERVICIO", "nivel": "info", "texto": "x"})
    assert a.alerta({"codigo": "CTL-MINIMO", "nivel": "alarma", "texto": "Límite en el mínimo"})
    assert a.enviados[-1] == ("Alarma del gemelo térmico", "Límite en el mínimo")


def test_no_satura(a):
    assert a.alerta({"codigo": "DIA-SERVICIO", "nivel": "aviso", "texto": "control sin latido"})
    a.reloj_prueba.t += 5
    assert not a.alerta({"codigo": "VIG-RESTITUCION", "nivel": "aviso", "texto": "vuelta a fábrica"})   # menos de 20 s
    a.reloj_prueba.t += 60
    assert not a.alerta({"codigo": "DIA-SERVICIO", "nivel": "aviso", "texto": "otra vez"})            # mismo código, 10 min
    assert a.alerta({"codigo": "VIG-RESTITUCION", "nivel": "aviso", "texto": "vuelta a fábrica"})
    a.reloj_prueba.t += 601
    assert a.alerta({"codigo": "DIA-SERVICIO", "nivel": "aviso", "texto": "otra vez"})


def test_se_pueden_desactivar(a):
    assert a.activos
    a.activar(False)
    assert not a.activos
    assert not a.evento_control(orden(100, 99)) and not a.alerta({"codigo": "CTL-MINIMO", "nivel": "alarma", "texto": "x"})
    a.activar(True)
    assert a.alerta({"codigo": "CTL-MINIMO", "nivel": "alarma", "texto": "x"})


def test_otro_episodio_tras_la_vuelta_del_vigilante(a):
    """Si el vigilante devuelve el 100 % por su cuenta, la siguiente bajada vuelve a avisar (demo del 09/12)."""
    assert a.evento_control(orden(100, 99))
    a.reloj_prueba.t += 5
    a.alerta({"codigo": "VIG-RESTITUCION", "nivel": "aviso", "texto": "vuelta a fábrica"})
    a.reloj_prueba.t += 5
    assert a.evento_control(orden(100, 99))           # el control vuelve a bajar desde el 100 %
    assert [t for t, _ in a.enviados].count("El gemelo limita el procesador") == 2


def test_el_limite_no_espera_a_la_separacion_entre_avisos(a):
    assert a.alerta({"codigo": "DIA-SERVICIO", "nivel": "aviso", "texto": "control sin latido"})
    a.reloj_prueba.t += 2                               # menos de 20 s desde el último aviso
    assert a.evento_control(orden(100, 99))
    a.reloj_prueba.t += 2
    assert a.evento_control(orden(99, 100))


def test_no_avisa_de_si_mismo(a):
    assert not a.alerta({"codigo": "DIA-SERVICIO", "nivel": "aviso", "servicio": "ihm", "texto": "ihm sin latido"})
    assert a.enviados == []


class PopenFalso:
    def __init__(self, args, **k):
        import io
        self.args, self.k = args, k
        self.stdin = io.BytesIO()
        self.stdin.close = lambda: None

    def poll(self):
        return None


def test_el_texto_no_va_dentro_del_codigo_de_powershell(monkeypatch):
    """El título y el texto viajan como datos por la entrada estándar, así un mensaje del bus no puede inyectar órdenes."""
    import base64
    import json
    procesos = []
    monkeypatch.setattr(av.subprocess, "Popen", lambda args, **k: procesos.append(PopenFalso(args, **k)) or procesos[-1])
    n = av.Notificador()
    malicioso = "'; Remove-Item C:\\ -Recurse; '"
    assert n.mostrar("Título", malicioso)
    assert n.mostrar("Otro", "segundo")
    assert len(procesos) == 1                           # un solo PowerShell para todos los avisos
    p = procesos[0]
    codigo = base64.b64decode(p.args[p.args.index("-EncodedCommand") + 1]).decode("utf-16-le")
    assert malicioso not in " ".join(p.args) and malicioso not in codigo
    assert p.k["creationflags"] & av.POR_ENCIMA_DE_NORMAL
    lineas = p.stdin.getvalue().splitlines()
    assert json.loads(base64.b64decode(lineas[0])) == {"titulo": "Título", "texto": malicioso}


def test_si_powershell_se_cierra_se_abre_otro(monkeypatch):
    procesos = []
    monkeypatch.setattr(av.subprocess, "Popen", lambda args, **k: procesos.append(PopenFalso(args, **k)) or procesos[-1])
    n = av.Notificador()
    n.preparar()
    procesos[0].poll = lambda: 1                        # el PowerShell ha terminado
    assert n.mostrar("Título", "texto")
    assert len(procesos) == 2 and procesos[1].stdin.getvalue()
