"""Aplicación Streamlit para análisis exploratorio automático de archivos tabulares."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Explorador automático de datos",
    page_icon="📊",
    layout="wide",
)

DATE_HINTS = ("fecha", "date")
MAX_CATEGORIAS_GRAFICO = 30


@st.cache_data(show_spinner=False)
def leer_dataset(contenido: bytes, extension: str) -> pd.DataFrame:
    """Lee un archivo desde memoria y devuelve un DataFrame."""
    buffer = BytesIO(contenido)
    extension = extension.lower()
    if extension == ".csv":
        # sep=None permite inferir coma, punto y coma, tabulación, entre otros.
        try:
            return pd.read_csv(buffer, sep=None, engine="python")
        except UnicodeDecodeError:
            buffer.seek(0)
            return pd.read_csv(buffer, sep=None, engine="python", encoding="latin-1")
    if extension == ".xlsx":
        return pd.read_excel(buffer, engine="openpyxl")
    if extension == ".xls":
        return pd.read_excel(buffer, engine="xlrd")
    raise ValueError("Formato no admitido. Use CSV, XLSX o XLS.")


@st.cache_data(show_spinner=False)
def preparar_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza encabezados e intenta convertir columnas candidatas a fecha."""
    resultado = df.copy()
    resultado.columns = [str(col).strip() for col in resultado.columns]

    # Pandas admite nombres repetidos en algunos escenarios; se hacen únicos para
    # que filtros y gráficos puedan identificar cada columna sin ambigüedad.
    vistos: dict[str, int] = {}
    nombres_unicos = []
    for nombre in resultado.columns:
        contador = vistos.get(nombre, 0)
        nombres_unicos.append(nombre if contador == 0 else f"{nombre}_{contador + 1}")
        vistos[nombre] = contador + 1
    resultado.columns = nombres_unicos

    for columna in resultado.columns:
        if any(pista in columna.lower() for pista in DATE_HINTS):
            serie = resultado[columna]
            if pd.api.types.is_datetime64_any_dtype(serie):
                continue
            no_nulos = serie.dropna()
            if no_nulos.empty:
                continue
            convertida = pd.to_datetime(serie, errors="coerce", format="mixed")
            # Se convierte solo si la gran mayoría de los valores existentes parece fecha.
            proporcion_valida = convertida.notna().sum() / len(no_nulos)
            if proporcion_valida >= 0.80:
                resultado[columna] = convertida
    return resultado


def tipo_analitico(serie: pd.Series) -> str:
    """Interpreta el tipo de una serie sin cambiar sus valores."""
    if pd.api.types.is_bool_dtype(serie):
        return "Booleana"
    if pd.api.types.is_datetime64_any_dtype(serie):
        return "Fecha/hora"
    if pd.api.types.is_numeric_dtype(serie):
        return "Numérica"
    if isinstance(serie.dtype, pd.CategoricalDtype):
        return "Categórica"

    no_nulos = serie.dropna()
    if no_nulos.empty:
        return "Texto"
    unicos = no_nulos.nunique(dropna=True)
    proporcion = unicos / len(no_nulos)
    return "Categórica" if unicos <= 50 and proporcion <= 0.50 else "Texto"


def columnas_por_tipo(df: pd.DataFrame, tipos: Iterable[str]) -> list[str]:
    tipos = set(tipos)
    return [col for col in df.columns if tipo_analitico(df[col]) in tipos]


def resumen_tipos(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Variable": df.columns,
            "Tipo Pandas": [str(df[col].dtype) for col in df.columns],
            "Tipo analítico": [tipo_analitico(df[col]) for col in df.columns],
            "Valores no nulos": [int(df[col].notna().sum()) for col in df.columns],
            "Valores únicos": [int(df[col].nunique(dropna=True)) for col in df.columns],
        }
    )


def resumen_faltantes(df: pd.DataFrame) -> pd.DataFrame:
    faltantes = df.isna().sum()
    denominador = len(df) if len(df) else 1
    return (
        pd.DataFrame(
            {
                "Variable": faltantes.index,
                "Valores faltantes": faltantes.values.astype(int),
                "Porcentaje faltante": (faltantes.values / denominador * 100),
            }
        )
        .sort_values("Valores faltantes", ascending=False)
        .reset_index(drop=True)
    )


