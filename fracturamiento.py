"""Estadistica de fracturamientos y seguimiento de produccion por terminacion."""
from colorsys import hsv_to_rgb
from contextlib import closing
from html import escape
from itertools import combinations
from pathlib import Path
import re
import sqlite3
import unicodedata

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from screening_pozos import aplicar_formato_screening
from waterflood_dashboard import locations


VERSION_FRAC = 12


VARIABLES = {
    "Qoi (bpd)": "Inicio",
    "Inclinación (°)": "Yacimiento",
    "Intervalos disparados": "Yacimiento",
    "Permeabilidad (mD)": "Yacimiento",
    "Porosidad (%)": "Yacimiento",
    "Gel (m³)": "Prueba",
    "Gasto de prueba (bpm)": "Prueba",
    "Presión máxima de prueba (psi)": "Prueba",
    "Gradiente de fractura (psi/ft)": "Prueba",
    "Presión máxima de tratamiento (psi)": "Tratamiento",
    "Fluido fracturante (m³)": "Tratamiento",
    "Ácido CSA (m³)": "Tratamiento",
    "N₂ energizado (m³)": "Tratamiento",
    "N₂ desplazamiento (m³)": "Tratamiento",
    "Gasto en fondo (bpm)": "Tratamiento",
    "Longitud de fractura (m)": "Geometría",
    "Ancho promedio (in)": "Geometría",
    "Altura de fractura (m)": "Geometría",
    "Conductividad (mD·ft)": "Geometría",
    "FCD": "Geometría",
}
ALIASES = dict(zip([
    "qoi bpd", "inclinacion en el yacimiento productor", "no de intervalos disparados",
    "perm md", "porosidad", "volumen gel m3", "gasto promedio bpm",
    "presion maxima prueba psi", "gradiente de fractura psi ft",
    "presion maxima tratamiento psi", "volumen f fracturante m3", "acido csa m3",
    "energizado n2 m3", "desplaz n2 m3", "gasto promedio en fondo bpm",
    "long frac m", "ancho promedio in", "altura de fractura m",
    "conductividad promedio md ft", "fcd",
], VARIABLES))


def header(value):
    plain = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", plain.lower()))


def excel_frac(path):
    raw = pd.read_excel(path, sheet_name="Frac")
    columns = []
    pressure_count = 0
    for name in raw.columns:
        normalized = header(name)
        if normalized == "presion maxima psi":
            pressure_count += 1
            name = "Presion maxima prueba (psi)" if pressure_count == 1 else "Presion maxima tratamiento (psi)"
        if normalized == "terminacion":
            name = "Terminacion" if not columns else "Tubular de terminacion"
        columns.append(str(name).strip())
    raw.columns = columns
    return raw


@st.cache_data(show_spinner=False, max_entries=4)
def cargar_frac(ruta_db, revision_db, ruta_excel, revision_excel):
    with closing(sqlite3.connect(Path(ruta_db).resolve().as_uri() + "?mode=ro", uri=True)) as con:
        existe = con.execute("SELECT 1 FROM sqlite_master WHERE lower(name)='frac' AND type IN ('table','view')").fetchone()
        if existe:
            return pd.read_sql_query('SELECT * FROM "Frac"', con), "SQLite · Frac"
    if revision_excel is not None:
        try:
            return excel_frac(ruta_excel), "Base.xlsx · Frac"
        except ValueError as exc:
            if "Worksheet named" not in str(exc):
                raise
    return pd.DataFrame(), ""


def identifiers(values):
    return values.astype("string").str.upper().str.replace(r"\s+", "", regex=True)


