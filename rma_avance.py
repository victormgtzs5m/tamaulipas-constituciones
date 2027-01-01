from collections import Counter
from datetime import date
from html import escape
from math import isfinite
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

FONDO = "#00091F"
TEXTO = "#F7FAFF"
SECUNDARIO = "#AABAD1"
CIAN = "#24D2F5"
NARANJA = "#FF8A24"
BORDE = "#1C2C49"
METRICAS_BARRA = {
    "Qoi (bpd)": "#63C384",
    "EUR 1 año (mb)": "#008AEF",
    "EUR (mb)": "#D6007B",
}
COLUMNAS_DOCUMENTO = (
    "CBL/BDL", "Permisos/Caminos", "Ficha técnica", "Base de usuario", "Rev. Dirección",
)
FONDO_PENDIENTES = "#415577"
FONDO_GRAFICOS_UTM = "rgba(65,85,119,0.24)"
ALTURA_GRAFICOS = 310
DOCUMENTO_POZOS = "Programa Perf/Term"
COLORES_YACIMIENTO = {
    "KTIA": "#FF8A24", "KTIA/KTS": "#4487FF", "JSA": "#24D2F5", "KTS": "#43D6AB",
}
COLORES_ADICIONALES = ("#C69BFF", "#FFE374", "#F58FBA")
ESTADO_POR_COLUMNA = {
    "Estatus doc.": {"COMPLETO": "rma-verde", "EN PROCESO": "rma-naranja"},
    "Perfil": {"REVISADO": "rma-verde", "PENDIENTE": "rma-naranja"},
}


def _rgb(color, defecto):
    return f"#{color.rgb[-6:]}" if color and color.type == "rgb" else defecto


def _texto(celda):
    valor = celda.value
    if valor is None:
        return ""
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, (int, float)):
        formato = celda.number_format
        if "%" in formato:
            return f"{valor:.0%}"
        if ".00" in formato:
            return f"{valor:,.2f}"
        if ".0" in formato:
            return f"{valor:,.1f}"
        return f"{valor:g}"
    return str(valor)


def _celda(celda, estilos):
    clave = celda.style_id
    if clave not in estilos:
        fuente = celda.font
        fondo = _rgb(celda.fill.fgColor, FONDO) if celda.fill.patternType else FONDO
        if fondo != FONDO:
            rojo, verde, azul = (int(fondo[i:i + 2], 16) for i in (1, 3, 5))
            if azul >= verde >= rojo:
                fondo = f"#{int(rojo * .55):02X}{int(verde * .55):02X}{int(azul * .65):02X}"
        color = _rgb(fuente.color, TEXTO)
        alineacion = celda.alignment.horizontal
        if alineacion not in {"left", "right", "center"}:
            alineacion = "left"
        estilos[clave] = (
            f"background:{fondo};color:{color};font-size:{fuente.sz or 10:g}pt;"
            f"font-weight:{700 if fuente.b else 400};text-align:{alineacion};"
            f"border:1px solid {_rgb(celda.border.bottom.color if celda.border.bottom else None, BORDE)}"
        )
    return clave, _texto(celda), celda.value


def _columnas(hoja, numeros):
    return [round(hoja.column_dimensions[get_column_letter(n)].width * 8) for n in numeros]


