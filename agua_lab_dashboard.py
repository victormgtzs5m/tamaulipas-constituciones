"""Seguimiento de muestreos de agua de laboratorio por terminación."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale
import streamlit as st

from estados_pozos import adjuntar_estados, clave
from mapas_resumen import preparar_identidad_mapa
from screening_pozos import aplicar_formato_screening
from waterflood_dashboard import locations


FECHA = "FECHA MUESTREO"
AGUA = "% AGUA LAB"
LLAVES = ["TERMINACION", "YACIMIENTO"]
COLORES = {
    "Sube": "#DC2626",
    "Estable": "#D97706",
    "Baja": "#15803D",
    "Una muestra": "#64748B",
    "Sin muestras": "#9CA3AF",
}
ETIQUETAS = {
    "Sube": "↑ Sube",
    "Estable": "→ Estable",
    "Baja": "↓ Baja",
    "Una muestra": "— Una muestra",
    "Sin muestras": "— Sin muestras",
}
MUESTREOS_RECIENTES = [f"Muestreo {n}" for n in range(1, 6)]
CAMBIOS_RECIENTES = [f"CAMBIO_M{n}" for n in range(1, 5)]
DIAS_ALERTA = 15
ESCALA_NP = "Rainbow"
LIMITE_MAPA_DETALLADO = 150


@st.cache_data(show_spinner=False)
def preparar_seguimiento(muestras, coordenadas, estados):
    coord = preparar_identidad_mapa(coordenadas.dropna(subset=LLAVES))
    coord = coord.loc[clave(coord.TERMINACION).ne("") & clave(coord.YACIMIENTO).ne("")].copy()
    coord[LLAVES] = coord[LLAVES].apply(lambda s: s.str.strip().str.upper())
    coord["LLAVE"] = clave(coord.TERMINACION)
    identidad = coord[LLAVES + ["POZO", "LLAVE"]].drop_duplicates(LLAVES)
    identidad["POZO"] = identidad.POZO.fillna("").replace("", pd.NA).fillna(identidad.TERMINACION)
    catalogo = adjuntar_estados(identidad, estados)

    if muestras.empty:
        return catalogo, pd.DataFrame(columns=LLAVES + [FECHA, AGUA, "MUESTRAS"]), coord

    lab = muestras[[*LLAVES, FECHA, AGUA]].copy() if "YACIMIENTO" in muestras else muestras[
        ["TERMINACION", FECHA, AGUA]].assign(YACIMIENTO="")
    lab["LLAVE"] = clave(lab.TERMINACION)
    lab["ZONA_LAB"] = clave(lab.YACIMIENTO)
    lab[FECHA] = pd.to_datetime(lab[FECHA], errors="coerce").dt.normalize()
    lab[AGUA] = pd.to_numeric(lab[AGUA], errors="coerce")
    lab = lab.loc[lab.LLAVE.ne("") & lab[FECHA].notna() & lab[AGUA].between(0, 100)]

    vinculos = identidad[LLAVES + ["LLAVE"]].assign(
        ZONA=lambda d: clave(d.YACIMIENTO),
    )
    unicas = vinculos.loc[~vinculos.LLAVE.duplicated(keep=False)]
    por_zona = vinculos.loc[~vinculos.duplicated(["LLAVE", "ZONA"], keep=False)]
    sin_zona = lab.loc[lab.ZONA_LAB.eq("")].merge(unicas, on="LLAVE", suffixes=("_LAB", ""))
    con_zona = lab.loc[lab.ZONA_LAB.ne("")].merge(
        por_zona, left_on=["LLAVE", "ZONA_LAB"], right_on=["LLAVE", "ZONA"], suffixes=("_LAB", ""),
    )
    historia = (pd.concat([sin_zona, con_zona], ignore_index=True)
                .groupby(LLAVES + [FECHA], as_index=False)
                .agg(**{AGUA: (AGUA, "mean"), "MUESTRAS": (AGUA, "size")}))
    return catalogo, historia, coord


def resumir(catalogo, historia, umbral):
    orden = historia.sort_values(FECHA)
    grupos = orden.groupby(LLAVES, sort=False)
    orden = orden.assign(
        ANTERIOR=grupos[AGUA].shift(),
        FECHA_ANTERIOR=grupos[FECHA].shift(),
        N_FECHAS=grupos[FECHA].transform("size"),
    )
    resumen = catalogo.merge(orden.drop_duplicates(LLAVES, keep="last"), on=LLAVES, how="left")
    resumen["CAMBIO"] = resumen[AGUA] - resumen.ANTERIOR
    resumen["DIAS"] = (resumen[FECHA] - resumen.FECHA_ANTERIOR).dt.days
    cambio = resumen.CAMBIO
    resumen["SEMAFORO"] = np.select(
        [resumen[FECHA].isna(), cambio.isna(), cambio.gt(umbral), cambio.lt(-umbral)],
        ["Sin muestras", "Una muestra", "Sube", "Baja"], default="Estable",
    )
    recientes = orden.iloc[::-1].copy()
    recientes["POSICION"] = recientes.groupby(LLAVES).cumcount()
    recientes = recientes.loc[recientes.POSICION.lt(len(MUESTREOS_RECIENTES))]
    recientes["MUESTREO"] = (
        recientes[FECHA].dt.strftime("%d/%m/%Y") + " · "
        + recientes[AGUA].map("{:.2f}%".format)
    )
    valores = recientes.pivot(index=LLAVES, columns="POSICION", values=AGUA)
    valores = valores.reindex(columns=range(len(MUESTREOS_RECIENTES)))
    cambios = valores.iloc[:, :-1] - valores.shift(-1, axis="columns").iloc[:, :-1]
    cambios.columns = CAMBIOS_RECIENTES
    columnas = recientes.pivot(index=LLAVES, columns="POSICION", values="MUESTREO")
    columnas = columnas.reindex(columns=range(len(MUESTREOS_RECIENTES)))
    columnas.columns = MUESTREOS_RECIENTES
    return (resumen.assign(MAGNITUD=cambio.abs()).merge(columnas.join(cambios), on=LLAVES, how="left")
            .sort_values("MAGNITUD", ascending=False))

def mostrar_tabla(resumen, con_distancia=False):
    columnas = ["POZO", "TERMINACION", "ESTADO", "SEMAFORO", "CAMBIO", *MUESTREOS_RECIENTES,
                "DIAS", "ALERTA", "N_FECHAS"]
    if con_distancia:
        columnas.insert(2, "DISTANCIA")
    resumen = resumen.reset_index(drop=True)
    tabla = resumen.assign(
        SEMAFORO=resumen.SEMAFORO.map(ETIQUETAS),
        ALERTA=np.where(resumen.DIAS.gt(DIAS_ALERTA), "⚠️", ""),
    )[columnas]
    colores = {ETIQUETAS[estado]: color for estado, color in COLORES.items()}
    estilo = tabla.style.map(lambda valor: f"color: {colores[valor]}; font-weight: bold", subset=["SEMAFORO"])
    for muestreo, cambio in zip(MUESTREOS_RECIENTES, CAMBIOS_RECIENTES):
        variacion = resumen[cambio]
        color = np.select([variacion.gt(0), variacion.lt(0)],
                          [f"color: {COLORES['Sube']}", f"color: {COLORES['Baja']}"], default="")
        estilo = estilo.apply(lambda _, estilos: estilos, estilos=color, subset=[muestreo])
    st.dataframe(estilo, hide_index=True, width="stretch", column_config={
        "POZO": "Pozo", "TERMINACION": "Terminación", "ESTADO": "Estado", "SEMAFORO": "Semáforo",
        MUESTREOS_RECIENTES[0]: st.column_config.TextColumn("Muestreo 1 (más reciente)"),
        "CAMBIO": st.column_config.NumberColumn("Cambio (pp)", format="%+.2f"),
        "DIAS": st.column_config.NumberColumn("Días entre las dos últimas muestras", format="%d"),
        "ALERTA": st.column_config.TextColumn("Alerta", width="small",
                                             help=f"Más de {DIAS_ALERTA} días entre las dos muestras más recientes."),
        "N_FECHAS": st.column_config.NumberColumn("Fechas muestreadas", format="%d"),
        "DISTANCIA": st.column_config.NumberColumn("Distancia (m)", format="%.0f"),
    })


def aplicar_carry_forward(serie, calendario):
    serie = serie.set_index(FECHA).reindex(calendario)
    real = serie[AGUA].notna()
    serie["FECHA_ORIGEN"] = serie.index.to_series().where(real).ffill()
    serie[AGUA] = serie[AGUA].ffill()
    return serie.loc[serie[AGUA].notna()]


def graficar_historia(historia, elegidas, fin_periodo):
    fig = go.Figure()
    seleccion = historia.loc[historia.TERMINACION.isin(elegidas)]
    calendario = pd.DatetimeIndex(seleccion[FECHA].unique()).union([fin_periodo]).sort_values()
    for term, muestras in seleccion.groupby("TERMINACION", sort=False):
        serie = aplicar_carry_forward(muestras, calendario)
        real = serie.MUESTRAS.notna()
        origen = serie.FECHA_ORIGEN.dt.strftime("%d/%m/%Y")
        detalle = np.where(real, "Muestra de laboratorio", "Valor mantenido desde " + origen)
        fig.add_scatter(
            x=serie.index, y=serie[AGUA], name=term, mode="lines+markers", line_shape="hv",
            marker=dict(size=np.where(real, 7, 0)),
            customdata=detalle,
            hovertemplate="%{x|%d/%m/%Y}<br>% Agua Lab %{y:.2f}%"
                          "<br>%{customdata}<extra>%{fullData.name}</extra>",
        )
    aplicar_formato_screening(fig, "Evolución del % Agua Lab")
    fig.update_yaxes(title="% Agua Lab", range=[0, 100], ticksuffix="%")
    fig.update_xaxes(title="Fecha de muestreo")
    st.plotly_chart(fig, width="stretch", key="agua_lab_historia")


@st.cache_data(show_spinner=False)
def resumir_produccion_mapa(produccion):
    tasas = produccion.rename(columns={"FECHA": "FECHA_QO", "Qo (bpd)": "QO", "Np (mbl)": "NP"})
    tasas = tasas.assign(
        TERMINACION=clave(tasas.TERMINACION),
        YACIMIENTO=clave(tasas.YACIMIENTO),
        FECHA_QO=pd.to_datetime(tasas.FECHA_QO, errors="coerce"),
        QO=pd.to_numeric(tasas.QO, errors="coerce"),
    )
    tasas = tasas.loc[tasas.FECHA_QO.notna()].sort_values("FECHA_QO", kind="stable")
    qo = tasas.loc[tasas.QO.gt(0) & np.isfinite(tasas.QO), LLAVES + ["QO", "FECHA_QO"]]
    qo = qo.drop_duplicates(LLAVES, keep="last")
    tasas["NP"] = pd.to_numeric(tasas.NP, errors="coerce")
    np_valido = tasas.loc[tasas.NP.ge(0) & np.isfinite(tasas.NP), LLAVES + ["NP"]]
    return qo.merge(np_valido.drop_duplicates(LLAVES, keep="last"), on=LLAVES, how="outer")


def graficar_mapa(mapa, referencia, inyectores, *, general):
    fig = go.Figure()
    mapa = mapa.copy()
    maximo = mapa.QO.max()
    proporcion = mapa.QO.div(maximo).fillna(0) if pd.notna(maximo) else 0
    mapa["TAMANO"] = 27 + 26 * np.sqrt(proporcion)
    mapa["GASTO_ACEITE"] = (
        mapa.QO.map("{:,.1f} bpd".format, na_action="ignore").astype("string")
        + " (" + mapa.FECHA_QO.dt.strftime("%d/%m/%Y").astype("string") + ")"
    ).fillna("Sin dato")
    maximo_np = max(1, mapa.NP.max())
    con_np = mapa.NP.notna()
    mapa["COLOR_NP"] = "#64748B"
    mapa["TEXTO_NP"] = "white"
    if con_np.any() and not general:
        niveles = (mapa.loc[con_np, "NP"] / maximo_np).tolist()
        mapa.loc[con_np, "COLOR_NP"] = sample_colorscale(ESCALA_NP, niveles)
        rgb = np.asarray(sample_colorscale(ESCALA_NP, niveles, colortype="tuple"))
        lineal = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        mapa.loc[con_np, "TEXTO_NP"] = np.where(lineal @ [0.2126, 0.7152, 0.0722] > 0.179, "black", "white")

    formas = []
    anotaciones = []
    mapa_detallado = mapa.iloc[:0] if general else mapa
    for pozo in mapa_detallado.to_dict("records"):
        radio = pozo["TAMANO"] / 2
        curva = radio * 0.55228475
        centro = dict(xanchor=pozo["X"], yanchor=pozo["Y"], xsizemode="pixel", ysizemode="pixel",
                      layer="between")
        for sentido, color in [(1, pozo["COLOR_NP"]), (-1, COLORES[pozo["SEMAFORO"]])]:
            # Dos tramos Bezier por semicirculo, con radio fijo en pixeles al hacer zoom.
            h, c = sentido * radio, sentido * curva
            arco = (f"M {-radio:.3f},0 C {-radio:.3f},{c:.3f} {-curva:.3f},{h:.3f} 0,{h:.3f} "
                    f"C {curva:.3f},{h:.3f} {radio:.3f},{c:.3f} {radio:.3f},0 Z")
            formas.append(dict(type="path", path=arco, fillcolor=color, line=dict(width=0), **centro))

        destacado = pozo["TERMINACION"] == referencia
        formas.append(dict(type="circle", x0=-radio, x1=radio, y0=-radio, y1=radio,
                           line=dict(color="#0F172A", width=3 if destacado else 1), **centro))
        if destacado:
            tinta = "#17202A" if pozo["SEMAFORO"] == "Estable" else "white"
            anotaciones.append(dict(x=pozo["X"], y=pozo["Y"], yshift=-radio / 2, text="★",
                                 showarrow=False, font=dict(size=10, color=tinta), captureevents=False))
        if pd.notna(pozo["NP"]):
            anotaciones.append(dict(x=pozo["X"], y=pozo["Y"], yshift=radio / 2,
                                 text=f'{pozo["NP"]:,.0f}', showarrow=False,
                                 font=dict(size=10, color=pozo["TEXTO_NP"]), captureevents=False))

    fig.update_layout(shapes=formas, annotations=anotaciones)

    if not mapa.empty:
        hover = ("%{customdata[0]}<br>% Agua Lab %{customdata[1]:.2f}%"
                 "<br>Cambio %{customdata[2]:+.2f} pp"
                 "<br>%{customdata[3]}<br>Qo neto: %{customdata[4]}"
                 "<br>Np acumulada: %{customdata[5]:,.1f} mbl<extra></extra>")
        grupos = ((True, mapa.loc[con_np]), (False, mapa.loc[~con_np])) if general else ((False, mapa),)
        for hay_np, pozos in grupos:
            if pozos.empty:
                continue
            if general:
                marker = dict(
                    size=pozos.TAMANO * 0.55,
                    symbol=np.where(pozos.TERMINACION.eq(referencia), "star", "circle"),
                    color=pozos.NP if hay_np else "#64748B", coloraxis="coloraxis" if hay_np else None,
                    line=dict(color=pozos.SEMAFORO.map(COLORES), width=3),
                )
            else:
                marker = dict(size=pozos.TAMANO, color="rgba(0,0,0,0.01)")
            fig.add_scatter(
                x=pozos.X, y=pozos.Y, mode="markers", showlegend=False, marker=marker,
                customdata=pozos[["TERMINACION", AGUA, "CAMBIO", "SEMAFORO", "GASTO_ACEITE", "NP"]],
                hovertemplate=hover,
            )
        for estado, color in COLORES.items():
            if mapa.SEMAFORO.eq(estado).any():
                fig.add_scatter(x=[None], y=[None], mode="markers", name=estado, marker=dict(color=color))
        if mapa.TERMINACION.eq(referencia).any():
            fig.add_scatter(x=[None], y=[None], mode="markers", name="Pozo de referencia",
                            marker=dict(symbol="star", color="#0F172A"))
        for columna, formato, posicion, tinta in [
            (AGUA, "{:.1f}%", "top center", "#1D4ED8"),
            ("QO", "{:,.1f} bpd", "bottom center", "#1E293B"),
        ]:
            puntos = mapa_detallado.loc[mapa_detallado[columna].notna()]
            if puntos.empty:
                continue
            fig.add_scatter(
                x=puntos.X, y=puntos.Y, mode="markers+text",
                marker=dict(size=puntos.TAMANO + 6, opacity=0),
                text=puntos[columna].map(formato.format), textposition=posicion,
                textfont=dict(size=12, color=tinta), showlegend=False, hoverinfo="skip",
            )
    if con_np.any():
        if not general:
            punto = mapa.loc[con_np].iloc[0]
            fig.add_scatter(
                x=[punto.X, punto.X], y=[punto.Y, punto.Y], mode="markers", showlegend=False,
                hoverinfo="skip", marker=dict(size=0, color=[0, maximo_np], coloraxis="coloraxis"),
            )
        fig.update_layout(coloraxis=dict(
            cmin=0, cmax=maximo_np, colorscale=ESCALA_NP, showscale=True,
            colorbar=dict(title="Np (mbl)", thickness=14),
        ))
    fig.update_layout(legend=dict(itemclick=False, itemdoubleclick=False))
    if not inyectores.empty:
        fig.add_scatter(
            x=inyectores.X, y=inyectores.Y, mode="markers", name="Inyectores operando",
            marker=dict(symbol="circle-open", size=17, color="#800080", line=dict(width=3)),
            customdata=inyectores[["POZO", "TERMINACION", "VI_BLS"]],
            hovertemplate="%{customdata[0]} (%{customdata[1]})<br>"
                          "Vi %{customdata[2]:,.0f} bls<extra>Inyector operando</extra>",
        )
    aplicar_formato_screening(fig, "Ubicación de los pozos en el yacimiento")
    fig.update_layout(height=850)
    fig.update_xaxes(title="X UTM (m)")
    fig.update_yaxes(title="Y UTM (m)", scaleanchor="x", scaleratio=1)
    st.plotly_chart(fig, width="stretch", key="agua_lab_mapa", config={"scrollZoom": True})


def mostrar_seguimiento(muestras, coordenadas, estados, inyectores, produccion):
    st.markdown("<div class='section-title'>Seguimiento de % Agua Lab</div>", unsafe_allow_html=True)
    catalogo, historia, coordenadas = preparar_seguimiento(muestras, coordenadas, estados)
    if catalogo.empty or historia.empty:
        st.info("No hay muestreos de agua de laboratorio vinculados a un yacimiento.")
        return

    zonas = sorted(catalogo.YACIMIENTO.unique())
    activas = catalogo.loc[catalogo.ESTADO.eq("Operando"), LLAVES]
    prioridad = historia.merge(activas, on=LLAVES).groupby("YACIMIENTO")[FECHA].max()
    inicial = prioridad.idxmax() if not prioridad.empty else historia.loc[historia[FECHA].idxmax(), "YACIMIENTO"]
    controles = st.columns(3)
    zona = controles[0].selectbox("Yacimiento", zonas, index=zonas.index(inicial), key="agua_lab_zona")
    solo_activos = controles[1].toggle("Solo pozos operando", value=True, key="agua_lab_operando")
    umbral = controles[2].number_input("Umbral de cambio (pp)", 0.0, 100.0, 5.0, 0.5, key="agua_lab_umbral")
    corte = estados["FECHA_ESTADO"].max()
    if pd.notna(corte):
        st.caption(f"Estado operativo según el mes de producción {corte:%m/%Y}.")
    base = catalogo.loc[catalogo.YACIMIENTO.eq(zona)]
    if solo_activos:
        base = base.loc[base.ESTADO.eq("Operando")]
    if base.empty:
        st.info("No hay pozos operando en el yacimiento seleccionado. Puedes mostrar todos los estados.")
        return

    serie = historia.loc[historia.YACIMIENTO.eq(zona) & historia.TERMINACION.isin(base.TERMINACION)]
    if not serie.empty:
        inicio, fin = serie[FECHA].min().date(), serie[FECHA].max().date()
        periodo = st.date_input("Período de muestreo", value=(inicio, fin), min_value=inicio, max_value=fin,
                               format="DD/MM/YYYY", key=f"agua_lab_periodo_{zona}_{solo_activos}")
        if len(periodo) != 2:
            st.info("Selecciona la fecha inicial y la fecha final.")
            return
        serie = serie.loc[serie[FECHA].between(*map(pd.Timestamp, periodo))]
    resumen = resumir(base, serie, umbral)
    conteos = resumen.SEMAFORO.value_counts()
    for columna, (estado, etiqueta) in zip(st.columns(len(ETIQUETAS)), ETIQUETAS.items()):
        color = {"Sube": "red", "Baja": "green", "Estable": "orange"}.get(estado, "gray")
        columna.metric(f":{color}[{etiqueta}]", int(conteos.get(estado, 0)))
    st.caption("El semáforo compara los dos últimos días muestreados del período por terminación. "
               "Si hay varias muestras en un día, se promedian. "
               f"Los cambios dentro de ±{umbral:g} puntos porcentuales se muestran como estables.")
    st.caption("En las cinco muestras, rojo indica aumento y verde disminución frente a la muestra anterior. "
               f"⚠️ indica más de {DIAS_ALERTA} días entre las dos últimas muestras.")
    filtro = st.multiselect("Estados del semáforo", list(ETIQUETAS), format_func=ETIQUETAS.get,
                            key="agua_lab_filtro")
    mostrar_tabla(resumen.loc[resumen.SEMAFORO.isin(filtro)] if filtro else resumen)

    st.markdown("#### Comparación de pozos")
    opciones = resumen.TERMINACION.tolist()
    resumen_mapa = resumen
    if not solo_activos:
        muestreadas = historia.loc[historia.YACIMIENTO.eq(zona), "TERMINACION"]
        resumen_mapa = resumen.loc[resumen.TERMINACION.isin(muestreadas)]
    mapa = locations(coordenadas, resumen_mapa.TERMINACION.tolist(), zona)[["TERMINACION", "X", "Y"]].merge(
        resumen_mapa, on="TERMINACION", how="inner", validate="one_to_one",
    )
    candidatas = resumen.loc[resumen[FECHA].notna() & resumen.TERMINACION.isin(mapa.TERMINACION), "TERMINACION"]
    if candidatas.empty:
        candidatas = mapa.TERMINACION
    inicial = candidatas.iloc[0] if not candidatas.empty else opciones[0]
    clave_referencia = f"agua_lab_referencia_{zona}"
    previa = st.session_state.get(clave_referencia)
    if previa in opciones:
        inicial = previa
    referencia = st.selectbox("Terminación de referencia", opciones, index=opciones.index(inicial),
                              key=f"agua_lab_ref_{zona}_{solo_activos}")
    st.session_state[clave_referencia] = referencia
    origen = mapa.loc[mapa.TERMINACION.eq(referencia)]
    vecinos = mapa.iloc[:0].copy()
    if not origen.empty:
        punto = origen.iloc[0]
        vecinos = mapa.loc[clave(mapa.POZO).ne(clave(origen.POZO).iloc[0])].copy()
        vecinos["DISTANCIA"] = np.hypot(vecinos.X - punto.X, vecinos.Y - punto.Y)
        vecinos = vecinos.sort_values("DISTANCIA")
        vecinos = vecinos.loc[~clave(vecinos.POZO).duplicated()]
    if not vecinos.empty:
        st.markdown("#### Pozos más cercanos")
        st.caption("Distancia recta entre coordenadas UTM. Se usa fondo cuando está disponible y cima como respaldo. "
                   "Las fechas de muestreo permiten revisar si los cambios coinciden en el tiempo.")
        mostrar_tabla(vecinos.head(5), con_distancia=True)
    elif origen.empty:
        st.info("La terminación de referencia no tiene coordenadas. Selecciona otra para calcular sus vecinos.")
    else:
        st.info("No hay otros pozos del yacimiento con coordenadas para calcular distancias.")

    inyectores_zona = inyectores.iloc[:0]
    if solo_activos and not inyectores.empty:
        inyectores_zona = inyectores.loc[clave(inyectores.YACIMIENTO).eq(clave(pd.Series([zona])).iloc[0])]
    if not mapa.empty or not inyectores_zona.empty:
        tasas = resumir_produccion_mapa(produccion)
        mapa = mapa.assign(_TERM=clave(mapa.TERMINACION), _YAC=clave(mapa.YACIMIENTO)).merge(
            tasas.rename(columns={"TERMINACION": "_TERM", "YACIMIENTO": "_YAC"}),
            on=["_TERM", "_YAC"], how="left", validate="many_to_one",
        )
        vista_mapa = "General"
        general = solo_activos and len(mapa) > LIMITE_MAPA_DETALLADO
        if general and not origen.empty:
            vista_mapa = st.radio("Vista del mapa", ["General", "Detalle de referencia y vecinos"],
                                 horizontal=True, key=f"agua_lab_vista_mapa_{zona}")
        if vista_mapa == "Detalle de referencia y vecinos":
            seleccion = [referencia, *vecinos.TERMINACION.head(20)]
            mapa = mapa.loc[mapa.TERMINACION.isin(seleccion)]
            general = False
        graficar_mapa(mapa, referencia, inyectores_zona, general=general)
        if general:
            st.caption("El relleno muestra la Np, el borde muestra el semáforo y el tamaño representa el Qo. "
                       "Pasa el cursor para consultar % Agua Lab, Qo y Np.")
        else:
            st.caption("Arriba se muestra el % Agua Lab en azul y abajo el último Qo positivo (bpd). "
                       "La mitad superior muestra Np acumulada (mbl) en la escala Rainbow. "
                       "La mitad inferior muestra el semáforo y el diámetro representa el Qo.")
    elif solo_activos:
        st.info("No hay coordenadas disponibles para mostrar el mapa de este yacimiento.")
    else:
        st.info("No hay pozos con muestreos y coordenadas para mostrar en este yacimiento.")

    if not serie.empty:
        sugeridas = vecinos.loc[vecinos[FECHA].notna(), "TERMINACION"].head(3).tolist()
        comparadas = st.multiselect("Terminaciones para comparar", [t for t in opciones if t != referencia],
                                    default=sugeridas, key=f"agua_lab_comparar_{zona}_{solo_activos}_{referencia}")
        graficar_historia(serie, [referencia, *comparadas], pd.Timestamp(periodo[1]))
        st.caption("Carry Forward mantiene el último valor hasta la siguiente muestra. "
                   "Los marcadores indican fechas con muestras reales.")
