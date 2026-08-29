# Explorador automático de datos

Aplicación web construida con Streamlit para cargar archivos tabulares y ejecutar un análisis exploratorio de datos sin depender de un dataset predeterminado.

## Funcionalidades

- Carga de archivos desde el navegador.
- Reconocimiento asistido de columnas de fecha.
- Filtros por fecha, categoría y rango numérico.
- Indicadores de filas, columnas, duplicados y valores faltantes.
- Resumen de tipos de datos y tipos analíticos.
- Revisión de duplicados y valores faltantes.
- Estadísticas descriptivas numéricas y categóricas.
- Histogramas, diagramas de caja y gráficos de frecuencia con Plotly.
- Correlaciones Pearson, Spearman y Kendall.
- Detección de valores atípicos con el método IQR.
- Tabla interactiva y selección de columnas visibles.
- Descarga en CSV de datos filtrados y valores atípicos.

## Formatos admitidos

- CSV
- XLSX, leído con `openpyxl`
- XLS, leído con `xlrd`

La aplicación no incluye datasets ni utiliza rutas fijas. El archivo se procesa en memoria durante la sesión.

## Estructura del repositorio

```text
explorador-automatico-datos/
├── app.py
├── requirements.txt
└── README.md
```

## Requisitos

- Python 3.11 o 3.12 recomendado
- Git, opcional para control de versiones y despliegue

## Instalación

1. Clona el repositorio y entra a la carpeta:

```bash
git clone https://github.com/TU_USUARIO/explorador-automatico-datos.git
cd explorador-automatico-datos
```

2. Crea y activa un entorno virtual:

```bash
python -m venv .venv
```

En Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

En macOS o Linux:

```bash
source .venv/bin/activate
```

3. Instala las dependencias:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ejecución local

```bash
streamlit run app.py
```

Streamlit mostrará en la terminal la dirección local, normalmente `http://localhost:8501`.

## Despliegue en Streamlit Community Cloud

1. Crea un repositorio en GitHub.
2. Sube `app.py`, `requirements.txt` y `README.md` a la raíz del repositorio.
3. Ingresa a [Streamlit Community Cloud](https://share.streamlit.io/) con tu cuenta de GitHub.
4. Selecciona **Create app**.
5. Elige el repositorio, la rama y `app.py` como archivo de entrada.
6. En la configuración avanzada, selecciona una versión compatible de Python, preferiblemente 3.12.
7. Selecciona **Deploy** y revisa los registros si la instalación falla.

La aplicación no requiere secretos, claves ni archivos adicionales.

## Privacidad y uso responsable

Los datos se procesan durante la sesión de la aplicación. Evita cargar información personal, confidencial o sensible. El análisis exploratorio no reemplaza la interpretación de una persona experta. Una correlación no implica causalidad y un valor atípico no necesariamente es un error.

## Limitaciones conocidas

- Los archivos muy grandes pueden superar la memoria o los límites de carga del entorno de despliegue.
- En Excel se lee la primera hoja del libro.
- La inferencia de fechas se limita a columnas cuyo nombre contiene `fecha` o `date`, y solo se convierte cuando al menos el 80 % de sus valores no nulos puede interpretarse como fecha.
- La lectura de CSV intenta inferir el separador y, ante un error de UTF-8, prueba codificación Latin-1. Otros formatos o codificaciones pueden requerir conversión previa.
- Las columnas categóricas con alta cardinalidad se interpretan como texto; los gráficos muestran como máximo las 30 categorías más frecuentes.
- El método IQR es una regla estadística general y puede no ser apropiado para todas las áreas del conocimiento.
- Los filtros conservan valores faltantes, según el diseño de la aplicación.
