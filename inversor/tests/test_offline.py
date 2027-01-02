import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import metrics  # noqa: E402
from core.scoring import puntuar, puntuacion_total  # noqa: E402
from pipeline.fetch import Divisas  # noqa: E402
from pipeline.run import cargar_config, ejecutar  # noqa: E402
from pipeline.universe import limpia_ticker  # noqa: E402
from tests.fake_yahoo import FakeTicker  # noqa: E402


def universo(n=60):
    t = [f"EMP{i:02d}" for i in range(n)] + ["MALO1", "MALO2"]
    return pd.DataFrame({"ticker": t, "nombre": t, "indice": "test"})


def test_pipeline_completo(tmp_path):
    cfg = cargar_config()
    cfg.update(pausa_segundos=0, pausa_reintento=0)
    df = ejecutar(universo(), cfg, str(tmp_path), factory=FakeTicker,
                  divisas=Divisas(FakeTicker), progreso=lambda *_: None)
    assert len(df) == 60                      # las 2 empresas "malas" se descartan
    assert (tmp_path / "errores.txt").read_text().count("MALO") == 2
    for f in ("latest.csv", "history.csv", "ranking.xlsx", "meta.json"):
        assert (tmp_path / f).exists()
    assert df["total"].between(0, 100).all()
    assert df["clasificacion"].notna().all()
    # ordenado de mayor a menor nota
    t = df["total"].dropna().tolist()
    assert t == sorted(t, reverse=True)
    # una segunda ejecución con fallos conserva los datos anteriores marcados como antiguos
    ejecutar(universo(), cfg, str(tmp_path), factory=lambda s: (_ for _ in ()).throw(RuntimeError("caído")) if s != "EMP00" else FakeTicker(s),
             divisas=Divisas(FakeTicker), progreso=lambda *_: None)
    d2 = pd.read_csv(tmp_path / "latest.csv")
    assert len(d2) == 60 and d2["datos_antiguos"].sum() == 59


def test_libra_en_peniques():
    cfg = cargar_config()
    t = FakeTicker("EMP00")
    for s in ("EMP%02d" % i for i in range(60)):
        t = FakeTicker(s)
        if t.info["currency"] == "GBp":
            break
    from pipeline.fetch import descargar_empresa
    fila, _ = descargar_empresa(t.s, "x", "x", Divisas(FakeTicker), cfg, FakeTicker)
    assert fila["moneda"] == "GBP"
    assert 15 < fila["precio"] < 320          # precio en libras, no en peniques


def test_dcf_y_cagr():
    assert math.isclose(metrics.cagr([100, 121]), 0.21)
    assert math.isnan(metrics.cagr([-5, 10]))
    v = metrics.dcf_por_accion(100, 0.05, 0.09, 0.02, 5, 0, 10)
    assert v > 0
    assert math.isnan(metrics.dcf_por_accion(-1, 0.05, 0.09, 0.02, 5, 0, 10))


def test_financieras_no_usan_ratios_industriales():
    cfg = cargar_config()
    filas = []
    for i in range(40):
        filas.append({"ticker": f"B{i}", "sector": "Financial Services", "roic": i, "roe": i, "margen_ebitda": i,
                      "margen_neto": i, "crec_ingresos": i, "crec_bpa": i, "crec_fcf": i,
                      "deuda_neta_ebitda": 1, "cobertura_intereses": 1, "piotroski": 5, "altman_z": 2,
                      "per": 10, "ev_ebitda": 5, "fcf_yield": 3, "margen_dcf": 5, "p_b_fin": 1 + i / 10,
                      "rec_media": 2, "upside": 10, "n_analistas": 10})
    df = puntuar(pd.DataFrame(filas), cfg)
    assert df["s_solidez"].isna().all()       # bloque no aplicable -> se renormaliza
    assert df["total"].notna().all()


def test_pesos_y_renormalizacion():
    df = pd.DataFrame({"s_calidad": [80, 80], "s_crecimiento": [60, 60], "s_solidez": [40, np.nan],
                       "s_valoracion": [50, 50], "s_consenso": [np.nan, np.nan]})
    pesos = {"calidad": 1, "crecimiento": 1, "solidez": 1, "valoracion": 1, "consenso": 1}
    t = puntuacion_total(df, pesos)
    assert t[0] == 57.5 and t[1] == 63.3


def test_limpia_ticker():
    assert limpia_ticker("ADS", ".DE") == "ADS.DE"
    assert limpia_ticker("ADS.DE", ".DE") == "ADS.DE"
    assert limpia_ticker("BT.A", ".L") == "BT-A.L"
    assert limpia_ticker("BME: ACS", ".MC") == "ACS.MC"
    assert limpia_ticker("BRK.B") == "BRK-B"


def test_beneish_desglose():
    from core.desglose import BASE, UMBRAL, desglose
    base = {"ingresos": 100, "beneficio_bruto": 40, "cuentas_cobrar": 10, "activos": 200, "activo_corriente": 80,
            "inmovilizado": 60, "amortizacion": 6, "gastos_gen": 20, "deuda_lp": 40, "pasivo_corriente": 50,
            "beneficio_neto": 10, "cfo": 10}
    inflada = dict(base, ingresos=150, cuentas_cobrar=40, beneficio_neto=40, cfo=0)
    inflada.pop("gastos_gen")                                  # una variable sin dato
    a = pd.DataFrame([dict(base), inflada], index=[2024, 2025])
    m = metrics.beneish(a)[0]
    filas = desglose(metrics.beneish_variables(a))
    assert len(filas) == 8 and math.isclose(BASE, -2.48) and UMBRAL == -1.78
    assert math.isclose(BASE + sum(f["aporta"] for f in filas), m)   # el desglose cuadra con la nota
    assert [f["clave"] for f in filas[:2]] == ["m_dsri", "m_tata"]    # ordenado: primero lo que más sube
    sgai = next(f for f in filas if f["clave"] == "m_sgai")
    assert math.isnan(sgai["valor"]) and sgai["aporta"] == 0
    assert desglose({}) == []                                        # datos antiguos, sin variables


def test_beneish_en_los_resultados(tmp_path):
    from core.desglose import BASE, desglose
    cfg = cargar_config()
    cfg.update(pausa_segundos=0, pausa_reintento=0)
    df = ejecutar(universo(), cfg, str(tmp_path), factory=FakeTicker,
                  divisas=Divisas(FakeTicker), progreso=lambda *_: None)
    d = pd.read_csv(tmp_path / "latest.csv")
    con = d[d["beneish"].notna()]
    assert len(con) and len(df) == len(d)
    for _, r in con.iterrows():
        assert math.isclose(BASE + sum(f["aporta"] for f in desglose(r)), r["beneish"], abs_tol=1e-6)
    assert d[d["beneish"].isna()]["m_dsri"].isna().all()