def preparar_eventos(raw):
    columns = {}
    for original in raw.columns:
        name = header(original)
        if name in {"terminacion", "yac", "yacimiento", "ano", "pozo", "fecha de operacion",
                    "tipo de estimulacion", "cima m", "base m"}:
            columns.setdefault("yac" if name == "yacimiento" else name, raw[original])
        if name == "presion maxima psi":
            name = ("presion maxima prueba psi" if "\n" in original and
                    "presion maxima prueba psi" not in columns else "presion maxima tratamiento psi")
            if header(original).endswith("psi 1"):
                name = "presion maxima tratamiento psi"
        if name in ALIASES:
            columns.setdefault(name, raw[original])

    mandatory = {"terminacion", "yac"}
    if not mandatory.issubset(columns):
        raise ValueError("Frac requiere las columnas Terminacion y Yac (o Yacimiento).")
    rows = pd.DataFrame(index=raw.index)
    rows["TERMINACION"] = identifiers(columns["terminacion"])
    rows["YACIMIENTO"] = identifiers(columns["yac"])
    rows["Pozo"] = columns.get("pozo", rows.TERMINACION)
    rows["Estimulación"] = columns.get("tipo de estimulacion", "")
    rows["Año"] = pd.to_numeric(columns.get("ano", pd.Series(index=raw.index, dtype=float)), errors="coerce")
    rows["Fecha de operación"] = pd.to_datetime(
        columns.get("fecha de operacion", pd.Series(index=raw.index, dtype="object")), format="mixed", errors="coerce")
    for depth, label in [("cima m", "Cima (m)"), ("base m", "Base (m)")]:
        rows[label] = pd.to_numeric(columns.get(depth, pd.Series(index=raw.index, dtype=float)), errors="coerce")
    for name, label in ALIASES.items():
        values = pd.to_numeric(columns.get(name, pd.Series(index=raw.index, dtype=float)), errors="coerce")
        rows[label] = values.where(np.isfinite(values) & values.ge(0))

    rows = rows.dropna(subset=["TERMINACION", "YACIMIENTO"])
    rows = rows.loc[rows.TERMINACION.ne("") & rows.YACIMIENTO.ne("")].copy()
    rows["Año"] = rows["Año"].fillna(rows["Fecha de operación"].dt.year).astype("Int64")
    campaign = ["TERMINACION", "YACIMIENTO", "Año"]
    dates = rows.groupby(campaign, dropna=False)["Fecha de operación"]
    rows["Fecha de operación"] = rows["Fecha de operación"].fillna(dates.transform("min").where(dates.transform("nunique").eq(1)))
    by_event = rows.groupby(campaign + ["Fecha de operación"], dropna=False, sort=False)
    events = by_event.agg({"Pozo": "first", "Estimulación": "first", **dict.fromkeys(VARIABLES, "median")})
    events["Filas Frac"] = by_event.size()
    return events.reset_index(), rows


def preparar_historia(raw, calculate):
    source = raw[["TERMINACION", "YACIMIENTO", "FECHA", "ACEITE", "AGUA", "GAS", "INJ", "DIAS"]].copy()
    source["TERMINACION"] = identifiers(source.TERMINACION)
    source["YACIMIENTO"] = identifiers(source.YACIMIENTO)
    source["FECHA"] = pd.to_datetime(source.FECHA, errors="coerce").dt.to_period("M").dt.to_timestamp()
    source = source.dropna(subset=["TERMINACION", "YACIMIENTO", "FECHA"])
    keys = ["TERMINACION", "YACIMIENTO", "FECHA"]
    volumes = ["ACEITE", "AGUA", "GAS", "INJ"]
    source[volumes + ["DIAS"]] = source[volumes + ["DIAS"]].apply(pd.to_numeric, errors="coerce")
    source[volumes] = source[volumes].where(np.isfinite(source[volumes]) & source[volumes].ge(0))
    source = source.drop_duplicates()
    ambiguous = source.duplicated(keys, keep=False)
    months_excluded = int(source.loc[ambiguous, keys].drop_duplicates().shape[0])
    source = source.loc[~ambiguous]
    history = calculate(source)
    for raw_column, rate, volume in [("ACEITE", "Qo (bpd)", "Aceite (bl)"), ("AGUA", "Qw (bpd)", "Agua (bl)")]:
        missing = source.set_index(keys)[raw_column].isna()
        valid_days = source.set_index(keys).DIAS.gt(0)
        index = pd.MultiIndex.from_frame(history[keys])
        invalid = missing.reindex(index).to_numpy()
        history.loc[invalid, volume] = np.nan
        history.loc[invalid | ~valid_days.reindex(index).to_numpy(), rate] = np.nan
    return history[keys + ["Aceite (bl)", "Agua (bl)", "Qo (bpd)", "Qw (bpd)"]], months_excluded


