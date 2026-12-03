# Comparación de cinco modelos de caja negra y explicabilidad

La corrida del 2 de diciembre de 2026 compara Random Forest, Extra Trees, HistGradientBoosting, SVM RBF y MLP. Regresión logística balanceada se mantiene como referencia interpretable y persistencia como regla sin entrenamiento. Todos los modelos son supervisados binarios y se ajustan por separado para 12, 24 y 36 meses.

## Flujo y material del curso

Se conservan los ocho notebooks de Proyecto End to End ML, diapositiva 4, y su correspondencia con los siete apartados de Estructura de trabajo de ML. Los notebooks 02–04 mantienen obtención, exploración y atributos retrospectivos. El 05 define algoritmos y cortes, el 06 realiza ajuste y selección, el 07 compara corridas y el 08 comprueba artefactos, API y XAI. Las Notas de ML Supervisado, pp. 4–11, sustentan la separación ajuste–validación–prueba; pp. 12–14, despliegue y mantenimiento. ML Métricas, pp. 1–4, sustenta matrices y métricas; se conserva la corrección de su errata de especificidad.

## Configuraciones y comparación

| Candidato | Configuración principal | Preparación |
|---|---|---|
| Random Forest | 120 árboles, mínimo 3 observaciones por hoja, pesos balanceados, semilla 42 | Mediana e indicadores de ausencia; país one hot |
| Extra Trees | 120 árboles, mínimo 3 observaciones por hoja, pesos balanceados, semilla 42 | Mediana e indicadores de ausencia; país one hot |
| HistGradientBoosting | Hasta 150 iteraciones, 15 hojas, pesos balanceados, semilla 42 | Mediana e indicadores de ausencia; país one hot |
| SVM RBF | C 1, gamma scale, pesos balanceados y calibración sigmoide temporal | Igual más estandarización |
| MLP | Capas 32 y 16, hasta 160 iteraciones, tasa 0,003, semilla 42 y pesos de muestras | Igual más estandarización |
| Regresión logística | Hasta 1.000 iteraciones y pesos balanceados | Igual más estandarización |

Se emplean configuraciones predefinidas; no una búsqueda exhaustiva. Cada ronda de origen admite únicamente etiquetas anteriores a ella. Se reúnen predicciones de hasta tres ventanas elegibles y se selecciona por AP de validación. Cada umbral maximiza F1 con especificidad mínima de 50 % en validación; si no existe corte elegible se usa 0,50. Las métricas de prueba no se usan para cambiar la selección.

El SVM reserva una ronda histórica para calibración. El preprocesamiento y el clasificador base se ajustan con etiquetas anteriores al origen de esa ronda; después se calibra el estimador congelado con sus etiquetas. Esto utiliza menos datos para el ajuste base y tiene requisitos de historial mayores. En los horizontes de dos y tres años no fue posible validar el SVM en todas las ventanas internas: su AP de validación queda ausente, no se le asigna cero ni se lo declara ganador. Sí se informa su evaluación final con el umbral predefinido 0,50. Esta limitación afecta la comparación y queda visible en el panel.

## Resultados de prueba final

El objetivo final observado es febrero de 2020. Los pronósticos operativos del prototipo parten de esa fecha hacia 2021–2023, sin etiquetas disponibles en este dataset.

| Horizonte | Seleccionado por validación | AP prueba | F1 | F1 persistencia | Nuevas crisis detectadas | Falsas alertas |
|---|---|---:|---:|---:|---:|---:|
| 1 año(s) | Extra Trees | 0.8886 | 0.7363 | 0.8062 | 14 de 45 | 116 |
| 2 año(s) | Extra Trees | 0.7956 | 0.6465 | 0.7262 | 31 de 73 | 173 |
| 3 año(s) | Extra Trees | 0.4902 | 0.5455 | 0.5766 | 50 de 75 | 238 |

Las tablas siguientes distinguen validación de prueba. Un candidato que obtiene mejor AP o F1 en prueba no reemplaza retrospectivamente al seleccionado en validación.

### Horizonte de 1 año(s)

| Candidato | AP validación | AP prueba | F1 prueba | Brier | Umbral |
|---|---:|---:|---:|---:|---:|
| Random Forest | 0.7733 | 0.8894 | 0.7288 | 0.0867 | 0.3880 |
| Extra Trees | 0.7984 | 0.8886 | 0.7363 | 0.0878 | 0.4206 |
| HistGradientBoosting | 0.7785 | 0.8729 | 0.7681 | 0.1270 | 0.6931 |
| SVM RBF | 0.4051 | 0.6032 | 0.6429 | 0.1346 | 0.2352 |
| Red neuronal MLP | 0.6396 | 0.8154 | 0.7076 | 0.1298 | 0.4006 |
| Regresión logística balanceada | 0.7055 | 0.9050 | 0.7778 | 0.1032 | 0.5800 |

### Horizonte de 2 año(s)

| Candidato | AP validación | AP prueba | F1 prueba | Brier | Umbral |
|---|---:|---:|---:|---:|---:|
| Random Forest | 0.5221 | 0.7899 | 0.5833 | 0.1115 | 0.1769 |
| Extra Trees | 0.5672 | 0.7956 | 0.6465 | 0.1003 | 0.2180 |
| HistGradientBoosting | 0.4936 | 0.7627 | 0.4926 | 0.1267 | 0.0486 |
| SVM RBF | Sin soporte | 0.3542 | 0.1238 | 0.1926 | 0.5000 |
| Red neuronal MLP | 0.4643 | 0.5653 | 0.4454 | 0.2129 | 0.0012 |
| Regresión logística balanceada | 0.5169 | 0.6883 | 0.6131 | 0.1401 | 0.3110 |

