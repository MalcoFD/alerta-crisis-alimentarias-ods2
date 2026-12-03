import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from sklearn.metrics import f1_score

from backend.app.analisis import VARIABLES
from backend.app.main import crear_app
from entrenar_anual import contar_confusion, entrenar, particionar, seleccionar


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
        self.assertLess(entreno.objetivo.max(), prueba.date.max())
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

    def test_entrenamiento_pronostico_ficha_y_simulacion(self):
        numericas = ["ipc_actual", *VARIABLES]
        rondas = pd.DataFrame(
            [
                {
                    "date": pd.Timestamp(anio, 2, 1),
                    "admin_code": distrito,
                    "admin_name": f"Distrito {distrito}",
                    "country": "Haiti",
                    "lat": 19.0,
                    "lon": -72.0,
                    "ipc_actual": 2 + (distrito + anio) % 2,
                    **{variable: float(distrito % 17) for variable in VARIABLES},
                }
                for anio in range(2009, 2021)
                for distrito in range(120)
            ]
        )
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            entrenar(rondas, numericas, ruta)
            with TestClient(crear_app(ruta)) as cliente:
                self.assertTrue(cliente.get("/health").json()["analisis"])
                pronosticos = cliente.get("/pronosticos")
                self.assertEqual(pronosticos.status_code, 200)
                horizontes = pronosticos.json()["horizontes"]
                self.assertEqual([h["anios"] for h in horizontes], [1, 2, 3])
                for h in horizontes:
                    e = h["evaluacion"]
                    self.assertLess(e["ultima_etiqueta_entrenamiento"], e["primera_fecha_origen"])
                    self.assertEqual([r["objetivo"] for r in e["rondas"]], ["2019-02-01", "2020-02-01"])
                    for ronda in e["rondas"]:
                        self.assertLess(ronda["ultima_etiqueta_entrenamiento"], ronda["origen"])
                    self.assertEqual(e["matriz"], e["rondas"][-1]["matriz"])
                    self.assertEqual(e["filas"], e["rondas"][-1]["filas"])
                    comparacion = e["comparacion_modelos"]
                    self.assertEqual(len(comparacion), 6)
                    self.assertEqual(sum(c["tipo"] == "caja_negra" for c in comparacion), 5)
                    elegidos = [c for c in comparacion if c["seleccionado"]]
                    self.assertEqual(len(elegidos), 1)
                    self.assertEqual(elegidos[0]["modelo"], e["seleccion"]["modelo"])
                    self.assertAlmostEqual(elegidos[0]["f1"], e["f1"])
                    for candidato in comparacion:
                        if candidato["estado"] == "evaluado":
                            self.assertEqual(sum(candidato["matriz"].values()), e["filas"])
                            self.assertGreaterEqual(candidato["brier"], 0)
                            self.assertLessEqual(candidato["brier"], 1)
                            if candidato["calibracion"]:
                                corte = candidato["calibracion"]
                                self.assertLess(corte["ultima_etiqueta_ajuste"], corte["origen_calibracion"])
                                self.assertLess(
                                    corte["ultima_etiqueta_calibracion"], e["primera_fecha_origen"]
                                )
                validacion = horizontes[0]["evaluacion"]["seleccion"]["validacion"]
                self.assertEqual(len(validacion["origenes"]), 3)
                busqueda = horizontes[0]["evaluacion"]["seleccion"]["busqueda"]
                if busqueda is not None:
                    # GridSearchCV usa solo las ventanas de validación, anteriores a la prueba.
                    self.assertEqual(busqueda["ventanas"], validacion["origenes"])
                    self.assertEqual(busqueda["combinaciones"], len(busqueda["configuraciones"]))
                    self.assertEqual(sum(c["predeterminada"] for c in busqueda["configuraciones"]), 1)
                    self.assertGreaterEqual(busqueda["ap_mejor"], busqueda["ap_predeterminado"])
                self.assertLess(
                    validacion["origenes"][-1], horizontes[0]["evaluacion"]["primera_fecha_origen"]
                )
                distrito = horizontes[0]["distritos"][0]
                # Formulario de entrada libre: distrito del dataset, país nuevo y validación de rangos.
                plantilla = cliente.get("/entrada-libre").json()
                self.assertEqual(plantilla["paises_conocidos"], ["Haiti"])
                campo = plantilla["campos"][0]
                propio = cliente.post(
                    "/entrada-libre?horizonte=1",
                    json={"pais": "Haiti", "distrito": "D", "distrito_id": distrito["distrito_id"]},
                ).json()
                self.assertAlmostEqual(propio["probabilidad"], distrito["probabilidad"])
                self.assertAlmostEqual(propio["base"], distrito["probabilidad"])
                self.assertEqual(propio["completados"], [])
                nuevo = cliente.post(
                    "/entrada-libre?horizonte=2",
                    json={
                        "pais": "Perú",
                        "distrito": "Huancavelica",
                        "valores": {"ipc_actual": 3, "ipc_anterior": 3},
                    },
                ).json()
                self.assertFalse(nuevo["pais_conocido"])
                self.assertIsNone(nuevo["base"])
                self.assertTrue(0 <= nuevo["probabilidad"] <= 1)
                self.assertEqual(nuevo["alerta"], nuevo["probabilidad"] >= nuevo["umbral"])
                self.assertAlmostEqual(
                    nuevo["xai"]["valor_base"] + sum(c["aporte"] for c in nuevo["xai"]["contribuciones"]),
                    nuevo["probabilidad"],
                    places=6,
                )
                fuera = cliente.post(
                    "/entrada-libre",
                    json={"pais": "Perú", "distrito": "X", "valores": {campo["variable"]: campo["max"] + 1}},
                )
                self.assertEqual(fuera.status_code, 422)
                ajena = cliente.post(
                    "/entrada-libre", json={"pais": "Perú", "distrito": "X", "valores": {"lat": 1}}
                )
                self.assertEqual(ajena.status_code, 422)
                ficha = f"/distritos/{distrito['distrito_id']}"
                self.assertEqual(cliente.get(ficha).status_code, 200)
                analisis = cliente.get(f"{ficha}/analisis")
                self.assertEqual(analisis.status_code, 200)
                evidencia = analisis.json()
                self.assertEqual(len(evidencia["historico"]), 2)
                self.assertIsNotNone(evidencia["xai"])
                xai = evidencia["xai"]
                self.assertEqual(len(xai["contribuciones"]), len(numericas) + 1)
                self.assertAlmostEqual(xai["probabilidad"], distrito["probabilidad"])
                self.assertAlmostEqual(
                    xai["valor_base"] + sum(c["aporte"] for c in xai["contribuciones"]), xai["probabilidad"]
                )
                senal = evidencia["senales"][0]
                escenario = cliente.post(
                    f"{ficha}/escenarios", json={"cambios": {senal["variable"]: senal["mediana_pais"]}}
                )
                self.assertEqual(escenario.status_code, 200)
                resultado = escenario.json()
                self.assertAlmostEqual(resultado["base"], distrito["probabilidad"])
                self.assertEqual(resultado["alerta"], resultado["probabilidad"] >= horizontes[0]["umbral"])
                invalido = cliente.post(
                    f"{ficha}/escenarios", json={"cambios": {senal["variable"]: senal["max"] + 1}}
                )
                self.assertEqual(invalido.status_code, 422)


if __name__ == "__main__":
    unittest.main()
