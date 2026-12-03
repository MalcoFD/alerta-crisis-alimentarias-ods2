"""Modelos directos a 12, 24 y 36 meses con evaluación temporal."""

import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GridSearchCV

from backend.app.modelos import (
    RESPALDO,
    HistorialInsuficiente,
    ajustar,
    candidatos,
    probabilidad,
    tipo_modelo,
)

RAIZ = Path(__file__).resolve().parent
UMBRAL = 0.5
ESPECIFICIDAD_MINIMA = 0.5
RONDAS_VALIDACION = 3
# Fase 8: se afina el ensamble elegido. Solo Random Forest y Extra Trees compiten por el primer
# puesto en validación; cada hiperparámetro responde a un problema concreto del proyecto:
# - min_samples_leaf: pocas crisis por horizonte (sobre todo a 3 años). Hojas grandes evitan
#   memorizar distritos y suavizan las probabilidades con las que se fija el umbral.
# - max_features: el estado IPC domina. Menos atributos por división obliga a usar clima,
#   conflicto y precios, que son las señales que pueden anticipar crisis nuevas.
# - class_weight: 13 % de crisis. "balanced_subsample" recalcula los pesos en cada muestra.
# n_estimators no se busca: más árboles solo reducen varianza. La rejilla incluye la
# configuración inicial de candidatos(): el AP medio afinado nunca queda por debajo de ella.
_ENSAMBLES = {
    "clasificador__min_samples_leaf": [1, 3, 5, 10, 20],
    "clasificador__max_features": ["sqrt", 0.5, 1.0],
    "clasificador__class_weight": ["balanced", "balanced_subsample"],
}
REJILLAS = {"Random Forest": _ENSAMBLES, "Extra Trees": _ENSAMBLES}


def ventanas_temporales(previo):
    ventanas = []
    for fecha in sorted(previo.date.unique(), reverse=True):
        ajuste = previo[previo.objetivo.lt(fecha)]
        validacion = previo[previo.date.eq(fecha)]
        if all(
            len(grupo) >= 100 and grupo.crisis.value_counts().reindex([False, True], fill_value=0).min() >= 10
            for grupo in (ajuste, validacion)
        ):
            ventanas.append((fecha, ajuste, validacion))
        if len(ventanas) == RONDAS_VALIDACION:
            break
    ventanas.reverse()
    return ventanas


def elegir_umbral(etiquetas, probabilidades):
    precision, recall, umbrales = precision_recall_curve(etiquetas, probabilidades)
    denominador = (precision[:-1] + recall[:-1]).clip(min=1e-12)
    f1 = 2 * precision[:-1] * recall[:-1] / denominador
    negativos = np.sort(probabilidades[~etiquetas])
    especificidad = np.searchsorted(negativos, umbrales, side="left") / len(negativos)
    elegibles = np.flatnonzero(especificidad >= ESPECIFICIDAD_MINIMA)
    mejor = int(elegibles[f1[elegibles].argmax()]) if len(elegibles) else None
    umbral = float(umbrales[mejor]) if mejor is not None else UMBRAL
    return umbral, None if mejor is None else float(especificidad[mejor])


def metricas_probabilidades(y, p, umbral):
    pred = np.asarray(p) >= umbral
    m = contar_confusion(y, pred)
    return {
        "average_precision": min(1.0, float(average_precision_score(y, p))),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "especificidad": m["tn"] / (m["tn"] + m["fp"]) if m["tn"] + m["fp"] else 0.0,
        "brier": float(brier_score_loss(y, p)),
        "log_loss": float(log_loss(y, p, labels=[False, True])),
        "matriz": m,
    }