@st.cache_data(show_spinner="Cruzando fracturamientos con producción…", max_entries=4)
def analizar(db_version, frac, _raw, _calculate):
    events, rows = preparar_eventos(frac)
    raw = _raw()
    ids = set(events.TERMINACION)
    limits = raw.assign(YACIMIENTO=identifiers(raw.YACIMIENTO)).groupby("YACIMIENTO").FECHA.max()
    history, ambiguous = preparar_historia(raw.loc[identifiers(raw.TERMINACION).isin(ids)], _calculate)
    groups = dict(tuple(history.groupby(["TERMINACION", "YACIMIENTO"], sort=False)))
    for key, sample in events.groupby(["TERMINACION", "YACIMIENTO"], sort=False):
        h = groups.get(key)
        for i, row in sample.iterrows():
            date = row["Fecha de operación"]
            events.loc[i, "Cruce"] = "Sin producción vinculada" if h is None else "Vinculada"
            if h is None:
                continue
            events.loc[i, "Np histórica (mbl)"] = h["Aceite (bl)"].sum(min_count=1) / 1000
            if pd.isna(date):
                continue
            month = date.to_period("M").to_timestamp()
            pre = h.loc[h.FECHA.between(month - pd.DateOffset(months=6), month, inclusive="left")]
            later = sample.loc[sample["Fecha de operación"].gt(date), "Fecha de operación"].min()
            limit = limits.loc[key[1]].to_period("M").to_timestamp()
            if pd.notna(later):
                limit = min(limit, later.to_period("M").to_timestamp() - pd.offsets.MonthBegin())
            events.loc[i, "Meses pre con dato"] = pre["Aceite (bl)"].count()
            events.loc[i, "Qo mediana pre 6 m (bpd)"] = pre["Qo (bpd)"].median()
            for horizon in (6, 12, 24, 60):
                last = month + pd.DateOffset(months=horizon)
                post = h.loc[h.FECHA.gt(month) & h.FECHA.le(last) & h.FECHA.le(limit)]
                count = post["Aceite (bl)"].count()
                events.loc[i, f"Meses con dato {horizon} m"] = count
                if last <= limit and count == horizon:
                    events.loc[i, f"Np {horizon} m (mbl)"] = post["Aceite (bl)"].sum() / 1000
                    if horizon == 6:
                        events.loc[i, "Qo mediana post 6 m (bpd)"] = post["Qo (bpd)"].median()
                        paired = post.dropna(subset=["Aceite (bl)", "Agua (bl)"])
                        oil, water = paired[["Aceite (bl)", "Agua (bl)"]].sum()
                        if len(paired) == horizon and oil + water > 0:
                            events.loc[i, "Corte de agua post 6 m (%)"] = 100 * water / (oil + water)
    for name in ["Np histórica (mbl)", "Qo mediana pre 6 m (bpd)", "Qo mediana post 6 m (bpd)",
                 "Corte de agua post 6 m (%)"] + [f"Np {i} m (mbl)" for i in (6, 12, 24, 60)]:
        if name not in events:
            events[name] = np.nan
    return events, rows, history, ambiguous


def cohort(events, target):
    eligible = events.loc[events[target].notna()].sort_values("Fecha de operación")
    result = eligible.drop_duplicates(["TERMINACION", "YACIMIENTO"]).copy()
    group = result.groupby("YACIMIENTO")[target]
    result["Mediana del yacimiento"] = group.transform("median")
    result["P25 del yacimiento"] = group.transform("quantile", q=.25)
    result["N del yacimiento"] = group.transform("size")
    result["Diagnóstico Np"] = np.select(
        [result["N del yacimiento"].lt(5), result[target].le(result["P25 del yacimiento"])],
        ["Muestra menor de 5", "Np baja (≤ P25)"], default="Por encima de P25",
    )
    return result


def relations(sample, target):
    result = []
    for yac, group in sample.groupby("YACIMIENTO"):
        for name, family in VARIABLES.items():
            pair = group[[name, target]].dropna() if name != target else pd.DataFrame()
            if len(pair) < 5 or pair[name].nunique() < 2 or pair[target].nunique() < 2:
                continue
            low = group.loc[group["Diagnóstico Np"].eq("Np baja (≤ P25)"), name].dropna()
            other = group.loc[group["Diagnóstico Np"].eq("Por encima de P25"), name].dropna()
            result.append({"Yacimiento": yac, "Variable": name, "Grupo": family, "n": len(pair),
                           "Spearman ρ": pair[name].corr(pair[target], method="spearman"),
                           "n Np baja": len(low), "Mediana Np baja": low.median() if len(low) >= 3 else np.nan,
                           "n resto": len(other), "Mediana resto": other.median() if len(other) >= 3 else np.nan})
    if not result:
        return pd.DataFrame()
    return pd.DataFrame(result).sort_values("Spearman ρ", key=lambda x: x.abs(), ascending=False)


def correlaciones_pares(data, variables):
    values = data[list(variables)]
    present = values.notna().astype(int)
    return values.corr(method="spearman", min_periods=5), present.T @ present


