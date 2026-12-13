"""Identidad y contadores del resumen de Mapas."""
import pandas as pd
from estados_pozos import clave


def preparar_identidad_mapa(datos):
    """Conserva sufijos de la terminacion y separa etiquetas de pozos vecinos."""
    r = datos.copy()
    if "TERMINACION" in r:
        partes = r.TERMINACION.fillna("").astype(str).str.strip().str.upper().str.extract(
            r"^(CONST|TMLP|CHAMPAYAN|PEDRERA)_([0-9]+[A-Z0-9]*)_[A-Z0-9]+$")
        prefijo = partes[0].map({"CONST":"C", "TMLP":"T", "CHAMPAYAN":"CH", "PEDRERA":"P"})
        correcto = prefijo + "-" + partes[1]
        if "POZO" not in r:
            r["POZO"] = correcto
        else:
            r["POZO"] = correcto.combine_first(r.POZO)
    nombres = clave(r.POZO)
    raiz = nombres.str.replace(r"[A-Z]+$", "", regex=True)
    con_sufijo = raiz.ne(nombres) & raiz.isin(nombres)
    raices_vecinas = set(raiz[con_sufijo])
    r["POSICION_NOMBRE"] = "top center"
    r.loc[nombres.isin(raices_vecinas), "POSICION_NOMBRE"] = "top left"
    r.loc[con_sufijo, "POSICION_NOMBRE"] = "bottom right"
    return r


def combinar_agua_grid(mapa, muestras):
    """Prioriza el ultimo muestreo valido por terminacion y yacimiento."""
    result = mapa.copy()
    result["FUENTE_WC_GRID"] = "Historia mensual"
    result["FECHA_WC_LAB"] = pd.NaT
    if muestras.empty:
        return result

    samples = muestras.copy()
    samples["_TERM_WC"] = clave(samples["TERMINACION"])
    if "YACIMIENTO" in samples:
        yac = clave(samples["YACIMIENTO"]).replace("", pd.NA)
    else:
        yac = pd.Series(pd.NA, index=samples.index, dtype="string")
    suffix = samples["TERMINACION"].astype("string").str.strip().str.extract(r"[_-]\s*([A-Za-z][A-Za-z0-9]*)$", expand=False)
    samples["_YAC_WC"] = yac.fillna(clave(suffix)).replace("", pd.NA)
    samples["FECHA MUESTREO"] = pd.to_datetime(samples["FECHA MUESTREO"], errors="coerce").dt.normalize()
    samples["% AGUA LAB"] = pd.to_numeric(samples["% AGUA LAB"], errors="coerce")
    samples = samples.loc[samples["_TERM_WC"].ne("") & samples["_YAC_WC"].notna()
                          & samples["FECHA MUESTREO"].notna() & samples["% AGUA LAB"].between(0, 100)]

    keys = ["_TERM_WC", "_YAC_WC"]
    lab = (samples.groupby(keys + ["FECHA MUESTREO"], as_index=False)["% AGUA LAB"].mean()
           .sort_values("FECHA MUESTREO").drop_duplicates(keys, keep="last").set_index(keys))
    lookup = pd.MultiIndex.from_arrays([clave(result["TERMINACION"]), clave(result["YACIMIENTO"])])
    values = lab.reindex(lookup).reset_index(drop=True)
    use_lab = values["% AGUA LAB"].notna().to_numpy()
    result.loc[use_lab, "ULTIMO_WC"] = values.loc[use_lab, "% AGUA LAB"].to_numpy()
    result.loc[use_lab, "FUENTE_WC_GRID"] = "Laboratorio"
    result.loc[use_lab, "FECHA_WC_LAB"] = values.loc[use_lab, "FECHA MUESTREO"].to_numpy()
    return result


def contadores_estados(mapa, colores, estados_activos=None):
    """Cuenta pozos fisicos unicos dentro del yacimiento y filtros actuales."""
    grupos = [
        ("Operando", ("OP",)),
        ("CCP", ("CCP",)),
        ("CSP", ("CSP",)),
        ("Inyector de Agua", ("IA", "INY")),
        ("Prog. Taponamiento", ("PROG TAPONAMIENTO",)),
        ("Taponados", ("TAPONADO",)),
    ]
    for etiqueta, estado in [("Inyector de Agua Operando", "IA OPERANDO"),
                              ("Improductivos", "IMPRODUCTIVO"), ("No operando", "NOP")]:
        if mapa.ESTADO_MAPA.eq(estado).any():
            grupos.append((etiqueta, (estado,)))
    visibles = mapa if estados_activos is None else mapa.loc[mapa.ESTADO_MAPA.isin(estados_activos)]
    resultado = []
    for etiqueta, estados in grupos:
        pozos = visibles.loc[visibles.ESTADO_MAPA.isin(estados), "POZO"]
        numero = clave(pozos).replace("", pd.NA).nunique()
        resultado.append((etiqueta, numero, colores[estados[0]]))
    return resultado
