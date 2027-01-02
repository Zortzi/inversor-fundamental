"""Dashboard de análisis fundamental (Streamlit)."""
import json
import os
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from core.validacion import evaluar as evaluar_validacion  # noqa: E402
from core import escenarios as escen  # noqa: E402
from core.desglose import BASE as BASE_BENEISH, UMBRAL as UMBRAL_BENEISH, desglose  # noqa: E402
from core.scoring import (BLOQUES, NOMBRES_BLOQUE, SECTOR_FINANCIERO, SIN_DATOS, SOLO_NO_FINANCIERAS,  # noqa: E402
                          clasificar, puntuacion_total)  # noqa: E402

st.set_page_config(page_title="Análisis fundamental", page_icon="📊", layout="wide")

with open(os.path.join(RAIZ, "config.json"), encoding="utf-8") as f:
    CFG = json.load(f)


@st.cache_data(show_spinner=False)
def cargar():
    d = os.path.join(RAIZ, "data")
    real = os.path.exists(os.path.join(d, "latest.csv"))
    pref = "" if real else "demo_"
    df = pd.read_csv(os.path.join(d, pref + "latest.csv"))
    hist = pd.read_csv(os.path.join(d, pref + "history.csv"))
    meta = {}
    ruta_meta = os.path.join(d, "meta.json" if real else "demo_meta.json")
    if os.path.exists(ruta_meta):
        with open(ruta_meta, encoding="utf-8") as f:
            meta = json.load(f)
    ruta_hn = os.path.join(d, pref + "notas_historial.csv")
    hn = pd.read_csv(ruta_hn) if os.path.exists(ruta_hn) else pd.DataFrame(columns=["fecha", "ticker"])
    return df, hist, meta, not real, hn


df, hist, meta, es_demo, hn = cargar()
# columnas nuevas que pueden faltar en datos de ejecuciones antiguas
for _c in ("fcf_positivo", "vol_margen", "earnings_yield", "formula_magica", "mom_12m", "dist_sma200", "rev_bpa", "per_fwd", "per_norm", "liq_m_eur", "fcf_ps_dcf", "dn_ps_dcf", "g_dcf", "beneish", "beneish_n",
           "inst_pct", "insiders_pct", "gob_riesgo", "gob_junta", "gob_retribucion", "gob_auditoria", "gob_derechos"):
    if _c not in df:
        df[_c] = np.nan
if "tendencia" not in df:
    df["tendencia"] = ""
df["tendencia"] = df["tendencia"].fillna("")
if "precio_eur" not in df:  # datos anteriores a esta versión: solo conocemos el precio en euros de las cotizadas en EUR
    df["precio_eur"] = np.where(df["moneda"] == "EUR", df["precio"], np.nan)

st.title("📊 Análisis fundamental de empresas")
if es_demo:
    st.warning("**Datos de demostración (empresas ficticias).** Aún no se ha ejecutado la actualización "
               "automática; cuando se ejecute, aquí aparecerán las empresas reales.")
else:
    st.caption(f"Última actualización: {meta.get('actualizado_utc', '—')} UTC · "
               f"{meta.get('empresas_ok', len(df))} empresas analizadas")

# ---------------------------------------------------------------- barra lateral
sb = st.sidebar
sb.header("Pesos de la puntuación")
PERFILES = {  # calidad, crecimiento, solidez, valoración, consenso
    "Equilibrado": None,  # = pesos de config.json
    "Calidad": (40, 15, 20, 15, 10),
    "Valor": (15, 10, 20, 45, 10),
    "Crecimiento": (15, 45, 10, 15, 15),
    "Prudente": (25, 5, 40, 20, 10),
}


# Referencias orientativas por perfil: (operador, límite). No son recomendaciones: sirven para situar cada ratio.
REFERENCIAS = {
    "Equilibrado": {"roic": (">=", 10), "roe": (">=", 12), "margen_neto": (">=", 8), "crec_ingresos": (">=", 5),
                    "conv_caja": (">=", 80), "deuda_neta_ebitda": ("<=", 3), "cobertura_intereses": (">=", 5),
                    "piotroski": (">=", 6), "altman_z": (">=", 3), "dilucion": ("<=", 1), "per": ("<=", 20),
                    "per_fwd": ("<=", 18), "ev_ebitda": ("<=", 12), "fcf_yield": (">=", 4), "margen_dcf": (">=", 0),
                    "rent_accionista": (">=", 2)},
    "Calidad": {"roic": (">=", 15), "roe": (">=", 15), "margen_neto": (">=", 12), "crec_ingresos": (">=", 5),
                "conv_caja": (">=", 90), "deuda_neta_ebitda": ("<=", 2.5), "cobertura_intereses": (">=", 8),
                "piotroski": (">=", 7), "altman_z": (">=", 3), "dilucion": ("<=", 1), "per": ("<=", 25),
                "per_fwd": ("<=", 22), "ev_ebitda": ("<=", 15), "fcf_yield": (">=", 3), "margen_dcf": (">=", -10),
                "rent_accionista": (">=", 2)},
    "Valor": {"roic": (">=", 8), "roe": (">=", 10), "margen_neto": (">=", 5), "crec_ingresos": (">=", 0),
              "conv_caja": (">=", 80), "deuda_neta_ebitda": ("<=", 3), "cobertura_intereses": (">=", 4),
              "piotroski": (">=", 5), "altman_z": (">=", 2.5), "dilucion": ("<=", 2), "per": ("<=", 15),
              "per_fwd": ("<=", 13), "ev_ebitda": ("<=", 9), "fcf_yield": (">=", 6), "margen_dcf": (">=", 15),
              "rent_accionista": (">=", 4)},
    "Crecimiento": {"roic": (">=", 10), "roe": (">=", 12), "margen_neto": (">=", 8), "crec_ingresos": (">=", 12),
                    "conv_caja": (">=", 60), "deuda_neta_ebitda": ("<=", 3.5), "cobertura_intereses": (">=", 4),
                    "piotroski": (">=", 5), "altman_z": (">=", 2.5), "dilucion": ("<=", 3), "per": ("<=", 40),
                    "per_fwd": ("<=", 30), "ev_ebitda": ("<=", 25), "fcf_yield": (">=", 1), "margen_dcf": (">=", -20),
                    "rent_accionista": (">=", 0)},
    "Prudente": {"roic": (">=", 10), "roe": (">=", 12), "margen_neto": (">=", 8), "crec_ingresos": (">=", 2),
                 "conv_caja": (">=", 90), "deuda_neta_ebitda": ("<=", 2), "cobertura_intereses": (">=", 8),
                 "piotroski": (">=", 7), "altman_z": (">=", 3), "dilucion": ("<=", 0.5), "per": ("<=", 18),
                 "per_fwd": ("<=", 16), "ev_ebitda": ("<=", 10), "fcf_yield": (">=", 5), "margen_dcf": (">=", 5),
                 "rent_accionista": (">=", 3)},
}
ETIQ_REF = {"roic": "ROIC %", "roe": "ROE %", "margen_neto": "Margen neto %", "crec_ingresos": "Crec. ingresos % anual",
            "conv_caja": "Conversión de caja %", "deuda_neta_ebitda": "Deuda neta / EBITDA",
            "cobertura_intereses": "Cobertura de intereses", "piotroski": "Piotroski (0-9)", "altman_z": "Altman Z",
            "dilucion": "Dilución anual %", "per": "PER", "per_fwd": "PER esperado", "ev_ebitda": "EV/EBITDA",
            "fcf_yield": "Rentab. FCF %", "margen_dcf": "Margen seguridad DCF %", "rent_accionista": "Rentab. accionista %"}


def _aplicar_perfil(nombre):
    p = PERFILES[nombre]
    for i, b in enumerate(BLOQUES):
        st.session_state[f"w_{b}"] = int(CFG["pesos"][b]) if p is None else p[i]


for b in BLOQUES:
    if f"w_{b}" not in st.session_state:
        st.session_state[f"w_{b}"] = int(CFG["pesos"][b])
sb.caption("Perfiles con un clic:")
_cols_p = sb.columns(2)
for _i, _n in enumerate(PERFILES):
    _cols_p[_i % 2].button(_n, key=f"perfil_{_n}", on_click=_aplicar_perfil, args=(_n,), width="stretch")
pesos = {}
for b in BLOQUES:
    pesos[b] = sb.slider(NOMBRES_BLOQUE[b], 0, 100, step=5, key=f"w_{b}")
_actual = tuple(pesos[b] for b in BLOQUES)
_nombre_perfil = next((n for n, p in PERFILES.items()
                       if (tuple(int(CFG["pesos"][b]) for b in BLOQUES) if p is None else p) == _actual), "Personalizado")
sb.caption(f"Perfil actual: **{_nombre_perfil}**")
_perfil_ref = _nombre_perfil if _nombre_perfil in REFERENCIAS else "Equilibrado"
if sum(pesos.values()) == 0:
    sb.error("Pon al menos un peso mayor que 0.")
    st.stop()
sb.caption("Los pesos se normalizan automáticamente (no hace falta que sumen 100).")

sb.header("Filtros")
texto = sb.text_input("Buscar empresa o ticker")
regiones = sb.multiselect("Región", sorted(df["region"].dropna().unique()),
                          default=sorted(df["region"].dropna().unique()))
paises = sb.multiselect("País", sorted(df["pais"].dropna().unique()))
sectores = sb.multiselect("Sector", sorted(df["sector_es"].dropna().unique()))
clases = sb.multiselect("Clasificación", [t[1] for t in CFG["tramos"]] + [SIN_DATOS])
cap_min = sb.number_input("Capitalización mínima (M€)", 0, 5_000_000, 0, 1000)
analistas_min = sb.slider("Mínimo de analistas", 0, 40, 0)
cob_min = sb.slider("Cobertura mínima de datos (%)", 0, 100, 50, 10)
tendencias = sb.multiselect("Tendencia del precio", ["Alcista", "Mixta", "Bajista"])
sin_trampas = sb.checkbox("Ocultar posibles trampas de valor (⚠️)", value=False)
ocultar_antiguos = sb.checkbox("Ocultar empresas con datos antiguos", value=False)
liq_min = sb.number_input("Liquidez mínima (M€ negociados al día)", min_value=0.0, value=0.0, step=1.0,
                          help="Volumen medio diario de 3 meses en millones de euros. Importante para entrar y salir sin mover el precio.")
sin_gob = sb.checkbox("Ocultar gobierno corporativo de riesgo alto (ISS ≥ 8)", value=False)
sin_maquillaje = sb.checkbox("Ocultar posible maquillaje contable (🚩)", value=False,
                             help="M-score de Beneish por encima de -1,78. Las empresas sin dato no se ocultan.")