def pares_lineales(data, variables, minimo=8):
    ranks = []
    for x, y in combinations(variables, 2):
        pair = data[["YACIMIENTO", x, y]].dropna(subset=[x, y])
        groups = pair.groupby("YACIMIENTO")
        size = groups[x].transform("size")
        pair = pair.loc[size.ge(3)]
        groups = pair.groupby("YACIMIENTO")
        degrees = len(pair) - groups.ngroups
        if len(pair) < minimo or degrees < 3:
            continue
        centered = pair[[x, y]] - groups[[x, y]].transform("mean")
        if centered[x].nunique() < 2 or centered[y].nunique() < 2:
            continue
        r = centered[x].corr(centered[y])
        if not np.isfinite(r):
            continue
        adjusted = 1 - (1 - r * r) * degrees / (degrees - 1)
        ranks.append({"Variable X": x, "Variable Y": y, "n": len(pair), "Yacimientos": groups.ngroups,
                      "Pearson r": r, "R² ajustado": adjusted})
    return pd.DataFrame(ranks).sort_values(["R² ajustado", "n"], ascending=False) if ranks else pd.DataFrame()


def mostrar_rendimiento(data, target, coord, boundary):
    extras = [target, "Np histórica (mbl)", "Qo mediana pre 6 m (bpd)", "Qo mediana post 6 m (bpd)",
              "Corte de agua post 6 m (%)"]
    universe = [name for name in [*VARIABLES, *extras] if data[name].notna().any()]
    st.markdown("#### Cruces con mayor relación lineal")
    yacs = sorted(data.YACIMIENTO.unique())
    reservoir_colors = {"JSA": "#009CC5", "KTIA": "#7852F5", "KTS": "#EA3999"}
    fallback = ["#0DAB75", "#F07829", "#376CE7"]
    colors = {yac: reservoir_colors.get(yac, fallback[i % len(fallback)]) for i, yac in enumerate(yacs)}
    scope, focus = st.columns(2)
    yac = scope.selectbox("Ámbito del ranking", ["Dentro de los yacimientos filtrados", *yacs],
                          key="frac_lineal_yac", bind="query-params")
    variable = focus.selectbox("Enfocar en una variable", ["Todas", *universe],
                               key="frac_lineal_variable", bind="query-params")
    sample = data.loc[data.YACIMIENTO.eq(yac)] if yac in yacs else data
    ranking = pares_lineales(sample, universe)
    if not ranking.empty and variable != "Todas":
        ranking = ranking.loc[ranking["Variable X"].eq(variable) | ranking["Variable Y"].eq(variable)]
    if ranking.empty:
        st.info("No hay pares con al menos 8 terminaciones y variación suficiente en esta selección.")
        return
    st.caption("Orden por R² ajustado. Pearson r indica la dirección de la relación. "
               "Al combinar yacimientos se restan sus medias para puntuar la relación dentro de cada uno. "
               "Cada par requiere al menos 8 terminaciones en total y 3 por yacimiento incluido.")
    legend = " &nbsp; ".join(
        f'<span style="color:{colors[name]}">&#9473;</span> {escape(str(name))}'
        for name in sorted(sample.YACIMIENTO.unique())
    )
    st.markdown(legend, unsafe_allow_html=True)
    panels = list(ranking.head(18).itertuples(index=False, name=None))
    st.caption("El color representa X en el scatter y en el mapa. El tama\u00f1o de la burbuja representa Y. "
               "Las rectas punteadas se distinguen por yacimiento.")
    for x, y, count, _, r, adjusted in panels:
        scatter_panel, map_panel = st.columns([1, 1], gap="medium")
        pair = sample.dropna(subset=[x, y])
        pair = pair.loc[pair.groupby("YACIMIENTO")[x].transform("size").ge(3)]
        color_scale = dict(colorscale="Turbo", cmin=sample[x].min(), cmax=sample[x].max())
        size_limits = (sample[y].min(), sample[y].max())
        fig = go.Figure()
        for name, group in pair.groupby("YACIMIENTO"):
            color = colors[name]
            fig.add_scatter(
                x=group[x], y=group[y], mode="markers", name=str(name),
                marker=dict(size=9, symbol="circle", color=group[x], opacity=.9,
                            line=dict(width=1, color="white"), **color_scale),
                customdata=group[["TERMINACION", "Año"]].to_numpy(),
                hovertemplate="<b>%{customdata[0]}</b><br>Campaña %{customdata[1]}<br>"
                              + x + ": %{x:,.3g}<br>" + y + ": %{y:,.3g}<extra>" + str(name) + "</extra>",
            )
            if group[x].nunique() >= 2:
                vx = group[x].to_numpy(dtype=float)
                vy = group[y].to_numpy(dtype=float)
                middle = vx.mean()
                slope = np.dot(vx - middle, vy - vy.mean()) / np.square(vx - middle).sum()
                interval = np.array([vx.min(), vx.max()])
                fig.add_scatter(x=interval, y=vy.mean() + slope * (interval - middle), mode="lines",
                                line=dict(color=color, dash="dot", width=2), opacity=.75, hoverinfo="skip", showlegend=False)
        fig.data = tuple(sorted(fig.data, key=lambda trace: trace.mode != "lines"))
        metrics = f"r {r:+.2f} &nbsp;\u00b7&nbsp; R\u00b2 aj. {adjusted:.2f} &nbsp;\u00b7&nbsp; n {count}"
        aplicar_formato_screening(fig, metrics)
        fig.update_layout(title=dict(y=.97, yref="container", yanchor="top",
                                     font=dict(size=14, family="Arial", color="#253251")),
                          height=320, showlegend=False, margin=dict(l=65, r=16, t=42, b=59),
                          plot_bgcolor="#F3F6FC", hoverlabel=dict(bgcolor="#17243C", font_color="#FFFFFF"))
        axis_style = dict(title_font=dict(size=12, color="#253251"), tickfont=dict(size=11, color="#475569"),
                          nticks=5, gridcolor="#DDE5F2", linecolor="#92A3BD", linewidth=1, mirror=False)
        fig.update_xaxes(title=x, **axis_style)
        fig.update_yaxes(title=y, **axis_style)
        scatter_panel.plotly_chart(fig, width="stretch", key=f"frac_lineal_{x}_{y}", config={"displaylogo": False})
        with map_panel:
            mapa(pair, coord, boundary, target, pair=(x, y), color_scale=color_scale, size_limits=size_limits)

    with st.expander("Ranking completo de pares"):
        st.dataframe(ranking, hide_index=True, width="stretch",
                     column_config={name: st.column_config.NumberColumn(format="%.3f")
                                    for name in ["Pearson r", "R² ajustado"]})
        st.caption("Las rectas son descriptivas y se limitan al rango medido de cada yacimiento. "
                   "Un R² alto puede reflejar que dos variables comparten el mismo cálculo o miden fenómenos cercanos.")