@st.cache_data(show_spinner=False)
def _leer_documentacion(ruta, mtime_ns, tamano, es_pozos):
    libro = load_workbook(ruta, data_only=True, keep_links=False)
    try:
        tablero = libro["Dashboard Pozos" if es_pozos else "Dashboard RMA"]
        perfiles = libro["RMA Perfiles"]
        encabezados = {}
        for celda in tablero[18][1:]:
            if not celda.value:
                break
            encabezados[celda.column] = str(celda.value).strip()
        por_nombre = {nombre: n for n, nombre in encabezados.items()}
        columnas = [n for n in encabezados
                    if not tablero.column_dimensions[get_column_letter(n)].hidden]
        col_pozo = por_nombre["Pozo"]
        col_intervencion = por_nombre.get("Intervención") or por_nombre["Yacimiento"]
        col_estatus = por_nombre["Estatus doc."]
        documentos = ((DOCUMENTO_POZOS,) + COLUMNAS_DOCUMENTO[1:]
                      if es_pozos else COLUMNAS_DOCUMENTO)
        cols_documentos = [por_nombre[nombre] for nombre in documentos]
        etiquetas = list(dict.fromkeys(_texto(c) for c in tablero[5] if c.value))[:6]
        col_corte = next(c.column for c in tablero[5] if c.value == "FECHA DE CORTE")
        estilos = {}
        registro = []
        for fila in range(19, 78):
            pozo = tablero.cell(fila, col_pozo).value
            if not pozo or not str(pozo).strip():
                if es_pozos:
                    break
                continue
            registro.append((
                str(pozo), str(tablero.cell(fila, col_intervencion).value),
                str(tablero.cell(fila, col_estatus).value),
                tuple(tablero.cell(fila, n).value == "●" for n in cols_documentos),
                [_celda(tablero.cell(fila, n), estilos) for n in columnas],
            ))
        if not registro:
            raise ValueError("No se encontraron pozos en la tabla principal.")
        meses = [c.column for c in perfiles[2][7:] if isinstance(c.value, int)]
        columnas_perfil = list(range(1, 8)) + meses
        lista_perfiles = [
            (str(fila[0].value), str(fila[2].value), str(fila[3].value),
             [_celda(fila[n - 1], estilos) for n in columnas_perfil])
            for fila in perfiles.iter_rows(min_row=3)
            if fila[0].value and fila[2].value
        ]
        return {
            "estilos": estilos, "registro": registro, "perfiles": lista_perfiles,
            "corte": _texto(tablero.cell(6, col_corte)),
            "titulo": _texto(tablero.cell(1, col_corte)),
            "subtitulo": _texto(tablero.cell(3, col_corte)),
            "leyenda": _texto(tablero.cell(17, col_corte)),
            "indicadores": etiquetas, "documentos": documentos,
            "etiqueta_intervencion": encabezados[col_intervencion],
            "encabezado": [_celda(tablero.cell(18, n), estilos) for n in columnas],
            "anchos": _columnas(tablero, columnas),
            "encabezado_perfil": [_celda(perfiles.cell(2, n), estilos) for n in columnas_perfil],
            "anchos_perfil": _columnas(perfiles, columnas_perfil[:7]) + [88] * len(meses),
            "titulos_perfil": [((_celda(perfiles["A1"], estilos)[0],
                                 "POZOS · PERFILES DE PRODUCCIÓN", None)
                                if es_pozos else _celda(perfiles["A1"], estilos), 7),
                               (_celda(perfiles["H1"], estilos), len(meses))],
        }
    finally:
        libro.close()


