"""Diagnóstico histórico de conectividad inyector–productor."""
from dataclasses import dataclass
import re
import unicodedata

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.optimize import lsq_linear
import streamlit as st

from waterflood_dashboard import locations, samples_frame

VERSION_CRM = 20
VOLUMES = ["ACEITE", "AGUA", "INJ"]
BBL_PER_M3 = 6.289810770
TIME_CONSTANTS = (0.5, 1.0, 2.0, 3.0, 6.0)
WARMUP = 12
MIN_TRAIN = 30
MIN_TEST = 12
EVENT_PATTERN = (
    r"\b(?:RMA|REPARACION MAYOR|FRACTUR\w*|ESTIMUL\w*|REAPERTURA|CERRAD[OA]|"
    r"SIN OPERAR|FALLA|SUSPENDID[OA]|TERMINACION HISTORICA|CAMBIO DE (?:INTERVALO|BOMBA|SISTEMA))\b"
)
COLORS = {"injector": "#44CEFF", "producer": "#52F5AA", "water": "#47D5FF",
          "neutral": "#CE8CFF", "oil": "#47F6A0", "text": "#ECF4FF"}


@dataclass
class Fit:
    rates: pd.DataFrame
    links: pd.DataFrame
    cutoff: pd.Period
    tau: float
    skill: float
    baseline_error: float
    crm_error: float
    n_train: int
    n_test: int


def prepare_monthly(raw):
    """Volúmenes de calendario. Los conflictos no se suman ni se convierten en ceros."""
    data = raw[["TERMINACION", "YACIMIENTO", "FECHA", *VOLUMES]].copy()
    for col in ["TERMINACION", "YACIMIENTO"]:
        data[col] = data[col].astype("string").str.strip().str.upper().replace("", pd.NA)
    data["MES"] = pd.to_datetime(data["FECHA"], errors="coerce").dt.to_period("M")
    for col in VOLUMES:
        values = pd.to_numeric(data[col], errors="coerce")
        data[col] = values.where(np.isfinite(values) & values.ge(0))
    keys = ["YACIMIENTO", "TERMINACION", "MES"]
    data = data.drop(columns="FECHA").dropna(subset=keys).drop_duplicates()
    conflicts = data.duplicated(keys, keep=False)
    excluded = int(conflicts.sum())
    data = data[~conflicts].copy()
    data[VOLUMES] = data[VOLUMES].multiply(BBL_PER_M3 / data["MES"].dt.days_in_month, axis=0)
    data["LIQUIDOS"] = data["ACEITE"] + data["AGUA"]
    return data, excluded


def campaign_events(raw, date_column, activity, parse_dates):
    columns = ["TERMINACION", "FECHA", "ACTIVIDAD"]
    if not {"TERMINACION", date_column}.issubset(raw.columns):
        return pd.DataFrame(columns=columns)
    return pd.DataFrame({
        "TERMINACION": raw.TERMINACION,
        "FECHA": parse_dates(raw[date_column]),
        "ACTIVIDAD": activity,
    }).dropna(subset=["TERMINACION", "FECHA"])


def operational_events(log, names):
    if log.empty or not {"TERMINACION", "FECHA", "ACTIVIDAD"}.issubset(log.columns):
        return pd.DataFrame(columns=["TERMINACION", "FECHA", "ACTIVIDAD", "MES", "OPERATIVO"])
    events = log[["TERMINACION", "FECHA", "ACTIVIDAD"]].copy()
    events["TERMINACION"] = events.TERMINACION.astype(str).str.strip().str.upper()
    events = events[events.TERMINACION.isin(names)].copy()
    events["FECHA"] = pd.to_datetime(events.FECHA, errors="coerce")
    events = events.dropna(subset=["FECHA", "ACTIVIDAD"]).drop_duplicates()
    events["MES"] = events.FECHA.dt.to_period("M")
    normalized = events.ACTIVIDAD.map(
        lambda x: unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().upper()
    )
    events["OPERATIVO"] = normalized.str.contains(EVENT_PATTERN, regex=True)
    return events.sort_values("FECHA")


def select_injectors(window, distances, cutoff, producer, limit):
    observed = window.index < cutoff
    total = producer.reindex(window.index).notna()
    minimum = MIN_TRAIN + MIN_TEST
    available = []
    for name in distances.dropna().sort_values().index:
        series = window[name]
        train = series.loc[observed]
        if train.gt(0).sum() < 6 or train.diff().abs().gt(1).sum() < 4:
            continue
        common = total & series.notna()
        if common.sum() >= minimum and common[observed].sum() >= MIN_TRAIN and common[~observed].sum() >= MIN_TEST:
            available.append(name)
    # Los pozos que se agregan deben mantener cobertura simultánea de las entradas.
    selected = []
    for name in available:
        continuous = window[selected + [name]].notna().all(axis=1)
        prepared = continuous.rolling(WARMUP + 1).sum().eq(WARMUP + 1)
        joint = total & prepared
        if joint[observed].sum() >= MIN_TRAIN and joint[~observed].sum() >= MIN_TEST:
            selected.append(name)
        if len(selected) == limit:
            break
    return selected


def group_injectors(injection, train):
    """Agrupa cambios casi simultáneos usando exclusivamente meses de calibración."""
    difference = injection.loc[train].diff()
    correlation = difference.corr(min_periods=18)
    groups = []
    for name in injection:
        matches = next((g for g in groups if all(correlation.loc[name, other] >= .90 for other in g)), None)
        if matches is None:
            groups.append([name])
        else:
            matches.append(name)
    grouped = pd.DataFrame({
        " + ".join(names): injection[names].sum(axis=1, min_count=len(names))
        for names in groups
    })
    return grouped, {label: tuple(names) for label, names in zip(grouped, groups)}


def response(injectors, tau):
    """Respuesta de primer orden al gasto constante durante un mes."""
    decay = np.exp(-1 / tau)
    values = injectors.to_numpy(dtype=float)
    result = np.full(values.shape, np.nan)
    previous = np.full(values.shape[1], np.nan)
    age = np.zeros(values.shape[1], dtype=int)
    for i, current in enumerate(values):
        known = np.isfinite(current)
        previous = np.where(known, np.where(np.isfinite(previous), decay * previous + (1 - decay) * current, current), np.nan)
        age = np.where(known, age + 1, 0)
        result[i] = np.where(age > WARMUP, previous, np.nan)
    return result


def regression(base, extra, target, rows):
    features = np.column_stack((base, extra))
    design = features[rows]
    scales = np.maximum(np.sqrt(np.mean(design ** 2, axis=0)), 1e-9)
    scaled = design / scales
    # Regularización suave sobre los aportes de inyección, dejando libre la tendencia base.
    n_extra = extra.shape[1]
    ridge = np.zeros((n_extra, features.shape[1]))
    if n_extra:
        ridge[:, -n_extra:] = np.eye(n_extra) * np.sqrt(rows.sum() * .001)
    lower = np.r_[0., -np.inf, np.zeros(n_extra)]
    upper = np.full(features.shape[1], np.inf)
    fit = lsq_linear(np.vstack((scaled, ridge)), np.r_[target[rows], np.zeros(n_extra)],
                     bounds=(lower, upper))
    coefficients = fit.x / scales
    return np.maximum(features @ coefficients, 0), coefficients[2:]


def _response_correlation(signal, observed, holdout):
    diffs = pd.concat([signal.diff(), observed.diff()], axis=1).loc[holdout].dropna()
    if len(diffs) < 8:
        return np.nan
    ranks = diffs.rank()
    if (ranks.nunique() < 2).any():
        return np.nan
    return ranks.iloc[:, 0].corr(ranks.iloc[:, 1])


