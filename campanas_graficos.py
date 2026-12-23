"""Matriz de gráficos de terminaciones de las campañas 2011–2020."""

from html import escape

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


METRICAS = {
    "QOI": ("Qoi real", "bpd"),
    "NP_BLS": ("Np total", "mbl"),
    "NP_12M_BLS": ("Np a 12 meses", "mbl"),
    "NP_24M_BLS": ("Np a 24 meses", "mbl"),
    "NP_60M_CAL_BLS": ("Np a 60 meses", "mbl"),
    "EUR": ("EUR", "mbl"),
}
DIMENSIONES = {
    "AÑO": "Año de campaña",
    "YACIMIENTO": "Yacimiento",
    "TERMINACION": "Pozo / terminación",
}
TIPO_NORMALIZADO = "Dispersión normalizada por pozo"
TIPOS = ["Cajas", "Barras", "Dispersión", "Histograma", TIPO_NORMALIZADO]
PERFILES = {"Qo (bpd)": "Qo observado (bpd)", "Np (mbl)": "Np observada (mbl)"}
COLORES = ["#22659D", "#087F73", "#7653A2", "#C66B18", "#008CAA", "#A64466", "#526AB3", "#657E27", "#A54432"]
DEFECTOS = [
    ("Cajas", "AÑO", "QOI"),
    ("Dispersión", "QOI", "NP_12M_BLS"),
]


def datos_graficos(term, acumuladas):
    base = term.copy()
    columnas = [key for key in METRICAS if key.endswith("_BLS")]
    base = base.merge(
        acumuladas[["TERMINACION", *columnas]].drop_duplicates("TERMINACION"),
        on="TERMINACION", how="left", validate="many_to_one",
    )
    base[columnas] = base[columnas].div(1000)
    reserva = pd.to_numeric(base.get("RESERVA (MB)", pd.Series(np.nan, index=base.index)), errors="coerce")
    base["EUR"] = base["NP_BLS"].add(reserva, fill_value=0)
    base["AÑO"] = base["AÑO"].astype("Int64").astype("string")
    for col in DIMENSIONES.keys() & base.columns:
        base[col] = base[col].astype("string").str.strip().replace("", pd.NA)
    for col in METRICAS.keys() & base.columns:
        base[col] = pd.to_numeric(base[col], errors="coerce").replace([np.inf, -np.inf], np.nan)
    return base


def etiqueta(clave):
    if clave in DIMENSIONES:
        return DIMENSIONES[clave]
    nombre, unidad = METRICAS[clave]
    return f"{nombre} ({unidad})" if unidad else nombre


def asignar_colores_mapa(grupos, datos, nombre, color):
    if grupos is not None:
        grupos.append(datos[["TERMINACION", "YACIMIENTO"]].assign(GRUPO=nombre, COLOR=color))


