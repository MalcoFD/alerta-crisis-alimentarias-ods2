# Pronóstico de crisis alimentaria a uno, dos y tres años

## 1. Objetivo

Estimar el riesgo de IPC 3 o superior en cada distrito a 12, 24 y 36 meses de su ronda de origen. El modelo aprende con episodios históricos y la tarea es clasificación supervisada binaria. El prototipo parte de febrero de 2020 y proyecta a 1.012 distritos para febrero de 2021, 2022 y 2023.

## 2. Datos

La fuente es *Predicting Food Crises 2020*, una base mensual de 183.596 filas, 1.162 distritos y 21 países. Las entradas incluyen IPC observado en origen, clima, vegetación, conflicto, precios y atributos estructurales. La etiqueta se construye enlazando observaciones del mismo distrito con el mes objetivo exacto. Se excluyen pares cuya fase objetivo no fue observada. [Catálogo del Banco Mundial](https://microdata.worldbank.org/catalog/3811)

## 3. Exploración y preparación

Los notebooks 02–04 cubren descripción, faltantes, cobertura geográfica, distribución de IPC y construcción de variables. La exploración de rondas del notebook 03 usa datos anteriores al primer origen de prueba anual. Las variables usan ventanas retrospectivas. La imputación por mediana y la codificación del país se ajustan en cada entrenamiento. La regresión logística estandariza sus entradas numéricas dentro del pipeline.

## 4. Algoritmos y ajuste

Se comparan regresión logística balanceada, Gradient Boosting y una variante de Gradient Boosting balanceada. Por horizonte, la prueba contiene objetivos entre 2019 y febrero de 2020. El entrenamiento de evaluación usa etiquetas anteriores al primer origen de prueba. Dentro de ese bloque anterior, la última ronda elegible se reserva para validación y el ajuste de los candidatos usa etiquetas anteriores a su origen.

Se selecciona la mayor Average Precision en validación. El umbral maximiza F1 entre los valores con al menos 50 % de especificidad en validación. Esta restricción se incorporó al revisar el comportamiento del primer ajuste, que alertaba a todos los distritos a tres años. El bloque de prueba se reutilizó para esta revisión y debe interpretarse como evidencia retrospectiva. El umbral y la especificidad observada en validación pueden generalizar mal a otras rondas.

| Años | Modelo seleccionado | Origen de validación | Pares de validación |
|---:|---|---|---:|
| 1 | Gradient Boosting | 2016-10-01 | 1136 |
| 2 | Gradient Boosting balanceado | 2014-10-01 | 1111 |
| 3 | Gradient Boosting balanceado | 2012-10-01 | 1043 |

## 5. Validación y resultados

| Años | Pares de prueba | Umbral | Average Precision | F1 modelo | F1 persistencia | Recall de entradas | Alertas finales de 1.012 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4042 | 11,0655 % | 0,8173 | 0,6767 | 0,7492 | 0,5235 | 447 |
| 2 | 3962 | 9,1331 % | 0,6984 | 0,5862 | 0,6931 | 0,7535 | 694 |
| 3 | 3904 | 0,0472 % | 0,4481 | 0,4257 | 0,6418 | 1,0000 | 1012 |

Persistencia usa IPC de origen ≥ 3. El recall de entradas se calcula entre los distritos que partían de IPC menor que 3. Las alertas finales se obtienen al reajustar cada modelo con todos los pares observados y estimar desde febrero de 2020. El ZIP carece de IPC observado en los objetivos finales.

| Años | Referencia | Crisis detectadas | Falsas alertas | Crisis omitidas | Sin crisis, sin alerta |
|---:|---|---:|---:|---:|---:|
| 1 | Modelo | 964 | 746 | 175 | 2157 |
| 1 | Persistencia | 799 | 195 | 340 | 2708 |
| 2 | Modelo | 957 | 1240 | 111 | 1654 |
| 2 | Persistencia | 707 | 265 | 361 | 2629 |
| 3 | Modelo | 1055 | 2847 | 0 | 2 |
| 3 | Persistencia | 611 | 238 | 444 | 2611 |

## 6. Presentación y operación

El notebook 07 y la pestaña Evaluación leen el mismo artefacto. El panel también muestra la metodología, la serie de cobertura exploratoria y, en cada ficha, la comparación retrospectiva con IPC observado. La simulación cambia entradas hipotéticas y la explicación de Gemini añade contexto según disponibilidad. Las verificaciones del notebook 08 comprueban la coherencia de métricas y alertas. La API informa disponibilidad y el prototipo muestra seguimiento retrospectivo. El monitoreo de desempeño con datos nuevos requiere etiquetas comparables.

## 7. Conclusión

La persistencia obtuvo el mayor F1 en los tres horizontes. A tres años, el umbral identificó casi todos los casos como crisis, incluidos casi todos los negativos de prueba, y alertó a los 1.012 distritos del pronóstico final. El recall alto de ese horizonte no justifica usarlo para priorizar distritos. Las probabilidades conservan alcance exploratorio y carecen de validación de calibración para 2021–2023.

El flujo sigue los ocho pasos de *Proyecto End to End ML*. Las *Notas de ML Supervisado* sustentan la separación temporal, evaluación y despliegue. *ML - Métricas* sustenta la lectura de la matriz de confusión. Los materiales de regresión y optimización contextualizan los candidatos y el ajuste. Los materiales de agrupamiento y no supervisado cubren tareas complementarias con objetivos diferentes.
