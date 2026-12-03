"""Candidatos supervisados y calibración temporal del SVM."""

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.frozen import FrozenEstimator
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_sample_weight

CAJA_NEGRA = ("Random Forest", "Extra Trees", "HistGradientBoosting", "SVM RBF", "Red neuronal MLP")
REFERENCIA_BLANCA = "Regresión logística balanceada"
RESPALDO = "HistGradientBoosting"


class HistorialInsuficiente(ValueError):
    """La calibración temporal no dispone de ambas clases en ajuste y calibración."""


def candidatos(numericas):
    estimadores = (
        (
            "Random Forest",
            RandomForestClassifier(
                n_estimators=120, min_samples_leaf=3, class_weight="balanced", n_jobs=2, random_state=42
            ),
        ),
        (
            "Extra Trees",
            ExtraTreesClassifier(
                n_estimators=120, min_samples_leaf=3, class_weight="balanced", n_jobs=2, random_state=42
            ),
        ),
        (
            "HistGradientBoosting",
            HistGradientBoostingClassifier(
                max_iter=150, max_leaf_nodes=15, class_weight="balanced", random_state=42
            ),
        ),
        ("SVM RBF", SVC(kernel="rbf", C=1.0, gamma="scale", class_weight="balanced", cache_size=256)),
        (
            "Red neuronal MLP",
            MLPClassifier(
                hidden_layer_sizes=(32, 16),
                max_iter=160,
                learning_rate_init=0.003,
                tol=1e-3,
                n_iter_no_change=12,
                early_stopping=False,
                random_state=42,
            ),
        ),
        (REFERENCIA_BLANCA, LogisticRegression(class_weight="balanced", max_iter=1000)),
    )
    for nombre, estimador in estimadores:
        pasos = [("mediana", SimpleImputer(strategy="median", add_indicator=True))]
        if isinstance(estimador, (LogisticRegression, SVC, MLPClassifier)):
            pasos.append(("escala", StandardScaler()))
        prep = ColumnTransformer(
            [
                ("numericas", Pipeline(pasos), numericas),
                ("pais", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["country"]),
            ]
        )
        yield nombre, Pipeline([("prep", prep), ("clasificador", estimador)])


def ajustar(modelo, filas, variables):
    """Ajusta todo el Pipeline; el SVM reserva una ronda para calibración sigmoide."""
    estimador = modelo.named_steps["clasificador"]
    if isinstance(estimador, SVC):
        for fecha in sorted(filas.date.unique(), reverse=True):
            ajuste = filas.loc[filas.objetivo.lt(fecha)]
            calibracion = filas.loc[filas.date.eq(fecha)]
            if all(
                len(g) >= 20 and g.crisis.value_counts().reindex([False, True], fill_value=0).min() >= 3
                for g in (ajuste, calibracion)
            ):
                modelo.fit(ajuste[variables], ajuste.crisis)
                calibrado = CalibratedClassifierCV(FrozenEstimator(modelo), method="sigmoid")
                calibrado.fit(calibracion[variables], calibracion.crisis)
                calibrado.corte_temporal_ = {
                    "origen_calibracion": fecha.date().isoformat(),
                    "ultima_etiqueta_ajuste": ajuste.objetivo.max().date().isoformat(),
                    "ultima_etiqueta_calibracion": calibracion.objetivo.max().date().isoformat(),
                    "ajuste_filas": len(ajuste),
                    "calibracion_filas": len(calibracion),
                }
                return calibrado
        raise HistorialInsuficiente("No hay una ronda temporal con ambas clases para calibrar SVM RBF.")
    opciones = {}
    if isinstance(estimador, MLPClassifier):
        opciones["clasificador__sample_weight"] = compute_sample_weight("balanced", filas.crisis)
    modelo.fit(filas[variables], filas.crisis, **opciones)
    return modelo


def tipo_modelo(nombre):
    return "caja_blanca" if nombre == REFERENCIA_BLANCA else "caja_negra"


def probabilidad(modelo, entradas):
    p = np.asarray(modelo.predict_proba(entradas)[:, 1], dtype=float)
    if not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("El estimador produjo probabilidades inválidas.")
    return p