def construir_grafico(datos, tipo, x, y, color=None, resumen="Mediana", referencia=None, grupos_mapa=None):
    etiquetas = {col: etiqueta(col) for col in {x, y, color, referencia} if col is not None}
    columnas = [x] if y is None else [x, y]
    if tipo == "Barras" and referencia:
        d = datos.dropna(subset=[x]).dropna(subset=[y, referencia], how="all").copy()
    else:
        d = datos.dropna(subset=list(dict.fromkeys(columnas))).copy()
    if color:
        d[color] = d[color].fillna("Sin dato")
    orden = {
        col: sorted(d[col].dropna().unique())
        for col in DIMENSIONES.keys() & d.columns
        if col != "TERMINACION"
    }
    opciones = dict(labels=etiquetas, color_discrete_sequence=COLORES, category_orders=orden)
    if d.empty:
        fig = go.Figure()
        fig.add_annotation(text="Sin datos para esta combinación", x=.5, y=.5,
                           xref="paper", yref="paper", showarrow=False)
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
    elif tipo == "Cajas":
        fig = go.Figure()
        claves = [x, color] if color else x
        cajas = list(d.groupby(claves, sort=True, observed=True))
        paleta = px.colors.sample_colorscale("Rainbow", np.linspace(.05, .95, len(cajas)))
        etiquetas_cajas = []
        for posicion, ((clave, grupo), tono) in enumerate(zip(cajas, paleta)):
            nombre = " · ".join(map(str, clave)) if color else str(clave)
            etiquetas_cajas.append(nombre)
            asignar_colores_mapa(grupos_mapa, grupo, nombre, tono)
            mediana, media = grupo[y].median(), grupo[y].mean()
            fig.add_box(
                x=[posicion] * len(grupo), y=grupo[y], name=nombre, marker_color=tono,
                boxmean=True, boxpoints="outliers", marker_size=5, width=.74, showlegend=False,
                text=grupo["TERMINACION"],
            )
            fig.add_annotation(x=posicion, y=grupo[y].max(), yshift=5, text=(
                f"P50 {mediana:,.1f}<br>Media {media:,.1f}"
            ), showarrow=False, yanchor="bottom", font=dict(size=9, color="#111827"),
                bgcolor="rgba(255,255,255,.9)", borderpad=2)
        bajo, alto = d[y].min(), d[y].max()
        espacio = max(alto - bajo, abs(alto) * .1, 1)
        fig.update_yaxes(range=[bajo - espacio * .05, alto + espacio * .27], title_text=etiqueta(y))
        fig.update_xaxes(
            title_text=etiqueta(x), type="linear", tickmode="array",
            tickvals=list(range(len(cajas))), ticktext=etiquetas_cajas,
            range=[-.58, len(cajas) - .42],
            tickangle=-40 if color or len(cajas) > 12 else 0,
        )
    elif tipo == "Dispersión":
        p25, p75 = d[y].quantile([.25, .75])
        if color:
            fig = px.scatter(d, x=x, y=y, color=color, hover_name="TERMINACION", **opciones)
        else:
            rangos = ["≤ P25", "Entre P25 y P75", "> P75"]
            d["Rango"] = np.select([d[y].le(p25), d[y].gt(p75)], [rangos[0], rangos[2]], default=rangos[1])
            fig = px.scatter(
                d, x=x, y=y, color="Rango", hover_name="TERMINACION", labels=etiquetas,
                color_discrete_map=dict(zip(rangos, ["#B43450", "#B57518", "#047D68"])),
                category_orders={**orden, "Rango": rangos},
            )
        fig.update_traces(marker=dict(size=8, opacity=.85, line=dict(width=.7, color="white")))
        for leyenda, valor, tono in [("P25", p25, "#B43450"), ("P75", p75, "#047D68")]:
            fig.add_hline(y=valor, line=dict(color=tono, dash="dot", width=1.3),
                          annotation_text=f"{leyenda} · {valor:,.1f}", annotation_position="top right",
                          annotation_font=dict(color=tono, size=10), annotation_bgcolor="rgba(255,255,255,.9)")
    elif tipo == "Histograma":
        fig = px.histogram(d, x=x, color=color, nbins=22, barmode="overlay", opacity=.72, **opciones)
        fig.update_yaxes(title_text="Pozos")
    else:
        agrupar = list(dict.fromkeys(col for col in (x, color) if col is not None))
        funcion = {"Mediana": "median", "Promedio": "mean", "Suma": "sum"}[resumen]
        variables = [y, referencia] if referencia else [y]
        d_barras = datos.dropna(subset=[x]).copy()
        if color:
            d_barras[color] = d_barras[color].fillna("Sin dato")
        grupos = d_barras.groupby(agrupar, observed=True)
        valores = grupos[variables].sum(min_count=1) if funcion == "sum" else grupos[variables].agg(funcion)
        n = grupos[variables].count()
        ancho = valores.reset_index()
        if referencia:
            largo = ancho.melt(id_vars=agrupar, value_vars=variables, var_name="Serie", value_name="Valor")
            conteo = n.reset_index().melt(id_vars=agrupar, value_vars=variables, var_name="Serie", value_name="Pozos")
            largo = largo.merge(conteo, on=[*agrupar, "Serie"], validate="one_to_one")
            largo["Serie"] = largo["Serie"].map(etiquetas)
            fig = px.bar(largo, x=x, y="Valor", color="Serie", barmode="group", text_auto=".1f", hover_data=["Pozos"], **opciones)
        else:
            ancho["Pozos"] = n[y].to_numpy()
            fig = px.bar(ancho, x=x, y=y, color=color, barmode="group", text_auto=".1f", hover_data=["Pozos"], **opciones)
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_yaxes(title_text=f"{resumen} · {etiqueta(y)}")

    if grupos_mapa is not None and fig.data and tipo != "Cajas":
        if tipo == "Barras" and referencia:
            for variable, traza in zip([y, referencia], fig.data):
                disponibles = d.loc[d[variable].notna()]
                if variable == referencia:
                    disponibles = disponibles.loc[disponibles[y].isna()]
                asignar_colores_mapa(grupos_mapa, disponibles, traza.name, traza.marker.color)
        else:
            grupo_color = color or ("Rango" if tipo == "Dispersión" else None)
            for traza in fig.data:
                grupo = d.loc[d[grupo_color].eq(traza.name)] if grupo_color else d
                asignar_colores_mapa(grupos_mapa, grupo, traza.name or etiqueta(y or x), traza.marker.color)

    titulo = etiqueta(x) if y is None else etiqueta(y)
    if tipo == "Dispersión":
        titulo = f"{etiqueta(y)} vs. {etiqueta(x)}"
    elif tipo == "Barras" and referencia:
        titulo = f"{METRICAS[y][0]} vs. {METRICAS[referencia][0]}"
    aplicar_formato(fig, titulo)
    if x == "TERMINACION":
        fig.update_xaxes(tickangle=-55, nticks=18)
    return fig


