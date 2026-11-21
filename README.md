# Alerta temprana de crisis alimentarias · ODS 2 Hambre Cero

Proyecto de Machine Learning End-to-End: predecir si un distrito estará en **Crisis o peor (IPC ≥ 3)** en la próxima evaluación de FEWS NET (3-4 meses después). Se usan clima satelital, conflicto, precios de alimentos y el historial IPC.

- **Dataset:** *Predicting Food Crises* (World Bank, 2020). 183 596 filas distrito × mes, 1 162 distritos, 21 países, 2007-2020.
- **Tarea:** clasificación binaria supervisada, con clases desbalanceadas (~14 % de crisis).
- **Referencias a superar:** persistencia (`IPC actual ≥ 3`) y la proyección experta de FEWS NET.

## Cómo empezar
1. Instalar las dependencias:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Descargar `predicting_food_crises_data.zip` desde https://microdata.worldbank.org/catalog/3811/get-microdata (requiere cuenta gratuita) y colocarlo en la **raíz del proyecto**.
3. Abrir `notebooks/` y ejecutarlos **en orden**. Cada notebook guarda lo que necesita el siguiente.

## Notebooks (pasos del PDF «Proyecto End to end ML»)
| Notebook | Paso |
|---|---|
| `01_panorama_general` | 1. Mire el panorama general: problema, tarea de ML, métricas |
| `02_obtencion_datos` | 2. Obtenga los datos: carga, significado, faltantes, distribuciones, target y split |
| `03_exploracion_visualizacion` | 3. Descubra y visualice: mapas, correlaciones, combinación de atributos |
| `04_preparacion_datos` | 4. Prepare los datos: limpieza, imputación, features, OneHot, escalado, Pipeline |
| `05_modelado` | 5. Seleccione y entrene: baselines, 4 modelos, CV temporal, hold-out |
| `06_ajuste_evaluacion` | 6. Ajuste: RandomizedSearch, GridSearch, umbral y evaluación final en test |

Pendiente: 7. Presentar la solución (informe) · 8. Desplegar y monitorear.

## Estructura
```
notebooks/         01 → 06
models/            modelo final (lo genera el notebook 06)
reports/figures/   figuras para el informe
*.zip, *.parquet   datos e intermedios en la raíz (no se suben a git)
```

## Split temporal (no aleatorio: evita usar el futuro)
| Split | Rondas | Filas | % crisis |
|---|---|---|---|
| train | 2009-07 → 2016-10 | 30 436 | 11,2 % |
| valid | 2017-02 → 2018-10 | 6 269 | 23,3 % |
| test  | 2019-02 → 2019-10 | 3 033 | 28,9 % |