def a_csv_utf8_bom(df: pd.DataFrame) -> bytes:
    """Genera un CSV en memoria compatible con Excel, sin índice."""
    return df.to_csv(index=False).encode("utf-8-sig")


def aplicar_filtros(df: pd.DataFrame) -> pd.DataFrame:
    """Construye controles laterales y devuelve los registros filtrados."""
    filtrado = df.copy()
    fechas = columnas_por_tipo(df, ["Fecha/hora"])
    categoricas = columnas_por_tipo(df, ["Categórica", "Booleana"])
    numericas = columnas_por_tipo(df, ["Numérica"])

    st.sidebar.header("Filtros interactivos")

    if fechas:
        with st.sidebar.expander("Filtros por fecha"):
            seleccion_fechas = st.multiselect(
                "Variables de fecha", fechas, key="columnas_fecha"
            )
            for columna in seleccion_fechas:
                valores = df[columna].dropna()
                if valores.empty:
                    st.info(f"{columna}: no tiene fechas válidas.")
                    continue
                minimo, maximo = valores.min().date(), valores.max().date()
                inicio = st.date_input(
                    f"Fecha inicial · {columna}", minimo, min_value=minimo,
                    max_value=maximo, key=f"fi_{columna}"
                )
                fin = st.date_input(
                    f"Fecha final · {columna}", maximo, min_value=minimo,
                    max_value=maximo, key=f"ff_{columna}"
                )
                if inicio > fin:
                    st.warning(f"{columna}: la fecha inicial supera la final.")
                    filtrado = filtrado.iloc[0:0]
                else:
                    serie = filtrado[columna]
                    mascara = serie.isna() | serie.dt.date.between(inicio, fin)
                    filtrado = filtrado[mascara]

    if categoricas:
        with st.sidebar.expander("Filtros categóricos"):
            seleccion_cat = st.multiselect(
                "Variables categóricas", categoricas, key="columnas_cat"
            )
            for columna in seleccion_cat:
                opciones = df[columna].dropna().unique().tolist()
                opciones = sorted(opciones, key=lambda x: str(x))
                elegidas = st.multiselect(
                    f"Categorías · {columna}", opciones, default=opciones,
                    key=f"cat_{columna}"
                )
                # Los faltantes se conservan; si no se elige nada, no se filtra.
                if elegidas:
                    filtrado = filtrado[
                        filtrado[columna].isin(elegidas) | filtrado[columna].isna()
                    ]

    if numericas:
        with st.sidebar.expander("Filtros numéricos"):
            seleccion_num = st.multiselect(
                "Variables numéricas", numericas, key="columnas_num"
            )
            for columna in seleccion_num:
                valores = df[columna].dropna()
                if valores.empty:
                    st.info(f"{columna}: no tiene valores numéricos válidos.")
                    continue
                minimo, maximo = float(valores.min()), float(valores.max())
                if np.isclose(minimo, maximo):
                    st.caption(f"{columna}: valor constante ({minimo:g}).")
                    continue
                rango = st.slider(
                    f"Rango · {columna}", min_value=minimo, max_value=maximo,
                    value=(minimo, maximo), key=f"num_{columna}"
                )
                filtrado = filtrado[
                    filtrado[columna].isna()
                    | filtrado[columna].between(rango[0], rango[1])
                ]

    st.sidebar.metric("Registros resultantes", f"{len(filtrado):,}")
    return filtrado


def detectar_atipicos(
    df: pd.DataFrame, columnas: list[str], factor: float
) -> pd.DataFrame:
    """Devuelve una fila por cada detección atípica mediante IQR."""
    bloques = []
    for columna in columnas:
        serie = df[columna].dropna()
        if serie.empty:
            continue
        q1, q3 = serie.quantile([0.25, 0.75])
        iqr = q3 - q1
        inferior = q1 - factor * iqr
        superior = q3 + factor * iqr
        mascara = df[columna].notna() & (
            (df[columna] < inferior) | (df[columna] > superior)
        )
        if mascara.any():
            bloque = df.loc[mascara].copy()
            bloque.insert(0, "Fila original", bloque.index)
            bloque.insert(1, "Variable atípica", columna)
            bloque.insert(2, "Valor detectado", df.loc[mascara, columna].values)
            bloque.insert(3, "Límite inferior", inferior)
            bloque.insert(4, "Límite superior", superior)
            bloques.append(bloque.reset_index(drop=True))
    return pd.concat(bloques, ignore_index=True) if bloques else pd.DataFrame()


