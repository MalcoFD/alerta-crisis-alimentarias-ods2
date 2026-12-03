"""Atribuciones locales verificables; Gemini solo redacta la evidencia calculada."""

import numpy as np
import pandas as pd
import shap


def explicar_prediccion(modelo, entrada, referencia, variables):
    """SHAP aproximado en probabilidad, con todas las entradas originales como jugadores."""
    referencia = referencia[variables].head(6).copy()
    paises = sorted(set(referencia.country) | {entrada.country})
    codigos = {pais: i for i, pais in enumerate(paises)}
    pos_pais = variables.index("country")

    def codificar(tabla):
        tabla = tabla[variables].copy()
        tabla["country"] = tabla.country.map(codigos)
        return tabla.to_numpy(dtype=float)

    def predecir(matriz):
        tabla = pd.DataFrame(np.asarray(matriz, dtype=float), columns=variables)
        # La codificación numérica solo sirve al enmascarador; el Pipeline recibe el país original.
        indices = np.rint(tabla.iloc[:, pos_pais]).astype(int)
        tabla["country"] = [paises[i] for i in indices]
        return modelo.predict_proba(tabla)[:, 1]

    background = codificar(referencia)
    punto = codificar(entrada[variables].to_frame().T)
    explainer = shap.PermutationExplainer(
        predecir,
        shap.maskers.Independent(background, max_samples=6),
        feature_names=variables,
        seed=42,
    )
    explicacion = explainer(punto, max_evals=2 * len(variables) + 1, batch_size=128, silent=True)
    base = float(np.asarray(explicacion.base_values).ravel()[0])
    valores = np.asarray(explicacion.values[0], dtype=float)
    estimada = float(predecir(punto)[0])
    residuo = float(estimada - base - valores.sum())
    if not np.isfinite(valores).all() or abs(residuo) > 1e-6:
        raise ValueError("Las contribuciones SHAP no reconstruyen la probabilidad del modelo.")
    contribuciones = []
    for variable, aporte in zip(variables, valores, strict=True):
        original = entrada[variable]
        valor = original if variable == "country" else (None if pd.isna(original) else float(original))
        contribuciones.append({"variable": variable, "valor": valor, "aporte": float(aporte)})
    contribuciones.sort(key=lambda item: abs(item["aporte"]), reverse=True)
    return {
        "metodo": "SHAP por permutación aproximado",
        "espacio": "probabilidad",
        "valor_base": base,
        "probabilidad": estimada,
        "residuo": residuo,
        "referencias": len(referencia),
        "semilla": 42,
        "evaluaciones_maximas": 2 * len(variables) + 1,
        "contribuciones": contribuciones,
        "alcance": "Atribuciones aproximadas respecto a seis referencias históricas. No son efectos causales; la dependencia entre atributos puede afectar su interpretación.",
    }
