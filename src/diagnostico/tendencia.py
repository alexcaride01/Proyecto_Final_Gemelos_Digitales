"""Mantenimiento predictivo de la refrigeración (26/11). Tendencia de la resistencia térmica medida (REQ-0060).

El diagnóstico calcula en cada carga sostenida la resistencia térmica efectiva del conjunto, (T - Ta) / P, y su desvío
frente a la del modelo MOD-001 a las mismas RPM. Con el polvo o la pasta térmica degradada la resistencia sube poco a
poco. Este módulo guarda esas medidas en data/diagnostico/resistencias.jsonl, ajusta una recta al desvío en función
del tiempo y estima cuándo llegaría al 15 % de REQ-0060, que es cuando conviene limpiar el disipador o cambiar la pasta.

Limitaciones. La temperatura ambiente no se mide y se usa la del modelo, así que una época más calurosa también sube
el desvío. Con pocas medidas o pocos días la tendencia no es fiable y se marca como sin datos suficientes.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HISTORICO = Path(__file__).resolve().parents[2] / "data" / "diagnostico" / "resistencias.jsonl"
UMBRAL = 0.15                 # desvío de REQ-0060
MIN_MEDIDAS, MIN_DIAS = 5, 3  # para dar una tendencia
AVISO_DIAS = 30               # aviso si la fecha prevista cae dentro de este plazo


def estable(T, P, carga):
    """Criterio de carga sostenida del diagnóstico, carga del 80 % o más, potencia y temperatura estables."""
    if not T or len(T) < 40:
        return False
    Pm = sum(P) / len(P)
    return (min(carga) >= 80 and Pm > 10 and (max(P) - min(P)) < 0.25 * Pm
            and abs(sum(T[-20:]) / 20 - sum(T[:20]) / 20) < 1.5)


def guardar(medida: dict):
    HISTORICO.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORICO, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(medida, ensure_ascii=False) + "\n")


def leer() -> list[dict]:
    if not HISTORICO.exists():
        return []
    out = []
    for linea in HISTORICO.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(linea))
        except ValueError:
            pass
    return sorted(out, key=lambda m: m["ts"])


def tendencia(medidas: list[dict] | None = None, ahora: datetime | None = None) -> dict:
    """Recta por mínimos cuadrados del desvío frente al tiempo y fecha prevista para llegar al umbral."""
    medidas = leer() if medidas is None else medidas
    ahora = ahora or datetime.now(timezone.utc)
    if not medidas:
        return {"estado": "sin_datos", "n": 0}
    t = [datetime.fromisoformat(m["ts"].replace("Z", "+00:00")) for m in medidas]
    x = [(ti - t[0]).total_seconds() / 86400 for ti in t]          # días desde la primera medida
    y = [m["desvio"] for m in medidas]
    ultimo = y[-1]
    base = {"n": len(medidas), "dias": round(x[-1], 1), "desvio_ultimo": round(ultimo, 4),
            "desvio_medio": round(sum(y) / len(y), 4), "ultima_medida": medidas[-1]["ts"], "umbral": UMBRAL}
    if len(medidas) < MIN_MEDIDAS or x[-1] < MIN_DIAS:
        return {**base, "estado": "sin_datos_suficientes",
                "motivo": f"hacen falta {MIN_MEDIDAS} medidas en {MIN_DIAS} días o más"}
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxx = sum((xi - mx) ** 2 for xi in x)
    pend = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sxx if sxx > 0 else 0.0   # desvío por día
    ord_ = my - pend * mx
    actual = ord_ + pend * x[-1]
    res = {**base, "pendiente_pct_semana": round(pend * 7 * 100, 2), "desvio_tendencia": round(actual, 4)}
    if actual >= UMBRAL:
        return {**res, "estado": "mantenimiento", "fecha_prevista": ahora.date().isoformat()}
    if pend <= 1e-6:
        return {**res, "estado": "estable", "fecha_prevista": None}
    dias = (UMBRAL - actual) / pend
    fecha = (t[-1] + timedelta(days=dias)).date().isoformat()
    return {**res, "estado": "vigilar" if dias <= AVISO_DIAS else "estable", "fecha_prevista": fecha,
            "dias_hasta_umbral": round(dias, 1)}