def aplicar_formato(fig, titulo):
    fig.update_layout(
        title=dict(text=f"<b>{titulo}</b>", x=.02, y=.985, yanchor="top",
                   font=dict(size=16, family="Arial Black", color="#111827")),
        template="plotly_white", height=385, paper_bgcolor="white", plot_bgcolor="#F8F8FF",
        margin=dict(l=25, r=20, t=86, b=35), font=dict(family="Arial", color="#111827", size=12),
        legend=dict(orientation="h", x=.5, xanchor="center", y=.92, yanchor="top", yref="container",
                    title_text="", font=dict(size=10), bgcolor="rgba(255,255,255,.8)",
                    bordercolor="#D1D5DB", borderwidth=1),
        bargap=.22, boxmode="group", hoverlabel=dict(namelength=-1),
        uniformtext=dict(minsize=8, mode="hide"),
    )
    ejes = dict(automargin=True, gridcolor="#E5E7EB", zeroline=False, showline=True,
                linewidth=1, linecolor="#111827", mirror=True, ticks="outside",
                tickfont=dict(size=11, color="#111827"))
    fig.update_xaxes(**ejes)
    fig.update_yaxes(**ejes, tickformat=",.3~g")


def normalizar_perfiles(produccion):
    datos = produccion[["TERMINACION", "FECHA", *PERFILES]].copy()
    datos["MES"] = datos["FECHA"].dt.to_period("M")
    datos = datos.groupby(["TERMINACION", "MES"], as_index=False).agg(
        **{"Qo (bpd)": ("Qo (bpd)", "mean"), "Np (mbl)": ("Np (mbl)", "max")}
    )
    inicio = datos["MES"].where(datos["Qo (bpd)"].gt(0)).groupby(datos["TERMINACION"]).transform("min")
    datos = datos.loc[datos["MES"].ge(inicio)].copy()
    datos["Mes normalizado"] = (
        (datos["MES"].dt.year - inicio.loc[datos.index].dt.year) * 12
        + datos["MES"].dt.month - inicio.loc[datos.index].dt.month
    )
    datos["Fecha observada"] = datos["MES"].dt.strftime("%m/%Y")
    return datos


def dispersar_perfiles(datos, variable):
    datos = datos.dropna(subset=[variable])
    titulo = f"{PERFILES[variable]} por pozo"
    if datos.empty:
        fig = go.Figure()
        fig.add_annotation(text="Sin historial de aceite con los filtros seleccionados",
                           x=.5, y=.5, xref="paper", yref="paper", showarrow=False)
    else:
        fig = px.scatter(
            datos, x="Mes normalizado", y=variable, color="TERMINACION", render_mode="webgl",
            labels={variable: PERFILES[variable], "TERMINACION": "Pozo"},
            color_discrete_sequence=COLORES, custom_data=["TERMINACION", "Fecha observada"],
        )
        fig.update_traces(
            marker=dict(size=5, opacity=.73),
            hovertemplate="<b>%{customdata[0]}</b><br>Mes %{x} · %{customdata[1]}<br>"
                          + PERFILES[variable] + ": %{y:,.2f}<extra></extra>",
        )
        fig.update_layout(showlegend=datos["TERMINACION"].nunique() <= 8)
    aplicar_formato(fig, titulo)
    return fig


def posiciones_campana(coord):
    columnas = ["TERMINACION", "YACIMIENTO", "POZO", "FONDO X UTM", "FONDO Y UTM", "CIMA X UTM", "CIMA Y UTM"]
    datos = coord.reindex(columns=columnas).copy()
    for col in columnas[3:]:
        datos[col] = pd.to_numeric(datos[col], errors="coerce").where(lambda serie: serie.gt(0))
    fondo = datos[["FONDO X UTM", "FONDO Y UTM"]].notna().all(axis=1)
    datos["X"] = datos["FONDO X UTM"].where(fondo, datos["CIMA X UTM"])
    datos["Y"] = datos["FONDO Y UTM"].where(fondo, datos["CIMA Y UTM"])
    datos["YACIMIENTO"] = datos["YACIMIENTO"].astype("string").str.strip().str.upper()
    datos["TERMINACION"] = datos["TERMINACION"].astype("string").str.strip().str.upper()
    return datos.dropna(subset=["X", "Y"]).drop_duplicates(["TERMINACION", "YACIMIENTO"])