sin_avisos = sb.checkbox("Ocultar empresas con avisos de datos (🔍)", value=False)
sb.header("⭐ Favoritas")
_marcadas = df["indice"].astype(str).str.contains("Mis empresas", na=False)  # etiqueta de universo_extra.csv
_etiq = (df["nombre"].astype(str) + " (" + df["ticker"].astype(str) + ")")
_tick_a_etiq, _etiq_a_tick = dict(zip(df["ticker"], _etiq)), dict(zip(_etiq, df["ticker"]))
_defecto_t = df.loc[_marcadas, "ticker"].tolist()
_par = st.query_params.get("fav", None)
_ini_t = [t for t in str(_par).split(",") if t] if _par is not None else _defecto_t
sel_fav = sb.multiselect("Empresas en seguimiento", sorted(_etiq), key="favs",
                         default=[_tick_a_etiq[t] for t in _ini_t if t in _tick_a_etiq])
_fav_t = [_etiq_a_tick[e] for e in sel_fav]


def _tocar_favs(tickers, anadir):
    """Añade o quita empresas de favoritas (se ejecuta como callback, antes de redibujar la página)."""
    act = list(st.session_state.get("favs", []))
    for t in tickers:
        lab = _tick_a_etiq.get(t)
        if lab is None:
            continue
        if anadir and lab not in act:
            act.append(lab)
        elif not anadir and lab in act:
            act.remove(lab)
    st.session_state["favs"] = act
    st.toast(("⭐ Añadidas a favoritas: " if anadir else "Quitadas de favoritas: ") + ", ".join(tickers))

# la lista se guarda en el enlace de la página (añádelo a marcadores para conservarla)
if set(_fav_t) == set(_defecto_t):
    if "fav" in st.query_params:
        del st.query_params["fav"]
elif st.query_params.get("fav", None) != ",".join(_fav_t):
    st.query_params["fav"] = ",".join(_fav_t)
solo_mias = sb.checkbox("⭐ Mostrar solo mis favoritas", value=False)
sb.caption("Las de `universo_extra.csv` con la etiqueta «Mis empresas» aparecen preseleccionadas. "
           "Tu lista se guarda en el enlace de esta página: añádelo a marcadores.")
sb.header("📄 Informe semanal")
_ruta_inf = os.path.join(RAIZ, "data", ("demo_" if es_demo else "") + "informe_semanal.xlsx")
if os.path.exists(_ruta_inf):
    with open(_ruta_inf, "rb") as _fi:
        sb.download_button("⬇️ Descargar informe (Excel)", _fi.read(), "informe_semanal.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    sb.caption("Se genera en cada actualización (los lunes): resumen, mejores empresas, cambios de clasificación, "
               "mayores movimientos, trampas y «Mis empresas». Usa los pesos del perfil Equilibrado.")
else:
    sb.caption("El informe aparecerá tras la próxima actualización de datos.")

# notas personales (se guardan en el enlace de la página, parámetro "notas")
if "notas" not in st.session_state:
    try:
        _n0 = json.loads(str(st.query_params.get("notas", "{}")))
        st.session_state["notas"] = {str(k): str(x) for k, x in _n0.items()} if isinstance(_n0, dict) else {}
    except Exception:  # noqa: BLE001
        st.session_state["notas"] = {}

# ---------------------------------------------------------------- puntuación
d = df.copy()
d["mi_nota"] = d["ticker"].map(st.session_state["notas"]).fillna("")
d["total"] = puntuacion_total(d, pesos)
d["clasificacion"] = clasificar(d["total"], CFG["tramos"])
d["puesto"] = d["total"].rank(ascending=False, method="min")  # puesto en el ranking general
d["mia"] = np.where(d["ticker"].isin(_fav_t), "⭐", "")


# nota anterior (penúltima actualización) recalculada con los pesos actuales, para ver cambios
fechas_hn = sorted(hn["fecha"].unique()) if len(hn) else []
d["nota_prev"], d["clas_prev"] = np.nan, ""
if len(fechas_hn) >= 2:
    _ant = hn[hn["fecha"] == fechas_hn[-2]].drop_duplicates("ticker").copy()
    for _b in BLOQUES:
        if "s_" + _b not in _ant:
            _ant["s_" + _b] = np.nan
    _ant["total"] = puntuacion_total(_ant, pesos)
    _ant["clasificacion"] = clasificar(_ant["total"], CFG["tramos"])
    _ant = _ant.set_index("ticker")
    d["nota_prev"] = d["ticker"].map(_ant["total"])
    d["clas_prev"] = d["ticker"].map(_ant["clasificacion"]).fillna("")
d["cambio"] = (d["total"] - d["nota_prev"]).round(1)
# "trampa de valor": parece barata pero el precio sigue en tendencia bajista
d["trampa"] = np.where((d["s_valoracion"] >= 70) & (d["tendencia"] == "Bajista"), "⚠️", "")

# M-score de Beneish: por encima del umbral conviene revisar las cuentas
d["maquillaje"] = np.where(d["beneish"] > UMBRAL_BENEISH, "🚩", "")

# avisos de calidad de datos: valores extremos que suelen indicar un dato mal informado
def _col(n):
    return pd.to_numeric(d[n], errors="coerce") if n in d else pd.Series(np.nan, index=d.index)


_reglas = {
    "PER > 150": (_col("per") > 150) | (_col("per_fwd") > 150),
    "EV/EBITDA > 100": _col("ev_ebitda") > 100,
    "ROIC extremo": (_col("roic") > 80) | (_col("roic") < -100),
    "ROE extremo": _col("roe").abs() > 150,
    "Margen neto extremo": (_col("margen_neto") > 80) | (_col("margen_neto") < -100),
    "Crec. ingresos extremo": (_col("crec_ingresos") > 100) | (_col("crec_ingresos") < -50),
    "Dilución extrema (¿split?)": _col("dilucion").abs() > 20,
    "Potencial analistas extremo": (_col("upside") > 100) | (_col("upside") < -60),
    "Margen DCF extremo": _col("margen_dcf") > 300,
    "Pocos datos (<40 %)": _col("cobertura") < 40,
    "Datos de actualización anterior": (d["datos_antiguos"].astype(bool) if "datos_antiguos" in d
                                        else pd.Series(False, index=d.index)),
    "Cuentas desfasadas": _col("ejercicio") < (pd.Timestamp.now().year - 2),
    "Sin capitalización": _col("cap_mercado_eur_m").isna(),
}
_reglas = {k: x.fillna(False) for k, x in _reglas.items()}
d["avisos"] = ""
for _k, _x in _reglas.items():
    d["avisos"] = np.where(_x, d["avisos"] + np.where(d["avisos"] == "", "", "; ") + _k, d["avisos"])
d["n_avisos"] = sum(_x.astype(int) for _x in _reglas.values())
d["aviso"] = np.where(d["n_avisos"] > 0, "🔍", "")


def mis_tickers():
    """Tickers escritos en universo_extra.csv (para avisar de los que no tienen datos)."""
    try:
        e = pd.read_csv(os.path.join(RAIZ, "universo_extra.csv"), comment="#")
        e.columns = [c.strip().lower() for c in e.columns]
        return [str(t).strip() for t in e["ticker"].dropna()]
    except Exception:  # noqa: BLE001
        return []

m = d["region"].isin(regiones)
if paises:
    m &= d["pais"].isin(paises)
if sectores:
    m &= d["sector_es"].isin(sectores)
if clases:
    m &= d["clasificacion"].isin(clases)
if texto:
    t = texto.lower()
    m &= d["nombre"].str.lower().str.contains(t, na=False) | d["ticker"].str.lower().str.contains(t, na=False)
m &= d["cap_mercado_eur_m"].fillna(0) >= cap_min
m &= d["n_analistas"].fillna(0) >= analistas_min
m &= d["cobertura"].fillna(0) >= cob_min
if liq_min > 0:
    m &= d["liq_m_eur"].fillna(0) >= liq_min
if ocultar_antiguos and "datos_antiguos" in d:
    m &= ~d["datos_antiguos"].astype(bool)
if solo_mias:
    m &= d["mia"] == "⭐"
if tendencias:
    m &= d["tendencia"].isin(tendencias)
if sin_trampas:
    m &= d["trampa"] != "⚠️"
if sin_maquillaje:
    m &= d["maquillaje"] != "🚩"
if sin_avisos:
    m &= d["n_avisos"] == 0
if sin_gob:
    m &= ~(d["gob_riesgo"].fillna(0) >= 8)
v = d[m].sort_values("total", ascending=False, na_position="last").reset_index(drop=True)
v.insert(0, "#", v.index + 1)

_f1 = lambda x: "—" if pd.isna(x) else f"{x:.1f}"  # noqa: E731
_cambios = d[(d["mia"] == "⭐") & (d["clas_prev"] != "") & (d["clasificacion"] != d["clas_prev"])]
if len(_cambios):
    with st.expander(f"🔔 Cambios de clasificación en tus favoritas desde la actualización del "
                     f"{fechas_hn[-2]} ({len(_cambios)})", expanded=len(_cambios) <= 8):
        for _, _r in _cambios.sort_values("cambio").iterrows():
            st.write(f"**{_r['nombre']}** ({_r['ticker']}): {_r['clas_prev']} → **{_r['clasificacion']}**  ·  "
                     f"nota {_f1(_r['nota_prev'])} → {_f1(_r['total'])}")

tab1, tab_seg, tab_car, tab2, tab3, tab_cmp, tab_dat, tab_val, tab4 = st.tabs(
    ["🏆 Ranking", "⭐ Seguimiento", "💼 Cartera", "📈 Gráficos", "🔎 Ficha de empresa", "⚖️ Comparar",
     "🧪 Calidad de datos", "📐 Validación", "ℹ️ Cómo funciona"])