def mostrar_correlaciones(data, target):
    extras = [target, "Np histórica (mbl)", "Qo mediana pre 6 m (bpd)", "Qo mediana post 6 m (bpd)",
              "Corte de agua post 6 m (%)"]
    universe = [name for name in [*extras, *VARIABLES] if data[name].notna().any()]
    if len(universe) < 2:
        return
    with st.expander("Correlaciones de todas las variables"):
        group = st.selectbox("Yacimiento de la matriz de correlaciones",
                             ["Todos los filtrados", *sorted(data.YACIMIENTO.unique())],
                             key="frac_yac_correlacion")
        selected = data if group == "Todos los filtrados" else data.loc[data.YACIMIENTO.eq(group)]
        rho, counts = correlaciones_pares(selected, universe)
        fig = go.Figure(go.Heatmap(
            z=rho.to_numpy(), x=universe, y=universe, customdata=counts.to_numpy(),
            zmin=-1, zmax=1, colorscale="RdBu", colorbar=dict(title="Spearman ρ"),
            hovertemplate="%{y} vs %{x}<br>ρ: %{z:.2f} · n: %{customdata}<extra></extra>",
        ))
        fig.update_yaxes(autorange="reversed", tickfont_size=10)
        fig.update_xaxes(side="bottom", tickangle=-45, tickfont_size=10)
        fig.update_layout(template="plotly_white", height=max(510, 24 * len(universe) + 215),
                          margin=dict(l=180, r=35, t=15, b=170))
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
        st.caption("Spearman se muestra desde cinco pares válidos con variación. Los recuadros vacíos indican que no puede estimarse. "
                   "La vista conjunta puede reflejar diferencias entre yacimientos; selecciona uno para contrastar.")


