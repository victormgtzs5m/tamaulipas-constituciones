"""Lectura y asignación de las mediciones de campo QPS."""
from pathlib import Path
import re
import unicodedata

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


SERIES = {
    "QO": ("Qo Medición", "bpd", "#000000", "square", 1),
    "GAS": ("Gas Medición", "mpcd", "#FF0000", "square", 1000),
    "AGUA": ("% Agua Medición", "%", "#155FE2", "diamond", 1),
    "RGA": ("RGA Medición", "pc/bbl", "#801638", "square", 1),
}
_HEADERS = {"QOBPD": "QO", "GASMMPCD": "GAS", "AGUA": "AGUA", "RGAPCBBL": "RGA"}
_COLUMNS = ["CLAVE", "FECHA", "SIST", *SERIES, "YACIMIENTO", "TERMINACION"]


def _clave_texto(value):
    return re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKD", str(value)).upper())


def _clave_pozo(values):
    return (
        values.astype("string").str.upper().str.strip()
        .str.replace(r"[^A-Z0-9]", "", regex=True)
        .str.replace(r"^(TAMAULIPAS|TMLP|T)(?=[0-9])", "T", regex=True)
        .str.replace(r"^(CONSTITUCIONES|CONST|C)(?=[0-9])", "C", regex=True)
        .str.replace(r"^(CHAMPAYAN|CH)(?=[0-9])", "CH", regex=True)
    )


def _fechas(values):
    text = values.astype("string").str.strip()
    serial = pd.to_numeric(text, errors="coerce").between(10000, 70000).fillna(False)
    excel = pd.to_numeric(text.where(serial), errors="coerce")
    year_first = text.str.match(r"^[0-9]{4}[-/]").fillna(False)
    iso = pd.to_datetime(text.where(year_first), format="mixed", errors="coerce")
    local = pd.to_datetime(text.mask(serial | year_first), format="mixed", dayfirst=True, errors="coerce")
    return iso.fillna(local).fillna(
        pd.to_datetime(excel, unit="D", origin="1899-12-30", errors="coerce")
    ).astype("datetime64[ns]")


def leer_mediciones(archivo):
    raw = pd.read_excel(archivo, sheet_name="Mediciones", header=None)
    headers = raw.iloc[:15].map(_clave_texto)
    row, start = next(
        ((i, j) for i in headers.index for j in headers.columns
         if headers.at[i, j] == "MEDICIONCONEQUIPOQPS"),
        (None, None),
    )
    if row is None or row + 1 not in headers.index:
        raise ValueError("No se encontró el encabezado Medición con equipo QPS.")
    nombres = headers.loc[row + 1]
    fijos = {"POZO": "POZO", "SIST": "SIST", "FECHAMEDICION": "FECHA"}
    indices = {j: fijos[nombres[j]] for j in nombres.index[:start] if nombres[j] in fijos}
    indices.update({j: _HEADERS[nombres[j]] for j in nombres.index[start:] if nombres[j] in _HEADERS})
    if set(indices.values()) != {"POZO", "SIST", "FECHA", *SERIES}:
        raise ValueError("Faltan columnas en el bloque QPS o en los datos del pozo.")
    data = raw.loc[row + 2:, list(indices)].rename(columns=indices)
    data["CLAVE"] = _clave_pozo(data["POZO"])
    data["FECHA"] = _fechas(data["FECHA"])
    data["SIST"] = data["SIST"].astype("string").str.strip()
    for col in SERIES:
        text = data[col].astype("string").str.strip().str.rstrip("%").str.replace(",", ".", regex=False)
        data[col] = pd.to_numeric(text, errors="coerce")
    return data.loc[data["CLAVE"].fillna("").ne("")].dropna(subset=["FECHA"])


def asignar_mediciones(mediciones, produccion):
    """Vincula cada medición al último registro con producción a esa fecha."""
    if mediciones.empty:
        return pd.DataFrame(columns=_COLUMNS)
    activos = produccion[["ACEITE", "AGUA", "GAS"]].gt(0).any(axis=1)
    referencia = produccion.loc[activos, ["POZO_FISICO", "FECHA", "YACIMIENTO", "TERMINACION", "ACEITE"]].copy()
    referencia["CLAVE"] = _clave_pozo(referencia["POZO_FISICO"])
    referencia = referencia.loc[referencia["CLAVE"].isin(mediciones["CLAVE"])]
    referencia["FECHA"] = referencia["FECHA"].astype("datetime64[ns]")
    referencia["YACIMIENTO"] = referencia["YACIMIENTO"].astype("string").str.strip().str.upper()
    referencia = referencia.dropna(subset=["FECHA", "YACIMIENTO", "TERMINACION"])
    referencia = referencia.loc[~referencia["YACIMIENTO"].isin(["", "NAN", "NONE"])]
    # Si coinciden varias terminaciones en el mes, se usa la de mayor aceite.
    orden = referencia.sort_values(["FECHA", "ACEITE", "TERMINACION"], na_position="first")
    ultima = orden.drop_duplicates(["CLAVE", "FECHA"], keep="last")
    return pd.merge_asof(
        mediciones.astype({"CLAVE": "string", "FECHA": "datetime64[ns]"}).sort_values("FECHA", kind="stable"),
        ultima[["CLAVE", "FECHA", "YACIMIENTO", "TERMINACION"]],
        on="FECHA", by="CLAVE", direction="backward",
    )[_COLUMNS]


@st.cache_data(show_spinner=False, max_entries=3)
def _mediciones_asignadas(archivo, revision_excel, revision_db, _produccion):
    return asignar_mediciones(leer_mediciones(archivo), _produccion)


def cargar_mediciones(ruta_db, revision_db, produccion):
    archivo = Path(ruta_db).resolve().with_name("Mediciones.xlsx")
    try:
        stat = archivo.stat()
    except FileNotFoundError:
        return pd.DataFrame(columns=_COLUMNS)
    return _mediciones_asignadas(str(archivo), (stat.st_mtime_ns, stat.st_size, Path(__file__).stat().st_mtime_ns), revision_db, produccion)


def seleccionar_mediciones(mediciones, pozo, yacimiento=None):
    if yacimiento is None:
        clave = _clave_pozo(pd.Series([pozo])).iat[0]
        coincide = mediciones["CLAVE"].eq(clave)
    else:
        coincide = mediciones["TERMINACION"].eq(pozo) & mediciones["YACIMIENTO"].eq(yacimiento.strip().upper())
    return mediciones.loc[coincide & mediciones["YACIMIENTO"].notna()]


def agregar_marcador(fig, mediciones, variable, secondary_y=False):
    values = mediciones.dropna(subset=[variable])
    if values.empty:
        return
    etiqueta, unidad, color, simbolo, factor = SERIES[variable]
    nombre = {"QO": "Qo (bpd)", "GAS": "Qg (mpcd)", "AGUA": "% Agua", "RGA": "RGA (pc/bl)"}[variable]
    separador = "" if unidad == "%" else " "
    fig.add_trace(go.Scatter(
        x=values["FECHA"], y=values[variable] * factor, mode="markers", name=etiqueta, meta="medicion_qps",
        marker=dict(symbol=simbolo, color=color, size=6, line=dict(color="white", width=.6)),
        hovertemplate=f"{nombre}: %{{y:,.2f}}{separador}{unidad}<extra></extra>",
    ), secondary_y=secondary_y)