# ---------------------------------------------------------------- ranking
with tab1:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Empresas mostradas", len(v))
    c2.metric("Mejor nota", f"{v['total'].max():.1f}" if v["total"].notna().any() else "—")
    c3.metric("Nota media", f"{v['total'].mean():.1f}" if v["total"].notna().any() else "—")
    c4.metric("Sobresaliente + Calidad", int(v["clasificacion"].isin(["Sobresaliente", "Calidad"]).sum()))

    if solo_mias:
        pendientes = [t for t in mis_tickers() if t not in set(d["ticker"])]
        if not (d["mia"] == "⭐").any():
            st.info("Todavía no hay datos de tus empresas. Añádelas a `universo_extra.csv` y lanza la actualización "
                    "(Actions → Actualizar datos → Run workflow).")
        elif pendientes:
            st.warning("Sin datos todavía (añadidas hace poco o con el ticker incorrecto): "
                       + ", ".join(pendientes) + ". Mira `data/errores.txt` en GitHub.")

    cols = {
        "#": "#", "mia": "⭐", "puesto": "Puesto general", "ticker": "Ticker", "nombre": "Empresa", "pais": "País", "sector_es": "Sector",
        "total": "Nota", "cambio": "Cambio", "clasificacion": "Clasificación",
        "s_calidad": "Calidad", "s_crecimiento": "Crecim.", "s_solidez": "Solidez",
        "s_valoracion": "Valoración", "s_consenso": "Consenso", "formula_magica": "Fórm. mágica",
        "cap_mercado_eur_m": "Cap. (M€)", "per": "PER", "per_fwd": "PER esperado", "per_norm": "PER normalizado", "liq_m_eur": "Liquidez (M€/día)",
        "ev_ebitda": "EV/EBITDA", "roic": "ROIC %",
        "upside": "Potencial analistas %", "n_analistas": "Nº analistas",
        "inst_pct": "Instit. %", "gob_riesgo": "Gobierno (1-10)",
        "tendencia": "Tendencia", "trampa": "⚠️", "beneish": "M-score", "maquillaje": "🚩", "aviso": "🔍", "cobertura": "Datos %",
    }
    tabla = v[[c for c in cols if c in v]].rename(columns=cols)
    barra = lambda t: st.column_config.ProgressColumn(t, min_value=0, max_value=100, format="%.0f")  # noqa: E731
    evento = st.dataframe(
        tabla, hide_index=True, width="stretch", height=620, key="rank_sel",
        on_select="rerun", selection_mode="multi-row",
        column_config={
            "Puesto general": st.column_config.NumberColumn(format="%.0f"),
            "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.1f"),
            "Calidad": barra("Calidad"), "Crecim.": barra("Crecim."), "Solidez": barra("Solidez"),
            "Valoración": barra("Valoración"), "Consenso": barra("Consenso"), "Fórm. mágica": barra("Fórm. mágica"),
            "Cambio": st.column_config.NumberColumn(format="%+.1f", help="Variación de la nota desde la actualización anterior"),
            "Cap. (M€)": st.column_config.NumberColumn(format="%,.0f"),
            "PER": st.column_config.NumberColumn(format="%.1f"),
            "PER esperado": st.column_config.NumberColumn(format="%.1f", help="Precio / beneficio por acción previsto por los analistas (forward PER)"),
            "PER normalizado": st.column_config.NumberColumn(format="%.1f", help="Capitalización / beneficio neto medio de los últimos años (3 a 5): evita fiarse de un año pico"),
            "Liquidez (M€/día)": st.column_config.NumberColumn(format="%.1f", help="Volumen medio diario de 3 meses, en millones de euros"),
            "EV/EBITDA": st.column_config.NumberColumn(format="%.1f"),
            "ROIC %": st.column_config.NumberColumn(format="%.1f"),
            "Potencial analistas %": st.column_config.NumberColumn(format="%.1f"),
            "Nº analistas": st.column_config.NumberColumn(format="%.0f"),
            "Instit. %": st.column_config.NumberColumn(format="%.0f", help="% de las acciones en manos de fondos e instituciones (Yahoo)"),
            "Gobierno (1-10)": st.column_config.NumberColumn(format="%.0f", help="Riesgo de gobierno corporativo según ISS: 1 = menor riesgo, 10 = mayor riesgo. Muchas empresas europeas no lo tienen."),
            "Datos %": st.column_config.NumberColumn(format="%.0f"),
        })
    _filas = list(evento.selection.rows) if evento is not None else []
    _sel_t = [str(tabla["Ticker"].iloc[i]) for i in _filas if i < len(tabla)]
    b1, b2, b3 = st.columns([2, 2, 3])
    b1.button(f"⭐ Añadir {len(_sel_t)} a favoritas" if _sel_t else "⭐ Añadir a favoritas", disabled=not _sel_t,
              on_click=_tocar_favs, args=(_sel_t, True), width="stretch")
    b2.button("Quitar de favoritas", disabled=not _sel_t, on_click=_tocar_favs, args=(_sel_t, False), width="stretch")
    b3.caption("Marca la casilla de la izquierda de una o varias filas y pulsa el botón. "
               "Para ver una empresa a fondo, ve a la pestaña «Ficha de empresa».")
    st.caption("🔍 = algún dato tiene un valor extremo o dudoso (mira la pestaña «Calidad de datos»).")
    st.caption("Pincha en el título de cualquier columna para reordenar. Las barras de bloque van de 0 (peor "
               "del sector) a 100 (mejor del sector). Un hueco significa dato no disponible, no un cero. "
               "«Cambio» compara con la actualización anterior. ⚠️ = valoración muy atractiva pero precio en "
               "tendencia bajista (posible trampa de valor). «Fórm. mágica» premia empresas buenas y baratas a la vez.")
    st.download_button("⬇️ Descargar esta tabla (CSV)", v.to_csv(index=False).encode("utf-8"),
                       "ranking_filtrado.csv", "text/csv")

# ---------------------------------------------------------------- seguimiento de favoritas
with tab_seg:
    fav = d[d["mia"] == "⭐"].sort_values("total", ascending=False, na_position="last")
    if fav.empty:
        st.info("Todavía no tienes favoritas. Añádelas en la barra lateral, en **⭐ Favoritas → Empresas en "
                "seguimiento** (puedes escribir para buscar). La lista se guarda en el enlace de esta página.")
    else:
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("En seguimiento", len(fav))
        s2.metric("Nota media", _f1(fav["total"].mean()))
        con_cambio = fav.dropna(subset=["cambio"])
        if len(con_cambio):
            sube, baja = con_cambio.loc[con_cambio["cambio"].idxmax()], con_cambio.loc[con_cambio["cambio"].idxmin()]
            s3.metric("Mayor subida", str(sube["ticker"]), f"{sube['cambio']:+.1f}")
            s4.metric("Mayor bajada", str(baja["ticker"]), f"{baja['cambio']:+.1f}")
        else:
            s3.metric("Mayor subida", "—")
            s4.metric("Mayor bajada", "—")
            st.caption("Los cambios de nota aparecerán cuando haya al menos dos actualizaciones guardadas.")

        cols_seg = {
            "ticker": "Ticker", "nombre": "Empresa", "total": "Nota", "cambio": "Cambio",
            "clasificacion": "Clasificación", "puesto": "Puesto general", "tendencia": "Tendencia", "trampa": "⚠️",
            "precio": "Precio", "moneda": "Moneda", "upside": "Potencial analistas %", "rev_bpa": "Rev. BPA 90 d %",
            "mom_12m": "Rent. 12 meses %", "per": "PER", "per_fwd": "PER esperado", "cobertura": "Datos %",
            "mi_nota": "📝 Mi nota",
        }
        st.dataframe(
            fav[[c for c in cols_seg if c in fav]].rename(columns=cols_seg), hide_index=True, width="stretch",
            column_config={
                "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.1f"),
                "Cambio": st.column_config.NumberColumn(format="%+.1f"),
                "Puesto general": st.column_config.NumberColumn(format="%.0f"),
                "Precio": st.column_config.NumberColumn(format="%.2f"),
                "Potencial analistas %": st.column_config.NumberColumn(format="%.1f"),
                "Rev. BPA 90 d %": st.column_config.NumberColumn(format="%+.1f"),
                "Rent. 12 meses %": st.column_config.NumberColumn(format="%+.1f"),
                "PER": st.column_config.NumberColumn(format="%.1f"),
                "Datos %": st.column_config.NumberColumn(format="%.0f"),
            })

        if len(fechas_hn) >= 2:
            hf = hn[hn["ticker"].isin(fav["ticker"])].copy()
            for _b in BLOQUES:
                if "s_" + _b not in hf:
                    hf["s_" + _b] = np.nan
            hf["Nota"] = puntuacion_total(hf, pesos)
            figf = px.line(hf.sort_values("fecha"), x="fecha", y="Nota", color="nombre", markers=True,
                           title="Evolución de la nota de tus favoritas (con los pesos actuales)")
            figf.update_layout(height=420, yaxis_range=[0, 100], xaxis_title="", legend_title="")
            st.plotly_chart(figf, width="stretch")
            if len(con_cambio):
                figc = px.bar(con_cambio.sort_values("cambio"), x="cambio", y="nombre", orientation="h",
                              color="cambio", color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
                              title="Cambio de nota desde la actualización anterior",
                              labels={"cambio": "Cambio", "nombre": ""})
                figc.update_layout(height=max(260, 40 * len(con_cambio) + 120), coloraxis_showscale=False)
                st.plotly_chart(figc, width="stretch")
        else:
            st.caption("📈 La evolución de la nota de tus favoritas aparecerá cuando haya al menos dos "
                       "actualizaciones guardadas.")

        st.caption("Para ver una empresa con detalle usa la pestaña **🔎 Ficha de empresa**, y para ponerlas una al "
                   "lado de otra, **⚖️ Comparar** (se abre con tus favoritas preseleccionadas).")
        st.download_button("⬇️ Descargar mis favoritas (CSV)", fav.to_csv(index=False).encode("utf-8"),
                           "mis_favoritas.csv", "text/csv")

# ---------------------------------------------------------------- gráficos
with tab2:
    if v["total"].notna().sum() == 0:
        st.info("No hay empresas con nota para mostrar con estos filtros.")
    else:
        top = v.dropna(subset=["total"]).head(15).iloc[::-1]
        fig = px.bar(top, x="total", y="nombre", orientation="h", color="clasificacion",
                     title="Top 15 por nota total", labels={"total": "Nota", "nombre": ""})
        fig.update_layout(height=480, xaxis_range=[0, 100])
        st.plotly_chart(fig, width="stretch")

        esc = v.dropna(subset=["s_calidad", "s_valoracion", "total"]).copy()
        esc["cap_plot"] = esc["cap_mercado_eur_m"].fillna(esc["cap_mercado_eur_m"].median()).clip(lower=1)
        fig2 = px.scatter(esc, x="s_valoracion", y="s_calidad", size="cap_plot", color="total",
                          hover_name="nombre", hover_data=["ticker", "pais", "sector_es"],
                          color_continuous_scale="RdYlGn", range_color=[20, 80], size_max=35,
                          title="Calidad frente a valoración (arriba a la derecha: buena y barata)",
                          labels={"s_valoracion": "Valoración (más alto = más barata)",
                                  "s_calidad": "Calidad y rentabilidad", "total": "Nota"})
        fig2.add_hline(y=50, line_dash="dot", opacity=.4)
        fig2.add_vline(x=50, line_dash="dot", opacity=.4)
        fig2.update_layout(height=520)
        st.plotly_chart(fig2, width="stretch")

        g1, g2 = st.columns(2)
        porsec = v.groupby("sector_es")["total"].agg(["mean", "count"]).reset_index().sort_values("mean")
        g1.plotly_chart(px.bar(porsec, x="mean", y="sector_es", orientation="h", title="Nota media por sector",
                               labels={"mean": "Nota media", "sector_es": ""}), width="stretch")
        porpais = v.groupby("pais")["total"].agg(["mean", "count"]).reset_index()
        porpais = porpais[porpais["count"] >= 3].sort_values("mean")
        g2.plotly_chart(px.bar(porpais, x="mean", y="pais", orientation="h",
                               title="Nota media por país (mín. 3 empresas)",
                               labels={"mean": "Nota media", "pais": ""}), width="stretch")

