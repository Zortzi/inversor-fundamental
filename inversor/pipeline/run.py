"""Ejecuta todo el proceso: universo -> descarga -> scoring -> archivos en data/.

Uso:
    python -m pipeline.run               # proceso completo
    python -m pipeline.run --max 30      # prueba rápida con 30 empresas
"""
import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

from core.scoring import puntuar
from pipeline import informe, universe
from pipeline.fetch import Divisas, descargar_todo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cargar_config(ruta=None):
    with open(ruta or os.path.join(RAIZ, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def guardar_historial(final, salida, fecha=None):
    """Añade la foto de hoy a notas_historial.csv (una fila por empresa y fecha)."""
    fecha = fecha or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ruta = os.path.join(salida, "notas_historial.csv")
    cols = ["ticker", "nombre", "total", "clasificacion", "cobertura"] + [c for c in final if c.startswith("s_")]
    if "precio" in final:
        cols.append("precio")   # para medir después si las notas altas rindieron más (core/validacion.py)
    nuevo = final[cols].copy()
    redond = [c for c in cols if c == "total" or c.startswith("s_")]
    nuevo[redond] = nuevo[redond].round(1)
    nuevo.insert(0, "fecha", fecha)
    if os.path.exists(ruta):
        ant = pd.read_csv(ruta)
        nuevo = pd.concat([ant[ant["fecha"] != fecha], nuevo], ignore_index=True)
    nuevo.to_csv(ruta, index=False)
    return nuevo


def ejecutar(uni, cfg, salida, factory=None, divisas=None, max_empresas=None, progreso=print):
    """Descarga, puntúa y guarda. Devuelve el DataFrame final."""
    os.makedirs(salida, exist_ok=True)
    divisas = divisas or Divisas(factory)
    nuevo, hist, errores = descargar_todo(uni, divisas, cfg, factory, max_empresas, progreso)

    ruta_latest = os.path.join(salida, "latest.csv")
    ruta_hist = os.path.join(salida, "history.csv")

    # Si una empresa falla hoy pero había datos anteriores, se conservan marcados como antiguos
    if os.path.exists(ruta_latest):
        previo = pd.read_csv(ruta_latest)
        cols_nuevas = set(nuevo["ticker"]) if len(nuevo) else set()
        previo = previo[~previo["ticker"].isin(cols_nuevas) & previo["ticker"].isin(uni["ticker"])].copy()
        if len(previo):
            previo["datos_antiguos"] = True
            nuevo = pd.concat([nuevo, previo], ignore_index=True)
        if os.path.exists(ruta_hist) and len(previo):
            h_prev = pd.read_csv(ruta_hist)
            h_prev = h_prev[h_prev["ticker"].isin(previo["ticker"])]
            hist = pd.concat([hist, h_prev], ignore_index=True)

    if nuevo.empty:
        raise RuntimeError("No se pudo descargar ninguna empresa: no se modifica nada.")

    final = puntuar(nuevo, cfg)
    final = final.sort_values("total", ascending=False, na_position="last").reset_index(drop=True)
    final.to_csv(ruta_latest, index=False)
    hist.to_csv(ruta_hist, index=False)
    hn = guardar_historial(final, salida)
    with pd.ExcelWriter(os.path.join(salida, "ranking.xlsx")) as xw:
        final.to_excel(xw, sheet_name="Ranking", index=False)
        hist.to_excel(xw, sheet_name="Historico", index=False)
    with open(os.path.join(salida, "errores.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(f"{t}\t{m}" for t, m in errores))
    meta = {
        "actualizado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "empresas_ok": int(len(final)), "empresas_con_error": len(errores),
        "universo": int(len(uni)),
    }
    with open(os.path.join(salida, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    informe.generar(final, hn, cfg, meta, salida)
    progreso(f"Terminado: {meta}")
    return final


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=None, help="limitar nº de empresas (pruebas)")
    ap.add_argument("--salida", default=os.path.join(RAIZ, "data"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cfg = cargar_config()
    uni, avisos = universe.construir(cfg, RAIZ)
    for a in avisos:
        print("AVISO:", a)
    print(f"Universo: {len(uni)} empresas")
    ejecutar(uni, cfg, args.salida, max_empresas=args.max)


if __name__ == "__main__":
    sys.path.insert(0, RAIZ)
    main()