st.title("📊 Explorador automático de datos")
st.write(
    "Carga un archivo tabular para obtener un análisis exploratorio automático, "
    "aplicar filtros, visualizar patrones y descargar resultados."
)

archivo = st.sidebar.file_uploader(
    "Cargar dataset", type=["csv", "xlsx", "xls"],
    help="Formatos admitidos: CSV, XLSX y XLS."
)

if archivo is None:
    st.info("Para comenzar, carga un archivo desde la barra lateral.")
    c1, c2, c3 = st.columns(3)
    c1.markdown("### 1. Cargar\nSelecciona un archivo **CSV, XLSX o XLS**.")
    c2.markdown("### 2. Explorar\nRevisa calidad, estadísticas, gráficos y correlaciones.")
    c3.markdown("### 3. Descargar\nExporta los datos filtrados y los valores atípicos.")
    st.subheader("Análisis disponibles")
    st.markdown(
        "- Dimensiones, tipos de variables e indicadores generales.\n"
        "- Duplicados, faltantes y estadísticas descriptivas.\n"
        "- Distribuciones, correlaciones y detección de valores atípicos.\n"
        "- Filtros interactivos y tabla ordenable."
    )
    st.warning(
        "Privacidad: evita cargar información personal, confidencial o sensible. "
        "Los datos se procesan durante la sesión."
    )
    st.stop()

try:
    extension = Path(archivo.name).suffix.lower()
    df_original = preparar_dataset(leer_dataset(archivo.getvalue(), extension))
except Exception as error:
    st.error(
        "No fue posible procesar el archivo. Verifica que el formato corresponda "
        f"con su extensión y que no esté dañado. Detalle: {error}"
    )
    st.stop()

if df_original.empty or df_original.shape[1] == 0:
    st.warning("El archivo está vacío o no contiene una tabla utilizable.")
    st.stop()

st.sidebar.success(f"Archivo cargado: {archivo.name}")
df = aplicar_filtros(df_original)

if df.empty:
    st.warning(
        "Los filtros no producen registros. Ajusta los filtros de la barra lateral "
        "para continuar con el análisis."
    )
    st.stop()

st.sidebar.download_button(
    "Descargar datos filtrados",
    data=a_csv_utf8_bom(df),
    file_name="datos_filtrados.csv",
    mime="text/csv",
    use_container_width=True,
)

filas, columnas = df.shape
duplicados = int(df.duplicated().sum())
total_faltantes = int(df.isna().sum().sum())
metricas = st.columns(4)
metricas[0].metric("Número de filas", f"{filas:,}")
metricas[1].metric("Número de columnas", f"{columnas:,}")
metricas[2].metric("Duplicados completos", f"{duplicados:,}")
metricas[3].metric("Celdas faltantes", f"{total_faltantes:,}")

st.caption(
    f"Archivo: **{archivo.name}** · Dimensiones filtradas: **{filas:,} filas × "
    f"{columnas:,} columnas**"
)

(
    tab_resumen, tab_calidad, tab_estadisticas, tab_distribuciones,
    tab_correlaciones, tab_atipicos, tab_tabla
) = st.tabs(
    [
        "Resumen y tipos", "Calidad de datos", "Estadísticas", "Distribuciones",
        "Correlaciones", "Valores atípicos", "Tabla ordenable"
    ]
)

with tab_resumen:
    st.subheader("Dimensiones del dataset")
    st.write(f"**Archivo:** {archivo.name}")
    st.write(f"**Filas:** {df.shape[0]:,} | **Columnas:** {df.shape[1]:,}")
    st.subheader("Tipos de variables")
    st.dataframe(resumen_tipos(df), use_container_width=True, hide_index=True)