# ---------------------------------------------------------------- cartera
def _cart_de_url():
    """Lee la cartera guardada en el enlace: TICKER|acciones|precio_compra;..."""
    filas = []
    try:
        for trozo in str(st.query_params.get("cart", "")).split(";"):
            p = trozo.split("|")
            if len(p) == 3 and p[0] in _tick_a_etiq:
                filas.append({"Empresa": _tick_a_etiq[p[0]], "Acciones": float(p[1]), "Precio de compra": float(p[2])})
    except Exception:  # noqa: BLE001
        pass
    return pd.DataFrame(filas, columns=["Empresa", "Acciones", "Precio de compra"])


with tab_car:
    st.subheader("💼 Mi cartera")
    st.caption("Escribe tus posiciones: elige la empresa, el número de acciones y el precio al que compraste "
               "(**en la moneda de cotización de la acción**). Se guardan en el enlace de esta página: "
               "añádelo a marcadores. Nada se envía a ningún sitio.")
    if "cart_base" not in st.session_state:
        st.session_state["cart_base"] = _cart_de_url()
    _ed = st.data_editor(
        st.session_state["cart_base"], num_rows="dynamic", hide_index=True, width="stretch", key="cart_ed",
        column_config={
            "Empresa": st.column_config.SelectboxColumn("Empresa", options=sorted(_etiq), required=True),
            "Acciones": st.column_config.NumberColumn("Acciones", min_value=0.0, format="%.2f"),
            "Precio de compra": st.column_config.NumberColumn("Precio de compra", min_value=0.0, format="%.2f"),
        })
    _ed = _ed.dropna(subset=["Empresa", "Acciones", "Precio de compra"]) if len(_ed) else _ed
    _ed = _ed[_ed["Empresa"].isin(_etiq_a_tick)] if len(_ed) else _ed
    _txt = ";".join(f"{_etiq_a_tick[r.Empresa]}|{r.Acciones:g}|{r._3:g}" for r in _ed.itertuples()) if len(_ed) else ""
    if _txt:
        if st.query_params.get("cart", None) != _txt:
            st.query_params["cart"] = _txt
    elif "cart" in st.query_params:
        del st.query_params["cart"]
    _sub = st.file_uploader("…o carga una cartera guardada (CSV)", type="csv", key="cart_csv")
    if _sub is not None and st.session_state.get("cart_csv_hecho") != _sub.file_id:
        try:
            _c = pd.read_csv(_sub)
            _c["Empresa"] = _c["Empresa"].map(lambda t: _tick_a_etiq.get(str(t).strip(), None))
            st.session_state["cart_base"] = _c.dropna(subset=["Empresa"])[["Empresa", "Acciones", "Precio de compra"]]
            st.session_state["cart_csv_hecho"] = _sub.file_id
            st.session_state.pop("cart_ed", None)
            st.rerun()
        except Exception:  # noqa: BLE001
            st.error("No he podido leer el CSV. Debe tener las columnas Empresa (ticker), Acciones y Precio de compra.")

    if _ed.empty:
        st.info("Tu cartera está vacía. Añade filas en la tabla de arriba (botón ➕ al pasar el ratón por el final de la tabla).")
    else:
        p = _ed.copy()
        p["ticker"] = p["Empresa"].map(_etiq_a_tick)
        p["_c"] = p["Acciones"] * p["Precio de compra"]
        p = p.groupby("ticker", as_index=False).agg(Acciones=("Acciones", "sum"), _c=("_c", "sum"))
        p["Precio de compra"] = np.where(p["Acciones"] > 0, p["_c"] / p["Acciones"].replace(0, np.nan), np.nan)
        p = p.drop(columns="_c")
        base = d.drop_duplicates("ticker").set_index("ticker")
        p = p.join(base[["nombre", "moneda", "precio", "precio_eur", "sector_es", "pais", "total", "clasificacion",
                         "cambio", "clas_prev", "tendencia", "trampa", "maquillaje", "beneish", "n_avisos", "avisos", "liq_m_eur"]], on="ticker")
        p["coste"] = p["Acciones"] * p["Precio de compra"]
        p["valor"] = p["Acciones"] * p["precio"]
        p["rentab"] = (p["precio"] / p["Precio de compra"] - 1) * 100
        p["valor_eur"] = p["Acciones"] * p["precio_eur"]
        _fx = p["precio_eur"] / p["precio"]
        p["ganancia_eur"] = p["valor_eur"] - p["coste"] * _fx
        _tot = p["valor_eur"].sum()
        p["peso"] = p["valor_eur"] / _tot * 100 if _tot > 0 else np.nan
        p["dias_vender"] = p["valor_eur"] / (0.2 * p["liq_m_eur"] * 1e6).replace(0, np.nan)
        _ok = p.dropna(subset=["valor_eur"])
        _sin_eur = p[p["valor_eur"].isna()]

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Valor de la cartera", f"{_tot:,.0f} €")
        _cost_eur = (_ok["coste"] * (_ok["precio_eur"] / _ok["precio"])).sum()
        k2.metric("Ganancia / pérdida (aprox.)", f"{_ok['ganancia_eur'].sum():+,.0f} €",
                  f"{(_tot / _cost_eur - 1) * 100:+.1f} %" if _cost_eur > 0 else None)
        _pn = _ok.dropna(subset=["total"])
        k3.metric("Nota media ponderada", f"{(_pn['total'] * _pn['peso']).sum() / _pn['peso'].sum():.1f}" if len(_pn) and _pn["peso"].sum() > 0 else "—")
        k4.metric("Posiciones", len(p))
        if len(_sin_eur):
            st.warning("Sin valor en euros todavía (se calculará tras la próxima actualización de datos): "
                       + ", ".join(_sin_eur["ticker"]) + ". Se muestran con su rentabilidad en moneda local.")
        st.caption("La ganancia en euros es aproximada: usa el tipo de cambio actual también para el coste, "
                   "así que no incluye el efecto divisa desde que compraste.")

        _aten = []
        for _, r_ in p.iterrows():
            if r_["clas_prev"] and r_["clasificacion"] != r_["clas_prev"]:
                _aten.append(f"🔔 **{r_['nombre']}** ({r_['ticker']}) ha pasado de {r_['clas_prev']} a **{r_['clasificacion']}**.")
            if r_["clasificacion"] in ("Débil", "Alto riesgo"):
                _aten.append(f"🔻 **{r_['nombre']}** ({r_['ticker']}) está clasificada como **{r_['clasificacion']}**.")
            if r_["trampa"] == "⚠️":
                _aten.append(f"⚠️ **{r_['nombre']}** ({r_['ticker']}): valoración atractiva pero precio en tendencia bajista (posible trampa de valor).")
            if r_["maquillaje"] == "🚩":
                _aten.append(f"🚩 **{r_['nombre']}** ({r_['ticker']}): M-score de Beneish {r_['beneish']:.2f}; conviene revisar sus cuentas.")
            if r_["n_avisos"] and r_["n_avisos"] > 0:
                _aten.append(f"🔍 **{r_['nombre']}** ({r_['ticker']}): revisa sus datos ({r_['avisos']}).")
            if pd.notna(r_["peso"]) and r_["peso"] > 25 and len(p) > 1:
                _aten.append(f"⚖️ **{r_['nombre']}** pesa un {r_['peso']:.0f} % de la cartera (concentración alta).")
        if _aten:
            with st.expander(f"Puntos a vigilar ({len(_aten)})", expanded=len(_aten) <= 6):
                for t_ in _aten:
                    st.write(t_)
        else:
            st.success("Nada que destacar en tu cartera con los datos actuales.")

        tab_p = p.sort_values("valor_eur", ascending=False, na_position="last")
        st.dataframe(
            tab_p[["ticker", "nombre", "sector_es", "Acciones", "Precio de compra", "precio", "moneda", "rentab",
                   "valor_eur", "peso", "dias_vender", "total", "clasificacion", "cambio", "tendencia"]].rename(columns={
                "ticker": "Ticker", "nombre": "Empresa", "sector_es": "Sector", "precio": "Precio actual",
                "moneda": "Moneda", "rentab": "Rentab. %", "valor_eur": "Valor (€)", "peso": "Peso %",
                "dias_vender": "Días para vender",
                "total": "Nota", "clasificacion": "Clasificación", "cambio": "Cambio", "tendencia": "Tendencia"}),
            hide_index=True, width="stretch",
            column_config={
                "Acciones": st.column_config.NumberColumn(format="%.2f"),
                "Precio de compra": st.column_config.NumberColumn(format="%.2f"),
                "Precio actual": st.column_config.NumberColumn(format="%.2f"),
                "Rentab. %": st.column_config.NumberColumn(format="%+.1f"),
                "Valor (€)": st.column_config.NumberColumn(format="%,.0f"),
                "Peso %": st.column_config.NumberColumn(format="%.1f"),
                "Días para vender": st.column_config.NumberColumn(format="%.1f", help="Días necesarios para vender la posición si solo se negocia el 20 % del volumen diario medio"),
                "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.1f"),
                "Cambio": st.column_config.NumberColumn(format="%+.1f"),
            })
        if len(_ok) > 1:
            g1, g2 = st.columns(2)
            _ps = _ok.groupby("sector_es")["valor_eur"].sum().sort_values()
            f1 = px.bar(_ps / _tot * 100, orientation="h", labels={"value": "% de la cartera", "sector_es": ""},
                        title="Reparto por sector")
            f1.update_layout(showlegend=False, height=330)
            g1.plotly_chart(f1, width="stretch")
            _pp = _ok.groupby("pais")["valor_eur"].sum().sort_values()
            f2 = px.bar(_pp / _tot * 100, orientation="h", labels={"value": "% de la cartera", "pais": ""},
                        title="Reparto por país")
            f2.update_layout(showlegend=False, height=330)
            g2.plotly_chart(f2, width="stretch")
        st.download_button("⬇️ Guardar mi cartera (CSV)",
                           _ed.assign(Empresa=_ed["Empresa"].map(_etiq_a_tick)).to_csv(index=False).encode("utf-8"),
                           "mi_cartera.csv", "text/csv")
        st.caption("Herramienta de seguimiento, no asesoramiento. Valores y notas se basan en datos gratuitos de Yahoo Finance.")