def _tabla(cabecera, filas, anchos, estilos, titulos=(), *, scroll_horizontal=False):
    nombres = [valor for _, valor, _ in cabecera]
    etiquetas = {
        "Permisos/Caminos": "Perm./Cam.", "Ficha técnica": "Ficha téc.",
        "Base de usuario": "Base usuario", "Rev. Dirección": "Rev. Dir.",
        "Siguiente documento": "Sig. documento", "Comentarios": "Coments.",
        "Yacimiento Productor": "Yac. productor", "Programa Perf/Term": "Prog. Perf/Term",
    }
    anchos = [
        30 if nombre == "#" else max(ancho, 16 + 7 * len(etiquetas.get(nombre, nombre)))
        + (58 if nombre == "Pozo" else 0)
        for ancho, nombre in zip(anchos, nombres)
    ]
    maximos = {
        i: max((fila[i][2] for fila in filas
                if isinstance(fila[i][2], (int, float)) and isfinite(fila[i][2])),
               default=0)
        for i, nombre in enumerate(nombres) if nombre in METRICAS_BARRA
    }

    def celdas(fila, tag):
        resultado = []
        for i, (clave, texto, valor) in enumerate(fila):
            clase = f"e{clave}"
            barra = ""
            if tag == "td":
                if nombres[i] in (*COLUMNAS_DOCUMENTO, DOCUMENTO_POZOS):
                    if texto.strip() == "●":
                        clase += " rma-documento-listo"
                    elif texto.strip() == "○":
                        clase += " rma-documento-pendiente"
                estado = ESTADO_POR_COLUMNA.get(nombres[i], {}).get(texto.strip().upper())
                if estado:
                    clase += f" {estado}"
                maximo = maximos.get(i, 0)
                if maximo > 0 and isinstance(valor, (int, float)) and isfinite(valor) and valor > 0:
                    color = METRICAS_BARRA[nombres[i]]
                    barra = (
                        f'<span class="rma-relleno" aria-hidden="true" '
                        f'style="width:{100 * valor / maximo:.2f}%;background-color:{color}"></span>'
                    )
                    clase += " rma-barra"
            seguro = escape(texto)
            visible = escape(etiquetas.get(texto, texto)) if tag == "th" else seguro
            resultado.append(
                f'<{tag} class="{clase}" title="{seguro}">{barra}'
                f'<span class="rma-linea">{visible}</span></{tag}>'
            )
        return "".join(resultado)

    css = "".join(f".rma-hoja .e{k}{{{estilo}}}" for k, estilo in estilos.items())
    if scroll_horizontal:
        ancho_tabla = f"{sum(anchos)}px"
        cols = "".join(f'<col style="width:{ancho}px">' for ancho in anchos)
        estilo_scroll = ' style="overflow-x:auto"'
    else:
        ancho_tabla = "100%"
        cols = "".join(f'<col style="width:{100 * ancho / sum(anchos):.5f}%">' for ancho in anchos)
        estilo_scroll = ""
    grupos = "".join(f'<th colspan="{n}" class="e{k}"><span class="rma-linea">{escape(valor)}</span></th>'
                     for (k, valor, _), n in titulos if n)
    encabezado = (f"<tr>{grupos}</tr>" if grupos else "") + f"<tr>{celdas(cabecera, 'th')}</tr>"
    cuerpo = "".join(f"<tr>{celdas(fila, 'td')}</tr>" for fila in filas)
    st.html(f"""
        <style>
          .rma-hoja {{background:{FONDO};border:1px solid {BORDE};border-radius:8px;}}
          .rma-hoja table {{border-collapse:collapse;table-layout:fixed;
                           font-family:Calibri,Carlito,Arial,sans-serif;}}
          .rma-hoja table th,.rma-hoja table td {{
              padding:4px 3px;line-height:18px;white-space:nowrap !important;
              border:0;border-bottom:1px solid #172742;
          }}
          .rma-hoja .rma-linea {{
              display:block;min-width:0;white-space:nowrap !important;overflow:hidden;
              text-overflow:ellipsis;overflow-wrap:normal !important;word-break:normal !important;
          }}
          .rma-hoja thead {{position:sticky;top:0;z-index:1;}}
          {css}
          .rma-hoja table tbody td,.rma-hoja table thead tr:last-child th {{
              font-size:clamp(9px,.73vw,13px);
          }}
          .rma-hoja table thead th {{
              background:#0D1931;text-align:center;vertical-align:middle;
          }}
          .rma-hoja td.rma-documento-listo {{background:#133B30;color:#00F59B;}}
          .rma-hoja td.rma-documento-pendiente {{background:{FONDO};color:#8ADEFB;}}
          .rma-hoja td.rma-barra {{position:relative;color:#F7FAFF;}}
          .rma-hoja .rma-relleno {{position:absolute;display:block;left:0;top:9%;height:82%;
                                   pointer-events:none;}}
          .rma-hoja td.rma-barra .rma-linea {{position:relative;}}
          .rma-hoja td.rma-verde {{color:#6BE9B5;background:#133B30;font-weight:700;}}
          .rma-hoja td.rma-naranja {{color:#FFBA62;background:#3A2918;font-weight:700;}}
        </style>
        <div class="rma-hoja" tabindex="0"{estilo_scroll}>
          <table style="width:{ancho_tabla}">
            <colgroup>{cols}</colgroup><thead>{encabezado}</thead><tbody>{cuerpo}</tbody>
          </table>
        </div>
    """)