def buscar_hiperparametros(nombre, especificacion, previo, ventanas, variables):
    """GridSearchCV con las mismas ventanas temporales de validación; nunca toca la prueba."""
    rejilla = REJILLAS.get(nombre)
    if rejilla is None:
        return especificacion, None
    particiones = [
        (previo.index.get_indexer(ajuste.index), previo.index.get_indexer(validacion.index))
        for _, ajuste, validacion in ventanas
    ]
    inicio = perf_counter()
    busqueda = GridSearchCV(
        clone(especificacion),
        rejilla,
        scoring="average_precision",
        cv=particiones,
        refit=False,
        error_score="raise",
        n_jobs=4,
    )
    busqueda.fit(previo[variables], previo.crisis)
    r = busqueda.cv_results_
    predeterminados = {clave: especificacion.get_params()[clave] for clave in rejilla}
    configuraciones = [
        {
            "parametros": {clave.removeprefix("clasificador__"): valor for clave, valor in params.items()},
            "ap_medio": float(r["mean_test_score"][i]),
            "ap_ventanas": [float(r[f"split{k}_test_score"][i]) for k in range(len(particiones))],
            "predeterminada": params == predeterminados,
        }
        for i, params in enumerate(r["params"])
    ]
    base = next(c for c in configuraciones if c["predeterminada"])
    mejores = busqueda.best_params_
    return clone(especificacion).set_params(**mejores), {
        "modelo": nombre,
        "metodo": "GridSearchCV",
        "metrica": "average_precision",
        "ventanas": [f.date().isoformat() for f, _, _ in ventanas],
        "rejilla": {clave.removeprefix("clasificador__"): valores for clave, valores in rejilla.items()},
        "combinaciones": len(configuraciones),
        "parametros_predeterminados": base["parametros"],
        "mejores_parametros": {
            clave.removeprefix("clasificador__"): valor for clave, valor in mejores.items()
        },
        "ap_predeterminado": base["ap_medio"],
        "ap_mejor": float(busqueda.best_score_),
        "segundos": perf_counter() - inicio,
        "configuraciones": configuraciones,
    }


def predecir_ventanas(nombre, especificacion, ventanas, variables, cache):
    predicciones = []
    segundos = 0.0
    params = tuple(
        sorted((k, str(v)) for k, v in especificacion.get_params().items() if k.startswith("clasificador__"))
    )
    for _, ajuste, validacion in ventanas:
        clave = (nombre, params, tuple(ajuste.index), tuple(validacion.index))
        if clave not in cache:
            inicio = perf_counter()
            modelo = ajustar(clone(especificacion), ajuste, variables)
            cache[clave] = (probabilidad(modelo, validacion[variables]), perf_counter() - inicio)
        p, duracion = cache[clave]
        predicciones.append(p)
        segundos += duracion
    return np.concatenate(predicciones), segundos