### Horizonte de 3 año(s)

| Candidato | AP validación | AP prueba | F1 prueba | Brier | Umbral |
|---|---:|---:|---:|---:|---:|
| Random Forest | 0.2126 | 0.4980 | 0.4961 | 0.1326 | 0.1171 |
| Extra Trees | 0.2163 | 0.4902 | 0.5455 | 0.1260 | 0.1371 |
| HistGradientBoosting | 0.1701 | 0.4510 | 0.3451 | 0.1377 | 0.0034 |
| SVM RBF | Sin soporte | 0.2369 | 0.0000 | 0.1602 | 0.5000 |
| Red neuronal MLP | 0.1667 | 0.2772 | 0.3559 | 0.1949 | 0.0000 |
| Regresión logística balanceada | 0.1977 | 0.5629 | 0.4064 | 0.1605 | 0.0908 |

## Explicabilidad y Gemini

La API calcula SHAP por permutación aproximado sobre las 35 entradas numéricas y el país. Se utilizan seis filas históricas de referencia por horizonte, semilla 42 y una permutación completa como presupuesto. El país se codifica numéricamente solo dentro del enmascarador y se devuelve como texto al Pipeline entrenado. La codificación del modelo sigue siendo OneHotEncoder.

La salida conserva valor base, probabilidad, todos los aportes y residuo. Se exige que base más aportes reconstruya la probabilidad con error menor que 0,000001. Esto comprueba consistencia numérica; no prueba causalidad ni estabilidad de las atribuciones. La referencia pequeña limita la representatividad y las variables correlacionadas complican la interpretación. Se conserva la sensibilidad de cuatro señales para los escenarios hipotéticos.

Gemini recibe esta evidencia calculada y el histórico. Los prompts distinguen sensibilidad, atribuciones, observación y pronóstico, y prohíben inventar contribuciones o inferir causas. Los números se pueden consultar sin usar Gemini. La explicación textual sigue necesitando revisión: su fidelidad no se garantiza solo por emplear un LLM.

## Comprobaciones y límites

Se completó el entrenamiento con los datos originales, con 12 combinaciones de horizonte y fecha objetivo (cuatro por horizonte) y seis candidatos en cada comparación, dejando explícitos los casos sin soporte. Pasaron 27 pruebas unitarias e integración, incluidas calibración temporal, separación de etiquetas, serialización, comparación, API, reconstrucción SHAP y prompts. Las pruebas del chat utilizan un servicio simulado; no consumen la clave real.

Se ejecutaron los notebooks 01–05 y 07–08 con sus kernels; el entrenamiento del 06 se ejecutó directamente mediante `entrenar_anual.py`, sin repetirlo después desde el notebook. Los ocho archivos se validaron con nbformat y se conservaron sin salidas ni contadores de ejecución. El modelo se serializa con compresión joblib de nivel 3 para distribuirlo sin cambiar sus predicciones.

La API y el frontend se recompilaron y levantaron con Docker Compose en `http://localhost:8080`. Sobre esa API se probaron 54 combinaciones de país y horizonte, cubriendo los 18 países actuales y los tres horizontes. En cada caso se comprobó la reconstrucción SHAP, el escenario sin cambios y otro con las medianas del país. También se verificaron rechazos por horizonte inválido, distrito inexistente, variable no editable y valor fuera de rango. El mayor residuo absoluto fue 2,22 × 10⁻¹⁶. El mayor tiempo observado para análisis más ambos escenarios fue 1,364 segundos; es una medición local con caché y no una garantía de latencia en producción.

La prueba de navegador comprobó seis filas de candidatos y cinco etiquetas de caja negra en cada horizonte, ausencia de AP de validación del SVM cuando corresponde, apertura de las 36 contribuciones y el botón de cálculo de escenario. Se revisaron capturas de escritorio y móvil (390 px), sin errores de JavaScript ni desbordamiento horizontal de la página; las tablas anchas conservan desplazamiento interno. Pasaron TypeScript, ESLint, Prettier, build de Vite y Ruff con la configuración de `backend/pyproject.toml`. Los contenedores quedaron saludables. La integración real con Gemini no se invocó en estas comprobaciones.

En parte de la validación, el MLP alcanzó 160 iteraciones sin convergencia. En ventanas antiguas hubo atributos completamente ausentes; SimpleImputer no estima una mediana inexistente y omite esas columnas del bloque numérico, conservando el tratamiento de ausencia del Pipeline. Estos avisos no se ocultaron. El presupuesto de configuración se mantuvo sin reajustar según la prueba.

Persistencia conserva mejor F1 que el seleccionado en los tres horizontes. Se necesitan etiquetas nuevas, análisis de calibración y revisión de extremos NDVI para valorar uso operativo. La prueba sigue siendo retrospectiva y no demuestra generalización prospectiva ni a países nunca vistos.

Archivos de implementación: backend/app/modelos.py, entrenar_anual.py, backend/app/xai.py y backend/app/analisis.py. La tabla por candidato se muestra en Evaluación; las contribuciones están en la ficha de distrito. El notebook 07 exporta reports/tablas/07_comparacion_modelos.csv y su figura. No se guardan copias de notebooks ejecutados. El README y el informe Word se conservaron.
