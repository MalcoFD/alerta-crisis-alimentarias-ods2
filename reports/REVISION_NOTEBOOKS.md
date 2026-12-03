# Revisión de los notebooks de Machine Learning

Este documento registra la revisión del 1 de diciembre. La ampliación posterior a cinco modelos de caja negra y sus nuevas métricas se documentan en [modelos y explicabilidad](../docs/modelos-y-explicabilidad.md).

Revisión terminada el 1 de diciembre de 2026 sobre `main`, después de ejecutar `git fetch --prune origin` y `git pull --ff-only origin main`. La actualización avanzó de `9291783` a `0445e24`, incorporando tres commits.

Los ocho notebooks se ejecutaron con el dataset original, antes y después de la revisión, en carpetas temporales separadas. Las versiones revisadas terminaron sin errores y generaron exactamente el mismo JSON completo de pronósticos que la versión original. Las tablas de entradas y predicciones históricas también son iguales. Se conservan los algoritmos, los atributos, los cortes, los umbrales y los resultados del experimento.

## 1 Correspondencia con el material docente

La diapositiva 4 de `Proyecto End to end ML .pdf` presenta ocho etapas de desarrollo. `Estructura de trabajo de ML.pdf`, p. 1, establece siete apartados para el informe. La colección de notebooks sigue las ocho etapas y documenta su relación con los siete apartados en el notebook 01.

| Tema del material | Evidencia en los notebooks |
|---|---|
| Problema, características y etiquetas; Introducción a ML, pp. 17–18 y 25–28 | 01 define clasificación binaria, unidad distrito y horizonte, X y etiqueta futura |
| Datos, calidad, escalas y separación; Proyecto End to End, pp. 23–31 | 02 describe el ZIP, comprueba dimensiones, tipos, faltantes y unicidad |
| Exploración y Pearson; Proyecto End to End, pp. 32–35 | 03 limita la exploración al pasado y diferencia asociaciones de causalidad |
| Atributos, imputación, categorías y escalado; Proyecto End to End, pp. 35–46 | 04 construye atributos retrospectivos y explica qué se ajusta en cada Pipeline |
| Regresión logística; ML Alg Regresión, pp. 16–22 | 05 distingue probabilidad, clasificación y configuración del estimador |
| Selección, entrenamiento, validación y ajuste; Notas de ML Supervisado, pp. 4–11; Proyecto End to End, pp. 47–56 | 05 y 06 muestran candidatos, doce cortes históricos, selección temporal y umbrales |
| Matriz, precisión y sensibilidad; ML Métricas, pp. 1–4 | 07 presenta matrices de ambos métodos y métricas con fórmulas correctas |
| Corridas y conclusiones; Estructura de trabajo, apartados 6 y 7 | 07 presenta cada ronda, exporta tablas y genera conclusiones desde los resultados |
| Despliegue y mantenimiento; Notas de ML Supervisado, pp. 12–14; Proyecto End to End, p. 57 | 08 verifica artefactos y servicio local, y delimita el mantenimiento pendiente |

Las lecturas de no supervisado, algoritmos no supervisados y K Means describen tareas diferentes: aquí existe una etiqueta futura y no se incorporó clustering para aparentar cubrir métodos que el proyecto no utiliza. `Gradiente descendiente.pdf` aporta fundamentos de optimización; el ajuste se delega a scikit-learn. `Simulated_Annealing.pdf` y `Informe SI Grupo 5.pdf` no justifican el método predictivo de este sistema. El informe Word de ML se consultó como contexto del experimento y se conserva sin editar.

Se revisaron los ejemplos y definiciones del material con criterio técnico. En particular, la tabla de `ML - Metricas.pdf`, p. 2, contiene una errata en especificidad: el denominador correcto es **TN + FP**, no TP + FP. El notebook 07 lo señala y utiliza la fórmula correcta. La partición aleatoria 80/20 presentada como ejemplo en clase se adapta a una partición temporal, necesaria para este panel de distritos con observaciones repetidas.

## 2 Hallazgos y correcciones