def mostrar_estadistica(filtered):
    coverage = filtered.groupby("YACIMIENTO")[list(VARIABLES)].count().T
    yacimientos = sorted(filtered.YACIMIENTO.unique())
    for index, variable in enumerate(VARIABLES):
        hue = (index * .618034 + .52) % 1
        palette = {}
        for i, yac in enumerate(yacimientos):
            rgb = hsv_to_rgb((hue + i * .09) % 1, .88, .92)
            channels = ", ".join(str(round(channel * 255)) for channel in rgb)
            palette[yac] = f"rgb({channels})"
        values = filtered.dropna(subset=[variable])
        if values.empty:
            st.markdown(f"**{variable}**")
            st.caption("Sin observaciones con los filtros actuales.")
            continue
        fig = make_subplots(rows=1, cols=2)
        for yac, group in values.groupby("YACIMIENTO"):
            name = f"{yac} (n={len(group)})"
            fig.add_trace(go.Histogram(x=group[variable], histnorm="percent", name=name, legendgroup=yac,
                                       marker=dict(color=palette[yac], line=dict(color="#263446", width=1)),
                                       opacity=.52, bingroup="frac"), row=1, col=1)
            color = palette[yac]
            fill = f"rgba({color[4:-1]}, 0.40)"
            fig.add_trace(go.Box(x=group[variable], name=name, legendgroup=yac, showlegend=False,
                                 orientation="h", boxpoints="all", jitter=.35,
                                 fillcolor=fill, line=dict(color=color, width=2),
                                 marker=dict(color=color, size=6),
                                 customdata=group.TERMINACION, hovertemplate="%{customdata}<br>%{x:.2f}<extra></extra>"),
                          row=1, col=2)
        fig.update_layout(barmode="overlay")
        fig.update_xaxes(title=variable)
        fig.update_yaxes(title="% de observaciones", row=1, col=1)
        limits = values[variable].quantile([.10, .50, .90]).rename_axis("percentile").reset_index(name="value")
        for i, (value, percentiles) in enumerate(limits.groupby("value", sort=True)):
            labels = " / ".join(f"P{p * 100:.0f}" for p in percentiles.percentile)
            fig.add_vline(x=value, row=1, col=1, line=dict(color="#e66a00", dash="dash", width=2))
            fig.add_annotation(
                x=value, y=.89 - .14 * i, yref="y domain",
                text=f"{labels}: {value:,.3g}", showarrow=False,
                bgcolor="#fff5d6", bordercolor="#c58035", borderwidth=1, borderpad=3,
                font=dict(size=11, color="#262626"), row=1, col=1,
            )
        aplicar_formato_screening(fig, variable)
        fig.update_layout(height=365, title_y=.98, title_yref="container", title_yanchor="top",
                          margin_t=108, plot_bgcolor="#eaeaea", bargap=.02)
        fig.update_xaxes(gridcolor="white")
        fig.update_yaxes(gridcolor="white")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
        with st.expander(f"Resumen estadístico · {variable}"):
            stats = values.groupby("YACIMIENTO")[variable].describe(percentiles=[.25, .5, .75])
            st.dataframe(stats.rename(columns={"count": "n", "mean": "Media", "std": "Desv. estándar",
                                                "min": "Mínimo", "50%": "Mediana", "max": "Máximo"}), width="stretch")
    with st.expander("Cobertura de variables"):
        st.dataframe(coverage, width="stretch")


def chart(fig, title, height=470, *, key=None):
    aplicar_formato_screening(fig, title)
    fig.update_layout(height=height, title_y=.98, title_yref="container", title_yanchor="top", margin_t=108)
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