def _filtro(columna, etiqueta, valores, clave):
    return set(columna.multiselect(etiqueta, sorted(set(valores)), key=clave))


def _grafico(fig, titulo, clave, *, fondo_trazado=FONDO, altura=ALTURA_GRAFICOS):
    fig.update_layout(
        title=dict(text=f"<b>{escape(titulo)}</b>", x=.5, xanchor="center",
                   xref="container", font=dict(size=16, color="#FFFFFF")),
        height=altura, paper_bgcolor=FONDO, plot_bgcolor=fondo_trazado,
        font=dict(family="Calibri, Carlito, Arial", color=TEXTO),
        margin=dict(l=12, r=16, t=42, b=18),
        legend=dict(font=dict(color="#FFFFFF"), orientation="h",
                    x=.5, xanchor="center", y=-.24),
        xaxis=dict(gridcolor=BORDE, zerolinecolor=BORDE, automargin=True,
                   tickfont=dict(color="#FFFFFF"), title_font=dict(color="#FFFFFF")),
        yaxis=dict(gridcolor=BORDE, zerolinecolor=BORDE, automargin=True,
                   tickfont=dict(color="#FFFFFF"), title_font=dict(color="#FFFFFF")),
    )
    st.plotly_chart(fig, key=clave, width="stretch", config={"displaylogo": False})


def _graficos_tablero(encabezado, filas, completos, coordenadas, limites, documentos, clave, objetivos):
    a, b, c, d = st.columns([1, .85, 1.05, 1.2], gap="small")
    with a:
        figura = go.Figure()
        for nombre, valores, color in (
            ("Completados", completos, "#6BE9B5"),
            ("Pendientes", [len(filas) - n for n in completos], FONDO_PENDIENTES),
        ):
            figura.add_bar(
                x=valores, y=documentos, orientation="h",
                name=nombre, marker_color=color,
                hovertemplate="%{y}<br>Pozos: %{x}<extra>%{fullData.name}</extra>",
            )
        figura.update_layout(barmode="stack", xaxis_title="Pozos")
        total = len(filas)
        figura.update_xaxes(range=[0, total * 1.13])
        for documento in documentos:
            figura.add_annotation(x=total, y=documento, text=f"<b>{total}</b>",
                                  xanchor="left", xshift=5, showarrow=False,
                                  font=dict(color=TEXTO, size=12))
        figura.update_yaxes(autorange="reversed")
        _grafico(figura, "Avance por documento", f"{clave}_documentos")

    conteos = Counter(r[1] for r in filas)
    yacimientos = [yac for yac in COLORES_YACIMIENTO if yac in conteos]
    adicionales = sorted(conteos.keys() - COLORES_YACIMIENTO.keys())
    yacimientos.extend(adicionales)
    colores = COLORES_YACIMIENTO | {
        yac: COLORES_ADICIONALES[i % len(COLORES_ADICIONALES)]
        for i, yac in enumerate(adicionales)
    }
    with b:
        figura = go.Figure(go.Pie(
            labels=yacimientos, values=[conteos[yac] for yac in yacimientos],
            hole=.60, sort=False, marker=dict(colors=[colores[yac] for yac in yacimientos]),
            textinfo="percent", textfont=dict(color="#FFFFFF"),
            hovertemplate="%{label}<br>Pozos: %{value} (%{percent})<extra></extra>",
        ))
        figura.add_annotation(text=str(len(filas)), x=.5, y=.5, showarrow=False,
                              font=dict(color=TEXTO, size=20))
        _grafico(figura, "Pozos por yacimiento", f"{clave}_anillo")

    columnas = {nombre: i for i, (_, nombre, _) in enumerate(encabezado)}
    with c:
        _scatter_rma(filas, columnas, yacimientos, colores, clave)
    with d:
        _mapa_rma(filas, columnas, yacimientos, colores, coordenadas, limites, clave, objetivos)