| Hallazgo de la versión actualizada | Cambio aplicado |
|---|---|
| Las etapas 05–08 concentraban contenido importante en una única celda de trabajo | Se separaron entrada, candidatos, cortes, entrenamiento, validación, resultados y comprobaciones mediante subtítulos y celdas |
| No quedaba explícita la relación entre ocho notebooks y siete apartados del informe | Se añadió la correspondencia en 01 y referencias a páginas concretas del material |
| 02 agrupaba `date` con las categorías por excluir tipos numéricos | Se distinguen texto, numéricas y fechas; también se separa función semántica de tipo físico |
| Había comentarios que repetían operaciones obvias y afirmaciones demasiado categóricas sobre extremos y truncamiento | Se redujeron repeticiones y se redactaron observaciones concretas y comprobables |
| 02 y 04 ocultaban globalmente las advertencias | Se retiró `warnings.filterwarnings("ignore")` para no esconder problemas de convergencia o datos |
| El uso de `Path("..")` dependía de abrir Jupyter desde `notebooks/` | Las celdas iniciales localizan la raíz del proyecto desde ambas ubicaciones |
| Instalar solo paquetes ausentes no aseguraba las versiones fijadas | Las celdas informan versiones y diferencias; la instalación de requisitos sigue siendo el paso de reproducción |
| Las ventanas de filas se describían como meses sin comprobar continuidad | 04 comprueba orden, unicidad y continuidad mensual por distrito |
| Las transformaciones logarítmicas no mostraban sus condiciones de dominio | Se comprueban entradas positivas y ausencia de infinitos en la matriz resultante |
| Faltaban controles visibles para todos los orígenes de prueba | 05 muestra doce cortes y comprueba etiquetas estrictamente anteriores a cada origen |
| La comparación de candidatos quedaba dentro de un diccionario anidado | 05 presenta configuraciones y Pipeline; 06 muestra AP por candidato, fechas de validación y decisión |
| 07 no mostraba matrices gráficas ni una conclusión numérica explícita | Se añadieron matrices de modelo y persistencia, métricas completas, curvas y conclusiones derivadas del JSON |
| Las figuras de 03 y 07 no se conservaban como archivos | Se guardan PNG y las tablas de resultados se exportan a CSV |
| 08 mencionaba CloudFront como componente del despliegue, aunque la infraestructura actual usa Amplify | Se corrigió la descripción conforme a `infra/amplify.tf` y el README |
| 08 comprobaba principalmente F1 y consistencia de alertas | Ahora recalcula matrices, métricas, umbrales, fechas y probabilidades de los modelos serializados; además consulta la API en memoria |

### Redacción y HTML

No se encontró HTML decorativo escrito manualmente en las fuentes actualizadas. La revisión no atribuye autoría mediante un detector de IA: corrige aspectos observables de estilo, repetición, orden y exactitud.

Se utiliza Markdown sencillo, títulos numerados, tablas de datos y comentarios que explican decisiones. Se evitó añadir tarjetas, colores o bloques HTML ornamentales. Las tablas que muestra pandas se renderizan normalmente como HTML en Jupyter; son una salida tabular de la herramienta y no se eliminaron. El Pipeline se presenta como texto para facilitar su lectura sin un diagrama HTML del estimador.

## 3 Comprobaciones realizadas

1. Validación de los ocho archivos con `nbformat` y compilación de sus 45 celdas de código.
2. Ejecución completa original 01–08 desde una copia sin `data/` inicial y usando el ZIP real.
3. Ejecución completa revisada 01–08, cada notebook en un kernel independiente, incluido reentrenamiento a los tres horizontes.
4. Igualdad del JSON completo entre la corrida original, los artefactos versionados y la corrida revisada. No se compararon solo unas métricas redondeadas.
5. Igualdad de `pfc_monthly.parquet`, `rondas_preparadas.parquet`, lista de variables, `entradas_anuales.parquet` y `prueba_anual.parquet` entre ambas ejecuciones.
6. Prueba de causalidad temporal de atributos: se alteraron clima, conflicto, precio e IPC desde febrero de 2016 y se volvió a ejecutar la preparación. Ninguna de las **27.149 filas anteriores** cambió.
7. Comprobación de doce combinaciones históricas de ronda y horizonte, con **11.908 predicciones** en total: fechas, matrices, alertas y F1; en las últimas rondas, también AP, precisión, sensibilidad y recall de entradas.
8. Reproducción de las **1.012 probabilidades de cada horizonte** a partir del joblib y sus entradas, con tolerancia numérica de `1e-12` frente al JSON.
9. Prueba local de carga de artefactos y respuestas de `/health` y `/pronosticos` mediante TestClient, sin llamar a Gemini.
10. Prueba del notebook 04 con directorio de trabajo en la raíz del repositorio.
11. **22 pruebas unitarias e integración aprobadas** de datos, entrenamiento, API y chat. El chat usa un servidor simulado.
12. `ruff check`, `ruff format --check`, `pip check` y `git diff --check` correctos. Conversión de los ocho notebooks ejecutados a HTML y revisión visual de los gráficos nuevos de IPC, matrices y precisión–sensibilidad.

