import unittest

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from backend.app.analisis import Pregunta
from backend.app.gemini import _cuerpo
from backend.app.xai import explicar_prediccion


class Explicabilidad(unittest.TestCase):
    def test_atribuciones_reconstruyen_probabilidad_incluyendo_pais(self):
        tabla = pd.DataFrame(
            {
                "ipc_actual": [1, 2, 3, 4, 1, 3],
                "country": ["Haiti", "Haiti", "Kenya", "Kenya", "Kenya", "Haiti"],
            }
        )
        variables = list(tabla.columns)
        prep = ColumnTransformer(
            [
                ("numero", "passthrough", ["ipc_actual"]),
                ("pais", OneHotEncoder(sparse_output=False), ["country"]),
            ]
        )
        modelo = make_pipeline(prep, LogisticRegression()).fit(tabla, [False, False, True, True, False, True])
        resultado = explicar_prediccion(modelo, tabla.iloc[2], tabla, variables)
        self.assertEqual({c["variable"] for c in resultado["contribuciones"]}, set(variables))
        self.assertAlmostEqual(resultado["probabilidad"], modelo.predict_proba(tabla.iloc[[2]])[0, 1])
        self.assertAlmostEqual(
            resultado["valor_base"] + sum(c["aporte"] for c in resultado["contribuciones"]),
            resultado["probabilidad"],
        )
        self.assertLess(abs(resultado["residuo"]), 1e-6)
        self.assertIn("No son efectos causales", resultado["alcance"])
        repetido = explicar_prediccion(modelo, tabla.iloc[2], tabla, variables)
        np.testing.assert_allclose(
            [c["aporte"] for c in resultado["contribuciones"]],
            [c["aporte"] for c in repetido["contribuciones"]],
        )

    def test_gemini_recibe_solo_atribuciones_calculadas_en_ambos_modos(self):
        evidencia = {"xai": {"contribuciones": [{"variable": "ipc_actual", "aporte": 0.123}]}}
        contenidos, _ = _cuerpo("2026-12-02", evidencia, False, None)
        self.assertIn("0.123", contenidos[0]["parts"][0]["text"])
        self.assertIn("SHAP calculadas", contenidos[0]["parts"][0]["text"])
        _, sistema = _cuerpo("2026-12-02", evidencia, False, Pregunta(pregunta="Explícame el riesgo"))
        self.assertIn("xai.contribuciones", sistema)