def _dato(celdas, columnas, nombre):
    indice = columnas.get(nombre)
    return celdas[indice][2] if indice is not None else None


def _numerico(valor):
    return isinstance(valor, (int, float)) and isfinite(valor)


def _selector_grafico(figura, botones):
    figura.update_layout(updatemenus=[dict(
        type="buttons", direction="right", x=.015, xanchor="left", y=.985,
        yanchor="top", buttons=botones, bgcolor="#152744", bordercolor=BORDE,
        font=dict(color="#FFFFFF", size=11),
    )])


def _scatter_rma(filas, columnas, yacimientos, colores, clave):
    figura = go.Figure()
    series = []
    opciones = [("EUR a 1 año", "EUR 1 año (mb)"), ("EUR total", "EUR (mb)")]
    for opcion, campo in opciones:
        for yac in yacimientos:
            puntos = []
            for pozo, intervencion, estado, _, celdas in filas:
                qoi = _dato(celdas, columnas, "Qoi (bpd)")
                eur = _dato(celdas, columnas, campo)
                if intervencion == yac and _numerico(qoi) and _numerico(eur):
                    puntos.append((qoi, eur, pozo, estado))
            if puntos:
                qoi, eur, pozos, estados = zip(*puntos)
                series.append(opcion)
                figura.add_scatter(
                    x=qoi, y=eur, mode="markers", name=yac, visible=opcion == opciones[0][0],
                    marker=dict(color=colores[yac], size=9, line=dict(color=FONDO, width=1)),
                    customdata=list(zip(pozos, estados)),
                    hovertemplate="<b>%{customdata[0]}</b><br>Qoi: %{x:.1f} bpd"
                                  f"<br>{opcion}: %{{y:.1f}} mb"
                                  "<br>Estatus doc.: %{customdata[1]}<extra>%{fullData.name}</extra>",
                )
    _selector_grafico(figura, [
        dict(label=opcion, method="update",
             args=[{"visible": [serie == opcion for serie in series]},
                   {"yaxis.title.text": f"{opcion} (mb)", "yaxis.autorange": True}])
        for opcion, _ in opciones
    ])
    figura.update_xaxes(title_text="Qoi (bpd)", rangemode="tozero")
    figura.update_yaxes(title_text="EUR a 1 año (mb)", rangemode="tozero")
    _grafico(figura, "Qoi vs. EUR", f"{clave}_qoi_eur",
             fondo_trazado=FONDO_GRAFICOS_UTM, altura=ALTURA_GRAFICOS)


def _clave_pozo(nombre):
    clave = re.sub(r"[^A-Z0-9]", "", str(nombre).upper())
    return clave.replace("CONSTITUCIONES", "C", 1).replace("TAMAULIPAS", "T", 1)