# ---------------------------------------------------------------- ficha
with tab3:
    if v.empty:
        st.info("No hay empresas con estos filtros.")
    else:
        etiquetas = (v["nombre"].astype(str) + " (" + v["ticker"].astype(str) + ")").tolist()
        elegida = st.selectbox("Empresa", etiquetas)
        r = v.iloc[etiquetas.index(elegida)]
        _es_fav = str(r["ticker"]) in _fav_t
        st.button("★ Quitar de favoritas" if _es_fav else "⭐ Añadir a favoritas", key=f"fav_ficha_{r['ticker']}",
                  on_click=_tocar_favs, args=([str(r["ticker"])], not _es_fav))
        st.subheader(f"{r['nombre']}  ·  {r['ticker']}")
        st.caption(f"{r['pais']} · {r['sector_es']} · {r.get('industria', '')} · ejercicio {int(r['ejercicio'])}"
                   + ("  ·  ⚠️ datos de una actualización anterior" if bool(r.get("datos_antiguos")) else ""))
        if r.get("n_avisos", 0) > 0:
            st.warning("🔍 **Revisa los datos de esta empresa:** " + str(r["avisos"]) +
                       ". Pueden ser reales o un error de la fuente; confírmalo antes de fiarte de la nota.")
        a, b, c, e = st.columns(4)
        a.metric("Nota", "—" if pd.isna(r["total"]) else f"{r['total']:.1f}", r["clasificacion"], delta_color="off")
        b.metric("Capitalización", "—" if pd.isna(r["cap_mercado_eur_m"]) else f"{r['cap_mercado_eur_m']:,.0f} M€")
        c.metric("Precio", f"{r['precio']:,.2f} {r['moneda']}")
        e.metric("Potencial al precio objetivo",
                 "—" if pd.isna(r["upside"]) else f"{r['upside']:+.1f} %",
                 None if pd.isna(r["n_analistas"]) else f"{int(r['n_analistas'])} analistas", delta_color="off")

        a2, b2, c2_, e2 = st.columns(4)
        a2.metric("Fórmula mágica (0-100)", _f1(r.get("formula_magica")))
        b2.metric("Rentabilidad 12 meses", "—" if pd.isna(r.get("mom_12m")) else f"{r['mom_12m']:+.1f} %")
        c2_.metric("Distancia a media 200 sesiones", "—" if pd.isna(r.get("dist_sma200")) else f"{r['dist_sma200']:+.1f} %")
        e2.metric("Tendencia", r.get("tendencia") or "—",
                  "⚠️ posible trampa de valor" if r.get("trampa") == "⚠️" else None, delta_color="off")

        izq, der = st.columns([1, 1])
        bl = pd.DataFrame({"Bloque": [NOMBRES_BLOQUE[b] for b in BLOQUES],
                           "Nota": [r.get("s_" + b, np.nan) for b in BLOQUES]})
        fig = px.bar(bl, x="Nota", y="Bloque", orientation="h", range_x=[0, 100], title="Nota por bloque (vs. su sector)")
        fig.update_layout(height=330, yaxis={"autorange": "reversed"})
        izq.plotly_chart(fig, width="stretch")

        h = hist[hist["ticker"] == r["ticker"]].sort_values("anio")
        if len(h):
            series = [c for c in ("ingresos", "beneficio_neto", "fcf") if c in h]
            nombres = {"ingresos": "Ingresos", "beneficio_neto": "Beneficio neto", "fcf": "Flujo de caja libre"}
            largo = h.melt(id_vars="anio", value_vars=series).replace(nombres)
            fig = px.bar(largo, x="anio", y="value", color="variable", barmode="group",
                         title="Evolución (millones de €)", labels={"value": "M€", "anio": "", "variable": ""})
            fig.update_layout(height=330, xaxis={"type": "category"})
            der.plotly_chart(fig, width="stretch")

        def fmt(x, suf=""):
            return "—" if pd.isna(x) else f"{x:,.1f}{suf}"

        _es_fin = str(r.get("sector", "")) == SECTOR_FINANCIERO

        def rf(campo):
            """Referencia del perfil activo para un ratio, con ✅/❌ según la empresa la cumpla."""
            ref = REFERENCIAS[_perfil_ref].get(campo)
            if ref is None:
                return ""
            if _es_fin and campo in SOLO_NO_FINANCIERAS:
                return "n/a (financiera)"
            txt = f"{'≥' if ref[0] == '>=' else '≤'} {ref[1]:g}"
            x = r.get(campo)
            if x is None or pd.isna(x):
                return txt
            return txt + (" ✅" if (x >= ref[1] if ref[0] == ">=" else x <= ref[1]) else " ❌")

        st.caption(f"Columna **Referencia**: valores orientativos para el perfil **{_perfil_ref}** "
                   f"(cámbialo con los botones de la barra lateral). ✅ cumple · ❌ no cumple. "
                   "No es una recomendación: sirve para situar cada ratio.")

        k1, k2, k3 = st.columns(3)
        k1.markdown("**Calidad y crecimiento**")
        k1.table(pd.DataFrame({"Ratio": ["ROIC", "ROE", "Margen EBITDA", "Margen neto", "Crec. ingresos (anual)",
                                         "Crec. BPA (anual)", "Crec. FCF (anual)", "Conversión de caja (FCF/BN)",
                                         "Accruals (% activos)", "Años con FCF positivo",
                                         "Variabilidad del margen operativo (p.p.)"],
                               "Valor": [fmt(r["roic"], " %"), fmt(r["roe"], " %"), fmt(r["margen_ebitda"], " %"),
                                         fmt(r["margen_neto"], " %"), fmt(r["crec_ingresos"], " %"),
                                         fmt(r["crec_bpa"], " %"), fmt(r["crec_fcf"], " %"),
                                         fmt(r.get("conv_caja"), " %"), fmt(r.get("accruals"), " %"),
                                         fmt(r.get("fcf_positivo"), " %"), fmt(r.get("vol_margen"))],
                               "Referencia": [rf("roic"), rf("roe"), "", rf("margen_neto"), rf("crec_ingresos"),
                                              "", "", rf("conv_caja"), "", "", ""]}).set_index("Ratio"))
        k2.markdown("**Solidez y valoración**")
        k2.table(pd.DataFrame({"Ratio": ["Deuda neta / EBITDA", "Cobertura de intereses", "Piotroski (0-9)", "Altman Z",
                                         "Dilución anual de acciones", "PER", "PER esperado", "PER normalizado (3-5 años)", "EV/EBITDA", "Rentab. FCF",
                                         "Margen seguridad DCF", "Rentab. accionista (div.+recompras)",
                                         "Earnings yield (EBIT/EV)"],
                               "Valor": [fmt(r["deuda_neta_ebitda"]), fmt(r["cobertura_intereses"]),
                                         fmt(r["piotroski"]), fmt(r["altman_z"]), fmt(r.get("dilucion"), " %"),
                                         fmt(r["per"]), fmt(r.get("per_fwd")), fmt(r.get("per_norm")), fmt(r["ev_ebitda"]), fmt(r["fcf_yield"], " %"),
                                         fmt(r["margen_dcf"], " %"), fmt(r.get("rent_accionista"), " %"),
                                         fmt(r.get("earnings_yield"), " %")],
                               "Referencia": [rf("deuda_neta_ebitda"), rf("cobertura_intereses"), rf("piotroski"),
                                              rf("altman_z"), rf("dilucion"), rf("per"), rf("per_fwd"), "", rf("ev_ebitda"),
                                              rf("fcf_yield"), rf("margen_dcf"), rf("rent_accionista"), ""]}).set_index("Ratio"))
        k3.markdown("**Consenso de analistas**")
        k3.table(pd.DataFrame({"Dato": ["Recomendación media (1 comprar - 5 vender)", "Precio objetivo medio",
                                        "Potencial", "Revisión de BPA estimado (90 días)",
                                        "Balance de revisiones al alza (30 días)", "Nº de analistas",
                                        "Cobertura de datos"],
                               "Valor": [fmt(r["rec_media"]), fmt(r["precio_objetivo"]), fmt(r["upside"], " %"),
                                         fmt(r.get("rev_bpa"), " %"), fmt(r.get("rev_analistas"), " %"),
                                         fmt(r["n_analistas"]).replace(".0", ""), fmt(r["cobertura"], " %")]}).set_index("Dato"))

        _liq = r.get("liq_m_eur")
        if pd.notna(_liq):
            st.caption(f"💧 Liquidez: se negocian de media **{_liq:,.1f} M€ al día** (3 meses). "
                       f"Con el 20 % del volumen diario, una posición de 100.000 € se mueve en "
                       f"{100000 / (0.2 * _liq * 1e6):.1f} días." if _liq > 0 else "💧 Liquidez: sin volumen medio disponible.")
        if pd.notna(r.get("per_norm")) and pd.notna(r.get("per")) and r["per"] > 0 and r["per_norm"] > 1.5 * r["per"]:
            st.caption("📉 El PER normalizado es mucho más alto que el actual: los beneficios de este año parecen superiores a los "
                       "de años anteriores (posible año pico, típico de cíclicas).")

        _m = r.get("beneish")
        if _es_fin:
            st.caption("🧾 M-score de Beneish: no se aplica a bancos ni aseguradoras.")
        elif pd.isna(_m):
            st.caption("🧾 M-score de Beneish: sin datos suficientes.")
        else:
            _det = f"**{_m:.2f}** (calculado con {int(r['beneish_n'])} de 8 variables)"
            _filas = desglose(r)

            def _tabla_beneish():
                st.caption(f"Una empresa sin cambios daría {BASE_BENEISH:.2f}; la bandera salta por encima de {UMBRAL_BENEISH}. "
                           "En «Valor», 1 = igual que el año anterior (en el beneficio no cobrado en caja, lo neutro es 0).")
                st.table(pd.DataFrame({
                    "Qué mide": [f["nombre"] for f in _filas],
                    "Valor": ["sin dato" if pd.isna(f["valor"]) else f"{f['valor']:.2f}" + (" (recortado)" if f["recortado"] else "")
                              for f in _filas],
                    "Cuánto sube la puntuación": ["0 (se toma como normal)" if pd.isna(f["valor"]) else f"{f['aporta']:+.2f}"
                                                  for f in _filas],
                }).set_index("Qué mide"))

            if _m > UMBRAL_BENEISH:
                st.warning(f"🚩 M-score de Beneish {_det}, por encima de {UMBRAL_BENEISH}: las cuentas tienen rasgos de posible "
                           "maquillaje. No es una prueba.")
                if _filas:
                    _c = _filas[0]
                    st.markdown(f"La causa principal es **{_c['nombre'].lower()}** ({_c['aporta']:+.2f}). "
                                f"Revisa {_c['revisar']}.")
                    _tabla_beneish()
                else:
                    st.caption("El detalle por variables aparecerá tras la próxima actualización de datos.")
            else:
                st.caption(f"🧾 M-score de Beneish {_det}: por debajo de {UMBRAL_BENEISH}, sin señales de maquillaje.")
                if _filas:
                    with st.expander("Ver el detalle del M-score"):
                        _tabla_beneish()

        # propiedad y gobierno corporativo
        st.markdown("**Propiedad y gobierno corporativo** (el riesgo de gobierno general entra en la nota de solidez con peso pequeño; el resto es informativo)")
        o1, o2, o3, o4 = st.columns(4)
        o1.metric("Instituciones", "—" if pd.isna(r.get("inst_pct")) else f"{r['inst_pct']:.0f} %",
                  help="% de las acciones en manos de fondos e instituciones")
        o2.metric("Directivos y consejeros", "—" if pd.isna(r.get("insiders_pct")) else f"{r['insiders_pct']:.1f} %",
                  help="% en manos de quienes dirigen la empresa: alinea intereses, pero un % muy alto concentra el control")
        _g = r.get("gob_riesgo")
        o3.metric("Riesgo de gobierno (ISS 1-10)", "—" if pd.isna(_g) else f"{_g:.0f}",
                  None if pd.isna(_g) else ("bajo" if _g <= 3 else "medio" if _g <= 7 else "alto"), delta_color="off",
                  help="1 = menor riesgo, 10 = mayor riesgo")
        o4.metric("Detalle (junta · retrib. · auditoría · derechos)",
                  " · ".join("—" if pd.isna(r.get(c)) else f"{r[c]:.0f}" for c in
                             ("gob_junta", "gob_retribucion", "gob_auditoria", "gob_derechos")))
        if pd.isna(_g) and pd.isna(r.get("inst_pct")):
            st.caption("Yahoo no ofrece estos datos para esta empresa (son más escasos en empresas europeas).")

        # nota personal
        _tk = str(r["ticker"])
        _tx = st.text_area("📝 Mi nota sobre esta empresa (por qué la sigues, a qué precio entrarías…)",
                           value=st.session_state["notas"].get(_tk, ""), key=f"nota_txt_{_tk}", max_chars=300)
        if _tx.strip() != st.session_state["notas"].get(_tk, ""):
            if _tx.strip():
                st.session_state["notas"][_tk] = _tx.strip()
            else:
                st.session_state["notas"].pop(_tk, None)
            if st.session_state["notas"]:
                st.query_params["notas"] = json.dumps(st.session_state["notas"], ensure_ascii=False, separators=(",", ":"))
            elif "notas" in st.query_params:
                del st.query_params["notas"]
        if st.session_state["notas"]:
            _L = len(json.dumps(st.session_state["notas"], ensure_ascii=False))
            st.caption(f"Tus notas se guardan en el enlace de la página (añádelo a marcadores). Llevas {len(st.session_state['notas'])} "
                       f"notas, {_L} caracteres" + ("; con tantas, el enlace puede quedarse largo." if _L > 3000 else "."))

        # evolución de la nota de esta empresa (con los pesos actuales)
        hh = hn[hn["ticker"] == r["ticker"]].copy() if len(hn) else pd.DataFrame()
        if len(hh) >= 2:
            for _b in BLOQUES:
                if "s_" + _b not in hh:
                    hh["s_" + _b] = np.nan
            hh["Nota"] = puntuacion_total(hh, pesos)
            fig = px.line(hh.sort_values("fecha"), x="fecha", y="Nota", markers=True,
                          title="Evolución de la nota (con los pesos actuales)")
            fig.update_layout(height=320, yaxis_range=[0, 100], xaxis_title="")
            st.plotly_chart(fig, width="stretch")
        else:
            st.caption("📈 La evolución de la nota aparecerá cuando haya al menos dos actualizaciones guardadas.")

        # escenarios de valoración
        st.markdown("#### 🎯 Escenarios de valoración")
        _f0, _dn0, _gb0, _aprox = escen.base_desde_fila(r, CFG["dcf"])
        _precio0 = float(r["precio"]) if pd.notna(r["precio"]) else float("nan")
        if _es_fin:
            st.caption("En bancos y aseguradoras el flujo de caja libre no es una base válida; para ellos usa el PER, "
                       "el precio sobre valor contable y la rentabilidad sobre capital.")
        elif pd.isna(_f0) or _f0 <= 0 or pd.isna(_precio0):
            st.caption("Esta empresa no genera flujo de caja libre positivo (o faltan datos): el modelo de escenarios no es aplicable.")
        else:
            st.caption("Tres casos del mismo modelo de flujos descontados que usa el ranking: el crecimiento baja de forma lineal "
                       "desde el valor que pongas hasta el crecimiento terminal en 5 años. Cambia los números y mira el resultado. "
                       "Valores por acción, en la moneda de cotización.")
            if _aprox:
                st.caption("ℹ️ Con los datos actuales la base es aproximada (parte de la rentabilidad FCF); tras la próxima actualización "
                           "completa será exacta.")
            _def = escen.escenarios_por_defecto(_gb0, CFG["dcf"]["tasa_descuento"] * 100, CFG["dcf"]["crecimiento_terminal"] * 100)
            _cols = st.columns(3)
            _par, _val = {}, {}
            for _c, (_n, _d) in zip(_cols, _def.items()):
                _c.markdown(f"**{_n}**")
                _k = f"esc_{r['ticker']}_{_n}"
                _par[_n] = (_c.number_input("Crecimiento anual (%)", -30.0, 60.0, float(_d["g"]), 0.5, key=_k + "_g"),
                            _c.number_input("Tasa de descuento (%)", 3.0, 25.0, float(_d["r"]), 0.5, key=_k + "_r"),
                            _c.number_input("Crecimiento terminal (%)", 0.0, 6.0, float(_d["gt"]), 0.5, key=_k + "_gt"))
                _val[_n] = escen.valor_por_accion(_f0, _dn0, *_par[_n], CFG["dcf"]["anios"])
            _pr = st.columns(3)
            _prob = {n: _pr[i].number_input(f"Probabilidad {n.lower()} (%)", 0, 100, p, 5, key=f"esc_{r['ticker']}_{n}_p")
                     for i, (n, p) in enumerate({"Pesimista": 25, "Base": 50, "Optimista": 25}.items())}
            _tab = pd.DataFrame({
                "Escenario": list(_val), "Valor por acción": list(_val.values()),
                "Potencial vs precio %": [(v / _precio0 - 1) * 100 if pd.notna(v) else float("nan") for v in _val.values()]})
            _ve = escen.ponderado(list(_val.values()), list(_prob.values()))
            m1, m2, m3 = st.columns(3)
            m1.metric("Precio actual", f"{_precio0:,.2f}")
            m2.metric("Valor esperado (ponderado)", "—" if pd.isna(_ve) else f"{_ve:,.2f}",
                      None if pd.isna(_ve) else f"{(_ve / _precio0 - 1) * 100:+.0f} % vs precio", delta_color="normal")
            _pes = _val["Pesimista"]
            m3.metric("Margen de seguridad (caso pesimista)", "—" if pd.isna(_pes) else f"{(_pes / _precio0 - 1) * 100:+.0f} %",
                      help="Positivo = el precio actual ya está por debajo del valor del caso pesimista")
            _tab_v = _tab.dropna(subset=["Valor por acción"])
            if len(_tab_v):
                figs = px.bar(_tab_v, x="Escenario", y="Valor por acción", text=_tab_v["Valor por acción"].map(lambda v: f"{v:,.1f}"))
                figs.add_hline(y=_precio0, line_dash="dash", annotation_text=f"Precio actual {_precio0:,.2f}")
                figs.update_layout(height=300, showlegend=False)
                st.plotly_chart(figs, width="stretch")
            st.dataframe(_tab, hide_index=True, width="stretch",
                         column_config={"Valor por acción": st.column_config.NumberColumn(format="%.2f"),
                                        "Potencial vs precio %": st.column_config.NumberColumn(format="%+.0f")})
            _gi, _msg = escen.crecimiento_implicito(_precio0, _f0, _dn0, CFG["dcf"]["tasa_descuento"] * 100,
                                                  CFG["dcf"]["crecimiento_terminal"] * 100, CFG["dcf"]["anios"])
            if pd.notna(_gi):
                _hist = r.get("crec_ingresos")
                st.info(f"**DCF inverso:** al precio actual el mercado está descontando un crecimiento de unos **{_gi:.1f} % anual** "
                        f"durante 5 años (con descuento del {CFG['dcf']['tasa_descuento'] * 100:.0f} %)."
                        + (f" {_msg}." if _msg else "")
                        + (f" La empresa ha crecido sus ingresos un {_hist:.1f} % anual en el periodo analizado." if pd.notna(_hist) else ""))
            st.caption("Son modelos con supuestos tuyos, muy sensibles a la tasa de descuento y al crecimiento terminal. "
                       "Sirven para ver qué hay que creer para que la inversión salga bien, no para predecir el precio.")

        # empresas parecidas: mismo sector, perfil de bloques y tamaño similares
        _sc = ["s_" + b for b in BLOQUES]
        _pool = d[(d["sector_es"] == r["sector_es"]) & (d["ticker"] != r["ticker"]) & d["total"].notna()].copy()
        if len(_pool) and pd.notna(r["total"]):
            _dif = (_pool[_sc].astype(float) - r[_sc].astype(float).values).abs().mean(axis=1, skipna=True).fillna(50.0)
            _cap = np.log10(_pool["cap_mercado_eur_m"].astype(float) / float(r["cap_mercado_eur_m"])).abs().fillna(2.0) \
                if pd.notna(r["cap_mercado_eur_m"]) and r["cap_mercado_eur_m"] > 0 else 0.0
            _pool["_dist"] = _dif + 10 * _cap
            _sim = _pool.nsmallest(5, "_dist")
            st.markdown("#### 🧬 Empresas parecidas")
            st.caption("Mismo sector, perfil de calidad/crecimiento/solidez/valoración/consenso y tamaño similares. "
                       "Sirven para comparar con alternativas.")
            st.dataframe(
                _sim[["mia", "ticker", "nombre", "pais", "total", "clasificacion", "s_valoracion", "cap_mercado_eur_m"]].rename(columns={
                    "mia": "⭐", "ticker": "Ticker", "nombre": "Empresa", "pais": "País", "total": "Nota",
                    "clasificacion": "Clasificación", "s_valoracion": "Valoración", "cap_mercado_eur_m": "Cap. (M€)"}),
                hide_index=True, width="stretch",
                column_config={"Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.1f"),
                               "Valoración": st.column_config.NumberColumn(format="%.0f"),
                               "Cap. (M€)": st.column_config.NumberColumn(format="%,.0f")})

