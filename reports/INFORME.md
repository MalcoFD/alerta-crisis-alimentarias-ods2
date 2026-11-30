# Pronóstico de crisis alimentaria a uno, dos y tres años

## 1. Objetivo

Estimar el riesgo de IPC 3 o superior en cada distrito a 12, 24 y 36 meses de su ronda de origen. El modelo aprende con episodios históricos y la tarea es clasificación supervisada binaria. El prototipo parte de febrero de 2020 y proyecta a 1.012 distritos para febrero de 2021, 2022 y 2023.

## 2. Datos

La fuente es *Predicting Food Crises 2020*, una base mensual de 183.596 filas, 1.162 distritos y 21 países. Las entradas incluyen IPC observado en origen, clima, vegetación, conflicto, precios y atributos estructurales. La etiqueta se construye enlazando observaciones del mismo distrito con el mes objetivo exacto. Se excluyen pares cuya fase objetivo no fue observada. [Catálogo del Banco Mundial](https://microdata.worldbank.org/catalog/3811)

## 3. Exploración y preparación

Los notebooks 02–04 cubren descripción, faltantes, cobertura geográfica, distribución de IPC y construcción de variables. La exploración de rondas del notebook 03 usa datos anteriores al primer origen de prueba anual. Las variables usan ventanas retrospectivas. La imputación por mediana y la codificación del país se ajustan en cada entrenamiento. La regresión logística estandariza sus entradas numéricas dentro del pipeline.

## 4. Algoritmos y ajuste

Se comparan regresión logística balanceada, Gradient Boosting y Gradient Boosting balanceado. Para cada horizonte se reconstruye el pronóstico de cada ronda objetivo desde 2019. El entrenamiento usa etiquetas disponibles estrictamente antes de la fecha de origen de esa ronda.

Se seleccionan hasta tres rondas de validación elegibles. En cada una se entrena un modelo con etiquetas anteriores a su origen y se predice para esa ronda. Se reúnen esas predicciones para comparar los modelos por Average Precision y elegir un umbral que maximice F1 con al menos 50 % de especificidad. Si hay menos de dos rondas con suficientes casos de ambas clases, se usa Gradient Boosting con umbral 0,50.

## 5. Validación y resultados

Febrero de 2020 es la prueba final de cada horizonte. Su IPC observado queda fuera de la selección del modelo, del umbral y del entrenamiento que generó esa predicción. La versión anterior ya había consultado ese periodo, por lo que esta evaluación sigue siendo retrospectiva.

El notebook 07 y la pestaña **Evaluación** muestran las métricas de la corrida y una tabla por fecha objetivo. Se reporta el F1 del modelo y de persistencia, las falsas alertas de ambos y las crisis nuevas detectadas por el modelo. Persistencia predice crisis si el IPC de origen fue 3 o superior. Una crisis nueva ocurre cuando el distrito parte de IPC menor que 3 y llega a 3 o más. Por construcción, persistencia no detecta esos cambios.

Resultados de una corrida reproducida con el dataset original y las versiones fijadas en el repositorio. Las métricas de prueba corresponden a febrero de 2020.

| Horizonte | Casos | F1 modelo | F1 persistencia | Crisis nuevas detectadas | Falsas alertas del modelo | Falsas alertas de persistencia |
|---|---:|---:|---:|---:|---:|---:|
| 1 año | 1.011 | 0,798 | 0,806 | 6 de 45 | 54 | 55 |
| 2 años | 1.010 | 0,613 | 0,726 | 25 de 73 | 171 | 62 |
| 3 años | 935 | 0,406 | 0,577 | 56 de 75 | 457 | 88 |

Después de evaluar, se reajusta el modelo final con todos los pares observados de su horizonte y se mantiene el umbral elegido en validación. Los pronósticos resultantes parten de febrero de 2020 y apuntan a febrero de 2021, 2022 y 2023. El dataset no contiene el IPC observado de esos objetivos.

## 6. Presentación y operación

El notebook 07 y la pestaña **Evaluación** leen el mismo artefacto. El mapa usa color para el rango de riesgo y un borde oscuro grueso para las alertas. El horizonte a tres años se presenta como exploratorio. La ficha distrital compara los pronósticos históricos con el IPC observado. La simulación cambia entradas hipotéticas y Gemini añade contexto cuando está disponible.

El notebook 08 verifica la coherencia de los resultados por ronda. Una prueba de integración genera artefactos con datos sintéticos y consulta pronóstico, ficha y simulación desde la API. Medir el desempeño sobre datos nuevos requiere etiquetas comparables.

## 7. Conclusión

En la prueba de febrero de 2020, la persistencia obtuvo mayor F1 en los tres horizontes. A un año, el modelo encontró seis crisis nuevas y tuvo una falsa alerta menos que persistencia. A tres años detectó 56 de las 75 entradas en crisis y produjo 457 falsas alertas. En el pronóstico a tres años desde febrero de 2020, el modelo marcó 783 de 1.012 distritos.

Los umbrales elegidos en validación pueden comportarse de manera distinta en otro periodo o cuando el modelo se reajusta. Los pronósticos de 2021–2023 conservan alcance exploratorio y requieren observaciones externas para verificar su calibración.

El flujo sigue los ocho pasos de *Proyecto End to End ML*. Las *Notas de ML Supervisado* sustentan la separación temporal, evaluación y despliegue. *ML - Métricas* sustenta la lectura de la matriz de confusión. Los materiales de regresión y optimización contextualizan los candidatos y el ajuste. Los materiales de agrupamiento y no supervisado cubren tareas complementarias con objetivos diferentes.