def _mapa_rma(filas, columnas, yacimientos, colores, coordenadas, limites, clave, objetivos):
    campos = ["POZO", "YACIMIENTO", "CIMA X UTM", "CIMA Y UTM"]
    cimas = {}
    if coordenadas is not None and set(campos).issubset(coordenadas.columns):
        for pozo, yac, x, y in coordenadas[campos].itertuples(index=False, name=None):
            if _numerico(x) and _numerico(y) and x > 0 and y > 0:
                cimas.setdefault(_clave_pozo(pozo), set()).add((str(yac).strip().upper(), x, y))

    proyectadas = {}
    campos_objetivo = ["POZO", "YACIMIENTO", "FONDO X", "FONDO Y"]
    if objetivos is not None and set(campos_objetivo).issubset(objetivos.columns):
        for pozo, yac, x, y in objetivos[campos_objetivo].itertuples(index=False, name=None):
            if _numerico(x) and _numerico(y) and x > 0 and y > 0:
                etiqueta = str(yac).strip().upper()
                proyectadas.setdefault((_clave_pozo(pozo), etiqueta), set()).add((etiqueta, x, y))
    grupos = {yac: [] for yac in yacimientos}
    faltantes = 0
    for pozo, yac, _, _, celdas in filas:
        metricas = tuple(_dato(celdas, columnas, campo)
                         for campo in ("Qoi (bpd)", "EUR 1 año (mb)", "EUR (mb)"))
        if not any(_numerico(valor) for valor in metricas):
            continue
        ubicaciones = cimas.get(_clave_pozo(pozo), set())
        productor = str(_dato(celdas, columnas, "Yacimiento Productor")).strip().upper()
        candidatas = [p for p in ubicaciones if p[0] == yac.upper()]
        if not candidatas:
            candidatas = [p for p in ubicaciones if p[0] in yac.upper().split("/")]
        if not candidatas:
            candidatas = [p for p in ubicaciones if p[0] == productor]
        if not candidatas and len({(x, y) for _, x, y in ubicaciones}) == 1:
            candidatas = sorted(ubicaciones)[:1]
        fuente = "Cima"
        if not candidatas:
            candidatas = proyectadas.get((_clave_pozo(pozo), yac.upper()), ())
            fuente = "Objetivo de localización"
        if not candidatas:
            faltantes += 1
        dibujados = set()
        for cima_yac, x, y in sorted(candidatas):
            if (x, y) not in dibujados:
                grupos[yac].append((x, y, pozo, f"{fuente} · {cima_yac}", yac, *metricas))
                dibujados.add((x, y))

    figura = go.Figure()
    for datos_limite, nombre, color, trazo in zip(
        limites, ("Campo", "Asignación"), (SECUNDARIO, "#FF7585"), ("solid", "dash")
    ):
        if {"X", "Y"}.issubset(datos_limite.columns):
            ordenados = datos_limite.sort_values("ORDEN") if "ORDEN" in datos_limite else datos_limite
            puntos = ordenados[["X", "Y"]].apply(pd.to_numeric, errors="coerce").dropna()
            if not puntos.empty:
                cerrados = pd.concat([puntos, puntos.iloc[:1]], ignore_index=True)
                figura.add_scatter(
                    x=cerrados["X"].tolist(), y=cerrados["Y"].tolist(), mode="lines",
                    name=nombre, line=dict(color=color, width=1.5, dash=trazo), hoverinfo="skip",
                )
    for grupo, valores in grupos.items():
        if valores:
            x, y, pozos, cima_yac, intervencion, qoi, eur_anual, eur_total = zip(*valores)
            figura.add_scatter(
                x=x, y=y, mode="markers", name=grupo,
                marker=dict(color=colores[grupo], size=7, line=dict(color=FONDO, width=.6)),
                customdata=list(zip(
                    pozos, cima_yac, intervencion,
                    [f"{v:.1f} bpd" if _numerico(v) else "—" for v in qoi],
                    [f"{v:.1f} mb" if _numerico(v) else "—" for v in eur_anual],
                    [f"{v:.1f} mb" if _numerico(v) else "—" for v in eur_total],
                )),
                hovertemplate="<b>%{customdata[0]}</b><br>Intervención: %{customdata[2]}"
                              "<br>Coordenada: %{customdata[1]}<br>Qoi: %{customdata[3]}"
                              "<br>EUR a 1 año: %{customdata[4]}<br>EUR total: %{customdata[5]}"
                              "<extra></extra>",
            )
    if faltantes:
        figura.add_annotation(text=f"Pozos sin coordenada: {faltantes}", xref="paper", yref="paper",
                              x=1, y=0, xanchor="right", yanchor="bottom", showarrow=False,
                              bgcolor=FONDO, font=dict(color=TEXTO))
    figura.update_layout(
        title=dict(text="<b>Mapa de localizaciones · UTM</b>" if objetivos is not None
                   else "<b>Mapa de pozos · Cima UTM</b>", x=.5, xanchor="center",
                   font=dict(size=16, color="#FFFFFF")),
        dragmode="pan", height=ALTURA_GRAFICOS,
        paper_bgcolor=FONDO, plot_bgcolor=FONDO_GRAFICOS_UTM,
        margin=dict(l=12, r=16, t=42, b=20),
        font=dict(family="Calibri, Carlito, Arial", color=TEXTO, size=11),
        legend=dict(orientation="h", x=.5, xanchor="center", y=-.24,
                    font=dict(color="#FFFFFF")),
        uirevision="rma_mapa_cima",
    )
    figura.update_xaxes(title_text="UTM X", showgrid=True, gridcolor=BORDE,
                       showline=True, linewidth=1, linecolor=BORDE, automargin=True,
                       tickfont=dict(color=TEXTO), title_font=dict(color=TEXTO))
    figura.update_yaxes(title_text="UTM Y", showgrid=True, gridcolor=BORDE,
                       showline=True, linewidth=1, linecolor=BORDE, automargin=True,
                       tickfont=dict(color=TEXTO), title_font=dict(color=TEXTO),
                       scaleanchor="x", scaleratio=1)
    st.plotly_chart(figura, key=f"{clave}_mapa", width="stretch",
                    config={"displaylogo": False, "scrollZoom": True})