# ---------------------------------------------------------------- comparar
# (fila, columna, mejor = "alto"/"bajo"/None, unidad)
FILAS_CMP = [
    ("Nota total", "total", "alto", ""), ("Calidad y rentabilidad", "s_calidad", "alto", ""),
    ("Crecimiento", "s_crecimiento", "alto", ""), ("Solidez financiera", "s_solidez", "alto", ""),
    ("Valoración", "s_valoracion", "alto", ""), ("Consenso de analistas", "s_consenso", "alto", ""),
    ("ROIC (%)", "roic", "alto", ""), ("ROE (%)", "roe", "alto", ""),
    ("Margen EBITDA (%)", "margen_ebitda", "alto", ""), ("Margen neto (%)", "margen_neto", "alto", ""),
    ("Crec. ingresos anual (%)", "crec_ingresos", "alto", ""), ("Crec. BPA anual (%)", "crec_bpa", "alto", ""),
    ("Crec. FCF anual (%)", "crec_fcf", "alto", ""),
    ("Conversión de caja FCF/BN (%)", "conv_caja", "alto", ""), ("Accruals (% activos)", "accruals", "bajo", ""),
    ("M-score de Beneish", "beneish", "bajo", ""),
    ("Deuda neta / EBITDA", "deuda_neta_ebitda", "bajo", ""), ("Cobertura de intereses", "cobertura_intereses", "alto", ""),
    ("Piotroski (0-9)", "piotroski", "alto", ""), ("Altman Z", "altman_z", "alto", ""),
    ("Dilución anual de acciones (%)", "dilucion", "bajo", ""),
    ("PER", "per", "bajo", ""), ("PER esperado (forward)", "per_fwd", "bajo", ""), ("PER normalizado (3-5 años)", "per_norm", "bajo", ""),
    ("Liquidez (M€/día)", "liq_m_eur", None, ""), ("EV/EBITDA", "ev_ebitda", "bajo", ""),
    ("Rentab. accionista (%)", "rent_accionista", "alto", ""), ("Rentab. FCF (%)", "fcf_yield", "alto", ""), ("Margen seguridad DCF (%)", "margen_dcf", "alto", ""),
    ("Potencial al objetivo (%)", "upside", "alto", ""), ("Revisión BPA 90 días (%)", "rev_bpa", "alto", ""),
    ("Balance de revisiones 30 días", "rev_analistas", "alto", ""), ("Recomendación (1 comprar - 5 vender)", "rec_media", "bajo", ""),
    ("Años con FCF positivo (%)", "fcf_positivo", "alto", ""),
    ("Variabilidad margen operativo (p.p.)", "vol_margen", "bajo", ""),
    ("Earnings yield (%)", "earnings_yield", "alto", ""), ("Fórmula mágica (0-100)", "formula_magica", "alto", ""),
    ("Rentabilidad 12 meses (%)", "mom_12m", None, ""), ("Distancia a media 200 sesiones (%)", "dist_sma200", None, ""),
    ("Nº de analistas", "n_analistas", None, ""), ("Capitalización (M€)", "cap_mercado_eur_m", None, ""),
    ("Riesgo de gobierno ISS (1-10)", "gob_riesgo", "bajo", ""),
    ("Instituciones (%)", "inst_pct", None, ""), ("Directivos y consejeros (%)", "insiders_pct", None, ""),
    ("Datos disponibles (%)", "cobertura", None, ""),
]

