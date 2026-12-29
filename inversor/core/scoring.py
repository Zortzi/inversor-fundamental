"""Scoring fundamental: percentiles dentro del sector, bloques y nota total 0-100."""
import numpy as np
import pandas as pd

# bloque -> [(métrica, "alto" si más es mejor / "bajo" si menos es mejor)]
BLOQUES = {
    "calidad": [("roic", "alto"), ("roe", "alto"), ("margen_ebitda", "alto"), ("margen_neto", "alto"),
                ("conv_caja", "alto"), ("accruals", "bajo")],
    "crecimiento": [("crec_ingresos", "alto"), ("crec_bpa", "alto"), ("crec_fcf", "alto")],
    "solidez": [("deuda_neta_ebitda", "bajo"), ("cobertura_intereses", "alto"),
                ("piotroski", "alto"), ("altman_z", "alto"), ("dilucion", "bajo"),
                ("fcf_positivo", "alto"), ("vol_margen", "bajo"), ("gob_riesgo", "bajo")],
    "valoracion": [("per", "bajo"), ("per_fwd", "bajo"), ("ev_ebitda", "bajo"), ("fcf_yield", "alto"),
                   ("margen_dcf", "alto"), ("p_b_fin", "bajo"), ("rent_accionista", "alto"),
                   ("earnings_yield", "alto")],
    "consenso": [("rec_media", "bajo"), ("upside", "alto"), ("rev_bpa", "alto"), ("rev_analistas", "alto")],
}
NOMBRES_BLOQUE = {
    "calidad": "Calidad y rentabilidad", "crecimiento": "Crecimiento",
    "solidez": "Solidez financiera", "valoracion": "Valoración",
    "consenso": "Consenso de analistas",
}
# Para bancos y aseguradoras estos ratios no tienen sentido
SOLO_NO_FINANCIERAS = {"roic", "ev_ebitda", "deuda_neta_ebitda", "cobertura_intereses",
                       "altman_z", "piotroski", "fcf_yield", "margen_dcf", "margen_ebitda", "crec_fcf",
                       "conv_caja", "accruals", "fcf_positivo", "vol_margen", "earnings_yield",
                       "gob_riesgo"}  # gob_riesgo: para bancos el bloque de solidez no cambia
MIN_METRICAS_BLOQUE = 2   # un bloque con una sola métrica aplicable no se puntúa
CONSENSO = ["rec_media", "upside", "rev_bpa", "rev_analistas", "per_fwd"]  # dependen de analistas
SOLO_FINANCIERAS = {"p_b_fin"}
SECTOR_FINANCIERO = "Financial Services"
SIN_DATOS = "Sin datos suficientes"


def _percentil(s, alto=True):
    s = s.astype(float)
    n = int(s.notna().sum())
    if n == 0:
        return s
    if n == 1:
        return s.where(s.isna(), 50.0)
    p = (s.rank(method="average") - 1) / (n - 1) * 100
    return p if alto else 100 - p


def _percentil_sector(df, col, alto, min_grupo):
    out = _percentil(df[col], alto)
    for _, idx in df.groupby("sector").groups.items():
        if df.loc[idx, col].notna().sum() >= min_grupo:
            out.loc[idx] = _percentil(df.loc[idx, col], alto)
    return out


def calcular_bloques(df, cfg):
    """Añade s_<bloque> (0-100) y `cobertura` (% de métricas disponibles)."""
    df = df.copy()
    df["sector"] = df["sector"].fillna("").replace("", "Sin sector")
    es_fin = df["sector"] == SECTOR_FINANCIERO
    # columnas que pueden faltar en datos de ejecuciones antiguas
    for c in [m for ms in BLOQUES.values() for m, _ in ms] + ["n_analistas"]:
        if c not in df:
            df[c] = np.nan

    base = df.copy()
    sin_consenso = base["n_analistas"].fillna(0) < cfg["min_analistas"]
    base.loc[sin_consenso, CONSENSO] = np.nan

    tot_disp = pd.Series(0, index=df.index, dtype=float)
    tot_aplic = pd.Series(0, index=df.index, dtype=float)
    for bloque, mets in BLOQUES.items():
        pcts, aplic = {}, {}
        for m, sentido in mets:
            serie = base[m].copy()
            if m in SOLO_NO_FINANCIERAS:
                serie[es_fin] = np.nan
                aplic[m] = ~es_fin
            elif m in SOLO_FINANCIERAS:
                serie[~es_fin] = np.nan
                aplic[m] = es_fin
            else:
                aplic[m] = pd.Series(True, index=df.index)
            tmp = base.assign(**{m: serie})
            pcts[m] = _percentil_sector(tmp, m, sentido == "alto", cfg["min_grupo_sector"])
        P = pd.concat(pcts, axis=1)
        A = pd.concat(aplic, axis=1).sum(axis=1)
        disp = P.notna().sum(axis=1)
        ok = (A >= MIN_METRICAS_BLOQUE) & (disp >= np.ceil(A / 2))
        df["s_" + bloque] = P.mean(axis=1).where(ok)
        tot_disp += disp
        tot_aplic += A
    df["cobertura"] = (tot_disp / tot_aplic.replace(0, np.nan) * 100).round(0)
    # "Fórmula mágica" (Greenblatt): buena (ROIC) y barata (earnings yield) a la vez, 0-100 sobre todo el universo
    pm = pd.concat([_percentil(df["earnings_yield"].where(~es_fin), True),
                    _percentil(df["roic"].where(~es_fin), True)], axis=1)
    df["formula_magica"] = pm.mean(axis=1).where(pm.notna().all(axis=1)).round(1)
    return df


def puntuacion_total(df, pesos):
    """Media ponderada de los bloques disponibles (pesos renormalizados). Necesita >= 3 bloques."""
    cols = ["s_" + b for b in pesos]
    S = df[cols].astype(float)
    w = pd.Series({"s_" + b: float(v) for b, v in pesos.items()})
    mask = S.notna()
    den = (mask * w).sum(axis=1).replace(0, np.nan)
    total = (S.fillna(0) * w).sum(axis=1) / den
    return total.where(mask.sum(axis=1) >= 3).round(1)


def clasificar(total, tramos):
    tramos = sorted(tramos, key=lambda t: -t[0])

    def f(x):
        if pd.isna(x):
            return SIN_DATOS
        for minimo, nombre in tramos:
            if x >= minimo:
                return nombre
        return tramos[-1][1]

    return total.map(f)


def puntuar(df, cfg):
    df = calcular_bloques(df, cfg)
    df["total"] = puntuacion_total(df, cfg["pesos"])
    df["clasificacion"] = clasificar(df["total"], cfg["tramos"])
    return df