def _mostrar_tablero(libro, coordenadas, limites, clave, objetivos=None):
    registros = libro["registro"]
    f1, f2, f3 = st.columns(3)
    yac = _filtro(f1, libro["etiqueta_intervencion"], (r[1] for r in registros), f"{clave}_yac")
    est = _filtro(f2, "Estatus doc.", (r[2] for r in registros), f"{clave}_est")
    pozos = _filtro(f3, "Pozo", (r[0] for r in registros), f"{clave}_pozo")
    filas = [r for r in registros if (not yac or r[1] in yac)
             and (not est or r[2] in est) and (not pozos or r[0] in pozos)]
    total = len(filas)
    completos = [sum(r[3][i] for r in filas) for i in range(5)]
    porcentajes = [f"{v / total:.0%}" if total else "—" for v in completos[2:]]
    avance = f"{sum(completos[2:]) / (3 * total):.0%}" if total else "—"
    valores = [libro["corte"], str(total), *porcentajes, avance]
    colores = [TEXTO, TEXTO, CIAN, CIAN, CIAN, NARANJA]
    tarjetas = "".join(
        f'<div><div style="color:{SECUNDARIO};font-size:10pt">{escape(etiqueta)}</div>'
        f'<div style="color:{color};font-size:18pt">{escape(valor)}</div></div>'
        for etiqueta, valor, color in zip(libro["indicadores"], valores, colores)
    )
    st.html(f"""
        <div style="background:{FONDO};color:{TEXTO};font-family:Calibri,Carlito,Arial,sans-serif;
                    font-weight:700;padding:12px 16px">
          <div style="font-size:20pt">{escape(libro['titulo'])}</div>
          <div style="color:{SECUNDARIO};font-size:11pt">{escape(libro['subtitulo'])}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));
                      gap:12px;margin-top:12px">{tarjetas}</div>
        </div>
    """)
    if not filas:
        st.info("No hay pozos con los filtros seleccionados.")
        return
    _graficos_tablero(libro["encabezado"], filas, completos, coordenadas, limites,
                      libro["documentos"], clave, objetivos)
    st.html(f'<div style="background:{FONDO};color:{SECUNDARIO};padding:8px;'
            f'font:700 10pt Calibri,Arial">{escape(libro["leyenda"])}</div>')
    _tabla(libro["encabezado"], [r[4] for r in filas], libro["anchos"], libro["estilos"])