def comparar_validacion(previo, variables, numericas, cache=None):
    opciones = dict(candidatos(numericas))
    ventanas = ventanas_temporales(previo)
    cache = {} if cache is None else cache
    resultados = {}
    if len(ventanas) < 2:
        for nombre in opciones:
            resultados[nombre] = {"umbral": UMBRAL, "validacion": None, "segundos_validacion": 0.0}
        return (
            opciones,
            RESPALDO,
            resultados,
            {
                "modelo": RESPALDO,
                "validacion": None,
                "motivo": "Hay menos de dos rondas de validación con soporte suficiente; se usa HistGradientBoosting y umbral 0,50 predefinidos.",
            },
        )
    etiquetas = pd.concat([v.crisis for _, _, v in ventanas]).to_numpy()
    scores = {}
    for nombre, especificacion in opciones.items():
        segundos = 0.0
        try:
            p, segundos = predecir_ventanas(nombre, especificacion, ventanas, variables, cache)
            umbral, especificidad = elegir_umbral(etiquetas, p)
            m = metricas_probabilidades(etiquetas, p, umbral)
            resultados[nombre] = {
                "umbral": umbral,
                "validacion": m,
                "segundos_validacion": segundos,
                "especificidad_elegible": especificidad,
            }
            scores[nombre] = m["average_precision"]
        except HistorialInsuficiente as error:
            resultados[nombre] = {
                "umbral": UMBRAL,
                "validacion": None,
                "segundos_validacion": segundos,
                "motivo": str(error),
            }
    mejor = max(scores, key=scores.get)
    afinado, busqueda = buscar_hiperparametros(mejor, opciones[mejor], previo, ventanas, variables)
    if busqueda is not None:
        opciones[mejor] = afinado
        p, segundos = predecir_ventanas(mejor, afinado, ventanas, variables, cache)
        umbral, especificidad = elegir_umbral(etiquetas, p)
        resultados[mejor] = {
            "umbral": umbral,
            "validacion": metricas_probabilidades(etiquetas, p, umbral),
            "segundos_validacion": segundos + busqueda["segundos"],
            "especificidad_elegible": especificidad,
            "parametros": busqueda["mejores_parametros"],
        }
        busqueda["ap_validacion_agregado"] = resultados[mejor]["validacion"]["average_precision"]
    return (
        opciones,
        mejor,
        resultados,
        {
            "modelo": mejor,
            "motivo": "Mayor AP de validación temporal entre cinco cajas negras y regresión logística, con sus configuraciones iniciales. Después, GridSearchCV afina los hiperparámetros del elegido en las mismas ventanas temporales. El umbral se elige con el modelo afinado, por F1 con especificidad mínima de 50 %; si no hay corte elegible se usa 0,50.",
            "busqueda": busqueda,
            "validacion": {
                "origen": ventanas[-1][0].date().isoformat(),
                "origenes": [f.date().isoformat() for f, _, _ in ventanas],
                "filas": len(etiquetas),
                "ajuste_filas": len(ventanas[-1][1]),
                "positivos": int(etiquetas.sum()),
                "average_precision": scores,
                "especificidad": resultados[mejor]["especificidad_elegible"],
                "candidatos": [{"modelo": n, "tipo": tipo_modelo(n), **r} for n, r in resultados.items()],
            },
        },
    )


def seleccionar(previo, variables, numericas):
    opciones, nombre, resultados, seleccion = comparar_validacion(previo, variables, numericas)
    return clone(opciones[nombre]), resultados[nombre]["umbral"], seleccion


def contar_confusion(y, pred):
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[False, True]).ravel()
    return dict(zip(("tn", "fp", "fn", "tp"), map(int, (tn, fp, fn, tp))))


def metricas_alerta(ronda):
    crisis = ronda.ipc_objetivo.ge(3)
    persistencia = ronda.ipc_actual.ge(3)
    entradas = crisis & ~persistencia
    return {
        "matriz": contar_confusion(crisis, ronda.alerta),
        "matriz_persistencia": contar_confusion(crisis, persistencia),
        "f1": f1_score(crisis, ronda.alerta, zero_division=0),
        "f1_persistencia": f1_score(crisis, persistencia, zero_division=0),
        "crisis_nuevas": int(entradas.sum()),
        "crisis_nuevas_detectadas": int((entradas & ronda.alerta).sum()),
    }


def particionar(origenes, anios):
    observado = origenes[["admin_code", "date", "ipc_actual"]].rename(
        columns={"date": "objetivo", "ipc_actual": "ipc_objetivo"}
    )
    pares = origenes.assign(objetivo=origenes.date + pd.DateOffset(years=anios)).merge(
        observado, on=["admin_code", "objetivo"], validate="one_to_one"
    )
    pares["crisis"] = pares.ipc_objetivo.ge(3)
    prueba = pares[pares.objetivo.ge("2019-01-01")]
    previo_final = pares[pares.objetivo.lt(prueba.date.max())]
    return pares, previo_final, prueba


