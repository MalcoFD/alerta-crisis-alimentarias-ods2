"""Pruebas de la contraseña compartida de la API."""

import unittest

from fastapi.testclient import TestClient

from backend.app.acceso import FALLOS_POR_MINUTO
from backend.app.main import crear_app

CLAVE = "clave-de-prueba-123"


def portador(clave):
    return {"Authorization": "Bearer " + clave}


class AccesoTest(unittest.TestCase):
    def cliente(self, clave=CLAVE):
        return TestClient(crear_app(clave=clave))

    def test_sin_clave_configurada_el_acceso_es_libre(self):
        with self.cliente("") as api:
            self.assertEqual(api.get("/acceso").status_code, 200)

    def test_exige_la_clave_correcta(self):
        with self.cliente() as api:
            self.assertEqual(api.get("/acceso").status_code, 401)
            self.assertEqual(api.get("/pronosticos").status_code, 401)
            self.assertEqual(api.get("/acceso", headers=portador("otra")).status_code, 401)
            self.assertEqual(api.get("/acceso", headers=portador(CLAVE)).status_code, 200)

    def test_health_queda_libre(self):
        with self.cliente() as api:
            self.assertNotEqual(api.get("/health").status_code, 401)

    def test_bloquea_tras_varios_fallos_incluso_con_la_clave_correcta(self):
        with self.cliente() as api:
            for _ in range(FALLOS_POR_MINUTO):
                self.assertEqual(api.get("/acceso", headers=portador("mala")).status_code, 401)
            respuesta = api.get("/acceso", headers=portador(CLAVE))
            self.assertEqual(respuesta.status_code, 429)
            self.assertIn("Retry-After", respuesta.headers)

    def test_el_navegador_puede_enviar_la_cabecera(self):
        with self.cliente() as api:
            respuesta = api.options(
                "/acceso",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "authorization",
                },
            )
            self.assertEqual(respuesta.status_code, 200)


if __name__ == "__main__":
    unittest.main()
