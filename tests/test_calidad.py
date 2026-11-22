import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from sklearn.metrics import f1_score

from backend.app.main import crear_app
from entrenar_anual import contar_confusion, particionar, seleccionar


class Calidad(unittest.TestCase):
    def test_particion_temporal_y_etiqueta(self):
        filas = pd.DataFrame(
            [
                {"date": pd.Timestamp(anio, 2, 1), "admin_code": i, "ipc_actual": 2 + (anio + i) % 2}
                for anio in range(2010, 2021)
                for i in range(4)
            ]
        )
        pares, entreno, prueba = particionar(filas, 3)
        self.assertTrue((pares.objetivo == pares.date + pd.DateOffset(years=3)).all())
        self.assertLess(entreno.objetivo.max(), prueba.date.min())
        self.assertTrue((pares.crisis == pares.ipc_objetivo.ge(3)).all())
        _, umbral, ficha = seleccionar(entreno, [], [])
        self.assertEqual(umbral, 0.5)
        self.assertIsNone(ficha["validacion"])

    def test_matriz_y_f1(self):
        y = [False, False, True, True, True]
        p = [False, True, False, True, True]
        self.assertEqual(contar_confusion(y, p), {"tn": 1, "fp": 1, "fn": 1, "tp": 2})
        self.assertAlmostEqual(f1_score(y, p), 2 / 3)

    def test_servicio_respeta_umbral_y_preserva_evidencia(self):
        evaluacion = {
            "filas": 5,
            "entrenamiento_filas": 20,
            "primera_fecha_objetivo": "2019-02-01",
            "ultima_fecha_objetivo": "2020-02-01",
            "f1": 0.5,
            "precision": 0.5,
            "recall": 0.5,
            "recall_entradas": 0.5,
            "average_precision": 0.6,
            "f1_persistencia": 0.3,
            "matriz": {"tn": 1, "fp": 1, "fn": 1, "tp": 2},
        }
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            (ruta / "pronosticos_anuales.json").write_text(
                json.dumps(
                    {
                        "origen": "2020-02-01",
                        "umbral": 0.5,
                        "horizontes": [
                            {
                                "anios": 1,
                                "objetivo": "2021-02-01",
                                "umbral": 0.25,
                                "evaluacion": evaluacion,
                                "distritos": [],
                            }
                        ],
                    }
                )
            )
            with TestClient(crear_app(ruta)) as cliente:
                self.assertEqual(cliente.get("/health").status_code, 200)
                h = cliente.get("/modelo").json()["horizontes"][0]
                self.assertEqual(h["umbral"], 0.25)
                self.assertEqual(h["evaluacion"]["matriz"], evaluacion["matriz"])
                self.assertEqual(cliente.get("/rondas/2020-02/riesgo?horizonte=4").status_code, 422)
        with TestClient(crear_app(ruta)) as cliente:
            self.assertEqual(cliente.get("/health").status_code, 503)


if __name__ == "__main__":
    unittest.main()
