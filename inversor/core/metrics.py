"""Cálculo de métricas fundamentales a partir de los estados financieros anuales.

Todo el cálculo de ratios se hace en la moneda de cotización de la acción, para
poder combinar balances (moneda financiera) con precio y capitalización.
"""
import math

import numpy as np
import pandas as pd

from core.desglose import CONSTANTE, VARIABLES, usado

NAN = float("nan")

# campo interno -> (estado financiero, nombres posibles de la fila en Yahoo Finance)
FILAS = {
    "ingresos": ("income", "Total Revenue", "Operating Revenue"),
    "beneficio_bruto": ("income", "Gross Profit"),
    "ebit": ("income", "EBIT", "Operating Income"),
    "ebitda": ("income", "EBITDA", "Normalized EBITDA"),
    "beneficio_neto": ("income", "Net Income", "Net Income Common Stockholders"),
    "bai": ("income", "Pretax Income"),
    "impuestos": ("income", "Tax Provision"),
    "intereses": ("income", "Interest Expense", "Interest Expense Non Operating"),
    "bpa": ("income", "Diluted EPS", "Basic EPS"),
    "activos": ("balance", "Total Assets"),
    "patrimonio": ("balance", "Stockholders Equity", "Common Stock Equity",
                   "Total Equity Gross Minority Interest"),
    "deuda": ("balance", "Total Debt"),
    "efectivo": ("balance", "Cash Cash Equivalents And Short Term Investments",
                 "Cash And Cash Equivalents"),
    "activo_corriente": ("balance", "Current Assets"),
    "pasivo_corriente": ("balance", "Current Liabilities"),
    "pasivo_total": ("balance", "Total Liabilities Net Minority Interest"),
    "retenidos": ("balance", "Retained Earnings"),
    "acciones": ("balance", "Ordinary Shares Number", "Share Issued"),
    "cfo": ("cash", "Operating Cash Flow", "Cash Flow From Continuing Operating Activities"),
    "capex": ("cash", "Capital Expenditure"),
    "fcf": ("cash", "Free Cash Flow"),
    "dividendos": ("cash", "Cash Dividends Paid", "Common Stock Dividend Paid"),
    "recompras": ("cash", "Repurchase Of Capital Stock", "Common Stock Payments"),
    "emisiones": ("cash", "Issuance Of Capital Stock", "Common Stock Issuance"),
    # media de acciones del ejercicio (Yahoo la ajusta por splits, a diferencia del balance)
    "acciones_dil": ("income", "Diluted Average Shares", "Basic Average Shares"),
    # Beneish M-score
    "cuentas_cobrar": ("balance", "Accounts Receivable", "Receivables"),
    "inmovilizado": ("balance", "Net PPE"),
    "amortizacion": ("cash", "Depreciation And Amortization", "Depreciation Amortization Depletion", "Depreciation"),
    "gastos_gen": ("income", "Selling General And Administration"),
    "deuda_lp": ("balance", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"),
    "bn_continuadas": ("income", "Net Income Continuous Operations",
                       "Net Income From Continuing Operation Net Minority Interest"),
}

COLUMNAS_METRICAS = [
    # calidad
    "roic", "roe", "margen_ebitda", "margen_neto", "conv_caja", "accruals",
    # manipulación contable (fuera de la nota)
    "beneish", "beneish_n", *VARIABLES,
    # estabilidad
    "fcf_positivo", "vol_margen",
    # crecimiento
    "crec_ingresos", "crec_bpa", "crec_fcf",
    # solidez
    "deuda_neta_ebitda", "cobertura_intereses", "piotroski", "altman_z", "dilucion",
    # valoración
    "fcf_ps_dcf", "dn_ps_dcf", "g_dcf", "per", "per_fwd", "per_norm", "ev_ebitda", "fcf_yield", "margen_dcf", "p_b", "p_b_fin", "rent_accionista", "earnings_yield",
    # consenso
    "rec_media", "upside", "n_analistas", "rev_bpa", "rev_analistas",
    # propiedad y gobierno corporativo (fuera de la nota)
    "inst_pct", "insiders_pct", "gob_riesgo", "gob_junta", "gob_retribucion", "gob_auditoria", "gob_derechos",
]


def _f(x):
    """Convierte a float; devuelve NaN si no es un número válido."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return NAN
    return NAN if (math.isnan(v) or math.isinf(v)) else v


def _div(a, b):
    a, b = _f(a), _f(b)
    if math.isnan(a) or math.isnan(b) or b == 0:
        return NAN
    return a / b


def _serie(df, nombres):
    """Primera fila disponible entre `nombres`, como Serie ordenada por fecha."""
    if df is None or getattr(df, "empty", True):
        return pd.Series(dtype=float)
    for n in nombres:
        if n in df.index:
            s = pd.to_numeric(df.loc[n], errors="coerce").dropna()
            if len(s):
                s.index = pd.to_datetime(s.index)
                return s.sort_index()
    return pd.Series(dtype=float)


def tabla_anual(income, balance, cash, max_anios=5):
    """Une los tres estados en una tabla con un ejercicio por fila (índice = año)."""
    fuentes = {"income": income, "balance": balance, "cash": cash}
    cols = {}
    for campo, (fuente, *nombres) in FILAS.items():
        s = _serie(fuentes[fuente], nombres)
        if len(s):
            cols[campo] = s
    if not cols:
        return pd.DataFrame()
    df = pd.DataFrame(cols)
    df = df.groupby(df.index.year).last()
    df.index.name = "anio"
    if "intereses" in df:
        df["intereses"] = df["intereses"].abs()
    if "cfo" in df and "capex" in df:
        calc = df["cfo"] - df["capex"].abs()
        df["fcf"] = df["fcf"].fillna(calc) if "fcf" in df else calc
    return df.tail(max_anios)


def cagr(serie):
    """Crecimiento anual compuesto; NaN si hay valores no positivos o pocos datos."""
    s = pd.Series(serie).dropna()
    if len(s) < 2:
        return NAN
    a, b, n = s.iloc[0], s.iloc[-1], len(s) - 1
    if a <= 0 or b <= 0:
        return NAN
    return (b / a) ** (1 / n) - 1


def dcf_por_accion(fcf0, g, tasa, g_term, anios, deuda_neta, acciones):
    """DCF de dos fases: el crecimiento baja linealmente de g a g_term en `anios`."""
    if any(math.isnan(_f(x)) for x in (fcf0, g, deuda_neta, acciones)):
        return NAN
    if fcf0 <= 0 or acciones <= 0 or tasa <= g_term:
        return NAN
    flujo, valor = fcf0, 0.0
    for t in range(1, anios + 1):
        gt = g + (g_term - g) * (t - 1) / max(anios - 1, 1)
        flujo *= 1 + gt
        valor += flujo / (1 + tasa) ** t
    terminal = flujo * (1 + g_term) / (tasa - g_term) / (1 + tasa) ** anios
    return (valor + terminal - deuda_neta) / acciones


def piotroski(a):
    """F-score de Piotroski (0-9) con los datos disponibles; NaN si hay pocos."""
    if len(a) < 2:
        return NAN
    u, p = a.iloc[-1], a.iloc[-2]

    def roa(r):
        return _div(r.get("beneficio_neto"), r.get("activos"))

    def apal(r):
        return _div(r.get("deuda"), r.get("activos"))

    def liq(r):
        return _div(r.get("activo_corriente"), r.get("pasivo_corriente"))

    def mb(r):
        return _div(r.get("beneficio_bruto"), r.get("ingresos"))

    def rot(r):
        return _div(r.get("ingresos"), r.get("activos"))

    def pos(x):
        return None if math.isnan(x) else x > 0

    def menor(x, y):
        return None if math.isnan(x) or math.isnan(y) else x < y

    def mayor(x, y):
        return None if math.isnan(x) or math.isnan(y) else x > y

    cfo, ni = _f(u.get("cfo")), _f(u.get("beneficio_neto"))
    acc_u, acc_p = _f(u.get("acciones_dil")), _f(p.get("acciones_dil"))
    if math.isnan(acc_u) or math.isnan(acc_p):
        acc_u, acc_p = _f(u.get("acciones")), _f(p.get("acciones"))
    pruebas = [
        pos(roa(u)),
        pos(cfo),
        mayor(roa(u), roa(p)),
        mayor(cfo, ni),
        menor(apal(u), apal(p)),
        mayor(liq(u), liq(p)),
        None if math.isnan(acc_u) or math.isnan(acc_p) else acc_u <= acc_p * 1.005,
        mayor(mb(u), mb(p)),
        mayor(rot(u), rot(p)),
    ]
    validas = [x for x in pruebas if x is not None]
    if len(validas) < 6:
        return NAN
    return sum(validas) / len(validas) * 9


def altman_z(u, mcap):
    """Altman Z original (industriales). NaN si falta algún dato."""
    ta = _f(u.get("activos"))
    capital_trab = _f(u.get("activo_corriente")) - _f(u.get("pasivo_corriente"))
    partes = [
        1.2 * _div(capital_trab, ta),
        1.4 * _div(u.get("retenidos"), ta),
        3.3 * _div(u.get("ebit"), ta),
        0.6 * _div(mcap, u.get("pasivo_total")),
        1.0 * _div(u.get("ingresos"), ta),
    ]
    return NAN if any(math.isnan(x) for x in partes) else sum(partes)


def beneish_variables(a):
    """Las 8 variables del M-score (claves m_*), sin recortar; NaN si falta el dato. {} sin dos años seguidos."""
    if len(a) < 2 or a.index[-1] - a.index[-2] != 1:
        return {}
    u, p = a.iloc[-1], a.iloc[-2]

    def razon(r, campo, base="ingresos"):
        den = _f(r.get(base))
        return _div(r.get(campo), den) if den > 0 else NAN

    def margen(r):
        return razon(r, "beneficio_bruto")

    def calidad_activo(r):
        no_blando = _f(r.get("activo_corriente")) + _f(r.get("inmovilizado"))
        return 1 - _div(no_blando, r.get("activos"))

    def tasa_amort(r):
        dep = abs(_f(r.get("amortizacion")))
        return _div(dep, dep + _f(r.get("inmovilizado")))

    def apal(r):
        return _div(_f(r.get("pasivo_corriente")) + _f(r.get("deuda_lp")), r.get("activos"))

    v = {
        "dsri": _div(razon(u, "cuentas_cobrar"), razon(p, "cuentas_cobrar")),
        "gmi": _div(margen(p), margen(u)) if margen(u) > 0 and margen(p) > 0 else NAN,
        "aqi": _div(calidad_activo(u), calidad_activo(p)),
        "sgi": _div(u.get("ingresos"), p.get("ingresos")),
        "depi": _div(tasa_amort(p), tasa_amort(u)),
        "sgai": _div(razon(u, "gastos_gen"), razon(p, "gastos_gen")),
        "lvgi": _div(apal(u), apal(p)),
    }
    bn = _f(u.get("bn_continuadas"))
    if math.isnan(bn):
        bn = _f(u.get("beneficio_neto"))
    tata = _div(bn - _f(u.get("cfo")), u.get("activos"))
    v["tata"] = tata
    return {"m_" + k: x for k, x in v.items()}


def beneish(a):
    """M-score de Beneish (modelo de 8 variables) con los dos últimos ejercicios.

    Devuelve (M, nº de variables con dato). Por encima de -1,78 las cuentas se parecen a las de
    empresas que maquillaron resultados: es una señal para revisar, no una prueba.
    Ventas, cuentas a cobrar y devengos (DSRI, SGI, TATA) son obligatorios; las demás variables,
    si faltan, valen 1 (neutras). Con menos de 6 con dato no se calcula.
    """
    v = beneish_variables(a)
    if not v:
        return NAN, 0
    n = sum(not math.isnan(x) for x in v.values())
    if n < 6 or any(math.isnan(v[k]) for k in ("m_dsri", "m_sgi", "m_tata")):
        return NAN, int(n)
    m = CONSTANTE + sum(coef * usado(k, v[k]) for k, (coef, *_) in VARIABLES.items())
    return m, int(n)


def momentum(info, cierres=None):
    """Tendencia de precio (no entra en la nota fundamental; sirve de filtro frente a 'trampas de valor').

    mom_12m      rentabilidad del último año (%), a partir del histórico de cierres
    dist_sma200  distancia del precio a su media de 200 sesiones (%)
    tendencia    Alcista (ambas positivas), Bajista (ambas negativas) o Mixta
    """
    out = {"mom_12m": NAN, "dist_sma200": NAN, "tendencia": ""}
    try:
        precio = _f(info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"))
        media = _f(info.get("twoHundredDayAverage"))
        if cierres is not None:
            c = pd.to_numeric(pd.Series(cierres), errors="coerce").dropna()
            if len(c) >= 200 and c.iloc[0] > 0:
                out["mom_12m"] = (c.iloc[-1] / c.iloc[0] - 1) * 100
                media = float(c.tail(200).mean())
                precio = float(c.iloc[-1])
        if not math.isnan(precio) and not math.isnan(media) and media > 0:
            out["dist_sma200"] = (precio / media - 1) * 100
        m, d = out["mom_12m"], out["dist_sma200"]
        if not math.isnan(m) and not math.isnan(d):
            out["tendencia"] = "Alcista" if (m > 0 and d > 0) else "Bajista" if (m < 0 and d < 0) else "Mixta"
    except Exception:  # noqa: BLE001
        pass
    return out


def revisiones(eps_trend, eps_revisions):
    """Revisiones de estimaciones de BPA de los analistas (datos de Yahoo; NaN si no hay).

    rev_bpa        variación % de la estimación de BPA del próximo ejercicio en los últimos 90 días
    rev_analistas  (subidas - bajadas) / (subidas + bajadas) de los últimos 30 días, de -100 a 100
    """
    out = {"rev_bpa": NAN, "rev_analistas": NAN}
    try:
        for per in ("+1y", "0y"):
            if eps_trend is not None and per in eps_trend.index:
                fila = eps_trend.loc[per]
                act, antes = _f(fila.get("current")), _f(fila.get("90daysAgo"))
                if not math.isnan(act) and not math.isnan(antes) and antes != 0:
                    out["rev_bpa"] = max(min((act - antes) / abs(antes) * 100, 100.0), -100.0)
                    break
        for per in ("+1y", "0y"):
            if eps_revisions is not None and per in eps_revisions.index:
                fila = eps_revisions.loc[per]
                up, down = _f(fila.get("upLast30days")), _f(fila.get("downLast30days"))
                if not math.isnan(up) and not math.isnan(down) and up + down > 0:
                    out["rev_analistas"] = (up - down) / (up + down) * 100
                    break
    except Exception:  # noqa: BLE001  (Yahoo cambia el formato a menudo: nunca debe romper la descarga)
        pass
    return out


def _pct(x):
    """Fracción de Yahoo (0-1) a porcentaje; NaN si no hay dato o no es creíble."""
    v = _f(x)
    return v * 100 if (not math.isnan(v) and 0 <= v <= 1.5) else NAN


def calcular(info, anual, fx_fp, cfg, divisor_precio=1.0):
    """Devuelve un dict con todas las métricas de una empresa.

    info          dict de Yahoo Finance
    anual         tabla anual en moneda financiera (ver tabla_anual)
    fx_fp         tipo de cambio moneda financiera -> moneda de cotización
    divisor_precio 100 si el precio cotiza en peniques/céntimos (GBp, ZAc...)
    """
    d = cfg["dcf"]
    fx = _f(fx_fp)
    if math.isnan(fx):
        fx = NAN
    monetarias = [c for c in anual.columns if c not in ("acciones", "acciones_dil")]
    ap = anual.copy()
    ap[monetarias] = ap[monetarias] * fx
    u = ap.iloc[-1]

    precio = _f(info.get("currentPrice") or info.get("regularMarketPrice")
                or info.get("previousClose")) / divisor_precio
    acciones = _f(info.get("impliedSharesOutstanding") or info.get("sharesOutstanding"))
    mcap = precio * acciones
    if math.isnan(mcap) and divisor_precio == 1:
        mcap = _f(info.get("marketCap"))
    if math.isnan(acciones) and not math.isnan(mcap) and precio > 0:
        acciones = mcap / precio

    sector = info.get("sector") or ""
    financiera = sector == "Financial Services"
    # el M-score no se diseñó para bancos ni aseguradoras
    m_score, m_n = (NAN, 0) if financiera else beneish(anual)
    m_vars = {} if math.isnan(m_score) else beneish_variables(anual)

    tasa_imp = _div(u.get("impuestos"), u.get("bai"))
    tasa_imp = 0.25 if math.isnan(tasa_imp) else min(max(tasa_imp, 0.0), 0.4)

    ni, ebit, ebitda = _f(u.get("beneficio_neto")), _f(u.get("ebit")), _f(u.get("ebitda"))
    patrimonio, deuda, efectivo = _f(u.get("patrimonio")), _f(u.get("deuda")), _f(u.get("efectivo"))
    fcf = _f(u.get("fcf"))
    deuda_neta = deuda - efectivo if not (math.isnan(deuda) or math.isnan(efectivo)) else NAN

    capital = patrimonio + deuda - efectivo if not math.isnan(deuda_neta) else NAN
    roic = _div(ebit * (1 - tasa_imp), capital) if (not math.isnan(capital) and capital > 0) else NAN
    roe = _div(ni, patrimonio) if patrimonio > 0 else NAN

    # deuda neta / EBITDA: si el EBITDA es <= 0 con deuda neta positiva, se penaliza con 99
    if math.isnan(deuda_neta) or math.isnan(ebitda):
        dn_ebitda = NAN
    elif ebitda <= 0:
        dn_ebitda = 99.0 if deuda_neta > 0 else NAN
    else:
        dn_ebitda = deuda_neta / ebitda

    intereses = _f(u.get("intereses"))
    cobertura = NAN if (math.isnan(intereses) or intereses <= 0) else _div(ebit, intereses)
    if not math.isnan(cobertura):
        cobertura = max(min(cobertura, 50.0), -10.0)

    # crecimiento
    crec_ing = cagr(ap["ingresos"]) if "ingresos" in ap else NAN
    serie_bpa = ap["bpa"] if "bpa" in ap else (ap["beneficio_neto"] if "beneficio_neto" in ap else pd.Series(dtype=float))
    crec_bpa = cagr(serie_bpa)
    crec_fcf = cagr(ap["fcf"]) if "fcf" in ap else NAN

    # calidad de los beneficios: caja generada por cada euro de beneficio (3 años) y accruals
    conv_caja = NAN
    if "fcf" in ap and "beneficio_neto" in ap:
        t3 = ap[["fcf", "beneficio_neto"]].dropna().tail(3)
        if len(t3) >= 2 and t3["beneficio_neto"].sum() > 0:
            conv_caja = min(max(t3["fcf"].sum() / t3["beneficio_neto"].sum() * 100, -100.0), 300.0)
    accruals = NAN
    if "cfo" in ap and "activos" in ap:
        accruals = _div(ni - _f(u.get("cfo")), ap["activos"].dropna().tail(2).mean()) * 100

    # dilución anual de acciones (negativa = la empresa recompra)
    dilucion = NAN
    if "acciones_dil" in anual:
        sh = anual["acciones_dil"].dropna()
        if len(sh) >= 2 and sh.iloc[0] > 0 and sh.iloc[-1] > 0:
            dilucion = ((sh.iloc[-1] / sh.iloc[0]) ** (1 / (len(sh) - 1)) - 1) * 100

    # rentabilidad para el accionista: dividendos + recompras netas de emisiones (media 3 años) / capitalización
    rent_accionista = NAN
    if ("dividendos" in ap or "recompras" in ap) and not math.isnan(mcap) and mcap > 0:
        cols_ret = [c for c in ("dividendos", "recompras", "emisiones") if c in ap]
        r3 = ap[cols_ret].tail(3)
        r3 = r3.dropna(how="all", subset=[c for c in ("dividendos", "recompras") if c in r3])
        if len(r3):
            div = r3["dividendos"].abs().fillna(0) if "dividendos" in r3 else 0
            rec = r3["recompras"].abs().fillna(0) if "recompras" in r3 else 0
            emi = r3["emisiones"].fillna(0) if "emisiones" in r3 else 0
            rent_accionista = min(max(float((div + rec - emi).mean()) / mcap * 100, -50.0), 50.0)

    # estabilidad: porcentaje de años con flujo de caja libre positivo y variabilidad del margen operativo
    fcf_positivo = NAN
    if "fcf" in anual:
        fs = anual["fcf"].dropna()
        if len(fs) >= 3:
            fcf_positivo = float((fs > 0).mean() * 100)
    vol_margen = NAN
    if "ebit" in anual and "ingresos" in anual:
        mo = (anual["ebit"] / anual["ingresos"]).replace([np.inf, -np.inf], np.nan).dropna() * 100
        if len(mo) >= 3:
            vol_margen = float(mo.std(ddof=0))

    # valoración
    per = _div(mcap, ni) if (not math.isnan(ni) and ni > 0) else NAN
    # PER esperado (forward): precio / beneficio por acción previsto por los analistas (dato de Yahoo, sin unidades)
    n_an = _f(info.get("numberOfAnalystOpinions"))
    per_fwd = _f(info.get("forwardPE"))
    if math.isnan(per_fwd) or per_fwd <= 0 or per_fwd > 500 or math.isnan(n_an) or n_an < 3:
        per_fwd = NAN
    # PER normalizado: capitalización / beneficio neto medio de los últimos años (hasta 5), para no fiarse de un año pico
    per_norm = NAN
    if "beneficio_neto" in ap:
        _ni = ap["beneficio_neto"].dropna().tail(5)
        if len(_ni) >= 3 and _ni.mean() > 0 and not math.isnan(mcap):
            per_norm = min(mcap / float(_ni.mean()), 500.0)
    ev = mcap + deuda_neta if not math.isnan(deuda_neta) else NAN
    ev_ebitda = _div(ev, ebitda) if (not math.isnan(ebitda) and ebitda > 0) else NAN
    fcf_yield = _div(fcf, mcap)
    p_b = _div(mcap, patrimonio) if patrimonio > 0 else NAN
    earnings_yield = _div(ebit, ev) * 100 if (not math.isnan(ev) and ev > 0) else NAN
    if not math.isnan(earnings_yield):
        earnings_yield = min(max(earnings_yield, -50.0), 100.0)

    margen_dcf = NAN
    fcf_ps_dcf = dn_ps_dcf = g_dcf = NAN
    if not financiera and "fcf" in ap:
        ult = ap["fcf"].dropna().tail(3)
        fcf0 = float(ult.median()) if len(ult) else NAN
        bases = [x for x in (crec_fcf, crec_ing) if not math.isnan(x)]
        g = float(np.mean(bases)) if bases else d["crecimiento_por_defecto"]
        g = min(max(g, 0.0), d["crecimiento_max"])
        vi = dcf_por_accion(fcf0, g, d["tasa_descuento"], d["crecimiento_terminal"],
                            d["anios"], deuda_neta, acciones)
        margen_dcf = _div(vi, precio) - 1 if not math.isnan(_div(vi, precio)) else NAN
        # base exacta del DCF, por acción, para los escenarios del dashboard (core/escenarios.py)
        if not math.isnan(acciones) and acciones > 0:
            fcf_ps_dcf, g_dcf = fcf0 / acciones, g * 100
            dn_ps_dcf = deuda_neta / acciones if not math.isnan(deuda_neta) else NAN

    # consenso de analistas (los precios objetivo vienen en la misma unidad que el precio)
    objetivo = _f(info.get("targetMeanPrice")) / divisor_precio
    upside = _div(objetivo, precio) - 1 if not math.isnan(_div(objetivo, precio)) else NAN

    return {
        "precio": precio, "cap_mercado": mcap,
        "roic": roic * 100 if not math.isnan(roic) else NAN,
        "roe": roe * 100 if not math.isnan(roe) else NAN,
        "margen_ebitda": _div(ebitda, u.get("ingresos")) * 100,
        "margen_neto": _div(ni, u.get("ingresos")) * 100,
        "conv_caja": conv_caja, "accruals": accruals, "dilucion": dilucion,
        "beneish": m_score, "beneish_n": m_n if not math.isnan(m_score) else NAN,
        **{k: m_vars.get(k, NAN) for k in VARIABLES},
        "fcf_positivo": fcf_positivo, "vol_margen": vol_margen, "earnings_yield": earnings_yield,
        "rent_accionista": rent_accionista, "rev_bpa": NAN, "rev_analistas": NAN,
        "crec_ingresos": crec_ing * 100, "crec_bpa": crec_bpa * 100, "crec_fcf": crec_fcf * 100,
        "deuda_neta_ebitda": dn_ebitda, "cobertura_intereses": cobertura,
        "piotroski": piotroski(anual), "altman_z": altman_z(u, mcap),
        "fcf_ps_dcf": fcf_ps_dcf, "dn_ps_dcf": dn_ps_dcf, "g_dcf": g_dcf,
        "per": per, "per_fwd": per_fwd, "per_norm": per_norm, "ev_ebitda": ev_ebitda, "fcf_yield": fcf_yield * 100,
        "margen_dcf": margen_dcf * 100 if not math.isnan(margen_dcf) else NAN,
        "p_b": p_b, "p_b_fin": p_b if financiera else NAN,
        "rec_media": _f(info.get("recommendationMean")),
        "upside": upside * 100 if not math.isnan(upside) else NAN,
        "n_analistas": _f(info.get("numberOfAnalystOpinions")),
        "precio_objetivo": objetivo,
        "rentab_dividendo": _f(info.get("dividendYield")),
        # propiedad: % de acciones en manos de instituciones y de directivos/consejeros
        "inst_pct": _pct(info.get("heldPercentInstitutions")),
        "insiders_pct": _pct(info.get("heldPercentInsiders")),
        # gobierno corporativo (ISS vía Yahoo): de 1 (menor riesgo) a 10 (mayor riesgo)
        "gob_riesgo": _f(info.get("overallRisk")), "gob_junta": _f(info.get("boardRisk")),
        "gob_retribucion": _f(info.get("compensationRisk")), "gob_auditoria": _f(info.get("auditRisk")),
        "gob_derechos": _f(info.get("shareHolderRightsRisk")),
    }
