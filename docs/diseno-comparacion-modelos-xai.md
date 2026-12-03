# Comparación de cinco modelos de caja negra y explicabilidad

Propuesta aprobada por el usuario el 2 de diciembre de 2026. El desarrollo conserva el flujo del material docente de `material-ml`: panorama, datos, exploración, preparación, selección, ajuste, presentación y mantenimiento. Los notebooks también conservan su correspondencia con los siete apartados del informe.

Se comparan Random Forest, Extra Trees, HistGradientBoosting, SVM RBF y MLP; regresión logística balanceada es la referencia interpretable y persistencia la referencia sin entrenamiento. Los seis estimadores usan los mismos pares por horizonte y cortes temporales. Se selecciona por AP de validación y se fija un umbral por F1 con especificidad mínima de 50 %. La prueba no elige modelos ni umbrales.

El SVM se calibra con una ronda posterior al ajuste, manteniendo las etiquetas de ajuste anteriores al origen de calibración. Se declara explícitamente cuando el historial no permite calibrarlo. La calibración forma parte de su procedimiento de entrenamiento y puede usar menos filas para el estimador base. El MLP utiliza escalado y pesos de muestras; los ensambles y la regresión emplean pesos de clases.

Las salidas incluyen métricas de validación y prueba de cada candidato, tiempo de ajuste, matrices, detección de entradas y métricas de calibración. El panel y los notebooks muestran la comparación por horizonte. Los artefactos se regeneran a partir de los datos reales; las métricas antiguas se conservan como referencia de revisión, no como resultados nuevos.

La explicación local utiliza SHAP por permutación en el espacio de entradas originales, con referencia histórica, semilla y presupuesto de cálculo fijos. Se devuelve la contribución de todos los atributos, la base, la probabilidad y el residuo de reconstrucción. Se conserva la sensibilidad de cuatro variables para escenarios. Las contribuciones no se presentan como causas. Gemini recibe los resultados calculados y los redacta, sin inventar atribuciones.

Orden de trabajo: implementar candidatos y calibración; verificar cortes y métricas; entrenar y exportar; integrar comparación y XAI en API y panel; actualizar notebooks y documentación del método; ejecutar pruebas unitarias, integración y compilación. Se conservan el README y el informe Word y no se crean copias de notebooks ejecutados. Las pruebas de Gemini usan un servidor simulado, sin consumir la clave real.
