"""Informe semanal en Excel: se genera en cada actualización (data/informe_semanal.xlsx)."""
import os

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _hojas(final, hn, cfg, meta):
    """Construye las hojas del informe como DataFrames."""
    f = final.copy()
    for c in ("per_fwd", "tendencia", "upside", "s_valoracion", "s_calidad", "s_crecimiento", "s_solidez",
              "s_consenso", "mom_12m"):
        if c not in f:
            f[c] = np.nan if c != "tendencia" else ""
    f["tendencia"] = f["tendencia"].fillna("")
    f["trampa"] = np.where((f["s_valoracion"] >= 70) & (f["tendencia"] == "Bajista"), "⚠️", "")
    f["puesto"] = f["total"].rank(ascending=False, method="min")

    # cambios frente a la actualización anterior
    fechas = sorted(hn["fecha"].unique()) if len(hn) else []
    f["nota_prev"], f["clas_prev"] = np.nan, ""
    if len(fechas) >= 2:
        ant = hn[hn["fecha"] == fechas[-2]].drop_duplicates("ticker").set_index("ticker")
        f["nota_prev"] = f["ticker"].map(ant["total"])
        f["clas_prev"] = f["ticker"].map(ant["clasificacion"]).fillna("")
    f["cambio"] = (f["total"] - f["nota_prev"]).round(1)
    desde = fechas[-2] if len(fechas) >= 2 else None

    cols = {"puesto": "Puesto", "ticker": "Ticker", "nombre": "Empresa", "pais": "País", "sector_es": "Sector",
            "total": "Nota", "clasificacion": "Clasificación", "cambio": "Cambio",
            "s_calidad": "Calidad", "s_crecimiento": "Crecim.", "s_solidez": "Solidez",
            "s_valoracion": "Valoración", "s_consenso": "Consenso", "per": "PER", "per_fwd": "PER esperado",
            "upside": "Potencial analistas %", "tendencia": "Tendencia", "trampa": "⚠️", "cobertura": "Datos %"}

    def vista(df, extra=None):
        c = dict(cols)
        c.update(extra or {})
        return df[[k for k in c if k in df]].rename(columns=c)

    ok = f[f["total"].notna() & ~f.get("datos_antiguos", pd.Series(False, index=f.index)).astype(bool)] \
        if "datos_antiguos" in f else f[f["total"].notna()]
    ok = ok.sort_values("total", ascending=False)

    # resumen
    orden = [t[1] for t in sorted(cfg["tramos"], key=lambda t: -t[0])]
    dist = f["clasificacion"].value_counts()
    res = [("Fecha de la actualización (UTC)", meta.get("actualizado_utc", "")),
           ("Empresas analizadas", int(len(f))), ("Empresas con nota", int(f["total"].notna().sum())),
           ("Nota media", round(float(f["total"].mean()), 1) if f["total"].notna().any() else "—"),
           ("Pesos usados (calidad/crecimiento/solidez/valoración/consenso)",
            " / ".join(str(cfg["pesos"][b]) for b in ("calidad", "crecimiento", "solidez", "valoracion", "consenso")))]
    res += [(f"Clasificación: {n}", int(dist.get(n, 0))) for n in orden]
    res.append(("Sin datos suficientes", int(dist.get("Sin datos suficientes", 0))))
    cambios = f[(f["clas_prev"] != "") & (f["clasificacion"] != f["clas_prev"])]
    res += [("Comparado con la actualización del", desde or "— (primera actualización)"),
            ("Empresas que cambian de clasificación", int(len(cambios))),
            ("Posibles trampas de valor (⚠️)", int((f["trampa"] == "⚠️").sum()))]
    resumen = pd.DataFrame(res, columns=["Concepto", "Valor"])

    hojas = {"Resumen": resumen, "Top 25": vista(ok.head(25))}

    top_sec = ok.groupby("sector_es", group_keys=False).head(3).sort_values(["sector_es", "total"], ascending=[True, False])
    hojas["Top 3 por sector"] = vista(top_sec)

    if len(cambios):
        cc = cambios.assign(_a=cambios["cambio"].abs()).sort_values("_a", ascending=False)
        hojas["Cambios de clasificación"] = vista(cc, {"clas_prev": "Clasificación anterior", "nota_prev": "Nota anterior"})
    else:
        hojas["Cambios de clasificación"] = pd.DataFrame({"Info": ["Sin cambios de clasificación o primera actualización."]})

    mov = f[f["cambio"].abs() >= 5].assign(_a=lambda x: x["cambio"].abs()).sort_values("_a", ascending=False)
    hojas["Mayores movimientos"] = vista(mov.head(30)) if len(mov) else \
        pd.DataFrame({"Info": ["Ninguna empresa se mueve 5 puntos o más (o primera actualización)."]})

    ops = ok[(ok["total"] >= 70) & (ok["s_valoracion"] >= 60) & (ok["tendencia"] != "Bajista")]
    hojas["Calidad y valoración"] = vista(ops.sort_values("total", ascending=False).head(40)) if len(ops) else \
        pd.DataFrame({"Info": ["Ninguna empresa cumple a la vez nota ≥ 70, valoración ≥ 60 y tendencia no bajista."]})

    tr = f[f["trampa"] == "⚠️"].sort_values("total", ascending=False)
    hojas["Posibles trampas"] = vista(tr) if len(tr) else pd.DataFrame({"Info": ["Ninguna."]})

    if "indice" in f:
        mias = f[f["indice"].astype(str).str.contains("Mis empresas", na=False)].sort_values("total", ascending=False)
        if len(mias):
            hojas["Mis empresas"] = vista(mias, {"clas_prev": "Clasificación anterior"})
    return hojas


def _dar_formato(ruta):
    from openpyxl import load_workbook
    wb = load_workbook(ruta)
    relleno = PatternFill("solid", fgColor="1F3A5F")
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = relleno
            c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.freeze_panes = "A2"
        for i, col in enumerate(ws.columns, start=1):
            ancho = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(max(ancho + 2, 8), 46)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = "0.0"
    wb.save(ruta)


def generar(final, hn, cfg, meta, salida):
    """Escribe salida/informe_semanal.xlsx. Nunca debe romper la actualización: ante un fallo, avisa y sigue."""
    ruta = os.path.join(salida, "informe_semanal.xlsx")
    try:
        hojas = _hojas(final, hn, cfg, meta)
        with pd.ExcelWriter(ruta) as xw:
            for nombre, df in hojas.items():
                df.to_excel(xw, sheet_name=nombre[:31], index=False)
        _dar_formato(ruta)
        return ruta
    except Exception as e:  # noqa: BLE001
        print(f"AVISO: no se pudo generar el informe semanal ({e})")
        return None
