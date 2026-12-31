"""Escenarios de valoración (pesimista / base / optimista) y DCF inverso.

Usa el mismo DCF de dos fases que el resto del dashboard (core.metrics.dcf_por_accion): el crecimiento
baja linealmente desde g hasta el crecimiento terminal durante `anios` años. Todo por acción y en la
moneda de cotización.
"""
import math

import numpy as np

from core.metrics import dcf_por_accion

NAN = float("nan")


def valor_por_accion(fcf_ps, dn_ps, g, r, gt, anios=5):
    """Valor intrínseco por acción. g, r y gt en porcentaje (p. ej. 8 = 8 %)."""
    return dcf_por_accion(fcf_ps, g / 100, r / 100, gt / 100, anios, dn_ps, 1.0)


def escenarios_por_defecto(g_base, tasa=9.0, g_term=2.0):
    """Parámetros iniciales de los tres escenarios a partir del crecimiento base de la empresa (en %)."""
    return {
        "Pesimista": {"g": round(max(g_base - 5, -5.0), 1), "r": tasa + 1, "gt": max(g_term - 1, 0.0)},
        "Base": {"g": round(g_base, 1), "r": tasa, "gt": g_term},
        "Optimista": {"g": round(min(g_base + 4, 15.0), 1), "r": max(tasa - 1, 5.0), "gt": g_term + 0.5},
    }


def crecimiento_implicito(precio, fcf_ps, dn_ps, r=9.0, gt=2.0, anios=5, lo=-30.0, hi=60.0):
    """DCF inverso: crecimiento anual (en %) que justifica el precio actual.

    Devuelve (g, etiqueta): g puede ser NaN si no hay solución; etiqueta aclara los casos de límite.
    """
    if any(math.isnan(x) for x in (precio, fcf_ps, dn_ps)) or fcf_ps <= 0 or precio <= 0:
        return NAN, "no aplicable"
    f = lambda g: valor_por_accion(fcf_ps, dn_ps, g, r, gt, anios) - precio  # noqa: E731
    flo, fhi = f(lo), f(hi)
    if math.isnan(flo) or math.isnan(fhi):
        return NAN, "no aplicable"
    if flo > 0:
        return lo, f"incluso con un crecimiento de {lo:.0f} % el valor supera el precio"
    if fhi < 0:
        return hi, f"ni con un crecimiento de {hi:.0f} % se justifica el precio"
    for _ in range(60):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2, ""


def ponderado(valores, probabilidades):
    """Valor esperado con probabilidades (se normalizan). NaN si falta algún valor con probabilidad > 0."""
    v = np.array(valores, dtype=float)
    p = np.array(probabilidades, dtype=float)
    if p.sum() <= 0:
        return NAN
    p = p / p.sum()
    if np.any(np.isnan(v[p > 0])):
        return NAN
    return float(np.nansum(v * p))


def base_desde_fila(r, cfg_dcf):
    """(fcf_ps, dn_ps, g_base_%, aproximado) de una fila del ranking.

    Con las columnas exactas del pipeline (fcf_ps_dcf, dn_ps_dcf, g_dcf) el escenario Base coincide con el
    margen DCF del dashboard. Con datos anteriores se aproxima desde la rentabilidad FCF y los ratios de deuda.
    """
    def g(k):
        x = r.get(k)
        return NAN if x is None else float(x)

    f, dn, gb = g("fcf_ps_dcf"), g("dn_ps_dcf"), g("g_dcf")
    if not any(math.isnan(x) for x in (f, dn, gb)):
        return f, dn, gb, False
    precio, fy = g("precio"), g("fcf_yield")
    f = precio * fy / 100 if not (math.isnan(precio) or math.isnan(fy)) else NAN
    dne, eve = g("deuda_neta_ebitda"), g("ev_ebitda")
    if not any(math.isnan(x) for x in (dne, eve, precio)) and eve > dne:
        dn = precio * dne / (eve - dne)
    else:
        dn = 0.0 if not math.isnan(precio) else NAN
    bases = [x for x in (g("crec_fcf"), g("crec_ingresos")) if not math.isnan(x)]
    gb = float(np.mean(bases)) if bases else cfg_dcf["crecimiento_por_defecto"] * 100
    gb = min(max(gb, 0.0), cfg_dcf["crecimiento_max"] * 100)
    return f, dn, gb, True
