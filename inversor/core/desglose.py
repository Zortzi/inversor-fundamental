"""Desglose del M-score de Beneish: qué variable sube o baja la puntuación."""
import math

CONSTANTE = -4.84
UMBRAL = -1.78
# clave: (coeficiente, valor de una empresa sin cambios, qué mide, qué revisar si es la causa)
VARIABLES = {
    "m_dsri": (0.920, 1.0, "Lo que le deben sus clientes crece más que las ventas",
               "las cuentas a cobrar: ventas a plazos muy largos, una adquisición o un cambio contable"),
    "m_gmi": (0.528, 1.0, "El margen bruto empeora", "el margen bruto: con márgenes a la baja hay más presión para maquillar"),
    "m_aqi": (0.404, 1.0, "Pesan más los activos poco tangibles",
              "el balance: adquisiciones, fondo de comercio o gastos apuntados como activo"),
    "m_sgi": (0.892, 1.0, "Crecimiento de las ventas", "de dónde viene el crecimiento: negocio propio o adquisiciones"),
    "m_depi": (0.115, 1.0, "Amortiza más despacio que antes", "si ha cambiado la vida útil de sus activos"),
    "m_sgai": (-0.172, 1.0, "Gastos generales respecto a las ventas", "los gastos generales y de administración"),
    "m_lvgi": (-0.327, 1.0, "Endeudamiento respecto a los activos", "la deuda"),
    "m_tata": (4.679, 0.0, "Beneficio que no se ha cobrado en caja", "la diferencia entre el beneficio y la caja que genera"),
}
BASE = CONSTANTE + sum(c * n for c, n, _, _ in VARIABLES.values())   # empresa sin cambios: -2,48
TOPE = 10.0   # los índices se recortan a 0-10 para que una base casi nula no dispare el resultado


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def usado(clave, valor):
    """Valor que entra en la fórmula: sin dato = neutro; los índices, recortados."""
    neutro = VARIABLES[clave][1]
    if math.isnan(valor):
        return neutro
    return valor if clave == "m_tata" else min(max(valor, 0.0), TOPE)


def desglose(fila):
    """Lista de variables ordenada de la que más sube la puntuación a la que más la baja.

    Vacía si la fila no tiene las variables guardadas (datos anteriores a esta versión).
    """
    if math.isnan(_num(fila.get("m_dsri"))):
        return []
    out = []
    for clave, (coef, neutro, nombre, revisar) in VARIABLES.items():
        valor = _num(fila.get(clave))
        out.append({"clave": clave, "nombre": nombre, "revisar": revisar, "valor": valor,
                    "aporta": coef * (usado(clave, valor) - neutro),
                    "recortado": clave != "m_tata" and not math.isnan(valor) and not 0 <= valor <= TOPE})
    return sorted(out, key=lambda f: -f["aporta"])
