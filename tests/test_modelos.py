import unittest

import numpy as np
import pandas as pd
from sklearn.svm import SVC

from backend.app.modelos import CAJA_NEGRA, REFERENCIA_BLANCA, HistorialInsuficiente, ajustar, candidatos


class Modelos(unittest.TestCase):
    def test_cinco_cajas_negras_y_una_referencia_distintas(self):
        opciones = dict(candidatos(["senal"]))
        self.assertEqual(set(opciones), {*CAJA_NEGRA, REFERENCIA_BLANCA})
        self.assertEqual(len({type(p.named_steps["clasificador"]) for p in opciones.values()}), 6)
        for nombre in ("SVM RBF", "Red neuronal MLP", REFERENCIA_BLANCA):
            self.assertIn("escala", opciones[nombre].named_steps["prep"].transformers[0][1].named_steps)

    def test_svm_calibra_con_etiquetas_posteriores_al_ajuste_y_anteriores_a_prueba(self):
        datos = pd.DataFrame(
            [
                {
                    "date": pd.Timestamp(anio, 2, 1),
                    "objetivo": pd.Timestamp(anio + 1, 2, 1),
                    "country": "Haiti",
                    "senal": float(i),
                    "crisis": i % 2 == 0,
                }
                for anio in range(2010, 2018)
                for i in range(24)
            ]
        )
        modelo = ajustar(dict(candidatos(["senal"]))["SVM RBF"], datos, ["senal", "country"])
        corte = modelo.corte_temporal_
        self.assertLess(corte["ultima_etiqueta_ajuste"], corte["origen_calibracion"])
        self.assertLess(corte["ultima_etiqueta_calibracion"], "2019-02-01")
        base = modelo.estimator.estimator
        self.assertIsInstance(base.named_steps["clasificador"], SVC)
        p = modelo.predict_proba(datos[["senal", "country"]])
        self.assertTrue(np.isfinite(p).all())
        np.testing.assert_allclose(p.sum(axis=1), 1)

    def test_svm_rechaza_calibracion_sin_historia_suficiente(self):
        datos = pd.DataFrame(
            {
                "date": [pd.Timestamp("2010-02-01")] * 24,
                "objetivo": [pd.Timestamp("2011-02-01")] * 24,
                "country": ["Haiti"] * 24,
                "senal": range(24),
                "crisis": [True, False] * 12,
            }
        )
        with self.assertRaises(HistorialInsuficiente):
            ajustar(dict(candidatos(["senal"]))["SVM RBF"], datos, ["senal", "country"])
