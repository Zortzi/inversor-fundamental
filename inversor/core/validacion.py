"""Validación de la nota: ¿las empresas con nota alta rinden más en las semanas siguientes?

Usa notas_historial.csv (una foto por actualización, con la nota y el precio de ese día).
Para cada par de fotos consecutivas se mide la rentabilidad del precio entre ambas (en moneda local,
sin dividendos) de las empresas según su nota al inicio del periodo. Es una prueba hacia delante:
cada actualización añade un dato nuevo, y hacen falta muchas semanas para sacar conclusiones.
"""
import numpy as np
import pandas as pd

BLOQUES_S = ["s_calidad", "s_crecimiento", "s_solidez", "s_valoracion", "s_consenso"]
MAX_RET = 0.6      # se descartan movimientos de más de ±60 % entre dos fotos (splits, errores de dato)
MIN_EMPRESAS = 25  # mínimo de empresas con nota y precio para evaluar un periodo


def _ic(x, r):
    ok = x.notna() & r.notna()
    # Spearman = Pearson sobre los rangos (así no hace falta scipy)
    return float(x[ok].rank().corr(r[ok].rank())) if ok.sum() >= MIN_EMPRESAS else np.nan


def evaluar(hn, quintiles=5):
    """Devuelve (periodos, bloques, resumen).

    periodos  una fila por periodo: fechas, nº de empresas, rentabilidad media de cada quintil
              (Q1 = notas más altas), diferencia Q1-Q5 y correlación nota-rentabilidad (IC, Spearman).
    bloques   IC medio de cada bloque (calidad, crecimiento, ...) sobre todos los periodos.
    resumen   dict con nº de periodos, IC medio, diferencia media Q1-Q5 y % de periodos con diferencia positiva.
    """
    vacio = pd.DataFrame()
    if hn is None or len(hn) == 0 or "precio" not in hn:
        return vacio, vacio, {"periodos": 0}
    h = hn.dropna(subset=["precio"]).copy()
    h = h[h["precio"] > 0]
    fechas = sorted(h["fecha"].unique())
    filas, ics = [], []
    for f0, f1 in zip(fechas[:-1], fechas[1:]):
        a = h[h["fecha"] == f0].drop_duplicates("ticker").set_index("ticker")
        b = h[h["fecha"] == f1].drop_duplicates("ticker").set_index("ticker")
        com = a.index.intersection(b.index)
        if len(com) < MIN_EMPRESAS:
            continue
        ret = (b.loc[com, "precio"] / a.loc[com, "precio"] - 1)
        a = a.loc[com]
        ok = ret.abs() <= MAX_RET
        ret, a = ret[ok], a[ok]
        nota = a["total"]
        valid = nota.notna()
        if valid.sum() < MIN_EMPRESAS:
            continue
        q = pd.qcut(nota[valid].rank(method="first"), quintiles, labels=False)  # 0 = nota más baja
        medias = ret[valid].groupby(q).mean() * 100
        fila = {"desde": f0, "hasta": f1, "empresas": int(valid.sum())}
        for i in range(quintiles):
            fila[f"Q{i + 1}"] = float(medias.get(quintiles - 1 - i, np.nan))   # Q1 = notas más altas
        fila["Q1-Q5"] = fila["Q1"] - fila[f"Q{quintiles}"]
        fila["IC"] = _ic(nota, ret)
        filas.append(fila)
        ics.append({b_: _ic(a[b_], ret) for b_ in BLOQUES_S if b_ in a})
    if not filas:
        return vacio, vacio, {"periodos": 0}
    periodos = pd.DataFrame(filas)
    bloques = pd.DataFrame(ics).mean().rename("IC medio").to_frame() if ics else vacio
    resumen = {"periodos": len(periodos), "ic": float(periodos["IC"].mean()),
               "q1_q5": float(periodos["Q1-Q5"].mean()), "aciertos": float((periodos["Q1-Q5"] > 0).mean() * 100)}
    return periodos, bloques, resumen
