"""Descarga de datos de Yahoo Finance (vía yfinance) para una empresa."""
import logging
import math
import time

import pandas as pd

from core.metrics import _f, calcular, momentum, revisiones, tabla_anual

log = logging.getLogger("fetch")

# unidades menores de cotización -> (moneda real, divisor)
UNIDAD_MENOR = {"GBp": ("GBP", 100.0), "GBX": ("GBP", 100.0), "ZAc": ("ZAR", 100.0), "ILA": ("ILS", 100.0)}

PAISES_EUROPA = {
    "Austria", "Belgium", "Denmark", "Finland", "France", "Germany", "Greece", "Ireland",
    "Italy", "Luxembourg", "Netherlands", "Norway", "Portugal", "Spain", "Sweden", "Switzerland",
    "United Kingdom", "Poland", "Czech Republic", "Hungary", "Iceland", "Jersey", "Guernsey",
    "Isle of Man", "Malta", "Cyprus", "Liechtenstein", "Monaco", "Estonia", "Latvia", "Lithuania",
}
SECTORES_ES = {
    "Technology": "Tecnología", "Healthcare": "Salud", "Financial Services": "Financiero",
    "Consumer Cyclical": "Consumo cíclico", "Consumer Defensive": "Consumo defensivo",
    "Industrials": "Industriales", "Energy": "Energía", "Utilities": "Servicios públicos",
    "Basic Materials": "Materiales básicos", "Real Estate": "Inmobiliario",
    "Communication Services": "Comunicaciones",
}


class DatosInsuficientes(Exception):
    pass


def region_de(pais):
    if pais == "United States":
        return "EE. UU."
    return "Europa" if pais in PAISES_EUROPA else "Resto del mundo"


class Divisas:
    """Tipos de cambio con caché. `factory` permite sustituir yfinance en las pruebas."""

    def __init__(self, factory=None):
        import yfinance as yf
        self.factory = factory or yf.Ticker
        self.cache = {}

    def tasa(self, origen, destino):
        if not origen or not destino or origen == destino:
            return 1.0
        clave = (origen, destino)
        if clave not in self.cache:
            v = self._par(origen, destino)
            if math.isnan(v):  # vía dólar
                a, b = self._par(origen, "USD"), self._par("USD", destino)
                v = a * b
            self.cache[clave] = v
        return self.cache[clave]

    def _par(self, o, d):
        if o == d:
            return 1.0
        try:
            h = self.factory(f"{o}{d}=X").history(period="5d")["Close"].dropna()
            return float(h.iloc[-1]) if len(h) else float("nan")
        except Exception as e:  # noqa: BLE001
            log.warning("Divisa %s%s no disponible: %s", o, d, e)
            return float("nan")


def descargar_empresa(simbolo, nombre, indice, divisas, cfg, factory=None):
    """Devuelve (fila, historico_df). Lanza excepción si faltan datos esenciales."""
    import yfinance as yf
    t = (factory or yf.Ticker)(simbolo)
    info = t.info or {}
    precio_raw = _f(info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"))
    if math.isnan(precio_raw):
        raise DatosInsuficientes("sin precio")
    anual = tabla_anual(t.income_stmt, t.balance_sheet, t.cashflow)
    if anual.empty or len(anual.dropna(how="all")) == 0:
        raise DatosInsuficientes("sin estados financieros")

    moneda_raw = info.get("currency") or "USD"
    moneda_precio, divisor = UNIDAD_MENOR.get(moneda_raw, (moneda_raw, 1.0))
    moneda_fin = info.get("financialCurrency") or moneda_precio
    fx_fp = divisas.tasa(moneda_fin, moneda_precio)
    if math.isnan(fx_fp):
        raise DatosInsuficientes(f"sin tipo de cambio {moneda_fin}/{moneda_precio}")

    m = calcular(info, anual, fx_fp, cfg, divisor)
    try:
        cierres = t.history(period="1y")["Close"]
    except Exception:  # noqa: BLE001
        cierres = None
    m.update(momentum(info, cierres))
    try:
        m.update(revisiones(t.eps_trend, t.eps_revisions))
    except Exception as e:  # noqa: BLE001  (si Yahoo no da revisiones, se deja en blanco)
        log.info("%s: sin revisiones de estimaciones (%s)", simbolo, e)
    fx_pe = divisas.tasa(moneda_precio, "EUR")
    fx_fe = divisas.tasa(moneda_fin, "EUR")
    ult = anual.iloc[-1]

    pais = info.get("country") or ""
    sector = info.get("sector") or ""
    fila = {
        "ticker": simbolo, "nombre": info.get("longName") or info.get("shortName") or nombre,
        "indice": indice, "pais": pais, "region": region_de(pais),
        "sector": sector, "sector_es": SECTORES_ES.get(sector, sector or "Sin sector"),
        "industria": info.get("industry") or "", "moneda": moneda_precio,
        "cap_mercado_eur_m": m["cap_mercado"] * fx_pe / 1e6,
        "precio_eur": m["precio"] * fx_pe,
        # liquidez: volumen medio diario (3 meses) en millones de euros
        "liq_m_eur": _f(info.get("averageVolume")) * m["precio"] * fx_pe / 1e6,
        "ingresos_eur_m": _f(ult.get("ingresos")) * fx_fe / 1e6,
        "beneficio_neto_eur_m": _f(ult.get("beneficio_neto")) * fx_fe / 1e6,
        "ejercicio": int(anual.index[-1]),
        "actualizado": pd.Timestamp.today().strftime("%Y-%m-%d"),
        "datos_antiguos": False,
    }
    fila.update({k: v for k, v in m.items() if k != "cap_mercado"})

    cols = [c for c in ("ingresos", "ebitda", "beneficio_neto", "fcf", "deuda", "efectivo", "patrimonio") if c in anual]
    h = (anual[cols] * fx_fe / 1e6).reset_index()
    h.insert(0, "ticker", simbolo)
    return fila, h


def descargar_todo(universo, divisas, cfg, factory=None, max_empresas=None, progreso=print):
    filas, hist, errores = [], [], []
    total = len(universo) if not max_empresas else min(max_empresas, len(universo))
    for i, r in enumerate(universo.head(total).itertuples(index=False), 1):
        for intento in (1, 2):
            try:
                fila, h = descargar_empresa(r.ticker, r.nombre, r.indice, divisas, cfg, factory)
                filas.append(fila)
                hist.append(h)
                break
            except DatosInsuficientes as e:
                errores.append((r.ticker, str(e)))
                break
            except Exception as e:  # noqa: BLE001
                if intento == 2:
                    errores.append((r.ticker, f"{type(e).__name__}: {e}"))
                else:
                    time.sleep(cfg.get("pausa_reintento", 3))
        if i == 40 and not filas:
            raise RuntimeError("Las primeras 40 empresas han fallado: Yahoo Finance está bloqueando o limitando "
                               "las peticiones. Se cancela la ejecución; vuelve a intentarlo más tarde. "
                               f"Último error: {errores[-1] if errores else '—'}")
        if i % 25 == 0 or i == total:
            progreso(f"[{i}/{total}] ok={len(filas)} errores={len(errores)}")
        time.sleep(cfg.get("pausa_segundos", 0.4))
    historico = pd.concat(hist, ignore_index=True) if hist else pd.DataFrame()
    return pd.DataFrame(filas), historico, errores
