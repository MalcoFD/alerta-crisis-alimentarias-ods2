"""Pruebas del chat de explicabilidad contra un servidor Gemini simulado (sin red ni clave real)."""

import json
import os
import tempfile
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.analisis import VARIABLES
from backend.app.main import crear_app
from entrenar_anual import entrenar

CLAVE = "clave-de-prueba"


def ok(texto="Explicación de prueba.", fuentes=True, fin="STOP"):
    candidata = {"content": {"parts": [{"text": texto}]}, "finishReason": fin}
    if fuentes:
        candidata["groundingMetadata"] = {
            "groundingChunks": [
                {"web": {"uri": "https://fews.net/informe", "title": "FEWS NET"}},
                {"web": {"uri": "http://inseguro.example/x", "title": "Sin https"}},
            ],
            "webSearchQueries": ["ipc haiti"],
        }
    return {"estado": 200, "cuerpo": {"candidates": [candidata]}}


def error(estado, mensaje="fallo"):
    return {"estado": estado, "cuerpo": {"error": {"message": mensaje, "status": "ERROR"}}}


class GeminiFalso:
    """Servidor HTTP local que responde según un guion y registra las peticiones recibidas."""

    def __init__(self):
        self.guion = []
        self.peticiones = []
        falso = self

        class Manejador(BaseHTTPRequestHandler):
            def do_POST(self):
                largo = int(self.headers.get("Content-Length", 0))
                falso.peticiones.append(
                    {
                        "ruta": self.path,
                        "clave": self.headers.get("x-goog-api-key"),
                        "cuerpo": json.loads(self.rfile.read(largo)),
                    }
                )
                paso = falso.guion.pop(0) if falso.guion else ok()
                time.sleep(paso.get("demora", 0))
                datos = json.dumps(paso["cuerpo"]).encode()
                try:
                    self.send_response(paso["estado"])
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(datos)))
                    self.end_headers()
                    self.wfile.write(datos)
                except OSError:
                    pass  # el cliente ya cerró la conexión por tiempo de espera

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.servidor.daemon_threads = True
        Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}/v1beta"

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