def fit_producer(series, influx, events, cutoff):
    """Ajusta líquidos, selecciona tau dentro de calibración y valida cronológicamente."""
    if influx.empty:
        return None
    calendar = series.index
    fit_period = calendar < cutoff
    influx, members = group_injectors(influx, fit_period)
    target = series["LIQUIDOS"].to_numpy(dtype=float)
    events = calendar.isin(events)
    valid = np.isfinite(target) & ~events
    delay_inputs = {tau: response(influx, tau) for tau in TIME_CONSTANTS}
    finite = np.isfinite(next(iter(delay_inputs.values()))).all(axis=1)
    train = valid & finite & fit_period
    holdout = valid & finite & ~fit_period
    if train.sum() < MIN_TRAIN or holdout.sum() < MIN_TEST:
        return None
    t = np.arange(len(calendar), dtype=float)
    base = np.column_stack((np.ones(len(t)), (t - t[train].mean()) / 12))
    empty = np.empty((len(t), 0))
    inner_indices = np.flatnonzero(train)
    split = inner_indices[int(.72 * len(inner_indices))]
    inner_train = train & (t < split)
    tuning = train & (t >= split)
    if tuning.sum() < 8:
        return None

    def score(tau):
        predicted, _ = regression(base, delay_inputs[tau], target, inner_train)
        return np.mean(np.abs(target[tuning] - predicted[tuning]))

    tau = min(TIME_CONSTANTS, key=score)
    predictors = delay_inputs[tau]
    predicted, gains = regression(base, predictors, target, train)
    baseline, _ = regression(base, empty, target, train)
    e_base = np.mean(np.abs(target[holdout] - baseline[holdout]))
    e_crm = np.mean(np.abs(target[holdout] - predicted[holdout]))
    skill = 1 - e_crm / e_base if e_base > 1e-6 else np.nan
    middle = inner_indices[len(inner_indices) // 2]
    first_half = train & (t < middle)
    second_half = train & (t >= middle)
    _, g1 = regression(base, predictors, target, first_half)
    _, g2 = regression(base, predictors, target, second_half)
    rates = series.copy()
    rates["CRM"] = predicted
    rates["BASE"] = np.where(finite, baseline, np.nan)
    rates["USADO"] = train | holdout
    rates["EVENTO"] = events
    links = []
    for i, label in enumerate(influx):
        a = predictors[:, i] * gains[i]
        # Una asociación con aceite o agua es descriptiva y se limita a la validación.
        changes = pd.Series(a, index=calendar, name="aporte")
        oil_r = _response_correlation(changes, series.ACEITE.where(valid & finite), holdout)
        water_r = _response_correlation(changes, series.AGUA.where(valid & finite), holdout)
        stable = min(g1[i], g2[i]) >= max(.01, .25 * gains[i])
        sensitivity = float(np.nanpercentile(a[holdout], 90) - np.nanpercentile(a[holdout], 10))
        without_link, _ = regression(base, np.delete(predictors, i, axis=1), target, train)
        error_without = np.mean(np.abs(target[holdout] - without_link[holdout]))
        impact = error_without - e_crm
        supported = bool(pd.notna(skill) and skill >= .10 and gains[i] >= .025 and stable
                         and sensitivity >= 2 and impact >= max(0.25, .02 * e_base))
        links.append(dict(grupo=label, inyectores=members[label], ganancia=gains[i],
                          ganancia_a=g1[i], ganancia_b=g2[i], tau=tau, variacion=sensitivity, impacto=impact,
                          rho_aceite=oil_r, rho_agua=water_r, soporte=supported,
                          mae_base=e_base, mae_crm=e_crm, mejora=skill,
                          meses_calibracion=int(train.sum()), meses_validacion=int(holdout.sum())))
    return Fit(rates, pd.DataFrame(links), cutoff, tau, skill, e_base, e_crm, int(train.sum()), int(holdout.sum()))


@st.cache_data(show_spinner=False, max_entries=10)
def analyze(monthly, points, log, start, end, distance, max_injectors):
    calendar = pd.period_range(start, end, freq="M")
    cutoff = calendar[int(.75 * len(calendar))]
    pivots = {c: monthly.pivot(index="MES", columns="TERMINACION", values=c).reindex(calendar)
              for c in ["INJ", "ACEITE", "AGUA", "LIQUIDOS"]}
    injectable = pivots["INJ"].columns[pivots["INJ"].gt(0).sum().ge(6)]
    located_injectors = points.reindex(injectable).dropna(subset=["X", "Y"])
    liquid = pivots["LIQUIDOS"]
    candidates = liquid.columns[liquid.gt(0).any(axis=0)]
    events = operational_events(log, set(candidates))
    results = {}
    diagnostics = []
    for name in candidates:
        if name not in points.index:
            diagnostics.append((name, "Sin coordenadas", 0))
            continue
        distances = injector_distances(
            points, located_injectors.index, name, candidates, distance
        )["Distancia (m)"]
        affected = events.loc[events.TERMINACION.eq(name) & events.OPERATIVO, "MES"]
        injecting = pivots["INJ"][name].gt(0)
        affected = pd.PeriodIndex(affected, freq="M").union(calendar[injecting])
        target = liquid[name].mask(liquid.index.isin(affected))
        chosen = select_injectors(pivots["INJ"], distances, cutoff, target, max_injectors)
        if not chosen:
            diagnostics.append((name, "Sin solape suficiente con inyectores cercanos", len(distances)))
            continue
        series = pd.DataFrame({c: pivots[c][name] for c in ["ACEITE", "AGUA", "LIQUIDOS"]})
        fit = fit_producer(series, pivots["INJ"][chosen], affected, cutoff)
        if fit is None:
            diagnostics.append((name, "Cobertura insuficiente después de excluir huecos y eventos", len(chosen)))
            continue
        results[name] = fit
        diagnostics.append((name, "Con vínculos respaldados" if fit.links.soporte.any() else
                            "Ajustado sin vínculos respaldados", len(chosen)))
    return results, pd.DataFrame(diagnostics, columns=["Productor", "Estado", "Inyectores candidatos"]), events

def align_pattern_production(monthly, center, members):
    """Usa el calendario del productor central y preserva las entradas de inyección."""
    central = monthly.loc[monthly.TERMINACION.eq(center) & ~monthly.INJ.gt(0)]
    positive = central.loc[central.LIQUIDOS.gt(0), "MES"]
    start, end = positive.min(), positive.max()
    central_months = central.loc[central.MES.between(start, end) & central.LIQUIDOS.notna(), "MES"]
    aligned = monthly.loc[monthly.TERMINACION.isin(members) & monthly.MES.between(start, end)].copy()
    aligned.loc[~aligned.MES.isin(central_months), ["ACEITE", "AGUA", "LIQUIDOS"]] = np.nan
    return aligned, start, end, len(central_months)


def pattern_coverage(monthly, start, end):
    calendar = pd.period_range(start, end, freq="M")
    injection = monthly.loc[monthly.TERMINACION.isin(monthly.loc[monthly.INJ.gt(0), "TERMINACION"])]
    measured = injection.pivot(index="MES", columns="TERMINACION", values="INJ").reindex(calendar)
    continuous = measured.notna().rolling(WARMUP+1).sum().eq(WARMUP+1).sum(axis=1)
    producers = monthly.loc[monthly.TERMINACION.isin(monthly.loc[monthly.LIQUIDOS.gt(0), "TERMINACION"])]
    production = producers.loc[~producers.INJ.gt(0)].groupby("MES").LIQUIDOS.count().reindex(calendar, fill_value=0)
    return pd.DataFrame({
        "Inyectores con historial continuo": continuous,
        "Productores con líquidos reportados": production,
    }, index=calendar)


def display_coverage(detail, start, end):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    t = detail.index.to_timestamp()
    a, b = detail.columns
    fig.add_trace(go.Scatter(x=t, y=detail[a], name=a, line=dict(color=COLORS["injector"])), secondary_y=False)
    fig.add_trace(go.Scatter(x=t, y=detail[b], name=b, line=dict(color=COLORS["producer"])), secondary_y=True)
    fig.add_vrect(x0=start.start_time, x1=end.end_time, fillcolor="#E2EAF5", opacity=.65, layer="below", line_width=0)
    fig.update_yaxes(title="Inyectores", secondary_y=False)
    fig.update_yaxes(title="Productores", secondary_y=True)
    fig.update_layout(template="plotly_white", height=310, legend=dict(orientation="h", y=-.25),
                      margin=dict(l=24, r=24, t=20, b=70))
    return fig



def well_pattern(points, center, radius):
    """Seis sectores de 60 grados orientados a partir del vecino más cercano."""
    origin = points.loc[center]
    nearby = points.drop(index=center).copy()
    dx, dy = nearby.X - origin.X, nearby.Y - origin.Y
    nearby["Distancia (m)"] = np.hypot(dx, dy)
    nearby["Azimut (°)"] = np.degrees(np.arctan2(dx, dy)) % 360
    nearby = nearby.loc[nearby["Distancia (m)"].gt(1) & nearby["Distancia (m)"].le(radius)]
    nearby = nearby.sort_values("Distancia (m)", kind="stable")
    if nearby.empty:
        return nearby.assign(Sector=pd.Series(dtype=int), Primer_anillo=pd.Series(dtype=bool))
    orientation = nearby["Azimut (°)"].iat[0]
    nearby["Sector"] = (((nearby["Azimut (°)"] - orientation + 30) % 360) // 60 + 1).astype(int)
    nearby["Primer_anillo"] = ~nearby.Sector.duplicated()
    return nearby


def pattern_chart(monthly, calendar):
    """Sumas de registros observados; los meses sin reporte quedan vacíos."""
    grouped = monthly.groupby("MES")
    rates = grouped[["ACEITE", "AGUA", "INJ"]].sum(min_count=1).reindex(calendar)
    coverage = grouped[["ACEITE", "AGUA", "INJ"]].count().reindex(calendar, fill_value=0)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    for col, label, color in [
        ("ACEITE", "Qo del arreglo", "#45F393"),
        ("AGUA", "Qw del arreglo", "#44CEFF"),
        ("INJ", "Qiny total del arreglo", "#3AE4FF"),
    ]:
        fig.add_trace(go.Scatter(x=rates.index.to_timestamp(), y=rates[col], name=label,
                                 line=dict(color=color, width=2), mode="lines",
                                 customdata=coverage[col],
                                 hovertemplate="%{y:,.1f} bpd<br>%{customdata} registros<extra>%{fullData.name}</extra>"),
                      secondary_y=col == "INJ")
    fig.update_layout(title="Historia mensual del arreglo", height=420,
                      legend=dict(orientation="h", y=-.23), margin=dict(b=80))
    fig.update_yaxes(title="Producción (bpd)", secondary_y=False)
    fig.update_yaxes(title="Inyección (bpd)", secondary_y=True)
    return crm_figure(fig)


def pattern_table(neighbors, center, points, monthly, diagnostics, supported):
    names = [center, *neighbors.index]
    activity = monthly.groupby("TERMINACION")[["LIQUIDOS", "INJ"]].agg(lambda col: col.gt(0).any()).reindex(names)
    roles = np.select(
        [activity.LIQUIDOS.eq(True) & activity.INJ.eq(True), activity.INJ.eq(True), activity.LIQUIDOS.eq(True)],
        ["Productor / inyector", "Inyector", "Productor"], default="Sin actividad positiva"
    )
    result = neighbors.reindex(names)[["Distancia (m)", "Azimut (°)", "Sector"]].copy()
    result["Posición"] = np.where(neighbors["Primer_anillo"].reindex(names).eq(True), "Primer anillo", "Vecino adicional")
    result.loc[center, ["Distancia (m)", "Posición"]] = [0, "Centro"]
    result.insert(0, "Pozo", points.reindex(names)["POZO"].fillna(pd.Series(names, index=names))
                  if "POZO" in points else names)
    result.insert(1, "Terminación", names)
    result["Rol en el periodo"] = roles
    result["Diagnóstico del productor"] = result.index.map(diagnostics.set_index("Productor").Estado).fillna("—")
    counts = supported.groupby("Productor").size()
    result["Vínculos respaldados"] = result.index.map(counts).fillna(0).astype(int)
    return result.round({"Distancia (m)": 0, "Azimut (°)": 0}).reset_index(drop=True)



@st.cache_data(show_spinner=False, max_entries=12)
def central_pair_screen(monthly, center, injectors, excluded, start, end):
    """Mantiene el ajuste global e inspecciona cada par en ventanas fijadas de antemano."""
    calendar = pd.period_range(start, end, freq="M")
    production = (monthly.loc[monthly.TERMINACION.eq(center)]
                  .set_index("MES")[["ACEITE", "AGUA", "LIQUIDOS", "INJ"]].reindex(calendar))
    excluded = pd.PeriodIndex(excluded, freq="M").union(calendar[production.INJ.gt(0)])
    inputs = (monthly.loc[monthly.TERMINACION.isin(injectors)]
              .pivot(index="MES", columns="TERMINACION", values="INJ").reindex(calendar))
    windows = [(start, end)]
    # Etapas de 16 años, iniciadas en enero de años pares del historial del productor.
    for year in range(start.year + start.year % 2, end.year + 1, 2):
        a = pd.Period(year=year, month=1, freq="M")
        b = a + 191
        if start <= a and b <= end and (a, b) != (start, end):
            windows.append((a, b))
    results = {}
    rows = []
    for injector in injectors:
        injection = inputs[injector]
        fits = {}
        common = injection.index[injection.notna() & production.LIQUIDOS.gt(0)]
        local_windows = list(windows)
        if len(common):
            observed_injection = injection.dropna()
            left = max(start, min(common[0], observed_injection.index[0]))
            right = common[-1]
            if left <= right and (left, right) not in local_windows:
                local_windows.append((left, right))
        for a, b in local_windows:
            x = injection.loc[a:b].to_frame()
            if len(x) < MIN_TRAIN+MIN_TEST+WARMUP:
                continue
            if x[injector].notna().sum() < MIN_TRAIN+MIN_TEST+WARMUP:
                continue
            cutoff = x.index[int(.75*len(x))]
            before = x.loc[x.index < cutoff, injector]
            if before.gt(0).sum() < 6 or before.diff().abs().gt(1).sum() < 4:
                continue
            fitted = fit_producer(production.loc[a:b], x, excluded, cutoff)
            if fitted is not None:
                fits[(a, b)] = fitted
        results[injector] = fits
        full = fits.get((start, end))
        stages = [f for key, f in fits.items() if key != (start, end)]
        wins = sum(bool(f.links.soporte.iat[0]) for f in stages)
        rows.append({
            "Inyector": injector,
            "Meses con inyección y líquidos": int((injection.notna() & production.LIQUIDOS.notna()).sum()),
            "Evaluación de vida completa": (
                "Pasa validación" if full is not None and full.links.soporte.iat[0]
                else "Ajustado sin respaldo" if full is not None else "Cobertura insuficiente"
            ),
            "Mejora en vida completa (%)": 100*full.skill if full is not None else np.nan,
            "Etapas ajustadas": len(stages),
            "Etapas con señal": wins,
        })
    return pd.DataFrame(rows), results, inputs



def response_restart(period, first_injection):
    positive = period.ACEITE.gt(0)
    prior = positive.shift(1, fill_value=False).rolling(12, min_periods=12).sum()
    following = positive.iloc[::-1].rolling(12, min_periods=12).sum().iloc[::-1]
    possible = period.index[positive & prior.eq(0) & following.ge(8) & (period.index >= first_injection)]
    return possible[0] if len(possible) else None


def event_measurements(production, injection, pressure, reference, window):
    rows = []
    for label, left, right in [
        ("Antes", reference-window, reference-1),
        ("Después", reference, reference+window-1),
    ]:
        period = production.loc[left:right]
        valid = period[["ACEITE", "AGUA"]].notna().all(axis=1)
        volumes = period.loc[valid, ["ACEITE", "AGUA"]].multiply(period.index[valid].days_in_month, axis=0)
        amounts = volumes.sum(min_count=1)
        liquids = amounts.sum(min_count=2)
        samples = pressure.loc[pressure.MES.between(left, right), "PRESION"]
        observed = injection.loc[left:right]
        rows.append({
            "Etapa": label, "Ventana": f"{left} a {right}", "Meses con líquidos": int(valid.sum()),
            "Qo medio observado (bpd)": period.ACEITE.mean(),
            "Qw medio observado (bpd)": period.AGUA.mean(),
            "Corte de agua (%)": 100*amounts.AGUA/liquids if pd.notna(liquids) and liquids>0 else np.nan,
            "Qiny medio observado (bpd)": observed.mean(),
            "Meses con Qiny": int(observed.count()),
            "Presión mediana (kgf/cm²)": samples.median(),
            "Mediciones de presión": int(samples.count()),
        })
    return pd.DataFrame(rows)


def event_fig(production, injections, target, pressure, reference, limits):
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=.06,
                        specs=[[{"secondary_y": True}], [{}], [{}], [{}]],
                        subplot_titles=("Aceite del productor e inyección del vecino", "Agua producida",
                                        "Corte de agua", "Presiones registradas"))
    t = production.index.to_timestamp()
    fig.add_trace(go.Scatter(x=t, y=production.ACEITE, mode="lines+markers", name="Qo observado",
                             line=dict(color="#45F393", width=2), marker=dict(size=4)),
                  row=1, col=1, secondary_y=False)
    palette = ["#DC770C", "#7953A7", "#1E7F8B", "#CB4F59", "#536EB9"]
    for i, name in enumerate([target, *[x for x in injections if x != target]]):
        fig.add_trace(go.Scatter(x=injections.index.to_timestamp(), y=injections[name], mode="lines",
                                 name=f"Inyección · {name}",
                                 line=dict(color="#3DEAFF" if name==target else palette[i%len(palette)],
                                           width=2.8 if name==target else 1.4,
                                           dash="solid" if name==target else "dot"),
                                 opacity=1 if name==target else .62),
                      row=1, col=1, secondary_y=True)
    fig.add_scatter(x=t, y=production.AGUA, name="Qw observado", mode="lines+markers",
                    line=dict(color="#44CEFF", width=2), marker=dict(size=4), row=2, col=1)
    water_cut = 100*production.AGUA/production.LIQUIDOS.where(production.LIQUIDOS.gt(0))
    fig.add_scatter(x=t, y=water_cut, name="Corte de agua", mode="lines+markers",
                    line=dict(color="#53EDDC", width=2), marker=dict(size=4), row=3, col=1)
    for i,(well, readings) in enumerate(pressure.groupby("TERMINACION", sort=False)):
        color = ["#FF9E5F", "#7847A1", "#268268", "#517CB1"][i%4]
        fig.add_scatter(x=readings.FECHA, y=readings.PRESION, mode="markers", name=f"Presión · {well}",
                        marker=dict(color=color, size=7), row=4, col=1)
    fig.add_vline(x=reference.start_time, line=dict(color="#6B7280", dash="dash", width=1), row="all", col=1)
    fig.update_yaxes(title="Qo (bpd)", row=1, col=1, secondary_y=False)
    fig.update_yaxes(title="Qiny (bpd)", row=1, col=1, secondary_y=True)
    fig.update_yaxes(title="Qw (bpd)", row=2, col=1)
    fig.update_yaxes(title="WC (%)", range=[0, 105], row=3, col=1)
    fig.update_yaxes(title="kgf/cm²", row=4, col=1)
    fig.update_xaxes(range=limits)
    fig.update_layout(title="Respuesta observada del productor", height=1240,
                      legend=dict(orientation="h", y=-.05), margin=dict(b=125))
    return crm_figure(fig)


def observed_pair_response(monthly, center, target, neighbors, inputs, pressure, start, end):
    calendar = pd.period_range(start, end, freq="M")
    production = monthly.loc[monthly.TERMINACION.eq(center)].set_index("MES").reindex(calendar)
    first_injection = inputs.index[inputs[target].gt(0)][0]
    first_any = inputs.index[inputs.gt(0).any(axis=1)][0]
    restart = response_restart(production, first_any)
    controls = {"Primer registro positivo del inyector": first_injection}
    if restart is not None:
        controls = {"Retoma de registros de aceite del productor": restart, **controls}
    a, b = st.columns([2, 1])
    reference_kind = a.selectbox("Referencia temporal", [*controls, "Fecha personalizada"],
                                  key=f"crm_event_type_{center}_{target}")
    reference = controls.get(reference_kind)
    if reference is None:
        supplied = a.date_input("Mes de referencia", (restart or first_injection).start_time.date(),
                                min_value=start.start_time.date(), max_value=end.end_time.date(),
                                key=f"crm_event_date_{center}_{target}")
        reference = pd.Period(supplied, "M")
    window = b.selectbox("Meses por lado", [12, 24, 36, 60], index=1, key="crm_event_window")
    st.caption(f"Referencia: {reference}. Primer volumen positivo de {target}: {first_injection}. "
               "La retoma identifica el regreso de registros de aceite y puede coincidir con un hueco de reporte.")

    nearby = [w for w in neighbors.index if w in set(pressure.TERMINACION)] if not pressure.empty else []
    comparison = st.multiselect("Presiones de vecinos para contraste", nearby, max_selections=3,
                                key=f"crm_event_pressure_{center}")
    sample = pressure.loc[pressure.TERMINACION.isin([center, *comparison])] if not pressure.empty else pressure
    centered_pressure = sample.loc[sample.TERMINACION.eq(center)]
    table = event_measurements(production, inputs[target], centered_pressure, reference, window)
    left, right = max(start, reference-window), min(end, reference+window-1)
    plot_left, plot_right = max(start, reference-max(36, window)), min(end, reference+max(48, window))
    in_view = inputs.loc[plot_left:plot_right]
    first_names = [target, *[n for n in neighbors.index if n!=target and n in in_view and in_view[n].gt(0).any()]]
    st.plotly_chart(event_fig(production.loc[plot_left:plot_right], in_view[first_names], target,
                              sample.loc[sample.MES.between(plot_left, plot_right)], reference,
                              [plot_left.start_time, plot_right.end_time]),
                    width="stretch", key="crm_observed_response", theme=None,
                    config={"displaylogo": False, "scrollZoom": True})
    crm_table(table.round(1).style)
    exposed = []
    for well in first_names:
        values = inputs[well].loc[left:right]
        positive = values.loc[values.gt(0)]
        if not positive.empty:
            exposed.append({
                "Inyector concurrente": well,
                "Primer volumen positivo en el historial": str(inputs.index[inputs[well].gt(0)][0]),
                "Meses con volumen positivo en la ventana": len(positive),
                "Volumen observado en ventana (mbl)": sum(positive * positive.index.days_in_month)/1000,
            })
    if exposed:
        crm_table(pd.DataFrame(exposed).round(1).style)
    st.caption("Los gastos medios usan los meses con reporte. El corte de agua se pondera por volumen en meses con ambos fluidos. "
               "La presión se compara en su fecha de medición. Verifica el tipo de prueba y datum. "
               "Los inyectores concurrentes pueden compartir el mismo efecto observado.")




def discrimination(inputs, producer, candidates):
    """Compara la variación mensual de cada inyector con la del resto del arreglo."""
    output = {}
    liquid = producer.LIQUIDOS.where(producer.LIQUIDOS.gt(0)).diff()
    candidates = list(candidates)
    for name in candidates:
        peer_names = [other for other in candidates if other != name]
        if not peer_names:
            output[name] = (0, 0, np.nan, np.nan, "Sin otros inyectores para contraste")
            continue
        peers = inputs[peer_names].sum(axis=1, min_count=len(peer_names))
        known = inputs[name].notna() & peers.notna()
        series = pd.DataFrame({"propio": inputs[name].diff(), "vecinos": peers.diff(), "respuesta": liquid.shift(-1)})
        series = series.loc[known & known.shift(1, fill_value=False)].dropna()
        count = len(series)
        if count < 18 or series.propio.std() < 1 or series.vecinos.std() < 1:
            output[name] = (count, 0, np.nan, np.nan, "Datos insuficientes para distinguir")
            continue
        correlation = series.propio.corr(series.vecinos)
        residual = series.propio - np.polyval(np.polyfit(series.vecinos, series.propio, 1), series.vecinos)
        typical = max(25.0, .50*series.propio.abs().quantile(.75))
        distinct = residual.abs().ge(typical)
        events = int(distinct.sum())
        association = residual[distinct].corr(series.respuesta[distinct], method="spearman") if events >= 6 else np.nan
        if abs(correlation) >= .85 or events < 6:
            reason = "Respuesta compartida o poca variación propia"
        elif pd.notna(association) and association >= .35:
            reason = "Señal propia exploratoria"
        else:
            reason = "Variación propia sin señal clara en líquidos"
        output[name] = (count, events, correlation, association, reason)
    return output


def influence_scores(monthly, center, neighbors, pressure, start, end, distance):
    """Puntaje histórico comparativo para el productor central."""
    calendar = pd.period_range(start, end, freq="M")
    producer = monthly.loc[monthly.TERMINACION.eq(center)].set_index("MES").reindex(calendar)
    active = producer.LIQUIDOS.gt(0) & ~producer.INJ.gt(0)
    candidates = neighbors.index[neighbors["Distancia (m)"].le(distance)]
    inputs = (monthly.loc[monthly.TERMINACION.isin(candidates)]
              .pivot(index="MES", columns="TERMINACION", values="INJ")
              .reindex(index=calendar, columns=candidates))
    if not len(candidates):
        return pd.DataFrame()
    positive = inputs.gt(0)
    first_any = positive.index[positive.any(axis=1)]
    restart = response_restart(producer, first_any[0]) if len(first_any) else None
    restart = restart if restart is not None else calendar[active][0]
    months_pre = (calendar >= restart-24) & (calendar < restart)
    match = positive.mul(active, axis=0)
    distinct = discrimination(inputs, producer, match.columns[match.any(axis=0)])
    volume = inputs.multiply(calendar.days_in_month, axis=0)
    during = volume.where(match).sum()
    before = volume.loc[months_pre].sum()
    max_during = max(during.max(), 1)
    max_before = max(before.max(), 1)

    # La respuesta debe ocurrir cuando el inyector haya tenido actividad reciente.
    recent = positive.rolling(6, min_periods=1).sum().ge(2)
    wc = 100 * producer.AGUA / producer.LIQUIDOS.where(active)
    water_mean = producer.AGUA.where(active).rolling(3, min_periods=2).median()
    wc_mean = wc.rolling(3, min_periods=2).median()
    q_change = water_mean.diff(6).where(active)
    wc_change = wc_mean.diff(6).where(active)

    measurements = pressure.loc[pressure.TERMINACION.eq(center)].groupby("MES").PRESION.median().sort_index()
    rise = measurements.diff()
    gap = measurements.index.to_series().astype("int64").diff()
    positive_rise = rise[(rise.ge(5)) & (gap.le(36)) & (rise.index >= restart-24)]
    pressure_exposure = positive.rolling(12, min_periods=1).sum().ge(2)

    def timing_score(signal, exposure, threshold):
        significant = signal.loc[signal.ge(threshold)].clip(upper=5*threshold)
        if significant.empty:
            return 0.
        observed = exposure.reindex(significant.index, fill_value=False)
        return float(significant.loc[observed].sum()/significant.sum())

    rows = []
    for injector in candidates:
        n = int(match[injector].sum())
        simultaneous = int((active & inputs[injector].notna()).sum())
        n_pre = int(positive.loc[months_pre, injector].sum())
        temporal = 40*n/max(int(active.sum()), 1)
        operating_volume = 15*during[injector]/max_during
        pre_score = 15*before[injector]/max_before
        pressure_score = 15*timing_score(positive_rise, pressure_exposure[injector], 5)
        water_score = (7.5*timing_score(wc_change, recent[injector], 5)
                       + 7.5*timing_score(q_change, recent[injector], 10))
        total = temporal + operating_volume + pre_score + pressure_score + water_score
        status = "Con coincidencia"
        if n == 0:
            if n_pre > 0:
                status = "Preinyección sin coincidencia productiva"
            elif simultaneous == 0:
                status = "Sin registros simultáneos"
            else:
                status = "Sin inyección positiva simultánea"
        common, own, corr, response, reason = distinct.get(
            injector, (0, 0, np.nan, np.nan, "Sin coincidencia productiva")
        )
        rows.append({
            "Terminación": injector,
            "Pozo": neighbors.loc[injector].get("POZO", injector),
            "Distancia (m)": neighbors.loc[injector,"Distancia (m)"],
            "Meses comparables": simultaneous, "Meses coincidentes": n,
            "Meses de preinyección": n_pre, "Inyección coincidente (mbl)": during[injector]/1000,
            "Coincidencia /40": temporal, "Volumen /15": operating_volume,
            "Preinyección /15": pre_score, "Presión /15": pressure_score, "Agua /15": water_score,
            "Índice": total if n else np.nan, "Estado": status,
            "Meses para contraste": common, "Cambios propios": own,
            "Correlación con otros inyectores": corr, "Respuesta de líquidos al mes siguiente": response,
            "Atribución individual": reason,
        })
    ranked = pd.DataFrame(rows).sort_values(["Índice", "Distancia (m)"], ascending=[False, True])
    ranked.insert(0, "Prioridad", ranked["Índice"].rank(ascending=False, method="first").astype("Int64"))
    ranked["Nivel histórico"] = pd.cut(
        ranked["Índice"], bins=[-np.inf, 60, 80, np.inf], right=False,
        labels=["Menor", "Intermedio", "Mayor"]
    )
    return ranked


CRM_STYLE = """
<div class="crm-dark-marker"></div>
<style>
html:has(.crm-dark-marker),body:has(.crm-dark-marker),
body:has(.crm-dark-marker) [data-testid="stAppViewContainer"],
body:has(.crm-dark-marker) [data-testid="stMain"],
body:has(.crm-dark-marker) [data-testid="stHeader"] {background:#35373B!important;color:#FFFFFF!important;}
body:has(.crm-dark-marker) [data-testid="stMain"] h1,
body:has(.crm-dark-marker) [data-testid="stMain"] h2,
body:has(.crm-dark-marker) [data-testid="stMain"] h3,
body:has(.crm-dark-marker) [data-testid="stMain"] h4 {color:#FF9C27!important;}
body:has(.crm-dark-marker) [data-testid="stMain"] p,
body:has(.crm-dark-marker) [data-testid="stWidgetLabel"] {color:#FFFFFF!important;}
body:has(.crm-dark-marker) [data-testid="stCaptionContainer"] p {color:#FFFFFF!important;}
body:has(.crm-dark-marker) [data-baseweb="select"] > div,
body:has(.crm-dark-marker) [data-baseweb="input"] > div,
body:has(.crm-dark-marker) [data-baseweb="input"] input {
background:#45474D!important;color:#FFFFFF!important;border-color:#66676D!important;}
body:has(.crm-dark-marker) [data-baseweb="select"] span {color:#FFFFFF!important;}
body:has(.crm-dark-marker) [data-testid="stExpander"] details {background:#404248!important;border-color:#66676D!important;}
body:has(.crm-dark-marker) [data-testid="stExpander"] summary {color:#FFFFFF!important;}
body:has(.crm-dark-marker) div[data-testid="stColumn"]:has(.map-filter-panel-marker) {background:#404248!important;}
body:has(.crm-dark-marker) .map-panel-title {background:#484A50!important;color:#FF9C27!important;border-color:#747176!important;}
body:has(.crm-dark-marker) .section-title {color:#FF9C27!important;background:#484A50!important;border-color:#747176!important;}
.crm-dark-kpi {background:#424449;border:1px solid #65666C;border-top:3px solid #FF9C27;
               border-radius:8px;padding:8px 13px;min-height:65px;margin-bottom:9px;color:#FFFFFF;}
.crm-dark-kpi b {display:block;font-size:21px;color:#FFFFFF;}
.crm-dark-kpi span {font-size:11px;color:#FF9C27;font-weight:650;}
.crm-table {overflow:auto;max-height:420px;border:1px solid #65666C;border-radius:8px;}
.crm-table table {border-collapse:separate;border-spacing:0;width:100%;color:#FFFFFF;font-size:13px;}
.crm-table thead th {position:sticky;top:0;z-index:1;background:#292B30;color:#FF9C27;
                     font-weight:700;text-align:left;padding:9px 12px;border-bottom:1px solid #72747A;}
.crm-table tbody td {background:#424449;color:#FFFFFF;padding:7px 12px;border-bottom:1px solid #5E6065;}
.crm-table tbody tr:nth-child(even) td {background:#3B3D42;}
</style>
"""

def crm_table(styler):
    table = styler.format(precision=1, escape="html", na_rep="—").format_index(escape="html", axis=1).hide(axis="index")
    st.html(f'<div class="crm-table" tabindex="0" aria-label="Tabla de análisis">{table.to_html()}</div>')


def crm_kpi(title, value):
    st.markdown(f'<div class="crm-dark-kpi"><span>{title}</span><b>{value}</b></div>',
                unsafe_allow_html=True)


def crm_figure(fig, mapa=False):
    fig.update_layout(template="plotly_dark", paper_bgcolor="#414348", plot_bgcolor="#383A3F",
                      font=dict(family="Arial", color="#FFFFFF"), title_font=dict(color="#FF9C27"),
                      hoverlabel=dict(bgcolor="#45474D", font=dict(color="#FFFFFF")),
                      legend=dict(bgcolor="#45474D", font=dict(color="#FFFFFF")))
    fig.update_xaxes(gridcolor="#55575D", linecolor="#77797F", zerolinecolor="#686A70")
    fig.update_yaxes(gridcolor="#55575D", linecolor="#77797F", zerolinecolor="#686A70")
    fig.update_annotations(font_color="#FF9C27")
    for trace in fig.data:
        if "text" in (trace.mode or ""):
            trace.textfont.update(color="#FFFFFF", family="Arial")
    if not mapa and not fig.layout.title.text:
        fig.update_layout(margin=dict(t=max(40, fig.layout.margin.t or 0)))
    return fig



def load_pattern_pressure(load_pressure, members, yac):
    pressure = samples_frame(load_pressure(), members, yac, "FECHA")
    if "PRESION" in pressure:
        pressure["PRESION"] = pd.to_numeric(pressure["PRESION"], errors="coerce")
        pressure = pressure.loc[pressure.PRESION.gt(0)].copy()
        pressure["MES"] = pressure.FECHA.dt.to_period("M")
        pressure = pressure.drop_duplicates(subset=["TERMINACION", "FECHA", "PRESION"])
    else:
        pressure = pd.DataFrame({
            "TERMINACION": pd.Series(dtype=str), "FECHA": pd.Series(dtype="datetime64[ns]"),
            "PRESION": pd.Series(dtype=float), "MES": pd.Series(dtype="period[M]"),
        })
    return pressure


def central_pair_panel(monthly, center, neighbors, events, start, end, distance, pressure, ranking, response_slot):
    injector_names = set(monthly.loc[monthly.INJ.gt(0), "TERMINACION"])
    nearest = neighbors.loc[neighbors["Distancia (m)"].le(distance) & neighbors.index.isin(injector_names)]
    if nearest.empty:
        st.info("Sin inyectores con volumen positivo dentro del alcance del pozo central.")
        return None
    st.subheader("Respuesta del productor seleccionado")
    blocked = events.loc[events.TERMINACION.eq(center) & events.OPERATIVO, "MES"]
    with st.spinner("Contrastando cada inyector con el pozo central…"):
        summary, all_fits, inputs = central_pair_screen(
            monthly, center, tuple(nearest.index), tuple(blocked), start, end
        )
    summary["Distancia (m)"] = summary.Inyector.map(nearest["Distancia (m)"]).round()
    summary["Pozo"] = summary.Inyector.map(nearest.POZO).fillna(summary.Inyector) if "POZO" in nearest else summary.Inyector
    if not ranking.empty:
        summary["Índice histórico"] = summary.Inyector.map(ranking.set_index("Terminación")["Índice"])
        summary = summary.sort_values(["Índice histórico", "Distancia (m)"], ascending=[False, True])
    else:
        summary = summary.sort_values("Distancia (m)")
    crm_table(summary.drop(columns="Inyector").round(1).style)
    st.caption("Esta tabla evalúa si el CRM reproduce los líquidos del productor en meses reservados para validación. "
               "Un par puede tener varios meses de coincidencia dispersos y aun así carecer de suficientes meses utilizables "
               "para calibrar y comprobar el modelo. Las etapas incluyen ventanas históricas y el tramo de coincidencia observado.")
    labels = dict(zip(summary.Inyector, summary.Pozo))
    with response_slot.expander("Respuesta observada del productor", expanded=True):
        target = st.selectbox("Inyector a comparar con el productor", list(summary.Inyector),
                              format_func=lambda x: f"{labels[x]} · {x}", key=f"crm_central_pair_{center}")
        observed_pair_response(monthly, center, target, neighbors, inputs, pressure, start, end)

    fits = all_fits[target]
    with st.expander("Validación CRM del par seleccionado"):
        if not fits:
            st.info("Este par tiene registros coincidentes, pero la cobertura o variación resultó insuficiente para ajustar y validar el CRM.")
        else:
            choices = sorted(fits, key=lambda w: (w != (start, end), w[0]))
            first_supported = next((i for i,w in enumerate(choices) if fits[w].links.soporte.iat[0]), 0)
            span = st.selectbox("Etapa del par", choices, index=first_supported,
                                format_func=lambda w: f"{w[0]} a {w[1]}" + (" · vida completa" if w == (start, end) else ""),
                                key=f"crm_pair_window_{center}_{target}")
            fitted = fits[span]
            row = fitted.links.iloc[0]
            status = "Pasa los criterios del par" if row.soporte else "La etapa no supera los criterios del par"
            st.markdown(f"**{status}.** Error medio en validación de {fitted.baseline_error:.1f} bpd "
                        f"con la referencia y {fitted.crm_error:.1f} bpd con CRM. "
                        f"Meses de calibración y validación: {fitted.n_train} y {fitted.n_test}.")
            crm_table(pd.DataFrame([{
                "Ganancia": round(row.ganancia, 3), "Tiempo de respuesta (meses)": fitted.tau,
                "Asociación con aceite": round(row.rho_aceite, 3),
                "Asociación con agua": round(row.rho_agua, 3),
            }]).style)
            variable = st.radio("Gráfica del par", ["Ajuste de líquidos", "Aceite y agua", "Inyección"],
                                horizontal=True, key=f"crm_pair_graph_{center}")
            st.plotly_chart(history_figure(fitted, inputs[[target]].reindex(fitted.rates.index), variable, center),
                            width="stretch", key="crm_central_pair_chart", theme=None,
                            config={"displaylogo": False, "scrollZoom": True})
    return target if st.checkbox("Marcar este par en el mapa", key=f"crm_mark_pair_{center}") else None


def cumulative_volumes(monthly):
    volumes = monthly[["ACEITE", "INJ"]].multiply(monthly.MES.dt.days_in_month, axis=0)
    return volumes.groupby(monthly.TERMINACION).sum(min_count=1).div(1000)


def display_map(points, links, outline, labels, evaluated, injectors, all_producers=(), center=None,
                neighbors=None, inspected_pair=None, weighted=None, target=None, volumes=None, hover_weights=None):
    fig = go.Figure()
    weights = weighted if hover_weights is None else hover_weights
    best_links = {}
    if weights is not None and not weights.empty:
        for _, row in weights.sort_values("Índice", ascending=False, kind="stable").iterrows():
            source, producer, score = row["Terminación"], row.Productor, row["Índice"]
            if pd.notna(score):
                best_links.setdefault(source, (score, producer))
                best_links.setdefault(producer, (score, source))

    def alias(well):
        value = points.loc[well].get("POZO")
        return str(value).strip() if pd.notna(value) and str(value).strip() else well

    def marker_data(well):
        totals = volumes.loc[well] if volumes is not None and well in volumes.index else {}
        np_total, winj = totals.get("ACEITE", np.nan), totals.get("INJ", np.nan)
        score, other = best_links.get(well, (np.nan, None))
        return [
            alias(well), well,
            f"{np_total:,.1f} mbl" if pd.notna(np_total) else "Sin dato",
            f"{winj:,.1f} mbl" if pd.notna(winj) else "Sin dato",
            f"{score:.1f}/100 · {alias(other)}" if other is not None else "Sin par evaluado en la capa",
        ]

    marker_hover = ("<b>%{customdata[0]}</b><br>%{customdata[1]}"
                    "<br> Aceite acumulado: %{customdata[2]}<br>Inyección acumulada: %{customdata[3]}"
                    "<br>Mayor índice histórico: %{customdata[4]}<extra></extra>")
    for boundary, name, color in zip(outline, ["Contorno", "Asignación"], ["#ABB8C7", "#65768A"]):
        if {"X", "Y"}.issubset(boundary.columns) and not boundary.empty:
            area = boundary.sort_values("ORDEN") if "ORDEN" in boundary else boundary
            xy = area[["X", "Y"]].apply(pd.to_numeric, errors="coerce").dropna()
            if len(xy):
                xy = pd.concat([xy, xy.iloc[[0]]])
                fig.add_scatter(x=xy.X, y=xy.Y, mode="lines", name=name,
                                line=dict(color=color, width=1, dash="dot"), hoverinfo="skip")
    if center is not None:
        origin = points.loc[center]
        ring = neighbors.loc[neighbors["Primer_anillo"]]
        x, y = [], []
        for row in ring.itertuples():
            x.extend([origin.X, row.X, None])
            y.extend([origin.Y, row.Y, None])
        if x:
            fig.add_scatter(x=x, y=y, mode="lines", name="Primer anillo geométrico",
                            line=dict(color="#9AA8B8", width=1, dash="dot"), hoverinfo="skip")
        other = neighbors.index.difference(set(evaluated) | set(injectors) | set(all_producers))
        if len(other):
            p = points.loc[other]
            fig.add_scatter(x=p.X, y=p.Y, customdata=[marker_data(w) for w in p.index],
                            mode="markers", name="Vecinos de referencia",
                            marker=dict(color="#A6ABB3", size=8, symbol="circle-open"),
                            hovertemplate=marker_hover)
    target = target if target is not None else center
    if inspected_pair is not None:
        origin, dest = points.loc[inspected_pair], points.loc[target]
        fig.add_scatter(x=[origin.X, dest.X], y=[origin.Y, dest.Y], mode="lines",
                        name="Par en revisión", line=dict(color="#FFCB5E", width=2.5, dash="dot"),
                        hovertemplate=f"{inspected_pair} → {target}<extra>Par en revisión</extra>")
    linked_producers = set(links.Productor)
    linked_injectors = {name for row in links.itertuples() for name in row.inyectores}
    if weighted is not None and not weighted.empty:
        seen_groups = set()
        routes = weighted.assign(selected=weighted.Productor.eq(target)).sort_values("selected", kind="stable")
        for _, row in routes.iterrows():
            producer = row["Productor"]
            origin, destination = points.loc[row["Terminación"]], points.loc[producer]
            linked_producers.add(producer)
            linked_injectors.add(row["Terminación"])
            score = row["Índice"]
            selected_producer = producer == target
            name = "Influencia al productor seleccionado" if selected_producer else "Influencia a otros productores"
            origin_well = origin.get("POZO")
            destination_well = destination.get("POZO")
            origin_name = origin_well if pd.notna(origin_well) and str(origin_well).strip() else row["Terminación"]
            destination_name = destination_well if pd.notna(destination_well) and str(destination_well).strip() else producer
            color = "#38E9FF" if selected_producer else "#52F5AA"
            width = 1 + 8 * score / 100
            arrow_x = origin.X + .78 * (destination.X - origin.X)
            arrow_y = origin.Y + .78 * (destination.Y - origin.Y)
            fig.add_scatter(x=[origin.X, arrow_x, destination.X], y=[origin.Y, arrow_y, destination.Y],
                            mode="lines+markers",
                            marker=dict(symbol="arrow", angleref="previous", color=color, size=[0, 19 + width, 0]),
                            name=name, legendgroup=name, showlegend=name not in seen_groups,
                            line=dict(color=color, width=width,
                                      dash="dot" if not selected_producer or score < 60 else "solid"),
                            text=[f"{origin_name} → {destination_name}"]*3,
                            customdata=[[score, row["Meses coincidentes"]]]*3,
                            hovertemplate="<b>%{text}</b><br>Índice %{customdata[0]:.1f}/100"
                                          "<br>%{customdata[1]} meses coincidentes<extra></extra>")
            seen_groups.add(name)
    producers = (set(evaluated) | set(all_producers)) & set(points.index)
    injectors = (set(injectors) | linked_injectors) & set(points.index)
    evaluated = set(evaluated) & producers
    grouped = False
    for row in links.itertuples():
        dest = points.loc[row.Productor]
        color = COLORS["neutral"]
        if pd.notna(row.rho_agua) and row.rho_agua >= .30 and (pd.isna(row.rho_aceite) or row.rho_agua > row.rho_aceite + .15):
            color = COLORS["water"]
        elif pd.notna(row.rho_aceite) and row.rho_aceite >= .30 and (pd.isna(row.rho_agua) or row.rho_aceite > row.rho_agua + .15):
            color = COLORS["oil"]
        grouped = grouped or len(row.inyectores) > 1
        for name in row.inyectores:
            origin = points.loc[name]
            fig.add_scatter(x=[origin.X, dest.X], y=[origin.Y, dest.Y], mode="lines",
                            line=dict(color=color, width=min(8, 1.4 + 7 * row.ganancia),
                                      dash="dash" if len(row.inyectores) > 1 else "solid"),
                            showlegend=False, name=row.grupo,
                            hovertemplate=f'{row.grupo} → {row.Productor}<br>'
                                          f'Ganancia {row.ganancia:.3f} · τ {row.tau:g} meses<extra></extra>')
    seen = {alias(center).upper()} if center is not None else set()
    for name, wells, color, symbol, size in [
        ("Inyectores vinculados", linked_injectors, "#142B57", "triangle-up", 19),
        ("Productores vinculados", linked_producers, "#54F4A4", "circle", 12),
        ("Inyectores con historial", injectors - linked_injectors, "#142B57", "triangle-up", 15),
        ("Productores evaluados", evaluated - linked_producers, "#52BFA1", "circle", 9),
        ("Otros productores", producers - evaluated - linked_producers, "#A6ABB3", "circle", 6),
    ]:
        if wells:
            p = points.loc[sorted(wells)]
            aliases = [alias(well) for well in p.index]
            visible_names = []
            for text in aliases:
                key = text.upper()
                visible_names.append(text if labels and name != "Otros productores" and key not in seen else "")
                if visible_names[-1]:
                    seen.add(key)
            fig.add_scatter(x=p.X, y=p.Y, text=visible_names, customdata=[marker_data(w) for w in p.index],
                            name=name, mode="markers+text" if any(visible_names) else "markers",
                            textposition="top center", textfont=dict(size=13),
                            marker=dict(color=color, size=size, symbol=symbol, line=dict(color="#9CB7E8", width=1.2) if symbol == "triangle-up"
                                      else dict(color="#334155", width=.55)),
                            hovertemplate=marker_hover)
    fig.update_layout(height=780, dragmode="pan", margin=dict(l=20, r=20, t=74, b=18),
                      legend=dict(orientation="h", y=1.02, x=1, xanchor="right"),
                      xaxis=dict(title="UTM X", showline=True, mirror=True),
                      yaxis=dict(title="UTM Y", scaleanchor="x", scaleratio=1, showline=True, mirror=True))
    shown = producers | injectors | linked_producers
    if center is not None:
        origin = points.loc[center]
        fig.add_scatter(x=[origin.X], y=[origin.Y], mode="markers+text" if labels else "markers",
                        name="Pozo central", text=[alias(center)], textposition="top center",
                        customdata=[marker_data(center)], textfont=dict(size=14),
                        marker=dict(color="#F0AD28", size=19, symbol="diamond-open", line=dict(width=2)),
                        hovertemplate=marker_hover)
        shown |= set(neighbors.index) | {center}
    if target is not None and target != center:
        destination = points.loc[target]
        fig.add_scatter(x=[destination.X], y=[destination.Y], mode="markers", name="Productor a evaluar",
                        customdata=[marker_data(target)],
                        marker=dict(color="#FFCB5E", size=18, symbol="square-open", line=dict(width=2)),
                        hovertemplate=marker_hover)
        shown.add(target)
    if shown:
        view = points.loc[sorted(shown)]
        padding = max(220, .09 * max(view.X.max()-view.X.min(), view.Y.max()-view.Y.min()))
        fig.update_xaxes(range=[view.X.min()-padding, view.X.max()+padding])
        fig.update_yaxes(range=[view.Y.min()-padding, view.Y.max()+padding])
    crm_figure(fig, mapa=True)
    return fig, grouped


def history_figure(fit, injection, variable, well):
    rates = fit.rates
    t = rates.index.to_timestamp()
    fig = go.Figure()
    if variable == "Ajuste de líquidos":
        for col, name, color, dash in [
            ("LIQUIDOS", "Líquidos observados", COLORS["text"], "solid"),
            ("CRM", "Estimado por CRM", COLORS["producer"], "solid"),
            ("BASE", "Referencia sin inyección", "#929EAE", "dash"),
        ]:
            fig.add_scatter(x=t, y=rates[col], name=name, mode="lines",
                            line=dict(color=color, dash=dash, width=2.4))
        flagged = rates.loc[rates.EVENTO & rates.LIQUIDOS.notna()]
        fig.add_scatter(x=flagged.index.to_timestamp(), y=flagged.LIQUIDOS, name="Seguimiento",
                        mode="markers", marker=dict(symbol="x", color="#B45309", size=8))
    elif variable == "Aceite y agua":
        for col, name, color in [("ACEITE", "Qo observado", COLORS["oil"]), ("AGUA", "Qw observado", COLORS["water"])]:
            fig.add_scatter(x=t, y=rates[col], name=name, mode="lines", line=dict(color=color, width=2.4))
    else:
        for name in injection:
            fig.add_scatter(x=injection.index.to_timestamp(), y=injection[name], name=name,
                            mode="lines", line=dict(width=2))
    fig.add_vrect(x0=fit.cutoff.to_timestamp(), x1=t[-1], fillcolor="#DBEAF5", opacity=.36,
                  layer="below", line_width=0)
    fig.update_yaxes(title="Gasto (bpd)", rangemode="tozero", showline=True)
    fig.update_xaxes(title="Fecha", showline=True)
    fig.update_layout(title=f"{variable} · {well}", height=460, legend=dict(orientation="h", y=-.22),
                      margin=dict(l=52, r=22, t=95, b=90))
    return crm_figure(fig)


def evidence(well, yac, start, end, load_pressure, load_salinity, load_labs):
    panels = [
        ("Presión del productor", load_pressure(), ["FECHA"], "PRESION", "kgf/cm²", "#865CAD"),
        ("Agua en laboratorio", load_labs(), ["FECHA MUESTREO", "FECHA"], "% AGUA LAB", "%", COLORS["water"]),
        ("Salinidad reportada", load_salinity(), ["FECHA", "FECHA MUESTREO"], "SALINIDAD_PPM", "ppm", "#B56B23"),
    ]
    shown = []
    for title, raw, dates, variable, unit, color in panels:
        date = next((d for d in dates if d in raw), None)
        if date is None or variable not in raw:
            continue
        sample = samples_frame(raw, [well], yac, date)
        sample[variable] = pd.to_numeric(sample[variable], errors="coerce")
        sample = sample.loc[sample.FECHA.dt.to_period("M").between(start, end)].dropna(subset=[variable])
        if sample.empty:
            continue
        if "FUENTE" in sample:
            for source, group in sample.groupby("FUENTE", dropna=False):
                shown.append((title, unit, color, str(source), group, variable))
        else:
            shown.append((title, unit, color, title, sample, variable))
    if not shown:
        st.info("Sin presión, corte de agua de laboratorio o salinidad para esta terminación en el periodo.")
        return
    titles = list(dict.fromkeys(row[0] for row in shown))
    fig = make_subplots(rows=len(titles), cols=1, shared_xaxes=True, subplot_titles=titles)
    for title, unit, color, source, sample, variable in shown:
        row = titles.index(title)+1
        fig.add_scatter(x=sample.FECHA, y=sample[variable], name=source, mode="markers",
                        marker=dict(color=color, size=7), row=row, col=1)
        fig.update_yaxes(title=unit, row=row, col=1)
    fig.update_layout(template="plotly_white", height=220*len(titles)+60, margin=dict(t=40, b=20))
    st.plotly_chart(crm_figure(fig), width="stretch", key="crm_context", theme=None, config={"displaylogo": False})
    st.caption("Mediciones en sus fechas reales. Presión y química aportan contexto para contrastar hipótesis de comunicación.")


def injector_distances(points, members, producer, producers, radius):
    origin = points.loc[producer]
    candidates = points.loc[points.index.intersection(members)].drop(index=producer, errors="ignore").copy()
    if "POZO" in candidates and pd.notna(origin.get("POZO")):
        candidates = candidates.loc[~candidates.POZO.eq(origin.POZO)]
    candidates["Distancia (m)"] = np.hypot(candidates.X-origin.X, candidates.Y-origin.Y)
    candidates = candidates.loc[candidates["Distancia (m)"].gt(1) & candidates["Distancia (m)"].le(radius)]
    if candidates.empty:
        return candidates
    active = points.loc[points.index.intersection(producers).difference([producer])]
    if active.empty:
        return candidates.sort_values("Distancia (m)")

    # Descarta pares cuyo segmento atraviesa el entorno de otro productor.
    # Se ignoran los extremos y el margen transversal es como máximo de 50 m.
    base = origin[["X", "Y"]].to_numpy(dtype=float)
    offsets = active[["X", "Y"]].to_numpy(dtype=float) - base
    vectors = candidates[["X", "Y"]].to_numpy(dtype=float) - base
    distances = candidates["Distancia (m)"].to_numpy()
    fraction = offsets @ vectors.T / distances**2
    cross = np.abs(offsets[:, 0, None]*vectors[:, 1]-offsets[:, 1, None]*vectors[:, 0])/distances
    between = (fraction >= .15) & (fraction <= .85)
    obstructed = (between & (cross <= np.minimum(.12*distances, 50))).any(axis=0)
    return candidates.loc[~obstructed].sort_values("Distancia (m)")


@st.cache_data(show_spinner=False, max_entries=10)
def arrangement_influence(monthly, points, pressure, producers, catalog, start, end, radius):
    results = []
    for producer in producers:
        candidates = injector_distances(points, catalog, producer, producers, radius)
        ranking = influence_scores(monthly, producer, candidates.loc[candidates.index.isin(catalog)],
                                   pressure, start, end, radius)
        if not ranking.empty:
            results.append(ranking.assign(Productor=producer))
    return pd.concat(results, ignore_index=True) if results else pd.DataFrame()


def show(raw, coord, outline, load_log, load_pressure, load_salinity, load_labs, style_filters, mobile=False):
    st.markdown(CRM_STYLE, unsafe_allow_html=True)
    st.markdown("<div class='section-title'>Conectividad de inyección · CRM</div>", unsafe_allow_html=True)
    st.caption("Influencia inferida de inyectores sobre los líquidos producidos, con validación en meses posteriores.")
    monthly, conflicts = load_monthly(raw)
    if monthly.empty:
        st.info("Sin registros mensuales utilizables.")
        return
    reservoir = sorted(monthly.YACIMIENTO.unique())
    filters, main = (st.container(), st.container()) if mobile else st.columns([.24, .76], gap="medium")
    with filters:
        if not mobile:
            style_filters()
        st.markdown('<div class="map-panel-section">Filtros</div>', unsafe_allow_html=True)
        yac = st.selectbox("Yacimiento del mapa", reservoir, index=reservoir.index("JSA") if "JSA" in reservoir else 0,
                           key="crm_yac")
        field = monthly.loc[monthly.YACIMIENTO.eq(yac)]
        points = locations(coord, field.TERMINACION.unique(), yac).set_index("TERMINACION")
        producers = set(field.loc[field.LIQUIDOS.gt(0) & ~field.INJ.gt(0), "TERMINACION"])
        centers = sorted(producers.intersection(points.index))
        if not centers:
            main.info("Sin productores con historia y coordenadas utilizables en este yacimiento.")
            return

        def well_name(name):
            if name is None:
                return "Selecciona un pozo"
            alias = points.loc[name].get("POZO")
            return f"{alias} · {name}" if pd.notna(alias) and str(alias).strip() else name

        center = st.selectbox("Pozo central", [None, *centers], format_func=well_name, key=f"crm_center_{yac}")
        if center is None:
            main.info("Selecciona el productor central para ver su arreglo y periodo de producción.")
            return
        ring_radius = st.slider("Radio desde el pozo central (m)", 200, 2500, 650, step=50, key="crm_pattern_radius")
        first_ring = st.checkbox("Solo primer anillo", value=False, key="crm_first_ring")
        labels = st.checkbox("Mostrar nombres de pozos", value=True, key="crm_labels")
        ninj, radius = 5, 1400
        if st.checkbox("Mostrar opciones adicionales", key="crm_advanced"):
            ninj = st.slider("Inyectores por productor", 1, 8, ninj, key="crm_max_inj")
            radius = st.slider("Límite adicional entre pares (m)", 200, 5000, radius, step=100, key="crm_pair_radius",
                               help="Complementa el espaciamiento calculado. Se aplica el límite más corto.")

    neighbors = well_pattern(points, center, ring_radius)
    first_distances = neighbors.loc[neighbors["Primer_anillo"], "Distancia (m)"]
    spacing = first_distances.median()
    if pd.notna(spacing):
        radius = min(radius, 1.20*spacing)
    if first_ring:
        neighbors = neighbors.loc[neighbors["Primer_anillo"]]
    members = [center, *neighbors.index]
    field_window, start, end, matched_months = align_pattern_production(field, center, members)
    coverage = pattern_coverage(field_window, start, end)
    active_producers = set(field_window.loc[
        field_window.LIQUIDOS.gt(0) & ~field_window.INJ.gt(0), "TERMINACION"
    ])
    choices = [center, *[name for name in neighbors.index if name in active_producers]]
    with filters:
        target = st.selectbox("Productor a evaluar", choices, format_func=well_name,
                              key=f"crm_response_well_{yac}_{center}",
                              help="Productores del arreglo con líquidos en los meses comparables del pozo central.")

        map_type = st.selectbox("Capas del mapa", [
            "Influencia histórica de todo el arreglo",
            "Influencia histórica en el productor seleccionado",
            "Vínculos CRM validados",
        ], key="crm_arrangement_map_type")

    candidates = injector_distances(points, members, target, active_producers, radius)
    all_links = map_type == "Influencia histórica de todo el arreglo"
    individual_links = map_type == "Influencia histórica en el productor seleccionado"
    is_weighted = all_links or individual_links
    with main:
        catalog = field.loc[field.INJ.gt(0), "TERMINACION"].unique()
        pressure = load_pattern_pressure(load_pressure, members, yac)
        network = pd.DataFrame()
        if all_links:
            network = arrangement_influence(field_window, points.loc[members], pressure, tuple(choices),
                                            tuple(catalog), start, end, radius)
            ranking = network.loc[network.Productor.eq(target)] if not network.empty else network
        else:
            ranking = influence_scores(field_window, target, candidates.loc[candidates.index.isin(catalog)],
                                       pressure, start, end, radius).assign(Productor=target)
        ranked = ranking.dropna(subset=["Índice"]) if not ranking.empty else ranking
        historical_links = network.dropna(subset=["Índice"]) if not network.empty else pd.DataFrame()
        st.caption(f"Periodo de producción de {well_name(center)}: {start} a {end} · {matched_months} meses con dato.")
        st.caption(f"Arreglo centrado en {well_name(center)} · {len(neighbors)} vecinos dentro de {ring_radius:,} m.")
        if pd.notna(spacing):
            st.caption(f"Espaciamiento del primer anillo: {spacing:,.0f} m. Límite entre pares: {radius:,.0f} m. "
                       "Se admite hasta 20 % de variación geométrica y se excluyen pares con un productor intermedio.")
        st.caption("Los productores se comparan en los meses con datos de líquidos del pozo central. "
                   "La inyección conserva su secuencia mensual dentro del periodo.")
        with st.expander("Cobertura histórica de inyección y producción"):
            st.plotly_chart(crm_figure(display_coverage(coverage, start, end)), width="stretch",
                            key="crm_coverage", theme=None, config={"displaylogo": False})
            st.caption("Los huecos de inyección se conservan. Un mes sin reporte del pozo central queda fuera de la comparación de producción.")
        if end.ordinal-start.ordinal+1 < MIN_TRAIN+MIN_TEST+WARMUP:
            st.info("La historia del pozo central es corta para calibrar y validar el CRM. El arreglo y sus datos observados se muestran abajo.")
        log = load_log()
        if log.empty:
            st.warning("No se cargaron Seguimiento ni los eventos de campaña. Los meses con intervenciones y cierres requieren revisión manual.")
        else:
            last_event = pd.to_datetime(log.FECHA, errors="coerce").max()
            if pd.notna(last_event):
                st.caption(f"Último evento disponible de Seguimiento, TERM o RMA: {last_event:%d/%m/%Y}.")
        with st.spinner("Estimando y validando conexiones…"):
            fits, diagnostics, events = analyze(field_window, points, log, start, end, radius, ninj)
        links = pd.concat([fit.links.assign(Productor=w) for w, fit in fits.items()], ignore_index=True) if fits else pd.DataFrame(columns=["Productor", "inyectores"])
        supported = links.loc[links.soporte] if not links.empty else links
        for column, title, value in zip(st.columns(4), [
            "Inyectores con coincidencia", "Modelos CRM ajustados", "Vínculos CRM validados", "Filas en conflicto¹"
        ], [len(ranked), len(fits), len(supported), conflicts]):
            with column:
                crm_kpi(title, str(value))

        selected_links = supported.loc[supported.Productor.eq(target)]
        st.caption(f"Productor a evaluar: {well_name(target)}. Vínculos CRM para este productor: "
                   f"{len(selected_links)} de {len(supported)} en el arreglo. "
                   "Este conteo mide validación de líquidos. La respuesta observada compara también aceite, agua y presión.")
        map_slot = st.container()
        response_slot = st.container()
        if not ranking.empty:
            st.subheader(f"Peso histórico por inyector · {well_name(target)}")
            columns = ["Prioridad", "Pozo", "Índice", "Nivel histórico", "Meses coincidentes",
                       "Inyección coincidente (mbl)", "Meses de preinyección", "Atribución individual", "Estado"]
            crm_table(ranking[columns].style)
            st.caption("El orden compara respaldo histórico. Mayor: 80 a 100 puntos. Intermedio: 60 a menos de 80. "
                       "Menor: menos de 60. El grosor del mapa representa este índice.")
            with st.expander("Desglose del índice y evidencia individual"):
                detail_columns = ["Pozo", "Distancia (m)", "Meses comparables", "Coincidencia /40", "Volumen /15",
                                  "Preinyección /15", "Presión /15", "Agua /15", "Meses para contraste",
                                  "Cambios propios", "Correlación con otros inyectores",
                                  "Respuesta de líquidos al mes siguiente", "Atribución individual"]
                crm_table(ranking[detail_columns].style)
                st.caption("El contraste individual separa los cambios mensuales del inyector de los cambios conjuntos "
                           "de los demás. Examina la respuesta de líquidos un mes después. Exige al menos 18 meses completos "
                           "y seis cambios propios para evaluar la señal. La coincidencia de presión y agua puede ser compartida.")
            if ranked.empty:
                st.info("El arreglo no tiene inyección positiva simultánea con la producción observada del productor seleccionado.")
        else:
            st.info("Sin pozos con historial de inyección dentro del alcance entre pares.")
        inspected_pair = central_pair_panel(
            field_window, target, candidates, events, start, end, radius, pressure, ranking, response_slot
        )
        candidates_on_map = historical_links if all_links else ranked
        available = sorted(candidates_on_map.Terminación.unique()) if is_weighted and not candidates_on_map.empty else (
            sorted({w for item in selected_links.inyectores for w in item}) if not is_weighted else []
        )
        with filters:
            focus = st.selectbox("Inyector del mapa", [None, *available],
                                 format_func=lambda x: x or "Todos", key=f"crm_map_iny_{yac}_{center}_{target}_{map_type}")
        weighted = candidates_on_map if focus is None or candidates_on_map.empty else (
            candidates_on_map.loc[candidates_on_map.Terminación.eq(focus)]
        )
        if is_weighted:
            visible = supported.iloc[:0]
        else:
            visible = selected_links if focus is None else selected_links.loc[selected_links.inyectores.map(lambda names: focus in names)]
        historical_injectors = field_window.loc[field_window.INJ.gt(0), "TERMINACION"].unique()
        historical_producers = field_window.loc[field_window.LIQUIDOS.gt(0), "TERMINACION"].unique()
        fig, grouped = display_map(points, visible, outline, labels, diagnostics.Productor,
                                   historical_injectors, historical_producers, center, neighbors, inspected_pair,
                                   weighted if is_weighted else None, target=target,
                                   volumes=cumulative_volumes(field.loc[field.TERMINACION.isin(members)]),
                                   hover_weights=weighted if is_weighted else ranked)
        with map_slot:
            st.plotly_chart(fig, width="stretch", key="crm_map", theme=None,
                            config={"displaylogo": False, "scrollZoom": True})
            if is_weighted:
                st.caption("Las líneas cian llegan al productor seleccionado. Las verdes punteadas llegan a otros productores. "
                           "Las flechas indican la dirección inferida del frente, del inyector al productor. El grosor indica el índice histórico. Las líneas cian con índice menor de 60 también son punteadas. "
                           "Al pasar el cursor sobre un pozo se muestra su acumulada del yacimiento y su mayor índice en la capa. "
                           "Los segmentos unen vecinos a un espaciamiento. La línea gris marca el primer anillo y la ámbar señala el par en revisión.")
                if all_links and not weighted.empty:
                    balance = weighted[["Terminación", "Pozo", "Productor", "Índice", "Meses coincidentes",
                                        "Nivel histórico", "Atribución individual"]].copy()
                    balance["Productor"] = balance.Productor.map(well_name)
                    balance = balance.rename(columns={"Pozo": "Inyector", "Terminación": "Terminación del inyector"})
                    with st.expander(f"Pares visibles en el arreglo ({len(balance)})"):
                        crm_table(balance.sort_values(["Productor", "Índice"], ascending=[True, False]).style)
            else:
                st.caption("Verde: asociación más clara con aceite. Azul: asociación más clara con agua. Violeta: señal mixta o incierta."
                           + (" La línea discontinua representa un grupo de inyectores." if grouped else ""))
        roster = pattern_table(neighbors, center, points, field_window, diagnostics, supported)
        crm_table(roster.style)
        if not field_window.empty:
            st.plotly_chart(pattern_chart(field_window, pd.period_range(start, end, freq="M")), width="stretch",
                            key="crm_pattern_history", theme=None, config={"displaylogo": False})
            st.caption("La gráfica suma los registros observados. El número de registros puede variar por mes y se muestra al pasar el cursor.")
        st.caption("Las líneas grises describen la geometría del arreglo. Las conexiones de color representan influencia histórica inferida entre pozos.")
        if supported.empty:
            st.caption("El ajuste de líquidos no produjo vínculos CRM validados en el periodo.")
        else:
            summary = (supported.groupby("grupo", sort=False)
                       .agg(Productores=("Productor", "nunique"),
                            Ganancia_mediana=("ganancia", "median"),
                            Variacion_mediana=("variacion", "median"))
                       .sort_values(["Productores", "Ganancia_mediana"], ascending=False))
            summary = summary.reset_index().rename(columns={
                "grupo": "Inyector o grupo", "Ganancia_mediana": "Ganancia mediana",
                "Variacion_mediana": "Variación mediana del aporte (bpd)",
            }).round(2)
            crm_table(summary.style)

        with st.expander("Cobertura por productor y criterios"):
            crm_table(diagnostics.style)
            st.caption("¹ Filas conflictivas en toda la historia cargada. Los duplicados exactos se colapsan y los meses con volúmenes contradictorios quedan ausentes.")
            st.markdown(
                "**Modelo.** Ajuste no negativo de aportes de inyección sobre líquidos totales y una tendencia base. "
                "Se conserva la ausencia de datos y se dejan 12 meses de preparación tras cada hueco en las entradas. "
                "Se excluyen del ajuste meses del productor con incidencias operativas detectadas en Seguimiento o con inyección propia positiva. "
                "La constante de respuesta se elige dentro de la calibración. El último 25 % del calendario se reserva para validación.\n\n"
                "**Conexión respaldada.** Al menos 30 meses de calibración y 12 de validación, mejora de al menos 10 % en error absoluto medio, "
                "ganancia ≥0.025, aporte variable de al menos 2 bpd en validación, señal positiva estable en ambas mitades de calibración y mejora al incorporar ese vínculo frente al modelo que lo omite. "
                "Los inyectores con cambios casi simultáneos se agrupan cuando la correlación de sus diferencias mensuales alcanza 0.90. "
                "Los vínculos representan evidencia histórica de comunicación. Para ubicar trayectorias de flujo se requieren controles de geología, presión o trazadores."
            )
        if target not in fits:
            st.caption("El ajuste CRM conjunto del productor seleccionado requiere más meses válidos. "
                       "El índice histórico y la comparación por par se muestran arriba cuando hay datos.")
            return
        st.subheader(f"Validación CRM conjunta · {well_name(target)}")
        well = target
        fit = fits[well]
        detail = fit.links.copy()
        detail["Estado"] = np.where(detail.soporte, "Respaldado", "Evidencia insuficiente")
        detail = detail.rename(columns={
            "grupo": "Inyector o grupo", "ganancia": "Ganancia", "tau": "τ (meses)",
            "variacion": "Variación del aporte (bpd)", "impacto": "Mejora MAE del vínculo (bpd)",
            "rho_aceite": "ρ aceite", "rho_agua": "ρ agua",
        })
        cols = ["Inyector o grupo", "Ganancia", "τ (meses)", "Variación del aporte (bpd)", "Mejora MAE del vínculo (bpd)", "ρ aceite", "ρ agua", "Estado"]
        p1, p2, p3 = st.columns(3)
        p1.metric("MAE CRM · validación", f"{fit.crm_error:,.1f} bpd")
        p2.metric("MAE referencia", f"{fit.baseline_error:,.1f} bpd")
        p3.metric("Meses calibración / validación", f"{fit.n_train} / {fit.n_test}")
        crm_table(detail[cols].round(3).style)
        st.caption("La ganancia expresa cambio estimado de líquidos por unidad de inyección, ambos en bpd de superficie. "
                   "ρ aceite y ρ agua son asociaciones de cambios mensuales en validación. El periodo sombreado se reservó para evaluar el modelo.")
        members = sorted({name for group in fit.links.inyectores for name in group})
        injection = field_window.loc[field_window.TERMINACION.isin(members)].pivot(
            index="MES", columns="TERMINACION", values="INJ").reindex(fit.rates.index)
        graph = st.radio("Gráfica", ["Ajuste de líquidos", "Aceite y agua", "Inyección"],
                         horizontal=True, key="crm_history_graph")
        st.plotly_chart(history_figure(fit, injection, graph, well), width="stretch", key="crm_history",
                        theme=None, config={"displaylogo": False, "scrollZoom": True})
        with st.expander("Seguimiento del productor"):
            history = events.loc[events.TERMINACION.eq(well) & events.MES.between(start, end),
                                 ["FECHA", "ACTIVIDAD", "OPERATIVO"]].sort_values("FECHA", ascending=False)
            if history.empty:
                st.info("Sin actividades documentadas en el periodo.")
            else:
                crm_table((history.rename(columns={"FECHA": "Fecha", "ACTIVIDAD": "Actividad",
                                                    "OPERATIVO": "Evento operativo"})).style)
        if st.checkbox("Ver presiones y muestras del productor", key="crm_samples"):
            evidence(well, yac, start, end, load_pressure, load_salinity, load_labs)


load_monthly = st.cache_data(show_spinner=False, max_entries=2)(prepare_monthly)