def mapa(sample, coord, boundary, target, *, pair=None, color_scale=None, size_limits=None):
    pieces = [locations(coord, group.TERMINACION.tolist(), yac)
              for yac, group in sample.groupby("YACIMIENTO")]
    positions = pd.concat(pieces, ignore_index=True)[["TERMINACION", "YACIMIENTO", "X", "Y"]]
    d = sample.merge(positions, on=["TERMINACION", "YACIMIENTO"], how="left")
    d = d.dropna(subset=["X", "Y"])
    if d.empty:
        st.info("No hay coordenadas para las terminaciones filtradas.")
        return
    colors = {"Np baja (≤ P25)": "#bd5836", "Por encima de P25": "#148875",
              "Muestra menor de 5": "#7667ac", "Sin Np comparable": "#77869a"}
    fig = go.Figure()
    if {"X", "Y"}.issubset(boundary):
        border = boundary.sort_values("ORDEN") if "ORDEN" in boundary else boundary
        border = pd.concat([border, border.head(1)])
        fig.add_scatter(x=border.X, y=border.Y, mode="lines", name="Contorno",
                        line=dict(color="#8798aa", width=1.2), hoverinfo="skip")
    if pair is None:
        upper = max(d[target].max() if d[target].notna().any() else 0, 1)
        for label, g in d.groupby("Diagnóstico Np", sort=False):
            size = 9 + 24 * np.sqrt(g[target].fillna(0).clip(lower=0) / upper)
            fig.add_scatter(x=g.X, y=g.Y, mode="markers", name=label, text=g.TERMINACION,
                            customdata=g[["YACIMIENTO", target]].to_numpy(),
                            marker=dict(size=size, color=colors[label], opacity=.8, line=dict(color="white", width=1)),
                            hovertemplate="<b>%{text}</b><br>%{customdata[0]}<br>" + target + ": %{customdata[1]:,.1f}<extra></extra>")
    else:
        x_var, y_var = pair
        variables = list(dict.fromkeys([x_var, y_var, target]))
        hover = "<b>%{text}</b><br>Yacimiento: %{customdata[0]}"
        for index, variable in enumerate(variables, start=1):
            hover += f"<br>{variable}: %{{customdata[{index}]}}"
        hover_values = d[variables].apply(lambda column: column.map(
            lambda value: f"{value:,.3g}" if pd.notna(value) else "Sin dato"
        ))
        hover_values.insert(0, "YACIMIENTO", d.YACIMIENTO)
        lower, upper = size_limits
        ratio = (d[y_var] - lower) / (upper - lower)
        size = np.sqrt(8**2 + ratio.clip(0, 1) * (34**2 - 8**2))
        fig.add_scatter(
            x=d.X, y=d.Y, mode="markers", text=d.TERMINACION,
            customdata=hover_values.to_numpy(),
            marker=dict(size=size, color=d[x_var], symbol="circle", opacity=.9,
                        line=dict(color="white", width=1), showscale=True,
                        colorbar=dict(thickness=12, len=.9, tickfont=dict(size=10), tickformat=",.3g"),
                        **color_scale),
            hovertemplate=hover + "<extra></extra>",
        )
        x_margin = max(d.X.max() - d.X.min(), 150) * .15
        y_margin = max(d.Y.max() - d.Y.min(), 150) * .15
        fig.update_xaxes(range=[d.X.min() - x_margin, d.X.max() + x_margin])
        fig.update_yaxes(range=[d.Y.min() - y_margin, d.Y.max() + y_margin])
        fig.update_layout(dragmode="pan")
    fig.update_xaxes(title="UTM X (m)")
    fig.update_yaxes(title="UTM Y (m)", scaleanchor="x", scaleratio=1)
    if pair is None:
        chart(fig, "Distribuci\u00f3n espacial del desempe\u00f1o", 660)
    else:
        aplicar_formato_screening(fig, f"Color: {x_var} \u00b7 Tama\u00f1o: {y_var}")
        fig.update_layout(height=320, title_y=.97, title_yref="container", title_yanchor="top",
                          title_font_size=14, showlegend=False, margin=dict(l=65, r=62, t=42, b=59))
        fig.update_xaxes(tickfont_size=10, title_font_size=12, nticks=4, tickformat=",.0f")
        fig.update_yaxes(tickfont_size=10, title_font_size=12, nticks=4, tickformat=",.0f")
        st.plotly_chart(fig, width="stretch", key=f"frac_mapa_par_{pair[0]}_{pair[1]}",
                        config=dict(displaylogo=False, scrollZoom=True))
    st.caption(f"Coordenadas de fondo, con cima como respaldo · {len(d)} de {len(sample)} terminaciones en el mapa.")