def construir_mapa(grupos, coord, limites):
    fig = go.Figure()
    for limite, nombre, tono, guion in zip(
        limites, ["Campo", "Asignación"], ["black", "red"], ["solid", "dash"]
    ):
        if {"X", "Y"}.issubset(limite) and not limite.empty:
            puntos = limite.sort_values("ORDEN") if "ORDEN" in limite else limite
            puntos = pd.concat([puntos, puntos.iloc[:1]])
            fig.add_scatter(x=puntos["X"], y=puntos["Y"], mode="lines",
                            name=nombre, line=dict(color=tono, width=3, dash=guion),
                            hoverinfo="skip", showlegend=True)
    ubicados = total = 0
    if grupos:
        pozos = pd.concat(grupos, ignore_index=True).drop_duplicates(["TERMINACION", "YACIMIENTO"])
        total = len(pozos)
        pozos["YACIMIENTO"] = pozos["YACIMIENTO"].str.strip().str.upper()
        pozos["TERMINACION"] = pozos["TERMINACION"].str.strip().str.upper()
        puntos = pozos.merge(coord, on=["TERMINACION", "YACIMIENTO"], how="inner")
        ubicados = len(puntos)
        for (nombre, tono), grupo in puntos.groupby(["GRUPO", "COLOR"], sort=False):
            fig.add_scatter(
                x=grupo["X"], y=grupo["Y"], mode="markers", name=nombre,
                showlegend=puntos["GRUPO"].nunique() <= 8,
                marker=dict(size=8, color=tono, line=dict(color="#64748B", width=.8)),
                customdata=grupo[["TERMINACION", "YACIMIENTO"]].to_numpy(),
                text=grupo["POZO"].fillna(grupo["TERMINACION"]),
                hovertemplate="<b>%{text}</b><br>%{customdata[0]} · %{customdata[1]}<extra>%{fullData.name}</extra>",
            )
    fig.update_layout(
        title=dict(text="<b>Pozos del gráfico</b>", x=.02, xanchor="left",
                   y=.985, yanchor="top", yref="container"),
        template="plotly_white", height=445, dragmode="pan", hovermode="closest",
        showlegend=True, margin=dict(l=20, r=20, t=125, b=20),
        legend=dict(
            orientation="h", x=0, xanchor="left", y=.91, yanchor="top",
            yref="container", groupclick="togglegroup",
        ),
        uirevision="campanas_mapa_vinculado",
    )
    ejes = dict(showgrid=True, gridcolor="#EAECEE", showline=True, linewidth=1, linecolor="black")
    fig.update_xaxes(title_text="UTM X", **ejes)
    fig.update_yaxes(title_text="UTM Y", scaleanchor="x", scaleratio=1, **ejes)
    if not ubicados:
        fig.add_annotation(text="Sin pozos con coordenadas", x=.5, y=.5,
                           xref="paper", yref="paper", showarrow=False, bgcolor="white")
    return fig, ubicados, total


def mostrar_indicadores(indicadores):
    celdas = "".join(
        f'<div class="campanas-kpi"><span>{escape(nombre)}</span>'
        f'<strong>{escape(valor)}</strong> <small>{escape(unidad)}</small></div>'
        for nombre, valor, unidad in indicadores
    )
    st.html("""
        <style>
        .campanas-kpis {display:flex; flex-wrap:wrap; gap:0; background:#F8FAFC;
            border:1px solid #D5E2EF; border-radius:8px; padding:5px 0; margin-bottom:4px;}
        .campanas-kpi {flex:1 1 112px; padding:3px 9px; border-right:1px solid #D5E2EF;
            color:#153855; line-height:1.15; white-space:nowrap;}
        .campanas-kpi:last-child {border-right:0;}
        .campanas-kpi span {display:block; color:#49647C; font-size:10px; margin-bottom:3px;}
        .campanas-kpi strong {font-size:17px;}
        .campanas-kpi small {font-size:9px; color:#49647C;}
        </style>
        <div class="campanas-kpis">""" + celdas + "</div>")


