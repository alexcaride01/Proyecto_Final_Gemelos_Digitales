"""Lectura y escritura del límite del procesador (PROCTHROTTLEMAX) con la API de energía de Windows (powrprof.dll).

Sustituye a powercfg.exe en el conector (UD-01) y en el vigilante (UD-02). Con la CPU saturada por una carga de 16 hilos,
arrancar powercfg tardaba más de 5 s y la orden del control no se aplicaba (prueba de bucle cerrado bc1, 24/11). La API
hace lo mismo dentro del propio proceso, en milisegundos. Escribe el mismo ajuste que powercfg (esquema activo,
subgrupo del procesador, estado máximo del procesador) con cargador y con batería y vuelve a activar el esquema.
El i7-13620H es híbrido y Windows guarda un estado máximo por clase de núcleo. PROCTHROTTLEMAX solo afecta a la clase 0
(núcleos de eficiencia) y PROCTHROTTLEMAX1 a la clase 1 (núcleos de rendimiento). Escribir solo el primero no cambia la
frecuencia de los núcleos de rendimiento (caracterización del 24/11), así que se escriben las tres clases con el mismo
valor y la lectura devuelve el mínimo de todas, para que el vigilante detecte cualquier clase limitada.
También sube la prioridad del proceso que lo usa, para que el gemelo no pierda ciclos frente a la carga que vigila.
Solo funciona como proceso nativo de Windows.
"""
import ctypes
import uuid
from ctypes import wintypes

SUB_PROCESSOR = uuid.UUID("54533251-82be-4824-96c1-47b60b740d00")
PROCTHROTTLEMAX = uuid.UUID("bc5038f7-23e0-4960-96da-33abaf5935ec")      # clase 0, núcleos de eficiencia
PROCTHROTTLEMAX1 = uuid.UUID("bc5038f7-23e0-4960-96da-33abaf5935ed")     # clase 1, núcleos de rendimiento
PROCTHROTTLEMAX2 = uuid.UUID("bc5038f7-23e0-4960-96da-33abaf5935ee")     # clase 2 (no existe en este procesador)
CLASES = (PROCTHROTTLEMAX, PROCTHROTTLEMAX1, PROCTHROTTLEMAX2)
HIGH_PRIORITY_CLASS = 0x00000080


class GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]

    @classmethod
    def de(cls, u):
        return cls.from_buffer_copy(u.bytes_le)


_pp = ctypes.WinDLL("powrprof")
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_PG = ctypes.POINTER(GUID)
_pp.PowerGetActiveScheme.argtypes = [wintypes.HKEY, ctypes.POINTER(_PG)]
for _f in (_pp.PowerReadACValueIndex, _pp.PowerReadDCValueIndex):
    _f.argtypes = [wintypes.HKEY, _PG, _PG, _PG, ctypes.POINTER(wintypes.DWORD)]
for _f in (_pp.PowerWriteACValueIndex, _pp.PowerWriteDCValueIndex):
    _f.argtypes = [wintypes.HKEY, _PG, _PG, _PG, wintypes.DWORD]
_pp.PowerSetActiveScheme.argtypes = [wintypes.HKEY, _PG]
for _f in (_pp.PowerGetActiveScheme, _pp.PowerReadACValueIndex, _pp.PowerReadDCValueIndex, _pp.PowerWriteACValueIndex,
           _pp.PowerWriteDCValueIndex, _pp.PowerSetActiveScheme):
    _f.restype = wintypes.DWORD
_k32.LocalFree.argtypes = [ctypes.c_void_p]
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.GetPriorityClass.argtypes = [wintypes.HANDLE]
_k32.GetPriorityClass.restype = wintypes.DWORD

_SUB = GUID.de(SUB_PROCESSOR)
_SETS = [GUID.de(u) for u in CLASES]


def _esquema():
    p = _PG()
    r = _pp.PowerGetActiveScheme(None, ctypes.byref(p))
    if r != 0:
        raise OSError(f"PowerGetActiveScheme devolvió {r}")
    g = GUID.from_buffer_copy(p.contents)
    _k32.LocalFree(p)
    return g


def leer_por_clase():
    """[(con cargador, con batería)] de cada clase de núcleo en el esquema activo, en %."""
    g = _esquema()
    res = []
    for st in _SETS:
        ac, dc = wintypes.DWORD(), wintypes.DWORD()
        for f, v in ((_pp.PowerReadACValueIndex, ac), (_pp.PowerReadDCValueIndex, dc)):
            r = f(None, ctypes.byref(g), ctypes.byref(_SUB), ctypes.byref(st), ctypes.byref(v))
            if r != 0:
                raise OSError(f"{f.__name__} devolvió {r}")
        res.append((ac.value, dc.value))
    return res


def leer_limite():
    """(con cargador, con batería), el mínimo de todas las clases de núcleo, en %."""
    c = leer_por_clase()
    return min(x[0] for x in c), min(x[1] for x in c)


def escribir_limite(valor):
    """Escribe el valor con cargador y con batería, activa el esquema y devuelve lo que se lee después."""
    valor = int(valor)
    if not 0 <= valor <= 100:
        raise ValueError(f"límite {valor} fuera de 0 a 100")
    g = _esquema()
    for st in _SETS:
        for f in (_pp.PowerWriteACValueIndex, _pp.PowerWriteDCValueIndex):
            r = f(None, ctypes.byref(g), ctypes.byref(_SUB), ctypes.byref(st), valor)
            if r != 0:
                raise OSError(f"{f.__name__} devolvió {r}")
    r = _pp.PowerSetActiveScheme(None, ctypes.byref(g))
    if r != 0:
        raise OSError(f"PowerSetActiveScheme devolvió {r}")
    return leer_limite()


def subir_prioridad():
    """Prioridad alta para el proceso actual (no tiempo real). Devuelve True si queda en alta."""
    h = _k32.GetCurrentProcess()
    _k32.SetPriorityClass(h, HIGH_PRIORITY_CLASS)
    return _k32.GetPriorityClass(h) == HIGH_PRIORITY_CLASS


if __name__ == "__main__":
    import time
    t0 = time.perf_counter()
    print("límite (cargador, batería)", leer_limite(), f"{(time.perf_counter() - t0) * 1000:.1f} ms", "por clase", leer_por_clase())