with tab_cmp:
    st.caption("Compara hasta 6 empresas lado a lado. En verde, la mejor de cada fila. Aquí se pueden elegir "
               "todas las empresas, aunque estén fuera de los filtros de la barra lateral.")
    todas = d.sort_values("total", ascending=False, na_position="last")
    etq = (todas["nombre"].astype(str) + " (" + todas["ticker"].astype(str) + ")").tolist()
    mapa = dict(zip(etq, todas.index))
    mias = todas[todas["mia"] == "⭐"]
    inicial = ((mias if len(mias) >= 2 else todas).head(3))
    inicial = (inicial["nombre"].astype(str) + " (" + inicial["ticker"].astype(str) + ")").tolist()
    elegidas = st.multiselect("Empresas a comparar", etq, default=inicial, max_selections=6)
    if len(elegidas) < 2:
        st.info("Elige al menos dos empresas.")
    else:
        sel = todas.loc[[mapa[e] for e in elegidas]]
        nombres = sel["nombre"].astype(str).tolist()
        if len(set(nombres)) < len(nombres):
            nombres = sel["ticker"].astype(str).tolist()
        datos = pd.DataFrame({n: [r.get(col, np.nan) for _, col, _, _ in FILAS_CMP]
                              for n, (_, r) in zip(nombres, sel.iterrows())},
                             index=[f[0] for f in FILAS_CMP]).astype(float)
        sentido = {f[0]: f[2] for f in FILAS_CMP}

        def resalta(fila):
            s = sentido[fila.name]
            if s is None or fila.notna().sum() < 2:
                return [""] * len(fila)
            mejor = fila.max() if s == "alto" else fila.min()
            return ["background-color: #c8e6c9; color: #1b5e20; font-weight: 600" if x == mejor else ""
                    for x in fila]

        cab = pd.DataFrame({n: [f"{r['pais']} · {r['sector_es']}", r["clasificacion"]]
                            for n, (_, r) in zip(nombres, sel.iterrows())}, index=["País · sector", "Clasificación"])
        st.dataframe(cab, width="stretch")
        st.dataframe(datos.style.apply(resalta, axis=1).format(lambda x: "—" if pd.isna(x) else f"{x:,.1f}"),
                     width="stretch", height=min(60 + 35 * len(datos), 950))
        st.caption("Para «Deuda neta / EBITDA», PER, EV/EBITDA y recomendación gana el valor más bajo; en el resto, "
                   "el más alto. Un guion (—) significa dato no disponible o no aplicable (por ejemplo, ratios "
                   "industriales en bancos).")

        g1, g2 = st.columns(2)
        radar = go.Figure()
        ejes = [NOMBRES_BLOQUE[b] for b in BLOQUES]
        for n, (_, r) in zip(nombres, sel.iterrows()):
            vals = [0 if pd.isna(r.get("s_" + b)) else float(r.get("s_" + b)) for b in BLOQUES]
            radar.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=ejes + ejes[:1], name=n, fill="toself", opacity=.45))
        radar.update_layout(polar={"radialaxis": {"range": [0, 100]}}, title="Perfil por bloques (0-100)", height=430)
        g1.plotly_chart(radar, width="stretch")
        g1.caption("Un bloque sin datos se dibuja en 0.")

        hs = []
        for t, n in zip(sel["ticker"], nombres):
            h = hist[hist["ticker"] == t].sort_values("anio")
            if len(h) and "ingresos" in h and h["ingresos"].iloc[0] > 0:
                hs.append(pd.DataFrame({"Año": h["anio"].astype(str), "Ingresos (base 100)": h["ingresos"] / h["ingresos"].iloc[0] * 100,
                                        "Empresa": n}))
        if hs:
            fig = px.line(pd.concat(hs), x="Año", y="Ingresos (base 100)", color="Empresa", markers=True,
                          title="Evolución de ingresos (primer año = 100)")
            fig.update_layout(height=430)
            g2.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- calidad de datos
with tab_dat:
    st.subheader("Calidad de los datos")
    st.caption("Yahoo Finance es gratuito pero no perfecto. Aquí se señalan empresas con valores extremos o "
               "incompletos. Son **señales para revisar a mano**, no errores confirmados.")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Empresas con avisos", f"{int((d['n_avisos'] > 0).sum())} de {len(d)}")
    k2.metric("Cobertura media de datos", f"{d['cobertura'].mean():.0f} %")
    k3.metric("Con datos antiguos", int(_reglas["Datos de actualización anterior"].sum()))
    k4.metric("Sin nota", int(d["total"].isna().sum()))
    _cnt = pd.Series({k: int(x.sum()) for k, x in _reglas.items()}).sort_values()
    _cnt = _cnt[_cnt > 0]
    if len(_cnt):
        fig = px.bar(_cnt, orientation="h", labels={"value": "Empresas", "index": ""}, title="Avisos por tipo")
        fig.update_layout(height=max(250, 32 * len(_cnt) + 90), showlegend=False)
        st.plotly_chart(fig, width="stretch")
    alcance = st.selectbox("Mostrar", ["Todas con avisos", "Solo con nota ≥ 70", "Solo mis favoritas"])
    t = d[d["n_avisos"] > 0]
    if alcance == "Solo con nota ≥ 70":
        t = t[t["total"] >= 70]
    elif alcance == "Solo mis favoritas":
        t = t[t["mia"] == "⭐"]
    t = t.sort_values(["n_avisos", "total"], ascending=False)
    if t.empty:
        st.success("No hay empresas con avisos en esta selección.")
    else:
        st.dataframe(t[["mia", "ticker", "nombre", "total", "cobertura", "n_avisos", "avisos"]].rename(columns={
            "mia": "⭐", "ticker": "Ticker", "nombre": "Empresa", "total": "Nota", "cobertura": "Datos %",
            "n_avisos": "Nº avisos", "avisos": "Avisos"}),
            hide_index=True, width="stretch", height=480,
            column_config={"Nota": st.column_config.NumberColumn(format="%.1f"),
                           "Datos %": st.column_config.NumberColumn(format="%.0f")})

# ---------------------------------------------------------------- validación de la nota
with tab_val:
    st.subheader("📐 ¿Funciona la nota?")
    st.caption("Cada actualización guarda la nota y el precio de cada empresa. Aquí se mide si las empresas con **nota alta** "
               "rindieron más que las de nota baja en el periodo siguiente. Es la única forma honesta de saber si la puntuación "
               "sirve: hay que dejar pasar semanas.")
    _per, _blo, _res = evaluar_validacion(hn)
    if _res["periodos"] == 0:
        st.info("Todavía no hay datos suficientes. Hacen falta **al menos dos actualizaciones con precios guardados** "
                "(los precios se guardan desde esta versión; cada lunes se añade una). Vuelve en un par de semanas.")
    else:
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Periodos medidos", _res["periodos"])
        v2.metric("Correlación nota-rentabilidad (IC)", f"{_res['ic']:+.3f}",
                  help="Entre -1 y +1. Por encima de 0 = las notas altas tienden a rendir más. Valores de +0,02 a +0,05 ya serían útiles; en pocas semanas es solo ruido.")
        v3.metric("Mejor 20 % menos peor 20 % (media)", f"{_res['q1_q5']:+.2f} %")
        v4.metric("Periodos en que ganó el mejor 20 %", f"{_res['aciertos']:.0f} %")
        if _res["periodos"] < 12:
            st.warning(f"Con solo {_res['periodos']} periodos, estos números **no son concluyentes**. "
                       "Hacen falta unos 3 meses (12 semanas) como mínimo, y años para sacar conclusiones fiables.")
        _g = _per.melt(id_vars=["hasta"], value_vars=[c for c in _per if c.startswith("Q") and c != "Q1-Q5"],
                       var_name="Grupo", value_name="Rentabilidad %")
        _gm = _g.groupby("Grupo")["Rentabilidad %"].mean().reset_index()
        figv = px.bar(_gm, x="Grupo", y="Rentabilidad %", title="Rentabilidad media por grupo de nota (Q1 = notas más altas)")
        figv.update_layout(height=320, showlegend=False)
        st.plotly_chart(figv, width="stretch")
        if len(_blo):
            st.markdown("**Correlación media de cada bloque con la rentabilidad posterior**")
            st.dataframe(_blo.rename(index={"s_calidad": "Calidad", "s_crecimiento": "Crecimiento", "s_solidez": "Solidez",
                                            "s_valoracion": "Valoración", "s_consenso": "Consenso"}).round(3), width="stretch")
        st.markdown("**Detalle por periodo**")
        st.dataframe(_per.rename(columns={"desde": "Desde", "hasta": "Hasta", "empresas": "Empresas"}), hide_index=True, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="%.2f") for c in _per if c.startswith("Q") or c == "IC"})
        st.caption("Rentabilidad = variación del precio en moneda local, sin dividendos ni efecto divisa. Se descartan movimientos de más "
                   "de ±60 % (splits o errores). Usa la nota con los pesos de la configuración (perfil Equilibrado).")