def rondas_sinteticas():
    return pd.DataFrame(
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


class Chat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporal = tempfile.TemporaryDirectory()
        cls.ruta = Path(cls.temporal.name)
        entrenar(rondas_sinteticas(), ["ipc_actual", *VARIABLES], cls.ruta)
        cls.falso = GeminiFalso()

    @classmethod
    def tearDownClass(cls):
        cls.falso.cerrar()
        cls.temporal.cleanup()

    def setUp(self):
        self.falso.guion.clear()
        self.falso.peticiones.clear()
        entorno = {
            "GEMINI_API_KEY": CLAVE,
            "GEMINI_API_BASE": self.falso.url,
            "GEMINI_PRESUPUESTO_S": "6",
            "GEMINI_TIMEOUT_BUSQUEDA_S": "2",
            "CHAT_LIMITE_CLIENTE": "50",
            "CHAT_LIMITE_GLOBAL": "500",
        }
        parche = mock.patch.dict(os.environ, entorno)
        parche.start()
        self.addCleanup(parche.stop)

    def abrir(self):
        cliente = TestClient(crear_app(self.ruta))
        cliente.__enter__()
        self.addCleanup(cliente.__exit__, None, None, None)
        distrito = cliente.get("/pronosticos").json()["horizontes"][0]["distritos"][0]["distrito_id"]
        return cliente, f"/distritos/{distrito}/explicaciones"

    def preguntar(self, cliente, url, pregunta="¿Qué significa?", buscar=False, turnos=(), **extra):
        return cliente.post(
            url, json={"pregunta": pregunta, "buscar": buscar, "turnos": list(turnos)}, **extra
        )

    # ------------------------------------------------------------------ sin clave
    def test_sin_clave_la_api_sigue_sana_y_el_chat_informa(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "  "}):
            cliente, url = self.abrir()
            salud = cliente.get("/health").json()
            self.assertEqual(salud["estado"], "ok")
            self.assertFalse(salud["chat"])
            respuesta = self.preguntar(cliente, url)
            self.assertEqual(respuesta.status_code, 503)
            self.assertIn("desactivado", respuesta.json()["detail"])
        self.assertEqual(self.falso.peticiones, [])

    def test_con_clave_el_chat_figura_disponible(self):
        cliente, _ = self.abrir()
        self.assertTrue(cliente.get("/health").json()["chat"])

    # ------------------------------------------------------------------ camino feliz
    def test_respuesta_con_busqueda_fuentes_https_y_peticion_correcta(self):
        self.falso.guion.append(ok("Resumen con fuentes."))
        cliente, url = self.abrir()
        turnos = [{"pregunta": "hola", "respuesta": "buenas"}]
        respuesta = self.preguntar(cliente, url, buscar=True, turnos=turnos)
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertEqual(datos["texto"], "Resumen con fuentes.")
        self.assertTrue(datos["busqueda"])
        self.assertIsNone(datos["aviso"])
        self.assertEqual([f["url"] for f in datos["fuentes"]], ["https://fews.net/informe"])
        self.assertNotIn(CLAVE, respuesta.text)
        enviada = self.falso.peticiones[0]
        self.assertEqual(enviada["clave"], CLAVE)
        self.assertIn(":generateContent", enviada["ruta"])
        self.assertEqual(enviada["cuerpo"]["tools"], [{"googleSearch": {}}])
        self.assertIn("systemInstruction", enviada["cuerpo"])
        self.assertEqual([c["role"] for c in enviada["cuerpo"]["contents"]], ["user", "model", "user"])

    def test_respuesta_truncada_se_marca(self):
        self.falso.guion.append(ok("Texto cortado", fuentes=False, fin="MAX_TOKENS"))
        cliente, url = self.abrir()
        self.assertTrue(self.preguntar(cliente, url).json()["truncada"])

    # ------------------------------------------------------------------ respaldo sin búsqueda
    def test_limite_de_gemini_responde_sin_busqueda_y_pausa_la_busqueda(self):
        self.falso.guion.extend([error(429), ok("Solo datos.", fuentes=False)])
        cliente, url = self.abrir()
        primera = self.preguntar(cliente, url, "Primera", buscar=True)
        self.assertEqual(primera.status_code, 200)
        self.assertFalse(primera.json()["busqueda"])
        self.assertIn("límite", primera.json()["aviso"])
        self.assertIn("tools", self.falso.peticiones[0]["cuerpo"])
        self.assertNotIn("tools", self.falso.peticiones[1]["cuerpo"])
        # Con la búsqueda en pausa no se vuelve a intentar: una sola petición más, sin herramienta.
        self.falso.guion.append(ok("Otra vez datos.", fuentes=False))
        segunda = self.preguntar(cliente, url, "Segunda", buscar=True)
        self.assertIn("pausa", segunda.json()["aviso"])
        self.assertEqual(len(self.falso.peticiones), 3)
        self.assertNotIn("tools", self.falso.peticiones[2]["cuerpo"])

    def test_busqueda_lenta_no_supera_el_presupuesto_y_responde_con_datos(self):
        self.falso.guion.extend([{**ok(), "demora": 4}, ok("Rápida.", fuentes=False)])
        cliente, url = self.abrir()
        inicio = time.monotonic()
        respuesta = self.preguntar(cliente, url, buscar=True)
        self.assertLess(time.monotonic() - inicio, 5)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["texto"], "Rápida.")
        self.assertIn("tardó", respuesta.json()["aviso"])

    def test_busqueda_sin_fuentes_cae_a_datos_del_proyecto(self):
        self.falso.guion.extend([ok("Sin citas.", fuentes=False), ok("Con datos.", fuentes=False)])
        cliente, url = self.abrir()
        respuesta = self.preguntar(cliente, url, buscar=True).json()
        self.assertEqual(respuesta["texto"], "Con datos.")
        self.assertFalse(respuesta["busqueda"])
        self.assertIn("fuentes", respuesta["aviso"])

    def test_respuesta_de_respaldo_no_se_guarda_en_cache(self):
        self.falso.guion.extend([error(429), ok("Datos 1", fuentes=False), ok("Datos 2", fuentes=False)])
        cliente, url = self.abrir()
        self.assertEqual(self.preguntar(cliente, url, "Igual", buscar=True).json()["texto"], "Datos 1")
        self.assertEqual(self.preguntar(cliente, url, "Igual", buscar=True).json()["texto"], "Datos 2")

    def test_error_transitorio_sin_busqueda_se_reintenta_una_vez(self):
        self.falso.guion.extend([error(503), ok("Recuperada.", fuentes=False)])
        cliente, url = self.abrir()
        respuesta = self.preguntar(cliente, url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["texto"], "Recuperada.")
        self.assertEqual(len(self.falso.peticiones), 2)

    def test_gemini_caido_devuelve_502_claro(self):
        self.falso.guion.extend([error(503), error(503)])
        cliente, url = self.abrir()
        respuesta = self.preguntar(cliente, url)
        self.assertEqual(respuesta.status_code, 502)
        self.assertIn("Gemini", respuesta.json()["detail"])

    # ------------------------------------------------------------------ errores sin recuperación
    def test_clave_rechazada_da_503_sin_reintentos(self):
        self.falso.guion.append(error(400, "API key not valid. Please pass a valid API key."))
        cliente, url = self.abrir()
        respuesta = self.preguntar(cliente, url, buscar=True)
        self.assertEqual(respuesta.status_code, 503)
        self.assertIn("clave", respuesta.json()["detail"])
        self.assertEqual(len(self.falso.peticiones), 1)

    def test_modelo_inexistente_da_503(self):
        self.falso.guion.append(error(404))
        cliente, url = self.abrir()
        self.assertEqual(self.preguntar(cliente, url).status_code, 503)

    def test_consulta_bloqueada_por_gemini_da_422(self):
        self.falso.guion.append({"estado": 200, "cuerpo": {"promptFeedback": {"blockReason": "SAFETY"}}})
        cliente, url = self.abrir()
        self.assertEqual(self.preguntar(cliente, url).status_code, 422)

    # ------------------------------------------------------------------ caché
    def test_primera_pregunta_se_reutiliza_pero_no_con_historial(self):
        cliente, url = self.abrir()
        self.preguntar(cliente, url, "¿Qué significa?")
        self.preguntar(cliente, url, "  ¿QUÉ   significa? ")
        self.assertEqual(len(self.falso.peticiones), 1)
        turnos = [{"pregunta": "a", "respuesta": "b"}]
        self.preguntar(cliente, url, "¿Qué significa?", turnos=turnos)
        self.assertEqual(len(self.falso.peticiones), 2)

    # ------------------------------------------------------------------ protección del cupo
    def test_limite_por_cliente_con_retry_after_y_cliente_independiente(self):
        with mock.patch.dict(os.environ, {"CHAT_LIMITE_CLIENTE": "2"}):
            cliente, url = self.abrir()
        for n in range(2):
            self.assertEqual(self.preguntar(cliente, url, f"Pregunta {n}").status_code, 200)
        bloqueada = self.preguntar(cliente, url, "Pregunta 3")
        self.assertEqual(bloqueada.status_code, 429)
        self.assertGreaterEqual(int(bloqueada.headers["retry-after"]), 1)
        # La IP la fija el último salto de X-Forwarded-For: otro visitante no queda bloqueado
        # y el valor que envía el cliente al principio de la cadena no sirve para evadir el límite.
        otro = self.preguntar(cliente, url, "Pregunta 4", headers={"x-forwarded-for": "1.1.1.1, 9.9.9.9"})
        self.assertEqual(otro.status_code, 200)
        falsificado = self.preguntar(
            cliente, url, "Pregunta 5", headers={"x-forwarded-for": "2.2.2.2, 9.9.9.9"}
        )
        self.assertEqual(falsificado.status_code, 200)
        self.assertEqual(
            self.preguntar(
                cliente, url, "Pregunta 6", headers={"x-forwarded-for": "3.3.3.3, 9.9.9.9"}
            ).status_code,
            429,
        )

    def test_limite_global(self):
        with mock.patch.dict(os.environ, {"CHAT_LIMITE_GLOBAL": "1"}):
            cliente, url = self.abrir()
        self.assertEqual(self.preguntar(cliente, url, "Una").status_code, 200)
        self.assertEqual(
            self.preguntar(cliente, url, "Dos", headers={"x-forwarded-for": "8.8.8.8"}).status_code, 429
        )

    def test_las_respuestas_en_cache_no_consumen_cupo(self):
        with mock.patch.dict(os.environ, {"CHAT_LIMITE_CLIENTE": "1"}):
            cliente, url = self.abrir()
        for _ in range(3):
            self.assertEqual(self.preguntar(cliente, url, "Repetida").status_code, 200)
        self.assertEqual(len(self.falso.peticiones), 1)

    def test_entradas_invalidas_se_rechazan_antes_de_llamar_a_gemini(self):
        cliente, url = self.abrir()
        self.assertEqual(self.preguntar(cliente, url, "x" * 501).status_code, 422)
        self.assertEqual(self.preguntar(cliente, url, "   ").status_code, 422)
        self.assertEqual(self.falso.peticiones, [])


if __name__ == "__main__":
    unittest.main()