with tab_calidad:
    st.subheader("Registros duplicados")
    involucrados = df[df.duplicated(keep=False)]
    if involucrados.empty:
        st.success("No se encontraron registros completamente duplicados.")
    else:
        st.warning(
            f"Se detectaron {duplicados:,} duplicados posteriores al primer registro "
            f"y {len(involucrados):,} registros involucrados."
        )
        st.dataframe(involucrados, use_container_width=True)

    st.subheader("Valores faltantes")
    faltantes = resumen_faltantes(df)
    st.dataframe(
        faltantes.style.format({"Porcentaje faltante": "{:.2f}%"}),
        use_container_width=True, hide_index=True
    )
    fig_faltantes = px.bar(
        faltantes, x="Variable", y="Porcentaje faltante",
        title="Porcentaje de valores faltantes por variable",
        labels={"Porcentaje faltante": "Porcentaje (%)"}
    )
    fig_faltantes.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig_faltantes, use_container_width=True)

with tab_estadisticas:
    st.subheader("Estadísticas descriptivas")
    alcance = st.radio(
        "Variables a resumir",
        ["Todas las variables", "Solo variables numéricas", "Solo variables categóricas"],
        horizontal=True,
    )
    numericas = columnas_por_tipo(df, ["Numérica"])
    categoricas = columnas_por_tipo(df, ["Categórica", "Texto", "Booleana"])
    try:
        if alcance in ("Todas las variables", "Solo variables numéricas"):
            st.markdown("#### Variables numéricas")
            if not numericas:
                st.info("El dataset filtrado no contiene variables numéricas.")
            else:
                estad_num = df[numericas].describe().T.rename(
                    columns={
                        "count": "Conteo", "mean": "Media", "std": "Desv. estándar",
                        "min": "Mínimo", "25%": "Primer cuartil", "50%": "Mediana",
                        "75%": "Tercer cuartil", "max": "Máximo"
                    }
                )
                st.dataframe(estad_num, use_container_width=True)
        if alcance in ("Todas las variables", "Solo variables categóricas"):
            st.markdown("#### Variables categóricas y de texto")
            if not categoricas:
                st.info("El dataset filtrado no contiene variables categóricas o de texto.")
            else:
                estad_cat = df[categoricas].describe(include="all").T
                estad_cat = estad_cat.rename(
                    columns={
                        "count": "Conteo", "unique": "Valores únicos",
                        "top": "Categoría más frecuente", "freq": "Frecuencia dominante"
                    }
                )
                columnas_cat = [
                    c for c in ["Conteo", "Valores únicos", "Categoría más frecuente", "Frecuencia dominante"]
                    if c in estad_cat.columns
                ]
                st.dataframe(estad_cat[columnas_cat], use_container_width=True)
    except Exception as error:
        st.error(f"No fue posible calcular las estadísticas seleccionadas: {error}")

with tab_distribuciones:
    st.subheader("Distribuciones")
    variable = st.selectbox("Selecciona una variable", df.columns)
    clase = tipo_analitico(df[variable])
    if clase == "Numérica":
        intervalos = st.slider("Número de intervalos", 5, 100, 30)
        histograma = px.histogram(
            df, x=variable, nbins=intervalos,
            title=f"Histograma de {variable}", marginal=None
        )
        st.plotly_chart(histograma, use_container_width=True)

        grupos = columnas_por_tipo(df, ["Categórica", "Booleana"])
        opcion_grupo = st.selectbox(
            "Agrupar diagrama de caja por", ["Sin agrupación"] + grupos
        )
        if opcion_grupo == "Sin agrupación":
            caja = px.box(df, y=variable, points="outliers", title=f"Caja de {variable}")
        else:
            caja = px.box(
                df, x=opcion_grupo, y=variable, points="outliers",
                title=f"Caja de {variable} por {opcion_grupo}"
            )
        st.plotly_chart(caja, use_container_width=True)
    else:
        etiquetas = df[variable].astype("object").where(df[variable].notna(), "(Faltante)")
        frecuencias = etiquetas.astype(str).value_counts(dropna=False).rename_axis("Categoría").reset_index(name="Frecuencia")
        if len(frecuencias) > MAX_CATEGORIAS_GRAFICO:
            st.info("Se muestran las 30 categorías más frecuentes.")
            frecuencias = frecuencias.head(MAX_CATEGORIAS_GRAFICO)
        barras = px.bar(
            frecuencias, x="Categoría", y="Frecuencia",
            title=f"Frecuencias de {variable}"
        )
        barras.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(barras, use_container_width=True)