def mostrar(events, rows, history, ambiguous, coord, boundary, source, comparative_plot):
    st.markdown("<div class='section-title'>Fracturamiento</div>", unsafe_allow_html=True)
    if events.empty:
        st.info("No hay registros válidos de Frac.")
        return
    reservoir, campaign, horizon = st.columns([1.3, 1.3, 1])
    reservoirs = sorted(events.YACIMIENTO.unique())
    years = sorted(events["Año"].dropna().astype(int).unique())
    yacs = reservoir.multiselect("Yacimientos", reservoirs, default=reservoirs, key="frac_yacs", bind="query-params")
    selected_years = campaign.multiselect("Campañas", years, placeholder="Todos los años", key="frac_campaigns", bind="query-params")
    months = horizon.selectbox("Ventana de recuperación", [6, 12, 24, 60], index=1, format_func=lambda m: f"{m} meses",
                               key="frac_horizon", bind="query-params")
    target = f"Np {months} m (mbl)"
    filtered = events.loc[events.YACIMIENTO.isin(yacs)]
    if selected_years:
        filtered = filtered.loc[filtered["Año"].isin(selected_years)]
    if filtered.empty:
        st.info("No hay tratamientos con estos filtros.")
        return
    comparison = cohort(filtered, target)
    charted = filtered.drop_duplicates(["TERMINACION", "YACIMIENTO"])
    charted = pd.concat([comparison, charted.merge(comparison[["TERMINACION", "YACIMIENTO"]],
                        on=["TERMINACION", "YACIMIENTO"], how="left", indicator=True)
                        .loc[lambda x: x._merge.eq("left_only")].drop(columns="_merge")], ignore_index=True)
    charted["Diagnóstico Np"] = charted["Diagnóstico Np"].fillna("Sin Np comparable")
    low = comparison.loc[comparison["Diagnóstico Np"].eq("Np baja (≤ P25)")]
    totals = st.columns(4)
    for col, title, value in zip(totals, ["Registros Frac", "Terminaciones", "Con Np comparable", "Np baja"],
                                 [int(filtered["Filas Frac"].sum()), len(charted), len(comparison), len(low)]):
        col.metric(title, value)
    st.caption("Np posterior desde el primer mes completo tras la operación. La ventana exige todos los meses con volumen registrado "
               "y se corta antes de un nuevo evento fechado. Np baja = P25 o menos dentro del yacimiento filtrado, con al menos 5 terminaciones.")
    view = st.radio("Vista", ["Rendimiento", "Estadística de fractura", "Mapa", "Detalle por pozo"],
                    horizontal=True, key="frac_vista", bind="query-params")
    if view == "Rendimiento":
        mostrar_rendimiento(charted, target, coord, boundary)
        mostrar_correlaciones(charted, target)
        if not comparison.empty:
            fig = px.box(comparison, x="YACIMIENTO", y=target, color="YACIMIENTO", points="all",
                         hover_data=["TERMINACION", "Año", "Qoi (bpd)"], labels={"YACIMIENTO": "Yacimiento"})
            chart(fig, "Recuperación a plazo comparable")
            st.markdown("#### Variables asociadas a Np dentro de cada yacimiento")
            ranked = relations(comparison, target)
            if ranked.empty:
                st.info("Se requieren al menos cinco pares válidos con variación para calcular Spearman.")
            else:
                st.dataframe(ranked, hide_index=True, width="stretch",
                             column_config={"Spearman ρ": st.column_config.NumberColumn(format="%.2f")})
                st.caption("Las asociaciones son exploratorias. Selección de pozos, roca, campaña y operación pueden explicar parte de la diferencia.")
            if not low.empty:
                st.markdown("#### Terminaciones con Np baja")
                st.dataframe(low[["TERMINACION", "YACIMIENTO", "Año", target, "Mediana del yacimiento",
                                  "Qoi (bpd)", "Qo mediana pre 6 m (bpd)", "Qo mediana post 6 m (bpd)",
                                  "Corte de agua post 6 m (%)"]].sort_values(["YACIMIENTO", target]),
                             hide_index=True, width="stretch")
    elif view == "Estadística de fractura":
        mostrar_estadistica(filtered)
    elif view == "Mapa":
        mapa(charted, coord, boundary, target)
    else:
        labels = filtered[["TERMINACION", "YACIMIENTO"]].drop_duplicates()
        keys = list(labels.itertuples(index=False, name=None))
        idx = {f"{well} · {yac}": (well, yac) for well, yac in keys}
        chosen = st.selectbox("Terminación", sorted(idx), key="frac_terminacion", bind="query-params")
        well, yac = idx[chosen]
        event = filtered.loc[filtered.TERMINACION.eq(well) & filtered.YACIMIENTO.eq(yac)]
        h = history.loc[history.TERMINACION.eq(well) & history.YACIMIENTO.eq(yac)].copy()
        st.dataframe(event[["Año", "Fecha de operación", "Cruce", "Filas Frac", "Qoi (bpd)", "Np histórica (mbl)", target,
                            "Qo mediana pre 6 m (bpd)", "Qo mediana post 6 m (bpd)", "Corte de agua post 6 m (%)"]],
                     hide_index=True, width="stretch")
        if not h.empty:
            h = h.set_index("FECHA").asfreq("MS").reset_index()
            h["TERMINACION"] = well
            windows = event["Fecha de operación"].dropna().unique()
            for variable, label, unit in [("Qo (bpd)", "Gasto de aceite", "bpd"), ("Qw (bpd)", "Gasto de agua", "bpd")]:
                fig = comparative_plot(h, variable, label, unit, [well])
                for date in windows:
                    fig.add_vline(x=pd.Timestamp(date).to_pydatetime(), line_color="#a9502f", line_dash="dash")
                chart(fig, label)
            st.caption("Línea discontinua: fecha registrada de operación. Los meses sin dato se muestran como huecos.")
        with st.expander("Filas de Frac por intervalo"):
            detail = rows.loc[rows.TERMINACION.eq(well) & rows.YACIMIENTO.eq(yac)]
            if selected_years:
                detail = detail.loc[detail["Año"].isin(selected_years)]
            st.dataframe(detail.dropna(axis=1, how="all"), hide_index=True, width="stretch")
    with st.expander("Criterios y calidad de datos"):
        st.write(f"Fuente de fractura: {source}. Las variables numéricas por evento son medianas de las filas disponibles. "
                 "Filas sin fecha se asocian a una operación solo si hay una fecha única en la misma terminación, yacimiento y campaña. "
                 "En el diagnóstico cada terminación participa una vez con su primer evento elegible entre los seleccionados.")
        st.write(f"Se excluyeron {ambiguous} meses con registros de producción contradictorios. "
                 "Los valores sin dato y las ventanas incompletas quedan fuera de las comparaciones.")
