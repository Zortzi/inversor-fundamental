"""Construcción automática del universo de empresas a analizar.

- S&P 500: tabla de Wikipedia (muy estable).
- Europa: tablas de Wikipedia de los índices nacionales (mejor esfuerzo; si una falla
  se salta y se avisa) + el archivo universo_semilla.csv, que siempre se incluye.
- universo_extra.csv: tu propia lista de empresas adicionales (opcional).
"""
import io
import logging
import os

import pandas as pd
import requests

log = logging.getLogger("universo")
CABECERA = {"User-Agent": "Mozilla/5.0 (compatible; inversor-fundamental/1.0)"}

# nombre, URL, sufijo de Yahoo, columnas posibles de ticker, columnas posibles de nombre
INDICES_EUROPA = [
    ("DAX", "https://en.wikipedia.org/wiki/DAX", ".DE", ["Ticker"], ["Company"]),
    ("CAC 40", "https://en.wikipedia.org/wiki/CAC_40", ".PA", ["Ticker"], ["Company"]),
    ("FTSE 100", "https://en.wikipedia.org/wiki/FTSE_100_Index", ".L", ["Ticker", "EPIC"], ["Company"]),
    ("IBEX 35", "https://en.wikipedia.org/wiki/IBEX_35", ".MC", ["Ticker"], ["Company"]),
    ("AEX", "https://en.wikipedia.org/wiki/AEX_index", ".AS", ["Ticker symbol", "Ticker"], ["Company"]),
    ("SMI", "https://en.wikipedia.org/wiki/Swiss_Market_Index", ".SW", ["Ticker", "Symbol"], ["Company", "Name"]),
    ("FTSE MIB", "https://en.wikipedia.org/wiki/FTSE_MIB", ".MI", ["Ticker"], ["Company"]),
    ("OMX Stockholm 30", "https://en.wikipedia.org/wiki/OMX_Stockholm_30", ".ST", ["Ticker"], ["Company"]),
]


def _tablas(url):
    r = requests.get(url, headers=CABECERA, timeout=30)
    r.raise_for_status()
    return pd.read_html(io.StringIO(r.text))


def limpia_ticker(valor, sufijo=""):
    """Normaliza un ticker de Wikipedia al formato de Yahoo Finance."""
    t = str(valor).strip()
    if not t or t.lower() == "nan":
        return None
    if ":" in t:
        t = t.split(":")[-1].strip()
    t = t.split()[0]
    if sufijo and t.upper().endswith(sufijo.upper()):
        return t  # ya trae el sufijo del mercado
    t = t.replace(".", "-")  # BT.A -> BT-A (formato Yahoo)
    return t + sufijo


def sp500():
    for t in _tablas("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"):
        if "Symbol" in t.columns and len(t) > 400:
            return pd.DataFrame({
                "ticker": t["Symbol"].map(lambda x: limpia_ticker(x)),
                "nombre": t.get("Security", t["Symbol"]),
                "indice": "S&P 500",
            }).dropna(subset=["ticker"])
    raise ValueError("No se encontró la tabla del S&P 500")


def indice_europeo(nombre, url, sufijo, cols_ticker, cols_nombre):
    for t in _tablas(url):
        ct = next((c for c in cols_ticker if c in t.columns), None)
        if ct is None or len(t) < 10:
            continue
        cn = next((c for c in cols_nombre if c in t.columns), ct)
        out = pd.DataFrame({
            "ticker": t[ct].map(lambda x: limpia_ticker(x, sufijo)),
            "nombre": t[cn],
            "indice": nombre,
        }).dropna(subset=["ticker"])
        return out
    raise ValueError(f"No se encontró tabla útil para {nombre}")


def _csv(ruta):
    if not os.path.exists(ruta):
        return pd.DataFrame(columns=["ticker", "nombre", "indice"])
    df = pd.read_csv(ruta, comment="#")
    df.columns = [c.strip().lower() for c in df.columns]
    if "indice" not in df:
        df["indice"] = os.path.basename(ruta)
    return df[["ticker", "nombre", "indice"]]


def construir(cfg, raiz="."):
    """Devuelve (DataFrame universo sin duplicados, lista de avisos)."""
    partes, avisos = [], []
    u = cfg["universo"]
    if u.get("sp500_wikipedia"):
        try:
            partes.append(sp500())
        except Exception as e:  # noqa: BLE001
            avisos.append(f"S&P 500 desde Wikipedia no disponible: {e}")
    if u.get("europa_wikipedia"):
        for spec in INDICES_EUROPA:
            try:
                partes.append(indice_europeo(*spec))
            except Exception as e:  # noqa: BLE001
                avisos.append(f"Índice {spec[0]} no disponible: {e}")
    for archivo in u.get("archivos", []):
        partes.append(_csv(os.path.join(raiz, archivo)))
    df = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["ticker", "nombre", "indice"])
    df["ticker"] = df["ticker"].astype(str).str.strip()
    df = df[df["ticker"].ne("") & df["ticker"].ne("nan")]
    df = df.groupby("ticker", as_index=False).agg(
        nombre=("nombre", "first"), indice=("indice", lambda s: ", ".join(dict.fromkeys(map(str, s)))))
    return df, avisos