Los mensajes de servicios fallidos que aparecen en las pruebas negativas son esperados: se simulan artefactos ausentes y errores de Gemini. No son fallos de la corrida con datos reales. La conversión HTML advierte que algunas imágenes de matplotlib no tienen texto alternativo; los resultados numéricos también se muestran en tablas.

Identificador del archivo original utilizado:

```text
predicting_food_crises_data.zip
SHA-256 c3b8ce194144ed3e11310fdbe8c840b5a7bcf0f2e339cbee4fe3faeacd8362f8
```

Entorno verificado: Python 3.12, numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, scipy 1.18.1 y joblib 1.6.0. `httpx` se declara en los requisitos de notebooks para la comprobación local de API.

## 4 Resultados conservados

Prueba final con IPC objetivo de febrero de 2020:

| Horizonte | Casos | F1 modelo | F1 persistencia | AP modelo | Nuevas crisis detectadas | Falsas alertas del modelo |
|---|---:|---:|---:|---:|---:|---:|
| 1 año | 1.011 | 0,7984 | 0,8062 | 0,8767 | 6 de 45 | 54 |
| 2 años | 1.010 | 0,6131 | 0,7262 | 0,6883 | 25 de 73 | 171 |
| 3 años | 935 | 0,4064 | 0,5766 | 0,5629 | 56 de 75 | 457 |

La persistencia conserva un F1 superior en los tres horizontes. La versión revisada no presenta el modelo como mejor en todas las métricas ni ajusta resultados para obtener esa conclusión. A tres años aumenta la detección de entradas nuevas, pero también el número de falsas alertas.

## 5 Limitaciones que permanecen

- **Extremos de NDVI.** Siguen en las entradas del experimento. Se documentan y se debe contrastar su tratamiento con la fuente y una evaluación de sensibilidad. No se modificaron arbitrariamente para mejorar las métricas.
- **Prueba retrospectiva.** El periodo final ya había sido examinado en una versión previa del proyecto. La correcta separación del entrenamiento actual no convierte esa evaluación en una validación prospectiva inédita.
- **Calibración pendiente.** Los modelos balanceados, el umbral bajo del horizonte largo y el reajuste final requieren comprobar calibración con datos comparables nuevos.
- **Selección limitada.** Se comparan tres configuraciones predefinidas; no se implementa una búsqueda extensa. Selección de candidato y umbral comparten validación. AP se conserva agregado, sin resultados independientes por fold ni intervalos de confianza.
- **Cobertura temporal y geográfica.** Los objetivos de 2021–2023 no tienen etiquetas en el dataset. La validación no demuestra generalización a distritos o países nunca observados ni validez para el presente.
- **Operación y mantenimiento.** Las pruebas locales no acreditan el despliegue remoto de AWS. No existen supervisión continua de drift ni reentrenamiento automático. No se publicó infraestructura ni se hicieron peticiones al servicio externo de Gemini.

## 6 Dónde consultar y repetir

- Fuentes editables: `notebooks/01_...ipynb` a `notebooks/08_...ipynb`.
- Datos intermedios reproducidos: `data/`.
- Figuras nuevas: `reports/figures/03_cobertura_historica.png`, `03_distribucion_espacial.png`, `03_fases_ipc.png`, `07_matrices_confusion.png` y `07_curvas_precision_recall.png`.
- Tablas: `reports/tablas/07_prueba_final.csv` y `07_rondas_historicas.csv`.
- Resumen comprobado: `reports/tablas/revision_notebooks.json`.


```powershell
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python ejecutar_ml.py
.venv/Scripts/python -m unittest discover -s tests -v
```

Para ejecutar solo presentación y verificación, utilizando artefactos existentes:

```powershell
.venv/Scripts/python ejecutar_ml.py --desde 7 --hasta 8
```

Se conservan únicamente los ocho notebooks fuente revisados; se eliminaron sus copias ejecutadas. El README y el ejecutor se mantienen como estaban en main. El informe Word, las diapositivas y los cuatro artefactos versionados del modelo no fueron modificados. No se desplegó infraestructura.

Fuentes externas contrastadas: [catálogo del Banco Mundial](https://microdata.worldbank.org/catalog/3811), [Average Precision de scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html), [validación cruzada de scikit-learn](https://scikit-learn.org/stable/modules/cross_validation.html) y [ejecución y guardado con NBClient](https://nbclient.readthedocs.io/en/latest/client.html).