def evaluar_rondas(pares, prueba, anios, variables, numericas):
    historico = []
    resultados = []
    cache = {}
    for fecha, ronda in prueba.groupby("objetivo"):
        origen = ronda.date.iloc[0]
        previo = pares[pares.objetivo.lt(origen)]
        if previo.crisis.nunique() != 2:
            raise ValueError(f"No hay ambas clases antes de {origen.date()} para {anios} años.")
        opciones, elegido, ajustes, seleccion = comparar_validacion(previo, variables, numericas, cache)
        comparaciones = []
        for nombre, especificacion in opciones.items():
            inicio = perf_counter()
            try:
                candidato = ajustar(clone(especificacion), previo, variables)
            except HistorialInsuficiente as error:
                comparaciones.append(
                    {
                        "modelo": nombre,
                        "tipo": tipo_modelo(nombre),
                        "estado": "sin_historial",
                        "motivo": str(error),
                        "seleccionado": False,
                        "umbral": UMBRAL,
                    }
                )
                continue
            p = probabilidad(candidato, ronda[variables])
            corte = ajustes[nombre]["umbral"]
            nuevas = ronda.crisis & ronda.ipc_actual.lt(3)
            comparaciones.append(
                {
                    "modelo": nombre,
                    "tipo": tipo_modelo(nombre),
                    "estado": "evaluado",
                    "seleccionado": nombre == elegido,
                    "umbral": corte,
                    "validacion": ajustes[nombre]["validacion"],
                    "segundos_validacion": ajustes[nombre]["segundos_validacion"],
                    "segundos_ajuste": perf_counter() - inicio,
                    "calibracion": getattr(candidato, "corte_temporal_", None),
                    "crisis_nuevas": int(nuevas.sum()),
                    "crisis_nuevas_detectadas": int((nuevas & (p >= corte)).sum()),
                    **metricas_probabilidades(ronda.crisis, p, corte),
                }
            )
            print(
                f"  {anios} año(s), objetivo {fecha:%Y-%m}: {nombre}, AP {comparaciones[-1]['average_precision']:.4f}",
                flush=True,
            )
            if nombre == elegido:
                modelo, umbral, estimado = candidato, corte, p
        comparacion = ronda[["admin_code", "date", "objetivo", "ipc_actual", "ipc_objetivo"]].copy()
        comparacion["anios"] = anios
        comparacion["probabilidad"] = estimado
        comparacion["alerta"] = comparacion.probabilidad.ge(umbral)
        historico.append(comparacion)
        resultados.append(
            {
                "origen": origen.date().isoformat(),
                "objetivo": fecha.date().isoformat(),
                "ultima_etiqueta_entrenamiento": previo.objetivo.max().date().isoformat(),
                "umbral": umbral,
                "filas": len(ronda),
                **metricas_alerta(comparacion),
                "comparacion_modelos": comparaciones,
            }
        )
    return historico, resultados, modelo, umbral, seleccion


