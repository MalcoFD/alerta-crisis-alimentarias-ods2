"""Modelos directos a 12, 24 y 36 meses con evaluación temporal."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RAIZ = Path(__file__).resolve().parent
UMBRAL = 0.5
ESPECIFICIDAD_MINIMA = 0.5


def candidatos(numericas):
    for nombre, estimador in (
        ("Regresión logística balanceada", LogisticRegression(class_weight="balanced", max_iter=1000)),
        ("Gradient Boosting", HistGradientBoostingClassifier(max_iter=150, random_state=42)),
        (
            "Gradient Boosting balanceado",
            HistGradientBoostingClassifier(
                max_iter=100, max_leaf_nodes=15, class_weight="balanced", random_state=42
            ),
        ),
    ):
        pasos = [("mediana", SimpleImputer(strategy="median", add_indicator=True))]
        if isinstance(estimador, LogisticRegression):
            pasos.append(("escala", StandardScaler()))
        prep = ColumnTransformer(
            [
                ("numericas", Pipeline(pasos), numericas),
                ("pais", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["country"]),
            ]
        )
        yield nombre, Pipeline([("prep", prep), ("clasificador", estimador)])


def seleccionar(previo, variables, numericas):
    opciones = dict(candidatos(numericas))
    fecha = previo.date.max()
    validacion = previo[previo.date.eq(fecha)]
    ajuste = previo[previo.objetivo.lt(fecha)]
    if (
        len(ajuste) < 100
        or len(validacion) < 100
        or any(
            grupo.crisis.value_counts().reindex([False, True], fill_value=0).min() < 10
            for grupo in (ajuste, validacion)
        )
    ):
        return (
            opciones["Gradient Boosting"],
            UMBRAL,
            {
                "modelo": "Gradient Boosting",
                "validacion": None,
                "motivo": "La ronda de validación y su entrenamiento anterior no aportan soporte suficiente por clase.",
            },
        )

    scores = {}
    probabilidades = {}
    for nombre, modelo in opciones.items():
        p = modelo.fit(ajuste[variables], ajuste.crisis).predict_proba(validacion[variables])[:, 1]
        scores[nombre] = average_precision_score(validacion.crisis, p)
        probabilidades[nombre] = p
    nombre = max(scores, key=scores.get)
    precision, recall, umbrales = precision_recall_curve(validacion.crisis, probabilidades[nombre])
    denominador = (precision[:-1] + recall[:-1]).clip(min=1e-12)
    f1 = 2 * precision[:-1] * recall[:-1] / denominador
    negativos = np.sort(probabilidades[nombre][~validacion.crisis.to_numpy()])
    especificidad = np.searchsorted(negativos, umbrales, side="left") / len(negativos)
    elegibles = np.flatnonzero(especificidad >= ESPECIFICIDAD_MINIMA)
    mejor = int(elegibles[f1[elegibles].argmax()]) if len(elegibles) else None
    umbral = float(umbrales[mejor]) if mejor is not None else UMBRAL
    motivo = (
        "Mayor Average Precision en validación. Umbral elegido por F1 con especificidad mínima de 50 %."
        if mejor is not None
        else "Mayor Average Precision en validación. Umbral 0,50 al no encontrar un corte elegible."
    )
    return (
        clone(opciones[nombre]),
        umbral,
        {
            "modelo": nombre,
            "motivo": motivo,
            "validacion": {
                "origen": fecha.date().isoformat(),
                "filas": len(validacion),
                "ajuste_filas": len(ajuste),
                "positivos": int(validacion.crisis.sum()),
                "average_precision": scores,
                "especificidad": None if mejor is None else float(especificidad[mejor]),
            },
        },
    )


def contar_confusion(y, pred):
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[False, True]).ravel()
    return dict(zip(("tn", "fp", "fn", "tp"), map(int, (tn, fp, fn, tp))))


def particionar(origenes, anios):
    observado = origenes[["admin_code", "date", "ipc_actual"]].rename(
        columns={"date": "objetivo", "ipc_actual": "ipc_objetivo"}
    )
    pares = origenes.assign(objetivo=origenes.date + pd.DateOffset(years=anios)).merge(
        observado, on=["admin_code", "objetivo"], validate="one_to_one"
    )
    pares["crisis"] = pares.ipc_objetivo.ge(3)
    prueba = pares[pares.objetivo.ge("2019-01-01")]
    previo = pares[pares.objetivo.lt(prueba.date.min())]
    return pares, previo, prueba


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
    historico = []
    for anios in (1, 2, 3):
        objetivo = ultima + pd.DateOffset(years=anios)
        pares, previo, prueba = particionar(origenes, anios)
        if not previo.crisis.nunique() == prueba.crisis.nunique() == 2:
            raise ValueError(f"No hay suficientes clases observadas para el horizonte de {anios} años.")
        modelo, umbral, seleccion = seleccionar(previo, variables, numericas)
        modelo.fit(previo[variables], previo.crisis)
        estimado = modelo.predict_proba(prueba[variables])[:, 1]
        comparacion = prueba[["admin_code", "date", "objetivo", "ipc_actual", "ipc_objetivo"]].copy()
        comparacion["anios"] = anios
        comparacion["probabilidad"] = estimado
        historico.append(comparacion)
        persistencia = prueba.ipc_actual.ge(3)
        alerta = estimado >= umbral
        comparacion["alerta"] = alerta
        entradas = ~persistencia
        evaluacion = {
            "filas": len(prueba),
            "positivos": int(prueba.crisis.sum()),
            "primera_fecha_origen": prueba.date.min().date().isoformat(),
            "ultima_etiqueta_entrenamiento": previo.objetivo.max().date().isoformat(),
            "matriz": contar_confusion(prueba.crisis, alerta),
            "matriz_persistencia": contar_confusion(prueba.crisis, persistencia),
            "recall_persistencia": recall_score(prueba.crisis, persistencia),
            "curva_pr": [],
            "seleccion": seleccion,
            "entrenamiento_filas": len(previo),
            "primera_fecha_objetivo": prueba.objetivo.min().date().isoformat(),
            "ultima_fecha_objetivo": prueba.objetivo.max().date().isoformat(),
            "f1": f1_score(prueba.crisis, alerta),
            "precision": precision_score(prueba.crisis, alerta, zero_division=0),
            "recall": recall_score(prueba.crisis, alerta, zero_division=0),
            "recall_entradas": recall_score(prueba.crisis[entradas], alerta[entradas], zero_division=0),
            "average_precision": average_precision_score(prueba.crisis, estimado),
            "f1_persistencia": f1_score(prueba.crisis, persistencia),
        }
        p, r, _ = precision_recall_curve(prueba.crisis, estimado)
        indices = sorted({round(i * (len(p) - 1) / 100) for i in range(101)})
        evaluacion["curva_pr"] = [{"precision": float(p[i]), "recall": float(r[i])} for i in indices]
        modelo.fit(pares[variables], pares.crisis)
        modelos[anios] = modelo
        probabilidad = modelo.predict_proba(actual[variables])[:, 1]
        filas = actual[["admin_code", "admin_name", "country", "lat", "lon", "ipc_actual"]].copy()
        filas["distrito_id"] = filas.pop("admin_code").astype(str)
        filas["probabilidad"] = probabilidad
        filas["alerta"] = probabilidad >= umbral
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
        {"modelos": modelos, "variables": variables, "origen": resultado["origen"]},
        destino / "modelos_anuales.joblib",
    )
    actual[["admin_code", *variables]].to_parquet(destino / "entradas_anuales.parquet", index=False)
    pd.concat(historico, ignore_index=True).to_parquet(destino / "prueba_anual.parquet", index=False)
    temporal = destino / "pronosticos_anuales.tmp"
    temporal.write_text(json.dumps(resultado, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporal.replace(destino / "pronosticos_anuales.json")


if __name__ == "__main__":
    matriz = pd.read_parquet(RAIZ / "rondas_preparadas.parquet")
    numericas = pd.read_csv(RAIZ / "features_numericas.csv", header=None)[0].tolist()
    entrenar(matriz, numericas, RAIZ / "artifacts")