# ---------------------------------------------------------------- explicación
with tab4:
    st.markdown(f"""
### Cómo se calcula la nota (0-100)
Cada ratio se convierte en un **percentil dentro de su sector** (0 = el peor del sector, 100 = el mejor; si el
sector tiene menos de {CFG['min_grupo_sector']} empresas se compara con todo el universo). Los ratios se agrupan en cinco bloques
y la nota total es la media ponderada con los pesos de la barra lateral.

| Bloque | Ratios |
|---|---|
| Calidad y rentabilidad | ROIC, ROE, margen EBITDA, margen neto, **conversión de caja** (flujo de caja libre / beneficio neto, 3 años) y **accruals** (beneficio no respaldado por caja; cuanto menor, mejor) |
| Crecimiento | Crecimiento anual compuesto de ingresos, beneficio por acción y flujo de caja libre (hasta 5 años) |
| Solidez financiera | Deuda neta/EBITDA, cobertura de intereses, Piotroski F-score, Altman Z, **riesgo de gobierno corporativo** (ISS, 1-10; no se aplica a bancos y aseguradoras), **dilución anual de acciones** (negativa = la empresa recompra) y **estabilidad** (porcentaje de años con flujo de caja libre positivo y variabilidad del margen operativo) |
| Valoración | PER, **PER esperado** (forward: precio sobre el beneficio por acción que prevén los analistas; solo con ≥ {CFG['min_analistas']} analistas), EV/EBITDA, rentabilidad por flujo de caja libre, margen de seguridad de un DCF sencillo (y precio/valor contable en financieras) y **rentabilidad para el accionista** (dividendos + recompras netas de emisiones, media de 3 años, sobre capitalización) y **earnings yield** (EBIT / valor de empresa) |
| Consenso de analistas | Recomendación media, potencial hasta el precio objetivo y **revisiones de estimaciones** (variación a 90 días del BPA previsto y balance de subidas/bajadas a 30 días); solo si hay al menos {CFG['min_analistas']} analistas |

**Clasificación:** {", ".join(f"{n} (≥ {m})" for m, n in sorted(CFG['tramos'], key=lambda t: -t[0])[:-1])} y Alto riesgo.
Como la nota es relativa al sector, la media ronda 50: superar 85 es excepcional.

**Otros indicadores que no entran en la nota**
- **Fórmula mágica (0-100):** media de los percentiles de ROIC y earnings yield sobre todo el universo (excluye financieras). Premia empresas buenas y baratas a la vez.
- **M-score de Beneish (🚩):** combina 8 variables de los dos últimos ejercicios (cuentas a cobrar, márgenes, activos, crecimiento, amortización, gastos, deuda y devengos). Por encima de -1,78 conviene revisar las cuentas. Es una señal estadística con falsos positivos, sobre todo en empresas que crecen muy rápido o hacen adquisiciones. No se aplica a bancos ni aseguradoras.
- **Tendencia del precio:** *Alcista* (rentabilidad a 12 meses y precio sobre su media de 200 sesiones, ambas positivas), *Bajista* (ambas negativas) o *Mixta*. El aviso ⚠️ señala empresas con valoración muy atractiva (bloque ≥ 70) cuyo precio sigue en tendencia bajista: pueden ser «trampas de valor».
- **Cambio de nota y alertas:** cada actualización guarda la nota de todas las empresas. El dashboard muestra el cambio frente a la actualización anterior y avisa si una de **tus** empresas (⭐) ha cambiado de clasificación.

**Favoritas y seguimiento**
- Desde el **Ranking** puedes marcar una o varias filas (casilla de la izquierda) y pulsar «Añadir a favoritas». En la **Ficha de empresa** hay un botón para añadir o quitar esa empresa.
- En la barra lateral (**⭐ Favoritas**) eliges las empresas que quieres seguir. La pestaña **⭐ Seguimiento** las reúne con su nota, el cambio desde la última actualización, la tendencia del precio y la evolución de la nota.
- Tu lista se guarda **en el enlace de la página**: añádelo a marcadores (o guárdalo) y volverá a abrirse con tus favoritas.
- Las empresas de `universo_extra.csv` con la etiqueta «Mis empresas» aparecen preseleccionadas la primera vez (sirven para analizar empresas que no están en el universo). Cualquier otra empresa del ranking la puedes marcar al momento, sin esperar a ninguna actualización. Una vez que cambias la selección, se usa tu lista guardada en el enlace.

**Escenarios de valoración**
- Al final de la ficha, **🎯 Escenarios de valoración** calcula un valor por acción en tres casos (pesimista, base, optimista) con crecimiento, tasa de descuento y crecimiento terminal que puedes cambiar. Muestra el valor esperado según las probabilidades que pongas, el margen de seguridad del caso pesimista y el **DCF inverso**: qué crecimiento está descontando el precio actual. No aplica a bancos ni a empresas sin flujo de caja libre positivo.

**Validación, liquidez y beneficios normalizados**
- La pestaña **📐 Validación** mide si las notas altas rinden más que las bajas en las semanas siguientes. Necesita varias semanas de datos y, hasta entonces, avisa de que no hay conclusiones.
- **Liquidez (M€/día):** volumen medio diario en euros. En la ficha se estima en cuántos días se movería una posición, y en la barra lateral puedes exigir una liquidez mínima.
- **PER normalizado:** capitalización entre el beneficio neto medio de 3 a 5 años. Si es mucho mayor que el PER actual, el año actual puede ser un pico de beneficios (típico en cíclicas). Es informativo: no entra en la nota.

**Informe semanal**
- Cada actualización genera un **informe en Excel** (botón en la barra lateral, **📄 Informe semanal**): resumen, 25 mejores empresas, 3 mejores por sector, cambios de clasificación, mayores movimientos, empresas de calidad con valoración atractiva, posibles trampas y tus «Mis empresas». Lo calcula con los pesos de `config.json` (perfil Equilibrado), no con los de tu barra lateral. También está en la carpeta `data` de GitHub.

**Propiedad, gobierno y referencias por perfil**
- En la ficha, **Propiedad y gobierno corporativo** muestra el % de acciones en manos de instituciones y de directivos, y el riesgo de gobierno según ISS (de 1, menor riesgo, a 10, mayor riesgo), con el detalle de junta, retribución, auditoría y derechos del accionista. El riesgo de gobierno general entra en la nota, dentro de Solidez financiera y con un peso pequeño (una métrica más entre ocho; no se aplica a bancos y aseguradoras). Los demás datos son **informativos**. Yahoo los da sobre todo para empresas de EE. UU.; en muchas europeas saldrá «—».
- Las tablas de la ficha tienen una columna **Referencia** con valores orientativos según el perfil activo (botones de la barra lateral), con ✅ si la empresa los cumple y ❌ si no. La tabla completa está al final de esta pestaña. No son recomendaciones.

**Notas personales y empresas parecidas**
- En la **ficha** de cada empresa puedes escribir una nota (máx. 300 caracteres). Se guarda en el enlace de la página junto a tus favoritas y tu cartera, y aparece en la pestaña Seguimiento.
- Al final de la ficha, **Empresas parecidas** muestra las 5 más cercanas del mismo sector por perfil de puntuación y tamaño.

**Cartera**
- En la pestaña **💼 Cartera** escribes tus posiciones (empresa, acciones, precio de compra en la moneda de la acción). Ves el valor en euros, la ganancia aproximada, el peso de cada empresa, la nota media ponderada, el reparto por sector y país y una lista de puntos a vigilar (cambios de clasificación, notas bajas, posibles trampas, avisos de datos, concentración).
- La cartera se guarda en el **enlace de la página** (añádelo a marcadores) y puedes guardarla o cargarla como CSV.

**Perfiles de pesos y calidad de datos**
- Los botones de la barra lateral (Equilibrado, Calidad, Valor, Crecimiento, Prudente) colocan los pesos de un clic; después puedes ajustarlos a mano y se mostrará «Personalizado».
- La marca 🔍 y la pestaña **Calidad de datos** señalan valores extremos (p. ej. PER > 150, dilución > 20 % que puede ser un *split*, cuentas desfasadas). Revísalos antes de fiarte de la nota.

**Reglas importantes**
- Un dato que falta **no cuenta como cero**: el bloque (o la nota) se calcula con lo disponible y se indica el
  porcentaje de datos en la columna *Datos %*. Hacen falta al menos 3 bloques para dar nota.
- **Bancos y aseguradoras** no se puntúan con ROIC, EBITDA, deuda/EBITDA ni FCF (no tienen sentido para ellos);
  se evalúan con ROE, márgenes, crecimiento, PER, precio/valor contable y consenso.
- El **DCF** es una estimación muy simple (flujo de caja libre actual, crecimiento que converge al {CFG['dcf']['crecimiento_terminal']*100:.0f} %,
  descuento al {CFG['dcf']['tasa_descuento']*100:.0f} %). Es orientativo.
- El **consenso** procede de Yahoo Finance y mezcla analistas de bancos (que tienden a recomendar comprar).
  Úsalo como un filtro más, no como criterio único.

""")
    _tabla_ref = pd.DataFrame({
        ETIQ_REF[k]: {p: f"{'≥' if v[k][0] == '>=' else '≤'} {v[k][1]:g}" for p, v in REFERENCIAS.items()}
        for k in ETIQ_REF}).T
    st.markdown("**Referencias orientativas por perfil** (no aplican a bancos y aseguradoras en los ratios industriales)")
    st.dataframe(_tabla_ref, width="stretch")
    st.markdown(f"""
> Esta herramienta es un **filtro de cribado**, no una recomendación de inversión. Revisa siempre las
> empresas que te interesen (resultados, noticias, contexto) antes de tomar decisiones.
""")
