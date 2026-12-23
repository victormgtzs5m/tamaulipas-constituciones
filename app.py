import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
import plotly.express as px
import streamlit.components.v1 as components
from pathlib import Path
import os
import re
import unicodedata
import json
import urllib.parse
import urllib.request
from io import BytesIO
import importlib
import inspect
import idpi as _idpi
from fracturamiento import excel_frac as leer_hoja_frac


# Streamlit puede conservar el modulo anterior en memoria al actualizar app.py.
if getattr(_idpi, "VERSION_MODELO", 0) != 8:
    importlib.invalidate_caches()
    _idpi = importlib.reload(_idpi)
if getattr(_idpi, "VERSION_MODELO", 0) != 8:
    raise RuntimeError(
        "La version instalada de idpi.py esta desactualizada. "
        "Actualiza app.py, idpi.py y presion_interpolada.py juntos "
        "y reinicia la aplicacion."
    )
calcular_idpi = _idpi.calcular_idpi
interpolar_idpi = _idpi.interpolar_idpi
import presion_interpolada as _presion
if (getattr(_presion, "VERSION_AJUSTE_PRESION", 0) != 2
        or "solo_mapa" not in inspect.signature(_presion.estimar_presiones_para_pozos).parameters):
    _presion = importlib.reload(_presion)
unir_presiones_coordenadas = _presion.unir_presiones_coordenadas
evaluar_kriging_presion = _presion.evaluar_kriging_presion
estimar_presiones_para_pozos = _presion.estimar_presiones_para_pozos


# =========================================================
# CONFIGURACIÓN GENERAL
# =========================================================
st.set_page_config(
    page_title="Campo Tamaulipas Constituciones",
    page_icon="🛢️",
    layout="wide",
    initial_sidebar_state="expanded"
)
#st.cache_data.clear()
# =========================================================
# RUTA DE LA BASE DE DATOS
# Cambia esta ruta si tu archivo .db está en otra carpeta.
# =========================================================

# Ruta de la base datos
ruta_db = "prodcoord.db"

# Tablas"""  """
TABLA_PROD = "Produccion"
TABLA_COORD = "Coord"
TABLA_LISTADO = "Listado"
TABLA_CONTORNO = "Contorno"
TABLA_ASIGNACION = "Asignacion"
TABLA_TERM = "TERM"
TABLA_RMA = "RMA"
TABLA_ESTADO_POZOS = "Estado"
TABLA_PRESIONES = "Presiones"
TABLA_OPERACION = "Operacion"
TABLA_INYECTORES = "Inyectores"
TABLA_EVENTOS = "Eventos"
TABLA_LOCALIZACIONES = "Localizaciones"
TABLA_INSTA = "Instalaciones"
TABLA_RESERVAS = "Reservas"
TABLA_EVAL = "Evaluaciones"

URL_MUESTREOS_AGUA = "https://raw.githubusercontent.com/victormgtzs5m/tamaulipas-constituciones/main/Muestreos.xlsx"
URL_SEGUIMIENTO = "https://raw.githubusercontent.com/victormgtzs5m/tamaulipas-constituciones/main/Seguimiento.xlsx"
URL_SALINIDAD = "https://raw.githubusercontent.com/victormgtzs5m/tamaulipas-constituciones/main/Salinidad.xlsx"
URL_LINEAS_GITHUB_API = "https://api.github.com/repos/victormgtzs5m/tamaulipas-constituciones/contents/Lineas?ref=main"
CACHE_TTL_ARCHIVOS_DINAMICOS = 100000  # segundos; refresca Muestreos.xlsx y Seguimiento.xlsx cada 5 minutos

DIR_SHAPEFILES_LINEAS_2D = Path("shapefiles")
USAR_LINEAS_2D_GITHUB = True
CAPAS_LINEAS_2D = [
    {
        "nombre": "Línea 2D L_214",
        "archivo": "218770_4_ALNO_MIGPRESTMCFCG_COMESA_L_214.shp",
        "color": "#7C3AED",
        "width": 3
    }
]

#Leer archivo db
@st.cache_data(show_spinner=False)
def load_table(tabla):

    conn = sqlite3.connect(ruta_db)

    df = pd.read_sql(
        f"SELECT * FROM {tabla}",
        conn
    )

    conn.close()

    return df

# =========================================================
# COLUMNAS DE LA BASE NUEVA
# La base solo debe traer estas columnas:
# Terminacion, Fecha, Yacimiento, Conta, Dias, Aceite, Gas, Agua, Iny
# =========================================================
COL_POZO = "TERMINACION"
COL_POZO_FISICO = "POZO"
COL_FECHA = "FECHA"
COL_YAC = "YACIMIENTO"
COL_CONTA = "CONTA"
COL_DIAS = "DIAS"
COL_ACEITE = "ACEITE"
COL_GAS = "GAS"
COL_AGUA = "AGUA"
COL_INY = "INJ"

# Columnas calculadas para el visualizador
COL_ACEITE_BBL = "Aceite (bl)"
COL_AGUA_BBL = "Agua (bl)"
COL_GAS_PC = "Gas (pc)"
COL_INY_BBL = "Agua inyectada (bl)"

COL_QO = "Qo (bpd)"
COL_QW = "Qw (bpd)"
COL_QIN = "Qiny (bpd)"
COL_QG = "Qg (mpcd)"
COL_QG_PCD = "Qg (pcd)"

COL_NP = "Np (mbl)"
COL_WP = "Wp (mbl)"
COL_WINJ = "Winj (mbl)"
COL_GP = "Gp (mmpc)"

COL_WC = "%Agua"
COL_RGA = "RGA (pc/bl)"
COL_FECHA_FILTRO = "FECHA_FILTRO"

COL_TIEMPO_NORM = "Tiempo normalizado"


REQUIRED_COLS = [
    COL_POZO, COL_FECHA, COL_YAC, COL_CONTA,
    COL_DIAS, COL_ACEITE, COL_GAS, COL_AGUA, COL_INY
]

OPTIONAL_COLS = [
    COL_POZO_FISICO
]

# Factores de conversión
M3_A_BBL = 6.289810770
M3_A_PC = 35.3147

# =========================================================
# ESTILO
# =========================================================
st.markdown("""
<style>
    .main { background-color: #f7f9fb; }

    /* Reserva espacio bajo la cabecera fija de Streamlit para el menu. */
    .block-container {
        padding-top: 4.5rem;
        padding-left: 1.5rem;
        padding-right: 1.5rem;
        max-width: 100%;
    }

    [data-testid="stSidebar"] { display: none; }

    [data-testid="metric-container"] {
        background-color: #ffffff;
        border: 1px solid #e6e9ef;
        padding: 4px 8px;
        border-radius: 8px;
        min-height: 58px;
        box-shadow: 0 2px 10px rgba(20, 31, 56, 0.05);
    }

    [data-testid="stMetricLabel"] {
        font-size: 12px;
        font-weight: bold;
    }

    [data-testid="stMetricValue"] {
        font-size: 17px;
        font-weight: bold;
    }

    .main-title {
        font-size: 20px;
        font-weight: 700;
        color: #17202A;
        margin-top: 50px;
        margin-bottom: 0.2rem;
    }

    .subtitle {
        color: #697386;
        font-size: 0.95rem;
        margin-bottom: 0.8rem;
    }

    .filter-box {
        background-color: white;
        border: 1px solid #e6e9ef;
        padding: 12px 16px;
        border-radius: 10px;
        margin-bottom: 12px;
        box-shadow: 0 2px 10px rgba(20, 31, 56, 0.04);
    }

    .section-title {
        font-size: 1rem;
        font-weight: 600;
        color: #17202A;
        margin-top: 0.6rem;
        margin-bottom: 0.4rem;
    }

    .small-note {
        color: #697386;
        font-size: 0.9rem;
    }
    
        /* Filtros multiselect */
    div[data-baseweb="select"] > div {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
        min-height: 44px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
    }

    /* Etiquetas seleccionadas */
    div[data-testid="stMultiSelect"] [data-baseweb="tag"],
    div[data-testid="stMultiSelect"] [data-baseweb="tag"] > span,
    div[data-testid="stMultiSelect"] [data-baseweb="tag"] > div,
    div[data-testid="stMultiSelect"] span[aria-label*="close by backspace"] {
        background: #1F4E79 !important;
        background-color: #1F4E79 !important;
        color: #FFFFFF !important;
        border-color: #1F4E79 !important;
    }

    /* Texto de filtros */
    div[data-baseweb="select"] span {
        font-weight: 600;
    }

    /* Botón X de cada etiqueta */
    div[data-testid="stMultiSelect"] [data-baseweb="tag"] svg {
        fill: white !important;
        color: white !important;
    }
</style>
""", unsafe_allow_html=True)


def es_movil():
    return st.session_state.get("mobile_view", False)

def cargar_inyectores():
    df = load_table(TABLA_INYECTORES)

    if df.empty:
        return df

    df.columns = df.columns.str.strip()

    # Homologar columnas
    df["Pozo"] = df["Pozo"].astype(str).str.strip()
    df["TERMINACION"] = df["TERMINACION"].astype(str).str.strip()
    df["Yacimiento"] = df["Yacimiento"].astype(str).str.strip()

    # Vi en m3 a bls
    df["Vi"] = pd.to_numeric(df["Vi"], errors="coerce").fillna(0)
    df["VI_BLS"] = df["Vi"] * 6.28981

    return df

def preparar_inyectores_operando_mapa(coord, x_col, y_col, yacimiento=None):
    iny = cargar_inyectores()

    if iny.empty or "Operando" not in iny.columns:
        return pd.DataFrame()

    iny = iny.copy()
    iny["Operando"] = iny["Operando"].fillna("").astype(str).str.strip()
    iny = iny[iny["Operando"] != ""].copy()

    if iny.empty:
        return pd.DataFrame()

    if yacimiento is not None:
        iny = iny[
            iny["Yacimiento"].str.strip().str.upper() == str(yacimiento).strip().upper()
        ].copy()

    if iny.empty:
        return pd.DataFrame()

    coord_iny = coord.copy()
    coord_iny = coord_iny.loc[
        :,
        ~coord_iny.columns.astype(str).str.startswith("Unnamed")
    ]
    coord_iny = normalizar_columnas(coord_iny)

    cols_coord_iny = ["TERMINACION", "POZO", "CIMA X UTM", "CIMA Y UTM"]

    if any(c not in coord_iny.columns for c in cols_coord_iny) or "TERMINACION" not in iny.columns:
        return pd.DataFrame()

    iny["TERMINACION"] = iny["TERMINACION"].astype(str).str.strip()
    coord_iny["TERMINACION"] = coord_iny["TERMINACION"].astype(str).str.strip()
    coord_iny["POZO"] = coord_iny["POZO"].astype(str).str.strip()
    coord_iny = coord_iny[cols_coord_iny].drop_duplicates(subset=["TERMINACION"]).copy()

    coord_iny[x_col] = pd.to_numeric(coord_iny["CIMA X UTM"], errors="coerce")
    coord_iny[y_col] = pd.to_numeric(coord_iny["CIMA Y UTM"], errors="coerce")

    iny["POZO"] = iny["Pozo"].astype(str).str.strip()
    iny[COL_YAC] = iny["Yacimiento"]

    iny_mapa = iny.merge(
        coord_iny[["TERMINACION", "POZO", x_col, y_col]],
        on="TERMINACION",
        how="left"
    )
    iny_mapa["POZO"] = iny_mapa["POZO_y"].fillna(iny_mapa["POZO_x"])
    iny_mapa = iny_mapa.drop(columns=[c for c in ["POZO_x", "POZO_y"] if c in iny_mapa.columns])
    iny_mapa[x_col] = pd.to_numeric(iny_mapa[x_col], errors="coerce")
    iny_mapa[y_col] = pd.to_numeric(iny_mapa[y_col], errors="coerce")

    return iny_mapa.dropna(subset=[x_col, y_col]).copy()

def inyeccion():
    st.markdown(
        "<div class='section-title'>Mapa de inyección de agua</div>",
        unsafe_allow_html=True
    )

    df_iny = cargar_inyectores()
    df_coord = load_table(TABLA_COORD)
    contorno, asignacion = load_contorno_asignacion()

    if df_iny.empty:
        st.warning("No existe información en la tabla Inyectores.")
        return

    if df_coord.empty:
        st.warning("No existe información en la tabla Coord.")
        return

    df_coord.columns = df_coord.columns.str.strip()

    df_iny["Pozo"] = df_iny["Pozo"].astype(str).str.strip()
    df_coord["Pozo"] = df_coord["Pozo"].astype(str).str.strip()

    coord_pozo = (
        df_coord
        .dropna(subset=["Fondo X UTM", "Fondo Y UTM"])
        .drop_duplicates(subset=["Pozo"], keep="first")
        [["Pozo", "Fondo X UTM", "Fondo Y UTM"]]
    )

    df_mapa = df_iny.merge(
        coord_pozo,
        on="Pozo",
        how="left"
    )

    df_mapa["Fondo X UTM"] = pd.to_numeric(df_mapa["Fondo X UTM"], errors="coerce")
    df_mapa["Fondo Y UTM"] = pd.to_numeric(df_mapa["Fondo Y UTM"], errors="coerce")
    df_mapa["VI_BLS"] = pd.to_numeric(df_mapa["VI_BLS"], errors="coerce").fillna(0)

    df_mapa = df_mapa.dropna(subset=["Fondo X UTM", "Fondo Y UTM"])

    if df_mapa.empty:
        st.warning("No hay pozos inyectores con coordenadas de fondo disponibles.")
        return

    c1, c2, c_zoom = st.columns([1.2, 1.8, 1.2])

    with c1:
        yacimientos = ["Todos"] + sorted(df_mapa["Yacimiento"].dropna().astype(str).unique())
        yacimiento_sel = st.selectbox(
            "Yacimiento",
            yacimientos,
            key="yac_inyeccion"
        )

    with c2:
        filtro_estado = st.radio(
            "Filtro de pozos",
            ["Todos", "Recibidos", "Funcionales", "Operando"],
            horizontal=True,
            key="filtro_estado_inyeccion"
        )

    df_plot = df_mapa.copy()

    if yacimiento_sel != "Todos":
        df_plot = df_plot[df_plot["Yacimiento"].astype(str) == str(yacimiento_sel)]

    if filtro_estado in ["Recibidos", "Funcionales", "Operando"]:
        df_plot[filtro_estado] = df_plot[filtro_estado].fillna("").astype(str).str.strip()
        df_plot = df_plot[df_plot[filtro_estado] != ""]

    if df_plot.empty:
        st.warning("No hay pozos para mostrar con los filtros seleccionados.")
        return

    with c_zoom:
        pozos_zoom_iny = sorted(df_plot["Pozo"].dropna().astype(str).unique())
        pozo_zoom_iny = st.selectbox(
            "Zoom a pozo",
            options=["Todos"] + pozos_zoom_iny,
            key=f"zoom_pozo_inyeccion_{yacimiento_sel}_{filtro_estado}"
        )

    c3, c4 = st.columns([1, 3])

    with c3:
        mostrar_nombres_iny = st.checkbox(
            "Mostrar nombres de pozos",
            value=True,
            key=f"mostrar_nombres_inyeccion_{yacimiento_sel}_{filtro_estado}"
        )

    with c4:
        c4_pozos, c4_m3, c4_bls = st.columns(3)

        with c4_pozos:
            st.caption("Pozos mostrados")
            st.markdown(
                f"<b style='color:#4B5563'>{df_plot['Pozo'].nunique():,.0f}</b> "
                "<span style='color:#6B7280'>pozos</span>",
                unsafe_allow_html=True
            )

        with c4_m3:
            st.caption("Volumen inyectado")
            st.markdown(
                f"<b style='color:#4B5563'>{df_plot['Vi'].sum()/1_000_000:,.2f}</b> "
                "<span style='color:#6B7280'>millones de m3</span>",
                unsafe_allow_html=True
            )

        with c4_bls:
            st.caption("Volumen inyectado")
            st.markdown(
                f"<b style='color:#4B5563'>{df_plot['VI_BLS'].sum()/1_000_000:,.2f}</b> "
                "<span style='color:#6B7280'>mmb</span>",
                unsafe_allow_html=True
            )

    fig = go.Figure()

    if not contorno.empty:
        fig.add_trace(go.Scatter(
            x=contorno["X"],
            y=contorno["Y"],
            mode="lines",
            name="Contorno",
            line=dict(color="black", width=2)
        ))

    if not asignacion.empty:
        if "ASIGNACION" in asignacion.columns:
            grupos_asig = asignacion.groupby("ASIGNACION")
        else:
            grupos_asig = [("Asignación", asignacion)]

        for nombre, grupo in grupos_asig:
            fig.add_trace(go.Scatter(
                x=grupo["X"],
                y=grupo["Y"],
                mode="lines",
                name=f"Asignación {nombre}",
                line=dict(width=2, dash="dot", color="red"),
                #opacity=1
            ))

    max_vi = df_plot["VI_BLS"].max()

    if max_vi > 0:
        size_burbuja = np.where(
            df_plot["VI_BLS"] > 0,
            12 + (df_plot["VI_BLS"] / max_vi) * 45,
            10
        )
    else:
        size_burbuja = 10

    fig.add_trace(go.Scatter(
        x=df_plot["Fondo X UTM"],
        y=df_plot["Fondo Y UTM"],
        mode="markers+text" if mostrar_nombres_iny else "markers",
        text=df_plot["Pozo"] if mostrar_nombres_iny else None,
        textposition="top center",
        textfont=dict(
            size=12,
            color="#1E88E5",
            family="Arial Black"
        ),
        marker=dict(
            size=size_burbuja,
            sizemode="diameter",
            color="#00ACC1",
            opacity=0.35,
            line=dict(
                color="#1E88E5",
                width=1.5
            )
        ),
        customdata=np.stack([
            df_plot["Pozo"],
            df_plot["TERMINACION"],
            df_plot["Yacimiento"],
            df_plot["Vi"],
            df_plot["VI_BLS"],
            df_plot["Estado"],
            df_plot["Estatus"]
        ], axis=-1),
        hovertemplate=
            "<b>%{customdata[0]}</b><br>" +
            "Terminación: %{customdata[1]}<br>" +
            "Yacimiento: %{customdata[2]}<br>" +
            "Vi: %{customdata[3]:,.0f} m³<br>" +
            "Vi: %{customdata[4]:,.0f} bls<br>" +
            "Estado: %{customdata[5]}<br>" +
            "Estatus: %{customdata[6]}<br>" +
            "<extra></extra>",
        name="Agua inyectada"
    ))

    if pozo_zoom_iny != "Todos":
        row_zoom_iny = df_plot[df_plot["Pozo"].astype(str) == str(pozo_zoom_iny)]

        if not row_zoom_iny.empty:
            x0 = row_zoom_iny["Fondo X UTM"].iloc[0]
            y0 = row_zoom_iny["Fondo Y UTM"].iloc[0]
            radio_zoom = 1000

            fig.update_xaxes(range=[x0 - radio_zoom, x0 + radio_zoom])
            fig.update_yaxes(range=[y0 - radio_zoom, y0 + radio_zoom])

            fig.add_trace(go.Scatter(
                x=[x0],
                y=[y0],
                mode="markers+text",
                text=[str(pozo_zoom_iny)],
                textposition="top center",
                textfont=dict(
                    size=16,
                    color="#D35400",
                    family="Arial Black"
                ),
                marker=dict(
                    size=22,
                    symbol="star",
                    color="#FFD700",
                    line=dict(color="black", width=2)
                ),
                name=f"Pozo: {pozo_zoom_iny}",
                hovertemplate=
                    "<b>Pozo:</b> %{text}<br>" +
                    "<extra></extra>",
                showlegend=True
            ))
 

    fig.update_layout(
        title=(
            "<b>Mapa de inyección - Campo completo</b>"
            if yacimiento_sel == "Todos"
            else f"<b>Mapa de inyección - {yacimiento_sel}</b>"
        ),
        height=950,
        xaxis_title="UTM X",
        yaxis_title="UTM Y",
        template="plotly_white",
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            groupclick="togglegroup"
        ),
        margin=dict(l=20, r=20, t=70, b=20)
    )

    fig.update_xaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig.update_yaxes(
        scaleanchor="x",
        scaleratio=1,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "scrollZoom": True,
            "displaylogo": False,
            "responsive": True,
            "modeBarButtonsToRemove": [
                "lasso2d",
                "select2d"
            ]
        }
    )

    st.markdown(
        "<div class='section-title'>Pozos inyectores mostrados en el mapa</div>",
        unsafe_allow_html=True
    )
    st.caption(f"Total de pozos en la tabla: {df_plot['Pozo'].nunique():,.0f}")

    st.dataframe(
        df_plot[[
            "Pozo",
            "TERMINACION",
            "Yacimiento",
            "Vi",
            "VI_BLS",
            "Estado",
            "Estatus",
            "Recibidos",
            "Funcionales",
            "Operando",
            "Fondo X UTM",
            "Fondo Y UTM"
        ]].sort_values("VI_BLS", ascending=False),
        use_container_width=True,
        hide_index=True,
        height=360
    )

def alta_operacion():

    st.markdown("<div class='section-title'>Alta diaria de operación</div>", unsafe_allow_html=True)


    with st.expander("➕ Alta diaria de operación", expanded=False):

        with st.form("form_alta_operacion"):

            fecha = st.date_input("Fecha de operación")

            c1, c2, c3 = st.columns(3)

            with c1:
                aceite = st.number_input("Aceite (bls)", min_value=0.0, step=1.0)
                agua_iny = st.number_input("Agua inyectada (bls)", min_value=0.0, step=1.0)
                gas_prod = st.number_input("Gas producido (MMPC)", min_value=0.0, step=0.001, format="%.3f")

            with c2:
                gas_cpg = st.number_input("Gas a CPG Arenque (MMPC)", min_value=0.0, step=0.001, format="%.3f")
                venteo = st.number_input("Venteo (MMPC)", min_value=0.0, step=0.001, format="%.3f")
                autoconsumo = st.number_input("Autoconsumo (MMPC)", min_value=0.0, step=0.001, format="%.3f")

            with c3:
                quema_bat = st.number_input("Quema Batería TC", min_value=0.0, step=0.001, format="%.3f")
                quema_ec = st.number_input("Quema EC T3", min_value=0.0, step=0.001, format="%.3f")
                gas_quema = st.number_input("Gas Quema (MMPC)", min_value=0.0, step=0.001, format="%.3f")

            guardar = st.form_submit_button("Guardar registro")

        if guardar:

            fecha_sql = pd.to_datetime(fecha).strftime("%Y-%m-%d")

            nuevo = pd.DataFrame([{
                "FECHA": fecha_sql,
                "ACEITE (BLS)": aceite,
                "AGUA INYECTADA (BLS)": agua_iny,
                "GAS PRODUCIDO (MMPC)": gas_prod,
                "GAS A CPG ARENQUE (MMPC)": gas_cpg,
                "VENTEO (MMPC)": venteo,
                "AUTOCONSUMO (MMPC)": autoconsumo,
                "QUEMA BATERIA TC": quema_bat,
                "QUEMA EC T3": quema_ec,
                "GAS QUEMA (MMPC)": gas_quema
            }])

            with sqlite3.connect(ruta_db) as conn:

                existe = pd.read_sql_query(
                    f"""
                    SELECT COUNT(*) AS n
                    FROM "{TABLA_OPERACION}"
                    WHERE FECHA = ?
                    """,
                    conn,
                    params=[fecha_sql]
                )["n"].iloc[0]

                if existe > 0:
                    st.warning("Ya existe un registro para esa fecha.")
                else:
                    nuevo.to_sql(
                        TABLA_OPERACION,
                        conn,
                        if_exists="append",
                        index=False
                    )

                    st.cache_data.clear()
                    st.success("Registro guardado correctamente.")
                    st.rerun()

     # =====================================================
    # ELIMINAR REGISTRO
    # =====================================================

    with st.expander("🗑️ Eliminar registro", expanded=False):

        try:

            with sqlite3.connect(ruta_db) as conn:

                fechas = pd.read_sql_query(
                f"""
                SELECT Fecha
                FROM "{TABLA_OPERACION}"
                ORDER BY Fecha DESC
                """,
                conn
            )["Fecha"].astype(str).tolist()

            if len(fechas) > 0:

                fecha_borrar = st.selectbox(
                    "Fecha a eliminar",
                    fechas,
                    key="fecha_borrar_operacion"
                )

                confirmar = st.checkbox(
                    "Confirmo eliminar este registro",
                    key="confirmar_borrado_operacion"
                )

                if st.button(
                    "Eliminar registro",
                    key="btn_eliminar_operacion"
                ):

                    if confirmar:

                        with sqlite3.connect(ruta_db) as conn:

                            conn.execute(
                            f"""
                            DELETE FROM "{TABLA_OPERACION}"
                            WHERE Fecha = ?
                            """,
                            [fecha_borrar]
                        )

                            conn.commit()

                        st.success(
                            f"Registro {fecha_borrar} eliminado correctamente."
                        )

                        st.cache_data.clear()
                        st.rerun()

                    else:

                        st.warning(
                            "Debe confirmar la eliminación."
                        )

            else:

                st.info("No existen registros para eliminar.")

        except Exception as e:

            st.error(f"Error al eliminar: {e}")
            
def kpi_card(titulo, valor, subtitulo="", color="#1F4E79"):
    components.html(
        f"""
        <div style="
            background:white;
            border-radius:10px;
            box-shadow:0 4px 14px rgba(0,0,0,0.12);
            overflow:hidden;
            border:1px solid #1F4E79;
            font-family:Arial, sans-serif;
            height:70px;
        ">
            <div style="
                background:{color};
                color:white;
                padding:8px 12px;
                font-size:10px;
                font-weight:700;
                letter-spacing:0.4px;
                text-transform:uppercase;
            ">
                {titulo}
            </div>

            <div style="
                padding:12px;
                display:flex;
                align-items:center;
                justify-content:space-between;
            ">
                <div style="
                    font-size:16px;
                    font-weight:800;
                    color:#111827;
                ">
                    {valor}
                    <span style="
                        font-size:12px;
                        font-weight:600;
                        color:#6B7280;
                    ">
                        {subtitulo}
                    </span>
                </div>               
            </div>
        </div>
        """,
        height=80
    )
# =========================================================
# FUNCIONES AUXILIARES
# =========================================================
def normalizar_columnas(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte encabezados a mayúsculas para evitar errores por Fecha/FECHA, Aceite/ACEITE, etc."""
    df = df.copy()
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df


def normalizar_clave_texto(serie) -> pd.Series:
    """Normaliza textos para comparar pozos/terminaciones sin depender de espacios o mayusculas."""
    return (
        serie.astype(str)
        .str.strip()
        .str.upper()
        .str.replace(r"\s+", " ", regex=True)
    )


def convertir_fechas(serie: pd.Series) -> pd.Series:
    """Convierte fechas robustamente: dd/mm/yyyy, yyyy-mm-dd y serial Excel."""
    s = serie.copy()

    fecha = pd.to_datetime(s, errors="coerce", dayfirst=False)

    faltan = fecha.isna()
    if faltan.any():
        fecha.loc[faltan] = pd.to_datetime(s.loc[faltan], errors="coerce", dayfirst=False)

    faltan = fecha.isna()
    if faltan.any():
        nums = pd.to_numeric(s.loc[faltan], errors="coerce")
        fecha.loc[faltan] = pd.to_datetime(
            nums,
            unit="D",
            origin="1899-12-30",
            errors="coerce"
        )

    return fecha

def completar_fechas_pozo(df_pozo: pd.DataFrame) -> pd.DataFrame:
    df_pozo = df_pozo.copy()
    df_pozo = df_pozo.sort_values(COL_FECHA)

    pozo = df_pozo[COL_POZO].iloc[0]
    yac = df_pozo[COL_YAC].iloc[0]
    conta = df_pozo[COL_CONTA].iloc[0]

    fecha_ini = df_pozo[COL_FECHA].min()
    fecha_fin = df_pozo[COL_FECHA].max()

    fechas_completas = pd.date_range(
        start=fecha_ini,
        end=fecha_fin,
        freq="MS"
    )

    base = pd.DataFrame({COL_FECHA: fechas_completas})
    df_out = base.merge(df_pozo, on=COL_FECHA, how="left")

    df_out[COL_POZO] = df_out[COL_POZO].fillna(pozo)
    df_out[COL_YAC] = df_out[COL_YAC].fillna(yac)
    df_out[COL_CONTA] = df_out[COL_CONTA].fillna(conta)

    # IMPORTANTE:
    # Respeta los DIAS reales de la base.
    # Solo pone 0 días en meses inventados sin producción.
    df_out[COL_DIAS] = df_out[COL_DIAS].fillna(0)

    for col in [COL_ACEITE, COL_GAS, COL_AGUA, COL_INY]:
        df_out[col] = df_out[col].fillna(0)

    df_out[COL_FECHA_FILTRO] = df_out[COL_FECHA]

    return df_out

# =========================================================
# CARGA BASE Y CÁLCULOS DINÁMICOS
# =========================================================
def calcular_gasto_inyeccion(df: pd.DataFrame) -> pd.Series:
    dias = df[COL_DIAS].replace(0, np.nan)
    sin_dias_con_inyeccion = dias.isna() & df[COL_INY_BBL].gt(0)
    dias = dias.mask(sin_dias_con_inyeccion, df[COL_FECHA].dt.days_in_month)
    return df[COL_INY_BBL] / dias


def calcular_columnas_produccion(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calcula conversiones, gastos, acumuladas, RGA y %Agua.
    NO completa fechas. Grafica solamente los registros reales existentes en la base.
    """
    df = df.copy()
    df = df.sort_values([COL_POZO, COL_FECHA]).reset_index(drop=True)
    df[COL_FECHA_FILTRO] = df[COL_FECHA]

    # Volúmenes mensuales convertidos
    df[COL_ACEITE_BBL] = df[COL_ACEITE] * M3_A_BBL
    df[COL_AGUA_BBL] = df[COL_AGUA] * M3_A_BBL
    df[COL_GAS_PC] = df[COL_GAS] * M3_A_PC
    df[COL_INY_BBL] = df[COL_INY] * M3_A_BBL

    # Gastos promedio diarios
    dias_validos = df[COL_DIAS].replace(0, np.nan)
    df[COL_QO] = df[COL_ACEITE_BBL] / dias_validos
    df[COL_QIN] = calcular_gasto_inyeccion(df)
    df[COL_QW] = df[COL_AGUA_BBL] / dias_validos
    df[COL_QG_PCD] = df[COL_GAS_PC] / dias_validos
    df[COL_QG] = df[COL_QG_PCD] / 1000.0

    for col in [COL_QO, COL_QIN, COL_QW, COL_QG_PCD, COL_QG]:
        df[col] = df[col].replace([np.inf, -np.inf], np.nan).fillna(0)

    # Acumuladas por pozo usando únicamente registros reales de la base
    df[COL_NP] = df.groupby(COL_POZO)[COL_ACEITE_BBL].cumsum() / 1000.0
    df[COL_WP] = df.groupby(COL_POZO)[COL_AGUA_BBL].cumsum() / 1000.0
    df[COL_GP] = df.groupby(COL_POZO)[COL_GAS_PC].cumsum() / 1_000_000.0
    df[COL_WINJ] = df.groupby(COL_POZO)[COL_INY_BBL].cumsum() / 1000.0

    # RGA y corte de agua
    df[COL_RGA] = np.where(df[COL_QO] > 0, df[COL_QG_PCD] / df[COL_QO], 0)
    df[COL_WC] = np.where(
        (df[COL_QO] + df[COL_QW]) > 0,
        (df[COL_QW] / (df[COL_QO] + df[COL_QW])) * 100,
        0
    )

    return df.replace([np.inf, -np.inf], 0).fillna(0)


def agregar_pozo_fisico(df_base: pd.DataFrame, coord_base: pd.DataFrame) -> pd.DataFrame:
    """Agrega el nombre del pozo fisico, usando Produccion.POZO y Coord como respaldo."""
    df_out = df_base.copy()

    if COL_POZO_FISICO in df_out.columns:
        df_out["POZO_FISICO"] = df_out[COL_POZO_FISICO].astype(str).str.strip()
        sin_pozo = df_out["POZO_FISICO"].isna() | df_out["POZO_FISICO"].str.upper().isin(["", "NAN", "NONE"])
        df_out.loc[sin_pozo, "POZO_FISICO"] = df_out.loc[sin_pozo, COL_POZO].astype(str).str.strip()
    else:
        df_out["POZO_FISICO"] = df_out[COL_POZO].astype(str).str.strip()

    if coord_base.empty or COL_POZO not in coord_base.columns or COL_POZO_FISICO not in coord_base.columns:
        return df_out

    coord_pozo = (
        coord_base[[COL_POZO, COL_POZO_FISICO]]
        .dropna(subset=[COL_POZO])
        .copy()
    )
    coord_pozo[COL_POZO] = coord_pozo[COL_POZO].astype(str).str.strip()
    coord_pozo[COL_POZO_FISICO] = coord_pozo[COL_POZO_FISICO].astype(str).str.strip()
    coord_pozo = coord_pozo.drop_duplicates(subset=[COL_POZO])

    df_out = df_out.merge(
        coord_pozo,
        on=COL_POZO,
        how="left",
        suffixes=("", "_COORD")
    )

    col_coord = f"{COL_POZO_FISICO}_COORD" if COL_POZO_FISICO in df_base.columns else COL_POZO_FISICO
    if col_coord in df_out.columns:
        sin_pozo = df_out["POZO_FISICO"].isna() | df_out["POZO_FISICO"].astype(str).str.upper().isin(["", "NAN", "NONE"])
        df_out.loc[sin_pozo, "POZO_FISICO"] = df_out.loc[sin_pozo, col_coord]
        df_out = df_out.drop(columns=[col_coord])

    df_out["POZO_FISICO"] = df_out["POZO_FISICO"].fillna(df_out[COL_POZO]).astype(str).str.strip()

    return df_out


def preparar_historia_pozo_fisico(df_pozo_raw: pd.DataFrame):
    """Agrupa todas las terminaciones de un pozo fisico y calcula su historia total."""
    df_base = df_pozo_raw.copy().sort_values(COL_FECHA)

    if df_base.empty:
        return pd.DataFrame(), pd.DataFrame()

    pozo_fisico = (
        df_base["POZO_FISICO"].iloc[0]
        if "POZO_FISICO" in df_base.columns
        else df_base[COL_POZO].iloc[0]
    )

    df_base["VOL_PROD_YAC"] = (
        df_base[COL_ACEITE].fillna(0) +
        df_base[COL_AGUA].fillna(0) +
        df_base[COL_GAS].fillna(0)
    )
    df_base["VOL_INY_YAC"] = df_base[COL_INY].fillna(0)

    eventos_prod = (
        df_base[df_base["VOL_PROD_YAC"] > 0]
        .groupby(COL_YAC, as_index=False)
        .agg(
            FECHA_INICIO=(COL_FECHA, "min"),
            TERMINACIONES=(COL_POZO, lambda s: ", ".join(sorted(s.dropna().astype(str).unique())))
        )
    )
    eventos_prod["TIPO_EVENTO"] = "Producción"

    eventos_iny = (
        df_base[df_base["VOL_INY_YAC"] > 0]
        .groupby(COL_YAC, as_index=False)
        .agg(
            FECHA_INICIO=(COL_FECHA, "min"),
            TERMINACIONES=(COL_POZO, lambda s: ", ".join(sorted(s.dropna().astype(str).unique())))
        )
    )
    eventos_iny["TIPO_EVENTO"] = "Inyección"

    eventos_yac = (
        pd.concat([eventos_prod, eventos_iny], ignore_index=True)
        .sort_values(["FECHA_INICIO", "TIPO_EVENTO", COL_YAC])
        .reset_index(drop=True)
    )

    df_calc = calcular_columnas_produccion(df_base)

    def unir_unicos(serie):
        vals = [v for v in serie.dropna().astype(str).str.strip().unique() if v and v.upper() != "NAN"]
        return ", ".join(sorted(vals))

    df_hist = (
        df_calc
        .groupby(COL_FECHA, as_index=False)
        .agg(
            **{
                COL_DIAS: (COL_DIAS, "sum"),
                COL_ACEITE_BBL: (COL_ACEITE_BBL, "sum"),
                COL_AGUA_BBL: (COL_AGUA_BBL, "sum"),
                COL_GAS_PC: (COL_GAS_PC, "sum"),
                COL_INY_BBL: (COL_INY_BBL, "sum"),
                COL_QO: (COL_QO, "sum"),
                COL_QW: (COL_QW, "sum"),
                COL_QIN: (COL_QIN, "sum"),
                COL_QG_PCD: (COL_QG_PCD, "sum"),
                COL_QG: (COL_QG, "sum"),
                COL_YAC: (COL_YAC, unir_unicos),
                COL_POZO: (COL_POZO, unir_unicos),
                COL_CONTA: (COL_CONTA, unir_unicos),
            }
        )
        .sort_values(COL_FECHA)
    )

    fechas_completas = pd.DataFrame({
        COL_FECHA: pd.date_range(
            start=df_hist[COL_FECHA].min(),
            end=df_hist[COL_FECHA].max(),
            freq="MS"
        )
    })
    df_hist = fechas_completas.merge(df_hist, on=COL_FECHA, how="left")

    for col in [
        COL_DIAS, COL_ACEITE_BBL, COL_AGUA_BBL, COL_GAS_PC, COL_INY_BBL,
        COL_QO, COL_QW, COL_QIN, COL_QG_PCD, COL_QG
    ]:
        df_hist[col] = df_hist[col].fillna(0)

    for col in [COL_YAC, COL_POZO, COL_CONTA]:
        df_hist[col] = df_hist[col].fillna("")

    df_hist[COL_NP] = df_hist[COL_ACEITE_BBL].cumsum() / 1000.0
    df_hist[COL_WP] = df_hist[COL_AGUA_BBL].cumsum() / 1000.0
    df_hist[COL_GP] = df_hist[COL_GAS_PC].cumsum() / 1_000_000.0
    df_hist[COL_WINJ] = df_hist[COL_INY_BBL].cumsum() / 1000.0
    df_hist[COL_RGA] = np.where(df_hist[COL_QO] > 0, df_hist[COL_QG_PCD] / df_hist[COL_QO], 0)
    df_hist[COL_WC] = np.where(
        (df_hist[COL_QO] + df_hist[COL_QW]) > 0,
        (df_hist[COL_QW] / (df_hist[COL_QO] + df_hist[COL_QW])) * 100,
        0
    )
    df_hist[COL_FECHA_FILTRO] = df_hist[COL_FECHA]
    df_hist["POZO_FISICO"] = pozo_fisico

    return df_hist.replace([np.inf, -np.inf], 0).fillna(0), eventos_yac


def preparar_inyeccion_por_yacimiento(df_pozo_raw: pd.DataFrame) -> pd.DataFrame:
    """Calcula Qiny y Winj por yacimiento para el pozo/terminacion seleccionado."""
    columnas_salida = [COL_YAC, COL_FECHA, COL_INY_BBL, COL_QIN, COL_WINJ]

    if df_pozo_raw.empty:
        return pd.DataFrame(columns=columnas_salida)

    df_base = df_pozo_raw.copy().sort_values([COL_YAC, COL_FECHA])
    df_base[COL_INY] = pd.to_numeric(df_base[COL_INY], errors="coerce").fillna(0)
    df_base[COL_DIAS] = pd.to_numeric(df_base[COL_DIAS], errors="coerce").fillna(0)
    df_iny = df_base[df_base[COL_INY] > 0].copy()

    if df_iny.empty:
        return pd.DataFrame(columns=columnas_salida)

    df_iny[COL_INY_BBL] = df_iny[COL_INY] * M3_A_BBL
    df_iny[COL_QIN] = calcular_gasto_inyeccion(df_iny).replace([np.inf, -np.inf], np.nan).fillna(0)

    df_iny_yac = (
        df_iny
        .groupby([COL_YAC, COL_FECHA], as_index=False)
        .agg(
            **{
                COL_INY_BBL: (COL_INY_BBL, "sum"),
                COL_QIN: (COL_QIN, "sum")
            }
        )
        .sort_values([COL_YAC, COL_FECHA])
    )
    df_iny_yac[COL_WINJ] = df_iny_yac.groupby(COL_YAC)[COL_INY_BBL].cumsum() / 1000.0

    fechas_completas = pd.DataFrame({
        COL_FECHA: pd.date_range(
            start=df_base[COL_FECHA].min(),
            end=df_base[COL_FECHA].max(),
            freq="MS"
        )
    })

    salida = []
    for yac, datos_yac in df_iny_yac.groupby(COL_YAC):
        datos_yac = datos_yac.sort_values(COL_FECHA).copy()
        completo_yac = fechas_completas.merge(datos_yac, on=COL_FECHA, how="left")
        completo_yac[COL_YAC] = yac
        completo_yac[COL_INY_BBL] = completo_yac[COL_INY_BBL].fillna(0)
        completo_yac[COL_WINJ] = completo_yac[COL_INY_BBL].cumsum() / 1000.0
        completo_yac.loc[completo_yac[COL_WINJ] <= 0, COL_WINJ] = np.nan
        completo_yac.loc[completo_yac[COL_INY_BBL] <= 0, COL_QIN] = np.nan
        salida.append(completo_yac)

    if not salida:
        return pd.DataFrame(columns=columnas_salida)

    return pd.concat(salida, ignore_index=True)


#Operacion Campo
@st.cache_data(show_spinner="Cargando datos de operación...")
def load_operacion() -> pd.DataFrame:
    op = load_table(TABLA_OPERACION)
    op = op.loc[:, ~op.columns.astype(str).str.startswith("Unnamed")]
    op = normalizar_columnas(op)

    cols_req = [
        "FECHA",
        "ACEITE (BLS)",
        "AGUA INYECTADA (BLS)",
        "GAS PRODUCIDO (MMPC)",
        "GAS A CPG ARENQUE (MMPC)",
        "VENTEO (MMPC)",
        "AUTOCONSUMO (MMPC)",
        "QUEMA BATERIA TC",
        "QUEMA EC T3",
        "GAS QUEMA (MMPC)"
    ]

    for c in cols_req:
        if c not in op.columns:
            st.error(f"No existe la columna '{c}' en la tabla Operacion.")
            st.write(op.columns.tolist())
            return pd.DataFrame()

    op["FECHA"] = convertir_fechas(op["FECHA"])

    for c in cols_req:
        if c != "FECHA":
            op[c] = pd.to_numeric(op[c], errors="coerce").fillna(0)

    op = op.dropna(subset=["FECHA"])
    op = op.sort_values("FECHA").reset_index(drop=True)

    return op

#Gráficos Operación Campo
def operacion_campo():

    st.markdown(
        "<div class='section-title'>Operación del campo</div>",
        unsafe_allow_html=True
    )

    alta_operacion()   

    op = load_operacion()

    if op.empty:
        st.warning("No hay datos en la tabla Operacion.")
        return

    min_date = op["FECHA"].min().date()
    max_date = op["FECHA"].max().date()

    rango = st.date_input(
        "Rango de fechas operación",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key="rango_operacion"
    )

    if isinstance(rango, tuple) and len(rango) == 2:
        f_ini = pd.to_datetime(rango[0]).normalize()
        f_fin = pd.to_datetime(rango[1]).normalize()

        op = op[
            (op["FECHA"] >= f_ini) &
            (op["FECHA"] <= f_fin)
        ].copy()

    if op.empty:
        st.warning("No hay datos para el rango seleccionado.")
        return

    # =====================================================
    # GRÁFICO 1: ACEITE Y AGUA INYECTADA
    # =====================================================
    fig1 = make_subplots(specs=[[{"secondary_y": True}]])

    fig1.add_trace(
        go.Bar(
            x=op["FECHA"],
            y=op["ACEITE (BLS)"],
            name="Aceite producido (bls)",
            text=op["ACEITE (BLS)"].round(0),
            textposition="outside",
            textfont=dict(size=10,color="green"),
            marker=dict(
                color="#00A65A",
                line=dict(color="black", width=1)
            ),
            opacity=0.85
        ),
        secondary_y=False
    )

    fig1.add_trace(
    go.Scatter(
        x=op["FECHA"],
        y=op["AGUA INYECTADA (BLS)"],
        mode="lines+markers+text",
        text=op["AGUA INYECTADA (BLS)"].round(0),
        textposition="bottom center",
        textfont=dict(size=10,color="blue"),
        name="Agua inyectada (bls)",
        line=dict(
            color="blue",
            width=3
        ),
        marker=dict(
            color="blue",
            size=1
        )
    ),
    secondary_y=True
    )

    fig1.update_layout(
        title="<b>Producción de aceite y agua inyectada</b>",
        template="plotly_white",
        height=600,
        barmode="group",
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig1.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig1.update_yaxes(
        title_text="Aceite producido (bls)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        
        linecolor="black"
    )

    fig1.update_yaxes(
        title_text="Agua inyectada (bls)",
        secondary_y=True,
        showgrid=False,
        showline=True,
        linewidth=1,
        rangemode="tozero",
        linecolor="black"
    )

    st.plotly_chart(fig1, use_container_width=True)

    # =====================================================
    # GRÁFICO 2: GAS PRODUCIDO, CPG Y GAS QUEMA
    # =====================================================
    fig2 = make_subplots(specs=[[{"secondary_y": True}]])

    # Gas producido (barras)
    fig2.add_trace(
        go.Bar(
            x=op["FECHA"],
            y=op["GAS PRODUCIDO (MMPC)"],
            name="Gas producido",
            text=op["GAS PRODUCIDO (MMPC)"].round(3),
            textposition="outside",
            textfont=dict(size=9),
            marker=dict(
                color="#C0392B",
                line=dict(color="black", width=1)
            ),
            opacity=0.75
        ),
        
    )

    # Gas a CPG Arenque
    fig2.add_trace(
        go.Scatter(
            x=op["FECHA"],
            y=op["GAS A CPG ARENQUE (MMPC)"],
            mode="lines+markers+text",
            name="Gas a CPG Arenque",
            text=op["GAS A CPG ARENQUE (MMPC)"].round(3),
            textposition="bottom center",
            textfont=dict(size=10,color="black"),
            line=dict(
                color="#7B241C",
                width=3
            ),
            marker=dict(
                size=3,
                color="#7B241C"
            )
        ),
        
    )

    # Gas Quema
    fig2.add_trace(
        go.Scatter(
            x=op["FECHA"],
            y=op["GAS QUEMA (MMPC)"],
            mode="lines+markers+text",
            name="Gas Quema",
            text=op["GAS QUEMA (MMPC)"].round(3),
            textfont=dict(size=10,color="black"),
            textposition="top center",
            line=dict(
                color="#FF0000",
                width=3
            ),
            marker=dict(
                size=3,
                color="#FF0000"
            )
        ),
        
    )

    fig2.update_layout(
        title="<b>Gas producido, gas enviado a CPG y gas quemado</b>",
        template="plotly_white",
        height=600,
        hovermode="x unified",

        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(
                size=13,
                color="black",
                family="Arial Black"
            )
        ),

        font=dict(
            size=14,
            color="black",
            family="Arial Black"
        ),

        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig2.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig2.update_yaxes(
        title_text="Gas producido (MMPC)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig2.update_yaxes(
        title_text="Gas enviado / quemado (MMPC)",
        secondary_y=True,
        showgrid=False,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    st.plotly_chart(fig2, use_container_width=True)

    fig3 = make_subplots(specs=[[{"secondary_y": True}]])

    # Venteo
    fig3.add_trace(
        go.Scatter(
            x=op["FECHA"],
            y=op["VENTEO (MMPC)"],
            name="Venteo",
            text=op["VENTEO (MMPC)"].round(1),
            textposition="bottom center",
            marker=dict(
                color="#C0392B",
                line=dict(color="black", width=1)
            ),
            opacity=0.75
        ),
        
    )

    # Autoconsumo
    fig3.add_trace(
        go.Scatter(
            x=op["FECHA"],
            y=op["AUTOCONSUMO (MMPC)"],
            mode="lines+markers",
            name="Autoconsumo",
            text=op["AUTOCONSUMO (MMPC)"].round(1),
            textposition="bottom center",
            line=dict(
                color="#7B241C",
                width=3
            ),
            marker=dict(
                size=3,
                color="#7B241C"
            )
        ),
        
    )

    fig3.add_trace(
    go.Bar(
        x=op["FECHA"],
        y=op["QUEMA BATERIA TC"],
        name="Quema Batería TC",
        marker=dict(
            color="orange",
            line=dict(
                color="black",
                width=1
            )
        ),
        opacity=0.8
    )
    )

    #Quema EC
    fig3.add_trace(
        go.Scatter(
            x=op["FECHA"],
            y=op["QUEMA EC T3"],
            mode="lines+markers",
            name="Quema EC T3",
            line=dict(
                color="#FF0000",
                width=3
            ),
            marker=dict(
                size=3,
                color="#FF0000"
            )
        ),
        
    )

    fig3.update_layout(
        title="<b>Venteo, Autoconsumo, Quema Batería TC y Quema EC T3</b>",
        template="plotly_white",
        height=600,
        hovermode="x unified",

        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(
                size=13,
                color="black",
                family="Arial Black"
            )
        ),

        font=dict(
            size=14,
            color="black",
            family="Arial Black"
        ),

        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig3.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig3.update_yaxes(
        title_text="Gas (MMPC)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig3.update_yaxes(
        title_text="Gas (MMPC)",
        secondary_y=True,
        showgrid=False,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    st.plotly_chart(fig3, use_container_width=True)

@st.cache_data(show_spinner="Calculando producción...")
def load_prod_calc():
    df_base = load_data()
    return calcular_columnas_produccion(df_base.copy())


@st.cache_data(show_spinner="Preparando acumuladas para mapa...")
def preparar_acumuladas_mapa(fecha_corte=None):

    prod = load_prod_calc().copy()
    if fecha_corte is not None:
        limite = pd.Timestamp(fecha_corte).to_period("M").to_timestamp() + pd.offsets.MonthEnd(0)
        prod = prod.loc[prod[COL_FECHA] <= limite].copy()

    # Mes normalizado por pozo, con la misma logica del modulo de campanas.
    # Se usan todos los registros reales de Produccion, no el periodo del mapa.
    prod = prod.sort_values([COL_POZO, COL_FECHA]).copy()
    prod["MES_PROD_MAPA"] = prod.groupby(COL_POZO).cumcount() + 1
    inicio_aceite = prod[COL_FECHA].where(prod[COL_ACEITE_BBL] > 0).groupby(prod[COL_POZO]).transform("min")
    mes_aceite = ((prod[COL_FECHA].dt.year - inicio_aceite.dt.year) * 12
                  + prod[COL_FECHA].dt.month - inicio_aceite.dt.month)
    prod["ACEITE_12M_BLS"] = prod[COL_ACEITE_BBL].where(mes_aceite.between(0, 11), 0)
    prod["ACEITE_24M_BLS"] = prod[COL_ACEITE_BBL].where(mes_aceite.between(0, 23), 0)
    prod["ACEITE_60M_BLS"] = prod[COL_ACEITE_BBL].where(prod["MES_PROD_MAPA"] <= 60, 0)
    prod["ACEITE_60M_CAL_BLS"] = prod[COL_ACEITE_BBL].where(mes_aceite.between(0, 59), 0)

    prod["MES_OPERANDO"] = np.where(
        (prod[COL_QO] > 0) | (prod[COL_QW] > 0) | (prod[COL_QG] > 0),
        1,
        0
    )

    acum = (
        prod.groupby(COL_POZO, as_index=False)
        .agg(
            NP_BLS=(COL_ACEITE_BBL, "sum"),
            WP_BLS=(COL_AGUA_BBL, "sum"),
            GP_PC=(COL_GAS_PC, "sum"),
            WINJ_BLS=(COL_INY_BBL, "sum"),
            NP_12M_BLS=("ACEITE_12M_BLS", "sum"),
            NP_24M_BLS=("ACEITE_24M_BLS", "sum"),
            NP_60M_BLS=("ACEITE_60M_BLS", "sum"),
            NP_60M_CAL_BLS=("ACEITE_60M_CAL_BLS", "sum"),
            MESES_OPERANDO=("MES_OPERANDO", "sum")
        )
    )

    acum["NP_NORM_MB"] = np.where(
        acum["MESES_OPERANDO"] > 0,
        (acum["NP_BLS"] / 1000) / acum["MESES_OPERANDO"],
        0
    )

    return acum

@st.cache_data(ttl=300, show_spinner="Preparando últimos datos para Screening...")
def preparar_base_screening_cache(db_version, modelo_version=5):
    from screening_pozos import preparar_base_screening
    prod = load_prod_calc()
    co = load_coord()
    columnas = [COL_POZO, COL_YAC, COL_FECHA, COL_ACEITE, COL_AGUA, COL_GAS, COL_INY,
                COL_QO, COL_QW, COL_QG_PCD, COL_RGA]
    if COL_POZO_FISICO in prod:
        columnas.append(COL_POZO_FISICO)
    prod = agregar_pozo_fisico(prod[columnas], co)
    return preparar_base_screening(prod, preparar_acumuladas_mapa(), load_estado_pozos(por_yacimiento=True), co)


@st.cache_data(ttl=300, show_spinner=False)
def preparar_resumen_screening(db_version, modelo_version=4):
    from screening_pozos import actualizar_muestras_screening
    return actualizar_muestras_screening(
        preparar_base_screening_cache(db_version), load_muestreos_agua()
    )


@st.cache_data(ttl=300, show_spinner="Cargando trayectorias de producción...")
def preparar_historia_screening_cache(db_version, yacimiento, pozos, modelo_version=5):
    from screening_pozos import preparar_historia_wor
    prod = load_prod_calc()
    prod = prod.loc[prod[COL_YAC].astype(str).str.strip().str.upper().eq(yacimiento)]
    columnas = [COL_POZO, COL_YAC, COL_FECHA, COL_NP, COL_QO, COL_QW, COL_INY]
    if COL_POZO_FISICO in prod:
        columnas.append(COL_POZO_FISICO)
    prod = agregar_pozo_fisico(prod[columnas], load_coord())
    prod = prod.loc[prod["POZO_FISICO"].astype(str).str.strip().str.upper().isin(pozos)]
    return preparar_historia_wor(prod)


@st.cache_data(show_spinner=False)
def preparar_datos_graficas_animadas_cache(pozo_sel, yac_mapa):
    if not pozo_sel:
        return pd.DataFrame(), pd.DataFrame()

    prod_pozo_raw = load_data().copy()
    prod_pozo_raw[COL_POZO] = prod_pozo_raw[COL_POZO].astype(str).str.strip()
    prod_pozo_raw[COL_FECHA] = pd.to_datetime(prod_pozo_raw[COL_FECHA], errors="coerce")
    prod_pozo_raw = prod_pozo_raw.dropna(subset=[COL_FECHA]).copy()
    prod_pozo_raw = prod_pozo_raw[
        prod_pozo_raw[COL_POZO] == str(pozo_sel).strip()
    ].copy()

    if yac_mapa != "Todos" and COL_YAC in prod_pozo_raw.columns:
        prod_pozo_raw = prod_pozo_raw[
            prod_pozo_raw[COL_YAC].astype(str) == str(yac_mapa)
        ].copy()

    if not prod_pozo_raw.empty:
        prod_pozo_raw = completar_fechas_pozo(prod_pozo_raw)
        prod_pozo = calcular_columnas_produccion(prod_pozo_raw)
        prod_pozo[COL_POZO] = prod_pozo[COL_POZO].astype(str).str.strip()
        prod_pozo[COL_FECHA] = pd.to_datetime(prod_pozo[COL_FECHA], errors="coerce")
        prod_pozo = prod_pozo.dropna(subset=[COL_FECHA]).sort_values(COL_FECHA)
    else:
        prod_pozo = pd.DataFrame()

    pres_pozo = load_presiones()
    if not pres_pozo.empty:
        pres_pozo["TERMINACION"] = pres_pozo["TERMINACION"].astype(str).str.strip()
        pres_pozo["POZO"] = pres_pozo["POZO"].astype(str).str.strip()
        pres_pozo = pres_pozo[
            (pres_pozo["TERMINACION"] == str(pozo_sel).strip()) |
            (pres_pozo["POZO"] == str(pozo_sel).strip())
        ].copy()

        if yac_mapa != "Todos" and "YACIMIENTO" in pres_pozo.columns:
            pres_pozo = pres_pozo[
                pres_pozo["YACIMIENTO"].astype(str) == str(yac_mapa)
            ].copy()

        pres_pozo["FECHA"] = pd.to_datetime(pres_pozo["FECHA"], errors="coerce")
        pres_pozo["PRESION"] = pd.to_numeric(pres_pozo["PRESION"], errors="coerce")
        pres_pozo = pres_pozo.dropna(subset=["FECHA", "PRESION"]).sort_values("FECHA")

    return prod_pozo, pres_pozo

@st.cache_data(show_spinner=False)
def load_contorno_asignacion():

    contorno = load_table(TABLA_CONTORNO)
    asignacion = load_table(TABLA_ASIGNACION)

    contorno = contorno.loc[:, ~contorno.columns.astype(str).str.startswith("Unnamed")]
    asignacion = asignacion.loc[:, ~asignacion.columns.astype(str).str.startswith("Unnamed")]

    contorno = normalizar_columnas(contorno)
    asignacion = normalizar_columnas(asignacion)

    return contorno, asignacion

@st.cache_data(show_spinner="Cargando base de datos...")
def load_data(cache_version=None, conservar_nulos=False) -> pd.DataFrame:
    """
    Carga la base original sin completar fechas.
    El visualizador trabaja solamente con los registros reales de SQLite.
    """
    with sqlite3.connect(ruta_db) as conn:
        df = pd.read_sql_query(f'SELECT * FROM "{TABLA_PROD}"', conn)

    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
    df = normalizar_columnas(df)

    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(
            "Faltan columnas requeridas en la base: "
            f"{missing}. La tabla debe tener: Terminacion, Fecha, Yacimiento, Conta, Dias, Aceite, Gas, Agua."
        )

    cols_carga = REQUIRED_COLS + [c for c in OPTIONAL_COLS if c in df.columns]
    df = df[cols_carga].copy()

    # Limpieza básica
    df[COL_POZO] = df[COL_POZO].astype(str).str.strip()
    if COL_POZO_FISICO in df.columns:
        df[COL_POZO_FISICO] = df[COL_POZO_FISICO].astype(str).str.strip()
    df[COL_YAC] = df[COL_YAC].astype(str).str.strip()
    df[COL_CONTA] = df[COL_CONTA].astype(str).str.strip()

    df[COL_FECHA] = convertir_fechas(df[COL_FECHA])
    df = df.dropna(subset=[COL_POZO, COL_FECHA])
    df = df[df[COL_POZO].str.upper().ne("NAN")]
    df[COL_FECHA] = df[COL_FECHA].dt.normalize()
    df[COL_FECHA_FILTRO] = df[COL_FECHA]

    for col in [COL_DIAS, COL_ACEITE, COL_GAS, COL_AGUA, COL_INY]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if not conservar_nulos:
            df[col] = df[col].fillna(0)

    # No se completa ni se inventa ninguna fecha.
    df = df.sort_values([COL_POZO, COL_FECHA]).reset_index(drop=True)

    return df

@st.cache_data(show_spinner="Cargando coordenadas...")
def load_coord() -> pd.DataFrame:
    """Carga la tabla Coord para el mapa de burbujas."""
    with sqlite3.connect(ruta_db) as conn:
        coord = pd.read_sql_query(f'SELECT * FROM "{TABLA_COORD}"', conn)

    coord = coord.loc[:, ~coord.columns.astype(str).str.startswith("Unnamed")]
    coord = normalizar_columnas(coord)

    #for c in ["CIMA X UTM", "CIMA Y UTM", "RADIO DRENE"]:
    #    if c in coord.columns:
    #        coord[c] = pd.to_numeric(coord[c], errors="coerce")

    for c in [
        "CIMA X UTM", "CIMA Y UTM",
        "FONDO X UTM", "FONDO Y UTM",
        "RADIO DRENE"
    ]:
        if c in coord.columns:
            coord[c] = pd.to_numeric(coord[c], errors="coerce")

    if COL_POZO in coord.columns:
        coord[COL_POZO] = coord[COL_POZO].astype(str).str.strip()
    if COL_YAC in coord.columns:
        coord[COL_YAC] = coord[COL_YAC].astype(str).str.strip()
    if "POZO" in coord.columns:
        coord["POZO"] = coord["POZO"].astype(str).str.strip()

    return coord

@st.cache_data(show_spinner="Cargando listado de pozos...")
def load_listado() -> pd.DataFrame:
    """Carga la tabla Listado para mapas por yacimiento cuando se requiere usar cimas del listado."""
    with sqlite3.connect(ruta_db) as conn:
        listado = pd.read_sql_query(f'SELECT * FROM "{TABLA_LISTADO}"', conn)

    listado = listado.loc[:, ~listado.columns.astype(str).str.startswith("Unnamed")]
    listado = normalizar_columnas(listado)

    for c in [
        "CIMA X UTM", "CIMA Y UTM",
        "FONDO X UTM", "FONDO Y UTM",
        "RADIO DRENE"
    ]:
        if c in listado.columns:
            listado[c] = pd.to_numeric(listado[c], errors="coerce")

    if COL_POZO in listado.columns:
        listado[COL_POZO] = listado[COL_POZO].astype(str).str.strip()
    if COL_YAC in listado.columns:
        listado[COL_YAC] = listado[COL_YAC].astype(str).str.strip()
    if "POZO" in listado.columns:
        listado["POZO"] = listado["POZO"].astype(str).str.strip()

    return listado

#Aqui van los pozos historicos del campo del 2011 al 2020
@st.cache_data(show_spinner="Cargando pozos perforados históricos...")
def load_term_perforados() -> pd.DataFrame:
    term = load_table(TABLA_TERM)
    term = term.loc[:, ~term.columns.astype(str).str.startswith("Unnamed")]
    term = normalizar_columnas(term)

    # Si TERMINACION no viene como encabezado, usa la segunda columna
    if COL_POZO not in term.columns:
        segunda_col = term.columns[1]
        term = term.rename(columns={segunda_col: COL_POZO})

    term[COL_POZO] = term[COL_POZO].astype(str).str.strip()

    # Detectar año si existe
    col_anio = None
    for c in ["AÑO", "ANO", "YEAR"]:
        if c in term.columns:
            col_anio = c
            break

    if col_anio:
        term[col_anio] = pd.to_numeric(term[col_anio], errors="coerce")
        term = term[(term[col_anio] >= 2011) & (term[col_anio] <= 2020)]

    elif COL_FECHA in term.columns:
        term[COL_FECHA] = convertir_fechas(term[COL_FECHA])
        term = term[
            (term[COL_FECHA].dt.year >= 2011) &
            (term[COL_FECHA].dt.year <= 2020)
        ]

    term = term[[COL_POZO]].dropna().drop_duplicates()
    term["PERFORADO_TERM"] = "Sí"

    return term

@st.cache_data(show_spinner="Cargando campañas 2011-2020 para el mapa...")
def load_pozos_campanas_mapa() -> pd.DataFrame:
    """Devuelve los 169 pozos y su yacimiento directamente desde TERM."""
    term = normalizar_columnas(load_table(TABLA_TERM))
    term = term.loc[:, ~term.columns.astype(str).str.startswith("Unnamed")]

    if COL_POZO_FISICO not in term.columns:
        return pd.DataFrame(columns=[COL_POZO_FISICO, COL_POZO, COL_YAC, "CAMPANA_ANIO", "QOI_CAMPANA"])

    col_anio = next((c for c in ["AÑO", "ANO", "YEAR"] if c in term.columns), None)
    if col_anio:
        anio = pd.to_numeric(term[col_anio], errors="coerce")
        term = term[anio.between(2011, 2020)].copy()
        term["CAMPANA_ANIO"] = anio.loc[term.index].astype("Int64")
    elif COL_FECHA in term.columns:
        fecha = convertir_fechas(term[COL_FECHA])
        term = term[fecha.dt.year.between(2011, 2020)].copy()
        term["CAMPANA_ANIO"] = fecha.loc[term.index].dt.year.astype("Int64")
    else:
        term["CAMPANA_ANIO"] = pd.NA

    term[COL_POZO_FISICO] = term[COL_POZO_FISICO].astype(str).str.strip()
    if COL_POZO in term.columns:
        term[COL_POZO] = term[COL_POZO].astype(str).str.strip()
    else:
        term[COL_POZO] = ""
    if COL_YAC in term.columns:
        term[COL_YAC] = term[COL_YAC].astype(str).str.strip().str.upper()
    else:
        term[COL_YAC] = ""
    term["QOI_CAMPANA"] = pd.to_numeric(term["QOI"], errors="coerce") if "QOI" in term.columns else np.nan
    return term[[COL_POZO_FISICO, COL_POZO, COL_YAC, "CAMPANA_ANIO", "QOI_CAMPANA"]].dropna(subset=[COL_POZO_FISICO]).drop_duplicates(subset=[COL_POZO_FISICO])

@st.cache_data(show_spinner="Cargando RMA con Qoi para el mapa...")
def load_pozos_rma_qoi_mapa() -> pd.DataFrame:
    """Devuelve pozos RMA con Qoi informado y el yacimiento de la intervención."""
    rma = normalizar_columnas(load_table(TABLA_RMA))
    rma = rma.loc[:, ~rma.columns.astype(str).str.startswith("Unnamed")]
    if COL_POZO_FISICO not in rma.columns or "QOI" not in rma.columns:
        return pd.DataFrame(columns=[COL_POZO_FISICO, COL_YAC, "QOI_RMA_MAPA"])

    col_yac_rma = "YACIMIENTO RMA" if "YACIMIENTO RMA" in rma.columns else COL_YAC
    rma["QOI_RMA_MAPA"] = pd.to_numeric(rma["QOI"], errors="coerce")
    rma = rma[rma["QOI_RMA_MAPA"].notna()].copy()
    rma[COL_POZO_FISICO] = rma[COL_POZO_FISICO].astype(str).str.strip()
    rma[COL_YAC] = rma[col_yac_rma].astype(str).str.strip().str.upper()
    if COL_FECHA in rma.columns:
        rma["_FECHA_RMA_MAPA"] = convertir_fechas(rma[COL_FECHA])
        rma = rma.sort_values("_FECHA_RMA_MAPA")
    return (
        rma[[COL_POZO_FISICO, COL_YAC, "QOI_RMA_MAPA"]]
        .dropna(subset=[COL_POZO_FISICO])
        .drop_duplicates(subset=[COL_POZO_FISICO], keep="last")
    )

@st.cache_data(show_spinner="Cargando localizaciones...")
def load_localizaciones() -> pd.DataFrame:
    try:
        loc = load_table(TABLA_LOCALIZACIONES)
    except Exception as exc:
        st.warning(f"No se pudo cargar la tabla Localizaciones: {exc}")
        return pd.DataFrame()

    loc = loc.loc[:, ~loc.columns.astype(str).str.startswith("Unnamed")]
    loc = normalizar_columnas(loc)

    cols_req = ["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA", "FONDO X", "FONDO Y"]
    faltantes = [c for c in cols_req if c not in loc.columns]
    if faltantes:
        st.warning(
            "Faltan columnas en Localizaciones: "
            f"{faltantes}. Columnas leidas: {loc.columns.tolist()}"
        )
        return pd.DataFrame()

    loc = loc.copy()
    for col in ["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA"]:
        loc[col] = loc[col].astype(str).str.strip()

    loc["CATEGORIA"] = loc["CATEGORIA"].str.upper()
    loc["FONDO X"] = pd.to_numeric(loc["FONDO X"], errors="coerce")
    loc["FONDO Y"] = pd.to_numeric(loc["FONDO Y"], errors="coerce")
    if "ANO" in loc.columns:
        loc["ANO"] = pd.to_numeric(loc["ANO"], errors="coerce").astype("Int64")
    else:
        loc["ANO"] = pd.Series(pd.NA, index=loc.index, dtype="Int64")
    loc = loc.dropna(subset=["POZO", "YACIMIENTO", "FONDO X", "FONDO Y"]).copy()

    if "COLUMNA 1" in loc.columns:
        loc["COLUMNA 1"] = loc["COLUMNA 1"].astype(str).str.strip()
    else:
        loc["COLUMNA 1"] = ""

    return loc.reset_index(drop=True)

@st.cache_data(show_spinner="Cargando instalaciones...")
def load_instalaciones_gis() -> pd.DataFrame:
    try:
        insta = load_table(TABLA_INSTA)
    except Exception as exc:
        st.warning(f"No se pudo cargar la tabla Instalaciones: {exc}")
        return pd.DataFrame()

    insta = insta.loc[:, ~insta.columns.astype(str).str.startswith("Unnamed")]
    insta = normalizar_columnas(insta)

    col_lon = "LON" if "LON" in insta.columns else "LONG"
    cols_req = ["ALIAS", "INSTALACION", "LAT", col_lon]
    faltantes = [c for c in cols_req if c not in insta.columns]
    if faltantes:
        st.warning(
            "Faltan columnas en Instalaciones: "
            f"{faltantes}. Columnas leidas: {insta.columns.tolist()}"
        )
        return pd.DataFrame()

    insta = insta.copy()
    insta["ALIAS"] = insta["ALIAS"].astype(str).str.strip()
    insta["INSTALACION"] = insta["INSTALACION"].astype(str).str.strip().str.upper()
    insta["INSTALACION"] = insta["INSTALACION"].map(
        lambda v: "".join(
            c for c in unicodedata.normalize("NFKD", str(v))
            if not unicodedata.combining(c)
        )
    )
    insta["LAT"] = pd.to_numeric(insta["LAT"], errors="coerce")
    insta["LON"] = pd.to_numeric(insta[col_lon], errors="coerce")

    if "CAMPO" in insta.columns:
        insta["CAMPO"] = insta["CAMPO"].astype(str).str.strip()
    else:
        insta["CAMPO"] = ""

    insta = insta.dropna(subset=["ALIAS", "INSTALACION", "LAT", "LON"]).copy()
    insta = insta[
        ~insta["ALIAS"].astype(str).str.upper().isin(["", "NAN", "NONE"])
    ].copy()

    return insta.reset_index(drop=True)

@st.cache_data(show_spinner="Cargando pozos intervenidos RMA...")
def load_rma_intervenidos() -> pd.DataFrame:
    rma = load_table(TABLA_RMA)
    rma = rma.loc[:, ~rma.columns.astype(str).str.startswith("Unnamed")]
    rma = normalizar_columnas(rma)

    if COL_POZO not in rma.columns:
        segunda_col = rma.columns[1]
        rma = rma.rename(columns={segunda_col: COL_POZO})

    rma[COL_POZO] = rma[COL_POZO].astype(str).str.strip()

    rma = rma[[COL_POZO]].dropna().drop_duplicates()
    rma["POZO_RMA"] = "Sí"

    return rma

def load_presiones() -> pd.DataFrame:
    # La version cambia al recargar o editar la base, sin reiniciar Streamlit.
    version = Path(ruta_db).stat()
    return _load_presiones_versionada(str(Path(ruta_db).resolve()),
                                     version.st_mtime_ns, version.st_size)


@st.cache_data(show_spinner="Cargando presiones...")
def _load_presiones_versionada(archivo_db, db_version, db_size) -> pd.DataFrame:
    # Lectura directa: load_table conserva una cache independiente de la version.
    with sqlite3.connect(archivo_db) as conn:
        pres = pd.read_sql_query(f'SELECT * FROM "{TABLA_PRESIONES}"', conn)
    pres = pres.loc[:, ~pres.columns.astype(str).str.startswith("Unnamed")]
    pres = normalizar_columnas(pres)

    cols_req = ["TERMINACION", "POZO", "YACIMIENTO", "FECHA", "TEMPERATURA", "PRESION"]

    for c in cols_req:
        if c not in pres.columns:
            st.error(f"No existe la columna '{c}' en la tabla Presiones.")
            st.write(pres.columns.tolist())
            return pd.DataFrame()

    pres["TERMINACION"] = pres["TERMINACION"].astype(str).str.strip()
    pres["POZO"] = pres["POZO"].astype(str).str.strip()
    pres["YACIMIENTO"] = pres["YACIMIENTO"].astype(str).str.strip()

    pres["FECHA"] = convertir_fechas(pres["FECHA"])
    pres["TEMPERATURA"] = pd.to_numeric(pres["TEMPERATURA"], errors="coerce")
    pres["PRESION"] = pd.to_numeric(pres["PRESION"], errors="coerce")

    pres = pres.dropna(subset=["TERMINACION", "POZO", "YACIMIENTO", "FECHA", "PRESION"])

    return pres

@st.cache_data(ttl=CACHE_TTL_ARCHIVOS_DINAMICOS, show_spinner=False)
def load_muestreos_agua(cache_version=20261013) -> pd.DataFrame:
    from datetime import time

    def clave_columna(value):
        s=unicodedata.normalize("NFKD",str(value).upper())
        s="".join(c for c in s if not unicodedata.combining(c))
        return re.sub(r"\s+"," ",re.sub(r"[^A-Z0-9%]+"," ",s)).strip()

    def fechas_reales(serie):
        """Fechas ISO, mexicanas y serial Excel; rechaza horas aisladas."""
        def convertir(v):
            if pd.isna(v) or isinstance(v,time): return pd.NaT
            if isinstance(v,(float,int,np.number)):
                return pd.Timestamp("1899-12-30")+pd.Timedelta(days=float(v)) if 20000 <= float(v) <= 80000 else pd.NaT
            texto=str(v).strip()
            if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?",texto):return pd.NaT
            if not re.search(r"\d{4}",texto):return pd.NaT
            return pd.to_datetime(v,errors="coerce",dayfirst=bool(re.match(r"\d{1,2}/",texto)))
        return pd.to_datetime(serie.map(convertir),errors="coerce")

    def preparar_muestreos(raw):
        """Fecha de Muestra tiene prioridad: Fecha Muestreo puede contener solo hora."""
        d=raw.copy(); cols={clave_columna(c):c for c in d.columns}
        salida=pd.DataFrame(index=d.index)
        for destino,opciones in {
            "TERMINACION":["TERMINACION"],"POZO":["POZO"],"YACIMIENTO":["YACIMIENTO"],
            "% AGUA LAB":["% AGUA LAB","AGUA LAB %","RESULTADO LAB AGUA %","RESULTADO LAB AGUA","AGUA %"],
        }.items():
            col=next((cols[k] for k in opciones if k in cols),None)
            salida[destino]=d[col] if col is not None else np.nan
        fecha=pd.Series(pd.NaT,index=d.index,dtype="datetime64[ns]")
        for k in ["FECHA DE MUESTRA","FECHA MUESTRA","FECHA DE MUESTREO","FECHA MUESTREO"]:
            if k in cols:fecha=fecha.fillna(fechas_reales(d[cols[k]]))
        salida["FECHA MUESTREO"]=fecha
        salida["% AGUA LAB"]=pd.to_numeric(salida["% AGUA LAB"],errors="coerce")
        salida=salida[salida["% AGUA LAB"].between(0,100)].dropna(subset=["TERMINACION","FECHA MUESTREO"])
        salida["FUENTE"]="Laboratorio"
        return salida.reset_index(drop=True)

    cols_req = ["TERMINACION", "POZO", "FECHA MUESTREO", "% AGUA LAB"]
    origen = URL_MUESTREOS_AGUA
    try:
        with urllib.request.urlopen(URL_MUESTREOS_AGUA, timeout=20) as respuesta:
            libro = pd.ExcelFile(BytesIO(respuesta.read()))
    except Exception as exc:
        local = Path(__file__).resolve().parent / "Muestreos.xlsx"
        if not local.is_file():
            st.warning(f"No se pudo cargar Muestreos.xlsx: {exc}")
            return pd.DataFrame(columns=cols_req)
        libro = pd.ExcelFile(local)
        origen = str(local)
    hoja = next((h for h in ["Pozos", "Muestreos"] if h in libro.sheet_names), None)
    if hoja is None:
        st.warning("Muestreos.xlsx no contiene una hoja Pozos o Muestreos.")
        return pd.DataFrame(columns=cols_req)
    datos = preparar_muestreos(pd.read_excel(libro, sheet_name=hoja))
    datos.attrs["ORIGEN"] = origen + " | " + hoja
    return datos.sort_values(["POZO", "TERMINACION", "FECHA MUESTREO"]).reset_index(drop=True)

@st.cache_data(ttl=CACHE_TTL_ARCHIVOS_DINAMICOS, show_spinner=False)
def load_seguimiento_actividades(cache_version=2, preferir_local=False, historial_completo=False) -> pd.DataFrame:
    cols_req = ["TERMINACION", "POZO", "FECHA", "ACTIVIDAD"]

    def clave_columna(col):
        texto = str(col).strip().upper()
        texto = unicodedata.normalize("NFKD", texto)
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        texto = re.sub(r"[^A-Z0-9]+", " ", texto)
        return re.sub(r"\s+", " ", texto).strip()

    local = Path(__file__).resolve().with_name("Seguimiento.xlsx")
    origen = local if preferir_local and local.is_file() else URL_SEGUIMIENTO
    try:
        seguimiento = pd.read_excel(origen)
    except Exception as exc:
        st.warning(f"No se pudo cargar Seguimiento.xlsx: {exc}")
        return pd.DataFrame(columns=cols_req)

    seguimiento = seguimiento.loc[:, ~seguimiento.columns.astype(str).str.startswith("Unnamed")]
    seguimiento = normalizar_columnas(seguimiento)

    columnas_por_clave = {clave_columna(c): c for c in seguimiento.columns}
    candidatos = {
        "TERMINACION": ["TERMINACION", "TERMINACIÓN", "TERM"],
        "YACIMIENTO": ["YACIMIENTO", "YAC"],
        "POZO": ["POZO", "POZO FISICO", "NOMBRE POZO"],
        "FECHA": [
            "FECHA",
            "FECHA ACTIVIDAD",
            "FECHA DE ACTIVIDAD",
            "FECHA CADA ACTIVIDAD",
            "FECHA DE CADA ACTIVIDAD",
            "FECHA EVENTO",
            "FECHA DE EVENTO",
        ],
        "ACTIVIDAD": [
            "ACTIVIDAD",
            "ACTIVIDADES",
            "EVENTO",
            "EVENTOS",
            "DESCRIPCION",
            "DESCRIPCION ACTIVIDAD",
        ],
    }

    renombres = {}
    for col_salida, opciones in candidatos.items():
        for opcion in opciones:
            col_real = columnas_por_clave.get(clave_columna(opcion))
            if col_real is not None:
                renombres[col_real] = col_salida
                break

    seguimiento = seguimiento.rename(columns=renombres)

    faltantes = [c for c in cols_req if c not in seguimiento.columns]
    if faltantes:
        st.warning(
            "Faltan columnas en Seguimiento.xlsx: "
            f"{faltantes}. Columnas leidas: {seguimiento.columns.tolist()}"
        )
        return pd.DataFrame(columns=cols_req)

    if "YACIMIENTO" not in seguimiento.columns:
        seguimiento["YACIMIENTO"] = ""

    if historial_completo:
        observacion = next((
            columnas_por_clave[c] for c in ("OBSERVACION", "OBSERVACIONES") if c in columnas_por_clave
        ), None)
        if observacion:
            base = seguimiento["ACTIVIDAD"].fillna("").astype(str).str.strip()
            nota = seguimiento[observacion].fillna("").astype(str).str.strip()
            seguimiento["ACTIVIDAD"] = base + ((" · " + nota).where(base.ne(""), nota)).where(nota.ne(""), "")

    seguimiento = seguimiento[["TERMINACION", "POZO", "YACIMIENTO", "FECHA", "ACTIVIDAD"]].copy()
    seguimiento["TERMINACION"] = seguimiento["TERMINACION"].astype(str).str.strip()
    seguimiento["POZO"] = seguimiento["POZO"].astype(str).str.strip()
    seguimiento["YACIMIENTO"] = seguimiento["YACIMIENTO"].astype(str).str.strip()
    seguimiento["ACTIVIDAD"] = seguimiento["ACTIVIDAD"].astype(str).str.strip()
    seguimiento["FECHA"] = convertir_fechas(seguimiento["FECHA"])

    seguimiento = seguimiento.dropna(subset=["TERMINACION", "POZO", "FECHA", "ACTIVIDAD"])
    seguimiento = seguimiento[
        ~seguimiento["TERMINACION"].str.upper().isin(["", "NAN", "NONE"])
        & ~seguimiento["POZO"].str.upper().isin(["", "NAN", "NONE"])
        & ~seguimiento["ACTIVIDAD"].str.upper().isin(["", "NAN", "NONE"])
    ].copy()

    if historial_completo:
        return seguimiento.sort_values(["TERMINACION", "FECHA", "ACTIVIDAD"]).reset_index(drop=True)

    actividad_norm = (
        seguimiento["ACTIVIDAD"]
        .astype(str)
        .map(lambda v: unicodedata.normalize("NFKD", v))
        .map(lambda v: "".join(c for c in v if not unicodedata.combining(c)))
        .str.upper()
        .str.replace(r"[^A-Z0-9]+", " ", regex=True)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )
    patron_excluir = r"(MANTENIMIENTO|ECOMETRO|CALIBRACION|AJUSTE.*GAS|GAS.*AJUSTE)"
    seguimiento = seguimiento[
        ~actividad_norm.str.contains(patron_excluir, na=False, regex=True)
    ].copy()

    return seguimiento.sort_values(["POZO", "TERMINACION", "FECHA", "ACTIVIDAD"]).reset_index(drop=True)

@st.cache_data(ttl=300, show_spinner=False)
def load_salinidad(cache_version=20261013) -> pd.DataFrame:
    columnas_salida = [
        "TERMINACION", "POZO", "YACIMIENTO", "FECHA MUESTREO",
        "SALINIDAD_PPM", "DENSIDAD", "API", "FUENTE"
    ]

    def clave_columna(col):
        texto = "" if pd.isna(col) else str(col).strip().upper()
        texto = unicodedata.normalize("NFKD", texto)
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        texto = re.sub(r"[^A-Z0-9]+", " ", texto)
        return re.sub(r"\s+", " ", texto).strip()

    def preparar_hoja_salinidad(raw: pd.DataFrame, fuente: str) -> pd.DataFrame:
        if raw.empty:
            return pd.DataFrame(columns=columnas_salida)

        datos_sin_unnamed = raw.loc[:, ~raw.columns.astype(str).str.startswith("Unnamed")].copy()
        datos = datos_sin_unnamed if not datos_sin_unnamed.empty else raw.copy()
        datos = normalizar_columnas(datos)

        claves_columnas_iniciales = [clave_columna(c) for c in datos.columns]
        necesita_detectar_header = (
            "TERMINACION" not in claves_columnas_iniciales
            or "POZO" not in claves_columnas_iniciales
            or not any("SALINIDAD" in c for c in claves_columnas_iniciales)
        )

        if necesita_detectar_header:
            for idx in range(min(25, len(raw))):
                fila = raw.iloc[idx].tolist()
                claves_fila = [clave_columna(v) for v in fila]

                if (
                    "TERMINACION" in claves_fila
                    and "POZO" in claves_fila
                    and any("SALINIDAD" in c for c in claves_fila)
                ):
                    datos = raw.iloc[idx + 1:].copy()
                    datos.columns = raw.iloc[idx].tolist()
                    datos = datos.loc[:, ~datos.columns.astype(str).str.startswith("Unnamed")]
                    datos = normalizar_columnas(datos)
                    break

        columnas_por_clave = {clave_columna(c): c for c in datos.columns}
        candidatos = {
            "TERMINACION": ["TERMINACION", "TERMINACIÓN", "TERM"],
            "POZO": ["POZO", "POZO FISICO", "NOMBRE POZO"],
            "YACIMIENTO": ["YACIMIENTO", "YAC", "FORMACION"],
            "FECHA MUESTREO": [
                "FECHA MUESTREO",
                "FECHA MUESTRO",
                "FECHA DE MUESTREO",
                "FECHA MUESTRA",
                "FECHA DE MUESTRA",
                "FECHA"
            ],
            "SALINIDAD_PPM": [
                "SALINIDADPPM",
                "SALINIDAD PPM",
                "SALINIDAD NACL PPM",
                "SALINIDAD NACL",
                "SALINIDAD"
            ],
            "API": [
                "API",
                "°API",
                "ºAPI",
                "GRADOS API",
                "DENSIDAD API"
            ],
            "DENSIDAD": [
                "DENSIDAD",
                "DENSIDAD GR CM3",
                "DENSIDAD G CM3"
            ],
        }

        renombres = {}
        for col_salida, opciones in candidatos.items():
            for opcion in opciones:
                col_real = columnas_por_clave.get(clave_columna(opcion))
                if col_real is not None:
                    renombres[col_real] = col_salida
                    break

        datos = datos.rename(columns=renombres)
        faltantes = [c for c in ["TERMINACION", "POZO", "FECHA MUESTREO", "SALINIDAD_PPM"] if c not in datos.columns]

        if faltantes:
            st.warning(
                f"Faltan columnas en hoja {fuente} de Salinidad.xlsx: {faltantes}. "
                f"Columnas leídas: {datos.columns.tolist()}"
            )
            return pd.DataFrame(columns=columnas_salida)

        if "API" not in datos.columns:
            datos["API"] = np.nan
        if "DENSIDAD" not in datos.columns:
            datos["DENSIDAD"] = np.nan
        if "YACIMIENTO" not in datos.columns:
            datos["YACIMIENTO"] = ""

        datos = datos[
            ["TERMINACION", "POZO", "YACIMIENTO", "FECHA MUESTREO", "SALINIDAD_PPM", "DENSIDAD", "API"]
        ].copy()
        datos["TERMINACION"] = datos["TERMINACION"].astype(str).str.strip()
        datos["POZO"] = datos["POZO"].astype(str).str.strip()
        datos["YACIMIENTO"] = datos["YACIMIENTO"].astype(str).str.strip().str.upper()
        datos["FECHA MUESTREO"] = convertir_fechas(datos["FECHA MUESTREO"])
        datos["SALINIDAD_PPM"] = pd.to_numeric(datos["SALINIDAD_PPM"], errors="coerce")
        datos["DENSIDAD"] = pd.to_numeric(datos["DENSIDAD"], errors="coerce")
        datos["API"] = pd.to_numeric(datos["API"], errors="coerce")
        datos["FUENTE"] = fuente

        datos = datos.dropna(subset=["TERMINACION", "POZO", "FECHA MUESTREO"])
        datos = datos[
            datos[["SALINIDAD_PPM", "DENSIDAD", "API"]].notna().any(axis=1)
        ].copy()
        datos = datos[
            ~datos["TERMINACION"].str.upper().isin(["", "NAN", "NONE"])
            & ~datos["POZO"].str.upper().isin(["", "NAN", "NONE"])
        ].copy()

        return datos[columnas_salida]

    try:
        # El parámetro de versión evita que GitHub/CDN entregue una revisión
        # anterior del Excel después de actualizarlo en el repositorio.
        url_salinidad_actual = f"{URL_SALINIDAD}?v={cache_version}"
        with urllib.request.urlopen(url_salinidad_actual, timeout=30) as resp:
            contenido_bytes = resp.read()

        excel_salinidad = pd.ExcelFile(BytesIO(contenido_bytes))
    except Exception as exc:
        local = Path(__file__).resolve().parent / "Salinidad.xlsx"
        if not local.is_file():
            st.warning(f"No se pudo cargar Salinidad.xlsx desde GitHub: {exc}")
            return pd.DataFrame(columns=columnas_salida)
        contenido_bytes = local.read_bytes()
        excel_salinidad = pd.ExcelFile(BytesIO(contenido_bytes))
        origen_salinidad = str(local)
    else:
        origen_salinidad = URL_SALINIDAD

    salinidad = []
    for hoja, fuente in [("Aceite", "Aceite"), ("Stiff", "Stiff")]:
        if hoja not in excel_salinidad.sheet_names:
            st.warning(f"No existe la hoja '{hoja}' en Salinidad.xlsx. Hojas disponibles: {excel_salinidad.sheet_names}")
            continue

        try:
            raw_hoja = pd.read_excel(
                BytesIO(contenido_bytes),
                sheet_name=hoja,
                header=0
            )

            columnas_hoja = [clave_columna(c) for c in raw_hoja.columns]
            if (
                "TERMINACION" not in columnas_hoja
                or "POZO" not in columnas_hoja
                or not any("SALINIDAD" in c for c in columnas_hoja)
            ):
                raw_hoja = pd.read_excel(
                    BytesIO(contenido_bytes),
                    sheet_name=hoja,
                    header=None
                )
        except Exception as exc:
            st.warning(f"No se pudo leer la hoja '{hoja}' de Salinidad.xlsx: {exc}")
            continue

        salinidad.append(preparar_hoja_salinidad(raw_hoja, fuente))

    if not salinidad:
        return pd.DataFrame(columns=columnas_salida)

    resultado = (
        pd.concat(salinidad, ignore_index=True)
        .sort_values(["TERMINACION", "FUENTE", "FECHA MUESTREO"])
        .reset_index(drop=True)
    )
    resultado.attrs["ORIGEN"] = origen_salinidad
    return resultado

def load_estado_pozos(cache_version=4, por_yacimiento=False) -> pd.DataFrame:
    archivo = Path(ruta_db).resolve()
    revision = archivo.stat()
    catalogo = _load_estado_pozos_versionado(str(archivo), revision.st_mtime_ns, revision.st_size, cache_version)
    if por_yacimiento:
        return catalogo
    return catalogo.loc[catalogo["YACIMIENTO"].eq(""), ["POZO", "ESTADO", "SAP", "FECHA_ESTADO"]].copy()


@st.cache_data(show_spinner="Actualizando estados con la ultima produccion...")
def _load_estado_pozos_versionado(archivo, db_version, db_size, cache_version):
    from estados_pozos import construir_estados
    with sqlite3.connect(archivo) as conn:
        estado = pd.read_sql_query('SELECT * FROM "Estado"', conn)
        prod = pd.read_sql_query('SELECT TERMINACION, FECHA, Yacimiento, Pozo, ACEITE, AGUA, GAS FROM "Produccion"', conn)
        coord = pd.read_sql_query('SELECT TERMINACION, Pozo, Yacimiento FROM "Coord"', conn)
    return construir_estados(estado, prod, coord)


def aplicar_estados_pozos(datos, campo_completo=False):
    from estados_pozos import adjuntar_estados
    catalogo = load_estado_pozos(por_yacimiento=True)
    if campo_completo and "YACIMIENTO" in datos:
        resultado = adjuntar_estados(datos.drop(columns="YACIMIENTO"), catalogo)
        resultado["YACIMIENTO"] = datos["YACIMIENTO"]
        return resultado
    return adjuntar_estados(datos, catalogo)


# Ultimo Porcetaje de Agua por pozo
@st.cache_data(show_spinner=False)
def calcular_ultimo_wc_mapa():

    # La producción ya está cacheada. Evitar recibir el DataFrame completo
    # impide que Streamlit tenga que volver a calcular su hash en cada filtro.
    prod = load_prod_calc().copy()

    prod = prod.sort_values([COL_POZO, COL_FECHA])

    ultimo_wc = (
        prod.dropna(subset=[COL_WC])
        .groupby(COL_POZO, as_index=False)
        .tail(1)[[COL_POZO, COL_WC]]
        .rename(columns={COL_WC: "ULTIMO_WC"})
    )

    return ultimo_wc


@st.cache_data(show_spinner=False)
def preparar_base_mapa_cache(df_coord_base, modo_mapa="TERM", pozos_destacados=(), version_acumuladas=2, revision_estados=None):
    """Ensambla una sola vez las capas tabulares que no dependen de los filtros."""
    from mapas_resumen import preparar_identidad_mapa
    mapa_base = preparar_identidad_mapa(df_coord_base)
    acum = preparar_acumuladas_mapa()
    mapa_base = mapa_base.merge(acum, on=COL_POZO, how="left")

    mapa_base = aplicar_estados_pozos(mapa_base)

    mapa_base = mapa_base.merge(
        calcular_ultimo_wc_mapa(),
        on=COL_POZO,
        how="left"
    )

    if modo_mapa == "RMA":
        rma = load_rma_intervenidos()
        if pozos_destacados:
            destacados = {str(p).strip() for p in pozos_destacados}
            rma = rma[rma[COL_POZO].astype(str).str.strip().isin(destacados)].copy()
        mapa_base = mapa_base.merge(rma, on=COL_POZO, how="left")
        mapa_base["POZO_RMA"] = mapa_base["POZO_RMA"].fillna("No")
        mapa_base["PERFORADO_TERM"] = "No"
    else:
        mapa_base = mapa_base.merge(load_term_perforados(), on=COL_POZO, how="left")
        mapa_base["PERFORADO_TERM"] = mapa_base["PERFORADO_TERM"].fillna("No")
        mapa_base["POZO_RMA"] = "No"

    mapa_base["ULTIMO_WC"] = mapa_base["ULTIMO_WC"].fillna(0)
    return mapa_base

def preparar_qoi_estadistica(prod, yacimiento, pozos):
    """Reutiliza la serie de Producción por pozo, incluidos sus meses completados."""
    filas = []
    base = prod.loc[prod[COL_YAC].astype(str).eq(str(yacimiento))]
    for pozo in pozos:
        historia = base.loc[base[COL_POZO].astype(str).eq(str(pozo))].copy()
        if historia.empty:
            continue
        serie = calcular_columnas_produccion(completar_fechas_pozo(historia))
        serie = serie.sort_values(COL_FECHA, kind="stable").reset_index(drop=True)
        valores = pd.to_numeric(serie[COL_QO], errors="coerce").to_numpy(dtype=float)
        indice = 1 if len(valores) > 1 and valores[1] > valores[0] else 0
        filas.append({
            "Yacimiento": yacimiento, "Pozo / Terminación": pozo,
            "Primer gasto (bpd)": valores[0],
            "Segundo gasto (bpd)": valores[1] if len(valores) > 1 else np.nan,
            "Registro utilizado": indice + 1,
            "Fecha utilizada": serie.iloc[indice][COL_FECHA],
            "Qoi": valores[indice],
            "Np acumulada (mb)": float(serie[COL_ACEITE_BBL].sum() / 1000.0),
        })
    return pd.DataFrame(filas)


def estadistica():
    from scipy import stats

    st.markdown("<div class='section-title'>Análisis univariado del gasto inicial de aceite</div>",
                unsafe_allow_html=True)
    prod = load_data().copy()
    yacimientos = sorted(prod[COL_YAC].dropna().astype(str).unique())
    if not yacimientos:
        st.info("No hay yacimientos con datos de producción.")
        return
    st.markdown("<div class='filter-box'>", unsafe_allow_html=True)
    filtro_yac, filtro_pozos = st.columns([1.2, 2.8])
    with filtro_yac:
        yacimiento = st.selectbox("Yacimiento", yacimientos, key="estadistica_qoi_yacimiento")
    base = prod.loc[prod[COL_YAC].astype(str).eq(yacimiento)]
    disponibles = sorted(base[COL_POZO].dropna().astype(str).unique())
    with filtro_pozos:
        pozos = st.multiselect("Pozos / Terminaciones", disponibles, default=disponibles,
                               key=f"estadistica_qoi_pozos_{yacimiento}")
    st.markdown("</div>", unsafe_allow_html=True)
    st.caption("Qoi = primer gasto diario de aceite; si el segundo registro es mayor, se usa el segundo. "
               "Se utiliza la misma serie de Producción por pozo, con meses completados; "
               "no se omiten ceros ni se busca el máximo de toda la historia.")
    if not pozos:
        st.info("Selecciona al menos un pozo para realizar el análisis.")
        return
    datos = preparar_qoi_estadistica(prod, yacimiento, pozos)
    original = datos["Qoi"]
    numerica = pd.to_numeric(original, errors="coerce")
    validos = numerica.notna() & np.isfinite(numerica)
    x = numerica.loc[validos]
    st.caption(f"Pozos seleccionados: {len(pozos)} · Válidos: {len(x)} · "
               f"Faltantes: {original.isna().sum()} · "
               f"No numéricos: {(original.notna() & numerica.isna()).sum()} · "
               f"Infinitos: {np.isinf(numerica).sum()}")
    with st.expander("Ver gastos iniciales por pozo"):
        st.dataframe(datos, use_container_width=True, hide_index=True)
        st.download_button("Descargar Qoi por pozo CSV", datos.to_csv(index=False).encode("utf-8-sig"),
                           "Qoi_por_pozo.csv", "text/csv", key="estadistica_qoi_datos")
    if len(x) < 3 or x.nunique() < 2:
        st.warning("Se requieren al menos tres gastos válidos y variabilidad para realizar el análisis estadístico.")
        return

    q1, q3 = x.quantile([0.25, 0.75])
    ric = q3 - q1
    li, ls = q1 - 1.5 * ric, q3 + 1.5 * ric
    atipicos = datos.loc[x.index[(x < li) | (x > ls)]].copy()
    w, valor_p = stats.shapiro(x)
    media, mediana = x.mean(), x.median()
    resumen = pd.Series({
        "Muestras": len(x), "Mínimo": x.min(), "Primer cuartil": q1,
        "Mediana": mediana, "Media": media, "Tercer cuartil": q3,
        "Máximo": x.max(), "Rango": x.max() - x.min(), "Rango intercuartil": ric,
        "Varianza muestral": x.var(ddof=1), "Desviación estándar muestral": x.std(ddof=1),
        "Coeficiente de variación (%)": 100 * x.std(ddof=1) / media if media != 0 else np.nan,
        "Asimetría": x.skew(), "Exceso de curtosis": x.kurt(),
        "Límite inferior RIC": li, "Límite superior RIC": ls,
        "Atípicos RIC": len(atipicos), "Shapiro-Wilk W": w, "Shapiro-Wilk p": valor_p,
    }, name="Qoi")
    c1, c2, c3 = st.columns(3)
    c1.metric("Pozos analizados", len(x))
    c2.metric("Media Qoi (bpd)", f"{media:,.2f}")
    c3.metric("Mediana Qoi (bpd)", f"{mediana:,.2f}")

    conteos, bordes = np.histogram(x.to_numpy(dtype=float), bins="sturges")
    centros = (bordes[:-1] + bordes[1:]) / 2
    fig_hist = go.Figure(go.Bar(
        x=centros, y=conteos, width=np.diff(bordes),
        marker=dict(color="#00A65A", line=dict(color="black", width=1.5)),
        opacity=0.8, text=conteos, textposition="outside",
        textfont=dict(size=12, color="black", family="Tahoma"),
        customdata=np.column_stack([bordes[:-1], bordes[1:]]),
        hovertemplate="Qoi: %{customdata[0]:,.2f} a %{customdata[1]:,.2f} bpd"
                      "<br>Pozos: %{y}<extra></extra>",
        name="Pozos", showlegend=False))
    fig_hist.update_layout(title=f"<b>Distribuci\u00f3n de Qoi | {yacimiento}</b>",
                           xaxis_title="Gasto inicial de aceite, Qoi (bpd)",
                           yaxis_title="N\u00famero de pozos", bargap=0)
    interiores = x.loc[x.between(li, ls)]
    fig_box = go.Figure(go.Box(
        q1=[q1], median=[mediana], q3=[q3],
        lowerfence=[interiores.min()], upperfence=[interiores.max()],
        y=["Qoi"], orientation="h", boxpoints=False,
        fillcolor="rgba(242,165,65,0.55)", line=dict(color="#B86E12", width=2),
        name="Qoi", showlegend=False))
    detalle = datos.loc[x.index]
    es_atipico = (x < li) | (x > ls)
    fig_box.add_trace(go.Scatter(
        x=x, y=["Qoi"] * len(x), mode="markers",
        marker=dict(size=9, color=np.where(es_atipico, "#C00000", "#1F4E79"),
                    line=dict(color="white", width=1)),
        customdata=detalle[["Pozo / Terminaci\u00f3n", "Registro utilizado", "Np acumulada (mb)"]].to_numpy(),
        hovertemplate="<b>%{customdata[0]}</b><br>Qoi: %{x:,.2f} bpd"
                      "<br>Np acumulada: %{customdata[2]:,.2f} mb"
                      "<br>Registro utilizado: %{customdata[1]}<extra></extra>",
        name="Pozos", showlegend=False))
    # Cada punto conserva su Qoi real y se apila dentro de su clase de Sturges.
    clases = np.clip(np.searchsorted(bordes, x.to_numpy(), side="right") - 1,
                     0, len(conteos) - 1)
    niveles = pd.Series(clases).groupby(pd.Series(clases), sort=False).cumcount().to_numpy() + 0.5
    fig_hist.add_trace(go.Scatter(
        x=x, y=niveles, mode="markers",
        marker=dict(size=9, color=np.where(es_atipico, "#C00000", "#1F4E79"),
                    line=dict(color="white", width=1)),
        customdata=detalle[["Pozo / Terminaci\u00f3n", "Registro utilizado", "Np acumulada (mb)"]].to_numpy(),
        hovertemplate="<b>%{customdata[0]}</b><br>Qoi: %{x:,.2f} bpd"
                      "<br>Np acumulada: %{customdata[2]:,.2f} mb"
                      "<br>Registro utilizado: %{customdata[1]}<extra></extra>",
        name="Pozos", showlegend=False))
    etiquetas_histograma = st.checkbox("Mostrar pozo, Qoi y acumulada en el histograma",
                                       value=True, key="estadistica_qoi_etiquetas_histograma")
    if etiquetas_histograma:
        for i, (_, fila) in enumerate(detalle.iterrows()):
            fig_hist.add_annotation(
                x=float(fila["Qoi"]), y=float(niveles[i]),
                text=(f"<b>{fila['Pozo / Terminaci\u00f3n']}</b>"
                      f"<br>Qoi: {fila['Qoi']:,.2f} bpd"
                      f"<br>Np: {fila['Np acumulada (mb)']:,.2f} mb"),
                showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor="#7F8C8D",
                ax=[-45, 45, -70, 70][i % 4], ay=[-45, -75, 45, 75][i % 4],
                bgcolor="rgba(255,255,255,0.9)", borderpad=3,
                font=dict(size=10, color="black", family="Tahoma"))
    mostrar_etiquetas = st.checkbox("Mostrar pozo, Qoi y acumulada en el boxplot",
                                    value=True, key="estadistica_qoi_etiquetas")
    if mostrar_etiquetas:
        # Alterna las etiquetas a ambos lados de la caja, como en el notebook.
        orden = detalle.sort_values("Qoi", kind="stable")
        desplazamientos = [-60, 65, -125, 130]
        for i, (_, fila) in enumerate(orden.iterrows()):
            fig_box.add_annotation(
                x=float(fila["Qoi"]), y="Qoi",
                text=(f"<b>{fila['Pozo / Terminaci\u00f3n']}</b>"
                      f"<br>Qoi: {fila['Qoi']:,.2f} bpd"
                      f"<br>Np: {fila['Np acumulada (mb)']:,.2f} mb"),
                showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor="#7F8C8D",
                ax=0, ay=desplazamientos[i % len(desplazamientos)],
                bgcolor="rgba(255,255,255,0.9)", borderpad=3,
                font=dict(size=10, color="black", family="Tahoma"))
    fig_box.update_layout(title=f"<b>Boxplot de Qoi | {yacimiento}</b>",
                          xaxis_title="Gasto inicial de aceite, Qoi (bpd)",
                          yaxis_title="", yaxis=dict(showticklabels=False))
    for figura in (fig_hist, fig_box):
        figura.add_vline(x=media, line_color="#C00000", line_dash="dash", line_width=2,
                         annotation_text=f"Media: {media:,.2f}", annotation_position="top left")
        figura.add_vline(x=mediana, line_color="#1F4E79", line_dash="dot", line_width=2,
                         annotation_text=f"Mediana: {mediana:,.2f}", annotation_position="bottom right")
        figura.update_layout(height=560, template="plotly_white",
            font=dict(size=14, color="black", family="Arial Black"),
            plot_bgcolor="white", paper_bgcolor="white", margin=dict(t=90, b=70))
        figura.update_xaxes(showline=True, linewidth=1, linecolor="black",
            tickfont=dict(size=11, color="black", family="Tahoma"), tickformat=",.0f",
            gridcolor="#EAECEE")
        figura.update_yaxes(showline=True, linewidth=1, linecolor="black",
            tickfont=dict(size=11, color="black", family="Tahoma"), gridcolor="#EAECEE")
    fig_hist.update_yaxes(dtick=1, range=[0, max(conteos) * 1.25])
    grafico_hist, grafico_box = st.columns(2)
    config = {"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 3}}
    with grafico_hist:
        st.plotly_chart(fig_hist, use_container_width=True, config=config,
                        key="estadistica_qoi_histograma")
    with grafico_box:
        st.plotly_chart(fig_box, use_container_width=True, config=config,
                        key="estadistica_qoi_boxplot")
    st.caption("Histograma: clases de Sturges. Boxplot: bigotes de 1.5 RIC; puntos rojos: pozos at\u00edpicos. "
               "Np es la acumulada total de aceite de la historia del pozo en el yacimiento seleccionado (mb). "
               "Consulta cada pozo al pasar el cursor. Descarga los gr\u00e1ficos desde su barra de herramientas.")
    st.dataframe(resumen.rename_axis("Estadístico").reset_index(),
                 use_container_width=True, hide_index=True)
    if len(x) > 5000:
        st.warning("Para más de 5,000 observaciones, el valor p de Shapiro-Wilk puede ser impreciso.")
    st.caption("Shapiro-Wilk (α = 0.05): " +
               ("se rechaza la hipótesis de normalidad." if valor_p < 0.05
                else "no se rechaza la hipótesis de normalidad."))
    if media == 0:
        st.caption("El coeficiente de variación no está definido porque la media es cero.")
    st.markdown("### Pozos atípicos por la regla de 1.5 RIC")
    st.dataframe(atipicos, use_container_width=True, hide_index=True)
    st.caption("Los atípicos se señalan y se conservan en todos los cálculos.")
    c1, c2 = st.columns(2)
    c1.download_button("Descargar estadísticas CSV", resumen.to_csv().encode("utf-8-sig"),
                       "01_estadisticas_Qoi.csv", "text/csv")
    c2.download_button("Descargar atípicos CSV", atipicos.to_csv(index=False).encode("utf-8-sig"),
                       "04_atipicos_Qoi.csv", "text/csv")


def seleccionar_presiones_mapa(
    pres: pd.DataFrame,
    fecha_ref,
    modo_presion="Cercana a fecha",
    ventana_meses=24,
    dias_promedio=30,
    ventana_anios_ultima=7
    ) -> pd.DataFrame:

    pres = pres.copy()
    fecha_ref = pd.to_datetime(fecha_ref).normalize()

    if modo_presion == "Última disponible":
        fecha_min = fecha_ref - pd.DateOffset(years=ventana_anios_ultima)

        pres = pres[
            (pres["FECHA"] <= fecha_ref) &
            (pres["FECHA"] >= fecha_min)
        ].copy()

        pres["DIF_DIAS"] = (pres["FECHA"] - fecha_ref).abs().dt.days

    else:
        pres["DIF_DIAS"] = (pres["FECHA"] - fecha_ref).abs().dt.days
        max_dias = int(ventana_meses * 30.4375)

        pres = pres[
            pres["DIF_DIAS"] <= max_dias
        ].copy()

    if pres.empty:
        return pd.DataFrame()

    pres = pres.sort_values(["TERMINACION", "YACIMIENTO", "DIF_DIAS"])

    salida = []

    for (terminacion, yac), g in pres.groupby(["TERMINACION", "YACIMIENTO"]):

        if modo_presion == "Última disponible":
            fecha_base = g["FECHA"].max()
        else:
            fecha_base = g.iloc[0]["FECHA"]

        g_cercanas = g[
            (g["FECHA"] - fecha_base).abs().dt.days <= dias_promedio
        ].copy()

        salida.append({
            "TERMINACION": terminacion,
            "YACIMIENTO": yac,
            "POZO": g_cercanas["POZO"].iloc[0],
            "FECHA_PRESION": g_cercanas["FECHA"].max(),
            "PRESION_MAPA": g_cercanas["PRESION"].mean(),
            "TEMPERATURA_MAPA": g_cercanas["TEMPERATURA"].mean(),
            "N_MEDICIONES": len(g_cercanas),
            "DIF_DIAS_REF": abs((g_cercanas["FECHA"].max() - fecha_ref).days)
        })

    return pd.DataFrame(salida)


def seleccionar_muestras_aceite_mapa(
    muestras: pd.DataFrame,
    fecha_ref,
    columnas_valor=("SALINIDAD_PPM", "API"),
    dias_promedio=30,
    ventana_anios_ultima=7
) -> pd.DataFrame:
    """Selecciona la última campaña de muestras y promedia ±30 días por terminación."""
    datos = muestras.copy()
    fecha_ref = pd.to_datetime(fecha_ref).normalize()
    fecha_min = fecha_ref - pd.DateOffset(years=ventana_anios_ultima)
    datos["FECHA MUESTREO"] = pd.to_datetime(datos["FECHA MUESTREO"], errors="coerce")
    datos = datos[
        datos["FECHA MUESTREO"].between(fecha_min, fecha_ref)
    ].copy()

    if datos.empty:
        return pd.DataFrame()

    salida = []
    for (terminacion, yacimiento), grupo in datos.groupby(["TERMINACION", "YACIMIENTO"]):
        fecha_base = grupo["FECHA MUESTREO"].max()
        cercanas = grupo[
            (grupo["FECHA MUESTREO"] - fecha_base).abs().dt.days <= dias_promedio
        ].copy()
        fila = {
            "TERMINACION": terminacion,
            "YACIMIENTO": yacimiento,
            "POZO": cercanas["POZO"].dropna().astype(str).iloc[0],
            "FECHA_MUESTRA_MAPA": fecha_base,
            "N_MUESTRAS": len(cercanas),
        }
        for columna in columnas_valor:
            fila[columna] = pd.to_numeric(cercanas[columna], errors="coerce").mean()
        salida.append(fila)

    return pd.DataFrame(salida)


def preparar_muestras_variable_mapa(muestras, columna):
    """Separa fuentes y valores antes de seleccionar la ultima muestra."""
    datos = muestras.copy()
    if columna == "SALINIDAD_PPM":
        datos = datos[datos["FUENTE"].isin(["Aceite", "Stiff"])].copy()
        yac = datos["TERMINACION"].astype(str).str.strip().str.upper().str.extract(
            r"_(KTIA|KTIB|KTS|JSA|JAR)$", expand=False
        )
        es_stiff = datos["FUENTE"].eq("Stiff") & yac.notna()
        datos.loc[es_stiff, "YACIMIENTO"] = yac.loc[es_stiff]
        valores = pd.to_numeric(datos[columna], errors="coerce")
        datos = datos[valores.notna() & (valores > 0)].copy()
    else:
        datos = datos[datos["FUENTE"].eq("Aceite")].copy()
    return datos


from pyproj import Transformer

def convertir_utm_a_latlon(df_mapa, x_col, y_col):

    df_mapa = df_mapa.copy()

    #transformer = Transformer.from_crs(
    #    "EPSG:32614",   # UTM zona 14N WGS84
    #    "EPSG:4326",    # Lat/Lon
    #    always_xy=True
    #)

    transformer = Transformer.from_crs(
        "EPSG:26714",   # NAD27 / UTM zona 14N
        "EPSG:4326",    # Lat/Lon WGS84
        always_xy=True
    )

    df_mapa["LON"], df_mapa["LAT"] = transformer.transform(
        df_mapa[x_col].astype(float).values,
        df_mapa[y_col].astype(float).values
    )

    return df_mapa

def _normalizar_nombre_columna_lineas(col):
    texto = "" if pd.isna(col) else str(col)
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^A-Z0-9]+", " ", texto.upper())
    return re.sub(r"\s+", " ", texto).strip()

def _extraer_xy_desde_texto(valor):
    if pd.isna(valor):
        return (np.nan, np.nan)

    texto = str(valor).strip()
    numeros = re.findall(r"-?\d+(?:\.\d+)?", texto.replace(",", " "))

    if len(numeros) < 2:
        return (np.nan, np.nan)

    return (float(numeros[0]), float(numeros[1]))

def _preparar_dataframe_linea_2d(df_linea: pd.DataFrame) -> pd.DataFrame:
    if df_linea.empty:
        return pd.DataFrame(columns=["X", "Y", "YACIMIENTO"])

    df_linea = df_linea.copy()
    df_linea = df_linea.loc[:, ~df_linea.columns.astype(str).str.startswith("Unnamed")]

    cols_norm = {_normalizar_nombre_columna_lineas(c): c for c in df_linea.columns}

    candidatos_x = [
        "X", "UTM X", "X UTM", "COORD X", "COORDENADA X",
        "PRIMERA COORDENADA", "COORDENADA 1", "COORD 1"
    ]
    candidatos_y = [
        "Y", "UTM Y", "Y UTM", "COORD Y", "COORDENADA Y",
        "SEGUNDA COORDENADA", "COORDENADA 2", "COORD 2"
    ]

    col_x = next((cols_norm[c] for c in candidatos_x if c in cols_norm), None)
    col_y = next((cols_norm[c] for c in candidatos_y if c in cols_norm), None)

    if col_x is None or col_y is None:
        columnas_numericas = []
        for col in df_linea.columns:
            serie_num = pd.to_numeric(df_linea[col], errors="coerce")
            if serie_num.notna().sum() >= max(2, int(len(df_linea) * 0.5)):
                columnas_numericas.append(col)

        if len(columnas_numericas) >= 2:
            col_x, col_y = columnas_numericas[:2]

    if col_x is not None and col_y is not None:
        salida = pd.DataFrame({
            "X": pd.to_numeric(df_linea[col_x], errors="coerce"),
            "Y": pd.to_numeric(df_linea[col_y], errors="coerce")
        })
    else:
        col_coord = next(
            (
                cols_norm[c]
                for c in ["COORDENADA", "COORDENADAS", "XY", "PUNTO", "VERTICE"]
                if c in cols_norm
            ),
            None
        )

        if col_coord is None:
            return pd.DataFrame(columns=["X", "Y", "YACIMIENTO"])

        xy = df_linea[col_coord].map(_extraer_xy_desde_texto)
        salida = pd.DataFrame(xy.tolist(), columns=["X", "Y"])

    col_yac = next((cols_norm[c] for c in ["YACIMIENTO", "YAC", "RESERVORIO"] if c in cols_norm), None)
    salida["YACIMIENTO"] = df_linea[col_yac].astype(str).str.upper().str.strip() if col_yac else ""
    salida = salida.dropna(subset=["X", "Y"])

    return salida

def _leer_linea_2d_txt_url(url_descarga: str) -> pd.DataFrame:
    try:
        with urllib.request.urlopen(url_descarga, timeout=30) as resp:
            texto = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        with urllib.request.urlopen(url_descarga, timeout=30) as resp:
            texto = resp.read().decode("latin-1", errors="ignore")

    registros = []

    for linea in texto.splitlines():
        linea = linea.strip()

        if not linea or linea.startswith("FF") or linea.startswith("->"):
            continue

        numeros = re.findall(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", linea.replace(",", " "))

        if len(numeros) < 2:
            continue

        try:
            x = float(numeros[0])
            y = float(numeros[1])
        except Exception:
            continue

        if not (100000 <= abs(x) <= 1000000 and 1000000 <= abs(y) <= 10000000):
            continue

        registros.append({"X": x, "Y": y, "YACIMIENTO": ""})

    return pd.DataFrame(registros, columns=["X", "Y", "YACIMIENTO"])

def simplificar_lineas_2d_render(lineas_2d: pd.DataFrame, max_puntos_total=18000) -> pd.DataFrame:
    if lineas_2d.empty:
        return lineas_2d

    datos = lineas_2d.dropna(subset=["X", "Y"]).copy()
    total_puntos = len(datos)

    if total_puntos <= max_puntos_total:
        return lineas_2d

    capas = datos["CAPA"].dropna().astype(str).unique()
    max_puntos_por_capa = max(250, int(max_puntos_total / max(1, len(capas))))
    salida = []

    for nombre_capa in capas:
        linea = datos[datos["CAPA"].astype(str) == nombre_capa].copy()

        if linea.empty:
            continue

        paso = max(1, int(np.ceil(len(linea) / max_puntos_por_capa)))
        linea_simple = linea.iloc[::paso].copy()

        if not linea_simple.empty and linea_simple.index[-1] != linea.index[-1]:
            linea_simple = pd.concat([linea_simple, linea.tail(1)], ignore_index=True)

        salida.append(linea_simple)
        separador = linea_simple.tail(1).copy()
        separador[["X", "Y", "LON", "LAT"]] = np.nan
        salida.append(separador)

    if not salida:
        return lineas_2d.iloc[0:0].copy()

    return pd.concat(salida, ignore_index=True)

@st.cache_data(ttl=CACHE_TTL_ARCHIVOS_DINAMICOS, show_spinner=False)
def load_lineas_2d_github(cache_version=2) -> pd.DataFrame:
    columnas = ["CAPA", "X", "Y", "LON", "LAT", "COLOR", "WIDTH", "YACIMIENTO"]
    registros = []

    try:
        with urllib.request.urlopen(URL_LINEAS_GITHUB_API, timeout=20) as resp:
            archivos = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        st.warning(f"No se pudo listar la carpeta Lineas de GitHub: {exc}")
        return pd.DataFrame(columns=columnas)

    if not isinstance(archivos, list):
        return pd.DataFrame(columns=columnas)

    transformer = Transformer.from_crs(
        "EPSG:26714",
        "EPSG:4326",
        always_xy=True
    )

    colores_lineas = [
        "#7C3AED", "#2563EB", "#059669", "#F97316", "#DC2626", "#0891B2",
        "#9333EA", "#16A34A", "#EA580C", "#4F46E5", "#BE123C", "#0D9488"
    ]

    archivos_validos = [
        a for a in archivos
        if a.get("type") == "file"
        and Path(a.get("name", "")).suffix.lower() in [".xlsx", ".xls", ".csv", ".txt"]
    ]

    archivos_txt = [
        a for a in archivos_validos
        if Path(a.get("name", "")).suffix.lower() == ".txt"
    ]

    if archivos_txt:
        archivos_validos = archivos_txt

    for idx, archivo in enumerate(archivos_validos):
        nombre_archivo = archivo.get("name", "")
        url_descarga = archivo.get("download_url")
        extension = Path(nombre_archivo).suffix.lower()

        if not url_descarga:
            continue

        try:
            if extension in [".xlsx", ".xls"]:
                with urllib.request.urlopen(url_descarga, timeout=30) as resp:
                    contenido = BytesIO(resp.read())
                df_linea_raw = pd.read_excel(contenido)
                df_linea = _preparar_dataframe_linea_2d(df_linea_raw)
            elif extension == ".txt":
                df_linea = _leer_linea_2d_txt_url(url_descarga)
            else:
                df_linea_raw = pd.read_csv(url_descarga, sep=None, engine="python")
                df_linea = _preparar_dataframe_linea_2d(df_linea_raw)
        except Exception as exc:
            st.warning(f"No se pudo leer {nombre_archivo} desde GitHub: {exc}")
            continue

        if df_linea.empty:
            continue

        nombre_capa = Path(nombre_archivo).stem
        color = colores_lineas[idx % len(colores_lineas)]
        lon, lat = transformer.transform(
            df_linea["X"].astype(float).values,
            df_linea["Y"].astype(float).values
        )

        df_linea["LON"] = lon
        df_linea["LAT"] = lat

        for _, row in df_linea.iterrows():
            registros.append({
                "CAPA": nombre_capa,
                "X": row["X"],
                "Y": row["Y"],
                "LON": row["LON"],
                "LAT": row["LAT"],
                "COLOR": color,
                "WIDTH": 3,
                "YACIMIENTO": row.get("YACIMIENTO", "")
            })

        registros.append({
            "CAPA": nombre_capa,
            "X": None,
            "Y": None,
            "LON": None,
            "LAT": None,
            "COLOR": color,
            "WIDTH": 3,
            "YACIMIENTO": ""
        })

    return pd.DataFrame(registros, columns=columnas)

@st.cache_data(show_spinner=False)
def load_lineas_2d_shapefiles(cache_version=2) -> pd.DataFrame:
    columnas = ["CAPA", "X", "Y", "LON", "LAT", "COLOR", "WIDTH"]
    registros = []

    try:
        import shapefile as pyshp
        from pyproj import CRS
    except Exception as exc:
        st.warning(f"No se pudieron cargar las líneas 2D. Falta instalar pyshp/pyproj: {exc}")
        return pd.DataFrame(columns=columnas)

    transformer_default = Transformer.from_crs(
        "EPSG:26714",
        "EPSG:4326",
        always_xy=True
    )

    for capa in CAPAS_LINEAS_2D:
        shp_path = DIR_SHAPEFILES_LINEAS_2D / capa["archivo"]

        if not shp_path.exists():
            continue

        transformer = transformer_default
        prj_path = shp_path.with_suffix(".prj")

        if prj_path.exists():
            try:
                crs_origen = CRS.from_wkt(prj_path.read_text(encoding="utf-8", errors="ignore"))
                transformer = Transformer.from_crs(crs_origen, "EPSG:4326", always_xy=True)
            except Exception:
                transformer = transformer_default

        try:
            reader = pyshp.Reader(str(shp_path))
        except Exception as exc:
            st.warning(f"No se pudo leer el shapefile {shp_path.name}: {exc}")
            continue

        for shape in reader.shapes():
            puntos = shape.points
            partes = list(shape.parts) + [len(puntos)]

            for i in range(len(partes) - 1):
                parte = puntos[partes[i]:partes[i + 1]]

                for x, y in parte:
                    lon, lat = transformer.transform(float(x), float(y))
                    registros.append({
                        "CAPA": capa["nombre"],
                        "X": float(x),
                        "Y": float(y),
                        "LON": lon,
                        "LAT": lat,
                        "COLOR": capa.get("color", "#7C3AED"),
                        "WIDTH": capa.get("width", 3)
                    })

                registros.append({
                    "CAPA": capa["nombre"],
                    "X": None,
                    "Y": None,
                    "LON": None,
                    "LAT": None,
                    "COLOR": capa.get("color", "#7C3AED"),
                    "WIDTH": capa.get("width", 3)
                })

    return pd.DataFrame(registros, columns=columnas)
#######Mapa con tiempo
#def mapa_burbujas(df_base: pd.DataFrame, df_coord: pd.DataFrame, modo_mapa="TERM"):


@st.cache_data(show_spinner="Cargando base Operativas...")
def load_operativas():

    posibles_archivos = [
        Path("Operativas.xlsx"),
        Path("operativas.xlsx"),
        Path("./Operativas.xlsx"),
        Path("./data/Operativas.xlsx"),
        Path("./Data/Operativas.xlsx")
    ]

    archivo_operativas = None

    for archivo in posibles_archivos:
        if archivo.exists():
            archivo_operativas = archivo
            break

    if archivo_operativas is None:
        st.error("No se encontró Operativas.xlsx. Revisa que esté en la misma carpeta que app.py o en /data.")
        st.write("Carpeta actual:", Path.cwd())
        st.write("Archivos detectados:", [p.name for p in Path.cwd().glob("*")])
        return pd.DataFrame()

    op = pd.read_excel(archivo_operativas)
    op = op.loc[:, ~op.columns.astype(str).str.startswith("Unnamed")]
    op = normalizar_columnas(op)

    cols_req = ["ALIAS", "SIST", "YACIMIENTO", "ESTADO"]

    faltantes = [c for c in cols_req if c not in op.columns]

    if faltantes:
        st.error(f"Faltan columnas en Operativas: {faltantes}")
        st.write(op.columns.tolist())
        return pd.DataFrame()

    op = op[cols_req].copy()

    op["ALIAS"] = op["ALIAS"].astype(str).str.strip()
    op["SIST"] = op["SIST"].astype(str).str.strip().str.upper()
    op["YACIMIENTO"] = op["YACIMIENTO"].astype(str).str.strip().str.upper()
    op["ESTADO"] = op["ESTADO"].astype(str).str.strip().str.upper()

    op = op[
        op["ALIAS"].notna() &
        op["ALIAS"].str.upper().ne("NAN") &
        op["ALIAS"].str.strip().ne("")
    ].copy()

    op = op.drop_duplicates(subset=["ALIAS"])

    return op

def preparar_presiones_mapa_compartidas(yacimiento, fecha_referencia=None):
    version = Path(ruta_db).stat()
    return _preparar_presiones_mapa_versionada(
        yacimiento, fecha_referencia, str(Path(ruta_db).resolve()),
        version.st_mtime_ns, version.st_size
    )


@st.cache_data(ttl=300, show_spinner=False)
def _preparar_presiones_mapa_versionada(yacimiento, fecha_referencia,
                                       archivo_db, db_version, db_size):
    pres = _load_presiones_versionada(archivo_db, db_version, db_size)
    pres = pres[
        normalizar_clave_texto(pres["YACIMIENTO"]) == str(yacimiento).strip().upper()
    ].copy()
    columnas = [
        "TERMINACION", "YACIMIENTO", "POZO", "FECHA_PRESION", "PRESION_MAPA",
        "TEMPERATURA_MAPA", "N_MEDICIONES", "DIF_DIAS_REF", "CIMA X UTM", "CIMA Y UTM"
    ]
    if pres.empty:
        return pd.DataFrame(columns=columnas)
    referencia = pres["FECHA"].max() if fecha_referencia is None else fecha_referencia
    seleccion = seleccionar_presiones_mapa(
        pres, fecha_ref=referencia, modo_presion="Última disponible",
        ventana_meses=24, dias_promedio=30, ventana_anios_ultima=7
    )
    if seleccion.empty:
        return pd.DataFrame(columns=columnas)
    # Las coordenadas deben corresponder a la misma base recargada.
    with sqlite3.connect(archivo_db) as conn:
        coord = pd.read_sql_query(f'SELECT * FROM "{TABLA_COORD}"', conn)
    coord = normalizar_columnas(coord)
    return unir_presiones_coordenadas(seleccion, coord)


def preparar_vectores_produccion_idpi(produccion):
    """Reutiliza las curvas de Produccion por pozo con dias calendario."""
    base = produccion.copy()
    # El indicador fue definido por calendario, sin depender de dias efectivos.
    base[COL_DIAS] = pd.to_datetime(base[COL_FECHA]).dt.days_in_month
    return calcular_columnas_produccion(base)


@st.cache_data(ttl=300, show_spinner="Calculando indicador de desempeño petrolero...")
def preparar_idpi_mapa(yacimiento):
    """Modelo v7: Qo6 usa seis meses productores no necesariamente consecutivos."""
    presiones = load_presiones()
    pres_mapa = preparar_presiones_mapa_compartidas(yacimiento)
    presiones_pozos = estimar_presiones_para_pozos(
        presiones, pres_mapa, load_coord(), load_table(TABLA_CONTORNO), yacimiento, solo_mapa=True
    )
    produccion = load_data(conservar_nulos=True)
    produccion = produccion.loc[
        normalizar_clave_texto(produccion[COL_YAC]) == str(yacimiento).strip().upper()
    ].copy()
    vectores = preparar_vectores_produccion_idpi(produccion)
    return calcular_idpi(
        produccion, presiones, load_muestreos_agua(), yacimiento,
        presiones_mapa=presiones_pozos, vectores_produccion=vectores
    )


def crear_heatmap_kriging_burbujas(
        mapa,
        contorno,
        x_col,
        y_col,
        variable,
        grid_n=350
    ):

        try:
            from pykrige.ok import OrdinaryKriging
            from matplotlib.path import Path as MplPath

            datos = mapa.copy()
            contorno = normalizar_columnas(contorno.copy())

            if "ORDEN" in contorno.columns:
                contorno = contorno.sort_values("ORDEN")

            datos[x_col] = pd.to_numeric(datos[x_col], errors="coerce")
            datos[y_col] = pd.to_numeric(datos[y_col], errors="coerce")
            datos[variable] = pd.to_numeric(datos[variable], errors="coerce")

            contorno["X"] = pd.to_numeric(contorno["X"], errors="coerce")
            contorno["Y"] = pd.to_numeric(contorno["Y"], errors="coerce")

            datos = datos.dropna(subset=[x_col, y_col, variable]).copy()
            contorno = contorno.dropna(subset=["X", "Y"]).copy()

            datos = datos.loc[datos[variable].gt(0)].copy()

            if variable in ["NP_BLS", "NP_12M_BLS", "NP_24M_BLS", "NP_60M_BLS", "WP_BLS", "WINJ_BLS"]:
                datos["VALOR_KRIGING"] = datos[variable] / 1000
                unidad = "mbl"

            elif variable == "GP_PC":
                datos["VALOR_KRIGING"] = datos[variable] / 1_000_000
                unidad = "mmpc"

            else:
                datos["VALOR_KRIGING"] = datos[variable]
                unidad = "%" if variable == "ULTIMO_WC" else (
                    "mb/mes" if variable == "NP_NORM_MB" else ""
                )

            # Varias terminaciones pueden compartir exactamente la misma cima.
            # Kriging necesita coordenadas espaciales únicas para evitar una
            # matriz singular; en esos casos usamos el promedio en la coordenada.
            datos_interp = (
                datos.groupby([x_col, y_col], as_index=False)["VALOR_KRIGING"]
                .mean()
            )

            if len(datos_interp) < 3:
                st.warning(
                    "No hay suficientes coordenadas únicas para interpolar. "
                    f"Pozos con dato: {len(datos)} · Coordenadas únicas: {len(datos_interp)}"
                )
                return None

            if datos_interp["VALOR_KRIGING"].nunique() < 2:
                st.warning("La variable tiene muy poca variación; por eso el mapa se ve de un solo color.")
                return None

            x = datos_interp[x_col].values.astype(float)
            y = datos_interp[y_col].values.astype(float)
            z_real = datos_interp["VALOR_KRIGING"].values.astype(float)
            usar_escala_log_np = variable in [
                "NP_BLS", "NP_12M_BLS", "NP_24M_BLS", "NP_60M_BLS", "WP_BLS", "WINJ_BLS", "NP_NORM_MB"
            ]
            # Las acumuladas y Np normalizada tienen distribuciones sesgadas.
            # El logaritmo evita que los extremos dominen el variograma.
            z = np.log1p(z_real) if usar_escala_log_np else z_real

            xi = np.linspace(contorno["X"].min(), contorno["X"].max(), grid_n)
            yi = np.linspace(contorno["Y"].min(), contorno["Y"].max(), grid_n)

            XI, YI = np.meshgrid(xi, yi)

            try:
                # Misma configuración visual/estadística usada por Presiones.
                OK = OrdinaryKriging(
                    x,
                    y,
                    z,
                    variogram_model="spherical" if usar_escala_log_np else "exponential",
                    verbose=False,
                    enable_plotting=False,
                    nlags=2 if usar_escala_log_np else 6,
                    weight=True
                )
                zi, _ = OK.execute("grid", xi, yi)
                zi = np.array(zi, dtype=float)
            except Exception:
                # Respaldo para distribuciones que producen una matriz singular
                # en PyKrige. Conserva el grid en lugar de dejar el mapa vacío.
                from scipy.interpolate import griddata
                puntos = np.column_stack([x, y])
                zi = griddata(puntos, z, (XI, YI), method="linear")
                if np.isnan(zi).any():
                    zi_nearest = griddata(puntos, z, (XI, YI), method="nearest")
                    zi = np.where(np.isnan(zi), zi_nearest, zi)

            if usar_escala_log_np:
                # Regresar la superficie a mb para conservar unidades reales
                # en la barra de color y en la información emergente.
                zi = np.expm1(zi)
                zi = np.maximum(zi, 0)

            poly = MplPath(contorno[["X", "Y"]].values)
            puntos_grid = np.vstack((XI.ravel(), YI.ravel())).T
            mask = poly.contains_points(puntos_grid).reshape(XI.shape)

            zi_masked = np.where(mask, zi, np.nan)

            
            if variable in ["NP_BLS", "NP_12M_BLS", "NP_24M_BLS", "NP_60M_BLS"]:
                zmin = np.nanpercentile(z_real, 30)
                zmax = np.nanpercentile(z_real, 70)
            else:
                zmin = np.nanpercentile(z_real, 10)
                zmax = np.nanpercentile(z_real, 90)

            #zmin = np.nanmin(z)
            #zmax = np.nanmax(z)

            if zmax <= zmin:
                zmin, zmax = np.nanmin(z_real), np.nanmax(z_real)
            # Los limites de color no deben truncar los valores interpolados.

            return xi, yi, zi_masked, datos, zmin, zmax, unidad

        except Exception as e:
            st.warning(f"No se pudo generar el heatmap con Kriging: {e}")
            return None

@st.cache_data(ttl=300, show_spinner=False)
def preparar_radios_evaluacion_cache(db_version, version_radios=7):
    import radios_evaluacion as _radios_eval
    if getattr(_radios_eval, "VERSION_RADIOS", 0) != 7:
        _radios_eval = importlib.reload(_radios_eval)
    return _radios_eval.leer_evaluaciones(ruta_db)


def mostrar_estilo_panel_mapas():
    st.markdown(
        """
        <div class="map-filter-panel-marker"></div>
        <style>
        div[data-testid="column"]:has(.map-filter-panel-marker),
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) {
            background: linear-gradient(180deg, #2F363D 0%, #252B31 100%);
            border: 1px solid #1F252B;
            border-radius: 8px;
            padding: 12px 12px 18px 12px;
            box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) .map-panel-title,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) .map-panel-title {
            background: #20262D;
            border: 1px solid #111827;
            border-radius: 6px;
            color: #E5E7EB;
            font-size: 15px;
            font-weight: 800;
            letter-spacing: .2px;
            padding: 8px 10px;
            margin-bottom: 10px;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) .map-panel-section,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) .map-panel-section {
            color: #AEB7C2;
            font-size: 10px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: .65px;
            margin: 14px 0 6px 0;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) label,
        div[data-testid="column"]:has(.map-filter-panel-marker) p,
        div[data-testid="column"]:has(.map-filter-panel-marker) span,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) label,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) p,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) span {
            color: #DDE4EC !important;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 12px;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-testid="stCheckbox"],
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-testid="stRadio"],
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-testid="stCheckbox"],
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-testid="stRadio"] {
            margin-top: -3px;
            margin-bottom: -4px;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-testid="stSelectbox"] label,
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-testid="stDateInput"] label,
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-testid="stRadio"] label,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-testid="stSelectbox"] label,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-testid="stDateInput"] label,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-testid="stRadio"] label {
            color: #F3F4F6 !important;
            font-weight: 700;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="select"] > div,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="select"] > div {
            background-color: #1F252B !important;
            border-color: #4B5563 !important;
            border-radius: 6px;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="select"] span,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="select"] span,
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="select"] div,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="select"] div,
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="select"] input,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="select"] input {
            color: #F9FAFB !important;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="select"] svg,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="select"] svg {
            color: #F9FAFB !important;
            fill: #F9FAFB !important;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) div[data-baseweb="input"] > div,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) div[data-baseweb="input"] > div {
            background-color: #FFFFFF;
            border-color: #4B5563;
            border-radius: 6px;
        }
        div[data-testid="column"]:has(.map-filter-panel-marker) hr,
        div[data-testid="stColumn"]:has(.map-filter-panel-marker) hr {
            border-color: #46505A;
            margin: 12px 0;
        }
        </style>
        <div class="map-panel-title">Mapa</div>
        """,
        unsafe_allow_html=True
    )


def mapa_burbujas(
    df_base: pd.DataFrame,
    df_coord: pd.DataFrame,
    modo_mapa="TERM",
    pozos_destacados=None,
    mostrar_instalaciones_gis=False,
    incluir_campanas_global=True,
    incluir_rma_global=True,
    forzar_campanas_global=False,
    modulo_animado=False,
    es_modulo_mapas=False
):
    """Mapa de burbujas con opción Todos desde Operativas y mapas por yacimiento sin modificar."""

    st.markdown(
        "<div class='section-title'>Mapa</div>",
        unsafe_allow_html=True
    )

    color_nombre_pozo = "#595959" if es_modulo_mapas else "black"
    seleccion_animada = False
    if modulo_animado:
        st.subheader("Modo Animado")
        seleccion_animada = st.radio(
            "Modalidad de animación",
            ["Por yacimiento (actual)", "Pozos seleccionados y gráficos sincronizados"],
            key="modalidad_animada"
        ) == "Pozos seleccionados y gráficos sincronizados"

    coord = df_coord.copy()

    contorno, asignacion = load_contorno_asignacion()
    acum = preparar_acumuladas_mapa().copy()
    if es_modulo_mapas:
        acum["NP_60M_BLS"] = acum["NP_60M_CAL_BLS"]

    destacados_cache = tuple(
        str(p).strip() for p in (pozos_destacados or [])
    )
    mapa = preparar_base_mapa_cache(
        df_coord,
        modo_mapa=modo_mapa,
        pozos_destacados=destacados_cache,
        revision_estados=(Path(ruta_db).stat().st_mtime_ns, Path(ruta_db).stat().st_size)
    ).copy()
    if es_modulo_mapas:
        mapa["NP_60M_BLS"] = mapa[COL_POZO].map(acum.set_index(COL_POZO)["NP_60M_BLS"])
    ultimo_wc = calcular_ultimo_wc_mapa()

    cols_acum = [
        "NP_BLS",
        "WP_BLS",
        "GP_PC",
        "WINJ_BLS",
        "MESES_OPERANDO",
        "NP_NORM_MB",
        "NP_12M_BLS",
        "NP_24M_BLS",
        "NP_60M_BLS"
    ]

    mapa[cols_acum] = mapa[cols_acum].fillna(0)

    if "RADIO DRENE" in mapa.columns:
        mapa["RADIO DRENE"] = pd.to_numeric(mapa["RADIO DRENE"], errors="coerce")
    else:
        mapa["RADIO DRENE"] = np.nan

    if "POZO" not in mapa.columns:
        mapa["POZO"] = mapa[COL_POZO]

    # =====================================================
    # FUNCIONES / COLORES
    # =====================================================
    def normalizar_estado(valor):
        v = str(valor).strip().upper()
        v = unicodedata.normalize("NFKD", v)
        v = "".join(c for c in v if not unicodedata.combining(c))
        v = v.replace(".", "")
        v = " ".join(v.split())

        if v in ["", "NAN", "NONE", "SIN ESTADO"]:
            return "SIN ESTADO"
        elif v in ["OP", "OPERANDO"]:
            return "OP"
        elif v in ["NOP", "NO OPERANDO"]:
            return "NOP"
        elif v == "CCP":
            return "CCP"
        elif v == "CSP":
            return "CSP"
        elif v in ["IA", "INY", "INYECTOR", "INYECTOR DE AGUA", "INYECCION"]:
            return "IA"
        elif v in ["IA OPERANDO", "INYECTOR DE AGUA OPERANDO"]:
            return "IA OPERANDO"
        elif v in ["INY", "INYECTOR", "INYECCION", "INYECCIÓN"]:
            return "INY"
        elif v in ["PROG TAPONAMIENTO", "PROG TAPONADO", "PROG. TAPONAMIENTO"]:
            return "PROG TAPONAMIENTO"
        elif v in ["TAPONADO", "TAP"]:
            return "TAPONADO"
        elif v in ["IMPRODUCTIVO", "IMPROD"]:
            return "IMPRODUCTIVO"
        else:
            return v

    mapa["ESTADO_MAPA"] = mapa["ESTADO"].apply(normalizar_estado)

    colores_estado_base = {
        "OP": "#00A65A",
        "NOP": "#000000",
        "CCP": "#FFD700",
        "CSP": "#DC143C",
        "INY": "#0000FF",
        "IA": "#0000FF",
        "IA OPERANDO": "#00BFFF",
        "PROG TAPONAMIENTO": "#BA55D3",
        "TAPONADO": "#808080",
        "IMPRODUCTIVO": "#8B4513",
        "SIN ESTADO": "#7F8C8D"
    }

    colores_estado_extra = [
        "#E67E22",
        "#9B59B6",
        "#1ABC9C",
        "#34495E",
        "#E84393",
        "#2ECC71",
        "#D35400",
        "#5DADE2",
        "#8E44AD",
        "#A3A500",
        "#C0392B",
        "#16A085",
        "#2E86C1",
        "#6C3483",
    ]

    def etiqueta_estado_mapa(estado):
        estado_txt = str(estado).strip()
        etiquetas = {
            "OP": "Operando",
            "NOP": "Nop",
            "CCP": "Cerrado C/Posibilidades",
            "CSP": "Cerrado S/Posibilidades",
            "INY": "Inyector de Agua",
            "IA": "Inyector de Agua",
            "IA OPERANDO": "Inyector de Agua Operando",
            "PROG TAPONAMIENTO": "Prog. Taponamiento",
            "TAPONADO": "Taponado",
            "IMPRODUCTIVO": "Improductivo",
            "SIN ESTADO": "Sin Estado",
        }
        return etiquetas.get(estado_txt, estado_txt.title())

    def generar_leyenda_estados(estados):
        orden_preferido = [
            "OP",
            "NOP",
            "CCP",
            "CSP",
            "IA",
            "IA OPERANDO",
            "INY",
            "PROG TAPONAMIENTO",
            "TAPONADO",
            "IMPRODUCTIVO",
        ]
        estados_limpios = [
            str(e).strip()
            for e in pd.Series(estados).dropna().unique()
            if str(e).strip() and str(e).strip() != "SIN ESTADO"
        ]
        estados_ordenados = [
            e for e in orden_preferido
            if e in estados_limpios
        ] + sorted([e for e in estados_limpios if e not in orden_preferido])

        leyenda = {}
        idx_extra = 0
        for estado in estados_ordenados:
            if estado in colores_estado_base:
                leyenda[estado] = colores_estado_base[estado]
            else:
                leyenda[estado] = colores_estado_extra[idx_extra % len(colores_estado_extra)]
                idx_extra += 1
        return leyenda

    leyenda_estados = generar_leyenda_estados(mapa["ESTADO_MAPA"])

    leyenda_sap = {
        "BH": "#1F77B4",
        "BM": "#00A65A",
        "BN": "#F39C12",
        "CP": "#8E44AD",
        "F": "#E74C3C",
        "IA": "#000000",
        "SIN SAP": "#7F8C8D"
    }

    color_variable = {
        "NP_BLS": "green",
        "WP_BLS": "blue",
        "WINJ_BLS": "cyan",
        "GP_PC": "red",
        "ULTIMO_WC": "deepskyblue",
        "NP_NORM_MB": "orange"
    }

    # Escala solicitada: azul -> cian -> verde -> amarillo -> naranja -> rojo.
    escala_parula = [
        [0.00, "#1600B8"],
        [0.12, "#001CFF"],
        [0.25, "#008CFF"],
        [0.38, "#00E5F0"],
        [0.50, "#42F59E"],
        [0.62, "#C8FF35"],
        [0.72, "#FFF000"],
        [0.82, "#FF9A00"],
        [0.91, "#FF2A00"],
        [1.00, "#A80000"],
    ]
    escala_qoi_rangos = [
        [0.000, "#D62728"], [0.050, "#D62728"],
        [0.0501, "#F28E2B"], [0.100, "#F28E2B"],
        [0.1001, "#2CA02C"], [0.160, "#2CA02C"],
        [0.1601, "#1F77B4"], [1.000, "#1F77B4"],
    ]
    escala_np_5_rangos = [
        [0.0000, "#D62728"], [0.1000, "#D62728"],
        [0.1001, "#F28E2B"], [0.3333, "#F28E2B"],
        [0.3334, "#2CA02C"], [0.6667, "#2CA02C"],
        [0.6668, "#1F77B4"], [1.0000, "#1F77B4"],
    ]
    escala_np_5_ktia = [
        [0.0000, "#D62728"], [0.1000, "#D62728"],
        [0.1001, "#F28E2B"], [0.3333, "#F28E2B"],
        [0.3334, "#2CA02C"], [0.6667, "#2CA02C"],
        [0.6668, "#1F77B4"], [1.0000, "#1F77B4"],
    ]

    # =====================================================
    # FILTROS
    # =====================================================
    if es_movil():
        c1 = st.container()
        c2 = st.container()
        c3 = st.container()
        c4 = st.container()
    else:
        c1, c2, c3, c4 = st.columns([1.3, 1.3, 1.3, 1.3])

    yacs_mapa = sorted(mapa[COL_YAC].dropna().astype(str).unique())
    opcion_campanas_global = "Campañas 2011-2020 (169 pozos)"
    opcion_rma_global = "RMA con Qoi (todos los yacimientos)"

    mostrar_rangos_np_60m = False

    with c1:
        if forzar_campanas_global:
            yac_mapa = opcion_campanas_global
            st.caption("Vista del mapa")
            st.markdown(f"**{opcion_campanas_global}**")
        else:
            opciones_especiales = []
            if incluir_campanas_global:
                opciones_especiales.append(opcion_campanas_global)
            if incluir_rma_global:
                opciones_especiales.append(opcion_rma_global)
            key_yac_mapa = f"yac_mapa_burbujas_{modo_mapa}"
            if (
                (
                    not incluir_campanas_global
                    and st.session_state.get(key_yac_mapa) == opcion_campanas_global
                )
                or (
                    not incluir_rma_global
                    and st.session_state.get(key_yac_mapa) == opcion_rma_global
                )
            ):
                st.session_state[key_yac_mapa] = "Todos"
            yac_mapa = st.selectbox(
                "Yacimiento del mapa",
                options=(yacs_mapa if modulo_animado else ["Todos"] + opciones_especiales + yacs_mapa),
                key=key_yac_mapa
            )

    ver_todos_campo = yac_mapa == "Todos"
    ver_rma_global = yac_mapa == opcion_rma_global
    ver_campanas_global = yac_mapa in [opcion_campanas_global, opcion_rma_global]
    usar_panel_filtros_mapa = (not ver_todos_campo) and (modulo_animado or not es_movil())
    solo_acum_key = f"solo_pozos_con_acum_mapa_{modo_mapa}"
    mostrar_valores_key = f"mostrar_valores_burbujas_{modo_mapa}"
    if forzar_campanas_global:
        st.session_state[solo_acum_key] = False
        st.session_state[mostrar_valores_key] = False
    usar_listado_solo_prod = (
        not ver_todos_campo
        and modo_mapa != "RMA"
        and bool(st.session_state.get(solo_acum_key, False))
    )

    if usar_panel_filtros_mapa:
        if modulo_animado:
            panel_filtros_mapa = st.expander("Opciones adicionales del mapa", expanded=False)
            salida_mapa_burbujas = st.container()
        else:
            panel_filtros_mapa, salida_mapa_burbujas = st.columns([0.24, 0.76], gap="medium")

        if not modulo_animado:
            with panel_filtros_mapa:
                mostrar_estilo_panel_mapas()
   
    else:
        panel_filtros_mapa = None
        salida_mapa_burbujas = st

    # =====================================================
    # SI ES TODOS: USAR OPERATIVAS + COORD SUPERFICIE
    # SI NO ES TODOS: MANTENER LÓGICA ACTUAL
    # =====================================================
    if ver_todos_campo:

        operativas = load_operativas()

        if operativas.empty:
            st.warning("No hay datos en Operativas para graficar.")
            return

        coord_superficie = coord.copy()
        coord_superficie = coord_superficie.loc[
            :,
            ~coord_superficie.columns.astype(str).str.startswith("Unnamed")
        ]
        coord_superficie = normalizar_columnas(coord_superficie)

        cols_coord_req = ["POZO", "SUP X UTM", "SUP Y UTM"]

        faltan_coord = [c for c in cols_coord_req if c not in coord_superficie.columns]

        if faltan_coord:
            st.error(f"Faltan columnas en Coord para mapa Todos: {faltan_coord}")
            st.write(coord_superficie.columns.tolist())
            return

        coord_superficie["POZO"] = coord_superficie["POZO"].astype(str).str.strip()

        coord_superficie = (
            coord_superficie[
                ["POZO", "SUP X UTM", "SUP Y UTM"]
            ]
            .dropna(subset=["POZO"])
            .drop_duplicates(subset=["POZO"])
            .copy()
        )

        mapa = operativas.merge(
            coord_superficie,
            left_on="ALIAS",
            right_on="POZO",
            how="left"
        )

        mapa["POZO"] = mapa["ALIAS"]
        mapa["SAP"] = mapa["SIST"]
        mapa[COL_YAC] = mapa["YACIMIENTO"]
        mapa["ESTADO_MAPA"] = mapa["ESTADO"].apply(normalizar_estado)

    else:

        if usar_listado_solo_prod:
            listado = load_listado()

            if listado.empty:
                st.warning("La tabla Listado está vacía; se mantiene la información de Coord.")
            else:
                if COL_YAC in listado.columns:
                    listado = listado[
                        listado[COL_YAC].astype(str).str.strip() == str(yac_mapa).strip()
                    ].copy()

                mapa = listado.merge(acum, on=COL_POZO, how="left")
                from mapas_resumen import preparar_identidad_mapa
                mapa = preparar_identidad_mapa(mapa)

                mapa = aplicar_estados_pozos(mapa)

                mapa = mapa.merge(
                    ultimo_wc,
                    on=COL_POZO,
                    how="left"
                )

                term_listado = load_term_perforados()
                mapa = mapa.merge(
                    term_listado,
                    on=COL_POZO,
                    how="left"
                )

                mapa["PERFORADO_TERM"] = mapa["PERFORADO_TERM"].fillna("No")
                mapa["POZO_RMA"] = "No"
                mapa["ULTIMO_WC"] = mapa["ULTIMO_WC"].fillna(0)

                cols_acum_listado = [
                    "NP_BLS",
                    "WP_BLS",
                    "GP_PC",
                    "WINJ_BLS",
                    "MESES_OPERANDO",
                    "NP_NORM_MB",
                    "NP_12M_BLS",
                    "NP_24M_BLS",
                    "NP_60M_BLS"
                ]
                mapa[cols_acum_listado] = mapa[cols_acum_listado].fillna(0)

                if "RADIO DRENE" in mapa.columns:
                    mapa["RADIO DRENE"] = pd.to_numeric(mapa["RADIO DRENE"], errors="coerce")
                else:
                    mapa["RADIO DRENE"] = np.nan

                if "POZO" not in mapa.columns:
                    mapa["POZO"] = mapa[COL_POZO]

                mapa["ESTADO_MAPA"] = mapa["ESTADO"].apply(normalizar_estado)

        if ver_campanas_global:
            fuente_historica = load_pozos_rma_qoi_mapa() if ver_rma_global else load_pozos_campanas_mapa()
            fuente_historica = fuente_historica.rename(columns={COL_YAC: "YACIMIENTO_FUENTE"})
            pozos_historicos = set(fuente_historica[COL_POZO_FISICO].astype(str))
            mapa = mapa[mapa["POZO"].astype(str).str.strip().isin(pozos_historicos)].copy()
            mapa["_TIENE_COORD"] = (
                mapa.get("FONDO X UTM", pd.Series(index=mapa.index, dtype=float)).notna()
                & mapa.get("FONDO Y UTM", pd.Series(index=mapa.index, dtype=float)).notna()
            ).astype(int)
            mapa = (
                mapa.sort_values("_TIENE_COORD", ascending=False)
                .drop_duplicates(subset=["POZO"], keep="first")
                .drop(columns=["_TIENE_COORD"])
            )
            mapa = mapa.merge(
                fuente_historica,
                left_on="POZO",
                right_on=COL_POZO_FISICO,
                how="inner",
                suffixes=("", "_FUENTE")
            )
            if not ver_rma_global:
                # La terminacion de TERM es la llave correcta hacia Produccion.
                # Sustituye las acumuladas de la fila de coordenadas (que puede
                # pertenecer a otra terminacion del mismo pozo fisico).
                cols_np_campana = ["NP_BLS", "NP_12M_BLS", "NP_60M_BLS"]
                acum_term = acum[[COL_POZO] + cols_np_campana].copy()
                acum_term = acum_term.rename(
                    columns={
                        COL_POZO: f"{COL_POZO}_FUENTE",
                        **{col: f"{col}_TERM" for col in cols_np_campana}
                    }
                )
                mapa = mapa.merge(acum_term, on=f"{COL_POZO}_FUENTE", how="left")
                for col_np in cols_np_campana:
                    mapa[col_np] = pd.to_numeric(mapa[f"{col_np}_TERM"], errors="coerce").fillna(0)
                mapa = mapa.drop(columns=[f"{col}_TERM" for col in cols_np_campana])
            yac_fuente_valido = ~mapa["YACIMIENTO_FUENTE"].isin(["", "-", "NAN", "NONE"])
            mapa[COL_YAC] = mapa["YACIMIENTO_FUENTE"].where(yac_fuente_valido, mapa[COL_YAC])
        else:
            mapa = mapa[mapa[COL_YAC].astype(str) == str(yac_mapa)].copy()

    from mapas_resumen import preparar_identidad_mapa
    mapa = preparar_identidad_mapa(mapa)
    mapa = aplicar_estados_pozos(mapa, campo_completo=ver_todos_campo)
    mapa["ESTADO_MAPA"] = mapa["ESTADO"].apply(normalizar_estado)

    leyenda_estados = generar_leyenda_estados(mapa["ESTADO_MAPA"])
    colores_yacimiento_campanas = {
        "JSA": "#008000",
        "KTIA": "#0066CC",
        "KTIB": "#C026D3",
        "KTS": "#F28C28",
        "JAR": "#000000",
    }
    colores_anio_campanas = {
        2011: "#1F77B4", 2012: "#FF7F0E", 2013: "#2CA02C",
        2014: "#D62728", 2015: "#9467BD", 2016: "#8C564B",
        2017: "#E377C2", 2018: "#7F7F7F", 2019: "#BCBD22",
        2020: "#17BECF",
    }
    columna_color_historica = COL_YAC if ver_rma_global else "CAMPANA_ANIO"
    colores_agrupacion_historica = colores_yacimiento_campanas if ver_rma_global else colores_anio_campanas

    # =====================================================
    # COORDENADAS
    # =====================================================
    if ver_todos_campo:
        x_col = "SUP X UTM"
        y_col = "SUP Y UTM"

        if x_col not in mapa.columns or y_col not in mapa.columns:
            st.error("No existen las columnas SUP X UTM y SUP Y UTM para el mapa Todos.")
            return

    #else:
    #    x_col = "CIMA X UTM"
    #    y_col = "CIMA Y UTM"
    #
    #    if x_col not in mapa.columns or y_col not in mapa.columns:
    #        st.error("No existen las columnas CIMA X UTM y CIMA Y UTM en la tabla Coord.")
    #        return
    #
    #mapa[x_col] = pd.to_numeric(mapa[x_col], errors="coerce")
    #mapa[y_col] = pd.to_numeric(mapa[y_col], errors="coerce")
    #mapa = mapa.dropna(subset=[x_col, y_col]).copy()

    else:
        cols_req = ["CIMA X UTM", "CIMA Y UTM", "FONDO X UTM", "FONDO Y UTM"]
        faltan = [c for c in cols_req if c not in mapa.columns]

        if faltan:
            st.error(f"Faltan columnas de coordenadas en Coord: {faltan}")
            st.write(mapa.columns.tolist())
            return

        for c in cols_req:
            mapa[c] = pd.to_numeric(mapa[c], errors="coerce")

        if ver_campanas_global:
            mapa["X_MAPA"] = mapa["FONDO X UTM"]
            mapa["Y_MAPA"] = mapa["FONDO Y UTM"]
        else:
            mapa["X_MAPA"] = mapa["CIMA X UTM"].fillna(mapa["FONDO X UTM"])
            mapa["Y_MAPA"] = mapa["CIMA Y UTM"].fillna(mapa["FONDO Y UTM"])

        mapa["ORIGEN_COORD"] = np.where(
            (not ver_campanas_global) & mapa["CIMA X UTM"].notna() & mapa["CIMA Y UTM"].notna(),
            "CIMA",
            "FONDO"
        )

        x_col = "X_MAPA"
        y_col = "Y_MAPA"

    mapa[x_col] = pd.to_numeric(mapa[x_col], errors="coerce")
    mapa[y_col] = pd.to_numeric(mapa[y_col], errors="coerce")
    mapa = mapa.dropna(subset=[x_col, y_col]).copy()

    if seleccion_animada:
        historia = df_base.loc[df_base[COL_YAC].astype(str) == str(yac_mapa), COL_POZO]
        disponibles = sorted(set(mapa[COL_POZO].astype(str)) & set(historia.astype(str)))
        seleccion = salida_mapa_burbujas.multiselect(
            "Selecciona los pozos para animar", disponibles,
            key=f"seleccion_animada_{yac_mapa}"
        )
        if not seleccion:
            salida_mapa_burbujas.info("Selecciona uno o más pozos con historial para mostrar el mapa y sus gráficos.")
            return
        mapa = mapa[mapa[COL_POZO].astype(str).isin(seleccion)].copy()

    mostrar_presion_animada = False
    tipo_presion_animada = "Grid"
    if seleccion_animada and str(yac_mapa).strip().upper() == "JSA":
        mostrar_presion_animada = salida_mapa_burbujas.checkbox(
            "Mostrar presión animada (Kriging JSA)", value=False,
            key="presion_animada_jsa",
            help="Grid mensual con todas las presiones JSA disponibles y coordenadas; burbujas de los pozos seleccionados."
        )
        if mostrar_presion_animada:
            tipo_presion_animada = salida_mapa_burbujas.radio(
                "Presentación de la presión", ["Grid", "Contour"],
                horizontal=True, key="tipo_presion_animada_jsa",
                help="Contour muestra el mismo kriging con contornos de color suaves; no requiere recalcular las superficies."
            )
            salida_mapa_burbujas.caption(
                "Presión estimada en kg/cm²: promedio mensual y carry forward solo entre la primera y la última medición de cada pozo. "
                "Kriging esférico sobre grid 120 × 120 dentro del contorno, escala fija. "
                "Sin superficie cuando no hay al menos tres ubicaciones no alineadas."
            )

    # Esta capa es opcional; no consultar ni combinar inyectores hasta que el
    # usuario la active.
    inyectores_operando_mapa = pd.DataFrame()

    colores_localizaciones = {
        "PND": "#00A65A",
        "PRB": "#FFD700",
        "POS": "#0057FF"
    }
    localizaciones_mapa = pd.DataFrame()
    filtro_localizaciones = "Ninguno"

    def preparar_localizaciones_burbujas(tipo_localizaciones):
        loc = load_localizaciones()

        if loc.empty:
            return pd.DataFrame()

        if tipo_localizaciones == "126":
            if ver_todos_campo:
                return pd.DataFrame()
            loc = loc.loc[
                loc["ANO"].notna()
                & loc["YACIMIENTO"].str.strip().str.upper().eq(str(yac_mapa).strip().upper())
            ].copy()
        elif tipo_localizaciones == "196":
            if es_modulo_mapas and not ver_todos_campo:
                loc = loc.loc[
                    loc["YACIMIENTO"].astype(str).str.strip().str.upper()
                    == str(yac_mapa).strip().upper()
                ]

            col_196 = (
                loc["COLUMNA 1"]
                .dropna()
                .astype(str)
                .str.strip()
            )
            valores_196 = set(
                v.upper()
                for v in col_196
                if v and v.upper() not in ["NAN", "NONE"]
            )
            loc = loc[
                loc["COLUMNA 1"]
                .astype(str)
                .str.strip()
                .str.upper()
                .isin(valores_196)
            ].copy()
        else:
            # Las 315 localizaciones sí conservan el filtro del yacimiento.
            if ver_todos_campo:
                return pd.DataFrame()
            loc = loc[
                loc["YACIMIENTO"].astype(str).str.upper() == str(yac_mapa).upper()
            ].copy()

        if loc.empty:
            return pd.DataFrame()

        loc[x_col] = pd.to_numeric(loc["FONDO X"], errors="coerce")
        loc[y_col] = pd.to_numeric(loc["FONDO Y"], errors="coerce")
        loc = loc.dropna(subset=[x_col, y_col]).copy()
        loc["COLOR_LOCALIZACION"] = loc["CATEGORIA"].map(colores_localizaciones).fillna("#7F8C8D")

        return loc

    def preparar_muestreos_agua_burbujas(mapa_base, fecha_inicio=None):
        muestreos = load_muestreos_agua()

        if muestreos.empty or ver_todos_campo:
            return pd.DataFrame()

        cols_mapa_req = ["TERMINACION", "POZO", COL_YAC, x_col, y_col]
        if any(c not in mapa_base.columns for c in cols_mapa_req):
            return pd.DataFrame()

        muestreos = muestreos.copy()
        muestreos["TERMINACION"] = muestreos["TERMINACION"].astype(str).str.strip()
        muestreos["% AGUA LAB"] = pd.to_numeric(muestreos["% AGUA LAB"], errors="coerce")
        muestreos["FECHA MUESTREO"] = convertir_fechas(muestreos["FECHA MUESTREO"])
        muestreos = muestreos.dropna(subset=["TERMINACION", "% AGUA LAB", "FECHA MUESTREO"])

        if fecha_inicio is not None:
            fecha_inicio = pd.to_datetime(fecha_inicio).normalize()
            muestreos = muestreos[muestreos["FECHA MUESTREO"] >= fecha_inicio].copy()

        if muestreos.empty:
            return pd.DataFrame()

        muestreos_ult = (
            muestreos.sort_values(["TERMINACION", "FECHA MUESTREO"])
            .groupby("TERMINACION", as_index=False)
            .tail(1)
        )

        coord_muestreos = (
            mapa_base[cols_mapa_req]
            .dropna(subset=["TERMINACION", x_col, y_col])
            .drop_duplicates(subset=["TERMINACION"])
            .copy()
        )
        coord_muestreos["TERMINACION"] = coord_muestreos["TERMINACION"].astype(str).str.strip()

        muestreos_mapa = muestreos_ult.merge(
            coord_muestreos,
            on="TERMINACION",
            how="inner",
            suffixes=("_MUESTREO", "")
        )

        if "POZO" not in muestreos_mapa.columns and "POZO_MUESTREO" in muestreos_mapa.columns:
            muestreos_mapa["POZO"] = muestreos_mapa["POZO_MUESTREO"]

        muestreos_mapa = muestreos_mapa[
            muestreos_mapa[COL_YAC].astype(str).str.upper() == str(yac_mapa).upper()
        ].copy()

        if muestreos_mapa.empty:
            return pd.DataFrame()

        max_agua_lab = muestreos_mapa["% AGUA LAB"].max()
        if max_agua_lab > 0:
            muestreos_mapa["SIZE_MUESTREO"] = 10 + (muestreos_mapa["% AGUA LAB"] / max_agua_lab) * 28
        else:
            muestreos_mapa["SIZE_MUESTREO"] = 10

        muestreos_mapa["ETIQUETA_MUESTREO"] = muestreos_mapa["% AGUA LAB"].map(lambda v: f"{v:,.1f}%")

        return muestreos_mapa.dropna(subset=[x_col, y_col]).copy()

    animar_key = f"modo_animado_burbujas_{modo_mapa}_{yac_mapa}"
    tipo_mapa_key = f"tipo_mapa_burbujas_{modo_mapa}_{yac_mapa}"
    solo_acum_key = f"solo_pozos_con_acum_mapa_{modo_mapa}"
    mostrar_valores_key = f"mostrar_valores_burbujas_{modo_mapa}"
    st.session_state[animar_key] = bool(modulo_animado)
    if forzar_campanas_global:
        st.session_state[animar_key] = False
    animar_tiempo_activo = bool(st.session_state.get(animar_key, False)) and not ver_todos_campo

    if animar_tiempo_activo:
        st.session_state[tipo_mapa_key] = "Mapa Burbujas"
        st.session_state[solo_acum_key] = False
        st.session_state[mostrar_valores_key] = False

    if usar_panel_filtros_mapa:
        with panel_filtros_mapa:
            #st.markdown("##### Tipo de mapa")
            #st.markdown("<div class='map-panel-section'>Tipo de mapa</div>", unsafe_allow_html=True)
            st.markdown(
                """
                <style>
                div[data-testid="stRadio"] {
                    margin-bottom: -1.2rem;
                }
                div[data-testid="stRadio"] ~ div[data-testid="stCheckbox"]:first-of-type {
                    margin-top: -0.9rem;
                }
                </style>
                """,
                unsafe_allow_html=True
            )

            if forzar_campanas_global:
                tipo_mapa = "Mapa Burbujas"
                st.session_state[tipo_mapa_key] = tipo_mapa
            else:
                if animar_tiempo_activo:
                    opciones_tipo_mapa = ["Mapa Burbujas"]
                else:
                    opciones_tipo_mapa = ["Mapa Burbujas"]
                    if mostrar_instalaciones_gis and not ver_todos_campo:
                        opciones_tipo_mapa.append("Mapa Grid")
                    opciones_tipo_mapa.append("Mapa GIS")

                tipo_mapa = st.radio(
                    "Tipo de mapa",
                    opciones_tipo_mapa,
                    horizontal=False,
                    key=tipo_mapa_key
                )

            if forzar_campanas_global:
                animar_tiempo = False
            else:
                animar_tiempo = modulo_animado

            if animar_tiempo:
                tipo_mapa = "Mapa Burbujas"
                solo_pozos_con_acum = False
                mostrar_etiquetas_burbujas = False

    control_variable_mapa = panel_filtros_mapa if usar_panel_filtros_mapa else c2

    with control_variable_mapa:

        if ver_campanas_global:
            variable = "YACIMIENTO_CAMPANA"
            st.caption("RMA con Qoi · Color por yacimiento" if ver_rma_global else "Campañas 2011-2020 · Color por año")
        elif ver_todos_campo:

            variable = st.selectbox(
                "Variable de burbuja",
                ["ESTADO", "SAP"],
                format_func=lambda x: {
                    "ESTADO": "Estado de pozos",
                    "SAP": "SAP"
                }[x],
                key=f"variable_mapa_burbujas_{modo_mapa}_todos"
            )

        else:
            #st.markdown("##### Variable de burbuja")
            if usar_panel_filtros_mapa:
                st.markdown("<div class='map-panel-section'>Variable de burbuja</div>", unsafe_allow_html=True)

            variables_burbuja_mapa = [
                "NP_BLS", "WP_BLS", "WINJ_BLS", "GP_PC", "ULTIMO_WC", "NP_NORM_MB",
                "NP_12M_BLS", "NP_24M_BLS"
            ]
            if es_modulo_mapas:
                variables_burbuja_mapa.append("NP_60M_BLS")
            if tipo_mapa == "Mapa Grid":
                if "NP_60M_BLS" not in variables_burbuja_mapa:
                    variables_burbuja_mapa.append("NP_60M_BLS")
                variables_burbuja_mapa.append("IDPI")

            clave_variable_grid = f"variable_mapa_burbujas_{modo_mapa}_grid"
            if st.session_state.get(clave_variable_grid) == "AGUA_LAB":
                st.session_state[clave_variable_grid] = "NP_BLS"

            variable = st.selectbox(
                "Variable de burbuja",
                variables_burbuja_mapa,
                format_func=lambda x: {
                    "NP_BLS": "Aceite acumulado, Np [mb]",
                    "WP_BLS": "Agua acumulada, Wp [mb]",
                    "WINJ_BLS": "Agua inyectada acumulada, Winj [mb]",
                    "GP_PC": "Gas acumulado, Gp [mpc]",
                    "ULTIMO_WC": "Último % Agua [%]",
                    "NP_NORM_MB": "Producción Acumulada Normalizada [mb/mes]",
                    "NP_12M_BLS": "Aceite acumulado primeros 12 meses [mb]",
                    "NP_24M_BLS": "Aceite acumulado primeros 24 meses [mb]",
                    "NP_60M_BLS": "Aceite acumulado primeros 60 meses [mb]",
                    "IDPI": "Indicador de desempeño petrolero [0–100]"
                }[x],
                key=f"variable_mapa_burbujas_{modo_mapa}_{'grid' if tipo_mapa == 'Mapa Grid' else 'base'}"
            )

            if es_modulo_mapas and variable == "NP_60M_BLS" and tipo_mapa != "Mapa Grid":
                mostrar_rangos_np_60m = st.checkbox(
                    "Mostrar acumulada de 60 meses por rangos",
                    value=False,
                    key="rangos_np_60m_mapas",
                    help="Verde: >100 mb; naranja: 50 a 100 mb; rojo: <50 mb."
                )
                if mostrar_rangos_np_60m:
                    st.caption("Verde: >100 mb | Naranja: 50 a 100 mb | Rojo: <50 mb")

    control_zoom_mapa = c3 if ver_todos_campo else c2

    with control_zoom_mapa:
        pozos_mapa = set(mapa["POZO"].dropna().astype(str).str.strip())

        # Los controles de capas aparecen más abajo, pero su estado ya está
        # disponible al iniciar el rerun. Así el buscador puede incorporar las
        # 196 localizaciones en cuanto se activa el filtro.
        clave_chk_196 = f"filtro_term_loc_196_chk_{modo_mapa}"
        clave_sel_localizaciones = f"filtro_term_mapa_{modo_mapa}_{yac_mapa}"
        filtro_196_activo = bool(st.session_state.get(clave_chk_196, False)) or (
            st.session_state.get(clave_sel_localizaciones) == "196 Localizaciones"
        )
        if filtro_196_activo:
            localizaciones_196_zoom = preparar_localizaciones_burbujas("196")
            if not localizaciones_196_zoom.empty and "POZO" in localizaciones_196_zoom.columns:
                pozos_mapa.update(
                    localizaciones_196_zoom["POZO"].dropna().astype(str).str.strip()
                )

        filtro_126_activo = es_modulo_mapas and (
            st.session_state.get(f"filtro_term_loc_126_chk_{modo_mapa}", False)
            or st.session_state.get(clave_sel_localizaciones) == "126 Localizaciones"
        )
        if filtro_126_activo:
            localizaciones_126_zoom = preparar_localizaciones_burbujas("126")
            if not localizaciones_126_zoom.empty:
                pozos_mapa.update(
                    localizaciones_126_zoom["POZO"].dropna().astype(str).str.strip()
                )

        pozo_zoom = st.selectbox(
            "Zoom a pozo",
            options=["Todos"] + sorted(p for p in pozos_mapa if p),
            key=f"pozo_zoom_mapa_{modo_mapa}_{yac_mapa}"
        )

    control_perforados_mapa = panel_filtros_mapa if usar_panel_filtros_mapa else c4

    with control_perforados_mapa:

        if usar_panel_filtros_mapa:
            pass

        elif ver_todos_campo:

            yacs_operativas = sorted(
                mapa["YACIMIENTO"]
                .dropna()
                .astype(str)
                .str.upper()
                .unique()
            )

            filtro_yac_operativas = st.selectbox(
                "Yacimiento / unidad operativa",
                ["Todos"] + yacs_operativas,
                key=f"filtro_yac_operativas_{modo_mapa}_{yac_mapa}"
            )

            if filtro_yac_operativas != "Todos":
                mapa = mapa[
                    mapa["YACIMIENTO"].astype(str).str.upper() == str(filtro_yac_operativas)
                ].copy()

        elif modo_mapa == "RMA":
            st.markdown("##### Pozos RMA")

            filtro_term = st.selectbox(
                "Pozos intervenidos RMA",
                ["Todos", "Solo RMA", "Solo no RMA"],
                key=f"filtro_rma_mapa_{modo_mapa}_{yac_mapa}"
            )

            if filtro_term == "Solo RMA":
                mapa = mapa[mapa["POZO_RMA"] == "Sí"].copy()

            elif filtro_term == "Solo no RMA":
                mapa = mapa[mapa["POZO_RMA"] == "No"].copy()

        else:
            #st.markdown("##### Pozos perforados TERM")

            filtro_term = st.selectbox(
                "Pozos perforados históricos TERM",
                [
                    "Todos",
                    "Solo Campañas 2011-2020",
                    "315 Localizaciones",
                    "196 Localizaciones",
                ] + (["126 Localizaciones"] if es_modulo_mapas else []),
                key=f"filtro_term_mapa_{modo_mapa}_{yac_mapa}"
            )

            if filtro_term == "Solo Campañas 2011-2020":
                mapa = mapa[mapa["PERFORADO_TERM"] == "Sí"].copy()

            elif filtro_term == "315 Localizaciones":
                filtro_localizaciones = "315"
                localizaciones_mapa = preparar_localizaciones_burbujas(filtro_localizaciones)

            elif filtro_term in ("196 Localizaciones", "126 Localizaciones"):
                filtro_localizaciones = filtro_term.split()[0]
                localizaciones_mapa = preparar_localizaciones_burbujas(filtro_localizaciones)

    if usar_panel_filtros_mapa:
        control_opciones_mapa = panel_filtros_mapa
        resumen_tipo_mapa = salida_mapa_burbujas
    else:
        c5, c6 = st.columns([1, 3])
        control_opciones_mapa = c5
        resumen_tipo_mapa = c6

    filtro_solo_perforados_term = False
    mostrar_localizaciones_315 = False
    mostrar_localizaciones_196 = False
    mostrar_localizaciones_126 = False
    anios_localizaciones_sel = []
    mostrar_inyectores_operando = False
    mostrar_radio_drene = False
    mostrar_drene_eval = False
    mostrar_radio_total_eval = True
    mostrar_radio_primaria_eval = True
    fr_drene_eval = 0.15
    bo_drene_eval = 1.19
    mostrar_lineas_2d = False
    lineas_2d_seleccionadas = []
    mostrar_muestreos_agua = False
    fecha_inicio_muestreos_agua = None
    mostrar_perforados_term = False
    mostrar_qoi_campana = False
    mostrar_np_total_campana = False
    mostrar_np_12m_campana = False
    mostrar_np_60m_campana = False
    anios_np_total_sel = []
    factor_tamano_burbujas_campana = 1.0
    usar_rangos_np_5_ktia = False
    mostrar_salinidad_kriging = False
    mostrar_api_kriging = False
    mostrar_todas_campanas_por_yacimiento = False
    mostrar_presion_campana_kriging = False
    fecha_ref_presion_campana = None
    presiones_campana_mapa = pd.DataFrame()
    fecha_ref_muestras_mapa = None
    muestras_aceite_yac_mapa = pd.DataFrame()
    yacimientos_campana_sel = sorted(
        mapa[COL_YAC].dropna().astype(str).str.upper().str.strip().unique()
    ) if ver_campanas_global and not ver_rma_global else []
    estados_activos_mapa = set(leyenda_estados.keys())

    with control_opciones_mapa:
        if usar_panel_filtros_mapa:
            #st.markdown("##### Opciones visuales")
            st.markdown("<div class='map-panel-section'>Filtros</div>", unsafe_allow_html=True)

            if ver_campanas_global and not ver_rma_global:
                yacimientos_campana = sorted(
                    mapa[COL_YAC].dropna().astype(str).str.upper().str.strip().unique()
                )
                yacimientos_campana_sel = st.multiselect(
                    "Yacimientos de campaña",
                    options=yacimientos_campana,
                    default=yacimientos_campana,
                    key=f"yacimientos_campana_mapa_{modo_mapa}"
                )
                if forzar_campanas_global:
                    mostrar_localizaciones_196 = st.checkbox(
                        "196 Localizaciones",
                        value=False,
                        key="mostrar_localizaciones_196_campanas",
                        help="Mostrar las 196 localizaciones del módulo de Mapas."
                    )
                localizaciones_campana_disponibles = load_localizaciones()
                if not localizaciones_campana_disponibles.empty:
                    localizaciones_campana_disponibles = localizaciones_campana_disponibles[
                        localizaciones_campana_disponibles["YACIMIENTO"].astype(str).str.upper().str.strip()
                        .isin({str(y).upper().strip() for y in yacimientos_campana_sel})
                    ].copy()
                anios_localizaciones_disponibles = sorted(
                    pd.to_numeric(
                        localizaciones_campana_disponibles.get("ANO", pd.Series(dtype=float)),
                        errors="coerce"
                    ).dropna().astype(int).unique().tolist()
                )
                anios_localizaciones_sel = st.multiselect(
                    "Campañas de localizaciones",
                    options=anios_localizaciones_disponibles,
                    default=[],
                    key=f"anios_localizaciones_campanas_{modo_mapa}"
                )
                presiones_campana_mapa = load_presiones()
                if not presiones_campana_mapa.empty:
                    presiones_campana_mapa = presiones_campana_mapa[
                        presiones_campana_mapa["YACIMIENTO"].astype(str).str.upper().str.strip()
                        .isin({str(y).upper().strip() for y in yacimientos_campana_sel})
                    ].copy()
                mostrar_presion_campana_kriging = st.checkbox(
                    "Mostrar mapa de presiones",
                    value=False,
                    disabled=presiones_campana_mapa.empty,
                    key=f"mostrar_presion_campana_kriging_{modo_mapa}"
                )
                if mostrar_presion_campana_kriging and not presiones_campana_mapa.empty:
                    fechas_presion_campana = pd.to_datetime(
                        presiones_campana_mapa["FECHA"], errors="coerce"
                    ).dropna()
                    if not fechas_presion_campana.empty:
                        clave_yacs_presion = "_".join(sorted(
                            str(y).upper().strip() for y in yacimientos_campana_sel
                        )) or "sin_yacimiento"
                        fecha_ref_presion_campana = st.date_input(
                            "Fecha referencia de presión",
                            value=fechas_presion_campana.max().date(),
                            min_value=fechas_presion_campana.min().date(),
                            max_value=fechas_presion_campana.max().date(),
                            key=f"fecha_ref_presion_campana_{modo_mapa}_{clave_yacs_presion}"
                        )
                        st.caption("Última presión disponible · promedio ±30 días")
                factor_tamano_burbujas_campana = st.slider(
                    "Tamaño de burbujas (%)",
                    min_value=40,
                    max_value=100,
                    value=65,
                    step=5,
                    key=f"tamano_burbujas_campana_mapa_{modo_mapa}"
                ) / 100.0
                mostrar_qoi_campana = st.checkbox(
                    "Mostrar Qoi en burbujas",
                    value=False,
                    key=f"mostrar_qoi_campana_mapa_{modo_mapa}"
                )
                mostrar_np_total_campana = st.checkbox(
                    "Mostrar producción acumulada total",
                    value=False,
                    key=f"mostrar_np_total_campana_mapa_{modo_mapa}"
                )
                if mostrar_np_total_campana:
                    anios_np_total = sorted(
                        pd.to_numeric(mapa["CAMPANA_ANIO"], errors="coerce")
                        .dropna()
                        .astype(int)
                        .unique()
                        .tolist()
                    )
                    anios_np_total_sel = st.multiselect(
                        "Años de acumulada total",
                        options=anios_np_total,
                        default=anios_np_total,
                        key=f"anios_np_total_campana_mapa_{modo_mapa}"
                    )
                mostrar_np_12m_campana = st.checkbox(
                    "Mostrar producción acumulada de aceite a 1 año",
                    value=False,
                    key=f"mostrar_np_12m_campana_mapa_{modo_mapa}"
                )
                mostrar_np_60m_campana = st.checkbox(
                    "Mostrar producción acumulada de aceite a 5 años",
                    value=False,
                    key=f"mostrar_np_60m_campana_mapa_{modo_mapa}"
                )
                mostrar_todas_campanas_por_yacimiento = st.checkbox(
                    "Mostrar todas las campañas por yacimiento",
                    value=False,
                    key=f"mostrar_todas_campanas_yacimiento_{modo_mapa}"
                )
                mostrar_inyectores_operando = st.checkbox(
                    "Mostrar inyectores operando y volumen inyectado",
                    value=False,
                    key=f"mostrar_inyectores_operando_campanas_{modo_mapa}"
                )
                st.caption(
                    "Los colores representan el yacimiento."
                    if mostrar_todas_campanas_por_yacimiento
                    else "Los colores representan el año de la campaña."
                )

            if modo_mapa != "RMA" and not ver_campanas_global:
                #st.markdown("###### Pozos perforados TERM")

                if mostrar_instalaciones_gis and not ver_todos_campo and variable != "IDPI":
                    mostrar_salinidad_kriging = st.checkbox(
                        "Salinidad",
                        value=False,
                        key=f"mostrar_salinidad_kriging_{modo_mapa}_{yac_mapa}"
                    )
                    mostrar_api_kriging = st.checkbox(
                        "Densidad °API",
                        value=False,
                        key=f"mostrar_api_kriging_{modo_mapa}_{yac_mapa}"
                    )

                    if mostrar_salinidad_kriging or mostrar_api_kriging:
                        muestras_aceite_yac_mapa = load_salinidad()
                        if not muestras_aceite_yac_mapa.empty:
                            fuentes_mapa = []
                            if mostrar_salinidad_kriging:
                                fuentes_mapa.append(preparar_muestras_variable_mapa(
                                    muestras_aceite_yac_mapa, "SALINIDAD_PPM"
                                ))
                            if mostrar_api_kriging:
                                fuentes_mapa.append(preparar_muestras_variable_mapa(
                                    muestras_aceite_yac_mapa, "API"
                                ))
                            muestras_aceite_yac_mapa = pd.concat(fuentes_mapa).drop_duplicates()
                            muestras_aceite_yac_mapa = muestras_aceite_yac_mapa[
                                muestras_aceite_yac_mapa["YACIMIENTO"].astype(str).str.upper().str.strip()
                                == str(yac_mapa).upper().strip()
                            ].copy()

                        if muestras_aceite_yac_mapa.empty:
                            st.info("No hay muestras disponibles para este yacimiento.")
                        else:
                            if mostrar_salinidad_kriging and not pd.to_numeric(
                                muestras_aceite_yac_mapa["SALINIDAD_PPM"], errors="coerce"
                            ).notna().any():
                                st.info("No hay datos de salinidad para este yacimiento.")
                            if mostrar_api_kriging and not pd.to_numeric(
                                muestras_aceite_yac_mapa["API"], errors="coerce"
                            ).notna().any():
                                st.info("No hay datos de densidad API para este yacimiento.")

                        fechas_muestras_validas = pd.to_datetime(
                            muestras_aceite_yac_mapa["FECHA MUESTREO"], errors="coerce"
                        ).dropna()
                        if not fechas_muestras_validas.empty:
                            fecha_ref_muestras_mapa = st.date_input(
                                "Fecha referencia de muestras",
                                value=fechas_muestras_validas.max().date(),
                                min_value=fechas_muestras_validas.min().date(),
                                max_value=fechas_muestras_validas.max().date(),
                                key=f"fecha_ref_muestras_kriging_{modo_mapa}_{yac_mapa}"
                            )
                            # El selector de tipo de mapa ya fue creado arriba. Cambiamos
                            # solamente la variable local para no modificar el estado del
                            # widget durante la misma ejecución de Streamlit.
                            tipo_mapa = "Mapa Burbujas"
                            st.caption("Última muestra disponible · promedio de los 30 días anteriores · ventana de 7 años")
                            if mostrar_salinidad_kriging:
                                st.caption("Salinidad: Aceite + Stiff; última medición válida por terminación.")

                filtro_solo_perforados_term = st.checkbox(
                    "Solo Campañas 2011-2020",
                    value=False,
                    key=f"filtro_term_solo_perf_chk_{modo_mapa}"
                )

                mostrar_localizaciones_315 = st.checkbox(
                    "315 Localizaciones",
                    value=False,
                    key=f"filtro_term_loc_315_chk_{modo_mapa}"
                )

                mostrar_localizaciones_196 = st.checkbox(
                    "196 Localizaciones",
                    value=False,
                    key=f"filtro_term_loc_196_chk_{modo_mapa}"
                )

                if es_modulo_mapas:
                    mostrar_localizaciones_126 = st.checkbox(
                        "126 Localizaciones",
                        value=False,
                        key=f"filtro_term_loc_126_chk_{modo_mapa}",
                        help="Localizaciones con año registrado en el plan de desarrollo."
                    )

                localizaciones_anios_disponibles = load_localizaciones()
                if not localizaciones_anios_disponibles.empty and not ver_todos_campo:
                    localizaciones_anios_disponibles = localizaciones_anios_disponibles[
                        localizaciones_anios_disponibles["YACIMIENTO"].astype(str).str.upper().str.strip()
                        == str(yac_mapa).upper().strip()
                    ].copy()
                anios_localizaciones_disponibles = sorted(
                    pd.to_numeric(
                        localizaciones_anios_disponibles.get("ANO", pd.Series(dtype=float)),
                        errors="coerce"
                    ).dropna().astype(int).unique().tolist()
                )
                anios_localizaciones_sel = st.multiselect(
                    "Campañas de localizaciones",
                    options=anios_localizaciones_disponibles,
                    default=[],
                    key=f"anios_localizaciones_mapa_{modo_mapa}_{yac_mapa}"
                )

                mostrar_inyectores_operando = st.checkbox(
                    "Inyectores Operando",
                    value=False,
                    key=f"mostrar_inyectores_operando_chk_{modo_mapa}"
                )

                mostrar_radio_drene = st.checkbox(
                    "Radios de drene",
                    value=False,
                    key=f"mostrar_radio_drene_chk_{modo_mapa}"
                )

                mostrar_drene_eval = st.checkbox(
                    "Radio de drenes – Sensibilidad FR",
                    value=False,
                    key=f"mostrar_drene_eval_{modo_mapa}",
                    help="Modelo volumétrico con Np, petrofísica, Bo y FR; radio equivalente en metros."
                )

                if mostrar_drene_eval:
                    mostrar_radio_total_eval = st.checkbox("Radio Np total", value=True,
                        key=f"radio_total_eval_{modo_mapa}")
                    mostrar_radio_primaria_eval = st.checkbox("Radio Np primaria", value=True,
                        key=f"radio_primaria_eval_{modo_mapa}")
                if mostrar_drene_eval:
                    fr_drene_eval = st.selectbox(
                        "Factor de recuperación para radio de drene",
                        [0.05, 0.10, 0.15, 0.20, 0.25, 0.30], index=2,
                        format_func=lambda valor: f"{valor:.0%}",
                        key=f"fr_drene_eval_{modo_mapa}"
                    )
                    try:
                        eval_control, _ = preparar_radios_evaluacion_cache(Path(ruta_db).stat().st_mtime_ns)
                        from radios_evaluacion import columna_bo
                        bo_individual = columna_bo(eval_control)
                    except (ValueError, sqlite3.Error):
                        bo_individual = None
                    if bo_individual is None:
                        bo_drene_eval = st.number_input(
                            "Bo [m³/m³]", min_value=0.001, value=1.19, step=0.01, format="%.3f",
                            key=f"bo_drene_eval_{modo_mapa}"
                        )
                    else:
                        st.caption(f"Bo individual: columna {bo_individual} de Evaluaciones.")

                mostrar_lineas_2d = st.checkbox(
                    "Líneas sísmicas 2D",
                    value=False,
                    key=f"mostrar_lineas_2d_chk_{modo_mapa}"
                )

                if mostrar_lineas_2d:
                    lineas_2d_preview = (
                        load_lineas_2d_github()
                        if USAR_LINEAS_2D_GITHUB
                        else load_lineas_2d_shapefiles()
                    )
                    nombres_lineas_2d = sorted(
                        lineas_2d_preview["CAPA"].dropna().astype(str).unique()
                    ) if not lineas_2d_preview.empty else []

                    lineas_2d_seleccionadas = st.multiselect(
                        "Seleccionar líneas 2D",
                        nombres_lineas_2d,
                        default=nombres_lineas_2d,
                        key=f"lineas_2d_seleccionadas_{modo_mapa}_{yac_mapa}"
                    )

                mostrar_muestreos_agua = st.checkbox(
                    "Muestreos % Agua",
                    value=False,
                    key=f"mostrar_muestreos_agua_chk_{modo_mapa}"
                )

                fecha_inicio_muestreos_agua = None
                if mostrar_muestreos_agua:
                    fecha_inicio_muestreos_agua = st.date_input(
                        "Muestreos desde",
                        value=pd.to_datetime("2026-05-23").date(),
                        key=f"fecha_inicio_muestreos_agua_{modo_mapa}"
                    )

                if not (mostrar_salinidad_kriging or mostrar_api_kriging):
                    st.markdown("Estados de pozos")

                    estados_activos_mapa = set()
                    estados_panel_mapa = [
                        (estado_key, etiqueta_estado_mapa(estado_key))
                        for estado_key in leyenda_estados.keys()
                    ]

                    for estado_key, estado_label in estados_panel_mapa:
                        estado_key_safe = re.sub(r"[^A-Za-z0-9_]+", "_", str(estado_key))
                        if st.checkbox(
                            estado_label,
                            value=True,
                            key=f"estado_mapa_chk_{estado_key_safe}_{modo_mapa}"
                        ):
                            estados_activos_mapa.add(estado_key)

                mostrar_perforados_term = st.checkbox(
                    "Campañas 2011-2020",
                    value=False,
                    key=f"mostrar_perforados_term_chk_{modo_mapa}"
                )

                st.markdown("---")

        tipo_actual = tipo_mapa if usar_panel_filtros_mapa else st.session_state.get(tipo_mapa_key)
        grid_agua = not ver_todos_campo and tipo_actual == "Mapa Grid" and variable == "ULTIMO_WC"
        mostrar_nombres = st.checkbox(
            "Mostrar nombres de pozos",
            value=not grid_agua,
            key=f"mostrar_nombres_mapa_{modo_mapa}" + ("_wc_grid" if grid_agua else "")
        )
        if animar_tiempo_activo or forzar_campanas_global:
            solo_pozos_con_acum = False
            mostrar_etiquetas_burbujas = False
        else:
            solo_pozos_con_acum = st.checkbox(
                "Mostrar Pozos (All)",
                value=False,
                key=solo_acum_key
            )
            mostrar_etiquetas_burbujas = st.checkbox(
                "Mostrar valores de burbujas",
                value=False,
                disabled=ver_todos_campo,
                key=mostrar_valores_key
            )

    destacar_operando = es_modulo_mapas and not ver_todos_campo and not ver_campanas_global
    morado_operando = "#A020F0"
    if es_modulo_mapas or mostrar_inyectores_operando:
        inyectores_operando_mapa = preparar_inyectores_operando_mapa(
            coord, x_col, y_col, None if ver_todos_campo or ver_campanas_global else yac_mapa,
        )

    if ver_campanas_global and not ver_rma_global:
        if mostrar_todas_campanas_por_yacimiento:
            columna_color_historica = COL_YAC
            colores_agrupacion_historica = colores_yacimiento_campanas
        mapa = mapa[
            mapa[COL_YAC].astype(str).str.upper().str.strip().isin(yacimientos_campana_sel)
        ].copy()
        if not inyectores_operando_mapa.empty:
            inyectores_operando_mapa = inyectores_operando_mapa[
                inyectores_operando_mapa[COL_YAC].astype(str).str.upper().str.strip()
                .isin({str(y).upper().strip() for y in yacimientos_campana_sel})
            ].copy()
        usar_rangos_np_5_ktia = {
            str(yac).upper().strip() for yac in yacimientos_campana_sel
        } == {"KTIA"}
        mapa["QOI_CAMPANA"] = pd.to_numeric(mapa["QOI_CAMPANA"], errors="coerce")
        qoi_max_campana = mapa["QOI_CAMPANA"].max()
        mapa["SIZE_QOI_CAMPANA"] = np.where(
            mapa["QOI_CAMPANA"].notna() & (mapa["QOI_CAMPANA"] >= 0),
            factor_tamano_burbujas_campana * (
                14 + (mapa["QOI_CAMPANA"].clip(lower=0) / qoi_max_campana) * 42
                if pd.notna(qoi_max_campana) and qoi_max_campana > 0 else 14
            ),
            0
        )
        for col_valor, col_size in [
            ("NP_BLS", "SIZE_NP_TOTAL_CAMPANA"),
            ("NP_12M_BLS", "SIZE_NP_12M_CAMPANA"),
            ("NP_60M_BLS", "SIZE_NP_60M_CAMPANA"),
        ]:
            mapa[col_valor] = pd.to_numeric(mapa[col_valor], errors="coerce").fillna(0)
            valor_max = mapa[col_valor].max()
            mapa[col_size] = np.where(
                mapa[col_valor] > 0,
                factor_tamano_burbujas_campana * (
                    14 + (mapa[col_valor] / valor_max) * 42 if valor_max > 0 else 14
                ),
                0
            )

    if usar_panel_filtros_mapa and modo_mapa != "RMA":
        if filtro_solo_perforados_term:
            mapa = mapa[mapa["PERFORADO_TERM"] == "Sí"].copy()

        capas_localizaciones = []
        tipos_localizaciones = []
        for tipo, activo in (
            ("315", mostrar_localizaciones_315),
            ("196", mostrar_localizaciones_196),
            ("126", mostrar_localizaciones_126),
        ):
            if activo:
                localizaciones_capa = preparar_localizaciones_burbujas(tipo)
                if not localizaciones_capa.empty:
                    capas_localizaciones.append(localizaciones_capa)
                    tipos_localizaciones.append(tipo)

        if capas_localizaciones:
            filtro_localizaciones = "/".join(tipos_localizaciones)
            localizaciones_mapa = pd.concat(capas_localizaciones, ignore_index=True).drop_duplicates()

    if anios_localizaciones_sel:
        localizaciones_por_anio = load_localizaciones()
        if not localizaciones_por_anio.empty:
            if ver_campanas_global and not ver_rma_global:
                yacs_localizaciones_activos = {
                    str(y).upper().strip() for y in yacimientos_campana_sel
                }
                localizaciones_por_anio = localizaciones_por_anio[
                    localizaciones_por_anio["YACIMIENTO"].astype(str).str.upper().str.strip()
                    .isin(yacs_localizaciones_activos)
                ].copy()
            elif not ver_todos_campo:
                localizaciones_por_anio = localizaciones_por_anio[
                    localizaciones_por_anio["YACIMIENTO"].astype(str).str.upper().str.strip()
                    == str(yac_mapa).upper().strip()
                ].copy()

            localizaciones_por_anio = localizaciones_por_anio[
                pd.to_numeric(localizaciones_por_anio["ANO"], errors="coerce")
                .isin(anios_localizaciones_sel)
            ].copy()
            localizaciones_por_anio[x_col] = pd.to_numeric(
                localizaciones_por_anio["FONDO X"], errors="coerce"
            )
            localizaciones_por_anio[y_col] = pd.to_numeric(
                localizaciones_por_anio["FONDO Y"], errors="coerce"
            )
            localizaciones_por_anio = localizaciones_por_anio.dropna(subset=[x_col, y_col])
            localizaciones_por_anio["COLOR_LOCALIZACION"] = (
                localizaciones_por_anio["CATEGORIA"].map(colores_localizaciones).fillna("#7F8C8D")
            )

            if not localizaciones_por_anio.empty:
                filtro_anios_loc = "/".join(str(a) for a in sorted(anios_localizaciones_sel))
                filtro_localizaciones = (
                    f"{filtro_localizaciones} · {filtro_anios_loc}"
                    if filtro_localizaciones != "Ninguno"
                    else filtro_anios_loc
                )
                localizaciones_mapa = pd.concat(
                    [localizaciones_mapa, localizaciones_por_anio], ignore_index=True
                ).drop_duplicates(subset=["POZO", "TERMINACION", "ANO"], keep="last")

    if solo_pozos_con_acum and not usar_listado_solo_prod and {"NP_BLS", "WINJ_BLS"}.issubset(mapa.columns):
        mapa = mapa[
            (pd.to_numeric(mapa["NP_BLS"], errors="coerce").fillna(0) > 0) |
            (pd.to_numeric(mapa["WINJ_BLS"], errors="coerce").fillna(0) > 0)
        ].copy()
    elif solo_pozos_con_acum and not usar_listado_solo_prod:
        st.warning("No se encontraron columnas NP_BLS y WINJ_BLS para aplicar el filtro de acumuladas.")

    muestreos_agua_mapa = pd.DataFrame()
    if mostrar_muestreos_agua:
        muestreos_agua_mapa = preparar_muestreos_agua_burbujas(
            mapa,
            fecha_inicio=fecha_inicio_muestreos_agua
        )

    if mostrar_lineas_2d:
        lineas_2d_mapa = (
            load_lineas_2d_github()
            if USAR_LINEAS_2D_GITHUB
            else load_lineas_2d_shapefiles()
        )

        if lineas_2d_seleccionadas and not lineas_2d_mapa.empty:
            lineas_2d_mapa = lineas_2d_mapa[
                lineas_2d_mapa["CAPA"].astype(str).isin(lineas_2d_seleccionadas)
            ].copy()

        if (
            not lineas_2d_mapa.empty
            and not ver_todos_campo
            and "YACIMIENTO" in lineas_2d_mapa.columns
            and lineas_2d_mapa["YACIMIENTO"].astype(str).str.strip().ne("").any()
        ):
            lineas_2d_mapa = lineas_2d_mapa[
                lineas_2d_mapa["YACIMIENTO"].astype(str).str.upper().str.strip().isin(["", str(yac_mapa).upper()])
            ].copy()

        if not lineas_2d_mapa.empty and not ver_todos_campo and {x_col, y_col}.issubset(mapa.columns):
            margen_lineas_2d = 1500
            x_min_linea = pd.to_numeric(mapa[x_col], errors="coerce").min() - margen_lineas_2d
            x_max_linea = pd.to_numeric(mapa[x_col], errors="coerce").max() + margen_lineas_2d
            y_min_linea = pd.to_numeric(mapa[y_col], errors="coerce").min() - margen_lineas_2d
            y_max_linea = pd.to_numeric(mapa[y_col], errors="coerce").max() + margen_lineas_2d

            mascara_lineas_2d = (
                lineas_2d_mapa["X"].isna() |
                (
                    lineas_2d_mapa["X"].between(x_min_linea, x_max_linea) &
                    lineas_2d_mapa["Y"].between(y_min_linea, y_max_linea)
                )
            )
            lineas_2d_mapa = lineas_2d_mapa[mascara_lineas_2d].copy()
    else:
        lineas_2d_mapa = pd.DataFrame()

    if mostrar_lineas_2d and lineas_2d_mapa.empty:
        st.warning(
            "No se cargaron líneas sísmicas 2D. Revisa que la carpeta Lineas exista en GitHub y que los archivos tengan columnas de coordenadas X/Y."
        )

    lineas_2d_render = simplificar_lineas_2d_render(lineas_2d_mapa) if not lineas_2d_mapa.empty else lineas_2d_mapa

    capas_muestras_kriging = []
    conteos_muestras_kriging = {}
    if (
        (mostrar_salinidad_kriging or mostrar_api_kriging)
        and fecha_ref_muestras_mapa is not None
        and not muestras_aceite_yac_mapa.empty
    ):
        coords_muestras_mapa = (
            mapa[[COL_POZO, x_col, y_col]]
            .dropna(subset=[COL_POZO, x_col, y_col])
            .drop_duplicates(subset=[COL_POZO])
        )
        variables_muestras = []
        if mostrar_salinidad_kriging:
            variables_muestras.append(("SALINIDAD_PPM", "Salinidad", "ppm", "Turbo"))
        if mostrar_api_kriging:
            variables_muestras.append(("API", "Densidad °API", "°API", "Turbo"))

        for col_muestra, nombre_muestra, unidad_muestra, escala_muestra in variables_muestras:
            muestras_variable = preparar_muestras_variable_mapa(
                muestras_aceite_yac_mapa, col_muestra
            )
            muestras_sel_mapa = seleccionar_muestras_aceite_mapa(
                muestras_variable,
                fecha_ref=fecha_ref_muestras_mapa,
                columnas_valor=(col_muestra,),
                dias_promedio=30,
                ventana_anios_ultima=7
            )
            if muestras_sel_mapa.empty:
                conteos_muestras_kriging[nombre_muestra] = 0
                continue
            muestras_sel_mapa = muestras_sel_mapa.merge(
                coords_muestras_mapa, on=COL_POZO, how="inner"
            )
            valores_validos_muestra = pd.to_numeric(
                muestras_sel_mapa[col_muestra], errors="coerce"
            )
            conteos_muestras_kriging[nombre_muestra] = muestras_sel_mapa.loc[
                valores_validos_muestra.notna() & (valores_validos_muestra > 0),
                COL_POZO
            ].dropna().astype(str).nunique()
            resultado_muestra = crear_heatmap_kriging_burbujas(
                mapa=muestras_sel_mapa,
                contorno=contorno,
                x_col=x_col,
                y_col=y_col,
                variable=col_muestra,
                grid_n=180
            )
            if resultado_muestra is not None:
                capas_muestras_kriging.append(
                    (nombre_muestra, unidad_muestra, escala_muestra, resultado_muestra)
                )

    if (
        mostrar_presion_campana_kriging
        and fecha_ref_presion_campana is not None
        and not presiones_campana_mapa.empty
    ):
        presiones_sel_campana = seleccionar_presiones_mapa(
            presiones_campana_mapa,
            fecha_ref=fecha_ref_presion_campana,
            modo_presion="Última disponible",
            ventana_meses=24,
            dias_promedio=30,
            ventana_anios_ultima=7
        )
        if not presiones_sel_campana.empty:
            coord_presion_campana = normalizar_columnas(coord.copy())
            cols_coord_presion = ["TERMINACION", "CIMA X UTM", "CIMA Y UTM"]
            if all(c in coord_presion_campana.columns for c in cols_coord_presion):
                coord_presion_campana = (
                    coord_presion_campana[cols_coord_presion]
                    .drop_duplicates(subset=["TERMINACION"])
                    .copy()
                )
                coord_presion_campana[x_col] = pd.to_numeric(
                    coord_presion_campana["CIMA X UTM"], errors="coerce"
                )
                coord_presion_campana[y_col] = pd.to_numeric(
                    coord_presion_campana["CIMA Y UTM"], errors="coerce"
                )
                presiones_sel_campana = presiones_sel_campana.merge(
                    coord_presion_campana[["TERMINACION", x_col, y_col]],
                    on="TERMINACION",
                    how="inner"
                ).dropna(subset=[x_col, y_col, "PRESION_MAPA"])
                presiones_sel_campana["FECHA_MUESTRA_MAPA"] = presiones_sel_campana["FECHA_PRESION"]
                presiones_sel_campana["N_MUESTRAS"] = presiones_sel_campana["N_MEDICIONES"]

                conteos_muestras_kriging["Presión"] = (
                    presiones_sel_campana["POZO"].dropna().astype(str).nunique()
                )
                resultado_presion_campana = crear_heatmap_kriging_burbujas(
                    mapa=presiones_sel_campana,
                    contorno=contorno,
                    x_col=x_col,
                    y_col=y_col,
                    variable="PRESION_MAPA",
                    grid_n=180
                )
                if resultado_presion_campana is not None:
                    capas_muestras_kriging.append(
                        ("Presión", "psi", "Turbo", resultado_presion_campana)
                    )

    if "NP_BLS" in mapa.columns:
        pozos_np_mapa = mapa.loc[
            pd.to_numeric(mapa["NP_BLS"], errors="coerce").fillna(0) > 0,
            "POZO"
        ].dropna().astype(str).nunique()
    else:
        pozos_np_mapa = 0

    if "WINJ_BLS" in mapa.columns:
        pozos_iny_mapa = mapa.loc[
            pd.to_numeric(mapa["WINJ_BLS"], errors="coerce").fillna(0) > 0,
            "POZO"
        ].dropna().astype(str).nunique()
    else:
        pozos_iny_mapa = 0

    contadores_mapa = [
        ("Productores Históricos", pozos_np_mapa, "green"),
        ("Inyectores Históricos", pozos_iny_mapa, "blue"),
    ]
    if es_modulo_mapas:
        from mapas_resumen import contadores_estados

        pozos_iny_operando = 0
        if not inyectores_operando_mapa.empty:
            pozos = inyectores_operando_mapa["POZO"].dropna()
            pozos_iny_operando = normalizar_clave_texto(pozos).replace("", pd.NA).nunique()
        contadores_mapa.append(("Inyectores Operando", pozos_iny_operando, morado_operando))
        contadores_mapa.extend(
            contador for contador in contadores_estados(mapa, colores_estado_base, estados_activos_mapa)
            if contador[0] != "Inyector de Agua Operando"
        )
    if mostrar_salinidad_kriging:
        contadores_mapa.append(
            ("Pozos Kriging Salinidad", conteos_muestras_kriging.get("Salinidad", 0), "#DC2626")
        )
    if mostrar_api_kriging:
        contadores_mapa.append(
            ("Pozos Kriging API", conteos_muestras_kriging.get("Densidad °API", 0), "#7C3AED")
        )
    if mostrar_presion_campana_kriging:
        contadores_mapa.append(
            ("Pozos Kriging Presión", conteos_muestras_kriging.get("Presión", 0), "#DC2626")
        )

    with resumen_tipo_mapa:
        if not usar_panel_filtros_mapa:
            c6_tipo, *columnas_contadores = st.columns([2.4] + [1] * len(contadores_mapa))
            with c6_tipo:
                if forzar_campanas_global:
                    tipo_mapa = "Mapa Burbujas"
                    st.session_state[tipo_mapa_key] = tipo_mapa
                else:
                    if ver_todos_campo:
                        opciones_tipo_mapa = ["Mapa GIS"]
                    elif animar_tiempo_activo:
                        opciones_tipo_mapa = ["Mapa Burbujas"]
                    else:
                        opciones_tipo_mapa = ["Mapa Burbujas"]
                        if mostrar_instalaciones_gis:
                            opciones_tipo_mapa.append("Mapa Grid")
                        opciones_tipo_mapa.append("Mapa GIS")

                    tipo_mapa = st.radio(
                        "Tipo de mapa",
                        opciones_tipo_mapa,
                        horizontal=True,
                        key=tipo_mapa_key
                    )

                if forzar_campanas_global:
                    animar_tiempo = False
                else:
                    animar_tiempo = modulo_animado and not ver_todos_campo

                if animar_tiempo and not ver_todos_campo:
                    tipo_mapa = "Mapa Burbujas"
                    solo_pozos_con_acum = False
                    mostrar_etiquetas_burbujas = False

            filas_contadores = [columnas_contadores]
        else:
            max_cols_contadores = 6
            filas_contadores = [
                st.columns(min(max_cols_contadores, len(contadores_mapa[i:i + max_cols_contadores])))
                for i in range(0, len(contadores_mapa), max_cols_contadores)
            ]

        idx_contador = 0
        for fila_columnas in filas_contadores:
            for col_contador in fila_columnas:
                if idx_contador >= len(contadores_mapa):
                    break
                titulo_contador, valor_contador, color_contador = contadores_mapa[idx_contador]
                idx_contador += 1
                with col_contador:
                    st.markdown(
                        f"<div style='text-align:center; font-size:12px; color:#64748B;'>{titulo_contador}</div>"
                        f"<div style='text-align:center; font-size:22px; font-weight:800; color:{color_contador};'>{valor_contador:,.0f}</div>"
                        f"<div style='text-align:center; font-size:11px; color:#64748B;'>pozos</div>",
                        unsafe_allow_html=True
                    )
        
    if mapa.empty:
        st.warning("No hay pozos para mostrar con los filtros seleccionados.")
        return

    # =====================================================
    # KPI CARDS SOLO PARA TODOS
    # =====================================================
    if ver_todos_campo:

        st.markdown(
            "<div class='section-title'>Resumen operativo de pozos</div>",
            unsafe_allow_html=True
        )

        if variable == "ESTADO":

            resumen_estado = (
                mapa.groupby("ESTADO", as_index=False)
                .agg(POZOS=("POZO", "nunique"))
            )

            estados_mostrar = ["NOP", "OP"]
            cols_kpi = st.columns(len(estados_mostrar))

            for i, edo in enumerate(estados_mostrar):

                valor = resumen_estado.loc[
                    resumen_estado["ESTADO"].astype(str).str.upper() == edo,
                    "POZOS"
                ]

                n = int(valor.iloc[0]) if not valor.empty else 0

                with cols_kpi[i]:
                    kpi_card(
                        edo,
                        f"{n:,.0f}",
                        "pozos",
                        #"#1F2937"
                        "#1F77B4"
                    )

        elif variable == "SAP":

            resumen_sap = (
                mapa.groupby("SAP", as_index=False)
                .agg(POZOS=("POZO", "nunique"))
            )

            saps_mostrar = ["BH", "BM", "BN", "CP", "F", "IA"]
            cols_kpi = st.columns(len(saps_mostrar))

            for i, sap in enumerate(saps_mostrar):

                valor = resumen_sap.loc[
                    resumen_sap["SAP"].astype(str).str.upper() == sap,
                    "POZOS"
                ]

                n = int(valor.iloc[0]) if not valor.empty else 0

                with cols_kpi[i]:
                    kpi_card(
                        sap,
                        f"{n:,.0f}",
                        "pozos",
                        #"#1F2937"
                        "#1F77B4"
                    )

        
    # =====================================================
    # TAMAÑO Y ETIQUETAS DE BURBUJAS
    # =====================================================
    puntos_medicion = pd.DataFrame()
    distancia_medicion = None
    if es_modulo_mapas:
        with control_opciones_mapa:
            with st.container():
                st.markdown("<div class='map-panel-section'>Distancia entre pozos</div>", unsafe_allow_html=True)
                medir = st.checkbox("Medir entre dos pozos", key="medir_pozos_mapas")
                if medir:
                    referencia = st.selectbox("Coordenadas para medir", ["Mapa actual", "Superficie", "Fondo"], key="referencia_medicion_mapas")
                    xm, ym = {"Mapa actual": (x_col, y_col), "Superficie": ("SUP X UTM", "SUP Y UTM"), "Fondo": ("FONDO X UTM", "FONDO Y UTM")}[referencia]
                    if xm in mapa.columns and ym in mapa.columns:
                        candidatos = mapa.copy()
                        candidatos["MED_X"] = pd.to_numeric(candidatos[xm], errors="coerce")
                        candidatos["MED_Y"] = pd.to_numeric(candidatos[ym], errors="coerce")
                        candidatos = candidatos[np.isfinite(candidatos["MED_X"]) & np.isfinite(candidatos["MED_Y"])].copy()
                        nombre_col = COL_POZO if COL_POZO in candidatos.columns else "POZO"
                        candidatos = candidatos.dropna(subset=[nombre_col])
                        candidatos["MED_POZO"] = candidatos[nombre_col].astype(str).str.strip()
                        candidatos = candidatos[candidatos["MED_POZO"].ne("")].drop_duplicates("MED_POZO").set_index("MED_POZO", drop=False)
                        opciones = sorted(candidatos.index.tolist())
                        if len(opciones) >= 2:
                            clave_a = f"medicion_origen_{yac_mapa}"
                            if st.session_state.get(clave_a) not in opciones:
                                st.session_state.pop(clave_a, None)
                            origen = st.selectbox("Pozo de origen", opciones, key=clave_a)
                            destinos = [n for n in opciones if n != origen]
                            clave_b = f"medicion_destino_{yac_mapa}"
                            if st.session_state.get(clave_b) not in destinos:
                                st.session_state.pop(clave_b, None)
                            destino = st.selectbox("Pozo de destino", destinos, key=clave_b)
                            puntos_medicion = candidatos.loc[[origen, destino]].copy()
                            distancia_medicion = float(np.hypot(puntos_medicion["MED_X"].iloc[1] - puntos_medicion["MED_X"].iloc[0], puntos_medicion["MED_Y"].iloc[1] - puntos_medicion["MED_Y"].iloc[0]))
                            st.metric("Distancia horizontal", f"{distancia_medicion:,.1f} m")
                            st.caption("Linea recta entre coordenadas UTM; no incluye diferencia de profundidad.")
                        else:
                            st.info("Se requieren dos pozos con coordenadas validas en los filtros actuales.")
                    else:
                        st.info("No hay coordenadas disponibles para esta referencia.")

    def dibujar_medicion_distancias(figura, gis=False):
        if not es_modulo_mapas:
            return
        if distancia_medicion is None or puntos_medicion.empty:
            return
        etiqueta = f"{distancia_medicion:,.1f} m"
        nombres = puntos_medicion["MED_POZO"].tolist()
        if gis:
            pts = convertir_utm_a_latlon(puntos_medicion,"MED_X","MED_Y")
            figura.add_trace(go.Scattermapbox(lat=pts["LAT"],lon=pts["LON"],mode="lines+markers+text",text=nombres,textposition="top center",marker=dict(size=12,color="#111827"),line=dict(color="#111827",width=3),name=f"Distancia: {etiqueta}",hovertemplate="%{text}<br>Distancia: "+etiqueta+"<extra></extra>"))
        else:
            figura.add_trace(go.Scatter(x=puntos_medicion["MED_X"],y=puntos_medicion["MED_Y"],mode="lines+markers+text",text=nombres,textposition="top center",marker=dict(size=10,color="#111827",symbol="x"),line=dict(color="#111827",width=3,dash="dash"),name=f"Distancia: {etiqueta}",hovertemplate="%{text}<br>Distancia: "+etiqueta+"<extra></extra>"))
            figura.add_annotation(x=puntos_medicion["MED_X"].mean(),y=puntos_medicion["MED_Y"].mean(),text=etiqueta,showarrow=False,bgcolor="white",bordercolor="#111827",borderpad=4)

    mapa_uirevision = f"{modo_mapa}|{yac_mapa}|{tipo_mapa}|{pozo_zoom}"
    mapa_plot_key = re.sub(r"[^A-Za-z0-9_]+", "_", f"mapa_plot_{modo_mapa}_{yac_mapa}_{tipo_mapa}_{pozo_zoom}")
    mapa_zoom_state_key = re.sub(r"[^A-Za-z0-9_]+", "_", f"mapa_zoom_state_{modo_mapa}_{yac_mapa}_{tipo_mapa}")
    pozo_zoom_anterior = st.session_state.get(mapa_zoom_state_key)
    aplicar_zoom_pozo = pozo_zoom != "Todos" and pozo_zoom_anterior != pozo_zoom
    st.session_state[mapa_zoom_state_key] = pozo_zoom
    color_burbuja = color_variable.get(variable, "green")
    verde_operando = "#00FF7F"
    relleno_iny_operando = morado_operando
    terminaciones_iny = set()
    inyectores_pendientes = inyectores_operando_mapa
    if destacar_operando and not inyectores_operando_mapa.empty:
        terminaciones_iny = set(normalizar_clave_texto(inyectores_operando_mapa[COL_POZO]))

    def colores_operando(pozos, base):
        if not destacar_operando:
            return base
        if variable == "WINJ_BLS" and terminaciones_iny:
            operando = normalizar_clave_texto(pozos[COL_POZO]).isin(terminaciones_iny)
            return np.where(operando, morado_operando, base)
        if variable in {"NP_BLS", "NP_12M_BLS", "NP_24M_BLS", "NP_60M_BLS", "NP_NORM_MB"} and "OP" in estados_activos_mapa:
            return np.where(pozos["ESTADO_MAPA"].eq("OP"), verde_operando, base)
        return base

    def opacidad_burbujas(colores, opacidad_base):
        if isinstance(colores, str):
            return opacidad_base
        activos = np.isin(colores, [verde_operando, morado_operando])
        return np.where(colores == morado_operando, 1.0, np.where(activos, 0.95, opacidad_base))

    def quitar_inyectores_con_burbuja(pozos, burbujas):
        if pozos.empty or burbujas.empty:
            return pozos
        con_burbuja = normalizar_clave_texto(burbujas[COL_POZO])
        return pozos.loc[~normalizar_clave_texto(pozos[COL_POZO]).isin(con_burbuja)]

    def tamanos_inyectores_operando(pozos):
        volumen = pd.to_numeric(mapa["WINJ_BLS"], errors="coerce").fillna(0)
        por_terminacion = volumen.groupby(normalizar_clave_texto(mapa[COL_POZO])).max()
        valores = normalizar_clave_texto(pozos[COL_POZO]).map(por_terminacion).fillna(0)
        maximo = volumen.max()
        if pd.notna(maximo) and maximo > 0:
            return np.where(valores.gt(0), 18 + valores / maximo * 50, 12)
        return 12

    if not ver_todos_campo and not ver_campanas_global and not animar_tiempo and tipo_mapa != "Mapa Grid":

        mapa[variable] = pd.to_numeric(
            mapa[variable],
            errors="coerce"
        ).fillna(0)

        max_val = mapa[variable].max()

        if max_val > 0:

            mapa["SIZE"] = 18 + (mapa[variable] / max_val) * 50
        else:
            mapa["SIZE"] = 18

        if variable == "ULTIMO_WC":
            mapa["ETIQUETA_MAPA"] = mapa[variable].fillna(0).map(lambda x: f"{x:.1f}%")

        elif variable == "NP_NORM_MB":
            mapa["ETIQUETA_MAPA"] = mapa[variable].fillna(0).map(lambda x: f"{x:,.2f}")

        else:
            mapa["ETIQUETA_MAPA"] = mapa[variable].fillna(0).map(lambda x: f"{x/1000:,.1f}")

    else:
        mapa["SIZE"] = 10 if ver_campanas_global else 8
        mapa["ETIQUETA_MAPA"] = ""

    def mostrar_tabla_pozos_mapa(datos_mapa: pd.DataFrame):
        if datos_mapa.empty:
            st.info("No hay pozos para mostrar en la tabla con los filtros actuales.")
            return

        columnas_preferidas = [
            "POZO",
            COL_YAC,
            "YACIMIENTO",
            "ESTADO",
            "SAP",
            "NP_BLS",
            "NP_12M_BLS",
            "NP_24M_BLS",
            "WP_BLS",
            "WINJ_BLS",
            "GP_PC",
            "ULTIMO_WC",
            "NP_NORM_MB",
            "MESES_OPERANDO",
            "RADIO DRENE",
            "ORIGEN_COORD",
            x_col,
            y_col
        ]

        columnas_tabla = []
        for col in columnas_preferidas:
            if col in datos_mapa.columns and col not in columnas_tabla:
                columnas_tabla.append(col)

        tabla = datos_mapa[columnas_tabla].copy()

        if "POZO" in tabla.columns:
            tabla = tabla.sort_values("POZO")

        st.markdown(
            "<div class='section-title'>Pozos mostrados en el mapa</div>",
            unsafe_allow_html=True
        )
        st.caption(f"Total de pozos en la tabla: {tabla['POZO'].nunique():,.0f}" if "POZO" in tabla.columns else "")
        st.dataframe(
            tabla,
            use_container_width=True,
            hide_index=True,
            height=360
        )

    duracion_anim_ms = 650
    if animar_tiempo and not ver_todos_campo:
        velocidad_anim = salida_mapa_burbujas.selectbox(
            "Velocidad de animación", [0.5, 1, 2, 5, 10, 20], index=1,
            format_func=lambda v: f"{v:g}×", key=f"velocidad_anim_{modo_mapa}_{yac_mapa}"
        )
        duracion_anim_ms = max(30, round(650 / velocidad_anim))
        salida_mapa_burbujas.caption(
            ("Reproducir, Pausa e Inicio están arriba del mapa. " if seleccion_animada else "Play/Stop están arriba del mapa. ")
            + "El aceite se atenúa cuando no registra producción en ese mes; su acumulada se conserva. "
            "Los totales corresponden a los pozos visibles."
        )

    @st.cache_data(show_spinner=False)
    def preparar_animacion_burbujas(
        datos_mapa: pd.DataFrame,
        yac_mapa_arg,
        x_col_arg,
        y_col_arg,
        usar_gis=False,
        ver_todos=False,
        meses_visibles=None,
    ):
        if ver_todos or datos_mapa.empty:
            return pd.DataFrame(), []

        prod_anim = load_prod_calc().copy()
        prod_anim = prod_anim[
            prod_anim[COL_YAC].astype(str) == str(yac_mapa_arg)
        ].copy()
        prod_anim = prod_anim[
            prod_anim[COL_POZO].astype(str).isin(datos_mapa[COL_POZO].astype(str))
        ].copy()

        if prod_anim.empty:
            return pd.DataFrame(), []

        prod_anim[COL_FECHA] = pd.to_datetime(prod_anim[COL_FECHA], errors="coerce")
        prod_anim = prod_anim.dropna(subset=[COL_FECHA]).copy()
        prod_anim[COL_FECHA] = prod_anim[COL_FECHA].dt.normalize()

        for col in [COL_ACEITE_BBL, COL_INY_BBL]:
            prod_anim[col] = pd.to_numeric(prod_anim[col], errors="coerce").fillna(0)

        if prod_anim.empty:
            return pd.DataFrame(), []
        fechas_anim = list(pd.date_range(
            prod_anim[COL_FECHA].min().to_period("M").to_timestamp(),
            prod_anim[COL_FECHA].max().to_period("M").to_timestamp(), freq="MS"
        ))
        prod_anim[COL_FECHA] = prod_anim[COL_FECHA].dt.to_period("M").dt.to_timestamp()
        pozos_anim = sorted(datos_mapa[COL_POZO].dropna().astype(str).unique())

        base_anim = pd.MultiIndex.from_product(
            [fechas_anim, pozos_anim],
            names=[COL_FECHA, COL_POZO]
        ).to_frame(index=False)

        vol_anim = (
            prod_anim
            .groupby([COL_FECHA, COL_POZO], as_index=False)
            .agg(
                NP_MES=(COL_ACEITE_BBL, "sum"),
                WINJ_MES=(COL_INY_BBL, "sum")
            )
        )
        vol_anim[COL_POZO] = vol_anim[COL_POZO].astype(str)

        anim = base_anim.merge(vol_anim, on=[COL_FECHA, COL_POZO], how="left")
        anim[["NP_MES", "WINJ_MES"]] = anim[["NP_MES", "WINJ_MES"]].fillna(0)
        anim = anim.sort_values([COL_POZO, COL_FECHA])
        anim["NP_BLS_ANIM"] = anim.groupby(COL_POZO)["NP_MES"].cumsum()
        anim["WINJ_BLS_ANIM"] = anim.groupby(COL_POZO)["WINJ_MES"].cumsum()

        cols_coord_anim = [COL_POZO, "POZO", COL_YAC, x_col_arg, y_col_arg]
        if usar_gis:
            cols_coord_anim += ["LAT", "LON"]

        cols_coord_anim = [
            col for col in cols_coord_anim
            if col in datos_mapa.columns
        ]

        coords_anim = datos_mapa[cols_coord_anim].drop_duplicates(subset=[COL_POZO]).copy()
        coords_anim[COL_POZO] = coords_anim[COL_POZO].astype(str)
        anim = anim.merge(coords_anim, on=COL_POZO, how="left")
        anim = anim.dropna(subset=["LAT", "LON"] if usar_gis else [x_col_arg, y_col_arg]).copy()

        max_np_anim = anim["NP_BLS_ANIM"].max()
        max_iny_anim = anim["WINJ_BLS_ANIM"].max()
        anim["SIZE_NP_ANIM"] = np.where(
            max_np_anim > 0,
            14 + (anim["NP_BLS_ANIM"] / max_np_anim) * 75,
            14
        )
        anim["SIZE_INY_ANIM"] = np.where(
            max_iny_anim > 0,
            14 + (anim["WINJ_BLS_ANIM"] / max_iny_anim) * 75,
            14
        )
        if meses_visibles is not None:
            fechas_anim = fechas_anim[-meses_visibles:]
            anim = anim.loc[anim[COL_FECHA].ge(fechas_anim[0])].copy()

        anim["FECHA_TXT"] = anim[COL_FECHA].dt.strftime("%d/%m/%Y")
        anim["ETIQUETA_NP_ANIM"] = anim["NP_BLS_ANIM"].map(lambda v: f"{v/1000:,.1f}" if v > 0 else "")
        anim["ETIQUETA_INY_ANIM"] = anim["WINJ_BLS_ANIM"].map(lambda v: f"{v/1000:,.1f}" if v > 0 else "")
        anim["PRODUCIENDO_ANIM"] = anim["NP_MES"] > 0
        anim["COLOR_NP_ANIM"] = np.where(anim["PRODUCIENDO_ANIM"],
                                         "rgba(0,128,0,0.45)", "rgba(150,200,150,0.16)")
        anim["BORDE_NP_ANIM"] = np.where(anim["PRODUCIENDO_ANIM"],
                                         "green", "rgba(150,200,150,0.65)")
        anim["ANCHO_BORDE_NP_ANIM"] = np.where(anim["PRODUCIENDO_ANIM"], 2.5, 1.0)
        anim["INYECTANDO_ANIM"] = anim["WINJ_MES"] > 0
        anim["COLOR_INY_ANIM"] = np.where(
            anim["INYECTANDO_ANIM"],
            "rgba(0, 92, 255, 0.32)",
            "rgba(115, 190, 255, 0.18)"
        )
        anim["BORDE_INY_ANIM"] = np.where(
            anim["INYECTANDO_ANIM"],
            "#001BFF",
            "rgba(115, 190, 255, 0.70)"
        )
        anim["ANCHO_BORDE_INY_ANIM"] = np.where(
            anim["INYECTANDO_ANIM"],
            3.2,
            1.2
        )

        return anim, fechas_anim

    def controles_animacion_burbujas():
        return [dict(type="buttons", direction="left", x=0, y=1.18,
            xanchor="left", yanchor="top", showactive=False,
            buttons=[
                dict(label="Play",method="animate",args=[None,dict(
                    frame=dict(duration=duracion_anim_ms,redraw=True),
                    transition=dict(duration=0),fromcurrent=True,mode="immediate")]),
                dict(label="Stop",method="animate",args=[[None],dict(
                    frame=dict(duration=0,redraw=False),transition=dict(duration=0),mode="immediate")])
            ])]

    def totales_animacion(datos):
        np_mb = datos["NP_BLS_ANIM"].sum()/1000
        winj_mb = datos["WINJ_BLS_ANIM"].sum()/1000
        fecha_txt = pd.to_datetime(datos[COL_FECHA].iloc[0]).strftime("%m/%Y") if not datos.empty else ""
        return [dict(
            text=f"<b>{fecha_txt} · Np: {np_mb:,.1f} mb | Agua inyectada: {winj_mb:,.1f} mb</b>",
            x=1,y=1.18,xref="paper",yref="paper",xanchor="right",yanchor="top",
            showarrow=False,font=dict(size=14,color="#111827"),
            bgcolor="rgba(255,255,255,0.9)"
        )]

    def preparar_datos_graficas_animadas(pozo_sel):
        if not pozo_sel:
            return pd.DataFrame(), pd.DataFrame()

        prod_pozo_raw = df_base[
            df_base[COL_POZO].astype(str).str.strip() == str(pozo_sel).strip()
        ].copy()

        if yac_mapa != "Todos" and COL_YAC in prod_pozo_raw.columns:
            prod_pozo_raw = prod_pozo_raw[
                prod_pozo_raw[COL_YAC].astype(str) == str(yac_mapa)
            ].copy()

        if not prod_pozo_raw.empty:
            df_pozo_completo = completar_fechas_pozo(prod_pozo_raw)
            prod_pozo = calcular_columnas_produccion(df_pozo_completo)
            prod_pozo = prod_pozo.sort_values(COL_FECHA).reset_index(drop=True)
        else:
            prod_pozo = pd.DataFrame()

        pres_pozo = load_presiones()
        if not pres_pozo.empty:
            pres_pozo["TERMINACION"] = pres_pozo["TERMINACION"].astype(str).str.strip()
            pres_pozo["POZO"] = pres_pozo["POZO"].astype(str).str.strip()
            pres_pozo = pres_pozo[
                (pres_pozo["TERMINACION"] == str(pozo_sel).strip()) |
                (pres_pozo["POZO"] == str(pozo_sel).strip())
            ].copy()

            if yac_mapa != "Todos" and "YACIMIENTO" in pres_pozo.columns:
                pres_pozo = pres_pozo[
                    pres_pozo["YACIMIENTO"].astype(str) == str(yac_mapa)
                ].copy()

            pres_pozo["FECHA"] = pd.to_datetime(pres_pozo["FECHA"], errors="coerce")
            pres_pozo["PRESION"] = pd.to_numeric(pres_pozo["PRESION"], errors="coerce")
            pres_pozo = pres_pozo.dropna(subset=["FECHA", "PRESION"]).sort_values("FECHA")

        return prod_pozo, pres_pozo

    def pozos_disponibles_graficas_animadas(datos_mapa):
        cols_historia_anim = [
            col for col in ["NP_BLS", "WP_BLS", "GP_PC", "WINJ_BLS"]
            if col in datos_mapa.columns
        ]
        if not cols_historia_anim:
            return []

        datos = datos_mapa.copy()
        datos["TOTAL_HISTORIA_GRAF"] = (
            datos[cols_historia_anim]
            .apply(pd.to_numeric, errors="coerce")
            .fillna(0)
            .sum(axis=1)
        )

        return sorted(
            datos.loc[
                datos["TOTAL_HISTORIA_GRAF"] > 0,
                COL_POZO
            ].dropna().astype(str).unique()
        )

    @st.fragment
    def graficas_pozo_animadas_fragment(pozos_graficas_anim):
        if not pozos_graficas_anim:
            st.caption("No hay pozos con historia de produccion o inyeccion para graficar.")
            return

        pozo_sel_graf = st.selectbox(
            "Pozo para graficas",
            pozos_graficas_anim,
            key=f"pozo_graficas_anim_burbujas_{modo_mapa}_{yac_mapa}"
        )

        prod_graf, pres_graf = preparar_datos_graficas_animadas(pozo_sel_graf)

        if prod_graf.empty:
            st.info("No hay historia para el pozo seleccionado.")
            return

        fechas_rango = list(pd.to_datetime(prod_graf[COL_FECHA], errors="coerce"))
        if not pres_graf.empty:
            fechas_rango.extend(pd.to_datetime(pres_graf["FECHA"], errors="coerce"))
        fechas_rango = [fecha for fecha in fechas_rango if pd.notna(fecha)]
        rango_x = [min(fechas_rango), max(fechas_rango)] if fechas_rango else None

        def formato_grafica(fig, titulo, y1, y2=None):
            fig.update_layout(
                title=dict(
                    text=f"<b>{titulo}</b>",
                    x=0.02,
                    xanchor="left",
                    font=dict(size=14, family="Arial Black", color="#111827")
                ),
                template="plotly_white",
                hovermode="x unified",
                height=255,
                plot_bgcolor="#F8F8FF",
                paper_bgcolor="white",
                font=dict(family="Arial", size=11, color="#111827"),
                margin=dict(l=45, r=45, t=55, b=38),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="center",
                    x=0.5,
                    font=dict(size=10, family="Arial", color="#111827"),
                    bgcolor="rgba(255,255,255,0.8)",
                    bordercolor="#D1D5DB",
                    borderwidth=1
                )
            )
            fig.update_xaxes(
                range=rango_x,
                title_text="<b>Fecha</b>",
                tickformat="%d/%m/%Y",
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=10, color="#111827")
            )
            fig.update_yaxes(
                title_text=f"<b>{y1}</b>",
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                separatethousands=True,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=10, color="#111827"),
                secondary_y=False
            )
            if y2:
                fig.update_yaxes(
                    title_text=f"<b>{y2}</b>",
                    showgrid=False,
                    zeroline=False,
                    separatethousands=True,
                    showline=True,
                    linewidth=1.2,
                    linecolor="#111827",
                    ticks="outside",
                    tickfont=dict(size=10, color="#111827"),
                    secondary_y=True
                )
            return fig

        fig_aceite = make_subplots(specs=[[{"secondary_y": True}]])
        fig_aceite.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_QO],
            mode="lines+markers",
            name="Qo (bpd)",
            line=dict(width=2, color="#27AE60"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(39,174,96,0.18)",
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Qo:</b> %{y:,.2f} bpd<extra></extra>"
        ), secondary_y=False)
        if not pres_graf.empty:
            fig_aceite.add_trace(go.Scatter(
                x=pres_graf["FECHA"],
                y=pres_graf["PRESION"],
                mode="markers",
                name="Presion",
                marker=dict(size=7, color="#8E44AD", symbol="diamond"),
                connectgaps=False,
                hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Presion:</b> %{y:,.2f}<extra></extra>"
            ), secondary_y=True)
        st.plotly_chart(
            formato_grafica(fig_aceite, f"Aceite y presión - {pozo_sel_graf}",
                            "Qo [bpd]", "Presión [kg/cm²]"),
            use_container_width=True, config={"displaylogo": False}
        )

        qo_wor = pd.to_numeric(prod_graf[COL_QO], errors="coerce")
        qw_wor = pd.to_numeric(prod_graf[COL_QW], errors="coerce")
        valido_wor = np.isfinite(qo_wor) & np.isfinite(qw_wor) & qo_wor.gt(0) & qw_wor.ge(0)
        wor_graf = (qw_wor.where(valido_wor) / qo_wor.where(valido_wor)).replace(
            [np.inf, -np.inf], np.nan)
        fig_wor = make_subplots()
        fig_wor.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA], y=wor_graf,
            mode="lines+markers", name="WOR (Qw/Qo)",
            line=dict(width=2, color="#E67E22"), marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>WOR:</b> %{y:,.3f} bbl/bbl<extra></extra>"
        ))
        formato_grafica(fig_wor, f"WOR - {pozo_sel_graf}", "WOR [bbl/bbl]")
        fig_wor.update_yaxes(rangemode="tozero")
        st.plotly_chart(
            fig_wor, use_container_width=True, config={"displaylogo": False}
        )

        fig_agua = make_subplots(specs=[[{"secondary_y": True}]])
        fig_agua.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_WC],
            mode="lines+markers",
            name="% Agua",
            line=dict(width=2, color="#0000FF"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>% Agua:</b> %{y:,.2f}<extra></extra>"
        ), secondary_y=False)
        fig_agua.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_QW],
            mode="lines+markers",
            name="Qw (bpd)",
            line=dict(width=2, color="#3498DB"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(52,152,219,0.16)",
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Qw:</b> %{y:,.2f} bpd<extra></extra>"
        ), secondary_y=True)
        st.plotly_chart(
            formato_grafica(fig_agua, f"Corte de agua y agua - {pozo_sel_graf}", "% Agua", "Qw"),
            use_container_width=True,
            config={"displaylogo": False}
        )

        fig_gas = make_subplots(specs=[[{"secondary_y": True}]])
        fig_gas.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_QG],
            mode="lines+markers",
            name="Qg (mpcd)",
            line=dict(width=2, color="#FF0000"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Qg:</b> %{y:,.2f} mpcd<extra></extra>"
        ), secondary_y=False)
        fig_gas.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_RGA],
            mode="lines+markers",
            name="RGA (pc/bl)",
            line=dict(width=2, color="#E67E22"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>RGA:</b> %{y:,.2f} pc/bl<extra></extra>"
        ), secondary_y=True)
        st.plotly_chart(
            formato_grafica(fig_gas, f"Gas y RGA - {pozo_sel_graf}", "Qg", "RGA"),
            use_container_width=True,
            config={"displaylogo": False}
        )

        fig_acum = make_subplots(specs=[[{"secondary_y": True}]])
        fig_acum.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_NP],
            mode="lines+markers",
            name="Np (mbl)",
            line=dict(width=2, color="#008000"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Np:</b> %{y:,.2f} mbl<extra></extra>"
        ), secondary_y=False)
        fig_acum.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_WP],
            mode="lines+markers",
            name="Wp (mbl)",
            line=dict(width=2, color="#1E88E5"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Wp:</b> %{y:,.2f} mbl<extra></extra>"
        ), secondary_y=False)
        fig_acum.add_trace(go.Scatter(
            x=prod_graf[COL_FECHA],
            y=prod_graf[COL_GP],
            mode="lines+markers",
            name="Gp (mmpc)",
            line=dict(width=2, color="#E53935"),
            marker=dict(size=3),
            connectgaps=False,
            hovertemplate="<b>Fecha:</b> %{x|%d/%m/%Y}<br><b>Gp:</b> %{y:,.2f} mmpc<extra></extra>"
        ), secondary_y=True)
        st.plotly_chart(
            formato_grafica(fig_acum, f"Acumuladas - {pozo_sel_graf}", "Np / Wp", "Gp"),
            use_container_width=True,
            config={"displaylogo": False}
        )

    # =====================================================
    # MAPA GIS
    # =====================================================
    def dibujar_drene_evaluaciones(figura, gis=False):
        if not mostrar_drene_eval:
            return
        if animar_tiempo:
            salida_mapa_burbujas.caption(
                "Los radios de sensibilidad FR son una referencia fija calculada con la Np al último dato disponible, igual que en Mapas."
            )
        try:
            evaluaciones, fuente_eval = preparar_radios_evaluacion_cache(Path(ruta_db).stat().st_mtime_ns)
            from radios_evaluacion import agregar_radios_evaluacion, normalizar, preparar_radios_evaluacion
            visibles = mapa[[COL_POZO, COL_YAC, "POZO"]].copy()
            for col in [COL_POZO, COL_YAC]:
                visibles[col] = visibles[col].fillna("").map(normalizar)
            visibles = visibles.drop_duplicates([COL_POZO, COL_YAC])
            for col in ["TERMINACION", "YACIMIENTO"]:
                if col not in evaluaciones:
                    evaluaciones[col] = pd.Series(dtype=str)
                evaluaciones[col] = evaluaciones[col].fillna("").map(normalizar)
            base_eval = visibles.merge(evaluaciones.drop(columns="POZO", errors="ignore"),
                on=["TERMINACION","YACIMIENTO"], how="left")
            radios_eval = preparar_radios_evaluacion(
                base_eval, preparar_acumuladas_mapa(), fr_drene_eval, bo_drene_eval)
        except (ValueError, sqlite3.Error) as error_eval:
            salida_mapa_burbujas.warning(f"No se pudo cargar la sensibilidad FR: {error_eval}")
            return
        tipos_visibles = []
        if mostrar_drene_eval and mostrar_radio_total_eval:
            tipos_visibles.append("Np total")
        if mostrar_drene_eval and mostrar_radio_primaria_eval:
            tipos_visibles.append("Np primaria")
        dibujados_eval = agregar_radios_evaluacion(
            figura, radios_eval.loc[radios_eval.TIPO_NP.isin(tipos_visibles)], mapa, x_col, y_col, gis=gis)
        salida_mapa_burbujas.caption(
            f"Radio volumétrico · FR {fr_drene_eval:.0%} · petrofísica: {fuente_eval}. "
            "Azul: Radio Drene Volumétrico (Np total) · Naranja: Radio Drene Primaria (Np primaria). "
            "Ambas en barriles, con el mismo FR y Bo; h en metros; porosidad y Sw en fracción. "
            "A = Np × Bo / [6.28981 × h × φ × (1 − Sw) × FR]; r = √(A/π). "
            "La distancia entre pozos y los radios precargados no intervienen."
        )
        with salida_mapa_burbujas.expander("Datos del radio de drene – Sensibilidad FR"):
            tabla_eval = radios_eval.copy()
            tabla_eval["EN_MAPA"] = pd.Series(
                list(zip(tabla_eval.TERMINACION, tabla_eval.TIPO_NP)), index=tabla_eval.index
            ).isin(set(zip(dibujados_eval.TERMINACION, dibujados_eval.TIPO_NP))) & tabla_eval.MOTIVO.eq("")
            sin_coord = (~tabla_eval.EN_MAPA & tabla_eval.MOTIVO.eq("") &
                         tabla_eval.TIPO_NP.isin(tipos_visibles))
            tabla_eval.loc[sin_coord, "MOTIVO"] = "Sin coordenadas válidas"
            tabla_eval.loc[sin_coord, "ESTADO_DATOS"] = "Sin datos suficientes"
            st.dataframe(tabla_eval[["POZO","TERMINACION","YACIMIENTO","TIPO_NP","NP_BLS","ESPESOR",
                "POROSIDAD","SW","BO_USADO","FR_USADO","N_DRENADO_BBL","AREA_M2","RADIO_M",
                "ESTADO_DATOS","EN_MAPA","MOTIVO"]].rename(columns={"TIPO_NP":"Producción usada","NP_BLS":"Np [bbl]",
                "ESPESOR":"h [m]","POROSIDAD":"Porosidad [fracción]","SW":"Sw [fracción]",
                "BO_USADO":"Bo [m³/m³]","FR_USADO":"FR [fracción]","N_DRENADO_BBL":"N drenado [bbl]",
                "AREA_M2":"Área [m²]","RADIO_M":"Radio [m]","ESTADO_DATOS":"Estado del cálculo",
                "EN_MAPA":"En mapa","MOTIVO":"Motivo"}), hide_index=True, width="stretch")

    def dibujar_trayectorias_pozos(figura, pozos, gis=False):
        if not es_modulo_mapas or ver_todos_campo or ver_campanas_global:
            return

        columnas = ["SUP X UTM", "SUP Y UTM", "CIMA X UTM", "CIMA Y UTM"]
        if not set(columnas).issubset(pozos.columns):
            return

        coordenadas = (
            pozos.loc[pozos["ESTADO_MAPA"].isin(estados_activos_mapa), columnas]
            .apply(pd.to_numeric, errors="coerce")
            .drop_duplicates()
            .to_numpy(dtype=float)
        )
        superficie, cima = coordenadas[:, :2], coordenadas[:, 2:]
        validas = np.isfinite(coordenadas).all(axis=1) & (superficie != cima).any(axis=1)
        if not validas.any():
            return

        extremos = coordenadas[validas].reshape(-1, 2)
        if gis:
            puntos = convertir_utm_a_latlon(pd.DataFrame(extremos, columns=["X", "Y"]), "X", "Y")
            extremos = puntos[["LON", "LAT"]].to_numpy()

        # Separa los pozos con valores vac?os para dibujarlos en una sola traza.
        segmentos = np.full((validas.sum(), 3, 2), np.nan)
        segmentos[:, :2, :] = extremos.reshape(-1, 2, 2)
        x, y = segmentos.reshape(-1, 2).T
        estilo = dict(
            mode="lines", line=dict(color="black", width=1.5),
            name="Trayectorias", hoverinfo="skip", connectgaps=False,
        )
        if gis:
            figura.add_trace(go.Scattermapbox(lon=x, lat=y, **estilo))
        else:
            figura.add_trace(go.Scatter(x=x, y=y, **estilo))

    meses_visibles = None
    if modulo_animado and animar_tiempo and not seleccion_animada and not ver_todos_campo and yac_mapa == "JSA":
        periodos = {"\u00daltimos 10 a\u00f1os": 120, "\u00daltimos 20 a\u00f1os": 240, "Historia completa": None}
        periodo = salida_mapa_burbujas.selectbox(
            "Periodo de la animaci\u00f3n", list(periodos), key="periodo_animado_jsa",
            help="Los acumulados incluyen la historia anterior al primer mes mostrado.",
        )
        meses_visibles = periodos[periodo]

    if tipo_mapa == "Mapa GIS":

        mapa_gis = convertir_utm_a_latlon(mapa, x_col, y_col)

        if animar_tiempo and not ver_todos_campo:
            cols_anim_gis = [
                col for col in [COL_POZO, "POZO", COL_YAC, x_col, y_col, "LAT", "LON"]
                if col in mapa_gis.columns
            ]
            anim_gis, fechas_anim = preparar_animacion_burbujas(
                mapa_gis[cols_anim_gis].copy(),
                yac_mapa,
                x_col,
                y_col,
                usar_gis=True,
                ver_todos=ver_todos_campo,
                meses_visibles=meses_visibles
            )

            if anim_gis.empty or not fechas_anim:
                st.warning("No hay historia de aceite o inyección para animar con los filtros actuales.")
            else:
                fecha_ini_anim = fechas_anim[0]
                datos_ini = anim_gis[anim_gis[COL_FECHA] == fecha_ini_anim].copy()
                datos_np_ini = datos_ini[datos_ini["NP_BLS_ANIM"] > 0].copy()
                datos_iny_ini = datos_ini[datos_ini["WINJ_BLS_ANIM"] > 0].copy()

                fig_anim_gis = go.Figure()

                fig_anim_gis.add_trace(go.Scattermapbox(
                    lat=datos_np_ini["LAT"],
                    lon=datos_np_ini["LON"],
                    mode="markers+text" if (mostrar_nombres or mostrar_etiquetas_burbujas) else "markers",
                    text=(datos_np_ini["ETIQUETA_NP_ANIM"] if mostrar_etiquetas_burbujas else datos_np_ini["POZO"] if mostrar_nombres else None),
                    textposition="top center",
                    marker=dict(
                        size=datos_np_ini["SIZE_NP_ANIM"],
                        color=datos_np_ini["COLOR_NP_ANIM"],
                        opacity=1
                    ),
                    name="Np acumulado",
                    customdata=datos_np_ini[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT"]],
                    hovertemplate=
                        "<b>Pozo:</b> %{customdata[0]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                        "<b>Fecha:</b> %{customdata[4]}<br>" +
                        "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                        "<b>Winj:</b> %{customdata[3]:,.0f} bls<br>" +
                        "<extra></extra>"
                ))

                fig_anim_gis.add_trace(go.Scattermapbox(
                    lat=datos_iny_ini["LAT"],
                    lon=datos_iny_ini["LON"],
                    mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                    text=datos_iny_ini["ETIQUETA_INY_ANIM"] if mostrar_etiquetas_burbujas else None,
                    textposition="bottom center",
                    marker=dict(
                        size=datos_iny_ini["SIZE_INY_ANIM"],
                        color=datos_iny_ini["COLOR_INY_ANIM"],
                        opacity=0.70
                    ),
                    name="Winj acumulado",
                    customdata=datos_iny_ini[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "WINJ_MES"]],
                    hovertemplate=
                        "<b>Pozo:</b> %{customdata[0]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                        "<b>Fecha:</b> %{customdata[4]}<br>" +
                        "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                        "<b>Winj:</b> %{customdata[3]:,.0f} bls<br>" +
                        "<b>Inyeccion del mes:</b> %{customdata[5]:,.0f} bls<br>" +
                        "<extra></extra>"
                ))

                if mostrar_inyectores_operando and not inyectores_operando_mapa.empty:
                    iny_gis = convertir_utm_a_latlon(inyectores_operando_mapa, x_col, y_col)
                    fig_anim_gis.add_trace(go.Scattermapbox(
                        lat=iny_gis["LAT"],
                        lon=iny_gis["LON"],
                        mode="markers",
                        marker=dict(size=22, color="#800080", opacity=0.95),
                        name="Inyectores operando",
                        customdata=iny_gis[["POZO", COL_YAC, "Operando", "VI_BLS"]],
                        hovertemplate=
                            "<b>Inyector operando:</b> %{customdata[0]}<br>" +
                            "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                            "<b>Operando:</b> %{customdata[2]}<br>" +
                            "<b>Vi:</b> %{customdata[3]:,.0f} bls<br>" +
                            "<extra></extra>"
                    ))

                frames_gis = []
                steps_gis = []
                for indice_anim, (fecha_anim, datos_frame) in enumerate(anim_gis.groupby(COL_FECHA, sort=True)):
                    datos_np = datos_frame[datos_frame["NP_BLS_ANIM"] > 0].copy()
                    datos_iny = datos_frame[datos_frame["WINJ_BLS_ANIM"] > 0].copy()
                    nombre_frame = pd.to_datetime(fecha_anim).strftime("%d/%m/%Y")

                    frames_gis.append(dict(
                        name=nombre_frame,
                        layout=dict(annotations=totales_animacion(datos_frame), sliders=[dict(active=indice_anim)]),
                        traces=[0, 1],
                        data=[
                            dict(
                                type="scattermapbox",
                                lat=datos_np["LAT"],
                                lon=datos_np["LON"],
                                mode="markers+text" if (mostrar_nombres or mostrar_etiquetas_burbujas) else "markers",
                                text=(datos_np["ETIQUETA_NP_ANIM"] if mostrar_etiquetas_burbujas else datos_np["POZO"] if mostrar_nombres else None),
                                textposition="top center",
                                marker=dict(size=datos_np["SIZE_NP_ANIM"], color=datos_np["COLOR_NP_ANIM"], opacity=1),
                                customdata=datos_np[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT"]]
                            ),
                            dict(
                                type="scattermapbox",
                                lat=datos_iny["LAT"],
                                lon=datos_iny["LON"],
                                mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                                text=datos_iny["ETIQUETA_INY_ANIM"] if mostrar_etiquetas_burbujas else None,
                                textposition="bottom center",
                                marker=dict(size=datos_iny["SIZE_INY_ANIM"], color=datos_iny["COLOR_INY_ANIM"], opacity=0.70),
                                customdata=datos_iny[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "WINJ_MES"]]
                            )
                        ]
                    ))
                    steps_gis.append(dict(
                        label=nombre_frame,
                        value=nombre_frame,
                        method="animate",
                        args=[[nombre_frame], {
                            "frame": {"duration": 0, "redraw": True},
                            "transition": {"duration": 0},
                            "mode": "immediate"
                        }]
                    ))

                fig_anim_gis.frames = frames_gis

                centro_gis_anim = dict(lat=mapa_gis["LAT"].mean(), lon=mapa_gis["LON"].mean())
                zoom_gis_anim = 12

                if aplicar_zoom_pozo and "POZO" in mapa_gis.columns:
                    row_zoom_gis = mapa_gis[mapa_gis["POZO"].astype(str) == str(pozo_zoom)]
                    if not row_zoom_gis.empty:
                        centro_gis_anim = dict(
                            lat=row_zoom_gis["LAT"].iloc[0],
                            lon=row_zoom_gis["LON"].iloc[0]
                        )
                        zoom_gis_anim = 15

                fig_anim_gis.update_layout(
                    title=f"<b>Animación acumulada Np / Winj - {yac_mapa}</b>",
                    dragmode="pan",
                    mapbox=dict(style="open-street-map", center=centro_gis_anim, zoom=zoom_gis_anim, uirevision=mapa_uirevision),
                    height=850,
                    margin=dict(l=0, r=0, t=170, b=95),
                    showlegend=True,
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    updatemenus=controles_animacion_burbujas(),
                    annotations=totales_animacion(datos_ini),
                    sliders=[
                        dict(
                            active=0,
                            x=0.01,
                            y=-0.03,
                            len=0.95,
                            currentvalue=dict(prefix="Fecha: "),
                            steps=steps_gis
                        )
                    ]
                )

                salida_mapa_burbujas.plotly_chart(
                    fig_anim_gis,
                    use_container_width=True,
                    key=f"{mapa_plot_key}_anim_gis",
                    config={"scrollZoom": True, "displaylogo": False}
                )

                mostrar_tabla_pozos_mapa(mapa)

                return

        fig_gis = go.Figure()
        dibujar_trayectorias_pozos(fig_gis, mapa, gis=True)

        if not ver_todos_campo:

            mapa_burb = mapa_gis[mapa_gis[variable] > 0].copy()
            colores_gis = colores_operando(mapa_burb, color_burbuja)

            if not mapa_burb.empty:

                fig_gis.add_trace(
                    go.Scattermapbox(
                        lat=mapa_burb["LAT"],
                        lon=mapa_burb["LON"],
                        mode="markers+text" if mostrar_nombres else "markers",
                        text=mapa_burb["POZO"] if mostrar_nombres else None,
                        textfont=dict(color=color_nombre_pozo) if es_modulo_mapas else None,
                        textposition="top center",
                        marker=dict(
                            size=mapa_burb["SIZE"],
                            color=(np.where(colores_gis == morado_operando, relleno_iny_operando, colores_gis)
                                   if destacar_operando and variable == "WINJ_BLS" and terminaciones_iny
                                   else colores_gis),
                            opacity=opacidad_burbujas(colores_gis, 0.45)
                        ),
                        name="Producción acumulada",
                        customdata=mapa_burb[
                            ["POZO", COL_YAC, "NP_BLS", "WP_BLS", "WINJ_BLS", "GP_PC", "MESES_OPERANDO", "NP_NORM_MB"]
                        ],
                        hovertemplate=
                            "<b>Pozo:</b> %{customdata[0]}<br>" +
                            "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                            "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                            "<b>Wp:</b> %{customdata[3]:,.0f} bls<br>" +
                            "<b>Winj:</b> %{customdata[4]:,.0f} bls<br>" +
                            "<b>Gp:</b> %{customdata[5]:,.0f} pc<br>" +
                            "<b>Meses operando:</b> %{customdata[6]:,.0f}<br>" +
                            "<b>Np normalizada:</b> %{customdata[7]:,.2f} mb/mes<br>" +
                            "<extra></extra>"
                    )
                )

        if ver_campanas_global:
            for grupo_historico, color in colores_agrupacion_historica.items():
                if ver_rma_global or mostrar_todas_campanas_por_yacimiento:
                    mascara_grupo = mapa_gis[columna_color_historica].astype(str).str.upper().str.strip() == str(grupo_historico)
                else:
                    mascara_grupo = pd.to_numeric(mapa_gis[columna_color_historica], errors="coerce") == grupo_historico
                tmp = mapa_gis[mascara_grupo].copy()
                if tmp.empty:
                    continue
                fig_gis.add_trace(go.Scattermapbox(
                    lat=tmp["LAT"], lon=tmp["LON"],
                    mode="markers+text" if mostrar_nombres else "markers",
                    text=tmp["POZO"] if mostrar_nombres else None,
                    textposition="top center",
                    textfont=dict(color="#000000", size=12) if not ver_rma_global else None,
                    marker=dict(size=10, color=color),
                    name=str(grupo_historico),
                    customdata=tmp[["POZO", COL_YAC] + (["QOI_RMA_MAPA"] if ver_rma_global else ([COL_YAC] if mostrar_todas_campanas_por_yacimiento else ["CAMPANA_ANIO"]))],
                    hovertemplate=("<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Qoi RMA:</b> %{customdata[2]:,.2f} bpd<extra></extra>" if ver_rma_global else ("<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<extra></extra>" if mostrar_todas_campanas_por_yacimiento else "<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Año:</b> %{customdata[2]}<extra></extra>")),
                    legendgroup=f"historico_{grupo_historico}", showlegend=True
                ))

            if mostrar_qoi_campana and not ver_rma_global:
                qoi_gis = mapa_gis[mapa_gis["SIZE_QOI_CAMPANA"] > 0].copy()
                if not qoi_gis.empty:
                    fig_gis.add_trace(go.Scattermapbox(
                        lat=qoi_gis["LAT"], lon=qoi_gis["LON"], mode="markers",
                        marker=dict(size=qoi_gis["SIZE_QOI_CAMPANA"] + 5, color="#1F2937", opacity=0.88),
                        name="Borde Qoi", legendgroup="qoi_campana", showlegend=False,
                        hoverinfo="skip"
                    ))
                    fig_gis.add_trace(go.Scattermapbox(
                        lat=qoi_gis["LAT"], lon=qoi_gis["LON"], mode="markers",
                        marker=dict(
                            size=qoi_gis["SIZE_QOI_CAMPANA"],
                            color=qoi_gis["QOI_CAMPANA"],
                            colorscale=escala_qoi_rangos,
                            cmin=0,
                            cmax=1000,
                            opacity=0.62,
                            showscale=True,
                            colorbar=dict(
                                title=dict(text="Qoi [bpd]"), thickness=14,
                                tickvals=[25, 75, 130, 580],
                                ticktext=["0-50", ">50-100", ">100-160", ">160"]
                            )
                        ),
                        name="Qoi campaña", legendgroup="qoi_campana", showlegend=True,
                        customdata=qoi_gis[["POZO", COL_YAC, "CAMPANA_ANIO", "QOI_CAMPANA"]],
                        hovertemplate="<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Año:</b> %{customdata[2]}<br><b>Qoi:</b> %{customdata[3]:,.2f} bpd<extra></extra>"
                    ))

            acumuladas_campana = [
                (mostrar_np_total_campana, "NP_BLS", "SIZE_NP_TOTAL_CAMPANA", "Np total", escala_parula, "#2450A4"),
                (mostrar_np_12m_campana, "NP_12M_BLS", "SIZE_NP_12M_CAMPANA", "Np a 1 año", "Oranges", "#9A3412"),
                (
                    mostrar_np_60m_campana, "NP_60M_BLS", "SIZE_NP_60M_CAMPANA", "Np a 5 años",
                    escala_np_5_ktia if usar_rangos_np_5_ktia else escala_np_5_rangos, "#1E3A8A"
                ),
            ]
            for mostrar_np, col_np, col_size, etiqueta_np, escala_np, borde_np in acumuladas_campana:
                if not mostrar_np or ver_rma_global:
                    continue
                np_gis = mapa_gis[mapa_gis[col_size] > 0].copy()
                if col_np == "NP_BLS":
                    np_gis = np_gis[
                        pd.to_numeric(np_gis["CAMPANA_ANIO"], errors="coerce")
                        .isin(anios_np_total_sel)
                    ].copy()
                if np_gis.empty:
                    continue
                fig_gis.add_trace(go.Scattermapbox(
                    lat=np_gis["LAT"], lon=np_gis["LON"], mode="markers",
                    marker=dict(
                        size=np_gis[col_size], color=np_gis[col_np] / 1000.0,
                        colorscale=escala_np,
                        cmin=0 if col_np in ["NP_BLS", "NP_60M_BLS"] else None,
                        cmax=(
                            mapa_gis["NP_BLS"].max() / 1000.0
                            if col_np == "NP_BLS"
                            else (300 if col_np == "NP_60M_BLS" else None)
                        ),
                        opacity=0.4 if col_np == "NP_BLS" else 0.62,
                        showscale=True,
                        colorbar=dict(
                            title=dict(text=f"{etiqueta_np} [mb]"), thickness=14,
                            tickvals=[15, 65, 150, 250] if col_np == "NP_60M_BLS" else None,
                            ticktext=["0-30", ">30-100", ">100-200", ">200"] if col_np == "NP_60M_BLS" else None
                        )
                    ),
                    name=etiqueta_np, legendgroup=f"{col_np}_campana", showlegend=True,
                    customdata=np_gis[["POZO", COL_YAC, "CAMPANA_ANIO", col_np]],
                    hovertemplate=(
                        "<b>Pozo:</b> %{customdata[0]}<br>"
                        "<b>Yacimiento:</b> %{customdata[1]}<br>"
                        "<b>Año:</b> %{customdata[2]}<br>"
                        f"<b>{etiqueta_np}:</b> %{{customdata[3]:,.0f}} bls<extra></extra>"
                    )
                ))
        elif ver_todos_campo and variable == "SAP":

            mapa_gis["SAP_MAPA"] = (
                mapa_gis["SAP"]
                .astype(str)
                .str.strip()
                .str.upper()
                .replace({
                    "": "SIN SAP",
                    "NAN": "SIN SAP",
                    "NONE": "SIN SAP"
                })
            )

            for sap, color, posicion_nombre in (
                (sap, color, posicion)
                for sap, color in leyenda_sap.items()
                for posicion in mapa_gis["POSICION_NOMBRE"].unique()
            ):

                tmp = mapa_gis[(mapa_gis["SAP_MAPA"] == sap) & mapa_gis["POSICION_NOMBRE"].eq(posicion_nombre)].copy()

                if tmp.empty:
                    continue

                fig_gis.add_trace(
                    go.Scattermapbox(
                        lat=tmp["LAT"],
                        lon=tmp["LON"],
                        mode="markers+text" if mostrar_nombres else "markers",
                        text=tmp["POZO"] if mostrar_nombres else None,
                        textposition=posicion_nombre,
                        textfont=dict(color=color_nombre_pozo) if es_modulo_mapas else None,
                        marker=dict(
                            size=6 if es_modulo_mapas else 9,
                            color=color
                        ),
                        name=sap,
                        customdata=tmp[["POZO", "YACIMIENTO", "ESTADO", "SAP"]],
                        hovertemplate=
                            "<b>Pozo:</b> %{customdata[0]}<br>" +
                            "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                            "<b>Estado:</b> %{customdata[2]}<br>" +
                            "<b>SAP:</b> %{customdata[3]}<br>" +
                            "<extra></extra>",
                        legendgroup=sap,
                        showlegend=not any(traza.legendgroup == sap for traza in fig_gis.data)
                    )
                )

        elif not ver_campanas_global:

            for estado, color, posicion_nombre in (
                (estado, color, posicion)
                for estado, color in sorted(leyenda_estados.items(), key=lambda item: item[0] == "OP")
                for posicion in mapa_gis["POSICION_NOMBRE"].unique()
            ):

                if estado not in estados_activos_mapa:
                    continue

                tmp = mapa_gis[(mapa_gis["ESTADO_MAPA"] == estado) & mapa_gis["POSICION_NOMBRE"].eq(posicion_nombre)].copy()

                if tmp.empty:
                    continue

                fig_gis.add_trace(
                    go.Scattermapbox(
                        lat=tmp["LAT"],
                        lon=tmp["LON"],
                        mode="markers+text" if mostrar_nombres else "markers",
                        text=tmp["POZO"] if mostrar_nombres else None,
                        textposition=posicion_nombre,
                        textfont=dict(color=color_nombre_pozo) if es_modulo_mapas else None,
                        marker=dict(
                            size=5 if es_modulo_mapas else 7,
                            color=color
                        ),
                        name=etiqueta_estado_mapa(estado),
                        customdata=tmp[["POZO", COL_YAC, "ESTADO", "SAP"]],
                        hovertemplate=
                            "<b>Pozo:</b> %{customdata[0]}<br>" +
                            "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                            "<b>Estado:</b> %{customdata[2]}<br>" +
                            "<b>SAP:</b> %{customdata[3]}<br>" +
                            "<extra></extra>",
                        legendgroup=estado,
                        showlegend=not any(traza.legendgroup == estado for traza in fig_gis.data)
                    )
                )

        if not muestreos_agua_mapa.empty:
            muestreos_gis = convertir_utm_a_latlon(muestreos_agua_mapa, x_col, y_col)

            fig_gis.add_trace(go.Scattermapbox(
                lat=muestreos_gis["LAT"],
                lon=muestreos_gis["LON"],
                mode="markers",
                marker=dict(
                    size=muestreos_gis["SIZE_MUESTREO"] + 4,
                    color="#0057FF",
                    opacity=0.85
                ),
                name="Borde Muestreos % Agua",
                legendgroup="muestreos_agua",
                showlegend=False,
                hoverinfo="skip"
            ))

            fig_gis.add_trace(go.Scattermapbox(
                lat=muestreos_gis["LAT"],
                lon=muestreos_gis["LON"],
                mode="markers+text",
                text=muestreos_gis["ETIQUETA_MUESTREO"],
                textposition="bottom center",
                marker=dict(
                    size=muestreos_gis["SIZE_MUESTREO"],
                    color="#8EDBFF",
                    opacity=0.82
                ),
                name="Muestreos % Agua",
                legendgroup="muestreos_agua",
                customdata=muestreos_gis[["POZO", "TERMINACION", COL_YAC, "FECHA MUESTREO", "% AGUA LAB"]],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Terminación:</b> %{customdata[1]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                    "<b>Fecha muestreo:</b> %{customdata[3]|%d/%m/%Y}<br>" +
                    "<b>% Agua Lab:</b> %{customdata[4]:,.1f}%<br>" +
                    "<extra></extra>",
                showlegend=True
            ))

        loc_gis = pd.DataFrame()
        if not localizaciones_mapa.empty:
            loc_gis = convertir_utm_a_latlon(localizaciones_mapa, x_col, y_col)

            for categoria, color in colores_localizaciones.items():
                tmp_loc = loc_gis[loc_gis["CATEGORIA"].astype(str).str.upper() == categoria].copy()

                if tmp_loc.empty:
                    continue

                fig_gis.add_trace(go.Scattermapbox(
                    lat=tmp_loc["LAT"],
                    lon=tmp_loc["LON"],
                    mode="markers+text" if mostrar_nombres else "markers",
                    text=tmp_loc["POZO"] if mostrar_nombres else None,
                    textposition="bottom center",
                    marker=dict(
                        size=13,
                        color=color,
                        opacity=0.95
                    ),
                    name=f"Loc {filtro_localizaciones} {categoria}",
                    customdata=tmp_loc[["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA", "ANO"]],
                    hovertemplate=
                        "<b>Localizacion:</b> %{customdata[0]}<br>" +
                        "<b>Terminacion:</b> %{customdata[1]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                        "<b>Categoria:</b> %{customdata[3]}<br>" +
                        "<b>Año de entrada:</b> %{customdata[4]}<br>" +
                        "<extra></extra>",
                    legendgroup=f"loc_{categoria}",
                    showlegend=True
                ))

        if destacar_operando and variable == "WINJ_BLS":
            inyectores_pendientes = quitar_inyectores_con_burbuja(inyectores_pendientes, mapa_burb)
        if (destacar_operando or mostrar_inyectores_operando) and not inyectores_pendientes.empty:
            iny_gis = convertir_utm_a_latlon(inyectores_pendientes, x_col, y_col)

            fig_gis.add_trace(go.Scattermapbox(
                lat=iny_gis["LAT"],
                lon=iny_gis["LON"],
                mode="markers",
                marker=dict(
                    size=tamanos_inyectores_operando(iny_gis) if destacar_operando else (14 if ver_todos_campo else 22),
                    color=relleno_iny_operando if destacar_operando else "#800080",
                    opacity=1 if destacar_operando else 0.95
                ),
                name="Inyectores operando",
                customdata=iny_gis[["POZO", COL_YAC, "Operando", "VI_BLS"]],
                hovertemplate=
                    "<b>Inyector operando:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Operando:</b> %{customdata[2]}<br>" +
                    "<b>Vi:</b> %{customdata[3]:,.0f} bls<br>" +
                    "<extra></extra>",
                showlegend=True
            ))

        if not lineas_2d_render.empty:
            for nombre_linea in lineas_2d_render["CAPA"].dropna().astype(str).unique():
                linea = lineas_2d_render[
                    lineas_2d_render["CAPA"].astype(str) == nombre_linea
                ].copy()

                fig_gis.add_trace(go.Scattermapbox(
                    lat=linea["LAT"],
                    lon=linea["LON"],
                    mode="lines",
                    line=dict(
                        color=linea["COLOR"].dropna().iloc[0] if linea["COLOR"].notna().any() else "#7C3AED",
                        width=float(linea["WIDTH"].dropna().iloc[0]) if linea["WIDTH"].notna().any() else 3
                    ),
                    name=nombre_linea,
                    hovertemplate=f"<b>{nombre_linea}</b><extra></extra>",
                    showlegend=True
                ))

        if ver_todos_campo and mostrar_instalaciones_gis:
            instalaciones_gis = load_instalaciones_gis()

            if not instalaciones_gis.empty:
                estilos_instalaciones = {
                    "BATERIA": {"color": "purple", "name": "Baterias"},
                    "SIACO": {"color": "cyan", "name": "SIACO"},
                    "COMPRESORA": {"color": "red", "name": "Compresora"},
                }

                for tipo_inst, estilo_inst in estilos_instalaciones.items():
                    tmp_inst = instalaciones_gis[
                        instalaciones_gis["INSTALACION"].astype(str).str.upper() == tipo_inst
                    ].copy()

                    if tmp_inst.empty:
                        continue

                    fig_gis.add_trace(go.Scattermapbox(
                        lat=tmp_inst["LAT"],
                        lon=tmp_inst["LON"],
                        mode="markers",
                        marker=dict(
                            size=18,
                            color="black",
                            opacity=0.95
                        ),
                        name=f"Borde {estilo_inst['name']}",
                        legendgroup=f"inst_{tipo_inst}",
                        showlegend=False,
                        hoverinfo="skip"
                    ))

                    fig_gis.add_trace(go.Scattermapbox(
                        lat=tmp_inst["LAT"],
                        lon=tmp_inst["LON"],
                        mode="markers+text" if mostrar_nombres else "markers",
                        text=tmp_inst["ALIAS"] if mostrar_nombres else None,
                        textposition="bottom center",
                        marker=dict(
                            size=14,
                            color=estilo_inst["color"],
                            opacity=0.95
                        ),
                        name=estilo_inst["name"],
                        customdata=tmp_inst[["ALIAS", "INSTALACION", "CAMPO"]],
                        hovertemplate=
                            "<b>Instalacion:</b> %{customdata[0]}<br>" +
                            "<b>Tipo:</b> %{customdata[1]}<br>" +
                            "<b>Campo:</b> %{customdata[2]}<br>" +
                            "<extra></extra>",
                        legendgroup=f"inst_{tipo_inst}",
                        showlegend=True
                    ))

        centro_gis = dict(
            lat=mapa_gis["LAT"].mean(),
            lon=mapa_gis["LON"].mean()
        )
        zoom_gis = 12

        if pozo_zoom != "Todos":
            row_zoom_gis = pd.DataFrame()
            if "POZO" in mapa_gis.columns:
                row_zoom_gis = mapa_gis[
                    mapa_gis["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
                ]
            if row_zoom_gis.empty and not loc_gis.empty and "POZO" in loc_gis.columns:
                row_zoom_gis = loc_gis[
                    loc_gis["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
                ]

            if not row_zoom_gis.empty:
                lat0 = row_zoom_gis["LAT"].iloc[0]
                lon0 = row_zoom_gis["LON"].iloc[0]
                if aplicar_zoom_pozo:
                    centro_gis = dict(lat=lat0, lon=lon0)
                    zoom_gis = 15

                fig_gis.add_trace(go.Scattermapbox(
                    lat=[lat0],
                    lon=[lon0],
                    mode="markers+text",
                    text=[str(pozo_zoom)],
                    textposition="top center",
                    textfont=dict(
                        size=16,
                        color="#D35400",
                        family="Arial Black"
                    ),
                    marker=dict(
                        size=18,
                        symbol="star",
                        color="#FFD700"
                    ),
                    name=f"Pozo: {pozo_zoom}",
                    hovertemplate=
                        "<b>Pozo:</b> %{text}<br>" +
                        "<extra></extra>",
                    showlegend=True
                ))

        fig_gis.update_layout(
            title=(
                "<b>Mapa GIS operativo - Campo completo</b>"
                if ver_todos_campo
                else f"<b>Mapa GIS - {yac_mapa}</b>"
            ),
            dragmode="pan",
            mapbox=dict(
                style="open-street-map",
                center=centro_gis,
                zoom=zoom_gis,
                uirevision=mapa_uirevision
            ),
            height=850,
            uirevision=mapa_uirevision,
            margin=dict(l=0, r=0, t=60, b=0),
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1,
                groupclick="togglegroup"
            )
        )

        dibujar_drene_evaluaciones(fig_gis, gis=True)
        dibujar_medicion_distancias(fig_gis, gis=True)



        salida_mapa_burbujas.plotly_chart(
            fig_gis,
            use_container_width=True,
            key=f"{mapa_plot_key}_gis",
            config={
                "scrollZoom": True,
                "displaylogo": False
            }
        )

        mostrar_tabla_pozos_mapa(mapa)

        return

    # =====================================================
    # MAPA UTM
    # =====================================================
    fig = go.Figure()
    dibujar_trayectorias_pozos(fig, mapa)

    # En los mapas de muestras se muestran todos los pozos del yacimiento con
    # una simbología neutra. Los pozos usados por el kriging se superponen
    # después, coloreados por el valor de la muestra.
    if mostrar_salinidad_kriging or mostrar_api_kriging:
        pozos_base_muestras = mapa.dropna(subset=[x_col, y_col]).drop_duplicates(subset=[COL_POZO])
        fig.add_trace(go.Scatter(
            x=pozos_base_muestras[x_col],
            y=pozos_base_muestras[y_col],
            mode="markers+text" if mostrar_nombres else "markers",
            text=pozos_base_muestras[COL_POZO] if mostrar_nombres else None,
            textposition="top center",
            textfont=dict(size=10, color=color_nombre_pozo, family="Arial"),
            marker=dict(size=5 if es_modulo_mapas else 7, color="#D1D5DB", line=dict(color="#4B5563", width=1)),
            name="Pozos del yacimiento",
            customdata=pozos_base_muestras[[COL_POZO, COL_YAC]],
            hovertemplate=(
                "<b>Pozo:</b> %{customdata[0]}<br>"
                "<b>Yacimiento:</b> %{customdata[1]}<extra></extra>"
            )
        ))

    for idx_capa, (nombre_muestra, unidad_muestra, escala_muestra, resultado_muestra) in enumerate(capas_muestras_kriging):
        xi_m, yi_m, zi_m, datos_m, zmin_m, zmax_m, _ = resultado_muestra
        fig.add_trace(go.Contour(
            x=xi_m,
            y=yi_m,
            z=zi_m,
            zmin=zmin_m,
            zmax=zmax_m,
            colorscale=escala_muestra,
            opacity=0.72,
            contours=(
                dict(coloring="fill", showlines=True, showlabels=True,
                     labelformat=",.0f", labelfont=dict(size=11, color="#111827"))
                if es_modulo_mapas and nombre_muestra == "Salinidad"
                else dict(coloring="heatmap", showlines=False, showlabels=False)
            ),
            line=dict(width=1, color="#475569") if es_modulo_mapas and nombre_muestra == "Salinidad" else dict(width=0),
            colorbar=dict(
                title=f"{nombre_muestra} [{unidad_muestra}]",
                x=1.02 - (idx_capa * 0.10),
                thickness=14
            ),
            name=f"Kriging {nombre_muestra}",
            hovertemplate=(
                f"<b>{nombre_muestra}:</b> %{{z:,.3f}} {unidad_muestra}<extra></extra>"
            )
        ))
        fig.add_trace(go.Scatter(
            x=datos_m[x_col],
            y=datos_m[y_col],
            mode="markers+text" if mostrar_nombres else "markers",
            text=datos_m["POZO"] if mostrar_nombres else None,
            textposition="top center",
            textfont=dict(size=10, color=color_nombre_pozo, family="Arial"),
            marker=dict(
                size=14 if nombre_muestra == "Presión" else 10,
                color=datos_m["VALOR_KRIGING"],
                colorscale=escala_muestra,
                cmin=zmin_m,
                cmax=zmax_m,
                showscale=False,
                line=dict(color="black", width=1.5)
            ),
            name=f"Muestras de {nombre_muestra}",
            customdata=datos_m[["POZO", "TERMINACION", "FECHA_MUESTRA_MAPA", "N_MUESTRAS", "VALOR_KRIGING"]],
            hovertemplate=(
                "<b>Pozo:</b> %{customdata[0]}<br>"
                "<b>Terminación:</b> %{customdata[1]}<br>"
                "<b>Fecha:</b> %{customdata[2]|%d/%m/%Y}<br>"
                "<b>Muestras promediadas:</b> %{customdata[3]:,.0f}<br>"
                f"<b>{nombre_muestra}:</b> %{{customdata[4]:,.3f}} {unidad_muestra}"
                "<extra></extra>"
            )
        ))

    # =====================================================
    # MAPA GRID CON KRIGING
    # =====================================================
    if tipo_mapa == "Mapa Grid":

        # En el mapa de burbujas los estados funcionan como capas. Para el
        # grid también deben limitar los pozos que alimentan la interpolación,
        # de modo que los controles del panel lateral tengan efecto real.
        mapa_grid = mapa.copy()
        if "ESTADO_MAPA" in mapa_grid.columns:
            mapa_grid = mapa_grid[
                mapa_grid["ESTADO_MAPA"].isin(estados_activos_mapa)
            ].copy()

        if variable == "IDPI":
            with salida_mapa_burbujas.expander("Cálculo y parámetros del indicador", expanded=False):
                radio_idpi = st.number_input(
                    "Distancia máxima de referencia del IDPI (m)", min_value=250, max_value=5000,
                    value=1500, step=250, key="idpi_radio"
                )
                st.markdown(
                    "**Modelo de seis variables:** 25% Np del primer año + 25% presión "
                    "+ 15% agua + 10% RGA + 10% Qo inicial + 15% relación Qo6/Qo3."
                )
                st.caption(
                    "Np: aceite acumulado en los primeros 12 meses calendario (mb), sin dividir entre 12. "
                    "Qo inicial: barriles de los primeros tres meses divididos entre sus días calendario. "
                    "Np, presión y Qo reciben percentiles del mismo yacimiento; mayor valor, mayor puntaje."
                )
                st.caption(
                    "Agua: último muestreo válido; sin muestreo, Qw/(Qw+Qo) del último mes con líquido. "
                    "Puntos agua = 100 - % agua. RGA: promedio aritmético de las RGA mensuales (pc/bl) "
                    "en los últimos 12 meses calendario hasta el último mes con aceite de cada pozo. "
                    "Se reutilizan los vectores de Producción por pozo con días calendario. Los registros posteriores de inyección no desplazan la ventana. "
                    "Se excluyen meses sin aceite o sin gas válido; gas cero registrado sí es válido. "
                    "Menor RGA recibe mayor puntaje (percentil inverso). Se muestra el número de meses usados."
                )
                st.caption(
                    "Presión: para todos los pozos se evalúa el modelo del mapa de Presiones en sus coordenadas, "
                    "a la última fecha disponible del yacimiento, en kg/cm² al plano de referencia. "
                    "Se conserva el kriging esférico, la selección de siete años y el promedio de ±30 días. "
                    "Sin soporte espacial suficiente no se asigna presión ni indicador."
                )
                st.caption(
                    "Relación Qo6/Qo3: promedio de los últimos seis meses registrados con aceite, aunque no sean consecutivos, "
                    "dividido entre el promedio calendario de los primeros tres meses. "
                    "Mayor relación recibe mayor percentil dentro del yacimiento. "
                    "Se suman los barriles y se dividen entre los días calendario de esos seis meses. Se requiere Qo inicial positivo. "
                    "La ventana corresponde a la última etapa productora, no necesariamente a la fecha actual. "
                    "Se requieren las seis variables. "
                    "Los meses ausentes en las ventanas iniciales no se sustituyen por meses posteriores. "
                    "Contour muestra bandas y líneas cada 10 puntos sobre interpolación por distancia "
                    "de 3 a 6 ubicaciones dentro del radio y de la envolvente de los datos. "
                    "El indicador es relativo al yacimiento; no es una probabilidad de éxito."
                )
            resumen_idpi = preparar_idpi_mapa(yac_mapa)
            mapa_grid["_CLAVE_IDPI"] = normalizar_clave_texto(mapa_grid[COL_POZO])
            resumen_idpi = resumen_idpi.rename(columns={"TERMINACION": "_CLAVE_IDPI"})
            mapa_grid = mapa_grid.merge(
                resumen_idpi.drop(columns=["YACIMIENTO"]), on="_CLAVE_IDPI",
                how="left", validate="many_to_one"
            ).drop(columns="_CLAVE_IDPI")
            mapa_grid["MOTIVO_IDPI"] = mapa_grid["MOTIVO_IDPI"].fillna(
                "Sin historia productora disponible"
            )
            total_idpi = mapa_grid[COL_POZO].nunique()
            evaluables_idpi = mapa_grid.loc[mapa_grid["IDPI"].notna(), COL_POZO].nunique()
            salida_mapa_burbujas.caption(
                "IDPI · Datos más recientes disponibles · "
                f"Pozos evaluables: {evaluables_idpi} de {total_idpi}. "
                "Gris: información insuficiente. Escala relativa dentro del yacimiento."
            )
            with salida_mapa_burbujas.expander("Valores y motivos por pozo"):
                tabla_idpi = mapa_grid[[COL_POZO, "IDPI", 'NP12_MB', 'PRESION_IDPI', 'AGUA_RECIENTE', 'RGA_12M', 'QO_3M_INICIAL', 'MOTIVO_IDPI', 'FUENTE_AGUA', 'FECHA_AGUA', 'FUENTE_PRESION', 'FECHA_MAPA_PRESION', 'ERROR_KRIGING', 'NOTA_PRESION', 'DISTANCIA_PRESION_M', 'S_NP12', 'S_PRESION', 'S_AGUA', 'S_RGA', 'S_QO3', 'MESES_RGA', 'INICIO_RGA', 'FIN_RGA', 'MESES_REG_12', 'MESES_REG_3', 'DIAS_CAL_3M', 'ULTIMO_REGISTRO', 'QO_6M', 'RELACION_QO', 'S_RELACION', 'INICIO_QO_6M', 'FIN_QO_6M', 'MESES_QO_6M', 'NOTA_RELACION']].rename(columns={'NP12_MB': 'Np acumulada primer año (mb)', 'PRESION_IDPI': 'Presión del mapa (kg/cm²)', 'AGUA_RECIENTE': 'Agua (%)', 'RGA_12M': 'RGA promedio últimos 12 meses (pc/bl)', 'QO_3M_INICIAL': 'Qo inicial 3 meses calendario (bpd)', 'MOTIVO_IDPI': 'Motivo sin indicador', 'FUENTE_AGUA': 'Fuente agua', 'FECHA_AGUA': 'Fecha agua', 'FUENTE_PRESION': 'Fuente presión', 'FECHA_MAPA_PRESION': 'Referencia mapa presión', 'ERROR_KRIGING': 'Desviación kriging (kg/cm²)', 'NOTA_PRESION': 'Observación presión', 'DISTANCIA_PRESION_M': 'Distancia a presión medida (m)', 'S_NP12': 'Puntos Np12 (25%)', 'S_PRESION': 'Puntos presión (25%)', 'S_AGUA': 'Puntos agua (15%)', 'S_RGA': 'Puntos RGA (10%)', 'S_QO3': 'Puntos Qo inicial (10%)', 'MESES_RGA': 'Meses válidos RGA', 'INICIO_RGA': 'Inicio ventana RGA', 'FIN_RGA': 'Fin ventana RGA', 'MESES_REG_12': 'Meses registrados primer año', 'MESES_REG_3': 'Meses registrados primeros 3', 'DIAS_CAL_3M': 'Días calendario primeros 3 meses', 'ULTIMO_REGISTRO': 'Último registro', 'QO_6M': 'Qo últimos 6 meses productores (bpd)', 'RELACION_QO': 'Relación Qo6 / Qo3', 'S_RELACION': 'Puntos relación (15%)', 'INICIO_QO_6M': 'Inicio ventana Qo6', 'FIN_QO_6M': 'Fin ventana Qo6', 'MESES_QO_6M': 'Meses registrados Qo6', 'NOTA_RELACION': 'Observación relación'})
                st.dataframe(tabla_idpi, use_container_width=True, hide_index=True)
            resultado_heatmap = interpolar_idpi(
                mapa_grid, contorno, x_col, y_col, grid_n=180, radio=float(radio_idpi)
            )
            if resultado_heatmap is None:
                salida_mapa_burbujas.info(
                    "No hay cobertura suficiente para interpolar el indicador con este radio. "
                    "Se necesitan al menos tres ubicaciones evaluables no alineadas. "
                    "Revisa los motivos por pozo; los puntos disponibles se muestran en el mapa."
                )
                datos_idpi = mapa_grid.loc[mapa_grid["IDPI"].notna()].copy()
                datos_idpi["VALOR_KRIGING"] = datos_idpi["IDPI"]
                resultado_heatmap = ([], [], np.array([]), datos_idpi, 0, 100, "puntos")
        elif variable == "ULTIMO_WC":
            import mapas_resumen as _resumen_mapas
            if not hasattr(_resumen_mapas, "combinar_agua_grid"):
                _resumen_mapas = importlib.reload(_resumen_mapas)
            mapa_grid = _resumen_mapas.combinar_agua_grid(mapa_grid, load_muestreos_agua())
            elegibles = mapa_grid["ULTIMO_WC"].gt(0) | mapa_grid["FUENTE_WC_GRID"].eq("Laboratorio")
            resultado_heatmap = interpolar_idpi(
                mapa_grid.loc[elegibles], contorno, x_col, y_col, grid_n=180, radio=1500,
                variable="ULTIMO_WC", unidad="%",
            )
            if resultado_heatmap is None:
                salida_mapa_burbujas.info(
                    "No hay soporte suficiente para dibujar contornos de agua con estos filtros."
                )
                return
            salida_mapa_burbujas.caption(
                "Escala fija de 0 a 100 %. Se ponderan de 3 a 6 ubicaciones a menos de 1.5 km. "
                "Las zonas grises quedan fuera del soporte de los datos."
            )
        else:
            resultado_heatmap = crear_heatmap_kriging_burbujas(
                mapa=mapa_grid,
                contorno=contorno,
                x_col=x_col,
                y_col=y_col,
                variable=variable,
                grid_n=180
            )
            if resultado_heatmap is None:
                return

        xi, yi, zi_masked, datos_heat, zmin, zmax, unidad = resultado_heatmap
        if variable == "ULTIMO_WC":
            laboratorio = datos_heat["FUENTE_WC_GRID"].eq("Laboratorio")
            salida_mapa_burbujas.caption(
                f"Datos usados para el Grid \u00b7 Laboratorio: {laboratorio.sum():,} \u00b7 "
                f"Historia mensual: {(~laboratorio).sum():,}."
            )
            datos_heat = datos_heat.assign(
                FECHA_WC_GRID_TXT=datos_heat["FECHA_WC_LAB"].dt.strftime("%d/%m/%Y").fillna("")
            )

        nombre_variable = {
            "NP_BLS": "Aceite acumulado Np",
            "WP_BLS": "Agua acumulada Wp",
            "WINJ_BLS": "Agua inyectada acumulada Winj",
            "GP_PC": "Gas acumulado Gp",
            "ULTIMO_WC": "% Agua",
            "NP_NORM_MB": "Np normalizada",
            "NP_12M_BLS": "Aceite acumulado primeros 12 meses",
            "NP_24M_BLS": "Aceite acumulado primeros 24 meses",
            "NP_60M_BLS": "Aceite acumulado primeros 60 meses",
            "IDPI": "Indicador de desempeño petrolero"
        }.get(variable, variable)

        fig_heat = go.Figure()

        # Contorno y asignación
        try:
            contorno_h = normalizar_columnas(contorno.copy())
            asignacion_h = normalizar_columnas(asignacion.copy())

            if "ORDEN" in contorno_h.columns:
                contorno_h = contorno_h.sort_values("ORDEN")

            if "ORDEN" in asignacion_h.columns:
                asignacion_h = asignacion_h.sort_values("ORDEN")

            contorno_h["X"] = pd.to_numeric(contorno_h["X"], errors="coerce")
            contorno_h["Y"] = pd.to_numeric(contorno_h["Y"], errors="coerce")

            asignacion_h["X"] = pd.to_numeric(asignacion_h["X"], errors="coerce")
            asignacion_h["Y"] = pd.to_numeric(asignacion_h["Y"], errors="coerce")

            contorno_h = contorno_h.dropna(subset=["X", "Y"])
            asignacion_h = asignacion_h.dropna(subset=["X", "Y"])

            contorno_plot = pd.concat(
                [contorno_h, contorno_h.iloc[[0]]],
                ignore_index=True
            )

            asignacion_plot = pd.concat(
                [asignacion_h, asignacion_h.iloc[[0]]],
                ignore_index=True
            )

        except Exception:
            contorno_plot = pd.DataFrame()
            asignacion_plot = pd.DataFrame()

        contorno_wc = variable == "ULTIMO_WC"
        if np.isfinite(np.asarray(zi_masked)).any():
            # Wp y Winj: bandas sobre el rango real de la superficie, sin saturar
            # la escala con percentiles de los valores puntuales de los pozos.
            contornos_agua = None
            if variable in ("WINJ_BLS", "WP_BLS"):
                etiqueta_agua = "Winj" if variable == "WINJ_BLS" else "Wp"
                valores_agua = np.asarray(zi_masked, dtype=float)
                minimo_agua = float(np.nanmin(valores_agua))
                maximo_agua = float(np.nanmax(valores_agua))
                if maximo_agua > minimo_agua:
                    zmin, zmax = minimo_agua, maximo_agua
                    contornos_agua = dict(
                        coloring="fill", showlines=True, showlabels=True,
                        start=zmin, end=zmax, size=(zmax-zmin)/12,
                        labelfont=dict(size=10, color="#333333")
                    )
                else:
                    contornos_agua = dict(coloring="fill", showlines=True, showlabels=True)
                    salida_mapa_burbujas.info(
                        f"La superficie de {etiqueta_agua} es constante; no hay variación espacial que mostrar con contornos."
                    )
                salida_mapa_burbujas.caption(
                    f"{etiqueta_agua} en contornos · rango interpolado: {minimo_agua:,.2f} a "
                    f"{maximo_agua:,.2f} {unidad}. Escala ajustada al yacimiento seleccionado."
                )
            if contorno_wc:
                contornos_agua = dict(
                    coloring="fill", showlines=True, showlabels=True,
                    start=0, end=100, size=10, labelformat=".0f",
                    labelfont=dict(size=11, color="#123266"),
                )
            # Superficie interpolada del mapa grid
            fig_heat.add_trace(
                go.Contour(
                    x=xi,
                    y=yi,
                    z=zi_masked,
                    zmin=zmin,
                    zmax=zmax,
                    colorscale=(
                        [[0, "#FFFFFF"], [.25, "#DCE8FF"], [.5, "#9EBEFF"],
                         [.75, "#537DE8"], [1, "#1742C4"]] if variable == "ULTIMO_WC"
                        else "RdYlGn" if variable == "IDPI" else "Turbo"
                    ),
                    opacity=1 if variable == "ULTIMO_WC" else 0.80,
                    connectgaps=False,
                    autocontour=not (
                        variable == "IDPI" or contorno_wc
                        or (variable in ("WINJ_BLS", "WP_BLS") and maximo_agua > minimo_agua)
                    ),
                    contours=(dict(
                        coloring="fill", showlines=True, showlabels=True,
                        start=0, end=100, size=10,
                        labelfont=dict(size=10, color="#333333")
                    ) if variable == "IDPI" else contornos_agua if contornos_agua is not None else dict(
                        coloring="heatmap", showlines=False, showlabels=False
                    )),
                    line=(dict(width=.8, color="#3760A7") if contorno_wc
                          else dict(width=0.7 if variable in ("IDPI", "WINJ_BLS", "WP_BLS") else 0)),
                    colorbar=dict(
                        title=f"{nombre_variable} {unidad}"
                    ),
                    name=f"Grid {nombre_variable}",
                    hovertemplate=
                        f"<b>{nombre_variable}:</b> " +
                        "%{z:,.2f} " + unidad +
                        "<extra></extra>"
                )
            )
        

        dibujar_trayectorias_pozos(fig_heat, mapa_grid)

        # Contorno encima
        if not contorno_plot.empty:
            fig_heat.add_trace(go.Scatter(
                x=contorno_plot["X"],
                y=contorno_plot["Y"],
                mode="lines",
                name="Campo",
                line=dict(color="black", width=3),
                hoverinfo="skip"
            ))

        if not asignacion_plot.empty:
            fig_heat.add_trace(go.Scatter(
                x=asignacion_plot["X"],
                y=asignacion_plot["Y"],
                mode="lines",
                name="Asignación",
                line=dict(color="red", width=3, dash="dash"),
                hoverinfo="skip"
            ))

        if not lineas_2d_render.empty:
            for nombre_linea in lineas_2d_render["CAPA"].dropna().astype(str).unique():
                linea = lineas_2d_render[
                    lineas_2d_render["CAPA"].astype(str) == nombre_linea
                ].copy()

                fig_heat.add_trace(go.Scattergl(
                    x=linea["X"],
                    y=linea["Y"],
                    mode="lines",
                    line=dict(
                        color=linea["COLOR"].dropna().iloc[0] if linea["COLOR"].notna().any() else "#7C3AED",
                        width=float(linea["WIDTH"].dropna().iloc[0]) if linea["WIDTH"].notna().any() else 3
                    ),
                    name=nombre_linea,
                    hovertemplate=f"<b>{nombre_linea}</b><extra></extra>",
                    showlegend=True
                ))

        if variable == "IDPI":
            sin_idpi = mapa_grid.loc[mapa_grid["IDPI"].isna()]
            if not sin_idpi.empty:
                fig_heat.add_trace(go.Scatter(
                    x=sin_idpi[x_col], y=sin_idpi[y_col], mode="markers",
                    marker=dict(size=7, color="#9CA3AF", line=dict(color="white", width=1)),
                    name="Sin indicador", customdata=sin_idpi[["POZO", "MOTIVO_IDPI"]],
                    hovertemplate="<b>Pozo:</b> %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
                ))
        columnas_hover_idpi = [
            "NP12_MB", "PRESION_IDPI", "AGUA_RECIENTE", "RGA_12M", "QO_3M_INICIAL",
            "FUENTE_AGUA", "FECHA_AGUA", "FECHA_MAPA_PRESION", "MESES_RGA",
            "INICIO_RGA", "FIN_RGA", "QO_6M", "RELACION_QO", "INICIO_QO_6M", "FIN_QO_6M"
        ] if variable == "IDPI" else []
        texto_hover_idpi = (
            "Np acumulada primer año: %{customdata[3]:,.2f} mb<br>"
            "Presión del mapa: %{customdata[4]:,.2f} kg/cm²<br>"
            "Agua: %{customdata[5]:,.1f}%<br>"
            "RGA promedio 12 meses: %{customdata[6]:,.2f} pc/bl<br>"
            "Qo inicial 3 meses: %{customdata[7]:,.2f} bpd<br>"
            "Fuente agua: %{customdata[8]}<br>"
            "Fecha agua: %{customdata[9]|%d/%m/%Y}<br>"
            "Referencia mapa presión: %{customdata[10]|%d/%m/%Y}<br>"
            "Meses válidos RGA: %{customdata[11]}<br>"
            "Ventana RGA: %{customdata[12]|%m/%Y} a %{customdata[13]|%m/%Y}<br>"
            "Qo últimos 6 meses: %{customdata[14]:,.2f} bpd<br>"
            "Relación Qo6 / Qo3: %{customdata[15]:,.3f}<br>"
            "Ventana Qo6: %{customdata[16]|%m/%Y} a %{customdata[17]|%m/%Y}<br>"
        ) if variable == "IDPI" else ""

        columnas_hover_wc = ["FUENTE_WC_GRID", "FECHA_WC_GRID_TXT"] if variable == "ULTIMO_WC" else []
        texto_hover_wc = (
            "<b>Fuente:</b> %{customdata[3]} %{customdata[4]}<br>" if columnas_hover_wc else ""
        )

        # Pozos usados para interpolar, respetando los estados activados en
        # la sección Filtros y conservando sus colores de identificación.
        grupos_grid = []
        if "ESTADO_MAPA" in datos_heat.columns:
            grupos_grid = [
                (estado, color, datos_heat[datos_heat["ESTADO_MAPA"] == estado].copy())
                for estado, color in leyenda_estados.items()
                if estado in estados_activos_mapa
            ]
        else:
            grupos_grid = [("Pozos usados", "white", datos_heat)]

        for estado_grid, color_grid, datos_estado_grid in grupos_grid:
            if datos_estado_grid.empty:
                continue
            fig_heat.add_trace(go.Scatter(
                x=datos_estado_grid[x_col],
                y=datos_estado_grid[y_col],
                mode="markers+text",
                text=datos_estado_grid["POZO"] if mostrar_nombres else None,
                textposition="top center",
                textfont=dict(size=10, color=color_nombre_pozo, family="Arial"),
                marker=dict(
                    size=(4 if variable == "ULTIMO_WC" else 6) if es_modulo_mapas else (5 if variable == "ULTIMO_WC" else 8),
                    color=datos_estado_grid["IDPI"] if variable == "IDPI" else color_grid,
                    colorscale="RdYlGn" if variable == "IDPI" else None,
                    cmin=0 if variable == "IDPI" else None,
                    cmax=100 if variable == "IDPI" else None,
                    line=dict(color="black", width=1.5)
                ),
                name=etiqueta_estado_mapa(estado_grid),
                customdata=datos_estado_grid[["POZO", COL_YAC, "VALOR_KRIGING"] + columnas_hover_idpi + columnas_hover_wc],
                hovertemplate=(
                    "<b>Pozo:</b> %{customdata[0]}<br>"
                    "<b>Yacimiento:</b> %{customdata[1]}<br>"
                    f"<b>{nombre_variable}:</b> %{{customdata[2]:,.2f}} {unidad}<br>"
                    + texto_hover_idpi + texto_hover_wc + "<extra></extra>"
                )
            ))

        # Campañas de localizaciones seleccionadas en el panel lateral. Estas
        # son una capa de referencia y no participan en el cálculo del kriging.
        if not localizaciones_mapa.empty:
            for categoria, color in colores_localizaciones.items():
                tmp_loc_grid = localizaciones_mapa[
                    localizaciones_mapa["CATEGORIA"].astype(str).str.upper() == categoria
                ].copy()

                if tmp_loc_grid.empty:
                    continue

                fig_heat.add_trace(go.Scatter(
                    x=tmp_loc_grid[x_col],
                    y=tmp_loc_grid[y_col],
                    mode="markers+text" if mostrar_nombres else "markers",
                    text=tmp_loc_grid["POZO"] if mostrar_nombres else None,
                    textposition="bottom center",
                    textfont=dict(size=10, color="black", family="Arial"),
                    marker=dict(
                        size=12,
                        symbol="diamond",
                        color=color,
                        line=dict(color="black", width=1)
                    ),
                    name=f"Loc {filtro_localizaciones} {categoria}",
                    customdata=tmp_loc_grid[
                        ["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA", "ANO"]
                    ],
                    hovertemplate=(
                        "<b>Localización:</b> %{customdata[0]}<br>"
                        "<b>Terminación:</b> %{customdata[1]}<br>"
                        "<b>Yacimiento:</b> %{customdata[2]}<br>"
                        "<b>Categoría:</b> %{customdata[3]}<br>"
                        "<b>Año de entrada:</b> %{customdata[4]}<br>"
                        "<extra></extra>"
                    ),
                    legendgroup=f"loc_grid_{categoria}",
                    showlegend=True
                ))

        fig_heat.update_layout(
            title=f"<b>Mapa Grid - {nombre_variable} - {yac_mapa}</b>",
            template="plotly_white",
            height=950,
            uirevision=mapa_uirevision,
            margin=dict(l=20, r=20, t=70, b=20),
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1
            )
        )

        if variable == "ULTIMO_WC":
            fig_heat.update_layout(plot_bgcolor="#EEF1F5")

        fig_heat.update_xaxes(
            title_text="UTM X",
            showgrid=True,
            gridcolor="#EAECEE",
            showline=True,
            linewidth=1,
            linecolor="black",
            uirevision=mapa_uirevision
        )

        fig_heat.update_yaxes(
            title_text="UTM Y",
            scaleanchor="x",
            scaleratio=1,
            showgrid=True,
            gridcolor="#EAECEE",
            showline=True,
            linewidth=1,
            linecolor="black",
            uirevision=mapa_uirevision
        )

        if aplicar_zoom_pozo:
            row_zoom = pd.DataFrame()
            if "POZO" in datos_heat.columns:
                row_zoom = datos_heat[
                    datos_heat["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
                ]
            if row_zoom.empty and not localizaciones_mapa.empty and "POZO" in localizaciones_mapa.columns:
                row_zoom = localizaciones_mapa[
                    localizaciones_mapa["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
                ]

            if not row_zoom.empty:
                x0 = row_zoom[x_col].iloc[0]
                y0 = row_zoom[y_col].iloc[0]

                radio_zoom = 1000

                fig_heat.update_xaxes(range=[x0 - radio_zoom, x0 + radio_zoom])
                fig_heat.update_yaxes(range=[y0 - radio_zoom, y0 + radio_zoom])

        fig_heat.update_layout(dragmode="pan")

        dibujar_drene_evaluaciones(fig_heat)
        dibujar_medicion_distancias(fig_heat)



        salida_mapa_burbujas.plotly_chart(
            fig_heat,
            use_container_width=True,
            key=None if es_modulo_mapas else f"{mapa_plot_key}_heat",
            config={
                "scrollZoom": True,
                "displaylogo": False,
                "modeBarButtonsToRemove": ["lasso2d", "select2d"]
            }
        )

        mostrar_tabla_pozos_mapa(mapa)

        return

    try:
        contorno = contorno.copy()
        asignacion = asignacion.copy()

        contorno = normalizar_columnas(contorno)
        asignacion = normalizar_columnas(asignacion)

        if "ORDEN" in contorno.columns:
            contorno = contorno.sort_values("ORDEN")

        if "ORDEN" in asignacion.columns:
            asignacion = asignacion.sort_values("ORDEN")

        contorno["X"] = pd.to_numeric(contorno["X"], errors="coerce")
        contorno["Y"] = pd.to_numeric(contorno["Y"], errors="coerce")

        asignacion["X"] = pd.to_numeric(asignacion["X"], errors="coerce")
        asignacion["Y"] = pd.to_numeric(asignacion["Y"], errors="coerce")

        contorno = contorno.dropna(subset=["X", "Y"])
        asignacion = asignacion.dropna(subset=["X", "Y"])

        contorno_plot = pd.concat(
            [contorno, contorno.iloc[[0]]],
            ignore_index=True
        )

        asignacion_plot = pd.concat(
            [asignacion, asignacion.iloc[[0]]],
            ignore_index=True
        )

        fig.add_trace(go.Scatter(
            x=contorno_plot["X"],
            y=contorno_plot["Y"],
            mode="lines",
            name="Campo",
            line=dict(color="black", width=3),
            hoverinfo="skip"
        ))

        fig.add_trace(go.Scatter(
            x=asignacion_plot["X"],
            y=asignacion_plot["Y"],
            mode="lines",
            name="Asignación",
            line=dict(color="red", width=3, dash="dash"),
            hoverinfo="skip"
        ))

    except Exception as e:
        st.warning(f"No se pudo graficar contorno/asignación: {e}")


    if not lineas_2d_render.empty:
        for nombre_linea in lineas_2d_render["CAPA"].dropna().astype(str).unique():
            linea = lineas_2d_render[
                lineas_2d_render["CAPA"].astype(str) == nombre_linea
            ].copy()

            fig.add_trace(go.Scattergl(
                x=linea["X"],
                y=linea["Y"],
                mode="lines",
                line=dict(
                    color=linea["COLOR"].dropna().iloc[0] if linea["COLOR"].notna().any() else "#7C3AED",
                    width=float(linea["WIDTH"].dropna().iloc[0]) if linea["WIDTH"].notna().any() else 3
                ),
                name=nombre_linea,
                hovertemplate=f"<b>{nombre_linea}</b><extra></extra>",
                showlegend=True
            ))

    if not ver_todos_campo and (not animar_tiempo or modulo_animado) and mostrar_radio_drene:

        theta = np.linspace(0, 2 * np.pi, 90)
        radios_x = []
        radios_y = []
        radios_customdata = []

        for _, row in mapa.iterrows():

            radio = row.get("RADIO DRENE")

            if (
                pd.notna(radio) and radio > 0 and
                pd.notna(row.get(x_col)) and
                pd.notna(row.get(y_col))
            ):
                x0 = row[x_col]
                y0 = row[y_col]

                radios_x.extend((x0 + radio * np.cos(theta)).tolist() + [None])
                radios_y.extend((y0 + radio * np.sin(theta)).tolist() + [None])
                radios_customdata.extend(
                    [[row.get("POZO", ""), radio]] * len(theta) + [[None, None]]
                )

        if radios_x:
            fig.add_trace(go.Scatter(
                x=radios_x,
                y=radios_y,
                mode="lines",
                line=dict(width=2, color="black", dash="dash"),
                name="Radio de drene (m)",
                legendgroup="radios",
                showlegend=False,
                customdata=radios_customdata,
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Radio de drene:</b> %{customdata[1]:,.0f} m<br>" +
                    "<extra></extra>"
            ))

    if animar_tiempo and modulo_animado:
        if mostrar_radio_drene:
            salida_mapa_burbujas.caption("Radios de drene precalculados: referencia fija durante la animación.")
        dibujar_drene_evaluaciones(fig)

    if animar_tiempo and not ver_todos_campo:
        cols_anim_utm = [
            col for col in [COL_POZO, "POZO", COL_YAC, x_col, y_col]
            if col in mapa.columns
        ]
        anim_utm, fechas_anim = preparar_animacion_burbujas(
            mapa[cols_anim_utm].copy(),
            yac_mapa,
            x_col,
            y_col,
            usar_gis=False,
            ver_todos=ver_todos_campo,
            meses_visibles=meses_visibles
        )

        if anim_utm.empty or not fechas_anim:
            st.warning("No hay historia de aceite o inyección para animar con los filtros actuales.")
        else:
            fecha_ini_anim = fechas_anim[0]
            datos_ini = anim_utm[anim_utm[COL_FECHA] == fecha_ini_anim].copy()
            datos_np_ini = datos_ini[datos_ini["NP_BLS_ANIM"] > 0].copy()
            datos_iny_ini = datos_ini[datos_ini["WINJ_BLS_ANIM"] > 0].copy()

            idx_np_anim = len(fig.data)
            idx_iny_anim = idx_np_anim + 1

            fig.add_trace(go.Scatter(
                x=datos_np_ini[x_col],
                y=datos_np_ini[y_col],
                mode="markers+text" if (mostrar_nombres or mostrar_etiquetas_burbujas) else "markers",
                text=(datos_np_ini["ETIQUETA_NP_ANIM"] if mostrar_etiquetas_burbujas else datos_np_ini["POZO"] if mostrar_nombres else None),
                textposition="top center",
                marker=dict(
                    size=datos_np_ini["SIZE_NP_ANIM"],
                    sizemode="diameter",
                    color=datos_np_ini["COLOR_NP_ANIM"],
                    opacity=1,
                    line=dict(color=datos_np_ini["BORDE_NP_ANIM"], width=datos_np_ini["ANCHO_BORDE_NP_ANIM"])
                ),
                name="Np acumulado",
                customdata=datos_np_ini[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "NP_MES"]],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Fecha:</b> %{customdata[4]}<br>" +
                    "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                    "<b>Winj:</b> %{customdata[3]:,.0f} bls<br>" +
                    "<extra></extra>"
            ))

            fig.add_trace(go.Scatter(
                x=datos_iny_ini[x_col],
                y=datos_iny_ini[y_col],
                mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                text=datos_iny_ini["ETIQUETA_INY_ANIM"] if mostrar_etiquetas_burbujas else None,
                textposition="bottom center",
                marker=dict(
                    size=datos_iny_ini["SIZE_INY_ANIM"],
                    sizemode="diameter",
                    color=datos_iny_ini["COLOR_INY_ANIM"],
                    opacity=0.70,
                    line=dict(
                        color=datos_iny_ini["BORDE_INY_ANIM"],
                        width=datos_iny_ini["ANCHO_BORDE_INY_ANIM"]
                    )
                ),
                name="Winj acumulado",
                customdata=datos_iny_ini[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "WINJ_MES"]],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Fecha:</b> %{customdata[4]}<br>" +
                    "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                    "<b>Winj:</b> %{customdata[3]:,.0f} bls<br>" +
                    "<b>Inyeccion del mes:</b> %{customdata[5]:,.0f} bls<br>" +
                    "<extra></extra>"
            ))

            # Plotly valida los cuadros al asignarlos a la figura.
            frames_utm = []
            steps_utm = []
            for indice_anim, (fecha_anim, datos_frame) in enumerate(anim_utm.groupby(COL_FECHA, sort=True)):
                datos_np = datos_frame[datos_frame["NP_BLS_ANIM"] > 0].copy()
                datos_iny = datos_frame[datos_frame["WINJ_BLS_ANIM"] > 0].copy()
                nombre_frame = pd.to_datetime(fecha_anim).strftime("%d/%m/%Y")

                frames_utm.append(dict(
                    name=nombre_frame,
                    layout=dict(annotations=totales_animacion(datos_frame), sliders=[dict(active=indice_anim)]),
                    traces=[idx_np_anim, idx_iny_anim],
                    data=[
                        dict(
                            x=datos_np[x_col],
                            y=datos_np[y_col],
                            mode="markers+text" if (mostrar_nombres or mostrar_etiquetas_burbujas) else "markers",
                            text=(datos_np["ETIQUETA_NP_ANIM"] if mostrar_etiquetas_burbujas else datos_np["POZO"] if mostrar_nombres else None),
                            textposition="top center",
                            marker=dict(
                                size=datos_np["SIZE_NP_ANIM"],
                                sizemode="diameter",
                                color=datos_np["COLOR_NP_ANIM"],
                                opacity=1,
                                line=dict(color=datos_np["BORDE_NP_ANIM"], width=datos_np["ANCHO_BORDE_NP_ANIM"])
                            ),
                            customdata=datos_np[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "NP_MES"]].to_numpy().tolist()
                        ),
                        dict(
                            x=datos_iny[x_col],
                            y=datos_iny[y_col],
                            mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                            text=datos_iny["ETIQUETA_INY_ANIM"] if mostrar_etiquetas_burbujas else None,
                            textposition="bottom center",
                            marker=dict(
                                size=datos_iny["SIZE_INY_ANIM"],
                                sizemode="diameter",
                                color=datos_iny["COLOR_INY_ANIM"],
                                opacity=0.70,
                                line=dict(
                                    color=datos_iny["BORDE_INY_ANIM"],
                                    width=datos_iny["ANCHO_BORDE_INY_ANIM"]
                                )
                            ),
                            customdata=datos_iny[["POZO", COL_YAC, "NP_BLS_ANIM", "WINJ_BLS_ANIM", "FECHA_TXT", "WINJ_MES"]].to_numpy().tolist()
                        )
                    ]
                ))
                steps_utm.append(dict(
                    label=nombre_frame,
                    value=nombre_frame,
                    method="animate",
                    args=[[nombre_frame], {
                        "frame": {"duration": 0, "redraw": False},
                        "transition": {"duration": 0},
                        "mode": "immediate"
                    }]
                ))

            if not seleccion_animada:
                fig.frames = frames_utm

            if mostrar_inyectores_operando and not inyectores_operando_mapa.empty:
                fig.add_trace(go.Scatter(
                    x=inyectores_operando_mapa[x_col],
                    y=inyectores_operando_mapa[y_col],
                    mode="markers",
                    marker=dict(
                        size=26,
                        symbol="circle-open",
                        color="#800080",
                        line=dict(color="#800080", width=4)
                    ),
                    name="Inyectores operando",
                    customdata=inyectores_operando_mapa[["POZO", COL_YAC, "Operando", "VI_BLS"]],
                    hovertemplate=
                        "<b>Inyector operando:</b> %{customdata[0]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                        "<b>Operando:</b> %{customdata[2]}<br>" +
                        "<b>Vi:</b> %{customdata[3]:,.0f} bls<br>" +
                        "<extra></extra>",
                    legendgroup="inyectores_operando",
                    showlegend=True
                ))

            fig.update_layout(
                title=f"<b>Animación acumulada Np / Winj - {yac_mapa}</b>",
                template="plotly_white",
                height=950,
                uirevision=mapa_uirevision,
                margin=dict(l=20, r=35, t=170, b=95),
                showlegend=True,
                hovermode="closest",
                plot_bgcolor="#F8F8FF",
                paper_bgcolor="white",
                font=dict(family="Arial", size=13, color="#111827"),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(size=12, family="Arial", color="#111827"),
                    bgcolor="rgba(255,255,255,0.8)",
                    bordercolor="#D1D5DB",
                    borderwidth=1
                ),
                updatemenus=controles_animacion_burbujas(),
                annotations=totales_animacion(datos_ini),
                sliders=[
                    dict(
                        active=0,
                        x=0.01,
                        y=-0.03,
                        len=0.95,
                        currentvalue=dict(prefix="Fecha: "),
                        steps=steps_utm
                    )
                ]
            )

            fig.update_layout(
                xaxis=dict(
                    domain=[0.0, 1.0],
                    title_text="UTM X",
                    showgrid=True,
                    gridcolor="#EAECEE",
                    showline=True,
                    linewidth=1,
                    linecolor="black",
                    uirevision=mapa_uirevision
                ),
                yaxis=dict(
                    domain=[0.0, 1.0],
                    title_text="UTM Y",
                    scaleanchor="x",
                    scaleratio=1,
                    showgrid=True,
                    gridcolor="#EAECEE",
                    showline=True,
                    linewidth=1,
                    linecolor="black",
                    uirevision=mapa_uirevision
                )
            )

            if aplicar_zoom_pozo and "POZO" in mapa.columns:
                row_zoom = mapa[mapa["POZO"].astype(str) == str(pozo_zoom)]
                if not row_zoom.empty:
                    x0 = row_zoom[x_col].iloc[0]
                    y0 = row_zoom[y_col].iloc[0]
                    radio_zoom = 1000
                    fig.update_layout(
                        xaxis=dict(range=[x0 - radio_zoom, x0 + radio_zoom]),
                        yaxis=dict(range=[y0 - radio_zoom, y0 + radio_zoom])
                    )

            if seleccion_animada:
                import modo_animado as _modo_animado
                # Streamlit puede conservar en memoria la version anterior del modulo.
                if getattr(_modo_animado, "VERSION_GRAFICOS", 0) != 18:
                    importlib.invalidate_caches()
                    _modo_animado = importlib.reload(_modo_animado)
                crear_graficos = _modo_animado.crear_graficos
                crear_html_sincronizado = _modo_animado.crear_html_sincronizado
                pozos = sorted(mapa[COL_POZO].astype(str).unique())
                historiales = {p: preparar_datos_graficas_animadas(p) for p in pozos}
                graficos = crear_graficos(historiales, fechas_anim)
                opciones_graficos = {g.layout.title.text.removeprefix("<b>").removesuffix("</b>"): g for g in graficos}
                clave_graficos = "graficos_visibles_animacion"
                if clave_graficos in st.session_state:
                    anteriores = st.session_state[clave_graficos]
                    anteriores = ["Producción de aceite por pozo" if nombre == "Gasto de aceite y presiones" else nombre
                                  for nombre in anteriores]
                    st.session_state[clave_graficos] = [nombre for nombre in anteriores if nombre in opciones_graficos]
                elegidos = salida_mapa_burbujas.multiselect(
                    "Gráficos para acompañar la animación (máximo 3)",
                    options=list(opciones_graficos),
                    default=None if clave_graficos in st.session_state else [list(opciones_graficos)[0], list(opciones_graficos)[4], list(opciones_graficos)[8]],
                    max_selections=3,
                    key="graficos_visibles_animacion",
                    help="Elige hasta tres gráficos. Todos comparten la fecha y los controles del mapa."
                )
                if not elegidos:
                    salida_mapa_burbujas.info("Selecciona de uno a tres gráficos para continuar.")
                    return
                graficos = [opciones_graficos[nombre] for nombre in elegidos]
                colores_terminacion = _modo_animado.colores_por_pozo(historiales)
                colores_mapa = {
                    str(fila["POZO"]): colores_terminacion[str(fila[COL_POZO])]
                    for _, fila in mapa.iterrows()
                    if str(fila[COL_POZO]) in colores_terminacion
                }
                presion_animada = None
                if mostrar_presion_animada:
                    from presion_animada import preparar_presion_animada
                    try:
                        with salida_mapa_burbujas, st.spinner("Preparando mapas mensuales de presión..."):
                            presion_animada = preparar_presion_animada(
                                load_presiones(), df_coord, contorno, yac_mapa, tuple(fechas_anim), resolucion=120
                            )
                    except (ValueError, KeyError) as error_presion:
                        salida_mapa_burbujas.warning(f"No se pudo preparar la presión animada: {error_presion}")
                html = crear_html_sincronizado(
                    fig, graficos, fechas_anim, duracion_anim_ms, colores_mapa=colores_mapa,
                    frames_mapa=frames_utm, presion_animada=presion_animada,
                    tipo_presion=tipo_presion_animada
                )
                with salida_mapa_burbujas:
                    components.html(html, height=1000 if len(graficos) == 3 else 1100, scrolling=True)
                mostrar_tabla_pozos_mapa(mapa)
                return

            col_mapa_anim, col_graficas_anim = salida_mapa_burbujas.columns([2.2, 1], gap="small")

            with col_mapa_anim:
                fig.update_layout(dragmode="pan")
                st.plotly_chart(
                    fig,
                    use_container_width=True,
                    key=f"{mapa_plot_key}_anim_utm",
                    config={
                        "scrollZoom": True,
                        "displaylogo": False,
                        "modeBarButtonsToRemove": ["lasso2d", "select2d"]
                    }
                )

            with col_graficas_anim:
                graficas_pozo_animadas_fragment(
                    pozos_disponibles_graficas_animadas(mapa)
                )

            mostrar_tabla_pozos_mapa(mapa)

            return

    if (
        not ver_todos_campo
        and not ver_campanas_global
        and not (mostrar_salinidad_kriging or mostrar_api_kriging)
    ):

        mapa_burb = mapa[mapa[variable] >= 0].copy() if mostrar_rangos_np_60m else mapa[mapa[variable] > 0].copy()
        colores_np_60m = np.where(
            mapa_burb[variable] / 1000 > 100, "#00A65A",
            np.where(mapa_burb[variable] / 1000 >= 50, "#FF9800", "#E53935")
        ) if mostrar_rangos_np_60m else color_burbuja
        colores_borde = colores_operando(mapa_burb, colores_np_60m)
        if destacar_operando and variable == "WINJ_BLS":
            inyectores_pendientes = quitar_inyectores_con_burbuja(inyectores_pendientes, mapa_burb)

        if not mapa_burb.empty:

            fig.add_trace(go.Scatter(
                x=mapa_burb[x_col],
                y=mapa_burb[y_col],
                mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                text=mapa_burb["ETIQUETA_MAPA"] if mostrar_etiquetas_burbujas else None,
                textposition="top center",
                textfont=dict(
                    size=15,
                    color=color_burbuja,
                    family="Arial Black"
                ),
                marker=dict(
                    size=mapa_burb["SIZE"],
                    sizemode="diameter",
                    color=(np.where(colores_borde == morado_operando, relleno_iny_operando, colores_borde)
                           if destacar_operando and variable == "WINJ_BLS" and terminaciones_iny
                           else colores_np_60m if mostrar_rangos_np_60m else colores_borde),
                    opacity=opacidad_burbujas(colores_borde, 0.65 if mostrar_rangos_np_60m else 0.35),
                    line=dict(
                        color=colores_borde,
                        width=1.5
                    )
                ),
                customdata=mapa_burb[
                    ["POZO", COL_YAC, "NP_BLS", "WP_BLS", "WINJ_BLS", "GP_PC", "RADIO DRENE", "MESES_OPERANDO", "NP_NORM_MB"] + (["NP_60M_BLS"] if es_modulo_mapas and variable == "NP_60M_BLS" else [])
                ],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Np:</b> %{customdata[2]:,.0f} bls<br>" +
                    "<b>Wp:</b> %{customdata[3]:,.0f} bls<br>" +
                    "<b>Winj:</b> %{customdata[4]:,.0f} bls<br>" +
                    "<b>Gp:</b> %{customdata[5]:,.0f} pc<br>" +
                    "<b>Radio drene:</b> %{customdata[6]:,.0f} m<br>" +
                    "<b>Meses operando:</b> %{customdata[7]:,.0f}<br>" +
                    "<b>Np normalizada:</b> %{customdata[8]:,.2f} mb/mes<br>" +
                    ("<b>Aceite primeros 60 meses:</b> %{customdata[9]:,.1f} bls<br>" if es_modulo_mapas and variable == "NP_60M_BLS" else "") +
                    "<extra></extra>",
                name="Producción acumulada",
                legendgroup="burbujas",
                showlegend=True
            ))

        if mostrar_rangos_np_60m:
            for etiqueta, color in [("60 meses: >100 mb", "#00A65A"), ("60 meses: 50 a 100 mb", "#FF9800"), ("60 meses: <50 mb", "#E53935")]:
                fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers",
                    marker=dict(size=12, color=color), name=etiqueta, hoverinfo="skip"))

    if (
        (not ver_todos_campo)
        and (not ver_campanas_global)
        and not (mostrar_salinidad_kriging or mostrar_api_kriging)
        and variable == "NP_BLS"
        and "WINJ_BLS" in mapa.columns
    ):

        mapa_iny = mapa[mapa["WINJ_BLS"].fillna(0) > 0].copy()

        if not mapa_iny.empty:

            max_iny = mapa_iny["WINJ_BLS"].max()

            if max_iny > 0:

                mapa_iny["SIZE_INY"] = 18 + (mapa_iny["WINJ_BLS"] / max_iny) * 50
                relleno_iny, borde_iny = "rgba(0, 120, 255, 0.20)", "blue"
                if terminaciones_iny:
                    activos = normalizar_clave_texto(mapa_iny[COL_POZO]).isin(terminaciones_iny)
                    relleno_iny = np.where(activos, relleno_iny_operando, relleno_iny)
                    borde_iny = np.where(activos, morado_operando, borde_iny)
                    inyectores_pendientes = quitar_inyectores_con_burbuja(inyectores_pendientes, mapa_iny)

                fig.add_trace(go.Scatter(
                    x=mapa_iny[x_col],
                    y=mapa_iny[y_col],
                    mode="markers+text" if mostrar_etiquetas_burbujas else "markers",
                    text=(
                        mapa_iny["WINJ_BLS"].map(lambda x: f"{x/1000:,.1f}")
                        if mostrar_etiquetas_burbujas
                        else None
                    ),
                    textposition="bottom center",
                    textfont=dict(
                        size=15,
                        color="blue",
                        family="Arial Black"
                    ),
                    marker=dict(
                        size=mapa_iny["SIZE_INY"],
                        sizemode="diameter",
                        color=relleno_iny,
                        line=dict(
                            color=borde_iny,
                            width=1
                        )
                    ),
                    customdata=mapa_iny[
                        ["POZO", COL_YAC, "WINJ_BLS", "NP_BLS", "WP_BLS", "GP_PC"]
                    ],
                    hovertemplate=
                        "<b>Pozo:</b> %{customdata[0]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                        "<b>Winj:</b> %{customdata[2]:,.0f} bls<br>" +
                        "<b>Np:</b> %{customdata[3]:,.0f} bls<br>" +
                        "<b>Wp:</b> %{customdata[4]:,.0f} bls<br>" +
                        "<b>Gp:</b> %{customdata[5]:,.0f} pc<br>" +
                        "<extra></extra>",
                    name="Agua inyectada acumulada",
                    legendgroup="iny",
                    showlegend=True
                ))

    if (
        mostrar_inyectores_operando
        and ver_campanas_global
        and not ver_rma_global
        and not inyectores_operando_mapa.empty
    ):
        max_vi_campana = pd.to_numeric(
            inyectores_operando_mapa["VI_BLS"], errors="coerce"
        ).fillna(0).max()
        valores_vi_campana = pd.to_numeric(
            inyectores_operando_mapa["VI_BLS"], errors="coerce"
        ).fillna(0)
        size_vi_campana = np.where(
            valores_vi_campana > 0,
            12 + (valores_vi_campana / max_vi_campana) * 45 if max_vi_campana > 0 else 12,
            10
        )
        fig.add_trace(go.Scatter(
            x=inyectores_operando_mapa[x_col],
            y=inyectores_operando_mapa[y_col],
            mode="markers",
            marker=dict(
                size=size_vi_campana,
                sizemode="diameter",
                color="#00ACC1",
                opacity=0.35,
                line=dict(color="#1E88E5", width=1.5)
            ),
            name="Volumen inyectado",
            customdata=inyectores_operando_mapa[["POZO", "TERMINACION", COL_YAC, "Vi", "VI_BLS"]],
            hovertemplate=(
                "<b>Inyector:</b> %{customdata[0]}<br>"
                "<b>Terminación:</b> %{customdata[1]}<br>"
                "<b>Yacimiento:</b> %{customdata[2]}<br>"
                "<b>Vi:</b> %{customdata[3]:,.0f} m³<br>"
                "<b>Vi:</b> %{customdata[4]:,.0f} bls<extra></extra>"
            ),
            legendgroup="inyectores_operando",
            showlegend=True
        ))

    if (destacar_operando or mostrar_inyectores_operando) and not inyectores_pendientes.empty:
        fig.add_trace(go.Scatter(
            x=inyectores_pendientes[x_col],
            y=inyectores_pendientes[y_col],
            mode="markers",
            marker=dict(
                size=tamanos_inyectores_operando(inyectores_pendientes) if destacar_operando else (10 if ver_campanas_global and not ver_rma_global else 26),
                symbol="circle" if destacar_operando else ("diamond" if ver_campanas_global and not ver_rma_global else "circle-open"),
                color=relleno_iny_operando if destacar_operando else "#800080",
                line=dict(
                    color=morado_operando if destacar_operando else ("#0B1F33" if ver_campanas_global and not ver_rma_global else "#800080"),
                    width=1.5 if destacar_operando or (ver_campanas_global and not ver_rma_global) else 4
                )
            ),
            name="Inyectores operando",
            customdata=inyectores_pendientes[["POZO", COL_YAC, "Operando", "VI_BLS"]],
            hovertemplate=
                "<b>Inyector operando:</b> %{customdata[0]}<br>" +
                "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                "<b>Operando:</b> %{customdata[2]}<br>" +
                "<b>Vi:</b> %{customdata[3]:,.0f} bls<br>" +
                "<extra></extra>",
            legendgroup="inyectores_operando",
            showlegend=True
        ))

    # =====================================================
    # PUNTOS POR ESTADO / SAP
    # =====================================================
    if ver_campanas_global:
        for grupo_historico, color in colores_agrupacion_historica.items():
            if ver_rma_global or mostrar_todas_campanas_por_yacimiento:
                mascara_grupo = mapa[columna_color_historica].astype(str).str.upper().str.strip() == str(grupo_historico)
            else:
                mascara_grupo = pd.to_numeric(mapa[columna_color_historica], errors="coerce") == grupo_historico
            tmp = mapa[mascara_grupo].copy()
            if tmp.empty:
                continue
            fig.add_trace(go.Scatter(
                x=tmp[x_col], y=tmp[y_col], mode="markers",
                name=str(grupo_historico),
                marker=dict(size=10, color=color, line=dict(color="white", width=0.8)),
                customdata=tmp[["POZO", COL_YAC] + (["QOI_RMA_MAPA"] if ver_rma_global else ([COL_YAC] if mostrar_todas_campanas_por_yacimiento else ["CAMPANA_ANIO"]))],
                hovertemplate=("<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Qoi RMA:</b> %{customdata[2]:,.2f} bpd<extra></extra>" if ver_rma_global else ("<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<extra></extra>" if mostrar_todas_campanas_por_yacimiento else "<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Año:</b> %{customdata[2]}<extra></extra>")),
                legendgroup=f"historico_{grupo_historico}", showlegend=True
            ))
            if mostrar_nombres:
                fig.add_trace(go.Scatter(
                    x=tmp[x_col], y=tmp[y_col], mode="text", text=tmp["POZO"],
                    textposition=tmp["POSICION_NOMBRE"],
                    textfont=dict(color="#000000" if not ver_rma_global else color, size=12),
                    legendgroup=f"historico_{grupo_historico}", showlegend=False, hoverinfo="skip"
                ))

        if mostrar_qoi_campana and not ver_rma_global:
            qoi_mapa = mapa[mapa["SIZE_QOI_CAMPANA"] > 0].copy()
            if not qoi_mapa.empty:
                fig.add_trace(go.Scatter(
                    x=qoi_mapa[x_col], y=qoi_mapa[y_col], mode="markers",
                    name="Qoi campaña",
                    marker=dict(
                        size=qoi_mapa["SIZE_QOI_CAMPANA"], sizemode="diameter",
                        color=qoi_mapa["QOI_CAMPANA"],
                        colorscale=escala_qoi_rangos,
                        cmin=0,
                        cmax=1000,
                        opacity=0.62,
                        showscale=True,
                        colorbar=dict(
                            title=dict(text="Qoi [bpd]"), thickness=14,
                            tickvals=[25, 75, 130, 580],
                            ticktext=["0-50", ">50-100", ">100-160", ">160"]
                        ),
                        line=dict(color="#1F2937", width=2.5)
                    ),
                    customdata=qoi_mapa[["POZO", COL_YAC, "CAMPANA_ANIO", "QOI_CAMPANA"]],
                    hovertemplate="<b>Pozo:</b> %{customdata[0]}<br><b>Yacimiento:</b> %{customdata[1]}<br><b>Año:</b> %{customdata[2]}<br><b>Qoi:</b> %{customdata[3]:,.2f} bpd<extra></extra>",
                    legendgroup="qoi_campana", showlegend=True
                ))

        acumuladas_campana = [
            (mostrar_np_total_campana, "NP_BLS", "SIZE_NP_TOTAL_CAMPANA", "Np total", escala_parula, "#2450A4"),
            (mostrar_np_12m_campana, "NP_12M_BLS", "SIZE_NP_12M_CAMPANA", "Np a 1 año", "Oranges", "#9A3412"),
            (
                mostrar_np_60m_campana, "NP_60M_BLS", "SIZE_NP_60M_CAMPANA", "Np a 5 años",
                escala_np_5_ktia if usar_rangos_np_5_ktia else escala_np_5_rangos, "#1E3A8A"
            ),
        ]
        for mostrar_np, col_np, col_size, etiqueta_np, escala_np, borde_np in acumuladas_campana:
            if not mostrar_np or ver_rma_global:
                continue
            np_mapa = mapa[mapa[col_size] > 0].copy()
            if col_np == "NP_BLS":
                np_mapa = np_mapa[
                    pd.to_numeric(np_mapa["CAMPANA_ANIO"], errors="coerce")
                    .isin(anios_np_total_sel)
                ].copy()
            if np_mapa.empty:
                continue
            fig.add_trace(go.Scatter(
                x=np_mapa[x_col], y=np_mapa[y_col], mode="markers",
                name=etiqueta_np,
                marker=dict(
                    size=np_mapa[col_size], sizemode="diameter",
                    color=np_mapa[col_np] / 1000.0, colorscale=escala_np,
                    cmin=0 if col_np in ["NP_BLS", "NP_60M_BLS"] else None,
                    cmax=(
                        mapa["NP_BLS"].max() / 1000.0
                        if col_np == "NP_BLS"
                        else (300 if col_np == "NP_60M_BLS" else None)
                    ),
                    opacity=0.4 if col_np == "NP_BLS" else 0.62,
                    showscale=True,
                    colorbar=dict(
                        title=dict(text=f"{etiqueta_np} [mb]"), thickness=14,
                        tickvals=[15, 65, 150, 250] if col_np == "NP_60M_BLS" else None,
                        ticktext=["0-30", ">30-100", ">100-200", ">200"] if col_np == "NP_60M_BLS" else None
                    ),
                    line=dict(color=borde_np, width=2.5)
                ),
                customdata=np_mapa[["POZO", COL_YAC, "CAMPANA_ANIO", col_np]],
                hovertemplate=(
                    "<b>Pozo:</b> %{customdata[0]}<br>"
                    "<b>Yacimiento:</b> %{customdata[1]}<br>"
                    "<b>Año:</b> %{customdata[2]}<br>"
                    f"<b>{etiqueta_np}:</b> %{{customdata[3]:,.0f}} bls<extra></extra>"
                ),
                legendgroup=f"{col_np}_campana", showlegend=True
            ))
    elif ver_todos_campo and variable == "SAP":

        mapa["SAP_MAPA"] = (
            mapa["SAP"]
            .astype(str)
            .str.strip()
            .str.upper()
            .replace({
                "": "SIN SAP",
                "NAN": "SIN SAP",
                "NONE": "SIN SAP"
            })
        )

        for sap, color in leyenda_sap.items():

            tmp = mapa[mapa["SAP_MAPA"] == sap].copy()

            if tmp.empty:
                continue

            fig.add_trace(go.Scatter(
                x=tmp[x_col],
                y=tmp[y_col],
                mode="markers",
                name=sap,
                marker=dict(
                    size=6 if es_modulo_mapas else 8,
                    color=color,
                    line=dict(color="black", width=1)
                ),
                customdata=tmp[["POZO", "YACIMIENTO", "ESTADO", "SAP"]],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Estado:</b> %{customdata[2]}<br>" +
                    "<b>SAP:</b> %{customdata[3]}<br>" +
                    "<extra></extra>",
                legendgroup=sap,
                showlegend=True
            ))

            if mostrar_nombres:

                traza_nombres = go.Scattergl if es_modulo_mapas else go.Scatter
                fig.add_trace(traza_nombres(
                    x=tmp[x_col],
                    y=tmp[y_col],
                    mode="text",
                    text=tmp["POZO"],
                    textposition=tmp["POSICION_NOMBRE"],
                    textfont=dict(
                        color=color_nombre_pozo,
                        size=10,
                        family="Arial"
                    ),
                    name=f"Nombres {sap}",
                    legendgroup=sap,
                    showlegend=False,
                    hoverinfo="skip"
                ))

    elif not ver_campanas_global and not (mostrar_salinidad_kriging or mostrar_api_kriging):

        for estado, color in sorted(leyenda_estados.items(), key=lambda item: item[0] == "OP"):

            if estado not in estados_activos_mapa:
                continue

            tmp = mapa[mapa["ESTADO_MAPA"] == estado].copy()

            if tmp.empty:
                continue

            fig.add_trace(go.Scatter(
                x=tmp[x_col],
                y=tmp[y_col],
                mode="markers",
                name=etiqueta_estado_mapa(estado),
                marker=dict(
                    size=5 if es_modulo_mapas else 7,
                    color=color,
                    line=dict(color="black", width=1)
                ),
                customdata=tmp[["POZO", COL_YAC, "ESTADO", "SAP"]],
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<b>Estado:</b> %{customdata[2]}<br>" +
                    "<b>SAP:</b> %{customdata[3]}<br>" +
                    "<extra></extra>",
                legendgroup=estado,
                showlegend=True
            ))

            if mostrar_nombres:

                traza_nombres = go.Scattergl if es_modulo_mapas else go.Scatter
                fig.add_trace(traza_nombres(
                    x=tmp[x_col],
                    y=tmp[y_col],
                    mode="text",
                    text=tmp["POZO"],
                    textposition=tmp["POSICION_NOMBRE"],
                    textfont=dict(
                        color=color_nombre_pozo,
                        size=10 if ver_todos_campo else 12,
                        family="Arial"
                    ),
                    name=f"Nombres {etiqueta_estado_mapa(estado)}",
                    legendgroup=estado,
                    showlegend=False,
                    hoverinfo="skip"
                ))

    if not ver_todos_campo and not muestreos_agua_mapa.empty:

        fig.add_trace(go.Scatter(
            x=muestreos_agua_mapa[x_col],
            y=muestreos_agua_mapa[y_col],
            mode="markers+text",
            text=muestreos_agua_mapa["ETIQUETA_MUESTREO"],
            textposition="bottom center",
            textfont=dict(
                size=11,
                color="#0057FF",
                family="Arial Black"
            ),
            marker=dict(
                size=muestreos_agua_mapa["SIZE_MUESTREO"],
                sizemode="diameter",
                symbol="circle",
                color="#8EDBFF",
                opacity=0.82,
                line=dict(color="#0057FF", width=2)
            ),
            name="Muestreos % Agua",
            customdata=muestreos_agua_mapa[["POZO", "TERMINACION", COL_YAC, "FECHA MUESTREO", "% AGUA LAB"]],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Terminación:</b> %{customdata[1]}<br>" +
                "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                "<b>Fecha muestreo:</b> %{customdata[3]|%d/%m/%Y}<br>" +
                "<b>% Agua Lab:</b> %{customdata[4]:,.1f}%<br>" +
                "<extra></extra>",
            legendgroup="muestreos_agua",
            showlegend=True
        ))

    if not ver_todos_campo and not localizaciones_mapa.empty:

        for categoria, color in colores_localizaciones.items():
            tmp_loc = localizaciones_mapa[
                localizaciones_mapa["CATEGORIA"].astype(str).str.upper() == categoria
            ].copy()

            if tmp_loc.empty:
                continue

            fig.add_trace(go.Scatter(
                x=tmp_loc[x_col],
                y=tmp_loc[y_col],
                mode="markers+text" if mostrar_nombres else "markers",
                text=tmp_loc["POZO"] if mostrar_nombres else None,
                textposition="bottom center",
                marker=dict(
                    size=12,
                    symbol="diamond",
                    color=color,
                    line=dict(color="black", width=1)
                ),
                name=f"Loc {filtro_localizaciones} {categoria}",
                customdata=tmp_loc[["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA", "ANO"]],
                hovertemplate=
                    "<b>Localizacion:</b> %{customdata[0]}<br>" +
                    "<b>Terminacion:</b> %{customdata[1]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                    "<b>Categoria:</b> %{customdata[3]}<br>" +
                    "<b>Año de entrada:</b> %{customdata[4]}<br>" +
                    "<extra></extra>",
                legendgroup=f"loc_{categoria}",
                showlegend=True
            ))

    if not ver_todos_campo and (modo_mapa == "RMA" or mostrar_perforados_term):

        if modo_mapa == "RMA":
            mapa_destacado = mapa[mapa["POZO_RMA"] == "Sí"].copy()
            nombre_destacado = "Pozos intervenidos RMA"
            color_destacado = "red"
        else:
            mapa_destacado = mapa[mapa["PERFORADO_TERM"] == "Sí"].copy()
            nombre_destacado = "Perforados TERM 2011-2020"
            color_destacado = "red"

        if not mapa_destacado.empty:

            fig.add_trace(go.Scatter(
                x=mapa_destacado[x_col],
                y=mapa_destacado[y_col],
                mode="markers",
                marker=dict(
                    size=9 if es_modulo_mapas and modo_mapa != "RMA" else 6,
                    symbol="diamond" if es_modulo_mapas and modo_mapa != "RMA" else "circle",
                    color="#00FFFF" if es_modulo_mapas and modo_mapa != "RMA" else color_destacado,
                    line=dict(color="black", width=1) if es_modulo_mapas and modo_mapa != "RMA" else dict(width=0),
                ),
                name=nombre_destacado,
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                    "<extra></extra>",
                customdata=mapa_destacado[["POZO", COL_YAC]],
                showlegend=True
            ))

    if not ver_todos_campo and mostrar_radio_drene:

        fig.add_trace(go.Scatter(
            x=[None],
            y=[None],
            mode="lines",
            line=dict(width=2, color="black"),
            name="Radio de drene (m)",
            legendgroup="radios",
            showlegend=True
        ))

    fig.update_layout(
        title=(
            "<b>Mapa operativo de pozos - Campo completo</b>"
            if ver_todos_campo
            else f"<b>Tamaulipas-Constituciones - {yac_mapa}</b>"
        ),
        dragmode="pan",
        template="plotly_white",
        height=950,
        uirevision=mapa_uirevision,
        margin=dict(l=20, r=20, t=70, b=20),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            groupclick="togglegroup"
        )
    )

    fig.update_xaxes(
        title_text="UTM X",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        uirevision=mapa_uirevision
    )

    fig.update_yaxes(
        title_text="UTM Y",
        scaleanchor="x",
        scaleratio=1,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        uirevision=mapa_uirevision
    )

    if pozo_zoom != "Todos":
        row_zoom = pd.DataFrame()
        if "POZO" in mapa.columns:
            row_zoom = mapa[
                mapa["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
            ]
        if row_zoom.empty and not localizaciones_mapa.empty and "POZO" in localizaciones_mapa.columns:
            row_zoom = localizaciones_mapa[
                localizaciones_mapa["POZO"].astype(str).str.strip() == str(pozo_zoom).strip()
            ]

        if not row_zoom.empty:
            x0 = row_zoom[x_col].iloc[0]
            y0 = row_zoom[y_col].iloc[0]

            radio_zoom = 1000

            if aplicar_zoom_pozo:
                fig.update_xaxes(range=[x0 - radio_zoom, x0 + radio_zoom])
                fig.update_yaxes(range=[y0 - radio_zoom, y0 + radio_zoom])

            fig.add_trace(go.Scatter(
                x=[x0],
                y=[y0],
                mode="markers+text",
                text=[str(pozo_zoom)],
                textposition="top center",
                textfont=dict(
                    size=16,
                    color="#D35400",
                    family="Arial Black"
                ),
                marker=dict(
                    size=18,
                    symbol="star",
                    color="#FFD700",
                    line=dict(color="black", width=2)
                ),
                name=f"Pozo: {pozo_zoom}",
                hovertemplate=
                    "<b>Pozo:</b> %{text}<br>" +
                    "<extra></extra>",
                showlegend=True
            ))

    dibujar_drene_evaluaciones(fig)
    dibujar_medicion_distancias(fig)



    salida_mapa_burbujas.plotly_chart(
        fig,
        use_container_width=True,
        key=None if es_modulo_mapas else f"{mapa_plot_key}_utm",
        config={
            "scrollZoom": True,
            "displaylogo": False,
            "modeBarButtonsToRemove": ["lasso2d", "select2d"]
        }
    )

    mostrar_tabla_pozos_mapa(mapa)
####Termina Mapa Burbujas


def mapa_burbujas_rma_modulo(
    rma_filtrada: pd.DataFrame,
    df_coord_base: pd.DataFrame,
    col_anio: str,
    col_yac: str,
    col_yac_rma: str,
    col_qoi: str,
    col_np_rma: str,
    col_meses_activos: str,
    rma_solo_ubicacion: pd.DataFrame | None = None,
    rma_todas: pd.DataFrame | None = None,
    yac_mapa_default: str = "Todos"
):
    """Mapa exclusivo para el modulo RMA 2011-2020, sin modificar mapa_burbujas general."""
    st.markdown(
        "<div class='section-title'>Mapa de burbujas RMA 2011-2020</div>",
        unsafe_allow_html=True
    )

    if rma_filtrada.empty:
        st.warning("No hay RMA para mostrar en el mapa con los filtros seleccionados.")
        return

    coord = df_coord_base.copy()
    coord = coord.loc[:, ~coord.columns.astype(str).str.startswith("Unnamed")]
    coord = normalizar_columnas(coord)

    cols_coord_req = [COL_POZO, "CIMA X UTM", "CIMA Y UTM", "FONDO X UTM", "FONDO Y UTM"]
    faltan_coord = [c for c in cols_coord_req if c not in coord.columns]

    if faltan_coord:
        st.error(f"Faltan columnas en Coord para el mapa RMA: {faltan_coord}")
        st.write(coord.columns.tolist())
        return

    coord[COL_POZO] = coord[COL_POZO].astype(str).str.strip()

    for c in ["CIMA X UTM", "CIMA Y UTM", "FONDO X UTM", "FONDO Y UTM"]:
        coord[c] = pd.to_numeric(coord[c], errors="coerce")

    coord["X_MAPA"] = coord["CIMA X UTM"].fillna(coord["FONDO X UTM"])
    coord["Y_MAPA"] = coord["CIMA Y UTM"].fillna(coord["FONDO Y UTM"])

    cols_coord_mapa = [COL_POZO, "X_MAPA", "Y_MAPA"]
    for c in ["POZO", COL_YAC]:
        if c in coord.columns and c not in cols_coord_mapa:
            cols_coord_mapa.append(c)

    coord_mapa = (
        coord[cols_coord_mapa]
        .dropna(subset=[COL_POZO, "X_MAPA", "Y_MAPA"])
        .drop_duplicates(subset=[COL_POZO])
        .copy()
    )

    if coord_mapa.empty:
        st.warning("No hay coordenadas disponibles en Coord para construir el mapa RMA.")
        return

    rma_mapa = rma_filtrada.copy()
    rma_mapa[COL_POZO] = rma_mapa[COL_POZO].astype(str).str.strip()
    col_nombre_pozo_rma = COL_POZO_FISICO if COL_POZO_FISICO in rma_mapa.columns else COL_POZO
    rma_mapa["POZO_NOMBRE_RMA_BASE"] = rma_mapa[col_nombre_pozo_rma].astype(str).str.strip()
    rma_mapa["POZO_NOMBRE_RMA_BASE"] = rma_mapa["POZO_NOMBRE_RMA_BASE"].where(
        ~rma_mapa["POZO_NOMBRE_RMA_BASE"].str.upper().isin(["", "NAN", "NONE"]),
        rma_mapa[COL_POZO].astype(str).str.strip()
    )

    for c in [col_qoi, col_np_rma, col_meses_activos]:
        rma_mapa[c] = pd.to_numeric(rma_mapa[c], errors="coerce").fillna(0)

    if col_anio in rma_mapa.columns:
        rma_mapa[col_anio] = pd.to_numeric(rma_mapa[col_anio], errors="coerce")

    yacs_rma = (
        rma_mapa[col_yac]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
        if col_yac in rma_mapa.columns
        else []
    )
    yacs_coord = (
        coord_mapa[COL_YAC]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
        if COL_YAC in coord_mapa.columns
        else []
    )
    yacs_intervencion_mapa = (
        rma_mapa[col_yac_rma]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
        if col_yac_rma in rma_mapa.columns
        else []
    )
    yacs_todas_mapa = []
    if rma_todas is not None and not rma_todas.empty:
        for col_yac_todas in [col_yac, col_yac_rma]:
            if col_yac_todas in rma_todas.columns:
                yacs_todas_mapa.extend(
                    rma_todas[col_yac_todas].dropna().astype(str).str.strip().tolist()
                )
    yacs_mapa = sorted({
        y for y in yacs_rma + yacs_intervencion_mapa + yacs_coord + yacs_todas_mapa
        if y and y.upper() not in ["NAN", "NONE"]
    })

    opciones_yac_mapa = ["Todos"] + yacs_mapa
    if yac_mapa_default not in opciones_yac_mapa:
        yac_mapa_default = "Todos"

    panel_filtros_rma, salida_mapa_rma = st.columns([0.24, 0.76], gap="medium")
    with panel_filtros_rma:
        st.markdown(
            """
            <div class="rma-map-filter-panel-marker"></div>
            <div class="rma-map-panel-title">Filtros del mapa RMA</div>
            <style>
            div[data-testid="column"]:has(.rma-map-filter-panel-marker),
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) {
                background: linear-gradient(180deg, #2F363D 0%, #252B31 100%);
                border: 1px solid #1F252B;
                border-radius: 8px;
                padding: 12px 12px 18px 12px;
                box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
            }
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) .rma-map-panel-title,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) .rma-map-panel-title {
                background: #20262D;
                border: 1px solid #111827;
                border-radius: 6px;
                color: #E5E7EB;
                font-size: 15px;
                font-weight: 800;
                padding: 8px 10px;
                margin-bottom: 10px;
            }
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) label,
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) p,
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) span,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) label,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) p,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) span {
                color: #FFFFFF !important;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 12px;
            }
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] > div,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] > div {
                background-color: #1F252B !important;
                border-color: #4B5563 !important;
            }
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] div,
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] input,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] div,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] input {
                color: #FFFFFF !important;
                -webkit-text-fill-color: #FFFFFF !important;
            }
            div[data-testid="column"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] svg,
            div[data-testid="stColumn"]:has(.rma-map-filter-panel-marker) div[data-baseweb="select"] svg {
                color: #FFFFFF !important;
                fill: #FFFFFF !important;
            }
            </style>
            """,
            unsafe_allow_html=True
        )

    key_yac_mapa_rma = "rma_mapa_yacimiento"
    st.session_state[key_yac_mapa_rma] = yac_mapa_default

    with panel_filtros_rma:
        yac_mapa = st.selectbox(
            "Yacimiento del mapa",
            opciones_yac_mapa,
            index=opciones_yac_mapa.index(yac_mapa_default),
            key=key_yac_mapa_rma
        )

        anios_entrada_disponibles = sorted(
            pd.to_numeric(rma_mapa[col_anio], errors="coerce")
            .dropna().astype(int).unique().tolist()
        )
        anios_entrada_sel = st.multiselect(
            "Años de entrada RMA",
            options=anios_entrada_disponibles,
            default=anios_entrada_disponibles,
            key="rma_mapa_anios_entrada"
        )
        mostrar_todas_rma_por_yacimiento = st.checkbox(
            "Mostrar todas las RMA por yacimiento",
            value=False,
            key="rma_mapa_todas_por_yacimiento"
        )

    if mostrar_todas_rma_por_yacimiento and rma_todas is not None and not rma_todas.empty:
        rma_fil_mapa = rma_todas.copy()
        rma_fil_mapa[COL_POZO] = rma_fil_mapa[COL_POZO].astype(str).str.strip()
        col_nombre_todas = COL_POZO_FISICO if COL_POZO_FISICO in rma_fil_mapa.columns else COL_POZO
        rma_fil_mapa["POZO_NOMBRE_RMA_BASE"] = rma_fil_mapa[col_nombre_todas].astype(str).str.strip()
        rma_fil_mapa["POZO_NOMBRE_RMA_BASE"] = rma_fil_mapa["POZO_NOMBRE_RMA_BASE"].where(
            ~rma_fil_mapa["POZO_NOMBRE_RMA_BASE"].str.upper().isin(["", "NAN", "NONE"]),
            rma_fil_mapa[COL_POZO]
        )
        for c in [col_qoi, col_np_rma, col_meses_activos]:
            rma_fil_mapa[c] = pd.to_numeric(rma_fil_mapa[c], errors="coerce").fillna(0)
        rma_fil_mapa[col_anio] = pd.to_numeric(rma_fil_mapa[col_anio], errors="coerce")
    else:
        rma_fil_mapa = rma_mapa.copy()
    coord_fil_mapa = coord_mapa.copy()

    if not mostrar_todas_rma_por_yacimiento:
        rma_fil_mapa = rma_fil_mapa[
            pd.to_numeric(rma_fil_mapa[col_anio], errors="coerce")
            .isin(anios_entrada_sel)
        ].copy()

    if yac_mapa != "Todos":
        clave_yac = normalizar_clave_texto(pd.Series([yac_mapa])).iloc[0]

        if col_yac_rma in rma_fil_mapa.columns:
            rma_fil_mapa = rma_fil_mapa[
                normalizar_clave_texto(rma_fil_mapa[col_yac_rma]) == clave_yac
            ].copy()
        elif col_yac in rma_fil_mapa.columns:
            rma_fil_mapa = rma_fil_mapa[
                normalizar_clave_texto(rma_fil_mapa[col_yac]) == clave_yac
            ].copy()

        if COL_YAC in coord_fil_mapa.columns:
            coord_fil_mapa = coord_fil_mapa[
                normalizar_clave_texto(coord_fil_mapa[COL_YAC]) == clave_yac
            ].copy()

    def unir_unicos_mapa(serie):
        vals = [
            v for v in serie.dropna().astype(str).str.strip().unique()
            if v and v.upper() not in ["NAN", "NONE"]
        ]
        return ", ".join(sorted(vals))

    # Una terminación puede tener más de una RMA en años distintos. La clave
    # del evento evita que esas actividades se consoliden como un solo punto.
    anio_evento_rma = pd.to_numeric(rma_fil_mapa[col_anio], errors="coerce").astype("Int64")
    consecutivo_evento_rma = (
        rma_fil_mapa.groupby([COL_POZO, anio_evento_rma], dropna=False).cumcount() + 1
    )
    rma_fil_mapa["RMA_EVENTO_ID"] = (
        rma_fil_mapa[COL_POZO].astype(str)
        + " | " + anio_evento_rma.astype(str)
        + " | " + consecutivo_evento_rma.astype(str)
    )

    agregaciones = {
        "TERMINACION_COORD": (COL_POZO, "first"),
        "NP_RMA_MB": (col_np_rma, "sum"),
        "QOI_RMA_BPD": (col_qoi, "mean"),
        "MESES_ACTIVOS_RMA": (col_meses_activos, "sum"),
        "RMA_EVENTOS": (COL_POZO, "size"),
        "POZO_NOMBRE_RMA": ("POZO_NOMBRE_RMA_BASE", unir_unicos_mapa),
    }

    if col_yac in rma_fil_mapa.columns:
        agregaciones["YACIMIENTO_RMA_ORIGEN"] = (col_yac, unir_unicos_mapa)
    if col_yac_rma in rma_fil_mapa.columns:
        agregaciones["INTERVENCIONES_RMA"] = (col_yac_rma, unir_unicos_mapa)
        agregaciones["YACIMIENTO_COLOR_RMA"] = (
            col_yac_rma,
            lambda s: next(
                (v for v in s.dropna().astype(str).str.strip() if v and v.upper() not in ["NAN", "NONE"]),
                "SIN YACIMIENTO"
            )
        )
    if col_anio in rma_fil_mapa.columns:
        agregaciones["ANIOS_RMA"] = (col_anio, lambda s: ", ".join(sorted(s.dropna().astype(int).astype(str).unique())))
        # Atributo exclusivamente visual. Las acumulaciones y promedios
        # mantienen las agregaciones históricas definidas arriba.
        agregaciones["ANIO_ENTRADA_RMA"] = (col_anio, "min")

    if rma_fil_mapa.empty:
        rma_resumen = pd.DataFrame(columns=["RMA_EVENTO_ID", COL_POZO] + list(agregaciones.keys()))
    else:
        rma_resumen = (
            rma_fil_mapa
            .groupby("RMA_EVENTO_ID", as_index=False)
            .agg(**agregaciones)
            .rename(columns={"TERMINACION_COORD": COL_POZO})
        )

    mapa_rma = rma_resumen.merge(
        coord_mapa,
        on=COL_POZO,
        how="left",
        suffixes=("", "_COORD")
    )

    mapa_rma = mapa_rma.dropna(subset=["X_MAPA", "Y_MAPA"]).copy()
    # Desplazamiento cartográfico mínimo para eventos de la misma terminación.
    # No modifica las coordenadas almacenadas ni los cálculos RMA.
    mapa_rma["_EVENTO_POS"] = mapa_rma.groupby(COL_POZO).cumcount()
    mapa_rma["_EVENTOS_POZO"] = mapa_rma.groupby(COL_POZO)[COL_POZO].transform("size")
    angulo_evento = 2 * np.pi * mapa_rma["_EVENTO_POS"] / mapa_rma["_EVENTOS_POZO"].clip(lower=1)
    radio_evento = np.where(mapa_rma["_EVENTOS_POZO"] > 1, 12.0, 0.0)
    mapa_rma["X_MAPA"] = mapa_rma["X_MAPA"] + radio_evento * np.cos(angulo_evento)
    mapa_rma["Y_MAPA"] = mapa_rma["Y_MAPA"] + radio_evento * np.sin(angulo_evento)
    mapa_rma["POZO_MAPA"] = mapa_rma["POZO_NOMBRE_RMA"].astype(str).str.strip()
    mapa_rma["POZO_MAPA"] = mapa_rma["POZO_MAPA"].where(
        ~mapa_rma["POZO_MAPA"].str.upper().isin(["", "NAN", "NONE"]),
        mapa_rma[COL_POZO].astype(str)
    )

    mapa_rma_ubicacion = pd.DataFrame()
    if rma_solo_ubicacion is not None and not rma_solo_ubicacion.empty:
        rma_ubic = rma_solo_ubicacion.copy()
        rma_ubic[COL_POZO] = rma_ubic[COL_POZO].astype(str).str.strip()
        col_nombre_ubic = COL_POZO_FISICO if COL_POZO_FISICO in rma_ubic.columns else COL_POZO
        rma_ubic["POZO_NOMBRE_RMA"] = rma_ubic[col_nombre_ubic].astype(str).str.strip()
        rma_ubic["POZO_NOMBRE_RMA"] = rma_ubic["POZO_NOMBRE_RMA"].where(
            ~rma_ubic["POZO_NOMBRE_RMA"].str.upper().isin(["", "NAN", "NONE"]),
            rma_ubic[COL_POZO].astype(str).str.strip()
        )

        if yac_mapa != "Todos":
            clave_yac_ubic = normalizar_clave_texto(pd.Series([yac_mapa])).iloc[0]
            if col_yac_rma in rma_ubic.columns:
                rma_ubic = rma_ubic[
                    normalizar_clave_texto(rma_ubic[col_yac_rma]) == clave_yac_ubic
                ].copy()
            elif col_yac in rma_ubic.columns:
                rma_ubic = rma_ubic[
                    normalizar_clave_texto(rma_ubic[col_yac]) == clave_yac_ubic
                ].copy()

        if not rma_ubic.empty:
            agregaciones_ubic = {
                "POZO_MAPA": ("POZO_NOMBRE_RMA", unir_unicos_mapa),
                "RMA_UBIC_EVENTOS": (COL_POZO, "size"),
            }
            if col_yac in rma_ubic.columns:
                agregaciones_ubic["YACIMIENTO_RMA_ORIGEN"] = (col_yac, unir_unicos_mapa)
            if col_yac_rma in rma_ubic.columns:
                agregaciones_ubic["INTERVENCIONES_RMA"] = (col_yac_rma, unir_unicos_mapa)

            rma_ubic_resumen = (
                rma_ubic
                .groupby(COL_POZO, as_index=False)
                .agg(**agregaciones_ubic)
            )

            mapa_rma_ubicacion = rma_ubic_resumen.merge(
                coord_mapa,
                on=COL_POZO,
                how="left",
                suffixes=("", "_COORD")
            ).dropna(subset=["X_MAPA", "Y_MAPA"]).copy()

    with panel_filtros_rma:
        variable = st.selectbox(
            "Variable de burbuja",
            ["NP_RMA_MB", "QOI_RMA_BPD", "MESES_ACTIVOS_RMA"],
            format_func=lambda x: {
                "NP_RMA_MB": "Acumulada aceite [mb]",
                "QOI_RMA_BPD": "Gasto Inicial [bpd]",
                "MESES_ACTIVOS_RMA": "Meses activos"
            }[x],
            key="rma_mapa_variable"
        )
        factor_tamano_burbujas_rma = st.slider(
            "Tamaño de burbujas (%)",
            min_value=40,
            max_value=100,
            value=65,
            step=5,
            key="rma_mapa_tamano_burbujas"
        ) / 100.0
        st.caption(
            "Los colores de los pozos representan el yacimiento."
            if mostrar_todas_rma_por_yacimiento
            else "Los colores de los pozos representan el año de entrada RMA."
        )

    with panel_filtros_rma:
        alcance_mapa = st.selectbox(
            "Pozos intervenidos RMA",
            ["Solo RMA filtrados", "Todos los pozos del yacimiento"],
            key="rma_mapa_alcance"
        )

    if alcance_mapa == "Todos los pozos del yacimiento":
        datos_zoom_partes = [
            coord_fil_mapa.rename(columns={COL_POZO: "POZO_MAPA"})[["POZO_MAPA", "X_MAPA", "Y_MAPA"]],
            mapa_rma[["POZO_MAPA", "X_MAPA", "Y_MAPA"]]
        ]
        if not mapa_rma_ubicacion.empty:
            datos_zoom_partes.append(mapa_rma_ubicacion[["POZO_MAPA", "X_MAPA", "Y_MAPA"]])

        datos_zoom = pd.concat(
            datos_zoom_partes,
            ignore_index=True
        ).drop_duplicates(subset=["POZO_MAPA"])
    else:
        datos_zoom_partes = [mapa_rma[["POZO_MAPA", "X_MAPA", "Y_MAPA"]].copy()]
        if not mapa_rma_ubicacion.empty:
            datos_zoom_partes.append(mapa_rma_ubicacion[["POZO_MAPA", "X_MAPA", "Y_MAPA"]])
        datos_zoom = pd.concat(datos_zoom_partes, ignore_index=True).drop_duplicates(subset=["POZO_MAPA"])

    pozos_zoom = sorted(datos_zoom["POZO_MAPA"].dropna().astype(str).unique())

    with panel_filtros_rma:
        pozo_zoom = st.selectbox(
            "Zoom a pozo",
            ["Todos"] + pozos_zoom,
            key=f"rma_mapa_zoom_{yac_mapa}_{alcance_mapa}"
        )

    if mapa_rma.empty and mapa_rma_ubicacion.empty and alcance_mapa != "Todos los pozos del yacimiento":
        st.warning("Los pozos RMA filtrados no tienen coordenadas disponibles en Coord.")
        return

    colores_variable = {
        "NP_RMA_MB": "#00A65A",
        "QOI_RMA_BPD": "#FF7F0E",
        "MESES_ACTIVOS_RMA": "#E53935"
    }

    etiquetas_variable = {
        "NP_RMA_MB": "Acumulada aceite, Np RMA (mb)",
        "QOI_RMA_BPD": "Gasto inicial, Qoi (bpd)",
        "MESES_ACTIVOS_RMA": "Meses activo"
    }

    colores_anio_rma = {
        2011: "#1F77B4", 2012: "#FF7F0E", 2013: "#2CA02C",
        2014: "#D62728", 2015: "#9467BD", 2016: "#8C564B",
        2017: "#E377C2", 2018: "#7F7F7F", 2019: "#BCBD22",
        2020: "#17BECF",
    }
    colores_yacimiento_rma = {
        "JSA": "#008000", "KTIA": "#0066CC", "KTS": "#F28C28",
        "JAR": "#000000", "KTIB": "#C026D3",
    }
    escala_parula_rma = [
        [0.00, "#000080"], [0.10, "#0000FF"], [0.25, "#00B5FF"],
        [0.40, "#00FFFF"], [0.55, "#66FF99"], [0.70, "#FFFF00"],
        [0.82, "#FF9900"], [0.92, "#FF0000"], [1.00, "#800000"],
    ]

    if not mapa_rma.empty:
        mapa_rma[variable] = pd.to_numeric(mapa_rma[variable], errors="coerce").fillna(0)
        mapa_rma["VALOR_VARIABLE"] = mapa_rma[variable]
        max_val = mapa_rma[variable].max()
        mapa_rma["SIZE_BURBUJA"] = np.where(
            max_val > 0,
            factor_tamano_burbujas_rma * (14 + (mapa_rma[variable] / max_val) * 42),
            factor_tamano_burbujas_rma * 14
        )
        mapa_rma["ETIQUETA_VALOR"] = mapa_rma[variable].map(lambda x: f"{x:,.1f}")
        mapa_rma["ETIQUETA_POZO_VALOR"] = (
            mapa_rma["POZO_MAPA"].astype(str)
            + "<br>"
            + mapa_rma["ETIQUETA_VALOR"].astype(str)
        )
        if variable == "QOI_RMA_BPD":
            mapa_rma["COLOR_BURBUJA_RMA"] = np.select(
                [
                    mapa_rma["QOI_RMA_BPD"] <= 30,
                    mapa_rma["QOI_RMA_BPD"] <= 50,
                ],
                ["#D62728", "#F28E2B"],
                default="#2CA02C"
            )
        elif variable == "NP_RMA_MB":
            mapa_rma["COLOR_BURBUJA_RMA"] = np.select(
                [
                    mapa_rma["NP_RMA_MB"] <= 20,
                    mapa_rma["NP_RMA_MB"] <= 40,
                ],
                ["#D62728", "#F28E2B"],
                default="#2CA02C"
            )
        else:
            mapa_rma["COLOR_BURBUJA_RMA"] = colores_variable.get(variable, "#1F77B4")

    fig = go.Figure()

    try:
        contorno, asignacion = load_contorno_asignacion()
        contorno = normalizar_columnas(contorno.copy())
        asignacion = normalizar_columnas(asignacion.copy())

        if "ORDEN" in contorno.columns:
            contorno = contorno.sort_values("ORDEN")
        if "ORDEN" in asignacion.columns:
            asignacion = asignacion.sort_values("ORDEN")

        for base_borde in [contorno, asignacion]:
            if "X" in base_borde.columns:
                base_borde["X"] = pd.to_numeric(base_borde["X"], errors="coerce")
            if "Y" in base_borde.columns:
                base_borde["Y"] = pd.to_numeric(base_borde["Y"], errors="coerce")

        if {"X", "Y"}.issubset(contorno.columns):
            contorno = contorno.dropna(subset=["X", "Y"])
            if not contorno.empty:
                contorno_plot = pd.concat([contorno, contorno.iloc[[0]]], ignore_index=True)
                fig.add_trace(go.Scatter(
                    x=contorno_plot["X"],
                    y=contorno_plot["Y"],
                    mode="lines",
                    name="Campo",
                    line=dict(color="black", width=3),
                    hoverinfo="skip"
                ))

        if {"X", "Y"}.issubset(asignacion.columns):
            asignacion = asignacion.dropna(subset=["X", "Y"])
            if not asignacion.empty:
                asignacion_plot = pd.concat([asignacion, asignacion.iloc[[0]]], ignore_index=True)
                fig.add_trace(go.Scatter(
                    x=asignacion_plot["X"],
                    y=asignacion_plot["Y"],
                    mode="lines",
                    name="Asignacion",
                    line=dict(color="red", width=3, dash="dash"),
                    hoverinfo="skip"
                ))

    except Exception as exc:
        st.warning(f"No se pudo graficar contorno/asignacion: {exc}")

    if alcance_mapa == "Todos los pozos del yacimiento" and not coord_fil_mapa.empty:
        coord_contexto = coord_fil_mapa.copy()
        coord_contexto["POZO_MAPA"] = coord_contexto[COL_POZO].astype(str)

        fig.add_trace(go.Scatter(
            x=coord_contexto["X_MAPA"],
            y=coord_contexto["Y_MAPA"],
            mode="markers",
            name="Todos los pozos del yacimiento",
            marker=dict(
                size=8,
                symbol="circle",
                color="rgba(120,120,120,0.35)",
                line=dict(color="rgba(80,80,80,0.8)", width=0.7)
            ),
            customdata=coord_contexto[["POZO_MAPA"]],
            hovertemplate="<b>Pozo:</b> %{customdata[0]}<extra></extra>"
        ))

    if not mapa_rma.empty:
        custom_cols = ["POZO_MAPA", "VALOR_VARIABLE", "NP_RMA_MB", "QOI_RMA_BPD", "MESES_ACTIVOS_RMA", "RMA_EVENTOS"]
        for c in ["YACIMIENTO_RMA_ORIGEN", "INTERVENCIONES_RMA", "ANIOS_RMA"]:
            if c not in mapa_rma.columns:
                mapa_rma[c] = ""
            custom_cols.append(c)

        marcador_burbuja_rma = dict(
            size=mapa_rma["SIZE_BURBUJA"],
            symbol="circle",
            opacity=0.40,
            line=dict(width=1.2)
        )
        if variable == "NP_RMA_MB":
            marcador_burbuja_rma.update(
                color=mapa_rma["COLOR_BURBUJA_RMA"],
                opacity=1,
                showscale=False,
                line=dict(color=mapa_rma["COLOR_BURBUJA_RMA"], width=1.2)
            )
        else:
            marcador_burbuja_rma.update(
                color=mapa_rma["COLOR_BURBUJA_RMA"],
                line=dict(color=mapa_rma["COLOR_BURBUJA_RMA"], width=1.2)
            )

        fig.add_trace(go.Scatter(
            x=mapa_rma["X_MAPA"],
            y=mapa_rma["Y_MAPA"],
            mode="markers",
            name=f"Burbuja {etiquetas_variable[variable]}",
            marker=marcador_burbuja_rma,
            showlegend=variable != "QOI_RMA_BPD",
            customdata=mapa_rma[custom_cols],
            hovertemplate=(
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                f"<b>{etiquetas_variable[variable]}:</b> " + "%{customdata[1]:,.2f}<br>" +
                "<b>Np RMA:</b> %{customdata[2]:,.2f} mb<br>" +
                "<b>Qoi:</b> %{customdata[3]:,.2f} bpd<br>" +
                "<b>Meses activo:</b> %{customdata[4]:,.1f}<br>" +
                "<b>Eventos RMA:</b> %{customdata[5]:,.0f}<br>" +
                "<b>Origen:</b> %{customdata[6]}<br>" +
                "<b>Intervencion:</b> %{customdata[7]}<br>" +
                "<b>Anio:</b> %{customdata[8]}<br>" +
                "<extra></extra>"
            )
        ))

        if variable == "QOI_RMA_BPD":
            for etiqueta_qoi, color_qoi in [
                ("Qoi 0-30 bpd", "#D62728"),
                ("Qoi >30-50 bpd", "#F28E2B"),
                ("Qoi >50 bpd", "#2CA02C"),
            ]:
                fig.add_trace(go.Scatter(
                    x=[None], y=[None], mode="markers",
                    name=etiqueta_qoi,
                    marker=dict(
                        size=12, symbol="circle", color=color_qoi,
                        opacity=0.7, line=dict(color=color_qoi, width=1.2)
                    ),
                    hoverinfo="skip",
                    showlegend=True
                ))
        elif variable == "NP_RMA_MB":
            for etiqueta_np, color_np in [
                ("Np RMA 0-20 mb", "#D62728"),
                ("Np RMA >20-40 mb", "#F28E2B"),
                ("Np RMA >40 mb", "#2CA02C"),
            ]:
                fig.add_trace(go.Scatter(
                    x=[None], y=[None], mode="markers",
                    name=etiqueta_np,
                    marker=dict(
                        size=12, symbol="circle", color=color_np,
                        opacity=1, line=dict(color=color_np, width=1.2)
                    ),
                    hoverinfo="skip",
                    showlegend=True
                ))

        if mostrar_todas_rma_por_yacimiento:
            grupos_pozos_rma = colores_yacimiento_rma.items()
        else:
            grupos_pozos_rma = colores_anio_rma.items()

        for grupo_rma, color_grupo_rma in grupos_pozos_rma:
            if mostrar_todas_rma_por_yacimiento:
                mascara_grupo_rma = (
                    mapa_rma["YACIMIENTO_COLOR_RMA"].astype(str).str.upper().str.strip()
                    == str(grupo_rma).upper().strip()
                )
            else:
                mascara_grupo_rma = (
                    pd.to_numeric(mapa_rma["ANIO_ENTRADA_RMA"], errors="coerce") == grupo_rma
                )
            tmp_grupo_rma = mapa_rma[mascara_grupo_rma].copy()
            if tmp_grupo_rma.empty:
                continue
            fig.add_trace(go.Scatter(
                x=tmp_grupo_rma["X_MAPA"],
                y=tmp_grupo_rma["Y_MAPA"],
                mode="markers+text",
                text=tmp_grupo_rma["POZO_MAPA"],
                textposition="top center",
                textfont=dict(
                    size=10,
                    color="#050505",
                    family="Arial Black, Arial, sans-serif"
                ),
                name=str(grupo_rma),
                marker=dict(
                    size=6,
                    symbol="circle",
                    color=color_grupo_rma,
                    opacity=1,
                    line=dict(color="#FFFFFF", width=0.6)
                ),
                customdata=tmp_grupo_rma[custom_cols],
                hovertemplate=(
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    f"<b>{etiquetas_variable[variable]}:</b> " + "%{customdata[1]:,.2f}<br>" +
                    "<b>Np RMA:</b> %{customdata[2]:,.2f} mb<br>" +
                    "<b>Qoi:</b> %{customdata[3]:,.2f} bpd<br>" +
                    "<b>Meses activo:</b> %{customdata[4]:,.1f}<br>" +
                    "<b>Intervención:</b> %{customdata[7]}<br>" +
                    "<b>Año(s) RMA:</b> %{customdata[8]}<br>" +
                    "<extra></extra>"
                ),
                legendgroup=f"grupo_rma_{grupo_rma}",
                showlegend=True
            ))

    if not mapa_rma_ubicacion.empty:
        for col_tmp in ["YACIMIENTO_RMA_ORIGEN", "INTERVENCIONES_RMA"]:
            if col_tmp not in mapa_rma_ubicacion.columns:
                mapa_rma_ubicacion[col_tmp] = ""

        fig.add_trace(go.Scatter(
            x=mapa_rma_ubicacion["X_MAPA"],
            y=mapa_rma_ubicacion["Y_MAPA"],
            mode="markers+text",
            text=mapa_rma_ubicacion["POZO_MAPA"],
            textposition="top center",
            textfont=dict(size=10, color="#111827", family="Arial Black"),
            name="RMA solo ubicacion",
            marker=dict(
                size=12,
                symbol="star",
                color="#FFD700",
                line=dict(color="black", width=1)
            ),
            customdata=mapa_rma_ubicacion[
                ["POZO_MAPA", "YACIMIENTO_RMA_ORIGEN", "INTERVENCIONES_RMA", "RMA_UBIC_EVENTOS"]
            ],
            hovertemplate=(
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Origen:</b> %{customdata[1]}<br>" +
                "<b>Intervencion:</b> %{customdata[2]}<br>" +
                "<b>Eventos RMA sin datos:</b> %{customdata[3]:,.0f}<br>" +
                "<extra></extra>"
            )
        ))

    fig.update_layout(
        title=f"<b>Mapa RMA 2011-2020 - {yac_mapa}</b>",
        dragmode="pan",
        template="plotly_white",
        height=900,
        margin=dict(l=20, r=20, t=70, b=20),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )

    fig.update_xaxes(
        title_text="UTM X",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig.update_yaxes(
        title_text="UTM Y",
        scaleanchor="x",
        scaleratio=1,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    if pozo_zoom != "Todos":
        row_zoom = datos_zoom[datos_zoom["POZO_MAPA"].astype(str) == str(pozo_zoom)]
        if not row_zoom.empty:
            x0 = row_zoom["X_MAPA"].iloc[0]
            y0 = row_zoom["Y_MAPA"].iloc[0]
            radio_zoom = 1000
            fig.update_xaxes(range=[x0 - radio_zoom, x0 + radio_zoom])
            fig.update_yaxes(range=[y0 - radio_zoom, y0 + radio_zoom])

            fig.add_trace(go.Scatter(
                x=[x0],
                y=[y0],
                mode="markers+text",
                text=[str(pozo_zoom)],
                textposition="top center",
                marker=dict(
                    size=18,
                    symbol="star",
                    color="#FFD700",
                    line=dict(color="black", width=2)
                ),
                name=f"Zoom: {pozo_zoom}",
                hovertemplate="<b>Pozo:</b> %{text}<extra></extra>"
            ))

    salida_mapa_rma.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "scrollZoom": True,
            "displaylogo": False,
            "modeBarButtonsToRemove": ["lasso2d", "select2d"]
        }
    )

    if not mapa_rma.empty:
        tabla_cols = [
            "POZO_MAPA",
            "YACIMIENTO_RMA_ORIGEN",
            "INTERVENCIONES_RMA",
            "ANIOS_RMA",
            "NP_RMA_MB",
            "QOI_RMA_BPD",
            "MESES_ACTIVOS_RMA",
            "RMA_EVENTOS"
        ]
        salida_mapa_rma.markdown("<div class='section-title'>Pozos RMA mostrados en el mapa</div>", unsafe_allow_html=True)
        salida_mapa_rma.dataframe(
            mapa_rma[[c for c in tabla_cols if c in mapa_rma.columns]]
            .rename(columns={
                "POZO_MAPA": "Pozo / Terminacion",
                "YACIMIENTO_RMA_ORIGEN": "Origen",
                "INTERVENCIONES_RMA": "Intervencion",
                "ANIOS_RMA": "Anio",
                "NP_RMA_MB": "Np RMA (mb)",
                "QOI_RMA_BPD": "Qoi (bpd)",
                "MESES_ACTIVOS_RMA": "Meses activo",
                "RMA_EVENTOS": "Eventos RMA"
            }),
            use_container_width=True,
            height=320
        )


try:
    revision_db_produccion = Path(ruta_db).stat().st_mtime_ns
    df = load_data(cache_version=revision_db_produccion)
    df_coord = load_coord()
except Exception as e:
    st.error(f"No fue posible cargar la base: {e}")
    st.stop()

#Analisis de las terminaciones
def analisis_term():
    st.markdown("<div class='section-title'>Análisis estadístico de terminaciones históricas</div>", unsafe_allow_html=True)

    term = load_table(TABLA_TERM)
    term = normalizar_columnas(term)
    term = term.loc[:, ~term.columns.astype(str).str.startswith("UNNAMED")]

    if COL_POZO not in term.columns:
        segunda_col = term.columns[1]
        term = term.rename(columns={segunda_col: COL_POZO})

    term[COL_POZO] = term[COL_POZO].astype(str).str.strip()

    # =========================
    # COLUMNAS TERM
    # =========================
    col_anio = "AÑO"
    col_qoi_prog = "QO PROG"
    col_qoi = "QOI"
    col_yac_term = COL_YAC

    cols_necesarias = [col_anio, col_qoi_prog, col_qoi, COL_POZO]

    for c in cols_necesarias:
        if c not in term.columns:
            st.error(f"No existe la columna '{c}' en TERM. Revisa el nombre exacto del encabezado.")
            st.write(term.columns.tolist())
            return

    # Si TERM no trae yacimiento, lo toma de Coord
    if col_yac_term not in term.columns:
        coord_yac = df_coord[[COL_POZO, COL_YAC]].drop_duplicates()
        term = term.merge(coord_yac, on=COL_POZO, how="left")

    term[col_anio] = pd.to_numeric(term[col_anio], errors="coerce")
    term[col_qoi_prog] = pd.to_numeric(term[col_qoi_prog], errors="coerce")
    term[col_qoi] = pd.to_numeric(term[col_qoi], errors="coerce")

    term = term[(term[col_anio] >= 2011) & (term[col_anio] <= 2020)].copy()

    term["DIF_QOI"] = term[col_qoi] - term[col_qoi_prog]
    term["CUMPLIMIENTO_QOI_%"] = np.where(
        term[col_qoi_prog] > 0,
        term[col_qoi] / term[col_qoi_prog] * 100,
        np.nan
    )

    # =========================
    # FILTROS PRINCIPALES
    # =========================
    c1, c2, c3 = st.columns(3)

    with c1:
        anios = sorted(term[col_anio].dropna().astype(int).unique())
        anio_sel = st.multiselect(
            "Campaña / año de perforación",
            anios,
            default=anios
        )

    term_f = term[term[col_anio].astype("Int64").isin(anio_sel)].copy()

    with c2:
        yacs = sorted(term_f[COL_YAC].dropna().astype(str).unique())
        yac_sel = st.multiselect(
            "Yacimiento",
            yacs,
            default=yacs
        )

    if yac_sel:
        term_f = term_f[term_f[COL_YAC].astype(str).isin(yac_sel)].copy()

    with c3:
        pozos = sorted(term_f[COL_POZO].dropna().astype(str).unique())

        pozos_sel = st.multiselect(
            "Pozo / Terminación",
            pozos,
            default=pozos,
            key="term_pozos_sel"
    )

    if pozos_sel:
        term_f = term_f[term_f[COL_POZO].astype(str).isin(pozos_sel)].copy()

    if term_f.empty:
        st.warning("No hay datos con los filtros seleccionados.")
        return


    # =========================
    # MÉTRICAS
    # =========================

    # Qoi válidos
    qoi_validos = pd.to_numeric(
        term_f[col_qoi],
        errors="coerce"
    )

    qoi_exitosos = qoi_validos[qoi_validos > 0]

    p50_qoi = (
        np.nanpercentile(qoi_exitosos, 50)
        if len(qoi_exitosos) > 0
        else 0
    )

    pozos_sin_exito = (
        term_f[qoi_validos.fillna(0) <= 0][COL_POZO]
        .nunique()
    )

    # Calcular Np total para los pozos filtrados en TERM
    df_prod_kpi = load_prod_calc().copy()
    #df_prod_kpi = calcular_columnas_produccion(df.copy())

    poz_term_f = term_f[COL_POZO].dropna().astype(str).unique().tolist()

    np_kpi = (
        df_prod_kpi[
            df_prod_kpi[COL_POZO].astype(str).isin(poz_term_f)
        ]
        .sort_values([COL_POZO, COL_FECHA])
        .groupby(COL_POZO, as_index=False)
        .agg(NP_FINAL=(COL_NP, "last"))
    )

    np_validos = pd.to_numeric(
        np_kpi["NP_FINAL"],
        errors="coerce"
    )

    np_exitosos = np_validos[np_validos > 0]

    p50_np = (
        np.nanpercentile(np_exitosos, 50)
        if len(np_exitosos) > 0
        else 0
    )

    pozos_totales = term_f[COL_POZO].nunique()

    fracaso_pct = (
        100 * pozos_sin_exito / pozos_totales
        if pozos_totales > 0
        else 0
    )

    # =========================
    # KPI CARDS
    # =========================

    st.markdown("""
    <div style="
    background-color:#F8F9FA;
    border:1px solid #D6DBDF;
    border-radius:10px;
    padding:12px;
    "
    </div>
    """, unsafe_allow_html=True)

    m1, m2, m3, m4, m5 = st.columns(5)

    with m1:
        kpi_card(
            "Pozos terminados",
            f"{pozos_totales:,.0f}",
            "",
            #"#1F2937"
            "#1F77B4"
        )

    with m2:
        kpi_card(
            "Qoi promedio",
            f"{qoi_validos.mean():,.1f}",
            "bpd",
            #"#1F2937"
            "#1F77B4"
        )

    with m3:
        kpi_card(
            "P50 Qoi",
            f"{p50_qoi:,.1f}",
            "bpd",
            #"#1F2937"
            "#1F77B4"
        )

    with m4:
        kpi_card(
            "P50 Np",
            f"{p50_np:,.1f}",
            "mbl",
            #"#1F2937"
            "#1F77B4"
        )

    with m5:
        kpi_card(
            "Sin Éxito",
            f"{fracaso_pct:.1f}",
            f"% | {pozos_sin_exito} pozos",
            #"#B91C1C"
            "#1F77B4"
        )

    term_f = term_f.sort_values([col_anio, COL_POZO])

    term_f["POZO_CAMP"] = (
        term_f[col_anio].astype(int).astype(str)
        + " | "
        + term_f[COL_POZO].astype(str)
    )

    # =========================
    # 1. QOI PROGRAMADO VS QOI REAL
    # =========================
    fig1 = go.Figure()

    #fig1.add_trace(go.Bar(
    #    x=term_f["POZO_CAMP"],
    #    #x=term_f[COL_POZO],
    #    y=term_f[col_qoi_prog],
    #    name="Qo programa (bpd)",
    #    marker=dict(
    #        color="#1F4E79",
    #        line=dict(color="#0B1F33", width=1.5)
    #    ),
    #    opacity=0.88,
    #    text=term_f[col_qoi_prog].round(1),
    #    textposition="outside"
    #))

    fig1.add_trace(go.Bar(
        x=term_f["POZO_CAMP"],
        #x=term_f[COL_POZO],
        y=term_f[col_qoi],
        name="Qoi real (bpd)",
        marker=dict(
            color="#00A65A",
            line=dict(color="#006B3A", width=1.5)
        ),
        opacity=0.95,
        text=term_f[col_qoi].round(1),
        textposition="outside"
    ))
    
    fig1.update_layout(
        height=600,
        title="<b>Qoi por pozo (bpd)</b>",
        xaxis=dict(
        tickangle=-75,
        categoryorder="array",
        categoryarray=term_f["POZO_CAMP"]
        ),
        xaxis_title="Terminación",
        yaxis_title="Qoi (bpd)",
        barmode="group",
        #height=560,
        template="plotly_white",
        bargap=0.22,
        bargroupgap=0.08,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="right",
            x=1
        ),
        font=dict(
            size=14,
            color="black",
            family="Arial Black"
            ),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig1.update_xaxes(
        tickangle=-45,
        showline=True,
        linewidth=1,
        tickfont=dict(
        size=11,
        color="black",
        family="Tahoma"
        ),
        linecolor="black"
    )

    fig1.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        tickfont=dict(
        size=12,
        color="black",
        family="Arial Black"
        ),
        linecolor="black"
    )

    st.plotly_chart(fig1, use_container_width=True)

    # =========================
    # 2. QOI PROMEDIO Y NÚMERO DE POZOS POR CAMPAÑA (Grafico 2)
    # =========================
    resumen_anio = term_f.groupby(col_anio, as_index=False).agg(
        QOI_PROM=(col_qoi, "mean"),
        POZOS=(COL_POZO, "nunique")
    )

    fig2 = make_subplots(specs=[[{"secondary_y": True}]])

    fig2.add_trace(
    go.Bar(
        x=resumen_anio[col_anio],
        y=resumen_anio["QOI_PROM"],
        name="Qoi real promedio",

        marker=dict(
            color="#14A1FF",
            line=dict(color="#000000", width=1.5)
        ),

        text=resumen_anio["QOI_PROM"].round(1),

        textposition="outside",

        textfont=dict(
            size=13,
            color="#000000",
            family="Tahoma"
        ),

        opacity=0.65
    ),
    secondary_y=False
    )

    #fig2.add_trace(
    #    go.Scatter(
    #        x=resumen_anio[col_anio],
    #        y=resumen_anio["POZOS"],
    #        mode="lines+markers+text",
    #        name="Número de pozos",
    #        line=dict(color="#d62728", width=2),
    #        marker=dict(
    #            size=10,
    #            color="#d62728",
    #            line=dict(color="white", width=1)
    #        ),
    #        text=resumen_anio["POZOS"],
    #        textposition="bottom center"
    #    ),
    #    secondary_y=True
    #)

    fig2.update_layout(
        title="<b>Qoi promedio y pozos por campaña</b>",
        height=520,
        font=dict(
            size=14,
            color="black",
            family="Arial Black"
            ),
        template="plotly_white",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.15,
            xanchor="center",
            x=0.5
        ),
        #font=dict(size=13),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    for x, y, p in zip(
        resumen_anio[col_anio],
        resumen_anio["QOI_PROM"],
        resumen_anio["POZOS"]
    ):

        fig2.add_annotation(
            x=x,
            y=y * 0.05,   # posición abajo dentro barra

            text=f"<b>{p} pozos</b>",

            showarrow=False,

            font=dict(
                size=12,
                color="black",
                family="Arial Black"
            )
        )

    fig2.update_xaxes(
        title_text="Campaña",
        #dtick=1,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
        size=12,
        color="black",
        family="Arial Black"
        ),

    )

    fig2.update_yaxes(
        title_text="Qoi promedio (bpd)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
        size=12,
        color="black",
        family="Arial Black"
        ),
    )

    fig2.update_yaxes(
        title_text="Número de pozos",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(
        size=12,
        color="black",
        family="Arial Black"
        ),
    )

    #st.plotly_chart(fig2, use_container_width=True)

    colg1, colg2 = st.columns(2)

    with colg1:
        st.plotly_chart(fig2, use_container_width=True)

    with colg2:

        # =========================
        # 3. BOXPLOT QOI POR CAMPAÑA
        # =========================
        # =========================
        # 3. BOXPLOT QOI POR CAMPAÑA + TOTAL
        # =========================

        term_qoi_box = term_f.copy()

        term_qoi_box[col_qoi] = pd.to_numeric(
            term_qoi_box[col_qoi],
            errors="coerce"
        )

        term_qoi_box = term_qoi_box[
            term_qoi_box[col_qoi].notna() &
            (term_qoi_box[col_qoi] > 0)
        ].copy()

        term_qoi_box["ANIO_BOX"] = term_qoi_box[col_anio].astype(int).astype(str)

        term_qoi_total = term_qoi_box.copy()
        term_qoi_total["ANIO_BOX"] = "TOTAL"

        term_qoi_box = pd.concat(
            [term_qoi_box, term_qoi_total],
            ignore_index=True
        )

        orden_box_qoi = (
            sorted(
                term_qoi_box.loc[
                    term_qoi_box["ANIO_BOX"] != "TOTAL",
                    "ANIO_BOX"
                ].dropna().astype(str).unique().tolist()
            )
            + ["TOTAL"]
        )

        fig3 = px.box(
            term_qoi_box,
            x="ANIO_BOX",
            y=col_qoi,
            points="all",
            hover_name=COL_POZO,
            title="<b>Modelo estadístico Qoi por campaña</b>",
            template="plotly_white",
            category_orders={
                "ANIO_BOX": orden_box_qoi
            }
        )
        
        #Color Cajas
        fig3.update_traces(
            marker=dict(
                color="#30E460",
                size=7,
                opacity=0.65,
                line=dict(color="black", width=1)
            ),
            line=dict(color="#006B3A", width=1),
            fillcolor="rgba(0,166,90,0.25)"
        )

        #medianas = term_f.groupby(col_anio, as_index=False)[col_qoi].median()
        medianas = term_qoi_box.groupby("ANIO_BOX", as_index=False)[col_qoi].median()

        fig3.add_trace(go.Scatter(
            x=medianas["ANIO_BOX"],
            y=medianas[col_qoi],
            mode="text",
            text=medianas[col_qoi].round(1),
            textposition="top center",
            textfont=dict(
                size=10,
                color="black"
            ),
            name="Mediana",
            showlegend=False
        ))

        fig3.update_layout(
            height=520,
            xaxis_title="Campaña",
            yaxis_title="Qoi por campaña (bpd)",
            font=dict(
            size=14,
            color="black",
            family="Arial Black"
            ),
            plot_bgcolor="white",
            paper_bgcolor="white"
        )

        fig3.update_xaxes(
            dtick=1,
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
            ),
        )

        fig3.update_yaxes(
            showgrid=True,
            gridcolor="#EAECEE",
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
            ),
        )

        #st.plotly_chart(fig3, use_container_width=True)

        st.plotly_chart(fig3, use_container_width=True)

        # =========================
    # 4. GASTO INICIAL VS NP POR POZO
    # =========================

    st.markdown("<div class='section-title'>Análisis de producción acumulada por campaña</div>", unsafe_allow_html=True)

    # Base de producción con acumuladas calculadas
    #df_prod_term = calcular_columnas_produccion(df.copy())
    df_prod_term = prod = load_prod_calc().copy()

    # =========================
    # FILTRO DE TIEMPO PARA NP
    # =========================
    c_np1, c_np2 = st.columns([1, 3])

    with c_np1:
        meses_np = st.selectbox(
            "Np acumulada a:",
            ["Total", "12 meses", "36 meses", "60 meses"],
            index=0,
            key="filtro_np_meses_term"
        )

    df_prod_term = df_prod_term.sort_values([COL_POZO, COL_FECHA]).copy()

    # Mes normalizado por pozo: 1, 2, 3, ...
    df_prod_term["MES_PROD_TERM"] = (
        df_prod_term
        .groupby(COL_POZO)
        .cumcount() + 1
    )

    if meses_np == "12 meses":
        df_prod_np = df_prod_term[df_prod_term["MES_PROD_TERM"] <= 12].copy()
        nombre_np = "Np a 12 meses"

    elif meses_np == "36 meses":
        df_prod_np = df_prod_term[df_prod_term["MES_PROD_TERM"] <= 36].copy()
        nombre_np = "Np a 36 meses"

    elif meses_np == "60 meses":
        df_prod_np = df_prod_term[df_prod_term["MES_PROD_TERM"] <= 60].copy()
        nombre_np = "Np a 60 meses"

    else:
        df_prod_np = df_prod_term.copy()
        nombre_np = "Np (mb)"

    # Np acumulada al periodo seleccionado
    np_pozo = (
        df_prod_np
        .sort_values([COL_POZO, COL_FECHA])
        .groupby(COL_POZO, as_index=False)
        .agg(
            NP_FINAL=(COL_NP, "last")
        )
    )
    # Base de producción con acumuladas calculadas
    #df_prod_term = calcular_columnas_produccion(df.copy())

    # Última Np de cada pozo
    #np_pozo = (
    #    df_prod_term
    #    .sort_values([COL_POZO, COL_FECHA])
    #    .groupby(COL_POZO, as_index=False)
    #    .agg(
    #        NP_FINAL=(COL_NP, "last")
    #    )
    #)

    # Unir Np con los pozos filtrados de TERM
    term_np = term_f.merge(
        np_pozo,
        on=COL_POZO,
        how="left"
    )

    term_np["NP_FINAL"] = pd.to_numeric(term_np["NP_FINAL"], errors="coerce").fillna(0)

    term_np = term_np.sort_values([col_anio, COL_POZO])

    term_np["POZO_CAMP"] = (
        term_np[col_anio].astype(int).astype(str)
        + " | "
        + term_np[COL_POZO].astype(str)
    )

    # =========================
    # 4.1 GASTO INICIAL Y NP FINAL POR POZO
    # =========================

    # =========================

    # 4.1 GASTO INICIAL Y NP POR POZO / TIEMPO
    # =========================

    modo_fig4 = st.radio(
        "Vista gráfico Qoi / Np",
        [
            "Qoi y Np en barras",
            "Solo Np en scatter"
        ],
        horizontal=True,
        key="modo_fig4_np"
    )

        # =====================================================
    # POZOS ADICIONALES DESDE TABLA_PROD PARA SCATTER NP
    # =====================================================

    # Pozos de producción filtrados por el yacimiento seleccionado en TERM
    df_prod_yac_extra = df_prod_term.copy()

    if yac_sel:
        df_prod_yac_extra = df_prod_yac_extra[
            df_prod_yac_extra[COL_YAC].astype(str).isin(yac_sel)
        ].copy()

    pozos_term_actuales = term_f[COL_POZO].dropna().astype(str).unique().tolist()

    pozos_prod_extra = sorted(
        df_prod_yac_extra[COL_POZO]
        .dropna()
        .astype(str)
        .unique()
    )

    pozos_extra_sel = st.multiselect(
        "Agregar pozos adicionales desde producción",
        options=[p for p in pozos_prod_extra if p not in pozos_term_actuales],
        default=[],
        key="pozos_extra_np_scatter_term"
    )

    if modo_fig4 == "Qoi y Np en barras":

        fig4 = make_subplots(specs=[[{"secondary_y": True}]])

        fig4.add_trace(
            go.Bar(
                x=term_np["POZO_CAMP"],
                y=term_np[col_qoi],
                name="Qoi (bpd)",
                marker=dict(
                    color="#00A65A",
                    line=dict(color="#000000", width=1.5)
                ),
                text=term_np[col_qoi].round(1),
                textposition="outside",
                textfont=dict(
                    size=12,
                    color="black",
                    family="Tahoma"
                ),
                opacity=0.80
            ),
            secondary_y=False
        )

        fig4.add_trace(
        go.Scatter(
            x=term_np["POZO_CAMP"],
            y=term_np["NP_FINAL"],

            name=nombre_np,

            mode="lines+markers+text",

            line=dict(
                color="#1F4E79",
                width=3
            ),

            marker=dict(
                size=9,
                color="#1F4E79",
                line=dict(
                    color="white",
                    width=1
                )
            ),

            text=term_np["NP_FINAL"].round(1),

            textposition="top center",

            textfont=dict(
                size=11,
                color="black",
                family="Tahoma"
            )
            ),
            secondary_y=True
        )

        fig4.update_layout(
            title=f"<b>Gasto inicial y {nombre_np} por pozo</b>",
            xaxis=dict(
                tickangle=-75,
                categoryorder="array",
                categoryarray=term_np["POZO_CAMP"]
            ),
            height=650,
            template="plotly_white",
            barmode="group",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.12,
                xanchor="center",
                x=0.5
            ),
            font=dict(
                size=14,
                color="black",
                family="Arial Black"
            ),
            plot_bgcolor="white",
            paper_bgcolor="white"
        )

        fig4.update_xaxes(
            title_text="Campaña | Terminación",
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
                size=11,
                color="black",
                family="Tahoma"
            )
        )

        fig4.update_yaxes(
            title_text="Qoi (bpd)",
            secondary_y=False,
            showgrid=True,
            gridcolor="#EAECEE",
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
                size=12,
                color="black",
                family="Arial Black"
            )
        )

        fig4.update_yaxes(
            title_text=f"{nombre_np}",
            secondary_y=True,
            showgrid=False,
            tickfont=dict(
                size=12,
                color="black",
                family="Arial Black"
            )
        )

        st.plotly_chart(fig4, use_container_width=True)

    else:

        # Pozos TERM + pozos adicionales seleccionados desde producción
        pozos_term_np = term_np[COL_POZO].dropna().astype(str).unique().tolist()

        pozos_scatter_np = list(
            dict.fromkeys(
                pozos_term_np + pozos_extra_sel
            )
        )

        df_scatter_np = df_prod_np[
            df_prod_np[COL_POZO].astype(str).isin(pozos_scatter_np)
        ].copy()


        #################
        # Agregar año/campaña para pozos TERM
        df_scatter_np = df_scatter_np.merge(
            term_np[[COL_POZO, col_anio]].drop_duplicates(),
            on=COL_POZO,
            how="left"
        )

        # Los pozos adicionales no tienen campaña TERM
        df_scatter_np[col_anio] = df_scatter_np[col_anio].fillna("Extra PROD")

        df_scatter_np["TIPO_POZO"] = np.where(
        df_scatter_np[col_anio] == "Extra PROD",
        "Extra PROD",
        "TERM"
        )

        df_scatter_np["POZO_LEYENDA"] = np.where(
            df_scatter_np[col_anio].astype(str) == "Extra PROD",
            df_scatter_np[COL_POZO].astype(str) + " | Extra PROD",
            df_scatter_np[COL_POZO].astype(str) + " | " + df_scatter_np[col_anio].astype(str)
        )

        fig4 = px.scatter(
            df_scatter_np,
            x="MES_PROD_TERM",
            y=COL_NP,
            color="TIPO_POZO",
            symbol=COL_POZO,
            hover_name=COL_POZO,
            hover_data={
                col_anio: True,
                "MES_PROD_TERM": True,
                COL_NP: ":,.1f"
            },
            color_discrete_map={
                "TERM": "#FF0000",       # pozos del filtro inicial: rojo
                "Extra PROD": "#000000"  # pozos adicionales: negro
            },
            title=f"<b>Comportamiento de {nombre_np} por tiempo de producción</b>",
            template="plotly_white"
        )   

        for trace in fig4.data:

            if "Extra PROD" in trace.name:

                trace.line.color = "#000000"

            else:

                trace.line.color = "#FF0000"

        fig4.update_traces(
            mode="lines",
            line=dict(width=2)
        )

        fig4.update_layout(
            height=560,
            legend_title_text="Pozo",
            font=dict(
                size=14,
                color="black",
                family="Arial Black"
            ),
            plot_bgcolor="white",
            paper_bgcolor="white"
        )

        fig4.update_xaxes(
            title_text="Tiempo de producción, meses",
            dtick=6,
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
                size=12,
                color="black",
                family="Arial Black"
            )
        )

        fig4.update_yaxes(
            title_text=f"{nombre_np}",
            showgrid=True,
            gridcolor="#EAECEE",
            showline=True,
            linewidth=1,
            linecolor="black",
            tickfont=dict(
                size=12,
                color="black",
                family="Arial Black"
            )
        )

        st.plotly_chart(fig4, use_container_width=True)

    # =========================
    # 4.2 NP PROMEDIO Y NÚMERO DE POZOS POR CAMPAÑA
    # =========================

    #Aqui debo corregir las terminaciones
    resumen_np = term_np.groupby(col_anio, as_index=False).agg(
        NP_PROM=("NP_FINAL", "mean"),
        POZOS=(COL_POZO, "nunique")
    )

    fig5 = go.Figure()

    # =========================
    # 5. BOXPLOT NP RMA ERROR
    # =========================

    #medianas_np = term_np.groupby("ANIO_BOX", as_index=False)["NP_FINAL"].median()
    medianas_np = term_np.groupby(col_anio, as_index=False)["NP_FINAL"].median()

    resumen_np = term_np.groupby(col_anio, as_index=False).agg(
    NP_PROM=("NP_FINAL", "mean"),
    POZOS=(COL_POZO, "nunique")
    )

    # =========================
    # 4.2 MEJOR DISTRIBUCIÓN AJUSTADA NP - TODOS LOS POZOS
    # =========================

    term_np_dist = term_np.copy()

    term_np_dist["NP_FINAL"] = pd.to_numeric(
        term_np_dist["NP_FINAL"],
        errors="coerce"
    )

    term_np_dist = term_np_dist[
        term_np_dist["NP_FINAL"].notna() &
        (term_np_dist["NP_FINAL"] > 0)
    ].copy()

    datos = term_np_dist["NP_FINAL"].dropna().values.astype(float)

    fig5 = go.Figure()

    if len(datos) >= 3:

        try:
            from scipy import stats

            distribuciones = {
                "Normal": stats.norm,
                "Lognormal": stats.lognorm,
                "Gamma": stats.gamma,
                "Weibull": stats.weibull_min,
                "Exponencial": stats.expon
            }

            resultados = []

            for nombre, dist in distribuciones.items():

                try:
                    # Para distribuciones positivas se fija loc=0
                    if nombre in ["Lognormal", "Gamma", "Weibull", "Exponencial"]:
                        params = dist.fit(datos, floc=0)
                    else:
                        params = dist.fit(datos)

                    pdf_vals = dist.pdf(datos, *params)
                    pdf_vals = np.where(pdf_vals <= 0, 1e-12, pdf_vals)

                    log_likelihood = np.sum(np.log(pdf_vals))
                    k = len(params)
                    n = len(datos)

                    aic = 2 * k - 2 * log_likelihood
                    bic = k * np.log(n) - 2 * log_likelihood

                    ks_stat, ks_pvalue = stats.kstest(
                        datos,
                        dist.cdf,
                        args=params
                    )

                    resultados.append({
                        "Distribución": nombre,
                        "Dist": dist,
                        "Params": params,
                        "AIC": aic,
                        "BIC": bic,
                        "KS": ks_stat,
                        "PValue": ks_pvalue
                    })

                except Exception:
                    continue

            if len(resultados) == 0:
                raise ValueError("No se pudo ajustar ninguna distribución.")

            resultados_df = pd.DataFrame(resultados).sort_values("AIC")
            mejor = resultados_df.iloc[0]

            mejor_nombre = mejor["Distribución"]
            mejor_dist = mejor["Dist"]
            mejor_params = mejor["Params"]

            # Histograma normalizado
            fig5.add_trace(go.Histogram(
                x=datos,
                histnorm="probability density",
                nbinsx=15,
                name="Datos observados",
                opacity=0.55,
                marker=dict(
                    color="#F4B183",
                    line=dict(color="black", width=1)
                )
            ))

            # Curva de mejor ajuste
            x_grid = np.linspace(
                datos.min() * 0.90,
                datos.max() * 1.10,
                400
            )

            x_grid = x_grid[x_grid > 0]

            y_fit = mejor_dist.pdf(x_grid, *mejor_params)

            fig5.add_trace(go.Scatter(
                x=x_grid,
                y=y_fit,
                mode="lines",
                name=f"Mejor ajuste: {mejor_nombre}",
                line=dict(
                    color="#C55A11",
                    width=4
                )
            ))

            # Estadísticos
            p10 = np.percentile(datos, 10)
            p50 = np.percentile(datos, 50)
            p90 = np.percentile(datos, 90)
            media = np.mean(datos)

            for valor, nombre_linea, color_linea in [
                (p10, "P10", "#1F77B4"),
                (p50, "P50", "#000000"),
                (p90, "P90", "#2CA02C"),
                #(media, "Media", "#D62728")
            ]:
                fig5.add_vline(
                    x=valor,
                    line_width=2,
                    line_dash="dash",
                    line_color=color_linea,
                    annotation_text=f"{nombre_linea}: {valor:,.1f}",
                    annotation_position="top"
                )

            fig5.update_layout(
                title=(
                    f"<b>Mejor distribución ajustada de {nombre_np}</b><br>"
                    f"<sup>Distribución seleccionada: {mejor_nombre} | "
                    f"AIC: {mejor['AIC']:.1f} | KS: {mejor['KS']:.3f}</sup>"
                ),
                height=520,
                template="plotly_white",
                xaxis_title=f"{nombre_np}",
                yaxis_title="Densidad probabilística",
                showlegend=True,
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.05,
                    xanchor="center",
                    x=0.5
                ),
                font=dict(
                    size=14,
                    color="black",
                    family="Arial Black"
                ),
                plot_bgcolor="white",
                paper_bgcolor="white",
                bargap=0.05
            )

        except Exception as e:

            st.warning(f"No se pudo ajustar la distribución: {e}")

            fig5.add_trace(go.Histogram(
                x=datos,
                nbinsx=15,
                name="Datos observados",
                marker=dict(
                    color="#F4B183",
                    line=dict(color="black", width=1)
                )
            ))

            fig5.update_layout(
                title=f"<b>Histograma de {nombre_np}</b>",
                height=520,
                template="plotly_white",
                xaxis_title=f"{nombre_np}",
                yaxis_title="Frecuencia de pozos",
                font=dict(
                    size=14,
                    color="black",
                    family="Arial Black"
                ),
                plot_bgcolor="white",
                paper_bgcolor="white"
            )

    else:

        fig5.add_annotation(
            text="No hay suficientes datos para ajustar una distribución.",
            x=0.5,
            y=0.5,
            showarrow=False,
            xref="paper",
            yref="paper",
            font=dict(size=16, color="black")
        )

        fig5.update_layout(
            title=f"<b>Distribución de {nombre_np}</b>",
            height=520,
            template="plotly_white"
        )

    fig5.update_xaxes(
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig5.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )
    # =========================
    # 4.3 BOXPLOT NP POR CAMPAÑA
    # =========================

    # =====================================================
    # AGREGAR POZOS EXTRA PROD SOLO AL BOXPLOT / VIOLIN NP
    # =====================================================
    extra_np_box = np_pozo[
        np_pozo[COL_POZO].astype(str).isin(pozos_extra_sel)
    ].copy()

    extra_np_box[col_anio] = "Extra PROD"
    extra_np_box[col_qoi] = np.nan

    extra_np_box = extra_np_box.rename(
        columns={
            "NP_FINAL": "NP_FINAL"
        }
    )

    metrica_box = st.radio(
        "Variable del modelo estadístico por campaña / total filtrado",
        ["Np", "EUR", "Np y EUR"],
        horizontal=True,
        key="term_metrica_box_np_eur"
    )
    nombre_box = nombre_np if metrica_box == "Np" else "EUR (mb)"
    if metrica_box == "Np y EUR":
        nombre_box = "Volumen (mb)"

    # Base original: campañas + pozos extra
    term_np_box = pd.concat(
        [
            term_np[[COL_POZO, col_anio, "NP_FINAL"]],
            extra_np_box[[COL_POZO, col_anio, "NP_FINAL"]]
        ],
        ignore_index=True
    )

    # EUR usa Np total y reserva por terminacion, ambas en mb.
    term_np_box["VALOR_BOX"] = term_np_box["NP_FINAL"]
    if metrica_box in ["EUR", "Np y EUR"]:
        np_total_box = (
            df_prod_term.sort_values([COL_POZO, COL_FECHA])
            .groupby(COL_POZO)[COL_NP].last()
        )
        reserva_box = pd.Series(dtype=float)
        if "RESERVA (MB)" in term.columns:
            reservas_term = term[[COL_POZO, "RESERVA (MB)"]].copy()
            reservas_term["RESERVA (MB)"] = pd.to_numeric(
                reservas_term["RESERVA (MB)"], errors="coerce"
            )
            reserva_box = reservas_term.groupby(COL_POZO)["RESERVA (MB)"].last()
        else:
            st.warning("TERM no contiene la columna Reserva (mb); EUR mostrará solo la Np total.")
        term_np_box["VALOR_BOX"] = (
            pd.to_numeric(term_np_box[COL_POZO].map(np_total_box), errors="coerce").fillna(0)
            + term_np_box[COL_POZO].map(reserva_box).fillna(0)
        )
        st.caption("EUR = Np total + Reserva (mb) por pozo. Sin reserva se conserva la Np total. El filtro de meses aplica solo a Np.")

    if metrica_box == "Np y EUR":
        box_np = term_np_box.copy()
        box_np["VALOR_BOX"] = box_np["NP_FINAL"]
        box_np["VARIABLE"] = "Np"
        term_np_box["VARIABLE"] = "EUR"
        term_np_box = pd.concat([box_np, term_np_box], ignore_index=True)

    term_np_box["VALOR_BOX"] = pd.to_numeric(
        term_np_box["VALOR_BOX"],
        errors="coerce"
    )

    term_np_box = term_np_box[
        term_np_box["VALOR_BOX"].notna() &
        (term_np_box["VALOR_BOX"] > 0)
    ].copy()

    # Convertir año a texto
    term_np_box["ANIO_BOX"] = term_np_box[col_anio].astype(str)

    # Crear TOTAL con todas las muestras filtradas
    term_np_total = term_np_box.copy()
    term_np_total["ANIO_BOX"] = "TOTAL"

    # Unir campañas + TOTAL
    term_np_box = pd.concat(
        [term_np_box, term_np_total],
        ignore_index=True
    )

    orden_box_np = (
        sorted(
            term_np_box.loc[
                term_np_box["ANIO_BOX"] != "TOTAL",
                "ANIO_BOX"
            ].dropna().astype(str).unique().tolist()
        )
        + ["TOTAL"]
    )

    if metrica_box == "Np y EUR":
        fig6 = px.box(
            term_np_box,
            x="ANIO_BOX",
            y="VALOR_BOX",
            color="VARIABLE",
            points="all",
            hover_name=COL_POZO,
            title="<b>Modelo estadístico Np y EUR por campaña / total filtrado</b>",
            labels={"VALOR_BOX": nombre_box, "VARIABLE": "Variable"},
            template="plotly_white",
            category_orders={"ANIO_BOX": orden_box_np, "VARIABLE": ["Np", "EUR"]},
            color_discrete_map={"Np": "#C55A11", "EUR": "#1F77B4"}
        )
        fig6.update_traces(
            boxmean=True,
            marker=dict(size=7, opacity=0.65),
            selector=dict(type="box")
        )
        fig6.update_layout(boxmode="group")
    else:
        fig6 = px.box(
            term_np_box,
            x="ANIO_BOX",
            y="VALOR_BOX",
            points="all",
            hover_name=COL_POZO,
            title=f"<b>Modelo estadístico {metrica_box} por campaña / total filtrado</b>",
            labels={"VALOR_BOX": nombre_box},
            template="plotly_white",
            category_orders={
                "ANIO_BOX": orden_box_np
            }
        )

        promedios_np = (
            term_np_box
            .groupby("ANIO_BOX", as_index=False)["VALOR_BOX"]
            .mean()
        )

        fig6.add_trace(
            go.Scatter(
            x=promedios_np["ANIO_BOX"],
            y=promedios_np["VALOR_BOX"],
            mode="markers+text",
            text=promedios_np["VALOR_BOX"].round(1),
            textposition="top center",
            textfont=dict(
                size=10,
                color="blue"
            ),
            marker=dict(
                symbol="square",
                size=8,
                color="blue",
                line=dict(color="black", width=1)
            ),
            name="Promedio",
            )
        )

        fig6.update_traces(
            marker=dict(
                color="#F4B183",
                size=7,
                opacity=0.65,
                line=dict(color="black", width=1)
            ),
            line=dict(color="#C55A11", width=1),
            fillcolor="rgba(244,177,131,0.35)",
            selector=dict(type="box")
        )

        #medianas_np = term_np.groupby(col_anio, as_index=False)["VALOR_BOX"].median()
        medianas_np = term_np_box.groupby("ANIO_BOX", as_index=False)["VALOR_BOX"].median()

        fig6.add_trace(go.Scatter(
            x=medianas_np["ANIO_BOX"],
            y=medianas_np["VALOR_BOX"],
            mode="text",
            text=medianas_np["VALOR_BOX"].round(1),
            textposition="top center",
            textfont=dict(
                size=10,
                color="black"
            ),
            name="Mediana",
            showlegend=False
        ))

    fig6.update_layout(
        height=520,
        xaxis_title="Campaña",
        yaxis_title=nombre_box,
        #yaxis_title="Producción Acumulada (mbl)",
        font=dict(
            size=14,
            color="black",
            family="Arial Black"
        ),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig6.update_xaxes(
        dtick=1,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    fig6.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(
            size=12,
            color="black",
            family="Arial Black"
        )
    )

    colnp1, colnp2 = st.columns(2)

    with colnp1:
        st.plotly_chart(fig5, use_container_width=True)

    with colnp2:
        st.plotly_chart(fig6, use_container_width=True)
        
    # =========================
    # MAPA DE BURBUJAS FILTRADO CON TERM
    # =========================
    #st.markdown("<div class='section-title'>Mapa de pozos seleccionados en TERM</div>", unsafe_allow_html=True)

    pozos_term = term_f[COL_POZO].dropna().astype(str).unique().tolist()

    df_mapa_term = df.copy()
    df_coord_term = df_coord.copy()
    #df_mapa_term = df[df[COL_POZO].astype(str).isin(pozos_term)].copy()
    #df_coord_term = df_coord[df_coord[COL_POZO].astype(str).isin(pozos_term)].copy()

    if df_coord_term.empty:
        st.warning("Los pozos seleccionados en TERM no tienen coordenadas en Coord.")
    else:
        mapa_burbujas(
            df_mapa_term,
            df_coord_term,
            forzar_campanas_global=True
        )

@st.cache_data(show_spinner="Calculando producción total del campo...")
def preparar_resumen_campo(df_base: pd.DataFrame):
    prod = df_base.copy()
    prod = prod.sort_values([COL_FECHA, COL_YAC, COL_POZO]).copy()
    prod[COL_FECHA] = pd.to_datetime(prod[COL_FECHA], errors="coerce")
    prod = prod.dropna(subset=[COL_FECHA, COL_POZO]).copy()
    for col in [COL_ACEITE, COL_AGUA, COL_GAS, COL_INY]:
        prod[col] = pd.to_numeric(prod[col], errors="coerce").fillna(0)

    # Los valores de la tabla son volúmenes mensuales. Primero se agregan y
    # convierten; el gasto se obtiene después con los días calendario del mes.
    prod[COL_ACEITE_BBL] = prod[COL_ACEITE] * 6.2898
    prod[COL_AGUA_BBL] = prod[COL_AGUA] * 6.2898
    prod[COL_INY_BBL] = prod[COL_INY] * 6.2898
    prod[COL_GAS_PC] = prod[COL_GAS] * 35.32
    prod["DIAS_MES"] = prod[COL_FECHA].dt.days_in_month

    prod["TERMINACION_ACTIVA_FLAG"] = (
        (prod[COL_ACEITE] > 0) | (prod[COL_AGUA] > 0) | (prod[COL_GAS] > 0)
    )
    if COL_POZO_FISICO in prod.columns:
        pozo_fisico = prod[COL_POZO_FISICO].astype(str).str.strip()
        pozo_fisico = pozo_fisico.where(
            ~pozo_fisico.str.upper().isin(["", "NAN", "NONE"]),
            prod[COL_POZO].astype(str).str.strip()
        )
    else:
        pozo_fisico = prod[COL_POZO].astype(str).str.strip()
    prod["POZO_FISICO_CAMPO"] = pozo_fisico
    prod["POZO_FISICO_ACTIVO"] = prod["POZO_FISICO_CAMPO"].where(prod["TERMINACION_ACTIVA_FLAG"])
    prod["TERMINACION_ACTIVA"] = prod[COL_POZO].astype(str).where(prod["TERMINACION_ACTIVA_FLAG"])

    def calcular_gastos_y_relaciones(resumen):
        resumen = resumen.copy()
        dias = pd.to_numeric(resumen["DIAS_MES"], errors="coerce").replace(0, np.nan)
        resumen["QO_TOTAL"] = (resumen["ACEITE_BBL"] / dias).fillna(0)
        resumen["QW_TOTAL"] = (resumen["AGUA_BBL"] / dias).fillna(0)
        resumen["QIN_TOTAL"] = (resumen["INY_BBL"] / dias).fillna(0)
        resumen["QG_PCD_TOTAL"] = (resumen["GAS_PC"] / dias).fillna(0)
        resumen["QG_TOTAL"] = resumen["QG_PCD_TOTAL"] / 1000.0
        resumen["RGA_TOTAL"] = np.where(
            resumen["QO_TOTAL"] > 0,
            resumen["QG_PCD_TOTAL"] / resumen["QO_TOTAL"], 0
        )
        resumen["WC_TOTAL"] = np.where(
            (resumen["QO_TOTAL"] + resumen["QW_TOTAL"]) > 0,
            resumen["QW_TOTAL"] / (resumen["QO_TOTAL"] + resumen["QW_TOTAL"]) * 100, 0
        )
        return resumen

    # =========================
    # TOTAL CAMPO
    # =========================
    total = (
        prod.groupby(COL_FECHA, as_index=False)
        .agg(
            DIAS_MES=("DIAS_MES", "first"),
            ACEITE_BBL=(COL_ACEITE_BBL, "sum"),
            AGUA_BBL=(COL_AGUA_BBL, "sum"),
            INY_BBL=(COL_INY_BBL, "sum"),
            GAS_PC=(COL_GAS_PC, "sum"),
            POZOS_ACTIVOS=("POZO_FISICO_ACTIVO", "nunique"),
            TERMINACIONES_ACTIVAS=("TERMINACION_ACTIVA", "nunique")
        )
        .sort_values(COL_FECHA)
    )
    total = calcular_gastos_y_relaciones(total)

    total["NP_TOTAL"] = total["ACEITE_BBL"].cumsum() / 1000
    total["WP_TOTAL"] = total["AGUA_BBL"].cumsum() / 1000
    total["GP_TOTAL"] = total["GAS_PC"].cumsum() / 1_000_000

    # =========================
    # POR YACIMIENTO
    # =========================
    yac = (
        prod.groupby([COL_FECHA, COL_YAC], as_index=False)
        .agg(
            DIAS_MES=("DIAS_MES", "first"),
            ACEITE_BBL=(COL_ACEITE_BBL, "sum"),
            AGUA_BBL=(COL_AGUA_BBL, "sum"),
            INY_BBL=(COL_INY_BBL, "sum"),
            GAS_PC=(COL_GAS_PC, "sum"),
            POZOS_ACTIVOS=("POZO_FISICO_ACTIVO", "nunique"),
            TERMINACIONES_ACTIVAS=("TERMINACION_ACTIVA", "nunique"),
            POZOS_ACTIVOS_SET=("POZO_FISICO_ACTIVO", lambda s: frozenset(s.dropna().astype(str))),
            TERMINACIONES_ACTIVAS_SET=("TERMINACION_ACTIVA", lambda s: frozenset(s.dropna().astype(str)))
        )
        .sort_values([COL_YAC, COL_FECHA])
    )
    yac = calcular_gastos_y_relaciones(yac)

    yac["NP_TOTAL"] = yac.groupby(COL_YAC)["ACEITE_BBL"].cumsum() / 1000
    yac["WP_TOTAL"] = yac.groupby(COL_YAC)["AGUA_BBL"].cumsum() / 1000
    yac["GP_TOTAL"] = yac.groupby(COL_YAC)["GAS_PC"].cumsum() / 1_000_000

    return total, yac

def produccion_total_campo():

    st.markdown(
        "<div class='section-title'>Producción total del campo / por yacimiento</div>",
        unsafe_allow_html=True
    )

    # Cálculo pesado cacheado
    total_all, yac_all = preparar_resumen_campo(df)

    # =========================
    # FILTRO YACIMIENTO
    # =========================
    yacs_disponibles = sorted(
        yac_all[COL_YAC].dropna().astype(str).unique()
    )

    yacs_sel = st.multiselect(
        "Yacimientos",
        yacs_disponibles,
        default=yacs_disponibles,
        key="filtro_yac_prod_total"
    )

    yac = yac_all.copy()

    if yacs_sel:
        yac = yac[
            yac[COL_YAC].astype(str).isin(yacs_sel)
        ].copy()

    if yac.empty:
        st.warning("No hay datos para los yacimientos seleccionados.")
        return

    # Recalcular total campo con los yacimientos seleccionados
    total = (
        yac.groupby(COL_FECHA, as_index=False)
        .agg(
            DIAS_MES=("DIAS_MES", "first"),
            ACEITE_BBL=("ACEITE_BBL", "sum"),
            AGUA_BBL=("AGUA_BBL", "sum"),
            INY_BBL=("INY_BBL", "sum"),
            GAS_PC=("GAS_PC", "sum"),
            POZOS_ACTIVOS_SET=("POZOS_ACTIVOS_SET", lambda sets: frozenset().union(*sets)),
            TERMINACIONES_ACTIVAS_SET=("TERMINACIONES_ACTIVAS_SET", lambda sets: frozenset().union(*sets))
        )
        .sort_values(COL_FECHA)
    )

    total["POZOS_ACTIVOS"] = total["POZOS_ACTIVOS_SET"].map(len)
    total["TERMINACIONES_ACTIVAS"] = total["TERMINACIONES_ACTIVAS_SET"].map(len)
    dias_total = pd.to_numeric(total["DIAS_MES"], errors="coerce").replace(0, np.nan)
    total["QO_TOTAL"] = (total["ACEITE_BBL"] / dias_total).fillna(0)
    total["QW_TOTAL"] = (total["AGUA_BBL"] / dias_total).fillna(0)
    total["QIN_TOTAL"] = (total["INY_BBL"] / dias_total).fillna(0)
    total["QG_PCD_TOTAL"] = (total["GAS_PC"] / dias_total).fillna(0)
    total["QG_TOTAL"] = total["QG_PCD_TOTAL"] / 1000.0

    total["RGA_TOTAL"] = np.where(
        total["QO_TOTAL"] > 0,
        total["QG_PCD_TOTAL"] / total["QO_TOTAL"],
        0
    )

    total["WC_TOTAL"] = np.where(
        (total["QO_TOTAL"] + total["QW_TOTAL"]) > 0,
        total["QW_TOTAL"] / (total["QO_TOTAL"] + total["QW_TOTAL"]) * 100,
        0
    )

    total["NP_TOTAL"] = total["ACEITE_BBL"].cumsum() / 1000
    total["WP_TOTAL"] = total["AGUA_BBL"].cumsum() / 1000
    total["GP_TOTAL"] = total["GAS_PC"].cumsum() / 1_000_000

    # =========================
    # KPI CARDS PRODUCCIÓN CAMPO
    # =========================

    total_kpi = total.sort_values(COL_FECHA).copy()

    # Último registro con producción real
    prod_total_kpi = (
        total_kpi["QO_TOTAL"].fillna(0) +
        total_kpi["QW_TOTAL"].fillna(0) +
        total_kpi["QG_TOTAL"].fillna(0)
    )

    total_kpi_prod = total_kpi[prod_total_kpi > 0].copy()

    if total_kpi_prod.empty:
        total_kpi_prod = total_kpi.copy()

    last_campo = total_kpi_prod.iloc[-1]

    st.markdown("""
    <div style="
    background-color:#F8F9FA;
    border:1px solid #D6DBDF;
    border-radius:10px;
    </div>
    """, unsafe_allow_html=True)

    k1, k2, k3, k4, k5, k6, k7, k8, k9, k10 = st.columns(10)

    with k1:
        kpi_card("Producción Aceite", f"{last_campo['QO_TOTAL']:,.1f}", "bpd", "#1F77B4")

    with k2:
        kpi_card("Producción Agua", f"{last_campo['QW_TOTAL']:,.1f}", "bpd", "#1F77B4")

    with k3:
        kpi_card("Producción Gas", f"{last_campo['QG_TOTAL']/1000:,.2f}", "mmpcd", "#1F77B4")

    with k4:
        kpi_card("Pozos Activos", f"{last_campo['POZOS_ACTIVOS']:,.0f}", "", "#1F77B4")

    with k5:
        kpi_card("Terminaciones Activas", f"{last_campo['TERMINACIONES_ACTIVAS']:,.0f}", "", "#1F77B4")

    with k6:
        kpi_card("RGA Actual", f"{last_campo['RGA_TOTAL']:,.0f}", "pc/bl", "#1F77B4")

    with k7:
        kpi_card("% Agua Actual", f"{last_campo['WC_TOTAL']:,.1f}", "%", "#1F77B4")

    with k8:
        kpi_card("Acumulada Aceite", f"{last_campo['NP_TOTAL']/1000:,.2f}", "mmb", "#1F77B4")

    with k9:
        kpi_card("Acumulada Agua", f"{last_campo['WP_TOTAL']/1000:,.2f}", "mmb", "#1F77B4")

    with k10:
        kpi_card("Acumulada Gas", f"{last_campo['GP_TOTAL']/1000:,.2f}", "mmmpc", "#1F77B4")

    fecha_min_graficas = total[COL_FECHA].min()
    fecha_max_graficas = total[COL_FECHA].max()

    # =========================
    # GRÁFICO 1: Qo, Qw, Qg y pozos activos
    # =========================
    fig1 = make_subplots(specs=[[{"secondary_y": True}]])

    fig1.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["QO_TOTAL"],
        mode="lines",
        name="Qo total",
        line=dict(color="#00A65A", width=3)
    ), secondary_y=False)

    fig1.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["QW_TOTAL"],
        mode="lines",
        name="Qw total",
        line=dict(color="#1E88E5", width=3)
    ), secondary_y=False)

    fig1.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["QG_TOTAL"],
        mode="lines",
        name="Qg total",
        line=dict(color="#E53935", width=3)
    ), secondary_y=False)

    fig1.add_trace(go.Bar(
        x=total[COL_FECHA],
        y=total["POZOS_ACTIVOS"],
        name="Pozos activos",
        marker=dict(color="rgba(0,0,0,0.35)"),
        opacity=0.45
    ), secondary_y=True)

    fig1.add_trace(go.Bar(
        x=total[COL_FECHA],
        y=total["TERMINACIONES_ACTIVAS"],
        name="Terminaciones activas",
        marker=dict(color="rgba(126,87,194,0.45)"),
        opacity=0.55
    ), secondary_y=True)

    fig1.update_layout(
        title="<b>Producción de aceite, agua, gas, pozos y terminaciones activas</b>",
        barmode="group",
        template="plotly_white",
        #height=alto_grafico,
        height=600,
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        hoverlabel=dict(
            bgcolor="white",
            font_size=13,
            font_family="Arial"
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig1.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        range=[fecha_min_graficas, fecha_max_graficas]
    )

    fig1.update_yaxes(
        title_text="Qo / Qw (bpd) y Qg (mpcd)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig1.update_yaxes(
        title_text="Pozos / terminaciones activas",
        secondary_y=True,
        showgrid=False
    )

    #st.plotly_chart(fig1, use_container_width=True)

    # =========================
    # GRÁFICO 2: RGA y % Agua
    # =========================
    fig2 = make_subplots(specs=[[{"secondary_y": True}]])

    fig2.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["RGA_TOTAL"],
        mode="lines",
        name="RGA total",
        line=dict(color="#E53935", width=3)
    ), secondary_y=False)

    fig2.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["WC_TOTAL"],
        mode="lines",
        name="% Agua total",
        line=dict(color="#1E88E5", width=3)
    ), secondary_y=True)

    fig2.update_layout(
        title="<b>RGA y corte de agua</b>",
        template="plotly_white",
        height=600,
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        hoverlabel=dict(
            bgcolor="white",
            font_size=13,
            font_family="Arial"
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig2.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        range=[fecha_min_graficas, fecha_max_graficas]
    )

    fig2.update_yaxes(
        title_text="RGA (pc/bl)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig2.update_yaxes(
        title_text="% Agua",
        secondary_y=True,
        showgrid=False
    )

    #st.plotly_chart(fig2, use_container_width=True)

    # =========================
    # GRÁFICO 3: Acumuladas Np, Wp, Gp
    # =========================
    fig_iny = go.Figure()

    fig_iny.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["QIN_TOTAL"],
        mode="lines",
        name="Qiny total",
        line=dict(color="#00ACC1", width=3),
        fill="tozeroy",
        fillcolor="rgba(0, 172, 193, 0.25)",
        hovertemplate=
            "<b>Fecha:</b> %{x|%d/%m/%Y}<br>" +
            "<b>Qiny:</b> %{y:,.1f} bpd<br>" +
            "<extra></extra>"
    ))

    fig_iny.update_layout(
        title="<b>Agua de inyeccion</b>",
        template="plotly_white",
        height=520,
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.5,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        hoverlabel=dict(
            bgcolor="white",
            font_size=13,
            font_family="Arial"
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig_iny.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        range=[fecha_min_graficas, fecha_max_graficas]
    )

    fig_iny.update_yaxes(
        title_text="Qiny (bpd)",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig3 = go.Figure()

    fig3.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["NP_TOTAL"],
        mode="lines",
        name="Np total",
        line=dict(color="#00A65A", width=3)
    ))

    fig3.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["WP_TOTAL"],
        mode="lines",
        name="Wp total",
        line=dict(color="#1E88E5", width=3)
    ))

    fig3.add_trace(go.Scatter(
        x=total[COL_FECHA],
        y=total["GP_TOTAL"],
        mode="lines",
        name="Gp total",
        line=dict(color="#E53935", width=3)
    ))

    fig3.update_layout(
        title="<b>Producción acumulada de aceite, agua y gas</b>",
        template="plotly_white",
        height=600,
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.05,
            xanchor="center",
            x=0.3,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        hoverlabel=dict(
            bgcolor="white",
            font_size=13,
            font_family="Arial"
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig3.update_xaxes(
        title_text="Fecha",
        tickformat="%d/%m/%Y",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        range=[fecha_min_graficas, fecha_max_graficas]
    )

    fig3.update_yaxes(
        title_text="Np / Wp (mbl) y Gp (mmpc)",
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    total_export = total.copy()
    yac_export = yac.copy()
    total_export = total_export.drop(
        columns=["POZOS_ACTIVOS_SET", "TERMINACIONES_ACTIVAS_SET"], errors="ignore"
    )
    yac_export = yac_export.drop(
        columns=["POZOS_ACTIVOS_SET", "TERMINACIONES_ACTIVAS_SET"], errors="ignore"
    )

    total_export["FECHA"] = pd.to_datetime(total_export[COL_FECHA]).dt.strftime("%d/%m/%Y")
    yac_export["FECHA"] = pd.to_datetime(yac_export[COL_FECHA]).dt.strftime("%d/%m/%Y")

    total_export = total_export.rename(columns={
        "QO_TOTAL": "Qo total (bpd)",
        "QW_TOTAL": "Qw total (bpd)",
        "QIN_TOTAL": "Qiny total (bpd)",
        "QG_TOTAL": "Qg total (mpcd)",
        "POZOS_ACTIVOS": "Pozos activos",
        "TERMINACIONES_ACTIVAS": "Terminaciones activas",
        "RGA_TOTAL": "RGA (pc/bl)",
        "WC_TOTAL": "% Agua",
        "NP_TOTAL": "Np (mbl)",
        "WP_TOTAL": "Wp (mbl)",
        "GP_TOTAL": "Gp (mmpc)"
    })

    yac_export = yac_export.rename(columns={
        COL_YAC: "Yacimiento",
        "QO_TOTAL": "Qo total (bpd)",
        "QW_TOTAL": "Qw total (bpd)",
        "QIN_TOTAL": "Qiny total (bpd)",
        "QG_TOTAL": "Qg total (mpcd)",
        "POZOS_ACTIVOS": "Pozos activos",
        "TERMINACIONES_ACTIVAS": "Terminaciones activas",
        "RGA_TOTAL": "RGA (pc/bl)",
        "WC_TOTAL": "% Agua",
        "NP_TOTAL": "Np (mbl)",
        "WP_TOTAL": "Wp (mbl)",
        "GP_TOTAL": "Gp (mmpc)"
    })

    cols_total = [
        "FECHA",
        "Qo total (bpd)",
        "Qw total (bpd)",
        "Qiny total (bpd)",
        "Qg total (mpcd)",
        "Pozos activos",
        "RGA (pc/bl)",
        "% Agua",
        "Np (mbl)",
        "Wp (mbl)",
        "Gp (mmpc)"
    ]

    cols_yac = [
        "FECHA",
        "Yacimiento",
        "Qo total (bpd)",
        "Qw total (bpd)",
        "Qiny total (bpd)",
        "Qg total (mpcd)",
        "Pozos activos",
        "RGA (pc/bl)",
        "% Agua",
        "Np (mbl)",
        "Wp (mbl)",
        "Gp (mmpc)"
    ]

    total_export = total_export[[c for c in cols_total if c in total_export.columns]]
    yac_export = yac_export[[c for c in cols_yac if c in yac_export.columns]]

    #st.plotly_chart(fig3, use_container_width=True)

    # =====================================================
    # LAYOUT: 3 GRÁFICOS A LA IZQUIERDA + BURBUJAS A LA DERECHA
    # =====================================================

    col_graficas, col_burbujas = st.columns([4, 1.4], gap="small")

    with col_graficas:

        st.plotly_chart(
            fig1,
            use_container_width=True,
            config={"displaylogo": False}
        )

        st.plotly_chart(
            fig2,
            use_container_width=True,
            config={"displaylogo": False}
        )

        st.plotly_chart(
            fig_iny,
            use_container_width=True,
            config={"displaylogo": False}
        )

        st.plotly_chart(
            fig3,
            use_container_width=True,
            config={"displaylogo": False}
        )


    with col_burbujas:

        st.markdown(
            "<div class='section-title'>Acumuladas por yacimiento</div>",
            unsafe_allow_html=True
        )

        variable_burbuja_yac = st.radio(
            "Variable",
            ["NP_TOTAL", "WP_TOTAL", "GP_TOTAL"],
            format_func=lambda x: {
                "NP_TOTAL": "Aceite (mmb)",
                "WP_TOTAL": "Agua (mmb)",
                "GP_TOTAL": "Gas (mmmpc)"
            }[x],
            horizontal=True,
            key="variable_burbuja_yac_prod_campo"
        )

        orden_final = ["KTS", "KTIA", "KTIB", "JSA", "JAR"]

        yac_burb = (
            yac.sort_values([COL_YAC, COL_FECHA])
            .groupby(COL_YAC, as_index=False)
            .tail(1)
            .copy()
        )

        yac_burb["YAC_LABEL"] = (
            yac_burb[COL_YAC]
            .astype(str)
            .str.upper()
            .str.strip()
            .replace({
                "KTIAB": "KTIB",
                "JURASICO ARENISCAS": "JAR",
                "JURÁSICO ARENISCAS": "JAR",
                "ARENISCA": "JAR",
                "ARENISCAS": "JAR",
                "JAR": "JAR"
            })
        )

        yac_burb["ORDEN"] = yac_burb["YAC_LABEL"].apply(
            lambda x: orden_final.index(x) if x in orden_final else 999
        )

        yac_burb = yac_burb.sort_values("ORDEN").copy()

        max_val = yac_burb[variable_burbuja_yac].max()

        if max_val > 0:
            yac_burb["SIZE"] = 30 + (yac_burb[variable_burbuja_yac] / max_val) * 85
        else:
            yac_burb["SIZE"] = 30

        if variable_burbuja_yac == "NP_TOTAL":
            titulo_var = "Np"
            unidad_var = "mbl"
            color_burbuja = "#00A65A"

        elif variable_burbuja_yac == "WP_TOTAL":
            titulo_var = "Wp"
            unidad_var = "mbl"
            color_burbuja = "#1E88E5"

        else:
            titulo_var = "Gp"
            unidad_var = "mmpc"
            color_burbuja = "#E53935"

        yac_burb["ETIQUETA"] = yac_burb[variable_burbuja_yac].map(
            lambda x: f"{x/1000:,.3f}"
        )

        fig4 = go.Figure()

        fig4.add_trace(
            go.Scatter(
                x=[1] * len(yac_burb),
                y=yac_burb["YAC_LABEL"],
                mode="markers+text",
                text=yac_burb["ETIQUETA"],
                textposition="top center",
                textfont=dict(
                    color="black",
                    size=11,
                    family="Arial Black"
                ),
                marker=dict(
                    size=yac_burb["SIZE"],
                    sizemode="diameter",
                    color=color_burbuja,
                    opacity=0.85,
                    line=dict(color="black", width=2)
                ),
                customdata=yac_burb[
                    [
                        COL_YAC,
                        "QO_TOTAL",
                        "QW_TOTAL",
                        "QG_TOTAL",
                        "POZOS_ACTIVOS",
                        "RGA_TOTAL",
                        "WC_TOTAL",
                        "NP_TOTAL",
                        "WP_TOTAL",
                        "GP_TOTAL"
                    ]
                ],
                hovertemplate=
                    "<b>Yacimiento:</b> %{customdata[0]}<br>" +
                    "<b>Qo:</b> %{customdata[1]:,.1f} bpd<br>" +
                    "<b>Qw:</b> %{customdata[2]:,.1f} bpd<br>" +
                    "<b>Qg:</b> %{customdata[3]:,.1f} mpcd<br>" +
                    "<b>Pozos activos:</b> %{customdata[4]:,.0f}<br>" +
                    "<b>RGA:</b> %{customdata[5]:,.0f} pc/bl<br>" +
                    "<b>% Agua:</b> %{customdata[6]:,.1f}%<br>" +
                    "<b>Np:</b> %{customdata[7]:,.1f} mbl<br>" +
                    "<b>Wp:</b> %{customdata[8]:,.1f} mbl<br>" +
                    "<b>Gp:</b> %{customdata[9]:,.1f} mmpc<br>" +
                    "<extra></extra>",
                name=titulo_var
            )
        )

        fig4.update_layout(
            title=f"<b>{titulo_var} por yacimiento</b>",
            template="plotly_white",
            height=600 * 3,
            margin=dict(l=10, r=10, t=60, b=20),
            showlegend=False,
            font=dict(
                size=12,
                color="black",
                family="Arial Black"
            ),
            plot_bgcolor="white",
            paper_bgcolor="white"
        )

        fig4.update_xaxes(
            visible=False,
            range=[0.5, 1.5]
        )

        fig4.update_yaxes(
            title_text="",
            categoryorder="array",
            categoryarray=list(reversed(orden_final)),
            showline=False,
            showgrid=False,
            tickfont=dict(
                size=13,
                color="black",
                family="Arial Black"
            )
        )

        st.plotly_chart(
            fig4,
            use_container_width=True,
            config={"displaylogo": False}
        )




    # =====================================================
    # TABLAS DE DATOS USADOS EN LAS GRAFICAS
    # =====================================================
    st.markdown(
        "<div class='section-title'>Datos usados para las graficas</div>",
        unsafe_allow_html=True
    )

    tab1, tab2 = st.tabs(["Total campo", "Por yacimiento"])

    with tab1:
        st.dataframe(
            total_export,
            use_container_width=True,
            height=420
        )

        st.download_button(
            label="Descargar datos total campo CSV",
            data=total_export.to_csv(index=False).encode("utf-8-sig"),
            file_name="datos_produccion_total_campo.csv",
            mime="text/csv"
        )

    with tab2:
        st.dataframe(
            yac_export,
            use_container_width=True,
            height=420
        )

        st.download_button(
            label="Descargar datos por yacimiento CSV",
            data=yac_export.to_csv(index=False).encode("utf-8-sig"),
            file_name="datos_produccion_por_yacimiento.csv",
            mime="text/csv"
        )

#Análisis RMA
def analisis_rma():
    st.markdown("<div class='section-title'>Análisis estadístico de reparaciones mayores RMA</div>", unsafe_allow_html=True)

    rma = load_table(TABLA_RMA)
    rma = normalizar_columnas(rma)
    rma = rma.loc[:, ~rma.columns.astype(str).str.startswith("UNNAMED")]

    col_anio = "AÑO"
    col_qoi_prog = "QO PROG"
    col_qoi = "QOI"
    col_yac = "YACIMIENTO"
    col_yac_rma = "YACIMIENTO RMA"
    col_np_rma = "NP (MB)"
    col_meses_activos = "MESES ACTIVO"

    if COL_POZO not in rma.columns:
        segunda_col = rma.columns[1]
        rma = rma.rename(columns={segunda_col: COL_POZO})

    rma[COL_POZO] = rma[COL_POZO].astype(str).str.strip()

    cols_necesarias = [
        col_anio, col_qoi_prog, col_qoi,
        col_yac, col_yac_rma, COL_POZO,
        col_np_rma, col_meses_activos
    ]

    for c in cols_necesarias:
        if c not in rma.columns:
            st.error(f"No existe la columna '{c}' en RMA. Revisa el encabezado exacto.")
            st.write(rma.columns.tolist())
            return

    rma[col_anio] = pd.to_numeric(rma[col_anio], errors="coerce")
    rma[col_qoi_prog] = pd.to_numeric(rma[col_qoi_prog], errors="coerce")
    rma[col_qoi] = pd.to_numeric(rma[col_qoi], errors="coerce")
    rma[col_np_rma] = pd.to_numeric(rma[col_np_rma], errors="coerce")
    rma[col_meses_activos] = pd.to_numeric(rma[col_meses_activos], errors="coerce")

    cols_datos_analisis_rma = [col_anio, col_qoi, col_np_rma, col_meses_activos]
    mask_solo_ubicacion_rma = rma[cols_datos_analisis_rma].isna().any(axis=1)
    rma_solo_ubicacion_base = rma[mask_solo_ubicacion_rma].copy()
    rma = rma[~mask_solo_ubicacion_rma].copy()

    if rma.empty:
        st.warning("No hay RMA con datos completos para graficar. Las RMA sin datos solo se muestran en el mapa.")
        return

    rma[col_anio] = pd.to_numeric(rma[col_anio], errors="coerce")
    rma[col_qoi_prog] = pd.to_numeric(rma[col_qoi_prog], errors="coerce")
    rma[col_qoi] = pd.to_numeric(rma[col_qoi], errors="coerce")
    rma[col_np_rma] = pd.to_numeric(rma[col_np_rma],errors="coerce").fillna(0)
    rma[col_meses_activos] = pd.to_numeric(rma[col_meses_activos],errors="coerce").fillna(0)

    rma["DIF_QOI"] = rma[col_qoi] - rma[col_qoi_prog]
    rma["CUMPLIMIENTO_QOI_%"] = np.where(
        rma[col_qoi_prog] > 0,
        rma[col_qoi] / rma[col_qoi_prog] * 100,
        np.nan
    )

    # =========================
    # FILTROS
    # =========================
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        anios = sorted(rma[col_anio].dropna().astype(int).unique())
        anio_sel = st.multiselect(
            "Año RMA",
            anios,
            default=anios,
            key="rma_anio"
        )

    rma_f = rma[rma[col_anio].astype("Int64").isin(anio_sel)].copy()
    rma_solo_ubicacion_f = rma_solo_ubicacion_base.copy()

    with c2:
        yacs = sorted(rma_f[col_yac].dropna().astype(str).unique())
        yac_sel = st.multiselect(
            "Origen",
            yacs,
            default=yacs,
            key="rma_yac"
        )

    if yac_sel:
        rma_f = rma_f[rma_f[col_yac].astype(str).isin(yac_sel)].copy()
        if col_yac in rma_solo_ubicacion_f.columns:
            rma_solo_ubicacion_f = rma_solo_ubicacion_f[
                rma_solo_ubicacion_f[col_yac].astype(str).isin(yac_sel)
            ].copy()

    with c3:
        yacs_rma = sorted(rma_f[col_yac_rma].dropna().astype(str).unique())
        yac_rma_sel = st.multiselect(
            "Intervención",
            yacs_rma,
            default=yacs_rma,
            key="rma_yac_rma"
        )

    if yac_rma_sel:
        rma_f = rma_f[rma_f[col_yac_rma].astype(str).isin(yac_rma_sel)].copy()
        if col_yac_rma in rma_solo_ubicacion_f.columns:
            rma_solo_ubicacion_f = rma_solo_ubicacion_f[
                rma_solo_ubicacion_f[col_yac_rma].astype(str).isin(yac_rma_sel)
            ].copy()

    yac_mapa_default_rma = (
        str(yac_rma_sel[0]).strip()
        if len(yac_rma_sel) == 1
        else "Todos"
    )

    with c4:
        pozos = sorted(rma_f[COL_POZO].dropna().astype(str).unique())

        pozos_sel_rma = st.multiselect(
            "Terminación",
            pozos,
            default=pozos,
            key="rma_pozos_sel"
    )

    if pozos_sel_rma:
        rma_f = rma_f[rma_f[COL_POZO].astype(str).isin(pozos_sel_rma)].copy()

    if rma_f.empty:
        st.warning("No hay datos con los filtros seleccionados.")
        return

    df_coord_rma = df_coord.copy()

    # =========================
    # MÉTRICAS
    # =========================
    m1, m2 = st.columns(2)

    m1.metric("Intervenciones RMA analizadas", f"{len(rma_f):,.0f}")
    m2.metric("Qoi promedio", f"{rma_f[col_qoi].mean():,.1f} bpd")

    rma_f = rma_f.sort_values([col_anio, COL_POZO])

    rma_f["POZO_CAMP"] = (
        rma_f[col_anio].astype(int).astype(str)
        + " | "
        + rma_f[COL_POZO].astype(str)
    )

    # =========================
    # 1. QO PROG VS QOI
    # =========================
    fig1 = go.Figure()

    #fig1.add_trace(go.Bar(
    #    x=rma_f["POZO_CAMP"],
    #    y=rma_f[col_qoi_prog],
    #    name="Qo programa (bpd)",
    #    marker=dict(
    #        color="#1F4E79",
    #        line=dict(color="#0B1F33", width=1.5)
    #    ),
    #    opacity=0.88,
    #    text=rma_f[col_qoi_prog].round(1),
    #    textposition="outside"
    #))

    fig1.add_trace(go.Bar(
        x=rma_f["POZO_CAMP"],
        y=rma_f[col_qoi],
        name="Qoi real (bpd)",
        marker=dict(
            color="#00A65A",
            line=dict(color="#006B3A", width=1.5)
        ),
        opacity=0.95,
        text=rma_f[col_qoi].round(1),
        textposition="outside"
    ))

    fig1.update_layout(
        title="<b>RMA: Qoi(bpd)</b>",
        xaxis=dict(
            tickangle=-75,
            categoryorder="array",
            categoryarray=rma_f["POZO_CAMP"]
        ),
        yaxis_title="Qoi (bpd)",
        barmode="group",
        #height=560,
        height=560,
        template="plotly_white",
        bargap=0.22,
        bargroupgap=0.08,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="right",
            x=1
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig1.update_xaxes(
        title_text="Año | Terminación",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=11, color="black", family="Tahoma")
    )

    fig1.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    st.plotly_chart(fig1, use_container_width=True)

    # =========================
    # 2. QOI PROMEDIO POR AÑO
    # =========================
    resumen_anio = rma_f.groupby(col_anio, as_index=False).agg(
        QOI_PROM=(col_qoi, "mean"),
        POZOS=(COL_POZO, "nunique")
    )

    fig2 = make_subplots(specs=[[{"secondary_y": True}]])

    fig2.add_trace(
        go.Bar(
            x=resumen_anio[col_anio],
            y=resumen_anio["QOI_PROM"],
            name="Qoi promedio",
            marker=dict(
                color="#14A1FF",
                line=dict(color="#000000", width=1.5)
            ),
            text=resumen_anio["QOI_PROM"].round(1),
            textposition="outside",
            textfont=dict(size=13, color="#000000", family="Tahoma"),
            opacity=0.65
        ),
        secondary_y=False
    )

    for x, y, p in zip(
        resumen_anio[col_anio],
        resumen_anio["QOI_PROM"],
        resumen_anio["POZOS"]
    ):
        fig2.add_annotation(
            x=x,
            y=y * 0.05,
            text=f"<b>{p} pozos</b>",
            showarrow=False,
            font=dict(size=12, color="black", family="Arial Black")
        )

    fig2.update_layout(
        title="<b>RMA: Qoi promedio y pozos por año</b>",
        height=520,
        template="plotly_white",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.15,
            xanchor="center",
            x=0.5
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig2.update_xaxes(
        title_text="Año",
        dtick=1,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig2.update_yaxes(
        title_text="Qoi promedio (bpd)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig2.update_yaxes(
        title_text="Número de pozos",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    # =========================
    # BOXPLOT QOI + TOTAL FILTRO
    # =========================

    rma_box_qoi = rma_f.copy()

    rma_box_qoi["ANIO_BOX"] = rma_box_qoi[col_anio].astype(int).astype(str)

    rma_total_qoi = rma_f.copy()
    rma_total_qoi["ANIO_BOX"] = "TOTAL"

    rma_box_qoi = pd.concat(
        [rma_box_qoi, rma_total_qoi],
        ignore_index=True
    )

    orden_box_qoi = (
        sorted(rma_f[col_anio].dropna().astype(int).astype(str).unique().tolist())
        + ["TOTAL"]
    )

    fig3 = px.box(
        rma_box_qoi,
        x="ANIO_BOX",
        y=col_qoi,
        points="all",
        hover_name=COL_POZO,
        title="<b>RMA: Modelo estadístico Qoi</b>",
        template="plotly_white",
        category_orders={
            "ANIO_BOX": orden_box_qoi
        }
    )

    promedios_rma = (
    rma_box_qoi
    .groupby("ANIO_BOX", as_index=False)[col_qoi]
    .mean()
    )

    fig3.add_trace(
        go.Scatter(
            x=promedios_rma["ANIO_BOX"],
            y=promedios_rma[col_qoi],
            mode="markers+text",
            text=promedios_rma[col_qoi].round(1),
            textposition="top center",
            textfont=dict(
                size=10,
                color="blue"
            ),
            marker=dict(
                symbol="square",
                size=8,
                color="blue",
                line=dict(color="black", width=1)
            ),
            name="Promedio"
        )
    )


    fig3.update_traces(
        marker=dict(
            color="#30E460",
            size=7,
            opacity=0.65,
            line=dict(color="black", width=1)
        ),
        line=dict(color="#006B3A", width=1),
        fillcolor="rgba(0,166,90,0.25)"
    )

    #medianas = rma_box_qoi.groupby(col_anio, as_index=False)[col_qoi].median()
    medianas = rma_box_qoi.groupby("ANIO_BOX", as_index=False)[col_qoi].median()

    fig3.add_trace(go.Scatter(
        x=medianas["ANIO_BOX"],
        y=medianas[col_qoi],
        mode="text",
        text=medianas[col_qoi].round(1),
        textposition="top center",
        textfont=dict(size=10, color="black"),
        name="Mediana",
        showlegend=False
    ))

    fig3.update_layout(
        height=520,
        xaxis_title="Año / Total filtrado",
        #xaxis_title="Año",
        yaxis_title="Qoi por RMA (bpd)",
        xaxis=dict(
        categoryorder="array",
        categoryarray=orden_box_qoi
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig3.update_xaxes(
        dtick=1,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig3.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    colg1, colg2 = st.columns(2)

    with colg1:
        st.plotly_chart(fig2, use_container_width=True)

    with colg2:
        st.plotly_chart(fig3, use_container_width=True)

    # 4. QOI VS NP DESDE TABLA RMA
    # =========================
    st.markdown("<div class='section-title'>RMA: Análisis de producción acumulada</div>", unsafe_allow_html=True)
    #rma_np["ANIO_BOX"] = rma_np[col_anio].astype(int).astype(str)
    #rma_total_meses = rma_np.copy()
    ####################################################
    rma_np = rma_f.copy()

    rma_np["NP_FINAL"] = pd.to_numeric(
        rma_np[col_np_rma],
        errors="coerce"
    )

    rma_np["MESES_ACTIVOS"] = pd.to_numeric(
        rma_np[col_meses_activos],
        errors="coerce"
    )

    rma_np = rma_np[
        (rma_np["NP_FINAL"].notna()) &
        (rma_np["MESES_ACTIVOS"].notna()) &
        (rma_np["NP_FINAL"] > 0) &
        (rma_np["MESES_ACTIVOS"] > 0)
    ].copy()

    rma_np = rma_np.sort_values([col_anio, COL_POZO])

    rma_np["POZO_CAMP"] = (
        rma_np[col_anio].astype(int).astype(str)
        + " | "
        + rma_np[COL_POZO].astype(str)
    )

    rma_np["ANIO_BOX"] = rma_np[col_anio].astype(int).astype(str)

    # TOTAL para Np
    rma_total_np = rma_np.copy()
    rma_total_np["ANIO_BOX"] = "TOTAL"

    rma_box_np = pd.concat(
        [rma_np, rma_total_np],
        ignore_index=True
    )

    orden_box_np = (
        sorted(rma_np["ANIO_BOX"].dropna().unique().tolist())
        + ["TOTAL"]
    )

    # TOTAL para meses activos
    rma_total_meses = rma_np.copy()
    rma_total_meses["ANIO_BOX"] = "TOTAL"

    rma_box_meses = pd.concat(
        [rma_np, rma_total_meses],
        ignore_index=True
    )

    orden_box_meses = (
        sorted(rma_np["ANIO_BOX"].dropna().unique().tolist())
        + ["TOTAL"]
    )
    

    #################################################################
    fig4 = make_subplots(specs=[[{"secondary_y": True}]])

    fig4.add_trace(
        go.Bar(
            x=rma_np["POZO_CAMP"],
            y=rma_np[col_qoi],
            name="Qoi (bpd)",
            marker=dict(
                color="#00A65A",
                line=dict(color="#000000", width=1.5)
            ),
            text=rma_np[col_qoi].round(1),
            textposition="outside",
            textfont=dict(size=12, color="black", family="Tahoma"),
            opacity=0.80
        ),
        secondary_y=False
    )

    fig4.add_trace(
        go.Scatter(
            x=rma_np["POZO_CAMP"],
            y=rma_np["NP_FINAL"],
            name="Np RMA (mb)",
            mode="lines+markers+text",
            line=dict(color="#1F4E79", width=3),
            marker=dict(
                size=9,
                color="#1F4E79",
                line=dict(color="white", width=1)
            ),
            text=rma_np["NP_FINAL"].round(1),
            textposition="top center",
            textfont=dict(size=11, color="black", family="Tahoma")
        ),
        secondary_y=True
    )

    fig4.update_layout(
        title="<b>RMA: Qoi y Np RMA por pozo</b>",
        xaxis=dict(
            tickangle=-75,
            categoryorder="array",
            categoryarray=rma_np["POZO_CAMP"]
        ),
        height=650,
        template="plotly_white",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.12,
            xanchor="center",
            x=0.5
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig4.update_xaxes(
        title_text="Año | Terminación",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=11, color="black", family="Tahoma")
    )

    fig4.update_yaxes(
        title_text="Qoi (bpd)",
        secondary_y=False,
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig4.update_yaxes(
        title_text="Np RMA (mb)",
        secondary_y=True,
        showgrid=False,
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    st.plotly_chart(fig4, use_container_width=True)

    # =========================
    # 5. NP PROMEDIO
    # =========================
    #resumen_np = rma_np.groupby(col_anio, as_index=False).agg(
    #    NP_PROM=("NP_FINAL", "mean"),
    #    MESES_ACTIVOS_PROM=("MESES_ACTIVOS", "mean"),
    #    POZOS=(COL_POZO, "nunique")
    #)

    fig5 = go.Figure()

    # =========================
    # 5. BOXPLOT NP RMA
    # =========================
    
    medianas_np = rma_box_np.groupby("ANIO_BOX", as_index=False)["NP_FINAL"].median()

    fig5 = px.box(
        rma_box_np,
        x="ANIO_BOX",
        y="NP_FINAL",
        points="all",
        hover_name=COL_POZO,
        title="<b>RMA: Modelo estadístico Np</b>",
        template="plotly_white",
        category_orders={
            "ANIO_BOX": orden_box_np
        }
    )

    
    promedios_rma = (
        rma_box_np
        .groupby("ANIO_BOX", as_index=False)["NP_FINAL"]
        .mean()
    )

    fig5.add_trace(
        go.Scatter(
        x=promedios_rma["ANIO_BOX"],
        y=promedios_rma["NP_FINAL"],
        mode="markers+text",
        text=promedios_rma["NP_FINAL"].round(1),
        textposition="top center",
        textfont=dict(
            size=10,
            color="blue"
        ),
        marker=dict(
            symbol="square",
            size=8,
            color="blue",
            line=dict(color="black", width=1)
        ),
        name="Promedio",
        )
    )


    fig5.update_traces(
        marker=dict(
            color="#228B22",
            size=7,
            opacity=0.70,
            line=dict(color="black", width=1)
        ),
        line=dict(color="#145A32", width=1.5),
        fillcolor="rgba(34,139,34,0.25)"
    )

    medianas_np = rma_box_np.groupby("ANIO_BOX", as_index=False)["NP_FINAL"].median()
    
    fig5.add_trace(go.Scatter(
        x=medianas_np["ANIO_BOX"],
        y=medianas_np["NP_FINAL"],
        mode="text",
        text=medianas_np["NP_FINAL"].round(1),
        textposition="top center",
        textfont=dict(
            size=10,
            color="black",
            family="Arial Black"
        ),
        name="Mediana Np",
        showlegend=False
    ))

    fig5.update_layout(
        height=520,
        xaxis_title="Año / Total filtrado",
        yaxis_title="Np RMA (mb)",
        xaxis=dict(
            categoryorder="array",
            categoryarray=orden_box_np
        ),
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    anios_np_box = sorted(rma_np[col_anio].dropna().astype(int).unique())

    fig5.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=orden_box_np,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig5.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )


    # =========================
    # 6. BOXPLOT MESES ACTIVOS
    # =========================
    #rma_np["ANIO_BOX"] = rma_np[col_anio].astype(int).astype(str)
    
    medianas_meses = rma_box_meses.groupby("ANIO_BOX", as_index=False)["MESES_ACTIVOS"].median()

    fig6 = px.box(
        rma_box_meses,
        x="ANIO_BOX",
        y="MESES_ACTIVOS",
        points="all",
        hover_name=COL_POZO,
        title="<b>RMA: Modelo estadístico meses activos</b>",
        template="plotly_white",
        category_orders={
            "ANIO_BOX": orden_box_meses
        }
    )

    fig6.update_traces(
        marker=dict(
            color="#FF4500",
            size=7,
            opacity=0.70,
            line=dict(color="black", width=1)
        ),
        line=dict(color="#A93226", width=1.5),
        fillcolor="rgba(255,69,0,0.25)"
    )

    #medianas_meses = rma_np.groupby(col_anio, as_index=False)["MESES_ACTIVOS"].median()

    fig6.add_trace(go.Scatter(
        x=medianas_meses["ANIO_BOX"],
        y=medianas_meses["MESES_ACTIVOS"],
        mode="text",
        text=medianas_meses["MESES_ACTIVOS"].round(1),
        textposition="top center",
        textfont=dict(
            size=10,
            color="black",
            family="Arial Black"
        ),
        name="Mediana meses activos",
        showlegend=False
    ))

    fig6.update_layout(
        height=520,
        xaxis_title="Año",
        yaxis_title="Meses activos",
        font=dict(size=14, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    anios_meses_box = sorted(rma_np[col_anio].dropna().astype(int).unique())

    fig6.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=orden_box_meses,
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    fig6.update_yaxes(
        showgrid=True,
        gridcolor="#EAECEE",
        showline=True,
        linewidth=1,
        linecolor="black",
        tickfont=dict(size=12, color="black", family="Arial Black")
    )

    colnp1, colnp2 = st.columns(2)

    with colnp1:
        st.plotly_chart(fig5, use_container_width=True)

    with colnp2:
        st.plotly_chart(fig6, use_container_width=True)

    # =========================
    # MAPA RMA AL FINAL DEL MODULO
    # =========================
    if df_coord_rma.empty:
        st.warning("Los pozos seleccionados en RMA no tienen coordenadas en Coord.")
    else:
        mapa_burbujas_rma_modulo(
            rma_f,
            df_coord_rma,
            col_anio,
            col_yac,
            col_yac_rma,
            col_qoi,
            col_np_rma,
            col_meses_activos,
            rma_solo_ubicacion=rma_solo_ubicacion_f,
            rma_todas=rma,
            yac_mapa_default=yac_mapa_default_rma
        )


def mapa_presion():

    st.markdown(
        "<div class='section-title'>Filtros Mapa de Presión</div>",
        unsafe_allow_html=True
    )

    pres = load_presiones()
    coord = df_coord.copy()

    if pres.empty:
        st.warning("No hay datos de presión cargados.")
        return

    # =========================
    # PANEL LATERAL + FILTROS BASE
    # =========================
    control_zoom_presion, _ = st.columns([0.4, 0.6])

    col_panel_presion, col_mapa_presion = st.columns([0.24, 0.76], gap="medium")

    with col_panel_presion:
        #st.markdown("#### Controles del mapa")
        st.markdown(
            """
            <div class="presion-filter-panel-marker"></div>
            <style>
            div[data-testid="column"]:has(.presion-filter-panel-marker),
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) {
                background: linear-gradient(180deg, #2F363D 0%, #252B31 100%);
                border: 1px solid #1F252B;
                border-radius: 8px;
                padding: 12px 12px 18px 12px;
                box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) .presion-panel-title,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) .presion-panel-title {
                background: #20262D;
                border: 1px solid #111827;
                border-radius: 6px;
                color: #E5E7EB;
                font-size: 15px;
                font-weight: 800;
                letter-spacing: .2px;
                padding: 8px 10px;
                margin-bottom: 10px;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) .presion-panel-section,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) .presion-panel-section {
                color: #AEB7C2;
                font-size: 10px;
                font-weight: 800;
                text-transform: uppercase;
                letter-spacing: .65px;
                margin: 14px 0 6px 0;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) label,
            div[data-testid="column"]:has(.presion-filter-panel-marker) p,
            div[data-testid="column"]:has(.presion-filter-panel-marker) span,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) label,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) p,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) span {
                color: #DDE4EC !important;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 12px;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-testid="stCheckbox"],
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-testid="stCheckbox"] {
                margin-top: -3px;
                margin-bottom: -4px;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-testid="stSelectbox"] label,
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-testid="stDateInput"] label,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-testid="stSelectbox"] label,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-testid="stDateInput"] label {
                color: #F3F4F6 !important;
                font-weight: 700;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] > div,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] > div {
                background-color: #1F252B !important;
                border-color: #4B5563 !important;
                border-radius: 6px;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] span,
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] div,
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] input,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] span,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] div,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] input {
                color: #F9FAFB !important;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] svg,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="select"] svg {
                color: #F9FAFB !important;
                fill: #F9FAFB !important;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] > div,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] > div {
                background-color: #1F252B !important;
                border-color: #4B5563 !important;
                border-radius: 6px;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] input,
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] div,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] input,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] div {
                color: #F9FAFB !important;
            }
            div[data-testid="column"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] svg,
            div[data-testid="stColumn"]:has(.presion-filter-panel-marker) div[data-baseweb="input"] svg {
                color: #F9FAFB !important;
                fill: #F9FAFB !important;
            }
            </style>
            <div class="presion-panel-title">Presiones</div>
            """,
            unsafe_allow_html=True
        )

        yacs = sorted(pres["YACIMIENTO"].dropna().astype(str).unique())
        yac_sel = st.selectbox(
            "Yacimiento",
            yacs,
            key="yac_mapa_presion"
        )

        presentacion_presion = st.radio(
            "Vista del mapa de presiones",
            ["Actual", "Contour"],
            horizontal=True,
            key="presentacion_mapa_presion",
            help="Ambas vistas usan el mismo kriging. Contour muestra bandas y curvas de igual presion con sus valores."
        )

        pres_yac = pres[pres["YACIMIENTO"].astype(str) == str(yac_sel)].copy()
        fecha_min = pres_yac["FECHA"].min().date()
        fecha_max = pres_yac["FECHA"].max().date()
        key_fecha_presion = "fecha_ref_mapa_presion"

        if key_fecha_presion in st.session_state:
            fecha_actual = pd.to_datetime(st.session_state[key_fecha_presion]).date()
            if fecha_actual < fecha_min or fecha_actual > fecha_max:
                st.session_state[key_fecha_presion] = fecha_max

        fecha_ref = st.date_input(
            "Fecha referencia",
            value=fecha_max,
            min_value=fecha_min,
            max_value=fecha_max,
            key=key_fecha_presion
        )

        st.markdown("<div class='presion-panel-section'>Filtros</div>", unsafe_allow_html=True)

        mostrar_nombres_pozos_presion = st.checkbox(
            "Mostrar nombres de pozos",
            value=True,
            key="mostrar_nombres_pozos_mapa_presion"
        )

        mostrar_pozos_all_presion = st.checkbox(
            "Mostrar Pozos (All)",
            value=False,
            key="mostrar_pozos_all_mapa_presion"
        )

        mostrar_np = st.checkbox(
            "Producción Acumulada Aceite (mb)",
            value=False,
            key="mostrar_np_mapa_presion"
        )

        mostrar_gp = st.checkbox(
            "Producción acumulada de gas",
            value=False,
            key="mostrar_gp_mapa_presion"
        )

        mostrar_wp = st.checkbox(
            "Producción acumulada de agua",
            value=False,
            key="mostrar_wp_mapa_presion"
        )

        mostrar_winj = st.checkbox(
            "Agua inyectada acumulada",
            value=False,
            key="mostrar_winj_mapa_presion"
        )

        mostrar_rga = st.checkbox(
            "Última RGA",
            value=False,
            key="mostrar_rga_mapa_presion"
        )

        mostrar_estado = st.checkbox(
            "Estados del pozo",
            value=False,
            key="mostrar_estado_mapa_presion"
        )

        mostrar_campanias = st.checkbox(
            "Campañas 2011-2020",
            value=False,
            key="mostrar_campanias_mapa_presion"
        )

        #st.markdown("<div class='presion-panel-section'>Capas adicionales</div>", unsafe_allow_html=True)

        mostrar_loc_315_presion = st.checkbox(
            "315 Localizaciones",
            value=False,
            key="mostrar_loc_315_mapa_presion"
        )

        mostrar_loc_196_presion = st.checkbox(
            "196 Localizaciones",
            value=False,
            key="mostrar_loc_196_mapa_presion"
        )

        localizaciones_anios_presion = load_localizaciones()
        if not localizaciones_anios_presion.empty:
            localizaciones_anios_presion = localizaciones_anios_presion[
                localizaciones_anios_presion["YACIMIENTO"].astype(str).str.upper().str.strip()
                == str(yac_sel).upper().strip()
            ].copy()
        anios_localizaciones_presion_disponibles = sorted(
            pd.to_numeric(
                localizaciones_anios_presion.get("ANO", pd.Series(dtype=float)),
                errors="coerce"
            ).dropna().astype(int).unique().tolist()
        )
        anios_localizaciones_presion_sel = st.multiselect(
            "Campañas de localizaciones",
            options=anios_localizaciones_presion_disponibles,
            default=[],
            key=f"anios_localizaciones_mapa_presion_{yac_sel}"
        )

        # El zoom consulta los pozos con cima del yacimiento y todas las
        # localizaciones 196, independientemente del yacimiento asignado.
        opciones_zoom_presion = {"Todos": None}
        coord_zoom_presion = coord[
            coord["YACIMIENTO"].astype(str).str.upper().str.strip()
            == str(yac_sel).upper().strip()
        ].copy()
        coord_zoom_presion["CIMA X UTM"] = pd.to_numeric(
            coord_zoom_presion["CIMA X UTM"], errors="coerce"
        )
        coord_zoom_presion["CIMA Y UTM"] = pd.to_numeric(
            coord_zoom_presion["CIMA Y UTM"], errors="coerce"
        )
        coord_zoom_presion = coord_zoom_presion.dropna(
            subset=["CIMA X UTM", "CIMA Y UTM"]
        )
        for _, fila_zoom in coord_zoom_presion.iterrows():
            etiqueta_zoom = (
                f"Pozo · {fila_zoom['POZO']} · {fila_zoom.get('TERMINACION', '')}"
            )
            opciones_zoom_presion[etiqueta_zoom] = (
                float(fila_zoom["CIMA X UTM"]),
                float(fila_zoom["CIMA Y UTM"]),
                str(fila_zoom["POZO"]),
                "Pozo"
            )

        loc_zoom_196 = load_localizaciones().copy()
        if not loc_zoom_196.empty:
            mascara_196_zoom = (
                loc_zoom_196["COLUMNA 1"].astype(str).str.strip().str.upper()
                .notna()
                & ~loc_zoom_196["COLUMNA 1"].astype(str).str.strip().str.upper()
                .isin(["", "NAN", "NONE"])
            )
            loc_zoom_196 = loc_zoom_196[mascara_196_zoom].copy()
            for _, fila_zoom in loc_zoom_196.iterrows():
                etiqueta_zoom = (
                    f"Localización 196 · {fila_zoom['POZO']} · {fila_zoom['YACIMIENTO']}"
                )
                opciones_zoom_presion[etiqueta_zoom] = (
                    float(fila_zoom["FONDO X"]),
                    float(fila_zoom["FONDO Y"]),
                    str(fila_zoom["POZO"]),
                    "Localización 196"
                )

        zoom_objetivo_presion = control_zoom_presion.selectbox(
            "Zoom a pozo o localización",
            options=list(opciones_zoom_presion.keys()),
            key=f"zoom_objetivo_mapa_presion_{yac_sel}"
        )

        mostrar_inyectores_operando_presion = st.checkbox(
            "Inyectores Operando",
            value=False,
            key="mostrar_inyectores_operando_mapa_presion"
        )

        mostrar_radios_drene_presion = st.checkbox(
            "Radios de drene",
            value=False,
            key="mostrar_radios_drene_mapa_presion"
        )

        mostrar_muestreos_agua_presion = st.checkbox(
            "Muestreos % Agua",
            value=False,
            key="mostrar_muestreos_agua_mapa_presion"
        )

        fecha_inicio_muestreos_presion = None
        if mostrar_muestreos_agua_presion:
            fecha_inicio_muestreos_presion = st.date_input(
                "Muestreos desde",
                value=pd.to_datetime("2026-05-23").date(),
                key="fecha_inicio_muestreos_mapa_presion"
            )

        st.caption("La presión usa internamente la última disponible y promedia ±30 días.")

    pres_mapa = preparar_presiones_mapa_compartidas(yac_sel, fecha_ref)
    if pres_mapa.empty:
        st.warning("No hay presiones con coordenadas para la fecha y el yacimiento seleccionados.")
        return

    coord["TERMINACION"] = coord["TERMINACION"].astype(str).str.strip()
    coord["POZO"] = coord["POZO"].astype(str).str.strip()

    # =========================
    # BASE TODOS LOS POZOS + ACUMULADAS
    # =========================
    #prod_calc = calcular_columnas_produccion(df.copy())
    prod_calc = load_prod_calc().copy()

    acum_pozos = (
        prod_calc.groupby(COL_POZO, as_index=False)
        .agg({
            COL_ACEITE_BBL: "sum",
            COL_AGUA_BBL: "sum",
            COL_GAS_PC: "sum",
            COL_INY_BBL: "sum"
        })
        .rename(columns={
            COL_ACEITE_BBL: "NP_BLS",
            COL_AGUA_BBL: "WP_BLS",
            COL_GAS_PC: "GP_PC",
            COL_INY_BBL: "WINJ_BLS"
        })
    )

    rga_ult = (
        prod_calc.sort_values([COL_POZO, COL_FECHA])
        .dropna(subset=[COL_RGA])
    )
    rga_ult = rga_ult[rga_ult[COL_RGA] > 0]
    rga_ult = (
        rga_ult.groupby(COL_POZO, as_index=False)
        .tail(1)[[COL_POZO, COL_RGA]]
        .rename(columns={COL_RGA: "ULTIMA_RGA"})
    )

    acum_pozos = acum_pozos.merge(
        rga_ult,
        on=COL_POZO,
        how="left"
    )

    mapa_todos = coord.merge(
        acum_pozos,
        on=COL_POZO,
        how="left"
    )

    mapa_todos = mapa_todos[
        mapa_todos["YACIMIENTO"].astype(str) == str(yac_sel)
    ].copy()

    mapa_todos[["NP_BLS", "WP_BLS", "GP_PC", "WINJ_BLS", "ULTIMA_RGA"]] = mapa_todos[
        ["NP_BLS", "WP_BLS", "GP_PC", "WINJ_BLS", "ULTIMA_RGA"]
    ].fillna(0)

    mapa_todos = mapa_todos.dropna(
        subset=["CIMA X UTM", "CIMA Y UTM"]
    )

    # Capa adicional equivalente a "Mostrar Pozos (All)" del módulo Mapas:
    # usa Listado para localizar las terminaciones cuya cima pertenece al
    # yacimiento seleccionado. Se excluyen las ya presentes en Coord para no
    # duplicar puntos ni etiquetas de la capa original.
    mapa_pozos_all_presion = pd.DataFrame()
    if mostrar_pozos_all_presion:
        listado_presion = load_listado()
        if not listado_presion.empty:
            mapa_pozos_all_presion = listado_presion[
                listado_presion[COL_YAC].astype(str).str.strip() == str(yac_sel).strip()
            ].copy()
            mapa_pozos_all_presion = mapa_pozos_all_presion.merge(
                acum_pozos,
                on=COL_POZO,
                how="left"
            )
            mapa_pozos_all_presion[
                ["NP_BLS", "WP_BLS", "GP_PC", "WINJ_BLS", "ULTIMA_RGA"]
            ] = mapa_pozos_all_presion[
                ["NP_BLS", "WP_BLS", "GP_PC", "WINJ_BLS", "ULTIMA_RGA"]
            ].fillna(0)
            terminaciones_coord = set(mapa_todos[COL_POZO].dropna().astype(str).str.strip())
            mapa_pozos_all_presion = mapa_pozos_all_presion[
                ~mapa_pozos_all_presion[COL_POZO].astype(str).str.strip().isin(terminaciones_coord)
            ].dropna(subset=["CIMA X UTM", "CIMA Y UTM"]).copy()

    def preparar_localizaciones_presion(tipo_localizaciones, filtrar_yacimiento=True):
        loc = load_localizaciones()

        if loc.empty:
            return pd.DataFrame()

        if filtrar_yacimiento:
            loc = loc[
                loc["YACIMIENTO"].astype(str).str.upper() == str(yac_sel).upper()
            ].copy()

        if loc.empty:
            return pd.DataFrame()

        if tipo_localizaciones == "196":
            valores_196 = set(
                v.upper()
                for v in loc["COLUMNA 1"].dropna().astype(str).str.strip()
                if v and v.upper() not in ["NAN", "NONE"]
            ) if "COLUMNA 1" in loc.columns else set()

            if valores_196:
                loc = loc[
                    loc["COLUMNA 1"].astype(str).str.strip().str.upper().isin(valores_196)
                ].copy()

        loc["X_MAPA_PRESION"] = pd.to_numeric(loc["FONDO X"], errors="coerce")
        loc["Y_MAPA_PRESION"] = pd.to_numeric(loc["FONDO Y"], errors="coerce")
        loc = loc.dropna(subset=["X_MAPA_PRESION", "Y_MAPA_PRESION"]).copy()

        return loc

    def preparar_inyectores_operando_presion():
        iny = cargar_inyectores()

        if iny.empty or "Operando" not in iny.columns:
            return pd.DataFrame()

        iny = iny.copy()
        iny["Operando"] = iny["Operando"].fillna("").astype(str).str.strip()
        iny = iny[iny["Operando"] != ""].copy()

        if iny.empty:
            return pd.DataFrame()

        iny = iny[
            iny["Yacimiento"].astype(str).str.upper() == str(yac_sel).upper()
        ].copy()

        if iny.empty or "TERMINACION" not in iny.columns:
            return pd.DataFrame()

        coord_iny = coord[["TERMINACION", "POZO", "CIMA X UTM", "CIMA Y UTM"]].copy()
        coord_iny["TERMINACION"] = coord_iny["TERMINACION"].astype(str).str.strip()
        coord_iny = coord_iny.drop_duplicates(subset=["TERMINACION"])

        iny["TERMINACION"] = iny["TERMINACION"].astype(str).str.strip()
        iny["POZO_INY"] = iny["Pozo"].astype(str).str.strip()

        iny_mapa = iny.merge(
            coord_iny,
            on="TERMINACION",
            how="left"
        )
        iny_mapa["POZO"] = iny_mapa["POZO"].fillna(iny_mapa["POZO_INY"])
        iny_mapa["CIMA X UTM"] = pd.to_numeric(iny_mapa["CIMA X UTM"], errors="coerce")
        iny_mapa["CIMA Y UTM"] = pd.to_numeric(iny_mapa["CIMA Y UTM"], errors="coerce")

        return iny_mapa.dropna(subset=["CIMA X UTM", "CIMA Y UTM"]).copy()

    def preparar_muestreos_agua_presion():
        muestreos = load_muestreos_agua()

        if muestreos.empty:
            return pd.DataFrame()

        muestreos = muestreos.copy()
        muestreos["TERMINACION"] = muestreos["TERMINACION"].astype(str).str.strip()
        muestreos["% AGUA LAB"] = pd.to_numeric(muestreos["% AGUA LAB"], errors="coerce")
        muestreos["FECHA MUESTREO"] = convertir_fechas(muestreos["FECHA MUESTREO"])
        muestreos = muestreos.dropna(subset=["TERMINACION", "% AGUA LAB", "FECHA MUESTREO"])

        if fecha_inicio_muestreos_presion is not None:
            fecha_ini = pd.to_datetime(fecha_inicio_muestreos_presion).normalize()
            muestreos = muestreos[muestreos["FECHA MUESTREO"] >= fecha_ini].copy()

        if muestreos.empty:
            return pd.DataFrame()

        muestreos_ult = (
            muestreos.sort_values(["TERMINACION", "FECHA MUESTREO"])
            .groupby("TERMINACION", as_index=False)
            .tail(1)
        )

        coord_muestreos = mapa_todos[
            ["TERMINACION", "POZO", "YACIMIENTO", "CIMA X UTM", "CIMA Y UTM"]
        ].drop_duplicates(subset=["TERMINACION"]).copy()
        coord_muestreos["TERMINACION"] = coord_muestreos["TERMINACION"].astype(str).str.strip()

        muestreos_mapa = muestreos_ult.merge(
            coord_muestreos,
            on="TERMINACION",
            how="inner",
            suffixes=("_MUESTREO", "")
        )

        muestreos_mapa = muestreos_mapa[
            muestreos_mapa["YACIMIENTO"].astype(str).str.upper() == str(yac_sel).upper()
        ].copy()

        if muestreos_mapa.empty:
            return pd.DataFrame()

        max_agua = muestreos_mapa["% AGUA LAB"].max()
        muestreos_mapa["SIZE_MUESTREO"] = np.where(
            max_agua > 0,
            10 + (muestreos_mapa["% AGUA LAB"] / max_agua) * 28,
            10
        )
        muestreos_mapa["ETIQUETA_MUESTREO"] = muestreos_mapa["% AGUA LAB"].map(lambda v: f"{v:,.1f}%")

        return muestreos_mapa.dropna(subset=["CIMA X UTM", "CIMA Y UTM"]).copy()

    localizaciones_presion = []
    if mostrar_loc_315_presion:
        loc_315_presion = preparar_localizaciones_presion("315")
        if not loc_315_presion.empty:
            loc_315_presion["TIPO_LOCALIZACION"] = "315"
            localizaciones_presion.append(loc_315_presion)

    if mostrar_loc_196_presion:
        loc_196_presion = preparar_localizaciones_presion(
            "196", filtrar_yacimiento=False
        )
        if not loc_196_presion.empty:
            loc_196_presion["TIPO_LOCALIZACION"] = "196"
            localizaciones_presion.append(loc_196_presion)

    if anios_localizaciones_presion_sel:
        loc_anios_presion = preparar_localizaciones_presion("315")
        if not loc_anios_presion.empty:
            loc_anios_presion = loc_anios_presion[
                pd.to_numeric(loc_anios_presion["ANO"], errors="coerce")
                .isin(anios_localizaciones_presion_sel)
            ].copy()
            for anio_loc_presion in sorted(anios_localizaciones_presion_sel):
                loc_anio_presion = loc_anios_presion[
                    pd.to_numeric(loc_anios_presion["ANO"], errors="coerce") == anio_loc_presion
                ].copy()
                if not loc_anio_presion.empty:
                    loc_anio_presion["TIPO_LOCALIZACION"] = f"Campaña {anio_loc_presion}"
                    localizaciones_presion.append(loc_anio_presion)

    localizaciones_presion = (
        pd.concat(localizaciones_presion, ignore_index=True)
        if localizaciones_presion else pd.DataFrame()
    )
    if not localizaciones_presion.empty and anios_localizaciones_presion_sel:
        localizaciones_presion = localizaciones_presion.drop_duplicates(
            subset=["POZO", "TERMINACION", "ANO"], keep="last"
        )

    inyectores_operando_presion = (
        preparar_inyectores_operando_presion()
        if mostrar_inyectores_operando_presion else pd.DataFrame()
    )

    muestreos_agua_presion = (
        preparar_muestreos_agua_presion()
        if mostrar_muestreos_agua_presion else pd.DataFrame()
    )

    if pres_mapa.empty:
        st.warning("Las presiones seleccionadas no tienen coordenadas en Coord.")
        return

        # =========================
    # KPI: POZOS CON PRESIÓN EN MAPA
    # =========================
    n_pozos_presion = pres_mapa["POZO"].nunique()
    n_terminaciones_presion = pres_mapa["TERMINACION"].nunique()
    n_mediciones_prom = pres_mapa["N_MEDICIONES"].sum()

    with col_mapa_presion:
        k1, k2, k3 = st.columns(3)

        with k1:
            st.metric("Pozos con presión en mapa", f"{n_pozos_presion:,.0f}")

        with k2:
            st.metric("Terminaciones graficadas", f"{n_terminaciones_presion:,.0f}")

        with k3:
            st.metric("Mediciones usadas/promediadas", f"{n_mediciones_prom:,.0f}")
    # =========================
    # ESTADO DE POZOS
    # =========================
    try:
        pres_mapa = aplicar_estados_pozos(pres_mapa)

    except Exception:
        pres_mapa["ESTADO"] = "Sin estado"
        pres_mapa["SAP"] = "Sin SAP"

    pres_mapa["ESTADO"] = pres_mapa["ESTADO"].fillna("Sin estado")
    pres_mapa["SAP"] = pres_mapa["SAP"].fillna("Sin SAP")

    # =========================
    # CAMPAÑAS 2011-2020
    # =========================
    if mostrar_campanias:
        term = load_term_perforados()

        pres_mapa = pres_mapa.merge(
            term,
            on="TERMINACION",
            how="left"
        )

        pres_mapa["PERFORADO_TERM"] = pres_mapa["PERFORADO_TERM"].fillna("No")
    else:
        pres_mapa["PERFORADO_TERM"] = "No"

    # =========================
    # CONTORNO
    # =========================
    contorno = load_table(TABLA_CONTORNO)
    asignacion = load_table(TABLA_ASIGNACION)

    contorno = contorno.sort_values("Orden")
    asignacion = asignacion.sort_values("Orden")

    contorno_plot = pd.concat(
        [contorno, contorno.iloc[[0]]],
        ignore_index=True
    )

    asignacion_plot = pd.concat(
        [asignacion, asignacion.iloc[[0]]],
        ignore_index=True
    )

    fig = go.Figure()
    color_etiqueta_pozo_presion = "black"

    fig.add_trace(go.Scatter(
        x=contorno_plot["X"],
        y=contorno_plot["Y"],
        mode="lines",
        name="Campo",
        line=dict(color="black", width=3),
        hoverinfo="skip"
    ))

    fig.add_trace(go.Scatter(
        x=asignacion_plot["X"],
        y=asignacion_plot["Y"],
        mode="lines",
        name="Asignación",
        line=dict(color="red", width=3, dash="dash"),
        hoverinfo="skip"
    ))

    # HEAT MAP PRESIÓN CON KRIGING
    # =========================
    try:
        from matplotlib.path import Path

        x = pres_mapa["CIMA X UTM"].values.astype(float)
        y = pres_mapa["CIMA Y UTM"].values.astype(float)
        z = pres_mapa["PRESION_MAPA"].values.astype(float)

        if len(pres_mapa) >= 3:

            xi = np.linspace(contorno["X"].min(), contorno["X"].max(), 180)
            yi = np.linspace(contorno["Y"].min(), contorno["Y"].max(), 180)

            zi, ss = evaluar_kriging_presion(pres_mapa, xi, yi, modo="grid")

            XI, YI = np.meshgrid(xi, yi)

            poly = Path(contorno[["X", "Y"]].values)
            puntos_grid = np.vstack((XI.ravel(), YI.ravel())).T
            mask = poly.contains_points(puntos_grid).reshape(XI.shape)

            # Recortar fuera del contorno
            #zi_masked = np.where(mask, zi, np.nan)
            #p50 = np.nanpercentile(z, 50)

            #zi = np.where(np.isnan(zi), p50, zi)

            # Aquí se recorta al contorno
            zi_masked = np.where(mask, zi, np.nan)
            #zi_masked = np.where(mask, zi, np.nan)

            fig.add_trace(go.Contour(
                x=xi,
                y=yi,
                z=zi_masked,
                colorscale="Turbo",
                opacity=0.75,
                contours=(
                    dict(
                        coloring="fill", showlines=True, showlabels=True,
                        labelformat=",.0f",
                        labelfont=dict(size=11, color="#111827")
                    )
                    if presentacion_presion == "Contour"
                    else dict(coloring="heatmap", showlines=False)
                ),
                line=(
                    dict(width=1, color="#475569")
                    if presentacion_presion == "Contour"
                    else dict(width=0)
                ),
                colorbar=dict(title="Presión (kg/cm²)"),
                name="Kriging presión",
                hovertemplate="<b>Presión Kriging:</b> %{z:,.1f} kg/cm²<extra></extra>"
            ))

    except Exception as e:
        st.warning(f"No se pudo interpolar con Kriging: {e}")

        # =========================
    # TODOS LOS POZOS DEL YACIMIENTO
    # =========================
    fig.add_trace(go.Scatter(
        x=mapa_todos["CIMA X UTM"],
        y=mapa_todos["CIMA Y UTM"],
        mode="markers+text" if mostrar_nombres_pozos_presion else "markers",
        text=mapa_todos["POZO"] if mostrar_nombres_pozos_presion else None,
        textposition="top center",
        textfont=dict(
            size=13,
            color=color_etiqueta_pozo_presion,
            family="Arial"
        ),
        marker=dict(
            size=6,
            symbol="circle",
            color="white",
            line=dict(color="black", width=1.2),
            opacity=1
        ),
        name="Todos los pozos",
        customdata=mapa_todos[
            ["POZO", "TERMINACION", "YACIMIENTO", "NP_BLS", "WP_BLS", "GP_PC"]
        ],
        hovertemplate=
            "<b>Pozo:</b> %{customdata[0]}<br>" +
            "<b>Terminación:</b> %{customdata[1]}<br>" +
            "<b>Yacimiento:</b> %{customdata[2]}<br>" +
            "<b>Np:</b> %{customdata[3]:,.0f} bls<br>" +
            "<b>Wp:</b> %{customdata[4]:,.0f} bls<br>" +
            "<b>Gp:</b> %{customdata[5]:,.0f} pc<br>" +
            "<extra></extra>",
        showlegend=True
    ))

    if mostrar_pozos_all_presion and not mapa_pozos_all_presion.empty:
        fig.add_trace(go.Scatter(
            x=mapa_pozos_all_presion["CIMA X UTM"],
            y=mapa_pozos_all_presion["CIMA Y UTM"],
            mode="markers+text" if mostrar_nombres_pozos_presion else "markers",
            text=mapa_pozos_all_presion["POZO"] if mostrar_nombres_pozos_presion else None,
            textposition="top center",
            textfont=dict(size=13, color=color_etiqueta_pozo_presion, family="Arial"),
            marker=dict(
                size=7,
                symbol="circle",
                color="white",
                line=dict(color="#1F77B4", width=1.8),
                opacity=1
            ),
            name="Pozos (All) por cima",
            customdata=mapa_pozos_all_presion[
                ["POZO", "TERMINACION", "YACIMIENTO", "NP_BLS", "WP_BLS", "GP_PC"]
            ],
            hovertemplate=(
                "<b>Pozo:</b> %{customdata[0]}<br>"
                "<b>Terminación:</b> %{customdata[1]}<br>"
                "<b>Yacimiento de cima:</b> %{customdata[2]}<br>"
                "<b>Np:</b> %{customdata[3]:,.0f} bls<br>"
                "<b>Wp:</b> %{customdata[4]:,.0f} bls<br>"
                "<b>Gp:</b> %{customdata[5]:,.0f} pc<br>"
                "<extra></extra>"
            ),
            showlegend=True
        ))

    if mostrar_np:
        # =========================
        # BURBUJA DE ACEITE ACUMULADO
        # =========================
        mapa_np = mapa_todos[mapa_todos["NP_BLS"] > 0].copy()

        max_np = mapa_np["NP_BLS"].max()

        if max_np > 0:
            mapa_np["SIZE_NP"] = 12 + (mapa_np["NP_BLS"] / max_np) * 70
        else:
            mapa_np["SIZE_NP"] = 12

        mapa_np["ETIQUETA_NP"] = mapa_np["NP_BLS"].map(lambda x: f"{x/1000:,.1f}")

        fig.add_trace(go.Scatter(
            x=mapa_np["CIMA X UTM"],
            y=mapa_np["CIMA Y UTM"],
            mode="markers+text",
            text=mapa_np["ETIQUETA_NP"],
            textposition="bottom center",
            textfont=dict(
                size=15,
                color="green",
                family="Arial Black"
            ),
            marker=dict(
                size=mapa_np["SIZE_NP"],
                sizemode="diameter",
                color="green",
                opacity=0.45,
                line=dict(color="black", width=1)
            ),
            name="Np (mb)",
            customdata=mapa_np[
                ["POZO", "TERMINACION", "YACIMIENTO", "NP_BLS"]
            ],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Terminación:</b> %{customdata[1]}<br>" +
                "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                "<b>Np:</b> %{customdata[3]:,.0f} bls<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    def agregar_burbuja_variable_mapa(
        df_mapa,
        columna_valor,
        nombre_capa,
        color,
        unidad,
        divisor_etiqueta=1.0,
        decimales_etiqueta=1,
        opacidad=0.45
    ):
        mapa_var = df_mapa[df_mapa[columna_valor] > 0].copy()

        if mapa_var.empty:
            return

        max_valor = mapa_var[columna_valor].max()

        if max_valor > 0:
            mapa_var["SIZE_VAR"] = 12 + (mapa_var[columna_valor] / max_valor) * 70
        else:
            mapa_var["SIZE_VAR"] = 12

        mapa_var["ETIQUETA_VAR"] = mapa_var[columna_valor].map(
            lambda x: f"{x / divisor_etiqueta:,.{decimales_etiqueta}f}"
        )

        fig.add_trace(go.Scatter(
            x=mapa_var["CIMA X UTM"],
            y=mapa_var["CIMA Y UTM"],
            mode="markers+text",
            text=mapa_var["ETIQUETA_VAR"],
            textposition="bottom center",
            textfont=dict(
                size=10,
                color="black",
                family="Arial"
            ),
            marker=dict(
                size=mapa_var["SIZE_VAR"],
                sizemode="diameter",
                color=color,
                opacity=opacidad,
                line=dict(color="black", width=1)
            ),
            name=nombre_capa,
            customdata=mapa_var[
                ["POZO", "TERMINACION", "YACIMIENTO", columna_valor]
            ],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Terminación:</b> %{customdata[1]}<br>" +
                "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                f"<b>{nombre_capa}:</b> " + "%{customdata[3]:,.1f} " + unidad + "<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    if mostrar_gp:
        agregar_burbuja_variable_mapa(
            mapa_todos,
            "GP_PC",
            "Producción acumulada de gas",
            "#8E44AD",
            "pc",
            divisor_etiqueta=1_000_000,
            decimales_etiqueta=1
        )

    if mostrar_wp:
        agregar_burbuja_variable_mapa(
            mapa_todos,
            "WP_BLS",
            "Producción acumulada de agua",
            "#1F77B4",
            "bls",
            divisor_etiqueta=1000,
            decimales_etiqueta=1
        )

    if mostrar_winj:
        agregar_burbuja_variable_mapa(
            mapa_todos,
            "WINJ_BLS",
            "Agua inyectada acumulada",
            "#00AEEF",
            "bls",
            divisor_etiqueta=1000,
            decimales_etiqueta=1
        )

    if mostrar_rga:
        agregar_burbuja_variable_mapa(
            mapa_todos,
            "ULTIMA_RGA",
            "Última RGA",
            "#FF7F0E",
            "pc/bl",
            divisor_etiqueta=1,
            decimales_etiqueta=0,
            opacidad=0.55
        )

    # =========================
    # PUNTOS DE PRESIÓN
    # =========================
    if mostrar_radios_drene_presion and "RADIO DRENE" in mapa_todos.columns:
        mapa_radios = mapa_todos.copy()
        mapa_radios["RADIO DRENE"] = pd.to_numeric(mapa_radios["RADIO DRENE"], errors="coerce")
        mapa_radios = mapa_radios[mapa_radios["RADIO DRENE"] > 0].copy()

        theta = np.linspace(0, 2 * np.pi, 90)
        radios_x, radios_y, radios_customdata = [], [], []

        for _, row in mapa_radios.iterrows():
            x0 = row["CIMA X UTM"]
            y0 = row["CIMA Y UTM"]
            radio = row["RADIO DRENE"]

            radios_x.extend((x0 + radio * np.cos(theta)).tolist() + [None])
            radios_y.extend((y0 + radio * np.sin(theta)).tolist() + [None])
            radios_customdata.extend(
                [[row.get("POZO", ""), radio]] * len(theta) + [[None, None]]
            )

        if radios_x:
            fig.add_trace(go.Scatter(
                x=radios_x,
                y=radios_y,
                mode="lines",
                line=dict(width=2, color="black", dash="dash"),
                name="Radios de drene",
                customdata=radios_customdata,
                hovertemplate=
                    "<b>Pozo:</b> %{customdata[0]}<br>" +
                    "<b>Radio de drene:</b> %{customdata[1]:,.0f} m<br>" +
                    "<extra></extra>",
                showlegend=True
            ))

    if not localizaciones_presion.empty:
        colores_localizaciones_presion = {
            "PND": "#00A65A",
            "PRB": "#FFD700",
            "POS": "#0057FF"
        }

        for tipo_loc in localizaciones_presion["TIPO_LOCALIZACION"].dropna().astype(str).unique():
            loc_tipo = localizaciones_presion[
                localizaciones_presion["TIPO_LOCALIZACION"].astype(str) == str(tipo_loc)
            ].copy()

            for categoria, color in colores_localizaciones_presion.items():
                tmp_loc = loc_tipo[
                    loc_tipo["CATEGORIA"].astype(str).str.upper() == categoria
                ].copy()

                if tmp_loc.empty:
                    continue

                fig.add_trace(go.Scatter(
                    x=tmp_loc["X_MAPA_PRESION"],
                    y=tmp_loc["Y_MAPA_PRESION"],
                    mode="markers+text" if mostrar_nombres_pozos_presion else "markers",
                    text=tmp_loc["POZO"] if mostrar_nombres_pozos_presion else None,
                    textposition="bottom center",
                    textfont=dict(
                        size=13,
                        color=color_etiqueta_pozo_presion,
                        family="Arial"
                    ),
                    marker=dict(
                        size=12,
                        symbol="diamond",
                        color=color,
                        line=dict(color="black", width=1)
                    ),
                    name=f"{tipo_loc} Localizaciones {categoria}",
                    customdata=tmp_loc[["POZO", "TERMINACION", "YACIMIENTO", "CATEGORIA", "ANO"]],
                    hovertemplate=
                        "<b>Localización:</b> %{customdata[0]}<br>" +
                        "<b>Terminación:</b> %{customdata[1]}<br>" +
                        "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                        "<b>Categoría:</b> %{customdata[3]}<br>" +
                        "<b>Año de entrada:</b> %{customdata[4]}<br>" +
                        "<extra></extra>",
                    showlegend=True
                ))

    if not inyectores_operando_presion.empty:
        fig.add_trace(go.Scatter(
            x=inyectores_operando_presion["CIMA X UTM"],
            y=inyectores_operando_presion["CIMA Y UTM"],
            mode="markers",
            marker=dict(
                size=26,
                symbol="circle-open",
                color="#800080",
                line=dict(color="#800080", width=4)
            ),
            name="Inyectores Operando",
            customdata=inyectores_operando_presion[["POZO", "Yacimiento", "Operando", "VI_BLS"]],
            hovertemplate=
                "<b>Inyector operando:</b> %{customdata[0]}<br>" +
                "<b>Yacimiento:</b> %{customdata[1]}<br>" +
                "<b>Operando:</b> %{customdata[2]}<br>" +
                "<b>Vi:</b> %{customdata[3]:,.0f} bls<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    if not muestreos_agua_presion.empty:
        fig.add_trace(go.Scatter(
            x=muestreos_agua_presion["CIMA X UTM"],
            y=muestreos_agua_presion["CIMA Y UTM"],
            mode="markers+text",
            text=muestreos_agua_presion["ETIQUETA_MUESTREO"],
            textposition="bottom center",
            textfont=dict(
                size=11,
                color="#0057FF",
                family="Arial Black"
            ),
            marker=dict(
                size=muestreos_agua_presion["SIZE_MUESTREO"],
                sizemode="diameter",
                symbol="circle",
                color="#8EDBFF",
                opacity=0.82,
                line=dict(color="#0057FF", width=2)
            ),
            name="Muestreos % Agua",
            customdata=muestreos_agua_presion[["POZO", "TERMINACION", "YACIMIENTO", "FECHA MUESTREO", "% AGUA LAB"]],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Terminación:</b> %{customdata[1]}<br>" +
                "<b>Yacimiento:</b> %{customdata[2]}<br>" +
                "<b>Fecha muestreo:</b> %{customdata[3]|%d/%m/%Y}<br>" +
                "<b>% Agua Lab:</b> %{customdata[4]:,.1f}%<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    fig.add_trace(go.Scatter(
        x=pres_mapa["CIMA X UTM"],
        y=pres_mapa["CIMA Y UTM"],
        mode="markers+text" if mostrar_nombres_pozos_presion else "markers",
        text=pres_mapa["POZO"] if mostrar_nombres_pozos_presion else None,
        textposition="bottom center",
        textfont=dict(
            size=11,
            color=color_etiqueta_pozo_presion,
            family="Arial Black"
        ),
        marker=dict(
            size=9,
            color=pres_mapa["PRESION_MAPA"],
            colorscale="Turbo",
            showscale=False,
            colorbar=dict(title="Presión"),
            line=dict(color="black", width=1)
        ),
        name="Presión medida",
        customdata=pres_mapa[
            [
                "POZO",
                "TERMINACION",
                "YACIMIENTO",
                "FECHA_PRESION",
                "PRESION_MAPA",
                "TEMPERATURA_MAPA",
                "N_MEDICIONES",
                "DIF_DIAS_REF",
                "ESTADO",
                "SAP"
            ]
        ],
        hovertemplate=
            "<b>Pozo:</b> %{customdata[0]}<br>" +
            "<b>Terminación:</b> %{customdata[1]}<br>" +
            "<b>Yacimiento:</b> %{customdata[2]}<br>" +
            "<b>Fecha presión:</b> %{customdata[3]|%d/%m/%Y}<br>" +
            "<b>Presión:</b> %{customdata[4]:,.1f}<br>" +
            "<b>Temperatura:</b> %{customdata[5]:,.1f}<br>" +
            "<b>Mediciones promedio:</b> %{customdata[6]}<br>" +
            "<b>Días vs ref.:</b> %{customdata[7]}<br>" +
            "<b>Estado:</b> %{customdata[8]}<br>" +
            "<b>SAP:</b> %{customdata[9]}<br>" +
            "<extra></extra>",
        showlegend=True
    ))

    if mostrar_estado:
        # =========================
        # ESTADO DE POZOS
        # =========================
        color_estado = {
            "OPERANDO": "#000000",
            "CCP": "#FFD700",
            "CSP": "#DC143C",
            "INY": "#0000FF",
            "PROG. TAPONAMIENTO": "#BA55D3",
            "TAPONADO": "#808080"
        }

        pres_mapa["COLOR_ESTADO"] = (
            pres_mapa["ESTADO"]
            .astype(str)
            .str.upper()
            .map(color_estado)
            .fillna("#7F8C8D")
        )

        fig.add_trace(go.Scatter(
            x=pres_mapa["CIMA X UTM"],
            y=pres_mapa["CIMA Y UTM"],
            mode="markers",
            marker=dict(
                size=8,
                symbol="circle",
                color=pres_mapa["COLOR_ESTADO"],
                line=dict(color="white", width=1.2),
                opacity=1
            ),
            name="Estado del pozo",
            customdata=pres_mapa[["POZO", "ESTADO", "SAP"]],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Estado:</b> %{customdata[1]}<br>" +
                "<b>SAP:</b> %{customdata[2]}<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    if mostrar_campanias:
        # =========================
        # POZOS CAMPAÑAS 2011-2020
        # =========================
        mapa_term = pres_mapa[pres_mapa["PERFORADO_TERM"] == "Sí"].copy()

        fig.add_trace(go.Scatter(
            x=mapa_term["CIMA X UTM"],
            y=mapa_term["CIMA Y UTM"],
            mode="markers",
            marker=dict(
                size=17,
                symbol="circle-open",
                color="red",
                line=dict(color="red", width=3)
            ),
            name="Campañas 2011-2020",
            customdata=mapa_term[["POZO", "TERMINACION"]],
            hovertemplate=
                "<b>Pozo:</b> %{customdata[0]}<br>" +
                "<b>Terminación:</b> %{customdata[1]}<br>" +
                "<extra></extra>",
            showlegend=True
        ))

    # La estrella se agrega al final para mantenerla por encima de todas las
    # burbujas y capas del mapa.
    datos_zoom_presion = opciones_zoom_presion.get(zoom_objetivo_presion)
    if datos_zoom_presion is not None:
        x_zoom_presion, y_zoom_presion, nombre_zoom_presion, tipo_zoom_presion = datos_zoom_presion
        fig.add_trace(go.Scatter(
            x=[x_zoom_presion],
            y=[y_zoom_presion],
            mode="markers+text",
            text=[nombre_zoom_presion],
            textposition="top center",
            textfont=dict(size=16, color="#D35400", family="Arial Black"),
            marker=dict(
                size=22,
                symbol="star",
                color="#FFD700",
                line=dict(color="black", width=2)
            ),
            name=f"Zoom: {nombre_zoom_presion}",
            hovertemplate=(
                f"<b>{tipo_zoom_presion}:</b> %{{text}}<br>"
                "<extra></extra>"
            ),
            showlegend=True
        ))

    fig.update_layout(
        title=f"<b>Mapa de presión - {yac_sel}</b>",
        template="plotly_white",
        height=900,
        margin=dict(l=20, r=20, t=70, b=20),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(size=13, color="black", family="Arial Black")
        ),
        font=dict(size=13, color="black", family="Arial Black"),
        plot_bgcolor="white",
        paper_bgcolor="white"
    )

    fig.update_xaxes(
        title_text="UTM X",
        showgrid=False,
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    fig.update_yaxes(
        title_text="UTM Y",
        scaleanchor="x",
        scaleratio=1,
        showgrid=False,
        showline=True,
        linewidth=1,
        linecolor="black"
    )

    if datos_zoom_presion is not None:
        radio_zoom_presion = 1000
        fig.update_xaxes(
            range=[x_zoom_presion - radio_zoom_presion, x_zoom_presion + radio_zoom_presion]
        )
        fig.update_yaxes(
            range=[y_zoom_presion - radio_zoom_presion, y_zoom_presion + radio_zoom_presion]
        )

    with col_mapa_presion:
        st.plotly_chart(
            fig,
            use_container_width=True,
            config={
                "scrollZoom": True,
                "displaylogo": False,
                "modeBarButtonsToRemove": ["lasso2d", "select2d"]
            }
        )

        with st.expander("Ver datos usados para el mapa de presión"):
            st.dataframe(
                pres_mapa.sort_values("PRESION_MAPA", ascending=False),
                use_container_width=True,
                height=350
            )
def reservas():
    def _normalizar_txt_reservas(valor):
        valor = "" if pd.isna(valor) else str(valor)
        valor = unicodedata.normalize("NFKD", valor)
        valor = "".join(c for c in valor if not unicodedata.combining(c))
        return valor.strip().upper()

    def _preparar_tabla_reservas():
        raw = load_table(TABLA_RESERVAS).copy()
        if raw.empty:
            return pd.DataFrame()

        # La hoja Reservas puede venir con encabezados reales en la primera fila
        # cuando Excel genera columnas tipo "Unnamed".
        cols_norm = [_normalizar_txt_reservas(c) for c in raw.columns]
        if not any("YACIMIENTO" in c for c in cols_norm):
            fila_header = None
            for idx, row in raw.iterrows():
                valores = [_normalizar_txt_reservas(v) for v in row.tolist()]
                if any("YACIMIENTO" in v for v in valores) and any(v == "CAT" for v in valores):
                    fila_header = idx
                    break

            if fila_header is not None:
                nuevos_cols = [
                    str(v).strip() if pd.notna(v) and str(v).strip() else f"COL_{i}"
                    for i, v in enumerate(raw.iloc[fila_header].tolist())
                ]
                raw = raw.iloc[fila_header + 1:].copy()
                raw.columns = nuevos_cols

        mapa_cols = {}
        for col in raw.columns:
            n = _normalizar_txt_reservas(col)
            if "YACIMIENTO" in n:
                mapa_cols[col] = "Yacimiento"
            elif n == "CAT" or "CATEGORIA" in n:
                mapa_cols[col] = "Cat"
            elif "ORIGINAL" in n and ("MMB" in n or "ACEITE" in n or "PETROLEO" in n):
                mapa_cols[col] = "Original aceite (mmb)"
            elif "ORIGINAL" in n and ("MMMPC" in n or "GAS" in n):
                mapa_cols[col] = "Original gas (mmmpc)"
            elif "ORIGINAL" not in n and ("MMB" in n or "ACEITE" in n or "PETROLEO" in n):
                mapa_cols[col] = "Reserva aceite (mmb)"
            elif "ORIGINAL" not in n and ("MMMPC" in n or "GAS" in n):
                mapa_cols[col] = "Reserva gas (mmmpc)"

        df_res = raw.rename(columns=mapa_cols)
        df_res = df_res.loc[:, ~df_res.columns.duplicated()].copy()
        columnas_req = ["Yacimiento", "Cat", "Reserva aceite (mmb)", "Reserva gas (mmmpc)"]
        if not all(c in df_res.columns for c in columnas_req):
            st.error(
                "No pude identificar todas las columnas de Reservas. "
                "Se requieren: Yacimiento, Cat, Reserva (mmb) y Reserva (mmmpc)."
            )
            st.dataframe(raw.head(20), use_container_width=True)
            return pd.DataFrame()

        columnas_opt = ["Original aceite (mmb)", "Original gas (mmmpc)"]
        for col_opt in columnas_opt:
            if col_opt not in df_res.columns:
                df_res[col_opt] = 0

        df_res = df_res[columnas_req + columnas_opt].copy()
        df_res["Yacimiento"] = df_res["Yacimiento"].astype(str).str.strip()
        df_res["Cat"] = df_res["Cat"].astype(str).str.strip().str.upper()
        df_res["Reserva aceite (mmb)"] = pd.to_numeric(df_res["Reserva aceite (mmb)"], errors="coerce").fillna(0)
        df_res["Reserva gas (mmmpc)"] = pd.to_numeric(df_res["Reserva gas (mmmpc)"], errors="coerce").fillna(0)
        df_res["Original aceite (mmb)"] = pd.to_numeric(df_res["Original aceite (mmb)"], errors="coerce").fillna(0)
        df_res["Original gas (mmmpc)"] = pd.to_numeric(df_res["Original gas (mmmpc)"], errors="coerce").fillna(0)
        df_res = df_res[(df_res["Yacimiento"].ne("")) & (df_res["Cat"].ne(""))].copy()
        return df_res

    colores_cat = {
        "PDP": "#008A2E",
        "PDNP": "#7CB342",
        "PND": "#F2A900",
        "PB": "#FF4B00",
        "POS": "#9E9E9E",
        "1P": "#4F9F38",
        "2P": "#FF4B00",
        "3P": "#8E24AA",
    }
    definiciones = {
        "PDP": "Probadas Desarrolladas Produciendo",
        "PDNP": "Probadas Desarrolladas No Produciendo",
        "PND": "Probadas No Desarrolladas",
        "PB": "Probables",
        "POS": "Posibles",
    }
    orden_base = ["PDP", "PDNP", "PND", "PB", "POS"]

    def _valor_cat(df_cat, cat, col_valor):
        s = df_cat.loc[df_cat["Cat"].eq(cat), col_valor]
        return float(s.iloc[0]) if not s.empty else 0.0

    def _totales_desde_base(df_cat, col_valor):
        vals = {cat: _valor_cat(df_cat, cat, col_valor) for cat in orden_base}
        vals["1P"] = _valor_cat(df_cat, "1P", col_valor) or (vals["PDP"] + vals["PDNP"] + vals["PND"])
        vals["2P"] = _valor_cat(df_cat, "2P", col_valor) or (vals["1P"] + vals["PB"])
        vals["3P"] = _valor_cat(df_cat, "3P", col_valor) or (vals["2P"] + vals["POS"])
        return vals

    def _totales_originales(df_cat, col_valor):
        vals = {cat: _valor_cat(df_cat, cat, col_valor) for cat in ["1P", "2P", "3P"]}
        if not any(vals.values()):
            vals_reserva = _totales_desde_base(df_cat, col_valor)
            vals = {cat: vals_reserva.get(cat, 0) for cat in ["1P", "2P", "3P"]}
        return vals

    def _fig_reserva_yacimiento(yacimiento, df_yac, col_valor, unidad, y_max=None):
        vals = _totales_desde_base(df_yac, col_valor)
        y_vals = [vals[c] for c in orden_base] + [vals["3P"]]
        medidas = ["relative", "relative", "relative", "relative", "relative", "total"]
        x_vals = orden_base + ["3P TOTAL"]
        colores = [colores_cat[c] for c in orden_base] + [colores_cat["3P"]]

        bases, altos, acumulados = [], [], []
        acumulado = 0.0
        for valor, medida in zip(y_vals, medidas):
            if medida == "total":
                bases.append(0)
                altos.append(valor)
                acumulado = valor
            else:
                bases.append(acumulado)
                altos.append(valor)
                acumulado += valor
            acumulados.append(acumulado)

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=x_vals,
                y=altos,
                base=bases,
                marker=dict(
                    color=colores,
                    opacity=0.96,
                    line=dict(color="rgba(255,255,255,0.95)", width=1.2),
                ),
                text=[f"{v:,.3f}" for v in y_vals],
                textposition="outside",
                textfont=dict(color="#111827", size=11, family="Segoe UI"),
                customdata=np.array(y_vals).reshape(-1, 1),
                hovertemplate="<b>%{x}</b><br>Reserva: %{customdata[0]:,.3f} " + unidad + "<extra></extra>",
            )
        )
        for i in range(len(x_vals) - 1):
            fig.add_shape(
                type="line",
                xref="x", yref="y",
                x0=i + 0.36, x1=i + 0.64,
                y0=acumulados[i], y1=acumulados[i],
                line=dict(color="rgba(50,50,50,0.35)", width=1, dash="dot"),
            )
        fig.update_layout(
            title=dict(
                text="",
                font=dict(size=13, color="#FFFFFF"),
            ),
            height=315,
            margin=dict(l=42, r=18, t=92, b=44),
            paper_bgcolor="#FFFFFF",
            plot_bgcolor="#F8FAFC",
            font=dict(size=10, color="#0B1F4D", family="Segoe UI"),
            showlegend=False,
            bargap=0.32,
            hoverlabel=dict(bgcolor="#252B31", font=dict(color="#FFFFFF")),
        )
        fig.update_xaxes(
            tickfont=dict(size=9, color="#0B1F4D"),
            showline=True,
            linewidth=1,
            linecolor="rgba(11,31,77,0.25)",
        )
        fig.update_yaxes(
            title=unidad,
            gridcolor="rgba(11,31,77,0.10)",
            zerolinecolor="rgba(11,31,77,0.25)",
            range=[0, y_max] if y_max else None,
            rangemode="tozero" if not y_max else None,
            showline=True,
            linewidth=1,
            linecolor="rgba(11,31,77,0.25)",
        )
        fig.add_shape(
            type="rect",
            xref="paper", yref="paper",
            x0=0, x1=1, y0=1.03, y1=1.32,
            fillcolor="#061B65",
            line=dict(color="#061B65"),
            layer="below",
        )
        fig.add_annotation(
            x=0.5, y=1.235,
            xref="paper", yref="paper",
            text=f"<b>{yacimiento.upper()}</b> | Reserva ({unidad})",
            showarrow=False,
            font=dict(size=13, color="#FFFFFF", family="Segoe UI"),
            align="center",
        )
        fig.add_annotation(
            x=0.5, y=1.105,
            xref="paper", yref="paper",
            text=f"<b>3P = {vals['3P']:,.3f} {unidad}</b>",
            showarrow=False,
            font=dict(size=13, color="#FFFFFF", family="Segoe UI"),
            align="center",
        )
        return fig

    def _fig_resumen_total(titulo, x_vals, y_vals, medidas, colores, unidad, y_max=None):
        bases, altos, acumulados = [], [], []
        acumulado = 0.0
        for valor, medida in zip(y_vals, medidas):
            if medida == "total":
                bases.append(0)
                altos.append(valor)
                acumulado = valor
            else:
                bases.append(acumulado)
                altos.append(valor)
                acumulado += valor
            acumulados.append(acumulado)

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=x_vals,
                y=altos,
                base=bases,
                marker=dict(
                    color=colores,
                    opacity=0.96,
                    line=dict(color="rgba(255,255,255,0.95)", width=1.2),
                ),
                text=[f"{v:,.3f}" for v in y_vals],
                textposition="outside",
                textfont=dict(color="#111827", size=11, family="Segoe UI"),
                customdata=np.array(y_vals).reshape(-1, 1),
                hovertemplate="<b>%{x}</b><br>Reserva: %{customdata[0]:,.3f} " + unidad + "<extra></extra>",
            )
        )
        for i in range(len(x_vals) - 1):
            fig.add_shape(
                type="line",
                xref="x", yref="y",
                x0=i + 0.36, x1=i + 0.64,
                y0=acumulados[i], y1=acumulados[i],
                line=dict(color="rgba(50,50,50,0.38)", width=1, dash="dot"),
            )
        fig.update_layout(
            title=dict(text=titulo, x=0.5, font=dict(size=15, color=colores[-1])),
            height=270,
            margin=dict(l=42, r=18, t=58, b=44),
            paper_bgcolor="#FFFFFF",
            plot_bgcolor="#F8FAFC",
            font=dict(size=10, color="#0B1F4D", family="Segoe UI"),
            showlegend=False,
            bargap=0.34,
            hoverlabel=dict(bgcolor="#252B31", font=dict(color="#FFFFFF")),
        )
        fig.update_yaxes(
            title=unidad,
            gridcolor="rgba(11,31,77,0.10)",
            range=[0, y_max] if y_max else None,
            rangemode="tozero" if not y_max else None,
            showline=True,
            linewidth=1,
            linecolor="rgba(11,31,77,0.25)",
        )
        fig.update_xaxes(
            tickfont=dict(size=9, color="#0B1F4D"),
            showline=True,
            linewidth=1,
            linecolor="rgba(11,31,77,0.25)",
        )
        return fig

    df_reservas = _preparar_tabla_reservas()
    if df_reservas.empty:
        st.warning("No hay datos disponibles en la tabla Reservas.")
        return

    st.markdown(
        """
        <style>
        .reservas-hero {
            background: linear-gradient(90deg, #F8FAFC 0%, #FFFFFF 45%, #F8FAFC 100%);
            border: 1px solid #E5E7EB;
            border-radius: 14px;
            padding: 10px 14px;
            margin-bottom: 10px;
            text-align: center;
        }
        .reservas-hero h1 {
            color: #061B65;
            margin: 0;
            font-size: 28px;
            line-height: 1.0;
            font-weight: 900;
            letter-spacing: .8px;
        }
        .reservas-hero p {
            color: #4B5563;
            margin: 2px 0 0 0;
            font-size: 16px;
            font-weight: 750;
        }
        .reservas-card {
            border-radius: 12px;
            color: white;
            padding: 16px 18px;
            text-align: center;
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.12);
            min-height: 88px;
        }
        .reservas-card .label {font-size: 13px; font-weight: 800;}
        .reservas-card .value {font-size: 28px; font-weight: 900; line-height: 1.0;}
        .reservas-card .unit {font-size: 12px; font-weight: 800;}
        .reservas-general-label {
            background: linear-gradient(135deg, #061B65, #0B2C83);
            border-radius: 12px;
            color: white;
            padding: 16px 18px;
            min-height: 88px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            font-size: 18px;
            font-weight: 900;
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.12);
        }
        .reservas-yac-card {
            background: #FFFFFF;
            border: 1px solid #E5E7EB;
            border-radius: 14px;
            padding: 10px 10px 4px 10px;
            margin-bottom: 10px;
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.07);
        }
        .reservas-yac-title {
            background: linear-gradient(90deg, #061B65, #0B2C83);
            color: white;
            border-radius: 10px;
            padding: 8px 10px;
            text-align: center;
            font-size: 13px;
            font-weight: 900;
            letter-spacing: .2px;
            margin-bottom: 8px;
        }
        .reservas-chip-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 5px;
            margin-bottom: 6px;
        }
        .reservas-chip {
            border-radius: 8px;
            padding: 5px 4px;
            color: white;
            text-align: center;
            line-height: 1.05;
            box-shadow: inset 0 0 0 1px rgba(255,255,255,0.18);
        }
        .reservas-chip .cat {font-size: 10px; font-weight: 900;}
        .reservas-chip .val {font-size: 11px; font-weight: 900;}
        .reservas-chip .unit {font-size: 8px; font-weight: 800;}
        .reservas-table-wrap {
            border: 1px solid #1F252B;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.08);
            margin-bottom: 14px;
        }
        table.reservas-table {
            width: 100%;
            border-collapse: collapse;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 13px;
            background: #FFFFFF;
        }
        table.reservas-table thead th {
            background: linear-gradient(90deg, #2F363D 0%, #252B31 100%);
            color: #FFFFFF;
            font-weight: 850;
            text-align: center;
            padding: 9px 10px;
            border: 1px solid #1F252B;
        }
        table.reservas-table tbody td {
            padding: 8px 10px;
            border: 1px solid #E5E7EB;
            color: #111827;
            text-align: right;
        }
        table.reservas-table tbody td:first-child,
        table.reservas-table tbody td:nth-child(2) {
            text-align: left;
            font-weight: 650;
        }
        table.reservas-table tbody tr:nth-child(even) {
            background: #F8FAFC;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    fluido_actual = st.session_state.get("reservas_fluido", "Aceite")
    tipo_volumen_actual = st.session_state.get("reservas_tipo_volumen", "Reserva")
    fluido = fluido_actual
    titulo_banner_reservas = "RESERVAS POR YACIMIENTO" if tipo_volumen_actual == "Reserva" else "VOLUMEN ORIGINAL POR YACIMIENTO"
    subtitulo_actual = (
        "Millones de barriles de petróleo (mmb)"
        if fluido_actual == "Aceite"
        else "Miles de millones de pies cúbicos (mmmpc)"
    )

    st.markdown(
        f"""
        <div class="reservas-hero">
            <h1>{titulo_banner_reservas}</h1>
            <p>{subtitulo_actual}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    col_ctrl1, col_ctrl2, col_ctrl3 = st.columns([1.25, 1.45, 2.3])
    with col_ctrl1:
        fluido = st.radio(
            "Filtro Fluido",
            ["Aceite", "Gas"],
            horizontal=True,
            key="reservas_fluido"
        )
    with col_ctrl2:
        tipo_volumen = st.radio(
            "Categoría",
            ["Reserva", "Volumen original"],
            horizontal=True,
            key="reservas_tipo_volumen"
        )

    if tipo_volumen == "Volumen original":
        col_valor = "Original aceite (mmb)" if fluido == "Aceite" else "Original gas (mmmpc)"
    else:
        col_valor = "Reserva aceite (mmb)" if fluido == "Aceite" else "Reserva gas (mmmpc)"
    unidad = "mmb" if fluido == "Aceite" else "mmmpc"

    def _mostrar_tabla_reservas(df_tabla, columnas_numericas=None, columnas_pct=None):
        df_html = df_tabla.copy()
        columnas_numericas = columnas_numericas or []
        columnas_pct = columnas_pct or []
        for col in columnas_numericas:
            if col in df_html.columns:
                df_html[col] = pd.to_numeric(df_html[col], errors="coerce").map(
                    lambda v: "" if pd.isna(v) else f"{v:,.3f}"
                )
        for col in columnas_pct:
            if col in df_html.columns:
                df_html[col] = pd.to_numeric(df_html[col], errors="coerce").map(
                    lambda v: "" if pd.isna(v) else f"{v:,.1f}%"
                )
        html_tabla = df_html.to_html(index=False, escape=False, classes="reservas-table", border=0)
        st.markdown(f"<div class='reservas-table-wrap'>{html_tabla}</div>", unsafe_allow_html=True)

    if tipo_volumen == "Volumen original":
        yac_original = []
        for yac in df_reservas["Yacimiento"].dropna().unique():
            vals_yac = _totales_originales(df_reservas[df_reservas["Yacimiento"].eq(yac)], col_valor)
            yac_original.append({"Yacimiento": yac, **vals_yac})

        df_yac_original = pd.DataFrame(yac_original).sort_values("3P", ascending=False).reset_index(drop=True)
        vals_total_original = {
            "1P": float(df_yac_original["1P"].sum()) if "1P" in df_yac_original.columns else 0,
            "2P": float(df_yac_original["2P"].sum()) if "2P" in df_yac_original.columns else 0,
            "3P": float(df_yac_original["3P"].sum()) if "3P" in df_yac_original.columns else 0,
        }

        st.markdown("### Volumen original por campo")
        col_lbl, col_1p, col_2p, col_3p = st.columns([0.9, 1.15, 1.15, 1.15])
        with col_lbl:
            st.markdown("<div class='reservas-general-label'>VOLUMEN<br>ORIGINAL</div>", unsafe_allow_html=True)

        cards_original = [
            (col_1p, "Original 1P", vals_total_original["1P"], "#67A83B"),
            (col_2p, "Original 2P", vals_total_original["2P"], "#FF4B00"),
            (col_3p, "Original 3P", vals_total_original["3P"], "#8E24AA"),
        ]
        for col, label, val, color in cards_original:
            with col:
                st.markdown(
                    f"""
                    <div class="reservas-card" style="background: linear-gradient(135deg, {color}, {color}CC);">
                        <div class="label">{label}</div>
                        <div class="value">{val:,.3f}</div>
                        <div class="unit">{unidad}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

        st.markdown("### Volumen original por yacimiento")
        _mostrar_tabla_reservas(
            df_yac_original[["Yacimiento", "1P", "2P", "3P"]],
            columnas_numericas=["1P", "2P", "3P"],
        )
        st.caption("Volumen original mostrado únicamente para categorías 1P, 2P y 3P.")
        return

    resumen_base = (
        df_reservas[df_reservas["Cat"].isin(orden_base)]
        .groupby("Cat", as_index=False)[col_valor]
        .sum()
    )
    vals_total = {cat: float(resumen_base.loc[resumen_base["Cat"].eq(cat), col_valor].sum()) for cat in orden_base}
    vals_total["1P"] = vals_total["PDP"] + vals_total["PDNP"] + vals_total["PND"]
    vals_total["2P"] = vals_total["1P"] + vals_total["PB"]
    vals_total["3P"] = vals_total["2P"] + vals_total["POS"]
    y_max_resumen_total = vals_total["3P"] * 1.18 if vals_total["3P"] else 1

    st.markdown("### Resumen general")
    col_lbl, col_1p, col_2p, col_3p = st.columns([0.9, 1.15, 1.15, 1.15])
    with col_lbl:
        st.markdown("<div class='reservas-general-label'>RESUMEN<br>GENERAL</div>", unsafe_allow_html=True)
    resumen_cards = [
        (col_1p, "1P (PDP+PDNP+PND)", vals_total["1P"], "#67A83B"),
        (col_2p, "2P (1P+PB)", vals_total["2P"], "#FF4B00"),
        (col_3p, "3P (2P+POS)", vals_total["3P"], "#8E24AA"),
    ]
    for col, label, val, color in resumen_cards:
        with col:
            st.markdown(
                f"""
                <div class="reservas-card" style="background: linear-gradient(135deg, {color}, {color}CC);">
                    <div class="label">{label}</div>
                    <div class="value">{val:,.3f}</div>
                    <div class="unit">{unidad}</div>
                </div>
                """,
                unsafe_allow_html=True
            )

    yac_resumen = []
    for yac in df_reservas["Yacimiento"].dropna().unique():
        vals_yac = _totales_desde_base(df_reservas[df_reservas["Yacimiento"].eq(yac)], col_valor)
        yac_resumen.append({"Yacimiento": yac, **vals_yac})
    df_yac_resumen = pd.DataFrame(yac_resumen).sort_values("3P", ascending=False).reset_index(drop=True)
    yacimientos = df_yac_resumen["Yacimiento"].tolist()
    y_max_yacimientos = float(df_yac_resumen["3P"].max()) * 1.18 if not df_yac_resumen.empty else 1

    def _mostrar_tabla_reservas(df_tabla, columnas_numericas=None, columnas_pct=None):
        df_html = df_tabla.copy()
        columnas_numericas = columnas_numericas or []
        columnas_pct = columnas_pct or []
        for col in columnas_numericas:
            if col in df_html.columns:
                df_html[col] = pd.to_numeric(df_html[col], errors="coerce").map(
                    lambda v: "" if pd.isna(v) else f"{v:,.3f}"
                )
        for col in columnas_pct:
            if col in df_html.columns:
                df_html[col] = pd.to_numeric(df_html[col], errors="coerce").map(
                    lambda v: "" if pd.isna(v) else f"{v:,.1f}%"
                )
        html_tabla = df_html.to_html(index=False, escape=False, classes="reservas-table", border=0)
        st.markdown(f"<div class='reservas-table-wrap'>{html_tabla}</div>", unsafe_allow_html=True)

    st.markdown("### Resumen general por yacimiento")
    columnas_resumen_yac = ["Yacimiento", "PDP", "PDNP", "PND", "1P", "PB", "2P", "POS", "3P"]
    _mostrar_tabla_reservas(
        df_yac_resumen[columnas_resumen_yac],
        columnas_numericas=["PDP", "PDNP", "PND", "1P", "PB", "2P", "POS", "3P"],
    )

    st.markdown("### Resumen total por categoría")
    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        st.plotly_chart(
            _fig_resumen_total(
                f"<b>1P (PDP + PDNP + PND)</b><br>{vals_total['1P']:,.3f} {unidad}",
                ["PDP", "PDNP", "PND", "1P TOTAL"],
                [vals_total["PDP"], vals_total["PDNP"], vals_total["PND"], vals_total["1P"]],
                ["relative", "relative", "relative", "total"],
                [colores_cat["PDP"], colores_cat["PDNP"], colores_cat["PND"], colores_cat["1P"]],
                unidad,
                y_max_resumen_total,
            ),
            use_container_width=True
        )
    with c2:
        st.plotly_chart(
            _fig_resumen_total(
                f"<b>2P (1P + PB)</b><br>{vals_total['2P']:,.3f} {unidad}",
                ["1P TOTAL", "PB", "2P TOTAL"],
                [vals_total["1P"], vals_total["PB"], vals_total["2P"]],
                ["relative", "relative", "total"],
                [colores_cat["1P"], colores_cat["PB"], colores_cat["2P"]],
                unidad,
                y_max_resumen_total,
            ),
            use_container_width=True
        )
    with c3:
        st.plotly_chart(
            _fig_resumen_total(
                f"<b>3P (2P + POS)</b><br>{vals_total['3P']:,.3f} {unidad}",
                ["2P TOTAL", "POS", "3P TOTAL"],
                [vals_total["2P"], vals_total["POS"], vals_total["3P"]],
                ["relative", "relative", "total"],
                [colores_cat["2P"], colores_cat["POS"], colores_cat["3P"]],
                unidad,
                y_max_resumen_total,
            ),
            use_container_width=True
        )

    st.plotly_chart(
        _fig_resumen_total(
            f"<b>Desglose completo 1P, 2P y 3P</b><br>{vals_total['3P']:,.3f} {unidad}",
            ["PDP", "PDNP", "PND", "1P TOTAL", "PRB", "2P TOTAL", "POS", "3P TOTAL"],
            [
                vals_total["PDP"], vals_total["PDNP"], vals_total["PND"],
                vals_total["1P"], vals_total["PB"], vals_total["2P"],
                vals_total["POS"], vals_total["3P"]
            ],
            ["relative", "relative", "relative", "total", "relative", "total", "relative", "total"],
            [
                colores_cat["PDP"], colores_cat["PDNP"], colores_cat["PND"],
                colores_cat["1P"], colores_cat["PB"], colores_cat["2P"],
                colores_cat["POS"], colores_cat["3P"]
            ],
            unidad,
            y_max_resumen_total,
        ),
        use_container_width=True,
        key=f"reservas_comparativo_total_{fluido}"
    )

    st.markdown("### Reservas por yacimiento")
    cols_por_fila = min(3, max(1, len(yacimientos)))
    for inicio in range(0, len(yacimientos), cols_por_fila):
        cols_yac = st.columns(cols_por_fila)
        for col, yac in zip(cols_yac, yacimientos[inicio:inicio + cols_por_fila]):
            df_yac = df_reservas[df_reservas["Yacimiento"].eq(yac)]
            with col:
                fig_y = _fig_reserva_yacimiento(yac, df_yac, col_valor, unidad, y_max_yacimientos)
                st.plotly_chart(fig_y, use_container_width=True)

    tabla_desglose = pd.DataFrame({
        "Categoría": orden_base,
        "Definición": [definiciones[c] for c in orden_base],
        f"Total ({unidad})": [vals_total[c] for c in orden_base],
    })
    total_3p = vals_total["3P"] if vals_total["3P"] else 1
    tabla_desglose["% del total 3P"] = tabla_desglose[f"Total ({unidad})"] / total_3p * 100

    col_tabla = st.container()
    with col_tabla:
        st.markdown("### Desglose total por categoría (3P)")
        _mostrar_tabla_reservas(
            tabla_desglose,
            columnas_numericas=[f"Total ({unidad})"],
            columnas_pct=["% del total 3P"],
        )
    st.caption("Notas: 1P = PDP + PDNP + PND  |  2P = 1P + PB  |  3P = 2P + POS")


def pronostico_pozos():
    st.markdown(
        """
        <div style="
            background: linear-gradient(90deg, #2F363D 0%, #252B31 100%);
            color: white;
            padding: 16px 20px;
            border-radius: 12px;
            margin-bottom: 18px;
            box-shadow: 0 10px 24px rgba(15,23,42,.16);
        ">
            <div style="font-size:24px; font-weight:850;">Pronóstico de producción por pozo</div>
            <div style="font-size:13px; color:#CBD5E1; margin-top:4px;">
                Curvas por pozo con dos etapas de declinación y corte por límite económico.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.info(
        "Primera versión del módulo: captura/edita los pozos, fechas y parámetros de declinación; "
        "la aplicación calcula las curvas mensuales, acumuladas y el resumen por pozo."
    )

    col_fecha, col_horizonte = st.columns([1, 1])
    with col_fecha:
        fecha_partida = st.date_input(
            "Fecha de partida del pronóstico",
            value=pd.Timestamp.today().normalize().replace(day=1).date(),
            key="pronostico_fecha_partida"
        )
    with col_horizonte:
        horizonte_meses = st.number_input(
            "Horizonte máximo (meses)",
            min_value=12,
            max_value=600,
            value=240,
            step=12,
            key="pronostico_horizonte_meses"
        )

    if "pronostico_pozos_df" not in st.session_state:
        st.session_state["pronostico_pozos_df"] = pd.DataFrame({
            "Pozo": ["POZO-01", "POZO-02"],
            "Fecha inicio": [
                pd.Timestamp(fecha_partida),
                pd.Timestamp(fecha_partida) + pd.DateOffset(months=1),
            ],
            "Qo inicial (bpd)": [300.0, 220.0],
            "Di 1 (% mensual)": [4.0, 3.5],
            "Duración etapa 1 (meses)": [12, 12],
            "Di 2 (% mensual)": [1.5, 1.2],
            "Límite económico (bpd)": [15.0, 15.0],
            "Tipo de obra": ["", ""],
            "Estación": ["", ""],
            "Base/Incremental": ["Incremental", "Incremental"],
            "Zona": ["", ""],
        })
    if "pronostico_editor_version" not in st.session_state:
        st.session_state["pronostico_editor_version"] = 0

    columnas_base_pronostico = [
        "Pozo", "Fecha inicio", "Qo inicial (bpd)", "Di 1 (% mensual)",
        "Duración etapa 1 (meses)", "Di 2 (% mensual)", "Límite económico (bpd)",
        "Tipo de obra", "Estación", "Base/Incremental", "Zona"
    ]
    df_pronostico_base = st.session_state["pronostico_pozos_df"]
    necesita_normalizar_pronostico = (
        "Di 1 (% anual)" in df_pronostico_base.columns
        or "Di 2 (% anual)" in df_pronostico_base.columns
        or "Reserva" in df_pronostico_base.columns
        or any(col not in df_pronostico_base.columns for col in columnas_base_pronostico)
        or list(df_pronostico_base.columns) != columnas_base_pronostico
    )
    if necesita_normalizar_pronostico:
        df_pronostico_base = df_pronostico_base.rename(columns={
            "Di 1 (% anual)": "Di 1 (% mensual)",
            "Di 2 (% anual)": "Di 2 (% mensual)",
        })
        if "Reserva" in df_pronostico_base.columns:
            df_pronostico_base = df_pronostico_base.drop(columns=["Reserva"])
        for col in columnas_base_pronostico:
            if col not in df_pronostico_base.columns:
                df_pronostico_base[col] = ""
        st.session_state["pronostico_pozos_df"] = df_pronostico_base[columnas_base_pronostico].copy()

    columnas_config = {
        "Pozo": st.column_config.TextColumn("Pozo", required=True),
        "Fecha inicio": st.column_config.DateColumn("Fecha inicio", format="DD/MM/YYYY", required=True),
        "Qo inicial (bpd)": st.column_config.NumberColumn("Qo inicial (bpd)", min_value=0.0, step=10.0, format="%.2f"),
        "Di 1 (% mensual)": st.column_config.NumberColumn("Di 1 (% mensual)", min_value=0.0, max_value=100.0, step=0.10, format="%.2f"),
        "Duración etapa 1 (meses)": st.column_config.NumberColumn("Duración etapa 1 (meses)", min_value=0, max_value=100, step=1),
        "Di 2 (% mensual)": st.column_config.NumberColumn("Di 2 (% mensual)", min_value=0.0, max_value=100.0, step=0.10, format="%.2f"),
        "Límite económico (bpd)": st.column_config.NumberColumn("Límite económico (bpd)", min_value=0.0, max_value=1000.0, step=1.0, format="%.2f"),
    }

    st.markdown(
        """
        <style>
        .pronostico-card {
            background: #FFFFFF;
            border: 1px solid #D8DEE9;
            border-radius: 14px;
            padding: 14px 16px 18px 16px;
            box-shadow: 0 8px 22px rgba(15, 23, 42, .08);
            margin-bottom: 16px;
        }
        .pronostico-subtitle {
            color: #111827;
            font-size: 18px;
            font-weight: 800;
            margin: 0 0 6px 0;
        }
        .pronostico-help {
            color: #64748B;
            font-size: 12px;
            margin-bottom: 12px;
        }
        div[data-testid="stDataEditor"] {
            border: 1px solid #CBD5E1;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 6px 16px rgba(15, 23, 42, .06);
        }
        </style>
        <div class="pronostico-card">
            <div class="pronostico-subtitle">Pozos y parámetros de pronóstico</div>
            <div class="pronostico-help">
                Las declinaciones se capturan como porcentaje mensual. La reserva se calcula automáticamente con la curva.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    col_add, _ = st.columns([1, 5])
    with col_add:
        if st.button("➕ Agregar pozo", key="pronostico_agregar_pozo", use_container_width=True):
            nuevo = pd.DataFrame([{
                "Pozo": f"POZO-{len(st.session_state['pronostico_pozos_df']) + 1:02d}",
                "Fecha inicio": pd.Timestamp(fecha_partida),
                "Qo inicial (bpd)": 0.0,
                "Di 1 (% mensual)": 0.0,
                "Duración etapa 1 (meses)": 0,
                "Di 2 (% mensual)": 0.0,
                "Límite económico (bpd)": 0.0,
                "Tipo de obra": "",
                "Estación": "",
                "Base/Incremental": "Incremental",
                "Zona": "",
            }])
            st.session_state["pronostico_pozos_df"] = pd.concat(
                [st.session_state["pronostico_pozos_df"], nuevo],
                ignore_index=True
            )
            st.session_state["pronostico_editor_version"] += 1

    tabla_pozos = st.data_editor(
        st.session_state["pronostico_pozos_df"],
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config=columnas_config,
        key=f"pronostico_editor_pozos_{st.session_state['pronostico_editor_version']}"
    )
    st.session_state["pronostico_pozos_df"] = tabla_pozos.copy()

    def _valor_num(v, default=0.0):
        val = pd.to_numeric(pd.Series([v]), errors="coerce").iloc[0]
        return default if pd.isna(val) else float(val)

    def _fecha_mes(fecha):
        f = pd.to_datetime(fecha, errors="coerce")
        if pd.isna(f):
            return pd.NaT
        return f.to_period("M").to_timestamp()

    def _fecha_real(fecha):
        f = pd.to_datetime(fecha, errors="coerce")
        if pd.isna(f):
            return pd.NaT
        return f.normalize()

    def _di_mensual(di_mensual_pct):
        return min(max(_valor_num(di_mensual_pct), 0.0) / 100.0, 0.999999)

    registros = []
    resumen = []
    fecha_partida_ts = _fecha_mes(fecha_partida)

    for _, pozo_row in tabla_pozos.iterrows():
        pozo = str(pozo_row.get("Pozo", "")).strip()
        if not pozo or pozo.lower() == "nan":
            continue

        fecha_inicio_real = _fecha_real(pozo_row.get("Fecha inicio"))
        if pd.isna(fecha_inicio_real):
            fecha_inicio_real = pd.to_datetime(fecha_partida).normalize()
        fecha_partida_real = pd.to_datetime(fecha_partida).normalize()
        fecha_inicio_real = max(fecha_inicio_real, fecha_partida_real)
        fecha_inicio = _fecha_mes(fecha_inicio_real)

        qi = max(_valor_num(pozo_row.get("Qo inicial (bpd)")), 0.0)
        di1_m = _di_mensual(pozo_row.get("Di 1 (% mensual)"))
        dur1 = int(min(max(_valor_num(pozo_row.get("Duración etapa 1 (meses)")), 0), 100))
        di2_m = _di_mensual(pozo_row.get("Di 2 (% mensual)"))
        limite = min(max(_valor_num(pozo_row.get("Límite económico (bpd)")), 0.0), 1000.0)

        qo = qi
        aceite_acum_bls = 0.0
        mes_corte = None

        for mes in range(int(horizonte_meses)):
            fecha = fecha_inicio + pd.DateOffset(months=mes)
            dias_mes_cal = int(pd.Period(fecha, freq="M").days_in_month)
            if mes == 0:
                dias_mes = max(dias_mes_cal - int(fecha_inicio_real.day) + 1, 0)
                factor_mes_entrada = dias_mes / dias_mes_cal if dias_mes_cal else 0
            else:
                dias_mes = dias_mes_cal
                factor_mes_entrada = 1.0

            if mes == 0:
                qo_nominal = qi
                qo = qo_nominal * factor_mes_entrada
            elif mes < dur1:
                qo_nominal = qi * np.exp(-di1_m * mes)
                qo = qo_nominal
            else:
                qo_etapa_2 = qi * np.exp(-di1_m * max(dur1 - 1, 0))
                qo_nominal = qo_etapa_2 * np.exp(-di2_m * (mes - dur1 + 1))
                qo = qo_nominal

            aceite_mes = qo * dias_mes_cal
            aceite_acum_bls += aceite_mes

            registros.append({
                "Pozo": pozo,
                "Fecha": fecha,
                "Mes pronóstico": mes + 1,
                "Qo (bpd)": qo,
                "Días activos mes": dias_mes,
                "Aceite mensual (bls)": aceite_mes,
                "Np acumulada (mb)": aceite_acum_bls / 1000.0,
                "Tipo de obra": pozo_row.get("Tipo de obra", ""),
                "Reserva calculada (mb)": aceite_acum_bls / 1000.0,
                "Estación": pozo_row.get("Estación", ""),
                "Base/Incremental": pozo_row.get("Base/Incremental", ""),
                "Zona": pozo_row.get("Zona", ""),
            })

            if qo_nominal < limite:
                mes_corte = fecha
                break

        resumen.append({
            "Pozo": pozo,
            "Fecha inicio": fecha_inicio_real,
            "Qo inicial (bpd)": qi,
            "Di 1 (% mensual)": _valor_num(pozo_row.get("Di 1 (% mensual)")),
            "Duración etapa 1 (meses)": dur1,
            "Di 2 (% mensual)": _valor_num(pozo_row.get("Di 2 (% mensual)")),
            "Límite económico (bpd)": limite,
            "Mes corte LE": mes_corte,
            "Reserva calculada (mb)": aceite_acum_bls / 1000.0,
        })

    curvas = pd.DataFrame(registros)
    resumen = pd.DataFrame(resumen)

    if curvas.empty:
        st.warning("No hay curvas calculadas. Revisa que exista al menos un pozo con Qo inicial mayor al límite económico.")
        return

    total_mensual = (
        curvas.groupby("Fecha", as_index=False)
        .agg({"Qo (bpd)": "sum", "Aceite mensual (bls)": "sum"})
        .sort_values("Fecha")
    )
    total_mensual["Np total (mb)"] = total_mensual["Aceite mensual (bls)"].cumsum() / 1000.0

    fig = go.Figure()
    for pozo in tabla_pozos["Pozo"].dropna().astype(str).unique():
        dfi = curvas[curvas["Pozo"].astype(str) == pozo].copy()
        dfi = dfi[dfi["Qo (bpd)"] > 0]
        if dfi.empty:
            continue
        fig.add_trace(go.Scatter(
            x=dfi["Fecha"],
            y=dfi["Qo (bpd)"],
            mode="lines",
            name=pozo,
            line=dict(width=2),
            hovertemplate="<b>%{fullData.name}</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo: %{y:,.2f} bpd<extra></extra>"
        ))

    fig.add_trace(go.Scatter(
        x=total_mensual["Fecha"],
        y=total_mensual["Qo (bpd)"],
        mode="lines",
        name="Total campo",
        line=dict(width=4, color="#16A34A"),
        fill="tozeroy",
        fillcolor="rgba(22, 163, 74, 0.20)",
        hovertemplate="<b>Total campo</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo: %{y:,.2f} bpd<extra></extra>"
    ))

    fig.update_layout(
        title="<b>Pronóstico de producción de aceite</b>",
        template="plotly_white",
        height=560,
        hovermode="x unified",
        plot_bgcolor="#F8F8FF",
        paper_bgcolor="white",
        margin=dict(l=70, r=40, t=80, b=70),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
    )
    fig.update_xaxes(title_text="<b>Fecha</b>", tickformat="%d/%m/%Y", showgrid=True, gridcolor="#E5E7EB")
    fig.update_yaxes(title_text="<b>Qo aceite (bpd)</b>", showgrid=True, gridcolor="#E5E7EB", separatethousands=True)
    st.plotly_chart(fig, use_container_width=True)

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric("Qo inicial total", f"{total_mensual['Qo (bpd)'].iloc[0]:,.1f} bpd")
    with col_b:
        st.metric("Np total final", f"{total_mensual['Np total (mb)'].iloc[-1]:,.1f} mb")
    with col_c:
        st.metric("Pozos activos", f"{curvas.loc[curvas['Qo (bpd)'] > 0, 'Pozo'].nunique():,.0f}")

    st.markdown("### Resumen por pozo")
    if not resumen.empty:
        resumen_show = resumen.copy()
        resumen_show["Fecha inicio"] = pd.to_datetime(resumen_show["Fecha inicio"]).dt.strftime("%d/%m/%Y")
        resumen_show["Mes corte LE"] = pd.to_datetime(resumen_show["Mes corte LE"], errors="coerce").dt.strftime("%d/%m/%Y")
        st.dataframe(resumen_show, use_container_width=True, height=260)

    with st.expander("Ver tabla mensual tipo Prod_Petróleo"):
        tabla_mensual = curvas.copy()
        tabla_mensual["Fecha"] = pd.to_datetime(tabla_mensual["Fecha"]).dt.strftime("%d/%m/%Y")
        st.dataframe(tabla_mensual, use_container_width=True, height=420)

    st.download_button(
        "Descargar pronóstico mensual CSV",
        data=curvas.to_csv(index=False).encode("utf-8-sig"),
        file_name="pronostico_produccion_pozos.csv",
        mime="text/csv"
    )


@st.cache_data(show_spinner="Preparando datos DCA...")
def load_prod_dca(db_version=None):
    # db_version corresponde a la fecha de modificación del SQLite. Aunque no
    # interviene en los cálculos, invalida ambas cachés cuando se actualiza la BD.
    prod = load_data(cache_version=db_version).copy()
    if prod.empty:
        return prod, prod

    prod[COL_FECHA] = pd.to_datetime(prod[COL_FECHA], errors="coerce")
    prod = prod.dropna(subset=[COL_FECHA, COL_POZO]).copy()
    prod[COL_POZO] = prod[COL_POZO].astype(str).str.strip()

    if COL_POZO_FISICO in prod.columns:
        prod[COL_POZO_FISICO] = prod[COL_POZO_FISICO].astype(str).str.strip()
        prod["POZO_DCA"] = prod[COL_POZO_FISICO].where(
            prod[COL_POZO_FISICO].notna() &
            prod[COL_POZO_FISICO].astype(str).str.strip().ne("") &
            prod[COL_POZO_FISICO].astype(str).str.upper().ne("NAN"),
            prod[COL_POZO]
        )
    else:
        prod["POZO_DCA"] = prod[COL_POZO]

    prod["TERMINACION_DCA"] = prod[COL_POZO].astype(str).str.strip()
    prod[COL_YAC] = prod[COL_YAC].astype(str).str.strip()
    for c in [COL_DIAS, COL_ACEITE]:
        prod[c] = pd.to_numeric(prod[c], errors="coerce").fillna(0)

    prod[COL_ACEITE_BBL] = prod[COL_ACEITE] * M3_A_BBL
    prod["MES"] = prod[COL_FECHA].dt.to_period("M").dt.to_timestamp()
    prod_terminaciones = (
        prod.groupby(["POZO_DCA", "TERMINACION_DCA", COL_YAC, "MES"], as_index=False)
        .agg({
            COL_ACEITE_BBL: "sum",
            COL_DIAS: "max",
        })
        .rename(columns={"POZO_DCA": COL_POZO, "MES": COL_FECHA})
        .sort_values([COL_POZO, COL_FECHA])
        .reset_index(drop=True)
    )
    prod_terminaciones["MES"] = prod_terminaciones[COL_FECHA].dt.to_period("M").dt.to_timestamp()
    dias_validos = prod_terminaciones[COL_DIAS].replace(0, np.nan)
    prod_terminaciones[COL_QO] = (
        prod_terminaciones[COL_ACEITE_BBL] / dias_validos
    ).replace([np.inf, -np.inf], np.nan).fillna(0)

    # Esta consolidación física se reutiliza en cada interacción del módulo.
    # Al quedar dentro de la función cacheada no se recalcula al cambiar pozo,
    # terminación, Di o Qoi.
    prod_pozos = (
        prod_terminaciones.groupby([COL_POZO, COL_FECHA], as_index=False)
        .agg({
            COL_ACEITE_BBL: "sum",
            COL_DIAS: "max",
            COL_YAC: "first",
        })
        .sort_values([COL_POZO, COL_FECHA])
        .reset_index(drop=True)
    )
    prod_pozos["MES"] = prod_pozos[COL_FECHA].dt.to_period("M").dt.to_timestamp()
    dias_validos_pozos = prod_pozos[COL_DIAS].replace(0, np.nan)
    prod_pozos[COL_QO] = (
        prod_pozos[COL_ACEITE_BBL] / dias_validos_pozos
    ).replace([np.inf, -np.inf], np.nan).fillna(0)
    return prod_terminaciones, prod_pozos


def pronostico_pozos_dca():
    import dca_estilo as _dca_estilo
    revision_estilo_dca = Path(_dca_estilo.__file__).stat().st_mtime_ns
    if getattr(_dca_estilo, "_REVISION_ARCHIVO_CARGADO", None) != revision_estilo_dca:
        importlib.invalidate_caches()
        _dca_estilo = importlib.reload(_dca_estilo)
        _dca_estilo._REVISION_ARCHIVO_CARGADO = revision_estilo_dca
    st.markdown(_dca_estilo.CSS, unsafe_allow_html=True)
    with st.container(key="dca_root"):
        _contenido_pronostico_pozos_dca()


def _contenido_pronostico_pozos_dca():
    from dca_estilo import aplicar_estilo_grafico_dca, estilizar_tabla_dca, agregar_resultados_ajuste_dca, mostrar_tabla_resultado_dca
    st.markdown(
        """
        <div class="dca-hero" style="
            background: linear-gradient(90deg, #2F363D 0%, #252B31 100%);
            color: white;
            padding: 16px 20px;
            border-radius: 12px;
            margin-bottom: 18px;
            box-shadow: 0 10px 24px rgba(15,23,42,.16);
        ">
            <div style="font-size:24px; font-weight:850;">Curvas de declinación (DCA)</div>
            <div style="font-size:13px; color:#CBD5E1; margin-top:4px;">
                Tamaulipas-Constituciones Arps (DCA).
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    db_version_dca = Path(ruta_db).stat().st_mtime_ns
    prod_terminaciones_cache, prod = load_prod_dca(db_version_dca)
    prod_terminaciones_cache = prod_terminaciones_cache.copy()
    prod = prod.copy()
    meses_disponibles = sorted(prod["MES"].dropna().unique())
    if not meses_disponibles:
        st.warning("No hay fechas válidas de producción para analizar.")
        return

    mes_max = pd.Timestamp(max(meses_disponibles))
    mes_default = mes_max

    st.markdown(
        """
        <style>
        .dca-panel-title {
            color: #111827;
            font-size: 15px;
            font-weight: 850;
            margin-bottom: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    st.markdown(
        """
        <style>
        div[data-testid="column"]:has(.dca-filter-panel-marker),
        div[data-testid="stColumn"]:has(.dca-filter-panel-marker) {
            background: linear-gradient(180deg, #2F363D 0%, #252B31 100%);
            border: 1px solid #1F252B;
            border-radius: 12px;
            padding: 12px 14px 14px 14px;
            box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
        }
        div[data-testid="column"]:has(.dca-filter-panel-marker) label,
        div[data-testid="column"]:has(.dca-filter-panel-marker) p,
        div[data-testid="column"]:has(.dca-filter-panel-marker) span,
        div[data-testid="stColumn"]:has(.dca-filter-panel-marker) label,
        div[data-testid="stColumn"]:has(.dca-filter-panel-marker) p,
        div[data-testid="stColumn"]:has(.dca-filter-panel-marker) span {
            color: #E5E7EB !important;
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 13px;
            font-weight: 650;
        }
        .dca-panel-title {
            background: #20262D;
            border: 1px solid #111827;
            border-radius: 8px;
            color: #E5E7EB;
            font-size: 15px;
            font-weight: 850;
            padding: 9px 10px;
            margin-bottom: 10px;
        }
        .dca-panel-section {
            color: #AEB7C2;
            font-size: 10px;
            font-weight: 850;
            text-transform: uppercase;
            letter-spacing: .7px;
            margin: 12px 0 7px 2px;
        }
        .dca-kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin: 12px 0 14px 0;
        }
        .dca-kpi-card {
            background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%);
            border: 1px solid #D8DEE9;
            border-radius: 13px;
            padding: 13px 14px;
            box-shadow: 0 7px 18px rgba(15, 23, 42, 0.08);
        }
        .dca-kpi-label {
            color: #64748B;
            font-size: 11px;
            font-weight: 850;
            text-transform: uppercase;
            letter-spacing: .6px;
            margin-bottom: 5px;
            font-family: "Segoe UI", Arial, sans-serif;
        }
        .dca-kpi-value {
            color: #111827;
            font-size: 22px;
            font-weight: 900;
            font-family: "Segoe UI", Arial, sans-serif;
        }
        .dca-section-card {
            background: #FFFFFF;
            border: 1px solid #D8DEE9;
            border-radius: 14px;
            padding: 14px 16px;
            margin: 14px 0 12px 0;
            box-shadow: 0 8px 22px rgba(15, 23, 42, .07);
        }
        .dca-section-title {
            color: #111827;
            font-size: 17px;
            font-weight: 900;
            font-family: "Segoe UI", Arial, sans-serif;
            margin-bottom: 4px;
        }
        .dca-section-subtitle {
            color: #64748B;
            font-size: 12px;
            font-family: "Segoe UI", Arial, sans-serif;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    panel_dca, cuerpo_dca = st.columns([0.24, 0.76], gap="large")
    with panel_dca:
        st.markdown('<div class="dca-filter-panel-marker"></div>', unsafe_allow_html=True)
        st.markdown('<div class="dca-panel-title">Declinacion</div>', unsafe_allow_html=True)
        st.markdown('<div class="dca-panel-section">Filtros</div>', unsafe_allow_html=True)
        mes_ref = st.date_input(
            "Mes de operacion referencia",
            value=mes_default.date(),
            min_value=pd.Timestamp(min(meses_disponibles)).date(),
            max_value=mes_max.date(),
            key="dca_mes_operando_v2"
        )
        mes_ref = pd.Timestamp(mes_ref).to_period("M").to_timestamp()
        universo_pozos_dca = st.radio(
            "Universo de pozos",
            ["Operando en el mes", "Todos con historia de producción"],
            index=0,
            key="dca_universo_pozos"
        )
        meses_ajuste = st.number_input(
            "Meses para ajuste",
            min_value=3,
            max_value=360,
            value=12,
            step=1,
            key="dca_meses_ajuste"
        )
        meses_pronostico = st.number_input(
            "Meses de extension",
            min_value=0,
            max_value=1200,
            value=24,
            step=1,
            key="dca_meses_pronostico"
        )
        qo_limite_dca = st.number_input(
            "Límite económico de Qo (bpd)",
            min_value=0.0,
            value=1.0,
            step=1.0,
            format="%.2f",
            key="dca_limite_economico_qo",
            help="Barriles de aceite por día. El pronóstico desde el último Qo termina antes de caer por debajo de este gasto, dentro de los meses de extensión."
        )
        min_puntos = st.number_input(
            "Minimo puntos ajuste",
            min_value=2,
            max_value=24,
            value=4,
            step=1,
            key="dca_min_puntos"
        )
        st.markdown('<div class="dca-panel-section">Ajuste manual</div>', unsafe_allow_html=True)
        ajuste_di_panel = st.empty()
        st.caption("Comingled consolidado por POZO fisico.")

    with cuerpo_dca:
        st.markdown('<div class="dca-content-panel-marker"></div>', unsafe_allow_html=True)
        prod_terminaciones = prod_terminaciones_cache

        def _consolidar_historia_dca(datos: pd.DataFrame) -> pd.DataFrame:
            """Consolida las terminaciones elegidas a una serie mensual."""
            if datos.empty:
                return datos.copy()
            consolidado = (
                datos.groupby([COL_POZO, COL_FECHA], as_index=False)
                .agg({
                    COL_ACEITE_BBL: "sum",
                    COL_DIAS: "max",
                    COL_YAC: lambda s: " / ".join(sorted(set(s.dropna().astype(str)))),
                })
                .sort_values([COL_POZO, COL_FECHA])
                .reset_index(drop=True)
            )
            consolidado["MES"] = consolidado[COL_FECHA].dt.to_period("M").dt.to_timestamp()
            dias_validos_dca = consolidado[COL_DIAS].replace(0, np.nan)
            consolidado[COL_QO] = (
                consolidado[COL_ACEITE_BBL] / dias_validos_dca
            ).replace([np.inf, -np.inf], np.nan).fillna(0)
            return consolidado

        # Serie por pozo físico ya consolidada dentro de la caché de carga.
        prod_f = prod
        operando_mes = prod_f[
            (prod_f["MES"] == mes_ref) &
            (prod_f[COL_ACEITE_BBL] > 0) &
            (prod_f[COL_QO] > 0)
        ].copy()
        pozos_operando = sorted(operando_mes[COL_POZO].dropna().astype(str).unique())
        terminaciones_operando_mes = prod_terminaciones[
            (prod_terminaciones["MES"] == mes_ref)
            & (prod_terminaciones[COL_ACEITE_BBL] > 0)
            & (prod_terminaciones[COL_QO] > 0)
        ].copy()

        fin_mes_ref = mes_ref + pd.offsets.MonthEnd(1)
        historia_hasta_mes = prod_f[
            (prod_f[COL_FECHA] <= fin_mes_ref)
            & (prod_f[COL_ACEITE_BBL] > 0)
            & (prod_f[COL_QO] > 0)
        ].copy()
        pozos_con_historia = sorted(
            historia_hasta_mes[COL_POZO].dropna().astype(str).unique()
        )

        if universo_pozos_dca == "Todos con historia de producción":
            pozos_disponibles_dca = pozos_con_historia
            etiqueta_universo_dca = "Pozos con historia"
            etiqueta_selector_dca = "Pozo"
            key_universo_dca = "todos"
        else:
            pozos_disponibles_dca = pozos_operando
            etiqueta_universo_dca = "Pozos operando"
            etiqueta_selector_dca = "Pozo operando"
            key_universo_dca = "operando"

        if not pozos_disponibles_dca:
            st.warning(
                f"No encontré pozos disponibles para el universo seleccionado en {mes_ref.strftime('%m/%Y')}."
            )
            return

        def _ajustar_exponencial_pozo(df_pozo: pd.DataFrame, meses_fit: int, puntos_min: int, fechas_fit_manual=None):
            d = df_pozo.copy().sort_values(COL_FECHA)
            d = d[(d[COL_QO] > 0) & (d[COL_ACEITE_BBL] > 0)].copy()
            if d.empty:
                return None, pd.DataFrame(), pd.DataFrame()

            fecha_fin = d[COL_FECHA].max()
            if fechas_fit_manual is not None and len(fechas_fit_manual) > 0:
                fechas_fit_manual = pd.to_datetime(pd.Series(fechas_fit_manual), errors="coerce").dropna().dt.normalize()
                fechas_fit_manual = set(fechas_fit_manual.tolist())
                fit = d[d[COL_FECHA].dt.normalize().isin(fechas_fit_manual)].copy()
            else:
                fecha_ini_fit = fecha_fin.to_period("M").to_timestamp() - pd.DateOffset(months=int(meses_fit) - 1)
                fit = d[d[COL_FECHA] >= fecha_ini_fit].copy()
            fit = fit[(fit[COL_QO] > 0) & np.isfinite(fit[COL_QO])].copy()

            if len(fit) < int(puntos_min):
                return None, fit, pd.DataFrame()

            fit = fit.sort_values(COL_FECHA).reset_index(drop=True)
            fit["T_MES"] = (
                (fit[COL_FECHA].dt.year - fit[COL_FECHA].iloc[0].year) * 12 +
                (fit[COL_FECHA].dt.month - fit[COL_FECHA].iloc[0].month)
            ).astype(float)

            x = fit["T_MES"].to_numpy(dtype=float)
            y = fit[COL_QO].to_numpy(dtype=float)
            if len(np.unique(x)) < 2 or np.any(y <= 0):
                return None, fit, pd.DataFrame()

            pendiente, intercepto = np.polyfit(x, np.log(y), 1)
            d_mensual = max(-float(pendiente), 0.0)
            qi_ajuste = float(np.exp(intercepto))
            fit["Qo ajuste (bpd)"] = qi_ajuste * np.exp(-d_mensual * fit["T_MES"])

            ss_res = float(np.sum((np.log(y) - np.log(fit["Qo ajuste (bpd)"].to_numpy())) ** 2))
            ss_tot = float(np.sum((np.log(y) - np.mean(np.log(y))) ** 2))
            r2_log = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan

            ultima_fecha = d[COL_FECHA].max().to_period("M").to_timestamp()
            fecha_fit_ini = fit[COL_FECHA].iloc[0].to_period("M").to_timestamp()
            meses_total = int(((ultima_fecha.year - fecha_fit_ini.year) * 12) + (ultima_fecha.month - fecha_fit_ini.month))
            meses_curva = list(range(0, meses_total + int(meses_pronostico) + 1))
            curva = pd.DataFrame({
                COL_FECHA: [fecha_fit_ini + pd.DateOffset(months=m) for m in meses_curva],
                "T_MES": meses_curva,
            })
            curva["Qo ajuste (bpd)"] = qi_ajuste * np.exp(-d_mensual * curva["T_MES"])
            curva["TIPO_CURVA"] = np.where(curva[COL_FECHA] <= ultima_fecha, "Ajuste histórico", "Extensión")

            info = {
                "Pozo": str(df_pozo[COL_POZO].iloc[0]),
                "Yacimiento": str(df_pozo[COL_YAC].iloc[0]),
                "Fecha última producción": fecha_fin,
                "Qo última producción (bpd)": float(d.sort_values(COL_FECHA)[COL_QO].iloc[-1]),
                "Fecha inicio ajuste": fit[COL_FECHA].min(),
                "Fecha fin ajuste": fit[COL_FECHA].max(),
                "Puntos ajuste": int(len(fit)),
                "Qi ajuste (bpd)": qi_ajuste,
                "Di mensual nominal": d_mensual,
                "Di mensual nominal (%)": d_mensual * 100.0,
                "Di anual equivalente (%)": (1.0 - np.exp(-12.0 * d_mensual)) * 100.0,
                "R2 log": r2_log,
                "Modelo": "Arps exponencial, b=0",
            }
            return info, fit, curva

        col_sel_pozo, col_metricas = st.columns([1.5, 2.5])
        with col_sel_pozo:
            pozo_sel = st.selectbox(
                etiqueta_selector_dca,
                pozos_disponibles_dca,
                key=f"dca_pozo_sel_{key_universo_dca}"
            )

            terminaciones_pozo_dca = prod_terminaciones[
                (prod_terminaciones[COL_POZO].astype(str) == str(pozo_sel))
                & (prod_terminaciones[COL_FECHA] <= fin_mes_ref)
            ][["TERMINACION_DCA", COL_YAC]].drop_duplicates().sort_values(
                [COL_YAC, "TERMINACION_DCA"]
            )
            opciones_terminacion_dca = ["Todas las terminaciones"] + [
                f"{row['TERMINACION_DCA']} · {row[COL_YAC]}"
                for _, row in terminaciones_pozo_dca.iterrows()
            ]
            terminacion_sel_dca = st.selectbox(
                "Terminación / yacimiento",
                opciones_terminacion_dca,
                key=f"dca_terminacion_sel_{key_universo_dca}_{pozo_sel}"
            )

        if universo_pozos_dca == "Operando en el mes":
            total_terminaciones_universo = terminaciones_operando_mes["TERMINACION_DCA"].nunique()
        else:
            total_terminaciones_universo = prod_terminaciones[
                (prod_terminaciones[COL_FECHA] <= fin_mes_ref)
                & (prod_terminaciones[COL_ACEITE_BBL] > 0)
            ]["TERMINACION_DCA"].nunique()

        with col_metricas:
            st.markdown(
                f"""
                <div class="dca-kpi-grid" style="grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 0;">
                    <div class="dca-kpi-card">
                        <div class="dca-kpi-label">{etiqueta_universo_dca}</div>
                        <div class="dca-kpi-value">{len(pozos_disponibles_dca):,.0f}</div>
                    </div>
                    <div class="dca-kpi-card">
                        <div class="dca-kpi-label">Terminaciones</div>
                        <div class="dca-kpi-value">{total_terminaciones_universo:,.0f}</div>
                    </div>
                    <div class="dca-kpi-card">
                        <div class="dca-kpi-label">Mes referencia</div>
                        <div class="dca-kpi-value">{mes_ref.strftime("%m/%Y")}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

        df_pozo_detalle = prod_terminaciones[
            (prod_terminaciones[COL_POZO].astype(str) == str(pozo_sel))
            & (prod_terminaciones[COL_FECHA] <= fin_mes_ref)
        ].copy()
        if terminacion_sel_dca != "Todas las terminaciones":
            term_sel_real = terminacion_sel_dca.split(" · ", 1)[0]
            yac_sel_real = terminacion_sel_dca.split(" · ", 1)[1]
            df_pozo_detalle = df_pozo_detalle[
                (df_pozo_detalle["TERMINACION_DCA"].astype(str) == term_sel_real)
                & (df_pozo_detalle[COL_YAC].astype(str) == yac_sel_real)
            ].copy()
        df_pozo = _consolidar_historia_dca(df_pozo_detalle)
        hist = df_pozo[(df_pozo[COL_QO] > 0) & (df_pozo[COL_ACEITE_BBL] > 0)].sort_values(COL_FECHA).copy()

        info_sel, fit_sel, curva_sel = _ajustar_exponencial_pozo(
            df_pozo,
            int(meses_ajuste),
            int(min_puntos)
        )

        if info_sel is not None and not fit_sel.empty and not curva_sel.empty:
            di_auto_pct = float(info_sel["Di mensual nominal (%)"])
            di_slider_max = max(10.0, min(100.0, di_auto_pct * 3.0 if di_auto_pct > 0 else 10.0))
            with ajuste_di_panel.container():
                st.caption(f"Di automatica: {di_auto_pct:.3f} % mensual")
                di_manual_pct = st.slider(
                    "Di mensual ajustada (%)",
                    min_value=0.0,
                    max_value=float(di_slider_max),
                    value=float(min(max(di_auto_pct, 0.0), di_slider_max)),
                    step=0.01,
                    key=f"dca_di_manual_pct_{key_universo_dca}_{pozo_sel}_{terminacion_sel_dca}"
                )
                qi_auto = float(info_sel["Qi ajuste (bpd)"])
                qoi_manual = st.number_input(
                    "Qoi ajustado (bpd)",
                    min_value=0.01,
                    value=max(qi_auto, 0.01),
                    step=1.0,
                    format="%.2f",
                    key=f"dca_qoi_manual_{key_universo_dca}_{pozo_sel}_{terminacion_sel_dca}",
                    help="Gasto inicial desde el cual se acomoda verticalmente la curva de ajuste."
                )

            d_manual = float(di_manual_pct) / 100.0
            qi_base = float(qoi_manual)
            fit_sel = fit_sel.copy()
            curva_sel = curva_sel.copy()
            fit_sel["Qo ajuste (bpd)"] = qi_base * np.exp(-d_manual * fit_sel["T_MES"])
            curva_sel["Qo ajuste (bpd)"] = qi_base * np.exp(-d_manual * curva_sel["T_MES"])

            y_fit = fit_sel[COL_QO].to_numpy(dtype=float)
            y_model = fit_sel["Qo ajuste (bpd)"].to_numpy(dtype=float)
            valid_r2 = (y_fit > 0) & (y_model > 0) & np.isfinite(y_fit) & np.isfinite(y_model)
            if valid_r2.sum() >= 2:
                ss_res_manual = float(np.sum((np.log(y_fit[valid_r2]) - np.log(y_model[valid_r2])) ** 2))
                ss_tot_manual = float(np.sum((np.log(y_fit[valid_r2]) - np.mean(np.log(y_fit[valid_r2]))) ** 2))
                r2_manual = 1 - ss_res_manual / ss_tot_manual if ss_tot_manual > 0 else np.nan
            else:
                r2_manual = np.nan

            info_sel = dict(info_sel)
            info_sel["Di automatica mensual (%)"] = di_auto_pct
            info_sel["Qi automatica (bpd)"] = qi_auto
            info_sel["Qi ajuste (bpd)"] = qi_base
            info_sel["Di mensual nominal"] = d_manual
            info_sel["Di mensual nominal (%)"] = float(di_manual_pct)
            info_sel["Di anual equivalente (%)"] = (1.0 - np.exp(-12.0 * d_manual)) * 100.0
            info_sel["R2 log"] = r2_manual
            info_sel["Modelo"] = "Arps exponencial, b=0 | Di y Qoi ajustados manualmente"
        else:
            with ajuste_di_panel.container():
                st.caption("Sin ajuste disponible para activar los controles manuales de Di y Qoi.")

        hist = hist.copy()
        hist["Np real (mb)"] = hist[COL_ACEITE_BBL].fillna(0).cumsum() / 1000.0
        np_real_mb = float(hist["Np real (mb)"].iloc[-1]) if not hist.empty else 0.0
        curva_np_pronostico = pd.DataFrame()
        curva_np_grafica = pd.DataFrame()
        curva_np_regresion = pd.DataFrame()
        curva_pronostico_grafica = pd.DataFrame()
        np_total_pronostico_mb = np_real_mb
        reserva_pronostico_mb = 0.0
        if info_sel is not None and not curva_sel.empty and not hist.empty:
            ultima_fecha_real = pd.Timestamp(hist[COL_FECHA].iloc[-1]).to_period("M").to_timestamp()
            ultimo_qo_real = float(hist[COL_QO].iloc[-1])
            di_pronostico = float(info_sel["Di mensual nominal"])

            meses_futuros = np.arange(1, int(meses_pronostico) + 1, dtype=int)
            curva_np_pronostico = pd.DataFrame({
                COL_FECHA: [
                    ultima_fecha_real + pd.DateOffset(months=int(m))
                    for m in meses_futuros
                ],
                "T_PRONOSTICO": meses_futuros,
            })
            curva_np_pronostico["Qo pronóstico (bpd)"] = (
                ultimo_qo_real * np.exp(-di_pronostico * curva_np_pronostico["T_PRONOSTICO"])
            )
            curva_np_pronostico = curva_np_pronostico[
                curva_np_pronostico["Qo pronóstico (bpd)"] >= qo_limite_dca
            ].copy()

            ancla_pronostico = pd.DataFrame({
                COL_FECHA: [ultima_fecha_real],
                "T_PRONOSTICO": [0],
                "Qo pronóstico (bpd)": [ultimo_qo_real],
            })
            curva_pronostico_grafica = pd.concat(
                [ancla_pronostico, curva_np_pronostico], ignore_index=True
            )
            if ultimo_qo_real <= qo_limite_dca:
                curva_np_pronostico = curva_np_pronostico.iloc[:0].copy()
                curva_pronostico_grafica = curva_pronostico_grafica.iloc[:0].copy()
                st.info("El último Qo está en el límite económico o por debajo; no hay producción futura económicamente aprovechable con este límite.")

            if not curva_np_pronostico.empty:
                curva_np_pronostico["DIAS_MES"] = curva_np_pronostico[COL_FECHA].dt.days_in_month
                curva_np_pronostico["Np pronóstico (mb)"] = np_real_mb + (
                    curva_np_pronostico["Qo pronóstico (bpd)"]
                    * curva_np_pronostico["DIAS_MES"]
                    / 1000.0
                ).cumsum()
                np_total_pronostico_mb = float(
                    curva_np_pronostico["Np pronóstico (mb)"].iloc[-1]
                )
                reserva_pronostico_mb = max(
                    np_total_pronostico_mb - np_real_mb,
                    0.0
                )
                ancla_np = pd.DataFrame({
                    "Np pronóstico (mb)": [np_real_mb],
                    "Qo pronóstico (bpd)": [ultimo_qo_real],
                })
                curva_np_grafica = pd.concat(
                    [ancla_np, curva_np_pronostico], ignore_index=True
                )
                puntos_reg_np = curva_np_grafica[
                    (curva_np_grafica["Np pronóstico (mb)"].notna())
                    & (curva_np_grafica["Qo pronóstico (bpd)"] > 0)
                ].copy()
                if len(puntos_reg_np) >= 2:
                    x_reg_np = puntos_reg_np["Np pronóstico (mb)"].to_numpy(dtype=float)
                    log_y_reg_np = np.log(
                        puntos_reg_np["Qo pronóstico (bpd)"].to_numpy(dtype=float)
                    )
                    pendiente_np, intercepto_np = np.polyfit(x_reg_np, log_y_reg_np, 1)
                    x_linea_np = np.linspace(x_reg_np.min(), x_reg_np.max(), 200)
                    curva_np_regresion = pd.DataFrame({
                        "Np pronóstico (mb)": x_linea_np,
                        "Qo regresión (bpd)": np.exp(intercepto_np + pendiente_np * x_linea_np),
                    })

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=hist[COL_FECHA],
            y=hist[COL_QO],
            mode="markers",
            name="Producción histórica Qo",
            marker=dict(size=8, color="#16A34A", opacity=0.88, line=dict(color="black", width=1.2)),
            hovertemplate="<b>Histórico</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo: %{y:,.2f} bpd<extra></extra>"
        ))

        if info_sel is not None and not fit_sel.empty:
            fig.add_trace(go.Scatter(
                x=fit_sel[COL_FECHA],
                y=fit_sel[COL_QO],
                mode="markers",
                name="Puntos usados en ajuste",
                marker=dict(size=9, color="#F97316", symbol="circle-open", line=dict(width=2, color="#F97316")),
                hovertemplate="<b>Punto ajuste</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo: %{y:,.2f} bpd<extra></extra>"
            ))
            curva_hist = curva_sel[curva_sel["TIPO_CURVA"] == "Ajuste histórico"]
            fig.add_trace(go.Scatter(
                x=curva_hist[COL_FECHA],
                y=curva_hist["Qo ajuste (bpd)"],
                mode="lines",
                name="Ajuste exponencial",
                line=dict(color="#DC2626", width=3.5, dash="dot"),
                hovertemplate="<b>Ajuste</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo ajuste: %{y:,.2f} bpd<extra></extra>"
            ))
            if len(curva_pronostico_grafica) > 1:
                fig.add_trace(go.Scatter(
                    x=curva_pronostico_grafica[COL_FECHA],
                    y=curva_pronostico_grafica["Qo pronóstico (bpd)"],
                    mode="lines",
                    name="Pronóstico desde último Qo",
                    line=dict(color="#111827", width=3, dash="solid"),
                    hovertemplate="<b>Pronóstico</b><br>Fecha: %{x|%d/%m/%Y}<br>Qo: %{y:,.2f} bpd<extra></extra>"
                ))
        else:
            st.warning(
                f"El pozo {pozo_sel} no tiene suficientes puntos positivos para ajustar "
                f"con la ventana de {int(meses_ajuste)} meses y mínimo {int(min_puntos)} puntos."
            )

        fig.update_layout(
            title=f"<b>Produccion y ajuste DCA - {pozo_sel}</b>",
            template="plotly_white",
            height=620,
            hovermode="x unified",
            margin=dict(l=70, r=35, t=80, b=70),
            plot_bgcolor="#F8F8FF",
            paper_bgcolor="white",
            font=dict(family="Segoe UI, Arial", size=13, color="#111827"),
            title_font=dict(size=22, family="Arial Black, Segoe UI", color="#111827"),
            hoverlabel=dict(bgcolor="#252B31", font=dict(color="#FFFFFF", family="Segoe UI")),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="center",
                x=0.5,
                font=dict(size=12, family="Segoe UI", color="#111827")
            )
        )
        fig.update_xaxes(
            title_text="<b>Fecha</b>",
            tickformat="%d/%m/%Y",
            showgrid=True,
            gridcolor="#E5E7EB",
            showline=True,
            linewidth=1.3,
            linecolor="#111827",
            mirror=True,
            title_font=dict(size=17, family="Arial Black, Segoe UI", color="#111827"),
            tickfont=dict(size=13, family="Segoe UI", color="#111827")
        )
        fig.update_yaxes(
            title_text="<b>Qo aceite (bpd)</b>",
            type="log",
            showgrid=True,
            gridcolor="#E5E7EB",
            minor=dict(showgrid=True, gridcolor="#EEF2F7"),
            showline=True,
            linewidth=1.3,
            linecolor="#111827",
            mirror=True,
            title_font=dict(size=17, family="Arial Black, Segoe UI", color="#111827"),
            tickfont=dict(size=13, family="Segoe UI", color="#111827")
        )
        fig_np = go.Figure()
        fig_np.add_trace(go.Scatter(
            x=hist["Np real (mb)"],
            y=hist[COL_QO],
            mode="markers",
            name="Producción histórica Qo",
            marker=dict(
                size=8,
                color="#16A34A",
                opacity=0.88,
                line=dict(color="black", width=1.2)
            ),
            hovertemplate=(
                "<b>Histórico</b><br>Np: %{x:,.2f} mb<br>"
                "Qo: %{y:,.2f} bpd<extra></extra>"
            )
        ))
        if not curva_np_regresion.empty:
            fig_np.add_trace(go.Scatter(
                x=curva_np_regresion["Np pronóstico (mb)"],
                y=curva_np_regresion["Qo regresión (bpd)"],
                mode="lines",
                name="Regresión lineal Qo-Np",
                line=dict(color="#0057FF", width=3, dash="solid"),
                hovertemplate=(
                    "<b>Regresión semilog</b><br>Np: %{x:,.2f} mb<br>"
                    "Qo: %{y:,.2f} bpd<extra></extra>"
                )
            ))
        fig_np.update_layout(
            title=f"<b>Qo vs Np - {pozo_sel}</b>",
            template="plotly_white",
            height=620,
            hovermode="closest",
            margin=dict(l=70, r=35, t=80, b=70),
            plot_bgcolor="#F8F8FF",
            paper_bgcolor="white",
            font=dict(family="Segoe UI, Arial", size=13, color="#111827"),
            title_font=dict(size=22, family="Arial Black, Segoe UI", color="#111827"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
        )
        fig_np.update_xaxes(
            title_text="<b>Np acumulada (mb)</b>",
            type="linear",
            showgrid=True,
            gridcolor="#E5E7EB",
            showline=True,
            linewidth=1.3,
            linecolor="#111827",
            mirror=True
        )
        fig_np.update_yaxes(
            title_text="<b>Qo aceite (bpd)</b>",
            type="log",
            showgrid=True,
            gridcolor="#E5E7EB",
            minor=dict(showgrid=True, gridcolor="#EEF2F7"),
            showline=True,
            linewidth=1.3,
            linecolor="#111827",
            mirror=True
        )

        if info_sel is not None:
            fecha_fin_resultados_dca = (
                curva_np_pronostico[COL_FECHA].max() if not curva_np_pronostico.empty else None
            )
            agregar_resultados_ajuste_dca(fig, info_sel, np_real_mb,
                np_total_pronostico_mb, reserva_pronostico_mb, qo_limite_dca, fecha_fin_resultados_dca)
            agregar_resultados_ajuste_dca(fig_np, info_sel, np_real_mb,
                np_total_pronostico_mb, reserva_pronostico_mb, qo_limite_dca, fecha_fin_resultados_dca)

        col_graf_tiempo, col_graf_np = st.columns(2, gap="large")
        with col_graf_tiempo:
            st.plotly_chart(aplicar_estilo_grafico_dca(fig), use_container_width=True,
                key="dca_grafico_tiempo", theme=None,
                config={"editable": False, "edits": {"annotationPosition": True}, "displaylogo": False})
        with col_graf_np:
            st.plotly_chart(aplicar_estilo_grafico_dca(fig_np), use_container_width=True,
                key="dca_grafico_np", theme=None,
                config={"editable": False, "edits": {"annotationPosition": True}, "displaylogo": False})

        if len(curva_pronostico_grafica) > 1:
            st.markdown("#### Datos de Pronóstico desde último Qo")
            tabla_curva = curva_pronostico_grafica[
                [COL_FECHA, "Qo pronóstico (bpd)"]
            ].copy().rename(columns={COL_FECHA: "Fecha"})
            tabla_curva["Fecha"] = tabla_curva["Fecha"].dt.strftime("%Y-%m-%d")
            st.caption("Incluye el último Qo histórico como punto inicial y los puntos mensuales de la curva. Selecciona las celdas y copia con Ctrl+C para pegarlas en Excel.")
            st.dataframe(estilizar_tabla_dca(tabla_curva), use_container_width=True, hide_index=True)
            with st.expander("Copiar todos los datos para Excel"):
                st.text_area(
                    "Selecciona el contenido con Ctrl+A y copia con Ctrl+C",
                    value=tabla_curva.to_csv(index=False, sep="\t", decimal=","),
                    height=180,
                )
            archivo_curva = BytesIO()
            with pd.ExcelWriter(archivo_curva, engine="openpyxl") as escritor:
                tabla_curva.to_excel(escritor, index=False, sheet_name="Pronostico Qo")
            st.download_button(
                "Descargar curva en Excel",
                data=archivo_curva.getvalue(),
                file_name="pronostico_desde_ultimo_qo.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dca_descargar_curva_qo",
            )

        if info_sel is not None:
            resumen_sel = pd.DataFrame([info_sel]).copy()
            for col_fecha in ["Fecha última producción", "Fecha inicio ajuste", "Fecha fin ajuste"]:
                if col_fecha in resumen_sel.columns:
                    resumen_sel[col_fecha] = pd.to_datetime(resumen_sel[col_fecha]).dt.strftime("%d/%m/%Y")
            st.markdown(
                """
                <div class="dca-section-card">
                    <div class="dca-section-title">Resultado del pozo seleccionado</div>
                    <div class="dca-section-subtitle">Parámetros del ajuste exponencial calculados para el pozo activo.</div>
                </div>
                """,
                unsafe_allow_html=True
            )
            mostrar_tabla_resultado_dca(resumen_sel)

        st.markdown(
            f"""
            <div class="dca-section-card">
                <div class="dca-section-title">Resultados exportables: {etiqueta_universo_dca.lower()}</div>
                <div class="dca-section-subtitle">Para que el modulo abra rapido, el calculo masivo se ejecuta solo cuando presionas el boton.</div>
            </div>
            """,
            unsafe_allow_html=True
        )
        calcular_exportable = st.button(
            f"Calcular ajustes para {etiqueta_universo_dca.lower()}",
            key=f"dca_calcular_exportable_{key_universo_dca}",
            use_container_width=True
        )

        if calcular_exportable:
            with st.spinner(f"Calculando ajustes DCA para {etiqueta_universo_dca.lower()}..."):
                resultados = []
                for pozo in pozos_disponibles_dca:
                    df_i = prod_f[
                        (prod_f[COL_POZO].astype(str) == str(pozo))
                        & (prod_f[COL_FECHA] <= fin_mes_ref)
                    ].copy()
                    info_i, _, _ = _ajustar_exponencial_pozo(df_i, int(meses_ajuste), int(min_puntos))
                    if info_i is None:
                        ult = df_i[df_i[COL_QO] > 0].sort_values(COL_FECHA).tail(1)
                        resultados.append({
                            "Pozo": pozo,
                            "Yacimiento": df_i[COL_YAC].iloc[0] if not df_i.empty else "",
                            "Fecha ultima produccion": ult[COL_FECHA].iloc[0] if not ult.empty else pd.NaT,
                            "Qo ultima produccion (bpd)": ult[COL_QO].iloc[0] if not ult.empty else np.nan,
                            "Fecha inicio ajuste": pd.NaT,
                            "Fecha fin ajuste": pd.NaT,
                            "Puntos ajuste": 0,
                            "Qi ajuste (bpd)": np.nan,
                            "Di mensual nominal": np.nan,
                            "Di mensual nominal (%)": np.nan,
                            "Di anual equivalente (%)": np.nan,
                            "R2 log": np.nan,
                            "Modelo": "Sin ajuste",
                        })
                    else:
                        info_i = dict(info_i)
                        if "Fecha última producción" in info_i:
                            info_i["Fecha ultima produccion"] = info_i.pop("Fecha última producción")
                        if "Qo última producción (bpd)" in info_i:
                            info_i["Qo ultima produccion (bpd)"] = info_i.pop("Qo última producción (bpd)")
                        resultados.append(info_i)

                resultados_df = pd.DataFrame(resultados)
                if not resultados_df.empty:
                    resultados_df = resultados_df.sort_values(["Yacimiento", "Pozo"]).reset_index(drop=True)
                    resultados_show = resultados_df.copy()
                    for col_fecha in ["Fecha ultima produccion", "Fecha inicio ajuste", "Fecha fin ajuste"]:
                        resultados_show[col_fecha] = pd.to_datetime(resultados_show[col_fecha], errors="coerce").dt.strftime("%d/%m/%Y")
                    st.dataframe(estilizar_tabla_dca(resultados_show), use_container_width=True, height=360, hide_index=True)

                    export_df = resultados_df.copy()
                    for col_fecha in ["Fecha ultima produccion", "Fecha inicio ajuste", "Fecha fin ajuste"]:
                        export_df[col_fecha] = pd.to_datetime(export_df[col_fecha], errors="coerce").dt.strftime("%d/%m/%Y")
                    st.download_button(
                        "Descargar ajustes DCA CSV",
                        data=export_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"ajustes_dca_pozos_{key_universo_dca}.csv",
                        mime="text/csv"
                    )

# =========================================================
# SELECTOR GENERAL DE MÓDULO
# =========================================================

@st.cache_data(show_spinner="Preparando análisis histórico de RGA...")
def preparar_rga_por_yacimiento():
    """Reutiliza exactamente la RGA calculada para Producción por pozo."""
    prod = load_prod_calc().copy()
    columnas = [COL_FECHA, COL_YAC, COL_POZO, COL_QO, COL_QG_PCD, COL_RGA]
    if COL_POZO_FISICO in prod.columns:
        columnas.append(COL_POZO_FISICO)

    rga = prod[columnas].copy()
    rga[COL_FECHA] = pd.to_datetime(rga[COL_FECHA], errors="coerce")
    for columna in [COL_QO, COL_QG_PCD, COL_RGA]:
        rga[columna] = pd.to_numeric(rga[columna], errors="coerce")

    rga[COL_YAC] = rga[COL_YAC].astype(str).str.strip()
    rga[COL_POZO] = rga[COL_POZO].astype(str).str.strip()

    # Se incluyen solamente pozos que tuvieron producción de aceite al menos
    # una vez, pero se conservan sus meses con Qo=0 y RGA=0. Esta es la misma
    # lógica visual usada en Producción por pozo y evita unir periodos separados.
    rga = rga[
        rga[COL_FECHA].notna()
        & rga[COL_YAC].ne("")
        & rga[COL_POZO].ne("")
    ].copy()

    productores = (
        rga.groupby([COL_YAC, COL_POZO])[COL_QO]
        .transform("max")
        .gt(0)
    )
    rga = rga[productores].copy()

    historias = []
    for (yacimiento, pozo), historia in rga.groupby([COL_YAC, COL_POZO], sort=False):
        historia = historia.sort_values(COL_FECHA).drop_duplicates(COL_FECHA, keep="last")
        meses = pd.DataFrame({
            COL_FECHA: pd.date_range(
                historia[COL_FECHA].min(),
                historia[COL_FECHA].max(),
                freq="MS"
            )
        })
        historia = meses.merge(historia, on=COL_FECHA, how="left")
        historia[COL_YAC] = yacimiento
        historia[COL_POZO] = pozo
        for columna in [COL_QO, COL_QG_PCD, COL_RGA]:
            historia[columna] = historia[columna].fillna(0)
        if COL_POZO_FISICO in historia.columns:
            historia[COL_POZO_FISICO] = (
                historia[COL_POZO_FISICO].ffill().bfill().fillna(pozo)
            )
        historias.append(historia)

    if not historias:
        return rga.iloc[0:0].copy()

    rga = pd.concat(historias, ignore_index=True)

    return rga.sort_values([COL_YAC, COL_POZO, COL_FECHA]).reset_index(drop=True)


def construir_perfil_inyeccion(datos):
    """Perfil por terminacion con tiempo alineado y gasto diario calendario."""
    base = normalizar_columnas(datos)
    base[COL_FECHA] = pd.to_datetime(base[COL_FECHA], errors="coerce")
    base[COL_INY] = pd.to_numeric(base[COL_INY], errors="coerce")
    base = base[base[COL_FECHA].between("2019-01-01", "2026-12-31")].dropna(subset=[COL_POZO, COL_YAC]).copy()
    for col in [COL_POZO, COL_YAC]:
        base[col] = base[col].astype(str).str.strip()
    base["MES"] = base[COL_FECHA].dt.to_period("M").dt.to_timestamp()
    base[COL_INY] = base[COL_INY].where(base[COL_INY].ge(0) & np.isfinite(base[COL_INY]))
    mensual = base.groupby([COL_YAC, COL_POZO, "MES"])[COL_INY].agg(
        lambda v: v.sum(min_count=len(v))
    ).reset_index()
    curvas = []
    for (yac, pozo), historia in mensual.groupby([COL_YAC, COL_POZO]):
        positivos = historia.loc[historia[COL_INY].gt(0), "MES"]
        if positivos.empty:
            continue
        inicio = positivos.min()
        historia = historia[historia["MES"].ge(inicio)].set_index("MES")
        historia = historia.reindex(pd.date_range(inicio, historia.index.max(), freq="MS"))
        historia.index.name = "MES"
        historia[COL_YAC], historia[COL_POZO] = yac, pozo
        historia["MES_RELATIVO"] = np.arange(1, len(historia) + 1)
        historia["INYECCION_BPD"] = historia[COL_INY] * M3_A_BBL / historia.index.days_in_month
        curvas.append(historia.reset_index())
    if not curvas:
        return pd.DataFrame(), pd.DataFrame()
    curvas = pd.concat(curvas, ignore_index=True)
    # Perfil operativo: los paros quedan en curvas, no en la muestra de gasto activo.
    operativos = curvas[curvas["INYECCION_BPD"].gt(0)]
    perfil = operativos.groupby("MES_RELATIVO")["INYECCION_BPD"].agg(
        MEDIANA_BPD="median", P25_BPD=lambda v: v.quantile(0.25),
        P75_BPD=lambda v: v.quantile(0.75), POZOS_CON_DATO="count"
    ).reset_index()
    perfil["PERFIL_BPD"] = perfil["MEDIANA_BPD"].rolling(3, center=True, min_periods=1).mean()
    perfil.loc[perfil["POZOS_CON_DATO"].eq(0), "PERFIL_BPD"] = np.nan
    return curvas, perfil


def extrapolar_perfil_inyeccion(perfil, horizonte=240, ventana_ajuste=None, limite_bpd=None):
    """Tendencia log-lineal ponderada de meses activos, amortiguada a largo plazo."""
    historico = perfil.sort_values("MES_RELATIVO").copy()
    validos = historico[historico["MEDIANA_BPD"].gt(0)].copy()
    if validos.empty:
        raise ValueError("No hay meses con inyeccion positiva para ajustar la tendencia.")
    fin = int(validos["MES_RELATIVO"].max())
    if ventana_ajuste is not None:
        inicio_ajuste, fin_ajuste = ventana_ajuste
        ajuste = validos[validos["MES_RELATIVO"].between(inicio_ajuste, fin_ajuste)].copy()
        if len(ajuste) < 3:
            raise ValueError(f"Se necesitan al menos 3 meses con inyeccion positiva entre los meses {inicio_ajuste} y {fin_ajuste} para ajustar KTIA. Amplia la seleccion de inyectores.")
    else:
        ajuste = validos[validos["MES_RELATIVO"].gt(fin - 24)].copy()
        if len(ajuste) < 3:
            ajuste = validos.tail(24).copy()
    x = ajuste["MES_RELATIVO"].to_numpy(dtype=float)
    y = np.log(ajuste["MEDIANA_BPD"].to_numpy(dtype=float))
    pesos = ajuste["POZOS_CON_DATO"].to_numpy(dtype=float)
    if len(ajuste) >= 3:
        pendiente, intercepto = np.polyfit(x - fin, y, 1, w=np.sqrt(pesos))
    else:
        pendiente, intercepto = 0.0, float(np.average(y, weights=pesos))
    # Se ancla en el ultimo perfil operativo para mantener continuidad.
    referencia = float(validos["PERFIL_BPD"].iloc[-1])
    tau = 24.0
    salida = historico.set_index("MES_RELATIVO").reindex(range(1, horizonte + 1))
    salida.index.name = "MES_RELATIVO"
    salida = salida.reset_index()
    futuro = salida["MES_RELATIVO"].gt(fin)
    h = np.maximum(salida["MES_RELATIVO"].to_numpy(dtype=float) - fin, 0)
    log_proyeccion = np.log(referencia) + pendiente * tau * (-np.expm1(-h / tau))
    proyeccion = np.exp(np.clip(log_proyeccion, -700, 700))
    salida["HISTORICO_BPD"] = salida["PERFIL_BPD"]
    # Huecos internos se identifican como interpolados, nunca como observaciones.
    huecos = ~futuro & salida["PERFIL_BPD"].isna()
    salida["PERFIL_BPD"] = salida["PERFIL_BPD"].interpolate(limit_area="inside")
    salida["PROYECTADO_BPD"] = np.where(futuro, proyeccion, np.nan)
    salida.loc[futuro, "PERFIL_BPD"] = proyeccion[futuro]
    salida["POZOS_CON_DATO"] = salida["POZOS_CON_DATO"].fillna(0).astype(int)
    salida["ETAPA"] = np.where(futuro, "Proyectado", "Historico operativo")
    salida.loc[huecos, "ETAPA"] = "Interpolado sin dato operativo"
    modelo = "Tendencia log-lineal amortiguada" if len(ajuste) >= 3 else "Nivel operativo: datos insuficientes para tendencia"
    salida["MODELO"] = np.where(futuro, modelo, "Mediana activa + media movil 3 meses")
    salida["GASTO_PROYECTADO_BPD"] = salida["PROYECTADO_BPD"]
    salida["ORIGEN_GASTO"] = "Ajuste a historia operativa del yacimiento seleccionado"
    salida["PENDIENTE_LOG_MES"] = float(pendiente)
    salida["AMORTIGUACION_MESES"] = tau
    salida["MESES_AJUSTE"] = len(ajuste)
    salida["INICIO_AJUSTE"] = int(x.min())
    salida["FIN_AJUSTE"] = int(x.max())
    salida["AJUSTE_BPD"] = np.where(
        salida["MES_RELATIVO"].between(x.min(), x.max()),
        np.exp(np.clip(intercepto + pendiente * (salida["MES_RELATIVO"] - fin), -700, 700)),
        np.nan
    )
    salida["PERFIL_SIN_LIMITE_BPD"] = salida["PERFIL_BPD"]
    salida["LIMITE_PLAN_BPD"] = np.nan if limite_bpd is None else float(limite_bpd)
    salida["LIMITADO_POR_PLAN"] = False
    if limite_bpd is not None:
        if not np.isfinite(limite_bpd) or limite_bpd <= 0:
            raise ValueError("El limite del Plan debe ser positivo y finito.")
        salida["LIMITADO_POR_PLAN"] = salida["PERFIL_BPD"].gt(limite_bpd)
        for columna in ["PERFIL_BPD", "PROYECTADO_BPD", "GASTO_PROYECTADO_BPD"]:
            salida[columna] = salida[columna].clip(upper=limite_bpd)
        salida.loc[salida["LIMITADO_POR_PLAN"], "ETAPA"] += " limitado por Plan"
        salida["MODELO"] += f"; techo del Plan {limite_bpd:g} b/d"
    salida["PLAN_HISTORICO_BPD"] = salida["PERFIL_BPD"].where(~futuro)
    return salida, referencia, fin


def analisis_perfil_inyeccion():
    st.subheader("Perfil tipo de inyecci\u00f3n de agua | 2019-2026")
    datos = normalizar_columnas(load_table(TABLA_PROD))
    fechas = pd.to_datetime(datos[COL_FECHA], errors="coerce")
    volumen = pd.to_numeric(datos[COL_INY], errors="coerce")
    datos = datos.dropna(subset=[COL_YAC, COL_POZO]).copy()
    for col in [COL_YAC, COL_POZO]:
        datos[col] = datos[col].astype(str).str.strip()
    disponibles = datos.loc[datos.index.intersection(fechas[fechas.between("2019-01-01", "2026-12-31") & volumen.gt(0)].index)]
    if disponibles.empty:
        st.info("No hay historia de inyecci\u00f3n positiva entre 2019 y 2026.")
        return
    yac = st.selectbox("Yacimiento del perfil de inyecci\u00f3n",
                       sorted(disponibles[COL_YAC].unique()), key="perfil_iny_yac")
    opciones = sorted(disponibles.loc[disponibles[COL_YAC].eq(yac), COL_POZO].unique())
    seleccion = st.multiselect("Inyectores / terminaciones del perfil", opciones, default=opciones,
                               key=f"perfil_iny_pozos_{yac}")
    if not seleccion:
        st.info("Selecciona al menos un inyector para construir el perfil.")
        return
    curvas, perfil = construir_perfil_inyeccion(datos[datos[COL_YAC].eq(yac) & datos[COL_POZO].isin(seleccion)])
    if perfil.empty:
        st.info("No hay datos v\u00e1lidos para construir el perfil.")
        return
    positivos = curvas[curvas[COL_INY].gt(0)]
    ultima = positivos["MES"].max()
    st.caption(f"Historia positiva utilizada: {positivos['MES'].min():%m/%Y} a {ultima:%m/%Y}. "
               f"Muestra: {curvas[COL_POZO].nunique()} terminaciones. Perfil por terminaci\u00f3n, en b/d calendario.")
    if ultima.year < 2026:
        st.info("La selecci\u00f3n no contiene inyecci\u00f3n positiva en 2026. El tramo observado usa la historia disponible; el resto del horizonte es un escenario proyectado.")
    with st.expander("Modelo del perfil operativo y proyecci\u00f3n a 240 meses", expanded=True):
        st.markdown("""
- Gasto mensual = INJ (m\u00b3) x 6.2898 / d\u00edas calendario, en b/d.
- Se alinean las terminaciones desde su primer mes de inyecci\u00f3n positiva dentro de 2019-2026; no necesariamente desde su inicio real.
- El perfil operativo usa la mediana de **gastos positivos**, suavizada con 3 observaciones. Los paros siguen visibles en las curvas individuales y en la descarga de historia, pero no reducen el gasto de operaci\u00f3n a cero.
- Para KTIA se usa exclusivamente la tendencia de los meses relativos **1 a 40**, inclusivos. Se conserva la historia completa y se ancla la proyeccion en el ultimo gasto operativo.
- Para los otros yacimientos se ajusta ln(q) = a + b(t - T) a las medianas activas de los \u00faltimos 24 meses relativos, ponderando por terminaciones activas. Si hay menos de 3 observaciones, se ampl\u00eda a las \u00faltimas 24 observaciones disponibles.
- Proyecci\u00f3n: **q(T+h) = q(T) x exp[b x 24 x (1 - exp(-h/24))]**. La pendiente b proviene de la historia de la selecci\u00f3n y q(T) del \u00faltimo perfil operativo. Puede crecer o disminuir, conservando continuidad y valores positivos.
- La amortiguaci\u00f3n de 24 meses es un supuesto expl\u00edcito de largo plazo, no un par\u00e1metro calibrado. Evita prolongar indefinidamente una tendencia reciente. No es un modelo de presi\u00f3n ni de capacidad de inyecci\u00f3n.
- Este perfil representa una terminaci\u00f3n **en operaci\u00f3n**; no incluye disponibilidad futura ni es el total del yacimiento. Los meses internos sin datos activos se interpolan y se identifican en el CSV. P25-P75 representa dispersi\u00f3n hist\u00f3rica, no incertidumbre del pron\u00f3stico.
""")
    st.markdown("#### Perfil del Plan de desarrollo: 240 meses (20 a\u00f1os)")
    ventana_ajuste = (1, 40) if str(yac).strip().upper() == "KTIA" else None
    try:
        perfil, referencia, fin_historico = extrapolar_perfil_inyeccion(
            perfil, ventana_ajuste=ventana_ajuste
        )
    except ValueError as exc:
        st.warning(str(exc))
        return
    if str(yac).strip().upper() == "KTIA":
        st.caption("KTIA: proyeccion sin limite de gasto, usando la tendencia de los meses 1-40 y la amortiguacion de 24 meses hasta el mes 240.")
    pendiente = float(perfil["PENDIENTE_LOG_MES"].iloc[0])
    n_ajuste = int(perfil["MESES_AJUSTE"].iloc[0])
    st.caption(
        f"Tendencia mensual logar\u00edtmica ajustada: {pendiente:+.5f}. "
        f"Intervalo de ajuste: meses {int(perfil['INICIO_AJUSTE'].iloc[0])}-{int(perfil['FIN_AJUSTE'].iloc[0])}. "
        f"Observaciones de ajuste: {n_ajuste}. Gasto al mes {fin_historico}: {referencia:,.1f} b/d. "
        f"Gasto al mes 240: {perfil['PERFIL_BPD'].iloc[-1]:,.1f} b/d. "
        "Los 240 meses incluyen la historia."
    )
    if n_ajuste < 3:
        st.info("Hay menos de 3 meses activos: se mantiene el nivel operativo; no hay datos suficientes para estimar una tendencia.")
    mostrar = st.checkbox("Mostrar curvas individuales alineadas", value=True, key="perfil_iny_individuales")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.08)
    if mostrar:
        for pozo, historia in curvas.groupby(COL_POZO):
            fig.add_trace(go.Scatter(
                x=historia["MES_RELATIVO"], y=historia["INYECCION_BPD"], name=str(pozo), mode="lines",
                line=dict(color="rgba(100,116,139,0.25)", width=1), showlegend=False, connectgaps=False,
                hovertemplate=str(pozo) + "<br>Mes: %{x}<br>Inyecci\u00f3n: %{y:,.1f} b/d<extra></extra>"
            ), row=1, col=1)
    for columna, nombre, color, relleno in [
        ("P25_BPD", "Percentil 25", "#93C5FD", None),
        ("P75_BPD", "Percentil 75", "#93C5FD", "tonexty"),
        ("MEDIANA_BPD", "Mediana de inyectores activos", "#64748B", None),
        ("HISTORICO_BPD", "Perfil operativo observado (sin limite)", "#94A3B8", None),
        ("PLAN_HISTORICO_BPD", "Perfil del Plan", "#0369A1", None)
    ]:
        fig.add_trace(go.Scatter(
            x=perfil["MES_RELATIVO"], y=perfil[columna], name=nombre, mode="lines", connectgaps=False,
            fill=relleno, fillcolor="rgba(147,197,253,0.2)",
            line=dict(color=color, width=3 if columna == "PLAN_HISTORICO_BPD" else 1.5),
            hovertemplate="Mes: %{x}<br>Inyecci\u00f3n: %{y:,.1f} b/d<extra>%{fullData.name}</extra>"
        ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=perfil["MES_RELATIVO"], y=perfil["AJUSTE_BPD"],
        name="Ajuste log-lineal sobre historia operativa", mode="lines",
        line=dict(color="#7C3AED", width=2, dash="dot"), connectgaps=False
    ), row=1, col=1)
    tramo = perfil[perfil["MES_RELATIVO"].ge(fin_historico)].copy()
    tramo["CURVA_PROYECCION"] = tramo["PROYECTADO_BPD"]
    tramo.loc[tramo["MES_RELATIVO"].eq(fin_historico), "CURVA_PROYECCION"] = tramo["PLAN_HISTORICO_BPD"]
    fig.add_trace(go.Scatter(
        x=tramo["MES_RELATIVO"], y=tramo["CURVA_PROYECCION"],
        name="Proyecci\u00f3n: tendencia operativa amortiguada", mode="lines",
        line=dict(color="#EA580C", width=3, dash="dash"), connectgaps=False,
        hovertemplate="Mes: %{x}<br>Escenario: %{y:,.1f} b/d<extra></extra>"
    ), row=1, col=1)
    fig.add_vline(x=fin_historico + 0.5, line_dash="dot", line_color="#64748B", row=1, col=1)
    fig.update_xaxes(range=[1, 240])
    fig.add_trace(go.Bar(x=perfil["MES_RELATIVO"], y=perfil["POZOS_CON_DATO"],
                         name="Terminaciones con inyeccion positiva", marker_color="#94A3B8"), row=2, col=1)
    fig.update_layout(title=f"Perfil tipo de inyecci\u00f3n | {yac} | Historia + escenario a 240 meses",
                      template="plotly_white", height=720, legend=dict(orientation="h", y=-0.2))
    fig.update_yaxes(title_text="Inyecci\u00f3n (b/d calendario)", rangemode="tozero", row=1, col=1)
    fig.update_yaxes(title_text="Aportantes", rangemode="tozero", row=2, col=1)
    fig.update_xaxes(title_text="Mes desde la primera inyecci\u00f3n observada en 2019-2026", row=2, col=1)
    st.plotly_chart(fig, use_container_width=True, key="perfil_iny_grafico")
    tabla = perfil[["MES_RELATIVO", "PERFIL_BPD", "MEDIANA_BPD", "P25_BPD", "P75_BPD", "POZOS_CON_DATO", "ETAPA", "MODELO", "GASTO_PROYECTADO_BPD", "ORIGEN_GASTO", "PENDIENTE_LOG_MES", "AMORTIGUACION_MESES", "MESES_AJUSTE", "INICIO_AJUSTE", "FIN_AJUSTE", "LIMITE_PLAN_BPD", "LIMITADO_POR_PLAN", "PERFIL_SIN_LIMITE_BPD"]].copy()
    tabla.columns = ["Tiempo (mes)", "Inyecci\u00f3n perfil tipo (b/d)", "Mediana observada (b/d)",
                     "Percentil 25 (b/d)", "Percentil 75 (b/d)", "Terminaciones con dato",
                     "Etapa", "Modelo", "Gasto proyectado (b/d)", "Origen del gasto",
                     "Pendiente log mensual", "Amortiguacion (meses)", "Meses de ajuste", "Mes inicial del ajuste", "Mes final del ajuste", "Limite del Plan (b/d)", "Limitado por Plan", "Perfil sin limite (b/d)"]
    st.dataframe(tabla, use_container_width=True, hide_index=True)
    st.download_button("Descargar perfil tipo CSV", tabla.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"perfil_inyeccion_{yac}_240_meses.csv", mime="text/csv", key="perfil_iny_csv")
    st.download_button("Descargar historia alineada CSV", curvas.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"historia_inyeccion_alineada_{yac}.csv", mime="text/csv", key="perfil_iny_hist_csv")


def analisis_rga_yacimiento():
    analisis = st.radio(
        "Analisis por yacimiento", ["RGA historica", "Perfil tipo de inyeccion"],
        horizontal=True, key="rga_tipo_analisis"
    )
    if analisis == "Perfil tipo de inyeccion":
        analisis_perfil_inyeccion()
        return

    st.markdown(
        """
        <div style="background:linear-gradient(90deg,#17324D 0%,#254F73 100%);"
             "border-radius:10px;padding:16px 20px;margin:4px 0 16px 0;"
             "box-shadow:0 8px 20px rgba(15,23,42,.16);color:white;">
            <div style="font-size:24px;font-weight:850;">Análisis histórico de RGA por yacimiento</div>
            <div style="font-size:13px;color:#D9E8F5;margin-top:4px;">
                Comportamiento de la relación gas-aceite de todos los pozos productores del yacimiento.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    rga_base = preparar_rga_por_yacimiento()
    if rga_base.empty:
        st.warning("No existen registros con producción de aceite para analizar la RGA.")
        return

    yacimientos = sorted(rga_base[COL_YAC].dropna().unique().tolist())
    col_yacimiento, col_poblacion = st.columns([1.0, 1.8])
    with col_yacimiento:
        yac_sel = st.selectbox(
            "Yacimiento",
            yacimientos,
            key="rga_analisis_yacimiento"
        )
    with col_poblacion:
        modo_poblacion = st.radio(
            "Población de pozos",
            ["Todos los pozos históricos", "Operando en agosto de 2026"],
            horizontal=True,
            key="rga_analisis_poblacion"
        )

    rga_yac = rga_base[rga_base[COL_YAC] == yac_sel].copy()
    if modo_poblacion == "Operando en agosto de 2026":
        activos_agosto_2026 = set(
            rga_yac.loc[
                (rga_yac[COL_FECHA].dt.year == 2026)
                & (rga_yac[COL_FECHA].dt.month == 8)
                & (rga_yac[COL_QO] > 0),
                COL_POZO
            ].astype(str)
        )
        rga_yac = rga_yac[rga_yac[COL_POZO].isin(activos_agosto_2026)].copy()

    if rga_yac.empty:
        st.warning(
            f"No se encontraron pozos de {yac_sel} operando con Qo mayor que cero en agosto de 2026."
        )
        return

    pozos_yac = sorted(rga_yac[COL_POZO].dropna().unique().tolist())
    clave_yac = re.sub(r"[^A-Za-z0-9_]+", "_", str(yac_sel))
    clave_poblacion = "activos_ago_2026" if modo_poblacion.startswith("Operando") else "historicos"

    col_pozos, col_fechas, col_escala = st.columns([2.2, 1.3, 1.0])
    with col_pozos:
        pozos_sel = st.multiselect(
            "Pozos / terminaciones",
            pozos_yac,
            default=pozos_yac,
            key=f"rga_analisis_pozos_{clave_yac}_{clave_poblacion}"
        )

    fecha_min = rga_yac[COL_FECHA].min().date()
    fecha_max = rga_yac[COL_FECHA].max().date()
    with col_fechas:
        rango_fechas = st.date_input(
            "Periodo histórico",
            value=(fecha_min, fecha_max),
            min_value=fecha_min,
            max_value=fecha_max,
            key=f"rga_analisis_fechas_{clave_yac}_{clave_poblacion}"
        )
    with col_escala:
        escala_cartesiana = st.checkbox(
            "Escala cartesiana",
            value=False,
            key="rga_analisis_escala_cartesiana",
        )
        escala_log = not escala_cartesiana
        mostrar_yacimiento = st.checkbox(
            "Curva del yacimiento",
            value=True,
            key="rga_analisis_curva_yacimiento"
        )

    if not pozos_sel:
        st.info("Selecciona uno o más pozos para generar el análisis.")
        return

    rga_fil = rga_yac[rga_yac[COL_POZO].isin(pozos_sel)].copy()
    if isinstance(rango_fechas, (tuple, list)) and len(rango_fechas) == 2:
        fecha_ini, fecha_fin = pd.to_datetime(rango_fechas[0]), pd.to_datetime(rango_fechas[1])
        rga_fil = rga_fil[rga_fil[COL_FECHA].between(fecha_ini, fecha_fin)].copy()

    if rga_fil.empty:
        st.warning("No hay información de RGA para los filtros seleccionados.")
        return

    rga_campo = (
        rga_fil.groupby(COL_FECHA, as_index=False)
        .agg(QO_YAC=(COL_QO, "sum"), QG_PCD_YAC=(COL_QG_PCD, "sum"))
        .sort_values(COL_FECHA)
    )
    rga_campo["RGA_YACIMIENTO"] = np.where(
        rga_campo["QO_YAC"] > 0,
        rga_campo["QG_PCD_YAC"] / rga_campo["QO_YAC"],
        0
    )

    # Convención probabilística petrolera: P10 es la curva alta
    # (percentil 90), P50 la mediana y P90 la curva baja (percentil 10).
    percentiles = (
        rga_fil.groupby(COL_FECHA)[COL_RGA]
        .agg(
            P10=lambda s: s.quantile(0.90),
            P50=lambda s: s.quantile(0.50),
            P90=lambda s: s.quantile(0.10),
            MUESTRA="size"
        )
        .reset_index()
        .sort_values(COL_FECHA)
    )

    ultimos = (
        rga_fil.sort_values([COL_POZO, COL_FECHA])
        .groupby(COL_POZO, as_index=False)
        .tail(1)
    )
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Yacimiento", yac_sel)
    k2.metric(
        "Pozos de la muestra",
        f"{rga_fil[COL_POZO].nunique():,.0f}",
        help=modo_poblacion
    )
    k3.metric("Registros históricos", f"{len(rga_fil):,.0f}")
    rga_actual_yac = rga_campo["RGA_YACIMIENTO"].iloc[-1] if not rga_campo.empty else 0
    k4.metric("RGA más reciente del yacimiento", f"{rga_actual_yac:,.0f} pc/bl")

    fig = go.Figure()
    grises = ["#9CA3AF", "#727985", "#B8BDC5", "#535B65"]
    for idx, pozo in enumerate(pozos_sel):
        serie = rga_fil[rga_fil[COL_POZO] == pozo].sort_values(COL_FECHA)
        if serie.empty:
            continue
        fig.add_trace(go.Scattergl(
            x=serie[COL_FECHA],
            y=serie[COL_RGA],
            mode="lines+markers",
            name=str(pozo),
            line=dict(width=1, color=grises[idx % len(grises)]), opacity=.55, legendrank=100,
            marker=dict(size=3),
            customdata=serie[[COL_QO, COL_QG_PCD]],
            hovertemplate=(
                f"<b>{pozo}</b><br>"
                "Fecha: %{x|%d/%m/%Y}<br>"
                "RGA: %{y:,.2f} pc/bl<br>"
                "Qo: %{customdata[0]:,.2f} bpd<br>"
                "Qg: %{customdata[1]:,.0f} pcd<extra></extra>"
            )
        ))

    if mostrar_yacimiento:
        fig.add_trace(go.Scattergl(
            x=rga_campo[COL_FECHA],
            y=rga_campo["RGA_YACIMIENTO"],
            mode="lines",
            name=f"{yac_sel} ponderada",
            line=dict(width=3, color="#111827", dash="dash"), legendrank=13,
            hovertemplate="Fecha: %{x|%d/%m/%Y}<br>RGA yacimiento: %{y:,.2f} pc/bl<extra></extra>"
        ))

    colores_percentiles = {"P10": "#C91D2E", "P50": "#39FF14", "P90": "#1742C4"}
    nombres_percentiles = {"P10": "curva alta", "P50": "mediana", "P90": "curva baja"}
    ultimos_percentiles = {}
    for nombre in ("P90", "P10", "P50"):
        serie = percentiles[nombre]
        visible = serie.where(serie.gt(0)) if escala_log else serie
        valido = np.isfinite(visible)
        if valido.any():
            ultimo = percentiles.loc[valido].iloc[-1]
            ultimos_percentiles[nombre] = f"{ultimo[nombre]:,.2f} pc/bl \u00b7 {ultimo[COL_FECHA]:%d/%m/%Y}"
        fig.add_trace(go.Scattergl(
            x=percentiles[COL_FECHA], y=visible,
            mode="lines+markers" if valido.sum() == 1 else "lines",
            name=f"{nombre} ({nombres_percentiles[nombre]})",
            line=dict(width=4 if nombre == "P50" else 3, color=colores_percentiles[nombre],
                      dash="dot" if nombre == "P50" else "solid"),
            marker=dict(size=7),
            legendrank={"P10": 10, "P50": 11, "P90": 12}[nombre],
            fill="tonexty" if nombre == "P10" else None,
            fillcolor="rgba(100,116,139,0.10)",
            customdata=percentiles[["MUESTRA"]],
            hovertemplate=("Fecha: %{x|%d/%m/%Y}<br>" + nombre +
                           ": %{y:,.2f} pc/bl<br>Muestra: %{customdata[0]} pozos<extra></extra>"),
        ))

    if ultimos_percentiles:
        resumen = "<br>".join(
            f"<span style='color:{colores_percentiles[nombre]}'><b>{nombre}</b></span>"
            f" &nbsp; {ultimos_percentiles.get(nombre, 'Sin dato visible')}"
            for nombre in ("P10", "P50", "P90")
        )
        fig.add_annotation(
            x=.025, y=.97, xref="paper", yref="paper", xanchor="left", yanchor="top",
            text="<b>RGA \u00b7 \u00faltimo punto</b><br>" + resumen, align="left", showarrow=False,
            bgcolor="rgba(255,255,255,.95)", bordercolor="#A0AEC0", borderwidth=1, borderpad=9,
            font=dict(size=12, color="#15263B"),
        )

    fig.update_layout(
        title=f"<b>Comportamiento histórico de RGA · {yac_sel}</b>",
        template="plotly_white",
        height=680,
        editrevision=f"rga:{clave_yac}:{clave_poblacion}",
        hovermode="closest",
        margin=dict(l=30, r=30, t=70, b=40),
        legend=dict(
            title="Pozo / terminación",
            orientation="v",
            yanchor="top",
            y=1,
            xanchor="left",
            x=1.01
        )
    )
    fig.update_xaxes(title="Fecha", tickformat="%Y", showgrid=True, gridcolor="#E5E7EB")
    fig.update_yaxes(
        title="RGA (pc/bl)",
        type="log" if escala_log else "linear",
        rangemode="tozero" if not escala_log else None,
        showgrid=True,
        gridcolor="#E5E7EB"
    )
    for referencia in (100, 1000, 10000):
        fig.add_hline(
            y=referencia, layer="above", line=dict(color="#C45100", width=2.5, dash="dash"),
            label=dict(text=f"{referencia:,}", textposition="end", yanchor="bottom",
                       padding=4, font=dict(size=13, color="#A84000")),
        )
    st.caption(
        "P10 = percentil 90 (escenario alto), P50 = mediana y P90 = percentil 10 (escenario bajo). "
        "Las curvas se recalculan con los pozos, fechas y población visibles."
    )
    st.plotly_chart(
        fig,
        use_container_width=True,
        key=f"grafico_rga_yacimiento_{clave_yac}_{clave_poblacion}",
        config={"displaylogo": False, "editable": False, "edits": {"annotationPosition": True}},
    )

    resumen = (
        rga_fil.groupby(COL_POZO, as_index=False)
        .agg(
            FECHA_INICIO=(COL_FECHA, "min"),
            FECHA_ULTIMA=(COL_FECHA, "max"),
            RGA_PROMEDIO=(COL_RGA, "mean"),
            RGA_MAXIMA=(COL_RGA, "max"),
            REGISTROS=(COL_RGA, "size")
        )
        .merge(
            ultimos[[COL_POZO, COL_RGA, COL_QO]].rename(columns={
                COL_RGA: "RGA_RECIENTE",
                COL_QO: "QO_RECIENTE"
            }),
            on=COL_POZO,
            how="left"
        )
        .sort_values("RGA_RECIENTE", ascending=False)
    )

    st.markdown("<div class='section-title'>Resumen por pozo / terminación</div>", unsafe_allow_html=True)
    resumen_mostrar = resumen.rename(columns={
        COL_POZO: "Pozo / Terminación",
        "FECHA_INICIO": "Inicio producción",
        "FECHA_ULTIMA": "Última producción",
        "RGA_PROMEDIO": "RGA promedio (pc/bl)",
        "RGA_MAXIMA": "RGA máxima (pc/bl)",
        "RGA_RECIENTE": "RGA reciente (pc/bl)",
        "QO_RECIENTE": "Qo reciente (bpd)",
        "REGISTROS": "Meses con producción"
    })
    st.dataframe(
        resumen_mostrar,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Inicio producción": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Última producción": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "RGA promedio (pc/bl)": st.column_config.NumberColumn(format="%.2f"),
            "RGA máxima (pc/bl)": st.column_config.NumberColumn(format="%.2f"),
            "RGA reciente (pc/bl)": st.column_config.NumberColumn(format="%.2f"),
            "Qo reciente (bpd)": st.column_config.NumberColumn(format="%.2f")
        }
    )

    exportar = rga_fil[[COL_FECHA, COL_YAC, COL_POZO, COL_QO, COL_QG_PCD, COL_RGA]].copy()
    exportar[COL_FECHA] = exportar[COL_FECHA].dt.strftime("%d/%m/%Y")
    st.download_button(
        "Descargar histórico RGA CSV",
        data=exportar.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"rga_historica_{clave_yac}.csv",
        mime="text/csv",
        key=f"descarga_rga_{clave_yac}"
    )

import navegacion as _navegacion

# Actualiza tambien las sesiones abiertas que conservaron el menu anterior.
if getattr(_navegacion, "VERSION_MENU", 0) != 6:
    importlib.invalidate_caches()
    _navegacion = importlib.reload(_navegacion)

vista = _navegacion.renderizar_menu()

if vista in ["Pronóstico", "Type Curve"]:
    def seleccionar_submodulo_pronostico():
        _navegacion.seleccionar_modulo(st.session_state["pronostico_submodulo"])

    st.session_state["pronostico_submodulo"] = vista
    st.radio(
        "Módulo de Pronóstico", ["Pronóstico", "Type Curve"],
        format_func=lambda opcion: "Curvas de declinación (DCA)" if opcion == "Pronóstico" else opcion,
        horizontal=True, key="pronostico_submodulo",
        on_change=seleccionar_submodulo_pronostico,
    )

# =========================================================
# FILTROS SOLO PARA PRODUCCIÓN POR POZO Y COMPARATIVA
# =========================================================
if vista in ["Producción por pozo", "Comparativa por pozo"]:
    import mediciones_qps as _qps
    revision_qps = Path(_qps.__file__).stat().st_mtime_ns
    if getattr(_qps, "_REVISION_ARCHIVO_CARGADO", None) != revision_qps:
        importlib.invalidate_caches()
        _qps = importlib.reload(_qps)
        _qps._REVISION_ARCHIVO_CARGADO = revision_qps

if vista == "Producción por pozo":
    from html import escape

    import produccion_estilo as _estilo_prod
    revision_estilo_prod = Path(_estilo_prod.__file__).stat().st_mtime_ns
    if getattr(_estilo_prod, "_REVISION_ARCHIVO_CARGADO", None) != revision_estilo_prod:
        importlib.invalidate_caches()
        _estilo_prod = importlib.reload(_estilo_prod)
        _estilo_prod._REVISION_ARCHIVO_CARGADO = revision_estilo_prod
    st.markdown(_estilo_prod.CSS, unsafe_allow_html=True)
    st.markdown('<div class="prod-style-marker"></div>', unsafe_allow_html=True)

if vista in ["Producción por pozo", "Comparativa por pozo"]:

    if vista == "Producción por pozo":
        st.markdown("<div class='filter-box'>", unsafe_allow_html=True)

    if vista == "Producción por pozo":
        f2, f_modo = st.columns([1.7, 1.5], gap="medium")
    else:
        f2 = st.container()

    if vista == "Producción por pozo":
        with f_modo:
            modo_vista_pozo = st.radio(
                "Tipo de historia",
                ["Por terminación", "Historia completa por pozo"],
                horizontal=False,
                key="prod_modo_historia_pozo"
            )
            mostrar_mapa_produccion = st.checkbox(
                "Mostrar mapa del pozo", value=True, key="prod_mostrar_mapa")
    else:
        modo_vista_pozo = "Por terminación"

    df_prod_pozo_fisico = agregar_pozo_fisico(df, df_coord)
    df_base_filtro = df_prod_pozo_fisico.copy()

    if vista == "Producción por pozo":
        with f2:
            col_selector_pozo = (
                "POZO_FISICO"
                if modo_vista_pozo == "Historia completa por pozo"
                else COL_POZO
            )
            etiqueta_selector_pozo = (
                "Pozo"
                if col_selector_pozo == "POZO_FISICO"
                else "Pozo / Terminación"
            )

            pozos = sorted(df_base_filtro[col_selector_pozo].dropna().astype(str).unique())

            if not pozos:
                st.warning("No hay pozos con datos de producci\u00f3n.")
                st.stop()

            pozo_sel = st.selectbox(
                etiqueta_selector_pozo,
                pozos,
                key="prod_pozo_sel"
            )
            mostrar_seguimiento_pozo = st.checkbox(
                "Mostrar seguimiento",
                value=False,
                key="prod_mostrar_seguimiento_pozo"
            )

        # Base real del pozo seleccionado.
        if modo_vista_pozo == "Historia completa por pozo":
            df_pozo_raw = df_prod_pozo_fisico[
                df_prod_pozo_fisico["POZO_FISICO"].astype(str) == str(pozo_sel)
            ].copy()
        else:
            df_pozo_raw = df[
                df[COL_POZO].astype(str) == str(pozo_sel)
            ].copy()
    else:
        pass

    if vista == "Producción por pozo":
        yacs_pozo = sorted(df_pozo_raw[COL_YAC].dropna().astype(str).str.strip().unique())
        if not yacs_pozo:
            st.warning("El pozo seleccionado no tiene yacimiento asignado.")
            st.stop()
        with f2:
            if len(yacs_pozo) > 1:
                etiqueta_yac = (
                    "Yacimiento del mapa" if modo_vista_pozo == "Historia completa por pozo"
                    else "Yacimiento del pozo")
                yacimiento_mapa_produccion = st.selectbox(
                    etiqueta_yac, yacs_pozo,
                    key=f"prod_yacimiento_pozo_{modo_vista_pozo}_{pozo_sel}")
            else:
                yacimiento_mapa_produccion = yacs_pozo[0]
            seleccion_estado_pozo = df_prod_pozo_fisico.loc[
                df_prod_pozo_fisico[col_selector_pozo].astype(str).eq(str(pozo_sel))
                & df_prod_pozo_fisico[COL_YAC].astype(str).str.strip().eq(yacimiento_mapa_produccion),
                ["POZO_FISICO", COL_YAC]
            ].drop_duplicates().rename(columns={"POZO_FISICO": "POZO"})
            estado_pozo_seleccionado = aplicar_estados_pozos(seleccion_estado_pozo)
            estado_pozo_txt = (
                estado_pozo_seleccionado["ESTADO"].iloc[0]
                if not estado_pozo_seleccionado.empty else "Sin estado"
            )
            _estilo_prod.mostrar_estado_pozo(yacimiento_mapa_produccion, estado_pozo_txt)
        if modo_vista_pozo != "Historia completa por pozo":
            df_pozo_raw = df_pozo_raw.loc[
                df_pozo_raw[COL_YAC].astype(str).str.strip().eq(yacimiento_mapa_produccion)
            ].copy()
        st.markdown("</div>", unsafe_allow_html=True)

# =========================================================
# BASE DE PRODUCCIÓN SIN FILTRO DE FECHAS
# Solo aplica para Producción por pozo y Comparativa
# =========================================================
if vista == "Producción por pozo":

    eventos_yac_historia = pd.DataFrame()

    if vista == "Producción por pozo" and modo_vista_pozo == "Historia completa por pozo":
        dfp_full, eventos_yac_historia = preparar_historia_pozo_fisico(df_pozo_raw)
    else:
        df_pozo_completo = completar_fechas_pozo(df_pozo_raw)
        dfp_full = calcular_columnas_produccion(df_pozo_completo)

    # Ya no se filtra por rango de fechas.
    # Se usa toda la historia disponible del pozo.
    dfp = dfp_full.copy()

    dfp = dfp.sort_values(COL_FECHA).reset_index(drop=True)

    if dfp.empty:
        st.warning("No hay datos para el pozo seleccionado.")
        st.stop()

    prod_total = (
        dfp[[COL_ACEITE_BBL, COL_AGUA_BBL, COL_GAS_PC, COL_INY_BBL]]
        .fillna(0)
        .sum(axis=1)
    )

    df_prod = dfp[prod_total > 0].copy()

    if df_prod.empty:
        df_prod = dfp.copy()

    first_row = df_prod.iloc[0]
    last_row = df_prod.iloc[-1]

    es_historia_completa = modo_vista_pozo == "Historia completa por pozo"
    try:
        mediciones_qps = _qps.cargar_mediciones(ruta_db, revision_db_produccion, df_prod_pozo_fisico)
    except (OSError, ValueError) as exc:
        st.warning(f"No se pudieron cargar las mediciones QPS: {exc}")
        mediciones_qps = pd.DataFrame()
    if not mediciones_qps.empty:
        mediciones_qps = _qps.seleccionar_mediciones(
            mediciones_qps, pozo_sel, None if es_historia_completa else yacimiento_mapa_produccion
        )

    sistema_qps = "—"
    if not mediciones_qps.empty:
        sistemas = mediciones_qps["SIST"].dropna()
        sistemas = sistemas.loc[sistemas.ne("")]
        if not sistemas.empty:
            sistema_qps = sistemas.iloc[-1]

    muestreos_agua = load_muestreos_agua()
    if modo_vista_pozo == "Historia completa por pozo":
        clave_pozo_sel = normalizar_clave_texto(pd.Series([pozo_sel])).iloc[0]
        claves_terminaciones_pozo = set(
            normalizar_clave_texto(df_pozo_raw[COL_POZO].dropna()).tolist()
        )
        clave_muestreos_pozo = normalizar_clave_texto(muestreos_agua["POZO"])
        clave_muestreos_terminacion = normalizar_clave_texto(muestreos_agua["TERMINACION"])
        df_muestreos_pozo = muestreos_agua[
            (clave_muestreos_pozo == clave_pozo_sel) |
            (clave_muestreos_terminacion.isin(claves_terminaciones_pozo))
        ].copy()
    else:
        clave_pozo_sel = normalizar_clave_texto(pd.Series([pozo_sel])).iloc[0]
        clave_muestreos_terminacion = normalizar_clave_texto(muestreos_agua["TERMINACION"])
        df_muestreos_pozo = muestreos_agua[
            clave_muestreos_terminacion == clave_pozo_sel
        ].copy()

    df_muestreos_pozo = df_muestreos_pozo.sort_values("FECHA MUESTREO").reset_index(drop=True)

    # Rango temporal común para todos los gráficos del pozo. Los muestreos de
    # agua pueden ser posteriores al último periodo productivo; al incluirlos
    # aquí todas las figuras conservan exactamente la misma escala horizontal.
    fechas_rango_pozo = [
        pd.to_datetime(dfp[COL_FECHA], errors="coerce").dropna()
    ]
    if not df_muestreos_pozo.empty:
        fechas_rango_pozo.append(
            pd.to_datetime(
                df_muestreos_pozo["FECHA MUESTREO"], errors="coerce"
            ).dropna()
        )

    if not mediciones_qps.empty:
        tiene_medicion = mediciones_qps[list(_qps.SERIES)].notna().any(axis=1)
        fechas_qps = mediciones_qps.loc[tiene_medicion, "FECHA"]
        if not fechas_qps.empty:
            fechas_rango_pozo.append(fechas_qps + pd.Timedelta(days=3))

    fechas_rango_pozo = pd.concat(fechas_rango_pozo, ignore_index=True).dropna()
    rango_fechas_graficos_pozo = None
    if not fechas_rango_pozo.empty:
        fecha_min_graficos_pozo = fechas_rango_pozo.min()
        fecha_max_graficos_pozo = fechas_rango_pozo.max()
        if fecha_min_graficos_pozo == fecha_max_graficos_pozo:
            fecha_max_graficos_pozo = fecha_max_graficos_pozo + pd.DateOffset(months=1)
        rango_fechas_graficos_pozo = [
            fecha_min_graficos_pozo,
            fecha_max_graficos_pozo
        ]

    if mostrar_seguimiento_pozo:
        seguimiento_actividades = load_seguimiento_actividades()
        if not seguimiento_actividades.empty:
            clave_seg_terminacion = normalizar_clave_texto(seguimiento_actividades["TERMINACION"])
            clave_seg_pozo = normalizar_clave_texto(seguimiento_actividades["POZO"])
            clave_pozo_sel_seg = normalizar_clave_texto(pd.Series([pozo_sel])).iloc[0]

            if modo_vista_pozo == "Historia completa por pozo":
                claves_terminaciones_seguimiento = set(
                    normalizar_clave_texto(df_pozo_raw[COL_POZO].dropna()).tolist()
                )
                df_seguimiento_pozo = seguimiento_actividades[
                    clave_seg_terminacion.isin(claves_terminaciones_seguimiento) |
                    (clave_seg_pozo == clave_pozo_sel_seg)
                ].copy()
            else:
                df_seguimiento_pozo = seguimiento_actividades[
                    clave_seg_terminacion == clave_pozo_sel_seg
                ].copy()
        else:
            df_seguimiento_pozo = pd.DataFrame(columns=["TERMINACION", "YACIMIENTO", "POZO", "FECHA", "ACTIVIDAD"])
    else:
        df_seguimiento_pozo = pd.DataFrame(columns=["TERMINACION", "YACIMIENTO", "POZO", "FECHA", "ACTIVIDAD"])

    df_seguimiento_pozo = df_seguimiento_pozo.sort_values("FECHA").reset_index(drop=True)
# =========================================================
# KPIs
# =========================================================
if vista == "Producción por pozo":

    yacs_prod_txt = first_row.get(COL_YAC, "")
    yacs_iny_txt = "-"
    if modo_vista_pozo == "Historia completa por pozo":
        df_yacs_info = df_pozo_raw.copy()
        for col in [COL_ACEITE, COL_AGUA, COL_GAS, COL_INY]:
            df_yacs_info[col] = pd.to_numeric(df_yacs_info[col], errors="coerce").fillna(0)

        yacs_prod = [
            y for y in df_yacs_info.loc[
                (df_yacs_info[COL_ACEITE] > 0) |
                (df_yacs_info[COL_AGUA] > 0) |
                (df_yacs_info[COL_GAS] > 0),
                COL_YAC
            ].dropna().astype(str).str.strip().unique()
            if y and y.upper() not in ["NAN", "NONE"]
        ]
        yacs_iny = [
            y for y in df_yacs_info.loc[
                df_yacs_info[COL_INY] > 0,
                COL_YAC
            ].dropna().astype(str).str.strip().unique()
            if y and y.upper() not in ["NAN", "NONE"]
        ]

        yacs_prod_txt = ", ".join(sorted(set(yacs_prod))) if yacs_prod else "-"
        yacs_iny_txt = ", ".join(sorted(set(yacs_iny))) if yacs_iny else "-"

    fecha_ultimo_muestreo = df_muestreos_pozo["FECHA MUESTREO"].max()
    fecha_ultimo_muestreo_txt = (
        fecha_ultimo_muestreo.strftime("%d/%m/%Y")
        if pd.notna(fecha_ultimo_muestreo)
        else "Sin muestreos disponibles"
    )
    agua_ultimo_muestreo_txt = ""
    if pd.notna(fecha_ultimo_muestreo):
        ultimo_muestreo = df_muestreos_pozo.loc[
            df_muestreos_pozo["FECHA MUESTREO"] == fecha_ultimo_muestreo
        ].iloc[-1]
        agua_ultimo_muestreo_txt = (
            f" | % Agua Lab: <b class='muestreo-agua-valor'>{ultimo_muestreo['% AGUA LAB']:,.2f}%</b>"
        )
    st.markdown(
        "<span class='small-note'>Última actualización de muestreos (% Agua Lab): "
        f"<b>{fecha_ultimo_muestreo_txt}</b>{agua_ultimo_muestreo_txt}</span>",
        unsafe_allow_html=True
    )

    st.markdown(
        f"<span class='small-note'>Pozo seleccionado: <b>{pozo_sel}</b> | "
        f"Producción: <b>{yacs_prod_txt}</b> | "
        f"Inyección: <b>{yacs_iny_txt}</b> | Sistema de bombeo: <b>{escape(sistema_qps)}</b></span>",
        unsafe_allow_html=True
    )

    k1, k2, k3, k4, k5, k6, k7, k8, k9, k10, k11 = st.columns(11)

    with k1:
        _estilo_prod.kpi_card('Inicio producción', first_row[COL_FECHA].strftime('%d/%m/%Y'), '', '#1F77B4')

    qo_validos = dfp[dfp[COL_QO] > 0]

    if not qo_validos.empty:
        ultimo_qo = qo_validos[COL_QO].iloc[-1]
        fecha_ultimo_qo = qo_validos[COL_FECHA].iloc[-1]
    else:
        ultimo_qo = 0
        fecha_ultimo_qo = None

    with k2:

        fecha_txt = (
            fecha_ultimo_qo.strftime("%d/%m/%Y")
            if fecha_ultimo_qo is not None
            else "-"
        )

        _estilo_prod.kpi_card('Última producción', fecha_txt, '', '#1F77B4')

    with k3:
        _estilo_prod.kpi_card('Gasto inicial', f'{first_row[COL_QO]:,.1f}', 'bpd', '#1F77B4')

    # Último Qo mayor que cero
    qo_validos = dfp[dfp[COL_QO] > 0]
    qw_validos = dfp[dfp[COL_QW] > 0]
    qg_validos = dfp[dfp[COL_QG] > 0]
    aguaporc_validos = dfp[dfp[COL_WC] > 0]
    rga_validos = dfp[dfp[COL_RGA] > 0]

    ultimo_qo = (
        qo_validos[COL_QO].iloc[-1]
        if not qo_validos.empty
        else 0
    )

    ultimo_qw = (
        qw_validos[COL_QW].iloc[-1]
        if not qw_validos.empty
        else 0
    )

    ultimo_qg = (
        qg_validos[COL_QG].iloc[-1]
        if not qg_validos.empty
        else 0
    )

    ultimo_wcp = (
        aguaporc_validos[COL_WC].iloc[-1]
        if not aguaporc_validos.empty
        else 0
    )

    ultimo_rga = (
        rga_validos[COL_RGA].iloc[-1]
        if not rga_validos.empty
        else 0
    )

    with k4:
        _estilo_prod.kpi_card('Último Gasto Aceite', f'{ultimo_qo:,.2f}', 'bpd', '#1F77B4')

    with k5:
        _estilo_prod.kpi_card('Último Gasto Agua', f'{ultimo_qw:,.2f}', 'bpd', '#1F77B4')

    with k6:
        _estilo_prod.kpi_card('% Agua', f'{ultimo_wcp:,.2f}', '%', '#1F77B4')

    with k7:
        _estilo_prod.kpi_card('Último Gasto Gas', f'{ultimo_qg:,.2f}', 'mpcd', '#1F77B4')

    with k8:
        _estilo_prod.kpi_card('RGA', f'{ultimo_rga:,.2f}', 'mpcd', '#1F77B4')

    with k9:
        _estilo_prod.kpi_card('Acumulada Aceite', f'{dfp[COL_NP].iloc[-1]:,.2f}', 'mbl', '#1F77B4')

    with k10:
        _estilo_prod.kpi_card('Acumulada Agua', f'{dfp[COL_WP].iloc[-1]:,.2f}', 'mbl', '#1F77B4')

    with k11:
        _estilo_prod.kpi_card('Acumulada Gas', f'{dfp[COL_GP].iloc[-1]:,.2f}', 'mmpc', '#1F77B4')

# =========================================================
# Comparativa FUNCIÓN PARA GRÁFICAS COMPARATIVAS
# =========================================================
def agregar_mediciones_comparativa(fig, mediciones, variable, variable_etiqueta,
                                    colores_por_pozo, inicios, normalizar_tiempo, semilog=False):
    if mediciones.empty:
        return fig
    datos = mediciones.dropna(subset=[variable])
    if semilog:
        datos = datos.loc[datos[variable].gt(0)]

    for pozo, grupo in datos.groupby("TERMINACION", sort=False):
        fechas = grupo["FECHA"]
        x = fechas
        if normalizar_tiempo:
            inicio = inicios.loc[pozo]
            x = (
                (fechas.dt.year - inicio.year) * 12 + fechas.dt.month - inicio.month
                + (fechas.dt.day - 1) / fechas.dt.days_in_month
                - (inicio.day - 1) / inicio.days_in_month
            )
        fig.add_scatter(
            x=x, y=grupo[variable], mode="markers", name=f"{pozo} · Medición",
            marker=dict(symbol="square", size=6, color=colores_por_pozo[pozo],
                        line=dict(color="white", width=.6)),
            hovertemplate=f"{variable_etiqueta}: %{{y:,.2f}}<extra></extra>",
        )
    return fig


def comparative_plot(
    data, y_col, title, y_title, pozos_sel_comp,
    colores_por_pozo, semilog=False, normalizar_tiempo=False, rango_fechas=None
):

    fig = go.Figure()
    df_promedio = pd.DataFrame()

    x_label = "Tiempo normalizado" if normalizar_tiempo else "Fecha"

    for pozo in pozos_sel_comp:
        dfi = data[data[COL_POZO].astype(str) == str(pozo)].copy()
        dfi = dfi.sort_values(COL_FECHA).reset_index(drop=True)

        dfi_plot = dfi.copy()
        dfi_plot[y_col] = dfi_plot[y_col].replace(0, np.nan)

        if dfi.empty:
            continue

        dfi[COL_TIEMPO_NORM] = range(len(dfi))

        tmp = dfi[[COL_TIEMPO_NORM, y_col]].copy()
        tmp.columns = [COL_TIEMPO_NORM, pozo]

        if df_promedio.empty:
            df_promedio = tmp
        else:
            df_promedio = df_promedio.merge(
                tmp,
                on=COL_TIEMPO_NORM,
                how="outer"
            )

        if normalizar_tiempo:
            x_values = dfi[COL_TIEMPO_NORM]
            hover_x = "Mes normalizado: %{x}"
        else:
            x_values = dfi[COL_FECHA]
            hover_x = "Fecha: %{x|%d/%m/%Y}"

        y_values = dfi_plot[y_col].copy()

        if semilog:
            y_values = y_values.replace(0, np.nan)

        fig.add_trace(
            go.Scatter(
                x=x_values,
                y=y_values,
                mode="lines",
                name=str(pozo),
                line=dict(width=2.8, color=colores_por_pozo[str(pozo).strip()]),
                marker=dict(
                    size=1,
                    line=dict(color="white", width=0.8)
                ),
                hovertemplate=
                    "<b>Pozo: %{fullData.name}</b><br>" +
                    hover_x + "<br>" +
                    f"{y_title}: " + "%{y:,.2f}<extra></extra>"
            )
        )

    # PROMEDIO SOLO CUANDO ESTÁ NORMALIZADO
    if normalizar_tiempo and not df_promedio.empty:

        cols_prom = [
            c for c in df_promedio.columns
            if c != COL_TIEMPO_NORM
        ]

        if semilog:
            df_promedio[cols_prom] = df_promedio[cols_prom].replace(0, np.nan)

        df_promedio["PROMEDIO"] = df_promedio[cols_prom].mean(axis=1, skipna=True)

        fig.add_trace(
            go.Scatter(
                x=df_promedio[COL_TIEMPO_NORM],
                y=df_promedio["PROMEDIO"],
                mode="lines",
                name="PROMEDIO",
                line=dict(
                    width=5,
                    color="black",
                    dash="dash"
                )
            )
        )

    fig.update_layout(
        title=dict(
            text=f"<b>{title}</b>",
            x=0.02,
            xanchor="left",
            font=dict(size=20, family="Arial Black", color="#111827")
        ),
        template="plotly_white",
        hovermode="x unified",
        height=450,
        plot_bgcolor="#F8F8FF",
        paper_bgcolor="white",
        font=dict(family="Arial", size=13, color="#111827"),
        margin=dict(l=70, r=40, t=90, b=70),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
            font=dict(
                size=14,
                family="Arial",
                color="#111827"
            ),
            bgcolor="rgba(255,255,255,0.8)",
            bordercolor="#D1D5DB",
            borderwidth=1
        )
    )

    fig.update_xaxes(
        title_text=f"<b>{x_label}</b>",
        tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
        showgrid=True,
        gridcolor="#E5E7EB",
        gridwidth=0.7,
        zeroline=False,
        showline=True,
        linewidth=1.2,
        linecolor="#111827",
        mirror=True,
        ticks="outside",
        tickfont=dict(size=18, color="#111827"),
        title=dict(
        text=f"<b>{x_label}</b>",
        font=dict(
            size=18,
            color="#374151"
        )
    ),
        rangeslider=dict(visible=False)
    )

    if not normalizar_tiempo and rango_fechas is not None:
        fig.update_xaxes(range=list(rango_fechas))

    fig.update_yaxes(
        title_text=f"<b>{y_title}</b>",
        type="log" if semilog else "linear",
        tickvals=[0.1, 1, 10, 100, 1000, 10000, 100000] if semilog else None,
        ticktext=["0.1", "1", "10", "100", "1,000", "10,000", "100,000"] if semilog else None,
        showgrid=True,
        gridcolor="#E5E7EB",
        gridwidth=0.7,
        zeroline=False,
        separatethousands=True,
        showline=True,
        linewidth=1.2,
        linecolor="#111827",
        mirror=True,
        ticks="outside",
        tickfont=dict(size=18, color="#111827"),
        title=dict(
            text=f"<b>{y_title}</b>",
            font=dict(
                size=18,
                color="#374151"
            )
        ),
    )

    return fig

# =========================================================
# VISTA POZO INDIVIDUAL
# =========================================================
if vista == "Producción por pozo":

    fig1 = make_subplots(specs=[[{"secondary_y": True}]])
    dfp["QB"] = dfp[COL_QO] + dfp[COL_QW]

    def marcar_inicios_yacimiento(fig):
        if eventos_yac_historia.empty:
            return

        colores_yac = [
            "#7E57C2",
            "#F39C12",
            "#16A085",
            "#C0392B",
            "#2E86C1",
            "#6D4C41"
        ]
        yacs_eventos = list(eventos_yac_historia[COL_YAC].astype(str).drop_duplicates())
        color_por_yac = {
            yac: colores_yac[i % len(colores_yac)]
            for i, yac in enumerate(yacs_eventos)
        }
        eventos_ordenados = eventos_yac_historia.copy()
        eventos_ordenados["FECHA_ETIQUETA"] = pd.to_datetime(
            eventos_ordenados["FECHA_INICIO"]
        ).dt.normalize()
        eventos_ordenados = eventos_ordenados.sort_values(
            ["FECHA_ETIQUETA", "TIPO_EVENTO", COL_YAC]
        )
        niveles_por_fecha = {}

        for i, (_, evento) in enumerate(eventos_ordenados.iterrows()):
            yac_txt = str(evento[COL_YAC])
            tipo_evento = str(evento.get("TIPO_EVENTO", "Producción"))
            fecha_inicio = evento["FECHA_INICIO"]
            fecha_etiqueta = evento["FECHA_ETIQUETA"]
            color = color_por_yac.get(yac_txt, colores_yac[i % len(colores_yac)])
            es_inyeccion = tipo_evento == "Inyección"
            texto_evento = "Iny" if es_inyeccion else "Prod"
            nivel_fecha = niveles_por_fecha.get(fecha_etiqueta, 0)
            niveles_por_fecha[fecha_etiqueta] = nivel_fecha + 1
            y_etiqueta = -0.11 - (nivel_fecha * 0.09)

            fig.add_vline(
                x=fecha_inicio,
                line_width=2,
                line_dash="dot" if es_inyeccion else "dash",
                line_color=color
            )
            fig.add_annotation(
                x=fecha_inicio,
                y=y_etiqueta,
                xref="x",
                yref="paper",
                text=f"{texto_evento} {yac_txt}",
                showarrow=False,
                font=dict(size=12, color=color, family="Arial Black"),
                bgcolor="rgba(255,255,255,0.85)",
                bordercolor=color,
                borderwidth=1,
                yanchor="top"
            )

    def marcar_eventos_seguimiento(fig):
        if df_seguimiento_pozo.empty:
            return

        eventos = df_seguimiento_pozo.copy()
        eventos["FECHA_EVENTO"] = pd.to_datetime(eventos["FECHA"]).dt.normalize()
        eventos = eventos.sort_values(["FECHA_EVENTO", "ACTIVIDAD"]).reset_index(drop=True)

        colores_evento = [
            "#111827",
            "#7C3AED",
            "#F97316",
            "#0891B2",
            "#BE123C",
            "#4B5563",
        ]
        niveles_por_fecha = {}

        for i, (_, evento) in enumerate(eventos.iterrows()):
            fecha_evento = evento["FECHA_EVENTO"]
            actividad = str(evento["ACTIVIDAD"]).strip()
            terminacion_evento = str(evento.get("TERMINACION", "")).strip()
            pozo_evento = str(evento.get("POZO", "")).strip()
            yac_evento = str(evento.get("YACIMIENTO", "")).strip()
            color = colores_evento[i % len(colores_evento)]
            nivel_fecha = niveles_por_fecha.get(fecha_evento, 0)
            niveles_por_fecha[fecha_evento] = nivel_fecha + 1
            y_etiqueta = 0.96 - (nivel_fecha * 0.075)
            y_etiqueta = max(y_etiqueta, 0.70)

            fig.add_vline(
                x=fecha_evento,
                line_width=1.25,
                line_dash="dot",
                line_color=color,
                opacity=0.38,
            )
            continue
            fig.add_annotation(
                x=fecha_evento,
                y=y_etiqueta,
                xref="x",
                yref="paper",
                text=f"📌 {actividad}",
                showarrow=True,
                arrowhead=2,
                arrowsize=0.7,
                arrowwidth=1,
                arrowcolor=color,
                ax=0,
                ay=-22,
                font=dict(size=11, color="#FFFFFF", family="Arial"),
                bgcolor=color,
                bordercolor="#FFFFFF",
                borderwidth=1,
                borderpad=4,
                align="center",
                hovertext=(
                    f"Actividad: {actividad}<br>"
                    f"Fecha: {fecha_evento:%d/%m/%Y}<br>"
                    f"Terminación: {terminacion_evento}<br>"
                    f"Pozo: {pozo_evento}<br>"
                    f"Yacimiento: {yac_evento}"
                ),
            )

        fig.add_trace(
            go.Scatter(
                x=eventos["FECHA_EVENTO"],
                y=[0] * len(eventos),
                mode="markers",
                name="Seguimiento",
                marker=dict(
                    symbol="diamond",
                    size=9,
                    color="#111827",
                    line=dict(color="#FFFFFF", width=1.2),
                ),
                customdata=eventos[["ACTIVIDAD", "TERMINACION", "POZO", "YACIMIENTO"]],
                hovertemplate=
                    "<b>Actividad:</b> %{customdata[0]}<br>" +
                    "<b>Fecha:</b> %{x|%d/%m/%Y}<br>" +
                    "<b>Terminación:</b> %{customdata[1]}<br>" +
                    "<b>Pozo:</b> %{customdata[2]}<br>" +
                    "<b>Yacimiento:</b> %{customdata[3]}<br>" +
                    "<extra></extra>",
                showlegend=True,
            ),
            secondary_y=False
        )

    fig1.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_QO],
            mode="lines+markers",
            name="Qo (bpd)",
            line=dict(width=2, color="#27AE60"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(39,174,96,0.25)",
            connectgaps=False
        ),
        secondary_y=False
    )

    fig1.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_WC],
            mode="lines+markers",
            name="% Agua",
            line=dict(width=2, color="#0000FF"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=False
    )

    fig1.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_NP],
            mode="lines+markers",
            name="Np (mbl)",
            line=dict(width=2, color="#008000"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=True
    )

    fig1.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_QG],
            mode="lines+markers",
            name="Qg (mpcd)",
            line=dict(width=2, color="#FF0000"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=True
    )

    fig1.add_trace(go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp["QB"],

            name="Qb (bpd)",

            mode="lines",

            line=dict(
                color="#000000",
                width=2,
                dash="dot"
            ),

            connectgaps=False
    ))

    fig1.update_layout(
        title="Gasto de aceite, % Agua, Acumulada de aceite y Gasto de gas",
        template="plotly_white",
        hovermode="x unified",
        #height=520,
        height=500,
        legend=dict(orientation="h", y=1.02, font=dict(
        size=14,
        color="black",
        family="Arial Black"
        )),
        margin=dict(l=35, r=35, t=60, b=150)
    )

    fig1.update_xaxes(title_text="<b>Fecha</b>", title_font=dict(size=22), 
        tickformat="%d/%m/%Y", tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        range=rango_fechas_graficos_pozo,
        linecolor='black')

    fig1.update_yaxes(title_text="<b>Qo (bpd) / Qb (bpd) / % Agua</b>",title_font=dict(size=22),
        secondary_y=False, tickfont=dict(
        size=16,
        color="black",      
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        zerolinecolor="black",
        linecolor='black')

    fig1.update_yaxes(title_text="Np (mbl) / Qg (mpcd)", title_font=dict(size=22),
        secondary_y=True,tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        zerolinecolor="black",
        linecolor='black')

    if not mediciones_qps.empty:
        _qps.agregar_marcador(fig1, mediciones_qps, "QO")
        _qps.agregar_marcador(fig1, mediciones_qps, "GAS", secondary_y=True)

    marcar_inicios_yacimiento(fig1)
    marcar_eventos_seguimiento(fig1)

    st.plotly_chart(_estilo_prod.aplicar_grafico(fig1), use_container_width=True, theme=None)

    fig2 = make_subplots(specs=[[{"secondary_y": True}]])
    df_iny_yac = preparar_inyeccion_por_yacimiento(df_pozo_raw)
    yacs_iny_graf = (
        sorted(df_iny_yac[COL_YAC].dropna().astype(str).unique())
        if COL_YAC in df_iny_yac.columns and not df_iny_yac.empty
        else []
    )
    colores_iny_yac = [
        "#00ACC1",
        "#8E44AD",
        "#F39C12",
        "#16A085",
        "#D35400",
        "#2E86C1"
    ]

    fig2.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_QW],
            mode="lines+markers",
            name="Qw (bpd)",
            line=dict(width=2, color="#3498DB"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(52,152,219,0.20)",
            connectgaps=False
        ),
        secondary_y=False
    )

    if not df_muestreos_pozo.empty:
        fig2.add_trace(
            go.Scatter(
                x=df_muestreos_pozo["FECHA MUESTREO"],
                y=df_muestreos_pozo["% AGUA LAB"],
                mode="markers",
                name="% Agua Lab",
                marker=dict(
                    size=6,
                    color="#0000FF",
                    symbol="circle",
                    line=dict(color="black", width=1)
                ),
                customdata=df_muestreos_pozo[["TERMINACION", "POZO"]],
                hovertemplate=
                    "<b>% Agua Lab:</b> %{y:,.2f}%<br>" +
                    "<b>Fecha:</b> %{x|%d/%m/%Y}<br>" +
                    "<b>Terminacion:</b> %{customdata[0]}<br>" +
                    "<b>Pozo:</b> %{customdata[1]}<br>" +
                    "<extra></extra>"
            ),
            secondary_y=False
        )

    fig2.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_WP],
            mode="lines+markers",
            name="Wp (mbl)",
            line=dict(width=2, color="#154360"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=True
    )

    fig2.update_layout(
        title="Producción Agua / Muestreos % Agua / Acumulada de Agua",
        template="plotly_white",
        hovermode="x unified",
        height=520,
        legend=dict(orientation="h", y=1.02,  font=dict(
        size=14,
        color="black",
        family="Arial Black"
        )),
        margin=dict(l=35, r=35, t=60, b=150)
    )

    fig2.update_xaxes(title_text="Fecha", tickformat="%d/%m/%Y", title_font=dict(size=22), tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        range=rango_fechas_graficos_pozo,
        linecolor='black')

    fig2.update_yaxes(title_text="Qw (bpd) / % Agua", title_font=dict(size=22),
        secondary_y=False, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        zerolinecolor="black",
        linewidth=1,   
        range=[0, None],    
        linecolor='black')

    fig2.update_yaxes(title_text="Wp (mbl)", title_font=dict(size=22),
        secondary_y=True, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        range=[0, None],
        zerolinecolor="black",
        linecolor='black')

    if not mediciones_qps.empty:
        _qps.agregar_marcador(fig2, mediciones_qps, "AGUA")

    marcar_inicios_yacimiento(fig2)

    st.plotly_chart(_estilo_prod.aplicar_grafico(fig2), use_container_width=True, theme=None)

    fig_iny = make_subplots(specs=[[{"secondary_y": True}]])

    fig_iny.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_QIN],
            mode="lines+markers",
            name="Qiny total (bpd)",
            line=dict(width=3, color="cyan"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(0,172,193,0.18)",
            connectgaps=False
        ),
        secondary_y=False
    )

    for i, yac in enumerate(yacs_iny_graf):
        dfi_yac = df_iny_yac[df_iny_yac[COL_YAC].astype(str) == yac].copy()
        color_yac = colores_iny_yac[i % len(colores_iny_yac)]

        fig_iny.add_trace(
            go.Scatter(
                x=dfi_yac[COL_FECHA],
                y=dfi_yac[COL_QIN],
                mode="lines+markers",
                name=f"Qiny {yac} (bpd)",
                line=dict(width=2, color=color_yac, dash="dash"),
                marker=dict(size=4),
                connectgaps=False,
                hovertemplate=
                    "<b>Fecha:</b> %{x|%d/%m/%Y}<br>" +
                    f"<b>Yacimiento:</b> {yac}<br>" +
                    "<b>Qiny:</b> %{y:,.1f} bpd<br>" +
                    "<extra></extra>"
            ),
            secondary_y=False
        )

    fig_iny.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_WINJ],
            mode="lines+markers",
            name="Winj total (mbl)",
            line=dict(width=3, color="#00ACC1"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=True
    )

    for i, yac in enumerate(yacs_iny_graf):
        dfi_yac = df_iny_yac[df_iny_yac[COL_YAC].astype(str) == yac].copy()
        color_yac = colores_iny_yac[i % len(colores_iny_yac)]

        fig_iny.add_trace(
            go.Scatter(
                x=dfi_yac[COL_FECHA],
                y=dfi_yac[COL_WINJ],
                mode="lines+markers",
                name=f"Winj {yac} (mbl)",
                line=dict(width=2, color=color_yac, dash="dot"),
                marker=dict(size=4),
                connectgaps=False,
                hovertemplate=
                    "<b>Fecha:</b> %{x|%d/%m/%Y}<br>" +
                    f"<b>Yacimiento:</b> {yac}<br>" +
                    "<b>Winj:</b> %{y:,.1f} mbl<br>" +
                    "<extra></extra>"
            ),
            secondary_y=True
        )

    fig_iny.update_layout(
        title="Agua inyectada y acumulada de inyección",
        template="plotly_white",
        hovermode="x unified",
        height=520,
        legend=dict(orientation="h", y=1.02,  font=dict(
        size=14,
        color="black",
        family="Arial Black"
        )),
        margin=dict(l=35, r=35, t=60, b=150)
    )

    fig_iny.update_xaxes(title_text="Fecha", tickformat="%d/%m/%Y", title_font=dict(size=22), tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        range=rango_fechas_graficos_pozo,
        linecolor='black')

    fig_iny.update_yaxes(title_text="Qiny (bpd)", title_font=dict(size=22),
        secondary_y=False, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        showgrid=False,
        zeroline=True,
        zerolinewidth=1,
        zerolinecolor="black",
        linewidth=1,
        range=[0, None],
        linecolor='black')

    fig_iny.update_yaxes(title_text="Winj (mbl)", title_font=dict(size=22),
        secondary_y=True, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        showgrid=False,
        zeroline=True,
        zerolinewidth=1,
        range=[0, None],
        zerolinecolor="black",
        linecolor='black')

    marcar_inicios_yacimiento(fig_iny)

    st.plotly_chart(_estilo_prod.aplicar_grafico(fig_iny), use_container_width=True, theme=None)

    fig3 = make_subplots(specs=[[{"secondary_y": True}]])

    
    fig3.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_RGA],
            mode="lines+markers",
            name="RGA (pc/bl)",
            line=dict(width=2, color="#FF0000"),
            marker=dict(size=3),
            fill="tozeroy",
            fillcolor="rgba(231,76,60,0.20)",
            connectgaps=False
        ),
        secondary_y=False
    )

    fig3.add_trace(
        go.Scatter(
            x=dfp[COL_FECHA],
            y=dfp[COL_GP],
            mode="lines+markers",
            name="Gp (mmpc)",
            line=dict(width=2, color="#641E16"),
            marker=dict(size=3),
            connectgaps=False
        ),
        secondary_y=True
    )

    fig3.update_layout(
        title="RGA y acumulada de gas",
        template="plotly_white",
        hovermode="x unified",
        height=520,
        legend=dict(orientation="h", y=1.02,  font=dict(
        size=14,
        color="black",
        family="Arial Black"
        )),
        margin=dict(l=35, r=35, t=60, b=150)
    )

    fig3.update_xaxes(title_text="Fecha", tickformat="%d/%m/%Y", title_font=dict(size=22), tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        range=rango_fechas_graficos_pozo,
        linecolor='black')

    fig3.update_yaxes(title_text="RGA (pc/bl)", title_font=dict(size=22),
        secondary_y=False, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        range=[0, None],
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        zerolinecolor="black",
        linecolor='black')

    fig3.update_yaxes(title_text="Gp (mmpc)", title_font=dict(size=22),
        secondary_y=True, tickfont=dict(
        size=16,
        color="black",
        family="Arial Black"
        ),showline=True,
        linewidth=1,
        showgrid=False,      # quita líneas horizontales
        zeroline=True,       # deja línea en cero
        zerolinewidth=1,
        zerolinecolor="black",
        linecolor='black')

    if not mediciones_qps.empty:
        _qps.agregar_marcador(fig3, mediciones_qps, "RGA")

    marcar_inicios_yacimiento(fig3)

    st.plotly_chart(_estilo_prod.aplicar_grafico(fig3), use_container_width=True, theme=None)

    if mostrar_mapa_produccion:
        import produccion_mapa as _mapa_prod
        revision_mapa_prod = Path(_mapa_prod.__file__).stat().st_mtime_ns
        if getattr(_mapa_prod, "_REVISION_ARCHIVO_CARGADO", None) != revision_mapa_prod:
            importlib.invalidate_caches()
            _mapa_prod = importlib.reload(_mapa_prod)
            _mapa_prod._REVISION_ARCHIVO_CARGADO = revision_mapa_prod
        if getattr(_mapa_prod, "VERSION_VISTA", 0) != 3:
            st.error("Actualiza produccion_mapa.py junto con app.py para mostrar el campo ensanchado.")
            st.stop()
        base_mapa_pozo = _mapa_prod.preparar_mapa_pozo(
            df_coord, df, df_pozo_raw, yacimiento_mapa_produccion, M3_A_BBL)
        contorno_pozo, asignacion_pozo = load_contorno_asignacion()
        figura_mapa_pozo = _mapa_prod.crear_mapa_pozo(
            base_mapa_pozo, contorno_pozo, asignacion_pozo,
            yacimiento_mapa_produccion, pozo_sel)
        if figura_mapa_pozo is None:
            st.info(f"No hay coordenadas disponibles para {pozo_sel} "
                    f"en {yacimiento_mapa_produccion}.")
        else:
            st.plotly_chart(_estilo_prod.aplicar_grafico(figura_mapa_pozo, mapa=True), use_container_width=True, key=f'prod_mapa_pozo_panoramica_v3_{revision_mapa_prod}', config={'scrollZoom': True, 'displayModeBar': True, 'doubleClick': 'reset+autosize', 'displaylogo': False}, theme=None)
            st.caption("Naranja: pozo seleccionado. Burbujas: Np acumulada. "
                       "Vista completa del campo y del yacimiento seleccionado. "
                       "Proporciones originales: misma escala horizontal y vertical.")


    # =====================================================
# TABLA PRODUCCIÓN DEL POZO
# =====================================================

    st.markdown(
        """
        <div class="prod-table-heading" style="
            background-color:#F8F9F9;
            padding:10px;
            border-radius:8px;
            border:1px solid #D5D8DC;
            margin-top:10px;
        ">
        <h4 style='color:#1F618D;'>
        Tabla histórica de producción
        </h4>
        </div>
        """,
        unsafe_allow_html=True
    )

    cols_tabla = [
        COL_FECHA,
        COL_DIAS,
        COL_QO,
        COL_QW,
        COL_QIN,
        COL_QG,
        COL_WC,
        COL_RGA,
        COL_NP,
        COL_WP,
        COL_WINJ,
        COL_GP
    ]

    # Solo columnas que existan
    cols_tabla = [
        c for c in cols_tabla
        if c in dfp.columns
    ]

    tabla_pozo = (
        dfp[cols_tabla]
        .sort_values(COL_FECHA, ascending=False)
        .copy()
    )

    # Formato numérico
    tabla_pozo = tabla_pozo.style.format({
        COL_QO: "{:,.1f}",
        COL_QW: "{:,.1f}",
        COL_QIN: "{:,.1f}",
        COL_QG: "{:,.1f}",
        COL_WC: "{:,.1f}",
        COL_RGA: "{:,.0f}",
        COL_NP: "{:,.1f}",
        COL_WP: "{:,.1f}",
        COL_WINJ: "{:,.1f}",
        COL_GP: "{:,.1f}",
    })

    with st.container(key="prod_tabla_historica_contenedor"):
        st.dataframe(_estilo_prod.estilizar_tabla(tabla_pozo), use_container_width=True, height=350, key="prod_tabla_historica")
    
# VISTA COMPARATIVO
# =========================================================
elif vista == "Comparativa por pozo":

    st.markdown(
        "<div class='section-title'>Comparativo de producción por pozos seleccionados</div>",
        unsafe_allow_html=True
    )

    pozos_comp = sorted(df_base_filtro[COL_POZO].dropna().astype(str).str.strip().unique())

    pozos_sel_comp = st.multiselect(
    "Selecciona pozos para comparar",
    pozos_comp,
    default=pozos_comp[:1], key="comparativa_pozos", bind="query-params",
    )

    modo_comparacion = st.radio(
        "Modo de comparación",
        ["Fecha real", "Normalizado a tiempo 0"],
        horizontal=True, key="comparativa_modo", bind="query-params",
    )

    normalizar_tiempo = (
        modo_comparacion == "Normalizado a tiempo 0"
    )

    modo_escala = st.radio(
    "Escala de gráficos",
    ["Lineal", "Semilog"],
    horizontal=True, key="comparativa_escala", bind="query-params",
    )

    usar_semilog = modo_escala == "Semilog"

    mostrar_salinidad_comp = st.checkbox(
        "Mostrar salinidad",
        value=False,
        key="comparativa_mostrar_salinidad", bind="query-params"
    )

    if pozos_sel_comp:

        df_comp_raw = df[
            df[COL_POZO].astype(str).str.strip().isin(pozos_sel_comp)
        ].copy()

        lista_pozos_completos = []

        for pozo in pozos_sel_comp:
            df_pozo_tmp = df_comp_raw[
                df_comp_raw[COL_POZO].astype(str).str.strip() == str(pozo).strip()
            ].copy()
           

            if not df_pozo_tmp.empty:
                df_pozo_tmp = completar_fechas_pozo(df_pozo_tmp)
                lista_pozos_completos.append(df_pozo_tmp)

        if lista_pozos_completos:

            df_comp_raw = pd.concat(lista_pozos_completos, ignore_index=True)

            df_comp = calcular_columnas_produccion(df_comp_raw)

            # Rango de fechas propio de los pozos seleccionados
            f_ini_comp = df_comp[COL_FECHA_FILTRO].min()
            f_fin_comp = df_comp[COL_FECHA_FILTRO].max()

            df_comp = df_comp[
                (df_comp[COL_FECHA_FILTRO] >= f_ini_comp) &
                (df_comp[COL_FECHA_FILTRO] <= f_fin_comp)
            ].copy()

            df_comp = df_comp.sort_values([COL_POZO, COL_FECHA]).reset_index(drop=True)
            colores_comp = px.colors.qualitative.Plotly
            color_por_pozo_comp = {
                str(pozo).strip(): colores_comp[i % len(colores_comp)]
                for i, pozo in enumerate(pozos_sel_comp)
            }

            try:
                mediciones_comp = _qps.cargar_mediciones(ruta_db, revision_db_produccion, df_prod_pozo_fisico)
                mediciones_comp = mediciones_comp.loc[
                    mediciones_comp["TERMINACION"].isin(pozos_sel_comp)
                    & mediciones_comp[["QO", "RGA", "AGUA"]].notna().any(axis=1)
                ]
            except (OSError, ValueError) as exc:
                st.warning(f"No se pudieron cargar las mediciones QPS: {exc}")
                mediciones_comp = pd.DataFrame()
            inicios_mediciones_comp = df_comp.groupby(COL_POZO)[COL_FECHA].min()

            muestreos_agua_comp = load_muestreos_agua()
            claves_sel_agua_comp = set(
                normalizar_clave_texto(pd.Series(pozos_sel_comp)).tolist()
            )
            muestreos_agua_comp = muestreos_agua_comp[
                normalizar_clave_texto(muestreos_agua_comp["TERMINACION"]).isin(
                    claves_sel_agua_comp
                )
            ].copy()

            # Rango temporal común para todas las gráficas de la comparativa.
            # Incluye producción, presión, salinidad y densidad API para no
            # ocultar mediciones posteriores al último mes de producción.
            fechas_rango_comp = [pd.to_datetime(df_comp[COL_FECHA], errors="coerce")]
            if not mediciones_comp.empty:
                fechas_rango_comp.append(mediciones_comp["FECHA"])
            if not muestreos_agua_comp.empty:
                fechas_rango_comp.append(muestreos_agua_comp["FECHA MUESTREO"])

            pres_comp_rango = load_presiones()
            if not pres_comp_rango.empty and {"TERMINACION", "FECHA"}.issubset(pres_comp_rango.columns):
                pres_comp_rango = pres_comp_rango[
                    pres_comp_rango["TERMINACION"].astype(str).str.strip().isin(pozos_sel_comp)
                ].copy()
                fechas_rango_comp.append(pd.to_datetime(pres_comp_rango["FECHA"], errors="coerce"))

            salinidad_comp_rango = load_salinidad() if mostrar_salinidad_comp else pd.DataFrame()
            if not salinidad_comp_rango.empty:
                claves_sal_term_rango = normalizar_clave_texto(salinidad_comp_rango["TERMINACION"])
                claves_sal_pozo_rango = normalizar_clave_texto(salinidad_comp_rango["POZO"])
                claves_sel_rango = set(normalizar_clave_texto(pd.Series(pozos_sel_comp)).tolist())
                salinidad_comp_rango = salinidad_comp_rango[
                    claves_sal_term_rango.isin(claves_sel_rango)
                    | claves_sal_pozo_rango.isin(claves_sel_rango)
                ].copy()
                fechas_rango_comp.append(
                    pd.to_datetime(salinidad_comp_rango["FECHA MUESTREO"], errors="coerce")
                )

            fechas_rango_validas = pd.concat(fechas_rango_comp, ignore_index=True).dropna()
            fecha_min = fechas_rango_validas.min()
            fecha_max = fechas_rango_validas.max()
            margen_fecha_comp = pd.Timedelta(days=15)
            rango_fechas_comp = (
                fecha_min - margen_fecha_comp,
                fecha_max + margen_fecha_comp
            )

            for variable, columna, titulo, etiqueta in [
                ("QO", COL_QO, "Producción de aceite por pozo", "Qo (bpd)"),
                ("RGA", COL_RGA, "RGA por pozo", "RGA (pc/bl)"),
            ]:
                figura = comparative_plot(
                    df_comp, columna, titulo, etiqueta, pozos_sel_comp, color_por_pozo_comp,
                    semilog=usar_semilog, normalizar_tiempo=normalizar_tiempo,
                    rango_fechas=rango_fechas_comp,
                )
                agregar_mediciones_comparativa(
                    figura, mediciones_comp, variable, etiqueta, color_por_pozo_comp,
                    inicios_mediciones_comp, normalizar_tiempo, semilog=usar_semilog,
                )
                st.plotly_chart(figura, use_container_width=True)

            # =========================
            # 3. COMPARATIVO %Agua
            # =========================
            fig_agua = make_subplots(specs=[[{"secondary_y": False}]])

            for pozo in pozos_sel_comp:

                dfi = df_comp[
                    df_comp[COL_POZO].astype(str).str.strip() == str(pozo).strip()
                ].copy()

                dfi = dfi.sort_values(COL_FECHA).reset_index(drop=True)

                if dfi.empty:
                    continue

                dfi[COL_TIEMPO_NORM] = range(len(dfi))

                if normalizar_tiempo:
                    x_values = dfi[COL_TIEMPO_NORM]
                    hover_x = "Mes normalizado: %{x}"
                    x_title = "Tiempo normalizado, meses"
                else:
                    x_values = dfi[COL_FECHA]
                    hover_x = "Fecha: %{x|%d/%m/%Y}"
                    x_title = "Fecha"

                fig_agua.add_trace(
                    go.Scatter(
                        x=x_values,
                        y=dfi[COL_WC].replace(0, np.nan),
                        mode="lines+markers",
                        name=f"{pozo}",
                        line=dict(width=3, color=color_por_pozo_comp[str(pozo).strip()]),
                        marker=dict(size=4, color=color_por_pozo_comp[str(pozo).strip()]),
                        connectgaps=False,
                        hovertemplate=
                            f"<b>Pozo: {pozo}</b><br>" +
                            hover_x + "<br>" +
                            "% Agua: %{y:,.1f}%<extra></extra>"
                    ),
                    secondary_y=False
                )

            for pozo in pozos_sel_comp:
                clave_pozo_agua = normalizar_clave_texto(pd.Series([pozo])).iloc[0]
                muestras_pozo_comp = muestreos_agua_comp[
                    normalizar_clave_texto(muestreos_agua_comp["TERMINACION"])
                    == clave_pozo_agua
                ].sort_values("FECHA MUESTREO").copy()
                if muestras_pozo_comp.empty:
                    continue

                # Un punto por terminación y mes: media aritmética de muestras válidas.
                muestras_pozo_comp["FECHA MUESTREO"] = pd.to_datetime(
                    muestras_pozo_comp["FECHA MUESTREO"], errors="coerce")
                muestras_pozo_comp["% AGUA LAB"] = pd.to_numeric(
                    muestras_pozo_comp["% AGUA LAB"], errors="coerce")
                muestras_pozo_comp = muestras_pozo_comp.loc[
                    muestras_pozo_comp["FECHA MUESTREO"].notna() &
                    muestras_pozo_comp["% AGUA LAB"].between(0, 100)
                ].copy()
                muestras_pozo_comp["MES"] = muestras_pozo_comp["FECHA MUESTREO"].dt.to_period("M").dt.to_timestamp()
                muestras_pozo_comp = muestras_pozo_comp.groupby("MES", as_index=False).agg(
                    **{"% AGUA LAB": ("% AGUA LAB", "mean"),
                       "N_MUESTRAS": ("% AGUA LAB", "count"),
                       "TERMINACION": ("TERMINACION", "first"), "POZO": ("POZO", "first")}
                ).rename(columns={"MES": "FECHA MUESTREO"})
                if muestras_pozo_comp.empty:
                    continue
                fechas_muestras_comp = muestras_pozo_comp["FECHA MUESTREO"]
                if normalizar_tiempo:
                    inicio_pozo_comp = df_comp.loc[
                        df_comp[COL_POZO].astype(str).str.strip() == str(pozo).strip(),
                        COL_FECHA
                    ].min()
                    if pd.isna(inicio_pozo_comp):
                        continue
                    x_muestras_comp = (
                        (fechas_muestras_comp.dt.year - inicio_pozo_comp.year) * 12
                        + fechas_muestras_comp.dt.month - inicio_pozo_comp.month
                        + (fechas_muestras_comp.dt.day - 1)
                        / fechas_muestras_comp.dt.days_in_month
                        - (inicio_pozo_comp.day - 1) / inicio_pozo_comp.days_in_month
                    )
                else:
                    x_muestras_comp = fechas_muestras_comp

                fig_agua.add_trace(
                    go.Scatter(
                        x=x_muestras_comp,
                        y=muestras_pozo_comp["% AGUA LAB"],
                        mode="markers",
                        name=f"{pozo} - % Agua Lab mensual",
                        marker=dict(
                            size=7,
                            color=color_por_pozo_comp[str(pozo).strip()],
                            symbol="circle",
                            line=dict(color="black", width=1)
                        ),
                        customdata=muestras_pozo_comp.assign(
                            FECHA_TEXTO=fechas_muestras_comp.dt.strftime("%m/%Y")
                        )[["TERMINACION", "POZO", "FECHA_TEXTO", "N_MUESTRAS"]],
                        hovertemplate=
                            "<b>% Agua Lab promedio mensual:</b> %{y:,.2f}%<br>"
                            "<b>Mes:</b> %{customdata[2]}<br>"
                            "<b>Muestras válidas:</b> %{customdata[3]}<br>"
                            "<b>Terminaci\u00f3n:</b> %{customdata[0]}<br>"
                            "<b>Pozo:</b> %{customdata[1]}<br>"
                            "<extra></extra>"
                    ),
                    secondary_y=False
                )

            fig_agua.update_layout(
                title=dict(
                    text=f"<b>Corte de agua por pozo</b>",
                    x=0.02,
                    xanchor="left",
                    font=dict(size=20, family="Arial Black", color="#111827")
                ),
                template="plotly_white",
                hovermode="x unified",
                height=450,
                plot_bgcolor="#F8F8FF",
                paper_bgcolor="white",
                font=dict(family="Arial", size=13, color="#111827"),
                margin=dict(l=70, r=40, t=90, b=70),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="center",
                    x=0.5,
                    font=dict(
                        size=14,
                        family="Arial",
                        color="#111827"
                    ),
                    bgcolor="rgba(255,255,255,0.8)",
                    bordercolor="#D1D5DB",
                    borderwidth=1
                )
            )

            fig_agua.update_xaxes(
                title_text=f"<b>{x_title}</b>",
                tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=18, color="#111827"),
                title=dict(
                text=f"<b>{x_title}</b>",
                font=dict(
                    size=18,
                    color="#374151"
                )
            ),
                rangeslider=dict(visible=False)
            )

            fig_agua.update_yaxes(
                title_text=f"<b>Corte de agua (%)</b>",
                
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                separatethousands=True,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=18, color="#111827"),
                title=dict(
                    text=f"<b>Corte de agua (%)</b>",
                    font=dict(
                        size=18,
                        color="#374151"
                    )
                ),
            )
            if not normalizar_tiempo:
                fig_agua.update_xaxes(range=list(rango_fechas_comp))
            
            agregar_mediciones_comparativa(
                fig_agua, mediciones_comp, "AGUA", "Corte de agua (%)", color_por_pozo_comp,
                inicios_mediciones_comp, normalizar_tiempo,
            )
            st.plotly_chart(fig_agua, use_container_width=True)

            # =========================
            # 4. COMPARATIVO AGUA DE INYECCIÓN
            # =========================
            fig_iny = go.Figure()

            for pozo in pozos_sel_comp:

                dfi = df_comp[
                    df_comp[COL_POZO].astype(str).str.strip() == str(pozo).strip()
                ].copy()

                dfi = dfi.sort_values(COL_FECHA).reset_index(drop=True)

                if dfi.empty:
                    continue

                dfi[COL_TIEMPO_NORM] = range(len(dfi))

                if normalizar_tiempo:
                    x_values = dfi[COL_TIEMPO_NORM]
                    hover_x = "Mes normalizado: %{x}"
                    x_title = "Tiempo normalizado, meses"
                else:
                    x_values = dfi[COL_FECHA]
                    hover_x = "Fecha: %{x|%d/%m/%Y}"
                    x_title = "Fecha"

                fig_iny.add_trace(
                    go.Scatter(
                        x=x_values,
                        y=dfi[COL_QIN].replace(0, np.nan),
                        mode="lines+markers",
                        name=f"{pozo}",
                        line=dict(width=3),
                        marker=dict(size=4),
                        connectgaps=False,
                        hovertemplate=
                            f"<b>Pozo: {pozo}</b><br>" +
                            hover_x + "<br>" +
                            "Qiny: %{y:,.2f} bpd<extra></extra>"
                    )
                )

            fig_iny.update_layout(
                title=dict(
                    text=f"<b>Agua Inyectada (bpd)</b>",
                    x=0.02,
                    xanchor="left",
                    font=dict(size=20, family="Arial Black", color="#111827")
                ),
                template="plotly_white",
                hovermode="x unified",
                height=450,
                plot_bgcolor="#F8F8FF",
                paper_bgcolor="white",
                font=dict(family="Arial", size=13, color="#111827"),
                margin=dict(l=70, r=40, t=90, b=70),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="center",
                    x=0.5,
                    font=dict(
                        size=14,
                        family="Arial",
                        color="#111827"
                    ),
                    bgcolor="rgba(255,255,255,0.8)",
                    bordercolor="#D1D5DB",
                    borderwidth=1
                )
            )

            fig_iny.update_xaxes(
                title_text=f"<b>{x_title}</b>",
                tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=18, color="#111827"),
                title=dict(
                text=f"<b>{x_title}</b>",
                font=dict(
                    size=18,
                    color="#374151"
                )
            ),
                rangeslider=dict(visible=False)
            )

            fig_iny.update_yaxes(
                title_text=f"<b>Agua Inyectada (bpd)</b>",
                
                showgrid=True,
                gridcolor="#E5E7EB",
                gridwidth=0.7,
                zeroline=False,
                separatethousands=True,
                showline=True,
                linewidth=1.2,
                linecolor="#111827",
                mirror=True,
                ticks="outside",
                tickfont=dict(size=18, color="#111827"),
                title=dict(
                    text=f"<b>Agua Inyectada (bpd)</b>",
                    font=dict(
                        size=18,
                        color="#374151"
                    )
                ),
            )

            if not normalizar_tiempo:
                fig_iny.update_xaxes(range=list(rango_fechas_comp))
            st.plotly_chart(fig_iny, use_container_width=True)

            # =========================
            # 5. COMPARATIVO PRESIÓN
            # =========================
            pres_comp = load_presiones()

            if not pres_comp.empty:
                pres_comp = pres_comp[
                    pres_comp["TERMINACION"].astype(str).str.strip().isin(pozos_sel_comp)
                ].copy()

                pres_comp["FECHA"] = pd.to_datetime(pres_comp["FECHA"], errors="coerce")
                pres_comp["PRESION"] = pd.to_numeric(pres_comp["PRESION"], errors="coerce")
                pres_comp = pres_comp.dropna(subset=["FECHA", "PRESION"]).copy()
                pres_comp = pres_comp.sort_values(["TERMINACION", "FECHA"])

                if not pres_comp.empty:
                    fig_pres = go.Figure()
                    puntos_regresion_global = []
                    x_title = "Tiempo normalizado, mediciones" if normalizar_tiempo else "Fecha"
                    hover_x = "Medici\u00f3n normalizada: %{x}" if normalizar_tiempo else "Fecha: %{x|%d/%m/%Y}"
                    hover_x_ajuste = "Medici\u00f3n normalizada: %{x:.1f}" if normalizar_tiempo else hover_x

                    def agregar_tendencia(x, y, nombre, color, dash):
                        ajuste = _presion.ajustar_tendencia_presion(x, y, normalizar_tiempo)
                        if ajuste is None:
                            return
                        x_ajuste, y_ajuste = ajuste
                        fig_pres.add_trace(go.Scatter(
                            x=x_ajuste, y=y_ajuste, mode="lines", name=nombre,
                            line=dict(width=2, color=color, dash=dash),
                            hovertemplate=(f"<b>{nombre}</b><br>" + hover_x_ajuste
                                           + "<br>Presi\u00f3n estimada: %{y:,.2f}<extra></extra>"),
                        ))

                    for pozo in pozos_sel_comp:
                        dfi_pres = pres_comp.loc[
                            pres_comp["TERMINACION"].astype(str).str.strip() == str(pozo).strip()
                        ]
                        dfi_pres = dfi_pres.loc[np.isfinite(dfi_pres["PRESION"])]
                        if dfi_pres.empty:
                            continue

                        x_values = np.arange(len(dfi_pres)) if normalizar_tiempo else dfi_pres["FECHA"].to_numpy()
                        y_values = dfi_pres["PRESION"].to_numpy(dtype=float)
                        color = color_por_pozo_comp.get(str(pozo).strip())
                        puntos_regresion_global.append(pd.DataFrame({"X": x_values, "PRESION": y_values}))

                        fig_pres.add_trace(go.Scatter(
                            x=x_values, y=y_values, mode="markers", name=str(pozo),
                            marker=dict(size=[12] + [7] * (len(dfi_pres) - 1), color=color,
                                        opacity=[1.0] + [0.75] * (len(dfi_pres) - 1)),
                            connectgaps=False,
                            hovertemplate=(f"<b>Pozo: {pozo}</b><br>" + hover_x
                                           + "<br>Presi\u00f3n: %{y:,.2f}<extra></extra>"),
                        ))
                        primera_fecha = dfi_pres["FECHA"].iloc[0].strftime("%d/%m/%Y")
                        fig_pres.add_annotation(
                            x=x_values[0], y=y_values[0],
                            text=f"<b>{pozo}</b><br>{y_values[0]:,.2f} kg/cm\u00b2 \u00b7 {primera_fecha}",
                            showarrow=True, arrowhead=0, arrowcolor=color, arrowwidth=1,
                            ax=24, ay=-26 - 20 * ((len(puntos_regresion_global) - 1) % 3), axref="pixel", ayref="pixel",
                            xanchor="left", align="left", bgcolor="rgba(255,255,255,0.92)",
                            bordercolor=color, borderpad=3, font=dict(size=11, color="#111827"),
                        )
                        agregar_tendencia(x_values, y_values, f"Tendencia {pozo}", color, "solid")

                    if len(puntos_regresion_global) > 1:
                        global_pres = pd.concat(puntos_regresion_global, ignore_index=True)
                        agregar_tendencia(global_pres["X"], global_pres["PRESION"],
                                          "Tendencia global", "#111827", "dash")

                    fig_pres.update_layout(
                        title=dict(
                            text="<b>Presión por pozo</b>",
                            x=0.02,
                            xanchor="left",
                            y=0.98,
                            yref="container",
                            yanchor="top",
                            font=dict(size=20, family="Arial Black", color="#111827")
                        ),
                        template="plotly_white",
                        hovermode="x unified",
                        height=505,
                        plot_bgcolor="#F8F8FF",
                        paper_bgcolor="white",
                        font=dict(family="Arial", size=13, color="#111827"),
                        margin=dict(l=70, r=40, t=145, b=70),
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="center",
                            x=0.5,
                            font=dict(size=14, family="Arial", color="#111827"),
                            bgcolor="rgba(255,255,255,0.8)",
                            bordercolor="#D1D5DB",
                            borderwidth=1
                        )
                    )

                    fig_pres.update_xaxes(
                        title_text=f"<b>{x_title}</b>",
                        tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
                        showgrid=True,
                        gridcolor="#E5E7EB",
                        gridwidth=0.7,
                        zeroline=False,
                        showline=True,
                        linewidth=1.2,
                        linecolor="#111827",
                        mirror=True,
                        ticks="outside",
                        tickfont=dict(size=18, color="#111827"),
                        title=dict(
                            text=f"<b>{x_title}</b>",
                            font=dict(size=18, color="#374151")
                        ),
                        rangeslider=dict(visible=False)
                    )

                    fig_pres.update_yaxes(
                        title_text="<b>Presión</b>",
                        showgrid=True,
                        gridcolor="#E5E7EB",
                        gridwidth=0.7,
                        zeroline=False,
                        separatethousands=True,
                        showline=True,
                        linewidth=1.2,
                        linecolor="#111827",
                        mirror=True,
                        ticks="outside",
                        tickfont=dict(size=18, color="#111827"),
                        title=dict(
                            text="<b>Presión</b>",
                            font=dict(size=18, color="#374151")
                        )
                    )

                    if not normalizar_tiempo:
                        fig_pres.update_xaxes(range=list(rango_fechas_comp))

                    fig_pres.update_layout(
                        editrevision=f"{normalizar_tiempo}:{tuple(pozos_sel_comp)}"
                    )
                    st.plotly_chart(
                        fig_pres, width="stretch", key="comparativa_grafico_presion",
                        config={"editable": False, "edits": {"annotationPosition": False, "annotationTail": True}},
                    )
                else:
                    st.info("No hay datos de presión para los pozos seleccionados.")
            else:
                st.info("No hay datos disponibles en la tabla Presiones.")

            # =========================
            # 6. COMPARATIVO SALINIDAD
            # =========================
            salinidad_comp = load_salinidad() if mostrar_salinidad_comp else pd.DataFrame()

            if not salinidad_comp.empty:
                claves_sal_terminacion = normalizar_clave_texto(salinidad_comp["TERMINACION"])
                claves_sal_pozo = normalizar_clave_texto(salinidad_comp["POZO"])
                claves_pozos_sel_sal = set(
                    normalizar_clave_texto(pd.Series(pozos_sel_comp)).tolist()
                )

                salinidad_comp = salinidad_comp[
                    claves_sal_terminacion.isin(claves_pozos_sel_sal) |
                    claves_sal_pozo.isin(claves_pozos_sel_sal)
                ].copy()

                salinidad_comp["FECHA MUESTREO"] = pd.to_datetime(
                    salinidad_comp["FECHA MUESTREO"],
                    errors="coerce"
                )
                salinidad_comp["SALINIDAD_PPM"] = pd.to_numeric(
                    salinidad_comp["SALINIDAD_PPM"],
                    errors="coerce"
                )
                salinidad_comp = salinidad_comp.dropna(
                    subset=["FECHA MUESTREO", "SALINIDAD_PPM"]
                ).copy()
                salinidad_comp = salinidad_comp.sort_values(["TERMINACION", "FUENTE", "FECHA MUESTREO"])

                if not salinidad_comp.empty:
                    fig_sal = go.Figure()
                    simbolo_fuente_sal = {
                        "Aceite": "circle",
                        "Stiff": "diamond"
                    }

                    for pozo in pozos_sel_comp:
                        clave_pozo_sal = normalizar_clave_texto(pd.Series([pozo])).iloc[0]

                        for fuente_sal in ["Aceite", "Stiff"]:
                            dfi_sal = salinidad_comp[
                                (
                                    (normalizar_clave_texto(salinidad_comp["TERMINACION"]) == clave_pozo_sal) |
                                    (normalizar_clave_texto(salinidad_comp["POZO"]) == clave_pozo_sal)
                                ) &
                                (salinidad_comp["FUENTE"].astype(str) == fuente_sal)
                            ].copy()

                            if dfi_sal.empty:
                                continue

                            if normalizar_tiempo:
                                dfi_sal[COL_TIEMPO_NORM] = range(len(dfi_sal))
                                x_values = dfi_sal[COL_TIEMPO_NORM]
                                hover_x = "Muestreo normalizado: %{x}"
                                x_title = "Tiempo normalizado, muestreos"
                            else:
                                x_values = dfi_sal["FECHA MUESTREO"]
                                hover_x = "Fecha muestreo: %{x|%d/%m/%Y}"
                                x_title = "Fecha"

                            nombre_traza = (
                                f"{pozo} - Salinidad"
                                if fuente_sal == "Aceite"
                                else f"{pozo} - Salinidad Stiff"
                            )

                            fig_sal.add_trace(
                                go.Scatter(
                                    x=x_values,
                                    y=dfi_sal["SALINIDAD_PPM"],
                                    mode="markers",
                                    name=nombre_traza,
                                    marker=dict(
                                        size=8,
                                        symbol=simbolo_fuente_sal.get(fuente_sal, "circle"),
                                        color=color_por_pozo_comp.get(str(pozo).strip()),
                                        line=dict(color="black", width=0.8)
                                    ),
                                    connectgaps=False,
                                    customdata=dfi_sal[["POZO", "FUENTE"]],
                                    hovertemplate=
                                        f"<b>Terminación: {pozo}</b><br>" +
                                        "<b>Pozo:</b> %{customdata[0]}<br>" +
                                        "<b>Fuente:</b> %{customdata[1]}<br>" +
                                        hover_x + "<br>" +
                                        "Salinidad: %{y:,.0f} ppm<extra></extra>"
                                )
                            )

                    fig_sal.update_layout(
                        title=dict(
                            text="<b>Salinidad por pozo</b>",
                            x=0.02,
                            xanchor="left",
                            font=dict(size=20, family="Arial Black", color="#111827")
                        ),
                        template="plotly_white",
                        hovermode="x unified",
                        height=450,
                        plot_bgcolor="#F8F8FF",
                        paper_bgcolor="white",
                        font=dict(family="Arial", size=13, color="#111827"),
                        margin=dict(l=70, r=40, t=90, b=70),
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="center",
                            x=0.5,
                            font=dict(size=14, family="Arial", color="#111827"),
                            bgcolor="rgba(255,255,255,0.8)",
                            bordercolor="#D1D5DB",
                            borderwidth=1
                        )
                    )

                    fig_sal.update_xaxes(
                        title_text=f"<b>{x_title}</b>",
                        tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
                        showgrid=True,
                        gridcolor="#E5E7EB",
                        gridwidth=0.7,
                        zeroline=False,
                        showline=True,
                        linewidth=1.2,
                        linecolor="#111827",
                        mirror=True,
                        ticks="outside",
                        tickfont=dict(size=18, color="#111827"),
                        title=dict(
                            text=f"<b>{x_title}</b>",
                            font=dict(size=18, color="#374151")
                        ),
                        rangeslider=dict(visible=False)
                    )

                    fig_sal.update_yaxes(
                        title_text="<b>Salinidad (ppm)</b>",
                        showgrid=True,
                        gridcolor="#E5E7EB",
                        gridwidth=0.7,
                        zeroline=False,
                        separatethousands=True,
                        showline=True,
                        linewidth=1.2,
                        linecolor="#111827",
                        mirror=True,
                        ticks="outside",
                        tickfont=dict(size=18, color="#111827"),
                        title=dict(
                            text="<b>Salinidad (ppm)</b>",
                            font=dict(size=18, color="#374151")
                        )
                    )

                    if not normalizar_tiempo:
                        fig_sal.update_xaxes(range=list(rango_fechas_comp))

                    st.plotly_chart(fig_sal, use_container_width=True)

                    api_comp = salinidad_comp.dropna(subset=["API"]).copy()

                    if not api_comp.empty:
                        fig_api = go.Figure()

                        for pozo in pozos_sel_comp:
                            clave_pozo_api = normalizar_clave_texto(pd.Series([pozo])).iloc[0]
                            dfi_api = api_comp[
                                (normalizar_clave_texto(api_comp["TERMINACION"]) == clave_pozo_api) |
                                (normalizar_clave_texto(api_comp["POZO"]) == clave_pozo_api)
                            ].copy()

                            if dfi_api.empty:
                                continue

                            dfi_api = dfi_api.sort_values("FECHA MUESTREO").reset_index(drop=True)

                            if normalizar_tiempo:
                                dfi_api[COL_TIEMPO_NORM] = range(len(dfi_api))
                                x_values = dfi_api[COL_TIEMPO_NORM]
                                hover_x = "Muestreo normalizado: %{x}"
                                x_title = "Tiempo normalizado, muestreos"
                            else:
                                x_values = dfi_api["FECHA MUESTREO"]
                                hover_x = "Fecha muestreo: %{x|%d/%m/%Y}"
                                x_title = "Fecha"

                            fig_api.add_trace(
                                go.Scatter(
                                    x=x_values,
                                    y=dfi_api["API"],
                                    mode="markers",
                                    name=f"{pozo} - °API",
                                    marker=dict(
                                        size=8,
                                        symbol="circle",
                                        color=color_por_pozo_comp.get(str(pozo).strip()),
                                        line=dict(color="black", width=0.8)
                                    ),
                                    customdata=dfi_api[["POZO", "FUENTE"]],
                                    hovertemplate=
                                        f"<b>Terminación: {pozo}</b><br>" +
                                        "<b>Pozo:</b> %{customdata[0]}<br>" +
                                        "<b>Fuente:</b> %{customdata[1]}<br>" +
                                        hover_x + "<br>" +
                                        "°API: %{y:,.2f}<extra></extra>"
                                )
                            )

                        fig_api.update_layout(
                            title=dict(
                                text="<b>Densidad °API por pozo</b>",
                                x=0.02,
                                xanchor="left",
                                font=dict(size=20, family="Arial Black", color="#111827")
                            ),
                            template="plotly_white",
                            hovermode="x unified",
                            height=450,
                            plot_bgcolor="#F8F8FF",
                            paper_bgcolor="white",
                            font=dict(family="Arial", size=13, color="#111827"),
                            margin=dict(l=70, r=40, t=90, b=70),
                            legend=dict(
                                orientation="h",
                                yanchor="bottom",
                                y=1.02,
                                xanchor="center",
                                x=0.5,
                                font=dict(size=14, family="Arial", color="#111827"),
                                bgcolor="rgba(255,255,255,0.8)",
                                bordercolor="#D1D5DB",
                                borderwidth=1
                            )
                        )

                        fig_api.update_xaxes(
                            title_text=f"<b>{x_title}</b>",
                            tickformat="%d/%m/%Y" if not normalizar_tiempo else None,
                            showgrid=True,
                            gridcolor="#E5E7EB",
                            gridwidth=0.7,
                            zeroline=False,
                            showline=True,
                            linewidth=1.2,
                            linecolor="#111827",
                            mirror=True,
                            ticks="outside",
                            tickfont=dict(size=18, color="#111827"),
                            title=dict(
                                text=f"<b>{x_title}</b>",
                                font=dict(size=18, color="#374151")
                            ),
                            rangeslider=dict(visible=False)
                        )

                        fig_api.update_yaxes(
                            title_text="<b>Densidad °API</b>",
                            showgrid=True,
                            gridcolor="#E5E7EB",
                            gridwidth=0.7,
                            zeroline=False,
                            separatethousands=True,
                            showline=True,
                            linewidth=1.2,
                            linecolor="#111827",
                            mirror=True,
                            ticks="outside",
                            tickfont=dict(size=18, color="#111827"),
                            title=dict(
                                text="<b>Densidad °API</b>",
                                font=dict(size=18, color="#374151")
                            )
                        )

                        if not normalizar_tiempo:
                            fig_api.update_xaxes(range=list(rango_fechas_comp))

                        st.plotly_chart(fig_api, use_container_width=True)
                else:
                    st.info("No hay datos de salinidad para los pozos seleccionados.")
            else:
                pass

        else:
            st.warning("No hay datos disponibles para los pozos seleccionados.")

    else:
        st.info("Selecciona uno o más pozos para generar el comparativo.")


# VISTA MAPA DE BURBUJAS
# =========================================================
elif vista == "Modo Animado":
    mapa_burbujas(
        df, df_coord, modo_mapa="ANIMADO", modulo_animado=True,
        mostrar_instalaciones_gis=True,
        incluir_campanas_global=False, incluir_rma_global=False
    )
elif vista == "Mapas":
    mapa_burbujas(
        df,
        df_coord,
        es_modulo_mapas=True,
        mostrar_instalaciones_gis=True,
        incluir_campanas_global=False,
        incluir_rma_global=False
    )
elif vista == "Campañas 2011-2020":
    analisis_term()
elif vista == "RMA 2011-2020":
    analisis_rma()
elif vista == "Producción Campo":
    produccion_total_campo()
elif vista == "Agua Lab":
    from agua_lab_dashboard import mostrar_seguimiento
    coord_agua_lab = load_coord()
    mostrar_seguimiento(
        load_muestreos_agua(), coord_agua_lab, load_estado_pozos(por_yacimiento=True),
        preparar_inyectores_operando_mapa(coord_agua_lab, "X", "Y"),
        load_prod_calc()[[COL_POZO, COL_YAC, COL_FECHA, COL_QO, COL_NP]],
    )
elif vista == "Waterflood":
    from waterflood_dashboard import show as show_waterflood
    show_waterflood(load_data(conservar_nulos=True), load_coord(),
                   calcular_columnas_produccion, comparative_plot,
                   load_presiones, load_salinidad, load_muestreos_agua)
elif vista == "Conectividad de inyección":
    import crm_inyeccion as _crm
    if getattr(_crm, "VERSION_CRM", 0) != 20:
        importlib.invalidate_caches()
        _crm = importlib.reload(_crm)
    if getattr(_crm, "VERSION_CRM", 0) != 20:
        st.error("Actualiza crm_inyeccion.py junto con app.py para abrir Conectividad de inyeccion.")
        st.stop()

    campaign_events, mostrar_crm = _crm.campaign_events, _crm.show

    def cargar_eventos_crm():
        seguimiento_local = Path(__file__).resolve().with_name("Seguimiento.xlsx")
        revision = seguimiento_local.stat().st_mtime_ns if seguimiento_local.is_file() else None
        seguimiento = load_seguimiento_actividades(
            revision, preferir_local=True, historial_completo=True
        )
        try:
            reparaciones = normalizar_columnas(load_table(TABLA_RMA))
            terminaciones = normalizar_columnas(load_table(TABLA_TERM))
        except sqlite3.Error:
            return seguimiento
        return pd.concat([
            seguimiento,
            campaign_events(reparaciones, "FECHA APERTURA", "RMA · apertura", convertir_fechas),
            campaign_events(terminaciones, "FECHA", "Terminación histórica", convertir_fechas),
        ], ignore_index=True)

    mostrar_crm(
        load_data(conservar_nulos=True),
        pd.concat([load_coord(), load_listado()], ignore_index=True),
        load_contorno_asignacion(),
        cargar_eventos_crm,
        load_presiones,
        load_salinidad,
        load_muestreos_agua,
        mostrar_estilo_panel_mapas,
        es_movil(),
    )
elif vista == "Presiones":
    mapa_presion()
elif vista == "Operación Campo":
    operacion_campo()
elif vista == "Estadística":
    estadistica()
elif vista == "Inyección":
    inyeccion()
elif vista == "Reservas":
    reservas()
elif vista == "Pronóstico":
    pronostico_pozos_dca()
elif vista == "Type Curve":
    import type_curve as _type_curve
    revision_type_curve = Path(_type_curve.__file__).stat().st_mtime_ns
    if getattr(_type_curve, "_REVISION_ARCHIVO_CARGADO", None) != revision_type_curve:
        importlib.invalidate_caches()
        _type_curve = importlib.reload(_type_curve)
        _type_curve._REVISION_ARCHIVO_CARGADO = revision_type_curve
    if getattr(_type_curve, "VERSION_ESTILO", 0) != 3:
        st.error("Actualiza tambien type_curve.py junto con app.py para mostrar los colores nuevos de Type Curve.")
        st.stop()
    version_type_curve = Path(ruta_db).stat()
    historia_type_curve = _type_curve.cargar_historia_type_curve(
        (str(Path(ruta_db).resolve()), version_type_curve.st_mtime_ns, version_type_curve.st_size),
        load_prod_dca)
    _type_curve.mostrar_type_curve(historia_type_curve)
elif vista == "RGA por yacimiento":
    analisis_rga_yacimiento()

#st.caption("Desarrollado en Python + Streamlit.")


elif vista == "Fracturamiento":
    import fracturamiento as _frac
    if getattr(_frac, "VERSION_FRAC", 0) != 12:
        _frac = importlib.reload(_frac)

    frac_db = Path(ruta_db).resolve()
    frac_excel = frac_db.with_name("Base.xlsx")
    frac_stat = frac_db.stat()
    frac_version = (str(frac_db), frac_stat.st_mtime_ns, frac_stat.st_size)
    try:
        frac_raw, frac_source = _frac.cargar_frac(
            str(frac_db), frac_version, str(frac_excel),
            frac_excel.stat().st_mtime_ns if frac_excel.exists() else None,
        )
        if frac_raw.empty:
            st.info("No hay registros en Frac. Agrega la tabla a prodcoord.db o la hoja a Base.xlsx.")
        else:
            frac_events, frac_rows, frac_history, frac_ambiguous = _frac.analizar(
                frac_version, frac_raw,
                lambda: load_data(cache_version=frac_version, conservar_nulos=True),
                calcular_columnas_produccion,
            )
            frac_boundary, _ = load_contorno_asignacion()
            _frac.mostrar(frac_events, frac_rows, frac_history, frac_ambiguous,
                          load_coord(), frac_boundary, frac_source, comparative_plot)
    except (OSError, sqlite3.Error, ValueError) as exc:
        st.error(f"No se pudo cargar Fracturamiento: {exc}")

elif vista == "Screening Pozos":
    import screening_pozos as _screening
    if getattr(_screening, "VERSION_SCREENING", 0) != 11:
        _screening = importlib.reload(_screening)
    # Resumen compacto compartido entre todos los yacimientos.
    version_screen = Path(ruta_db).stat().st_mtime_ns
    resumen_screen = preparar_resumen_screening(version_screen)
    _screening.mostrar_screening(
        resumen_screen, load_table(TABLA_CONTORNO),
        cargar_historia=lambda yac, pozos: preparar_historia_screening_cache(version_screen, yac, pozos)
    )
