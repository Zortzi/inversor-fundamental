"""Genera datos de DEMOSTRACIÓN ficticios (empresas inventadas) para ver el dashboard sin internet."""
import os
import shutil
import sys
import tempfile

import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from pipeline.fetch import Divisas  # noqa: E402
from pipeline.run import cargar_config, ejecutar  # noqa: E402
from tests.fake_yahoo import FakeTicker  # noqa: E402

cfg = cargar_config()
cfg.update(pausa_segundos=0, pausa_reintento=0)
tickers = [f"DEMO{i:03d}" for i in range(150)]
uni = pd.DataFrame({"ticker": tickers, "nombre": tickers, "indice": "Demostración"})
with tempfile.TemporaryDirectory() as tmp:
    ejecutar(uni, cfg, tmp, factory=FakeTicker, divisas=Divisas(FakeTicker), progreso=lambda *_: None)
    shutil.copy(os.path.join(tmp, "latest.csv"), os.path.join(RAIZ, "data", "demo_latest.csv"))
    shutil.copy(os.path.join(tmp, "history.csv"), os.path.join(RAIZ, "data", "demo_history.csv"))
    shutil.copy(os.path.join(tmp, "meta.json"), os.path.join(RAIZ, "data", "demo_meta.json"))
print("Datos de demostración creados")