def entrenar(origenes, numericas, destino):
    variables = [*numericas, "country"]
    ultima = origenes.date.max()
    actual = origenes[origenes.date.eq(ultima)]
    resultado = {"origen": ultima.date().isoformat(), "umbral": UMBRAL, "horizontes": []}
    explorado = origenes[origenes.date.lt("2016-02-01")]
    resumen = (
        explorado.assign(crisis=explorado.ipc_actual.ge(3))
        .groupby("date")
        .agg(casos=("admin_code", "size"), crisis=("crisis", "sum"))
        .reset_index()
    )
    resultado["exploracion"] = json.loads(resumen.to_json(orient="records", date_format="iso"))
    modelos = {}
    referencias_xai = {}
    historico = []
    for anios in (1, 2, 3):
        objetivo = ultima + pd.DateOffset(years=anios)
        pares, previo, prueba = particionar(origenes, anios)
        if prueba.empty or prueba.loc[prueba.objetivo.eq(prueba.objetivo.max()), "crisis"].nunique() != 2:
            raise ValueError(f"No hay suficientes clases para la prueba final de {anios} años.")
        bloques, rondas, modelo, umbral, seleccion = evaluar_rondas(
            pares, prueba, anios, variables, numericas
        )
        historico.extend(bloques)
        final = bloques[-1]
        prueba = prueba.loc[final.index]
        estimado = final.probabilidad
        persistencia = prueba.ipc_actual.ge(3)
        alerta = final.alerta
        entradas = ~persistencia
        evaluacion = {
            "filas": len(prueba),
            "positivos": int(prueba.crisis.sum()),
            "primera_fecha_origen": prueba.date.min().date().isoformat(),
            "ultima_etiqueta_entrenamiento": previo.objetivo.max().date().isoformat(),
            **metricas_alerta(final),
            "rondas": rondas,
            "recall_persistencia": recall_score(prueba.crisis, persistencia),
            "curva_pr": [],
            "seleccion": seleccion,
            "comparacion_modelos": rondas[-1]["comparacion_modelos"],
            "entrenamiento_filas": len(previo),
            "primera_fecha_objetivo": prueba.objetivo.min().date().isoformat(),
            "ultima_fecha_objetivo": prueba.objetivo.max().date().isoformat(),
            "precision": precision_score(prueba.crisis, alerta, zero_division=0),
            "recall": recall_score(prueba.crisis, alerta, zero_division=0),
            "recall_entradas": recall_score(prueba.crisis[entradas], alerta[entradas], zero_division=0),
            "average_precision": min(1.0, average_precision_score(prueba.crisis, estimado)),
        }
        p, r, _ = precision_recall_curve(prueba.crisis, estimado)
        indices = sorted({round(i * (len(p) - 1) / 100) for i in range(101)})
        evaluacion["curva_pr"] = [{"precision": float(p[i]), "recall": float(r[i])} for i in indices]
        nombre = seleccion["modelo"]
        especificacion = dict(candidatos(numericas))[nombre]
        if seleccion.get("busqueda"):
            mejores = seleccion["busqueda"]["mejores_parametros"]
            especificacion.set_params(**{f"clasificador__{k}": v for k, v in mejores.items()})
        modelo = ajustar(especificacion, pares, variables)
        modelos[anios] = modelo
        referencias_xai[anios] = (
            pares[variables].sample(n=min(6, len(pares)), random_state=42).reset_index(drop=True)
        )
        probabilidad_actual = probabilidad(modelo, actual[variables])
        filas = actual[["admin_code", "admin_name", "country", "lat", "lon", "ipc_actual"]].copy()
        filas["distrito_id"] = filas.pop("admin_code").astype(str)
        filas["probabilidad"] = probabilidad_actual
        filas["alerta"] = probabilidad_actual >= umbral
        resultado["horizontes"].append(
            {
                "anios": anios,
                "umbral": umbral,
                "objetivo": objetivo.date().isoformat(),
                "evaluacion": evaluacion,
                "distritos": json.loads(filas.to_json(orient="records", double_precision=15)),
            }
        )
        print(
            f"{anios} año(s): {len(prueba)} ejemplos de prueba, AP {evaluacion['average_precision']:.4f}",
            flush=True,
        )
    destino.mkdir(exist_ok=True)
    joblib.dump(
        {
            "modelos": modelos,
            "variables": variables,
            "origen": resultado["origen"],
            "referencias_xai": referencias_xai,
        },
        destino / "modelos_anuales.joblib",
        compress=3,
    )
    actual[["admin_code", *variables]].to_parquet(destino / "entradas_anuales.parquet", index=False)
    pd.concat(historico, ignore_index=True).to_parquet(destino / "prueba_anual.parquet", index=False)
    temporal = destino / "pronosticos_anuales.tmp"
    temporal.write_text(json.dumps(resultado, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporal.replace(destino / "pronosticos_anuales.json")


if __name__ == "__main__":
    matriz = pd.read_parquet(RAIZ / "data" / "rondas_preparadas.parquet")
    numericas = pd.read_csv(RAIZ / "data" / "features_numericas.csv", header=None)[0].tolist()
    entrenar(matriz, numericas, RAIZ / "artifacts")
