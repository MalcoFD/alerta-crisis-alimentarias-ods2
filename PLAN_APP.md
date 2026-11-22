# Plan · Aplicación y presentación (pasos 7 y 8 del PDF)

> Plan original de corto plazo. El alcance vigente es el pronóstico a 1, 2 y 3 años desde febrero de 2020. Consulta [la ejecución vigente y los ocho pasos](README.md) y [la entrega para AWS](deploy/AWS.md).

**Proyecto:** Alerta temprana de crisis alimentarias por distrito (ODS 2) · **Estado actual:** notebooks 01-06 terminados (datos → modelo final).

Falta **presentar la solución** (paso 7) y **desplegar y monitorear** el modelo (paso 8). Se harán dos aplicaciones sobre los mismos artefactos:

1. **Prototipo en Streamlit:** rápido, para validar las vistas y tener algo que mostrar pronto.
2. **Versión final FastAPI + React:** mismo stack que NutriRuta AG y POSCOSEGRAN, al nivel de los proyectos anteriores.

Se deja fuera a propósito (no aporta al objetivo de ML y sí suma trabajo): login, PostgreSQL y migraciones. El despliegue en AWS es opcional y, si se hace, se reutiliza el Terraform de NutriRuta.

---

## Arquitectura

```
notebooks 01-06 ──► notebook 06 exporta ──► artifacts/  (modelo + predicciones + métricas)
                                              │
                         ┌────────────────────┴────────────────────┐
                         ▼                                         ▼
              app_streamlit/app.py                     backend/ (FastAPI)  ◄──  frontend/ (React)
              (prototipo, lee artifacts/)              lee artifacts/ y registra predicciones (SQLite)
```

La clave es que **ninguna app reentrena ni recalcula features**. Leen los artefactos que exporta el notebook 06. Las dos apps muestran lo mismo y el modelo vive en un solo lugar.

---

## Fase 0 · Exportar artefactos (notebook 06 + nuevo 07)  ← primero, bloquea a todo lo demás

Al final del notebook 06 se agrega una sección «Exportar para la aplicación» que guarda en `artifacts/`:

| Archivo | Contenido | Lo usa |
|---|---|---|
| `modelo_final.joblib` | Pipeline completo + umbral + lista de features | simulador, `/predecir` |
| `predicciones.parquet` | Por distrito y ronda (2009-2020): probabilidad, alerta, IPC real actual y siguiente, proyección FEWS NET, split y las features clave | mapa, ficha, monitoreo |
| `distritos.json` | id, nombre, país, lat/lon | mapa, buscador |
| `metricas.json` | Métricas de valid y test: modelo vs persistencia vs FEWS NET, por país y en entradas a crisis; umbral | vista Modelo |
| `importancia.json` | Importancia global de variables | vista Modelo |
| `referencia_drift.parquet` | Distribución de las features en train, para medir drift | monitoreo |

**La ronda 2020-02 no tiene etiqueta todavía:** es el **pronóstico real** (junio 2020). Las rondas anteriores permiten ver «qué predijo el modelo vs qué pasó».

**Notebook 07 · Presentación (paso 7):**
- Explicaciones con SHAP por predicción (se exportan a `artifacts/explicaciones.parquet` con las 5 variables que más pesan por fila).
- Casos de Guatemala y Haití.
- Tabla final contra FEWS NET y conclusiones y limitaciones.

---

## Fase 1 · Prototipo Streamlit (`app_streamlit/`, ~1-2 días)

Un archivo `app.py` (más `requirements.txt` propio) con 4 pestañas. Son las mismas vistas de la versión final, para validarlas con el equipo:

1. **Mapa de riesgo:** selector de ronda, puntos por distrito coloreados por probabilidad de crisis y filtro por país.
2. **Distrito:** línea de tiempo del IPC real vs probabilidad predicha, señales (lluvia, NDVI, conflicto, precios) y las 5 razones de la alerta (SHAP).
3. **Simulador *what-if*:** se elige un distrito y se mueven deslizadores (lluvia acumulada 6 m, NDVI, muertes 12 m, variación de precios 12 m). La probabilidad se recalcula con el modelo.
4. **Modelo y monitoreo:** métricas contra FEWS NET y persistencia, rendimiento por país, tasa de alertas por ronda y drift de las features (PSI).

Ejecución: `streamlit run app_streamlit/app.py`.

---

## Fase 2 · Backend FastAPI (`backend/`)

Misma organización que NutriRuta (`backend/app/...`), sin base de datos ni login:

```
backend/
  app/main.py             crea la app, CORS, /health
  app/config.py           rutas a artifacts/, umbral, versión
  app/artefactos.py       carga modelo y parquet una sola vez al iniciar
  app/api/routes/         distritos.py · rondas.py · prediccion.py · modelo.py · monitoreo.py
  app/api/schemas.py      modelos Pydantic de entrada y salida
  app/monitoreo.py        PSI por feature, tasa de alertas, registro en SQLite
  tests/                  pytest + httpx (TestClient)
  Dockerfile · requirements.txt · pyproject.toml (ruff)
```