def _mostrar_perfiles(libro, clave):
    registros = libro["perfiles"]
    f1, f2, f3 = st.columns(3)
    yac = _filtro(f1, "Yacimiento", (r[0] for r in registros), f"{clave}_perfil_yac")
    estado = _filtro(f2, "Perfil", (r[2] for r in registros), f"{clave}_perfil_estado")
    pozos = _filtro(f3, "Pozo", (r[1] for r in registros), f"{clave}_perfil_pozo")
    filas = [r[3] for r in registros if (not yac or r[0] in yac)
             and (not estado or r[2] in estado) and (not pozos or r[1] in pozos)]
    if not filas:
        st.info("No hay perfiles con los filtros seleccionados.")
        return
    _tabla(libro["encabezado_perfil"], filas, libro["anchos_perfil"],
           libro["estilos"], libro["titulos_perfil"], scroll_horizontal=True)


def _abrir_tablero(archivo, es_pozos):
    try:
        info = archivo.stat()
        return _leer_documentacion(str(archivo), info.st_mtime_ns, info.st_size, es_pozos)
    except FileNotFoundError:
        st.warning(f"Agrega {archivo.name} junto a app.py para consultar este tablero.")
    except (KeyError, OSError, ValueError) as error:
        st.error(f"No se pudo leer {archivo.name}. {error}")
    return None


def mostrar_documentacion(ruta, coordenadas, limites, objetivos):
    with st.container(key="avance_rma_hoja"):
        st.html(f"""
            <style>
              [data-testid="stMain"]:has(.st-key-avance_rma_hoja),
              .st-key-avance_rma_hoja {{background-color:{FONDO};color:{TEXTO};}}
              .st-key-avance_rma_hoja [data-testid="stWidgetLabel"] p,
              .st-key-avance_rma_hoja [role="tab"] p {{color:{TEXTO};}}
              .st-key-avance_rma_hoja [role="tab"][aria-selected="true"] p {{color:{CIAN};}}
              .st-key-avance_rma_hoja [data-testid="stMultiSelect"] [data-baseweb="select"] > div {{
                  background-color:#07132D;color:{TEXTO};border-color:{BORDE};
              }}
              .st-key-avance_rma_hoja [data-testid="stMultiSelect"] input {{color:{TEXTO};}}
              .st-key-avance_rma_hoja .updatemenu-item-rect {{fill:#152744 !important;}}
              .st-key-avance_rma_hoja .updatemenu-item-rect[style*="244, 250, 255"],
              .st-key-avance_rma_hoja .updatemenu-button:hover .updatemenu-item-rect {{
                  fill:#315784 !important;
              }}
              .st-key-avance_rma_hoja .updatemenu-item-text {{fill:#FFFFFF !important;}}
            </style>
        """)
        pozos, perfiles_pozos, rma, perfiles_rma = st.tabs(
            ["Dashboard Pozos", "Pozos Perfiles", "Dashboard RMA", "RMA Perfiles"]
        )
        with pozos:
            libro_pozos = _abrir_tablero(ruta / "Pozos_Dashboard.xlsx", True)
            if libro_pozos is not None:
                _mostrar_tablero(libro_pozos, coordenadas, limites, "pozos", objetivos)
        with perfiles_pozos:
            if libro_pozos is not None:
                _mostrar_perfiles(libro_pozos, "pozos")
        with rma:
            libro_rma = _abrir_tablero(ruta / "RMA_Dashboard.xlsx", False)
            if libro_rma is not None:
                _mostrar_tablero(libro_rma, coordenadas, limites, "rma")
        with perfiles_rma:
            if libro_rma is not None:
                _mostrar_perfiles(libro_rma, "rma")