with tab_correlaciones:
    st.subheader("Correlaciones")
    numericas = columnas_por_tipo(df, ["Numérica"])
    if len(numericas) < 2:
        st.info("Se requieren al menos dos variables numéricas para calcular correlaciones.")
    else:
        seleccion_corr = st.multiselect(
            "Variables incluidas", numericas, default=numericas
        )
        metodo_nombre = st.selectbox("Método", ["Pearson", "Spearman", "Kendall"])
        if len(seleccion_corr) < 2:
            st.warning("Selecciona al menos dos variables numéricas.")
        else:
            matriz = df[seleccion_corr].corr(method=metodo_nombre.lower())
            mapa = go.Figure(
                data=go.Heatmap(
                    z=matriz.values, x=matriz.columns, y=matriz.index,
                    zmin=-1, zmax=1, colorscale="RdBu", reversescale=True,
                    text=np.round(matriz.values, 2), texttemplate="%{text}",
                    hovertemplate="%{y} / %{x}: %{z:.3f}<extra></extra>"
                )
            )
            mapa.update_layout(title=f"Matriz de correlación · {metodo_nombre}")
            st.plotly_chart(mapa, use_container_width=True)
            st.dataframe(matriz.style.format("{:.3f}"), use_container_width=True)
            st.caption("Una correlación no implica causalidad.")

with tab_atipicos:
    st.subheader("Valores atípicos por rango intercuartílico")
    numericas = columnas_por_tipo(df, ["Numérica"])
    if not numericas:
        st.info("El dataset filtrado no contiene variables numéricas.")
    else:
        seleccion_atipicos = st.multiselect(
            "Variables numéricas", numericas, default=numericas
        )
        factor = st.slider("Factor IQR", 1.0, 3.0, 1.5, 0.1)
        atipicos = detectar_atipicos(df, seleccion_atipicos, factor)
        st.metric("Número de detecciones", f"{len(atipicos):,}")
        if atipicos.empty:
            st.success("No se detectaron valores atípicos con la configuración actual.")
        else:
            conteo = (
                atipicos["Variable atípica"].value_counts()
                .rename_axis("Variable").reset_index(name="Cantidad")
            )
            grafico_atipicos = px.bar(
                conteo, x="Variable", y="Cantidad",
                title="Cantidad de valores atípicos por variable"
            )
            st.plotly_chart(grafico_atipicos, use_container_width=True)
            st.dataframe(atipicos, use_container_width=True, hide_index=True)
        st.download_button(
            "Descargar valores atípicos",
            data=a_csv_utf8_bom(atipicos),
            file_name="valores_atipicos.csv",
            mime="text/csv",
            disabled=atipicos.empty,
        )
        st.caption(
            "Un valor atípico no necesariamente representa un error. Revísalo con "
            "conocimiento del contexto antes de tomar decisiones."
        )

with tab_tabla:
    st.subheader("Tabla interactiva y ordenable")
    visibles = st.multiselect(
        "Columnas visibles", df.columns.tolist(), default=df.columns.tolist()
    )
    if not visibles:
        st.info("Selecciona al menos una columna para visualizar la tabla.")
    else:
        st.dataframe(
            df[visibles], use_container_width=True, hide_index=True,
            height=520
        )

st.divider()
st.warning(
    "**Uso responsable:** los datos se procesan durante la sesión de la aplicación. "
    "Evita cargar información personal, confidencial o sensible. Este análisis "
    "exploratorio no reemplaza la interpretación experta. Una correlación no implica "
    "causalidad y un valor atípico no necesariamente representa un error."
)
