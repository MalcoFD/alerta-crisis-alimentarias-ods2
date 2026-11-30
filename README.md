# Alerta temprana de crisis alimentarias · ODS 2

Pronóstico de IPC 3 o superior por distrito a 1, 2 y 3 años desde la última ronda del dataset, febrero de 2020. El [informe](reports/INFORME.md) presenta el método, las métricas y el alcance de los resultados.

## Reproducir los pronósticos

Descarga `predicting_food_crises_data.zip` del [catálogo del Banco Mundial](https://microdata.worldbank.org/catalog/3811/get-microdata) y déjalo en la raíz. Usa Python 3.12.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r app_streamlit/requirements.txt
.venv/Scripts/python ejecutar_ml.py
```

Los notebooks 01–08 siguen la secuencia del curso. El 05 construye los pares anuales, el 06 llama al mismo entrenador que prepara los cuatro artefactos de la app y el 07 genera las métricas y los gráficos desde esos artefactos. El 08 verifica la coherencia de las salidas. Las copias ejecutadas quedan en `artifacts/notebooks_ejecutados/`.

Si ya ejecutaste los notebooks 01–05 y conservas `rondas_preparadas.parquet` y `features_numericas.csv`, puedes regenerar los resultados con `python ejecutar_ml.py --desde 6`. Reinicia la API después de regenerar sus artefactos.

| Paso de la docente | Evidencia |
|---|---|
| 1. Panorama | Notebook 01 y pestaña **Metodología** |
| 2. Obtener datos | Notebook 02 y catálogo del Banco Mundial |
| 3. Explorar | Notebook 03, gráficos de cobertura y distribución |
| 4. Preparar | Notebook 04, matriz de entradas y pipeline del entrenador |
| 5. Seleccionar | Notebook 05, pares exactos y cortes temporales |
| 6. Ajustar y probar | Notebook 06, validación, umbral y prueba anual |
| 7. Presentar | Notebook 07, informe y pestaña **Evaluación** |
| 8. Desplegar y supervisar | Notebook 08, disponibilidad de API y evaluación retrospectiva |

## Abrir el panel

```powershell
docker compose up -d --build
```

Abre el [panel React](http://127.0.0.1:8080) o la [documentación de la API](http://127.0.0.1:8080/api/docs). La API sirve los tres horizontes en `GET /pronosticos` y valida el artefacto al iniciar.

En el mapa, un borde oscuro grueso indica que el distrito supera o iguala el umbral de alerta. En **Evaluación** se muestran las rondas históricas y la prueba final por horizonte.

En Docker, las rutas HTTP llevan el prefijo `/api`. Usa `GET /api/modelo` para ver las métricas, `GET /api/distritos?buscar=Haiti` para consultar distritos y `GET /api/rondas/2020-02/riesgo?horizonte=3` para consultar un horizonte.

Para usar el prototipo Streamlit:

```powershell
.venv/Scripts/python -m streamlit run app_streamlit/anual.py
```

Abre [Streamlit](http://127.0.0.1:8501).


## Analizar un distrito

Selecciona un distrito en React y abre **Ver pronóstico, señales y fuentes**. La ficha muestra los valores de origen frente a la mediana del país, la sensibilidad al cambiar una sola variable y la comparación histórica con el IPC observado. El escenario acepta valores dentro del rango observado para el país y conserva los demás atributos.

Para habilitar **Chat de explicabilidad con Gemini**, copia [`.env.example`](.env.example) a `.env` en la raíz del repositorio:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Abre `.env`, escribe tu clave después de `GEMINI_API_KEY=` y aplica la configuración con `docker compose up -d --build`. Git incluye la plantilla y excluye el archivo local `.env`. El modelo predeterminado es `gemini-3.5-flash-lite` y se puede ajustar con `GEMINI_MODEL`.

El chat conserva hasta tres intercambios como contexto para cada consulta. Usa el selector de fuentes externas para habilitar Google Search. El plan de Google determina la cuota disponible. Si Search está limitado, Gemini explica solo los datos del proyecto y la ficha ofrece dos búsquedas manuales.

La consulta busca condiciones observadas en la fecha objetivo y la evaluación publicada más reciente. La evidencia nacional aporta contexto y tiene un alcance distinto al de una evaluación distrital. La fecha de consulta, las fuentes y los resultados del modelo aparecen en la ficha. La búsqueda tampoco cambia las predicciones históricas del modelo.

## Integración y despliegue

[CI](.github/workflows/ci.yml) valida Python, notebooks, métricas, frontend y Compose. Una prueba de integración entrena con datos sintéticos y consulta pronóstico, ficha y simulación en la API. El [workflow de publicación](.github/workflows/publicar-aws.yml) usa OIDC y publica imágenes con el SHA del commit. El despliegue de EC2 se realiza según [la guía de AWS](deploy/AWS.md).