def mostrar_matriz(datos, panel, salida, produccion, coordenadas, limites):
    dimensiones = [col for col in DIMENSIONES if col in datos and datos[col].notna().any()]
    metricas = [col for col in METRICAS if col in datos]
    if not dimensiones or not metricas:
        salida.info("No hay datos para graficar con los filtros seleccionados.")
        return
    configuraciones = []
    with panel:
        st.markdown('<div class="map-panel-section">Configurar gráfico</div>', unsafe_allow_html=True)
        tabs = st.tabs(["Gráfico 1", "Gráfico 2"])
        for i, (tab, defecto) in enumerate(zip(tabs, DEFECTOS), 1):
            with tab:
                tipo0, x0, y0 = defecto
                prefijo = f"campanas_grafico_{i}"
                tipo = st.selectbox("Tipo de gráfico", TIPOS, index=TIPOS.index(tipo0), key=f"{prefijo}_tipo")
                if tipo == TIPO_NORMALIZADO:
                    perfil = st.selectbox("Variable de producción", list(PERFILES), format_func=PERFILES.get,
                                          key=f"{prefijo}_perfil")
                    configuraciones.append((tipo, perfil))
                    continue
                x_opciones = metricas if tipo == "Histograma" else (
                    [*metricas, *dimensiones] if tipo == "Dispersión" else dimensiones
                )
                x_default = y0 if tipo == "Histograma" else x0
                x = st.selectbox("Variable X", x_opciones, format_func=etiqueta,
                                 index=x_opciones.index(x_default) if x_default in x_opciones else 0,
                                 key=f"{prefijo}_{tipo}_x")
                y = None if tipo == "Histograma" else st.selectbox(
                    "Variable Y", metricas, format_func=etiqueta, index=metricas.index(y0) if y0 in metricas else 0,
                    key=f"{prefijo}_{tipo}_y",
                )
                resumen = "Mediana"
                referencia = None
                if tipo == "Barras":
                    resumen = st.selectbox("Estadístico", ["Mediana", "Promedio", "Suma"], key=f"{prefijo}_resumen")
                    comparables = [m for m in metricas if m != y and METRICAS[m][1] and METRICAS[m][1] == METRICAS[y][1]]
                    referencia = st.selectbox(
                        "Comparar con", [None, *comparables], format_func=lambda v: etiqueta(v) if v else "Ninguna",
                        key=f"{prefijo}_{y}_referencia",
                    )
                grupos = [c for c in dimensiones if c not in {x, "TERMINACION"}]
                color = None if referencia else st.selectbox(
                    "Color por", [None, *grupos], format_func=lambda v: etiqueta(v) if v else "Sin agrupación",
                    key=f"{prefijo}_{tipo}_color",
                )
                configuraciones.append((tipo, x, y, color, resumen, referencia))
        st.caption("Cada mapa usa los pozos y colores de su gráfico.")
    perfiles = normalizar_perfiles(produccion) if any(c[0] == TIPO_NORMALIZADO for c in configuraciones) else None
    coord = posiciones_campana(coordenadas)
    yacimientos = datos[["TERMINACION", "YACIMIENTO"]].drop_duplicates("TERMINACION")
    with salida:
        for idx, configuracion in enumerate(configuraciones):
            grupos = []
            if configuracion[0] == TIPO_NORMALIZADO:
                variable = configuracion[1]
                figura = dispersar_perfiles(perfiles, variable)
                for traza in figura.data:
                    grupo = yacimientos.loc[yacimientos["TERMINACION"].eq(traza.name)]
                    asignar_colores_mapa(grupos, grupo, traza.name, traza.marker.color)
            else:
                figura = construir_grafico(datos, *configuracion, grupos_mapa=grupos)
            mapa, ubicados, total = construir_mapa(grupos, coord, limites)
            grafico_col, mapa_col = st.columns(2, gap="medium")
            grafico_col.plotly_chart(figura, width="stretch", config={"displaylogo": False},
                                     key=f"campanas_matriz_fig_{idx}")
            mapa_col.plotly_chart(mapa, width="stretch", config={"displaylogo": False, "scrollZoom": True,
                                          "modeBarButtonsToRemove": ["lasso2d", "select2d"]},
                                  key=f"campanas_matriz_mapa_{idx}")
            mapa_col.caption(f"{ubicados} de {total} pozos del gráfico con coordenadas.")
        if perfiles is not None:
            st.caption("Dispersión normalizada: mes 0 es el primer mes con gasto positivo de aceite de cada terminación.")
        st.caption(
            "Np a 12, 24 y 60 meses usa meses calendario desde el primer aceite. "
            "EUR = Np total + reserva registrada; sin reserva se muestra Np total."
        )