| Endpoint | Devuelve |
|---|---|
| `GET /health` | estado y versión del modelo |
| `GET /rondas` | lista de rondas disponibles (2009-07 … 2020-02) |
| `GET /rondas/{fecha}/riesgo?pais=` | por distrito: lat/lon, probabilidad, alerta, IPC actual y real siguiente |
| `GET /distritos?buscar=` | buscador de distritos |
| `GET /distritos/{id}` | serie histórica (IPC, probabilidad, FEWS NET, señales) + explicación SHAP de la última ronda |
| `POST /simular` | `{distrito_id, ronda, cambios: {lluvia_anom_acum_6m: -20, ...}}` → probabilidad base vs simulada |
| `POST /predecir` | features completas → probabilidad + alerta (uso por terceros) |
| `GET /modelo` | ficha del modelo: métricas, umbral, importancia, fecha de entrenamiento |
| `GET /monitoreo` | por ronda: tasa de alertas, PSI de las features, F1 cuando ya existe la etiqueta |

**Monitoreo (paso 8 del PDF):**
- Cada llamada a `/predecir` y `/simular` se registra en SQLite.
- `/monitoreo` compara la distribución de cada ronda con la de train mediante PSI. Si PSI > 0,25 en features clave, o si el F1 de las rondas recientes cae por debajo del de valid, se marca **«reentrenar»**.

---

## Fase 3 · Frontend React (`frontend/`)

Mismo stack que NutriRuta, así el equipo reutiliza componentes y configuración: **React + TypeScript + Vite + react-leaflet + recharts + react-router**, con ESLint, Prettier y Vitest.

| Vista | Contenido |
|---|---|
| **Mapa** | Leaflet con los 1 162 distritos (centroides), color por probabilidad, selector de ronda (slider temporal), filtro por país, panel lateral con el top-10 de riesgo |
| **Distrito** | gráfico IPC real vs probabilidad vs FEWS NET; tarjetas de señales; «¿Por qué esta alerta?» en lenguaje claro (SHAP → frases) |
| **Simulador** | deslizadores de escenario + medidor de probabilidad base → simulada; escenarios precargados |
| **Modelo** | comparación con FEWS NET y persistencia, curva PR, rendimiento por país, monitoreo de drift por ronda |
| **Acerca de** | problema ODS 2, datos, metodología y limitaciones |

**Escenarios de demostración** (equivalen a las «4 corridas» de los otros proyectos, documentados con capturas):

| # | Escenario | Qué muestra |
|---|---|---|
| 1 | Haití, sequía (lluvia −30 %, NDVI bajo) | el clima por sí solo eleva el riesgo |
| 2 | Somalia, conflicto (muertes ×3) | efecto del conflicto |
| 3 | Guatemala, alza de precios (+25 %) | efecto de la inflación de alimentos |
| 4 | Pronóstico real 2020-02 | alertas emitidas para junio 2020 |

---

## Fase 4 · Infraestructura y calidad

- **`docker-compose.yml`:** `api` (uvicorn) y `frontend` (nginx que sirve el build y redirige `/api`). `artifacts/` se monta como volumen. Un solo comando: `docker compose up -d --build`.
- **CI en GitHub Actions** (copiado y adaptado de NutriRuta):
  - backend: `ruff check`, `ruff format --check`, `pytest`.
  - frontend: `typecheck`, `lint`, `test`, `build`.
  - Los tests usan un `artifacts/` pequeño de prueba (fixture), porque los datos reales no se suben.
- **Opcional:** AWS reutilizando el Terraform y el `amplify.yml` de NutriRuta.

---

## Fase 5 · Entregables finales (paso 7)

- **Informe** con la estructura de `Estructura de trabajo de ML.pdf`: título, nombres; 1 Introducción · 2 Base de datos · 3 Preprocesamiento · 4 Algoritmos · 5 Validación (métricas) · 6 Corridas de los algoritmos · 7 Conclusiones.
  - La sección 6 se llena con la comparación de modelos (notebook 05), el tuning y test (06) y los 4 escenarios de la app.
- **Guía de exposición** (como la de NutriRuta): guion por integrante y demo en vivo de la app.
- **README:** capturas, cómo levantar todo y resultados.

---

## Estructura final del repo

```
notebooks/            01-07
artifacts/            (generado por el notebook 06/07, no se sube; los tests usan fixtures)
app_streamlit/        prototipo
backend/              FastAPI
frontend/             React
docker-compose.yml · .github/workflows/ci.yml · README.md · requirements.txt
```

## Reparto sugerido (4 personas)

| Persona | Tareas |
|---|---|
| A · ML | Fase 0: exportar artefactos, notebook 07 (SHAP, casos), sección «Corridas» del informe |
| B · Backend | Fase 2: endpoints, monitoreo, tests; Docker de la API |
| C · Frontend | Fase 3: vistas Mapa, Distrito, Simulador, Modelo |
| D · Integración | Fase 1 (Streamlit, valida las vistas), Fase 4 (compose y CI), informe, guía de exposición |

**Orden:** Fase 0 → (Fase 1 ∥ Fase 2) → Fase 3 → Fase 4 → Fase 5. La Fase 0 bloquea al resto. Mientras tanto, B y C pueden avanzar con un `artifacts/` de prueba si A publica primero los nombres de columnas acordados en esta tabla.

## Reglas de trabajo
- Una rama por tarea y merge por pull request a `main`.
- Limpiar las salidas de los notebooks antes de commitear (`jupyter nbconvert --clear-output --inplace notebooks/*.ipynb`).
- No subir datos, PDFs ni `artifacts/` (ya está en `.gitignore`).
