"""Scripts de comparación de ensayos (src/verificacion/comparar_carga_real.py y comparar_tramo.py)."""
import csv

from conftest import cargar

ccr = cargar("src/verificacion/comparar_carga_real.py", "comparar_carga_real")


def test_tiempo_de_cada_tarea_desde_el_fichero_de_fases(tmp_path, monkeypatch):
    f = tmp_path / "fases.csv"
    filas = [("reposo", 0, 0.0), ("render", 0, 0.0), ("enfriamiento_entre_1", 4500, 214.0), ("rafaga_1", 4500, 214.0),
             ("enfriamiento_entre_2", 4950, 232.1), ("rafaga_2", 4950, 232.1), ("enfriamiento", 5400, 249.2), ("fin", 5400, 249.2)]
    with open(f, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["ts_utc", "fase", "trabajo", "segundos_tarea"])
        for i, (fase, t, s) in enumerate(filas):
            w.writerow([f"2026-12-02T18:{i:02d}:00Z", fase, t, s])
    monkeypatch.setattr(ccr, "RAIZ", tmp_path)
    assert ccr.tiempos("fases.csv") == {"render": 214.0, "rafaga_1": 18.1, "rafaga_2": 17.1}
