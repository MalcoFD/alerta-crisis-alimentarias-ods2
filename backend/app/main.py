import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from .acceso import crear_guardia
from .analisis import Analisis, EntradaLibre, Escenario, Pregunta
from .config import ARTEFACTOS, CLAVE_ACCESO, ORIGENES
from .gemini import configurado as chat_configurado
from .pronosticos import Pronosticos

logger = logging.getLogger(__name__)


def ip_cliente(request: Request) -> str:
    """IP del visitante. Detrás de API Gateway se usa la última entrada de X-Forwarded-For: la añade
    API Gateway y el cliente no puede falsearla; sin esa cabecera se usa la IP de la conexión."""
    reenviadas = request.headers.get("x-forwarded-for", "")
    ultima = reenviadas.split(",")[-1].strip()
    return ultima or (request.client.host if request.client else "anonimo")


def crear_app(ruta=ARTEFACTOS, clave=CLAVE_ACCESO):
    @asynccontextmanager
    async def lifespan(app):
        try:
            app.state.pronosticos = Pronosticos.cargar(ruta)
        except (OSError, ValidationError):
            logger.exception("No se pudo cargar el artefacto anual")
            app.state.pronosticos = None
        app.state.analisis = None
        if app.state.pronosticos is not None:
            try:
                app.state.analisis = Analisis(ruta, app.state.pronosticos.origen)
            except (OSError, ValueError, KeyError):
                logger.exception("No se pudo cargar el analisis distrital")
        yield

    app = FastAPI(
        title="Pronóstico alimentario anual",
        lifespan=lifespan,
        dependencies=[Depends(crear_guardia(clave, ip_cliente))],
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ORIGENES,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )

    def cargar(request: Request) -> Pronosticos:
        pronosticos = request.app.state.pronosticos
        if pronosticos is None:
            raise HTTPException(
                503, "Los pronósticos no están disponibles. Genera los artefactos y reinicia la API."
            )
        return pronosticos

    @app.get("/health")
    def health(request: Request):
        return {
            "estado": "ok",
            "origen": cargar(request).origen,
            "analisis": request.app.state.analisis is not None,
            "chat": chat_configurado(),
        }

    @app.get("/acceso")
    def acceso():
        return {"estado": "ok"}

    @app.get("/pronosticos", response_model=Pronosticos)
    def pronosticos(request: Request):
        return cargar(request)

    @app.get("/", include_in_schema=False)
    def entrada(request: Request):
        return RedirectResponse(request.url_for("swagger_ui_html").path)

    @app.get("/distritos")
    def distritos(request: Request, buscar: str = ""):
        filas = cargar(request).horizontes[0].distritos
        return [
            d
            for d in filas
            if buscar.casefold() in f"{d.distrito_id} {d.admin_name or ''} {d.country}".casefold()
        ]

    @app.get("/distritos/{distrito_id}")
    def distrito(request: Request, distrito_id: str):
        datos = cargar(request)
        estimaciones = [
            {"anios": h.anios, "objetivo": h.objetivo, "distrito": d}
            for h in datos.horizontes
            for d in h.distritos
            if d.distrito_id == distrito_id
        ]
        if not estimaciones:
            raise HTTPException(404, "Distrito no encontrado.")
        return {"origen": datos.origen, "pronosticos": estimaciones}

    @app.get("/modelo")
    def modelo(request: Request):
        datos = cargar(request)
        return {
            "origen": datos.origen,
            "umbral": datos.umbral,
            "horizontes": [
                {
                    "anios": h.anios,
                    "objetivo": h.objetivo,
                    "umbral": h.umbral_efectivo(datos.umbral),
                    "evaluacion": h.evaluacion,
                }
                for h in datos.horizontes
            ],
        }

    @app.get("/rondas")
    def rondas(request: Request):
        return [cargar(request).origen.strftime("%Y-%m")]

    @app.get("/rondas/{fecha}/riesgo")
    def riesgo(request: Request, fecha: str, horizonte: int = 1, pais: str | None = None):
        datos = cargar(request)
        if fecha not in (datos.origen.isoformat(), datos.origen.strftime("%Y-%m")):
            raise HTTPException(404, "Ronda de origen no disponible.")
        estimacion = next((h for h in datos.horizontes if h.anios == horizonte), None)
        if estimacion is None:
            raise HTTPException(422, "Selecciona un horizonte de 1, 2 o 3 años.")
        return [d for d in estimacion.distritos if pais is None or d.country.casefold() == pais.casefold()]

    def cargar_analisis(request: Request, distrito_id: str, horizonte: int):
        datos = cargar(request)
        h = next((item for item in datos.horizontes if item.anios == horizonte), None)
        if h is None:
            raise HTTPException(422, "Selecciona un horizonte de 1, 2 o 3 años.")
        d = next((item for item in h.distritos if item.distrito_id == distrito_id), None)
        if d is None:
            raise HTTPException(404, "Distrito no encontrado.")
        servicio = request.app.state.analisis
        if servicio is None:
            raise HTTPException(
                503, "Regenera los artefactos anuales para consultar las señales y el histórico."
            )
        return datos, h, d, servicio

    @app.get("/distritos/{distrito_id}/analisis")
    def analisis(request: Request, distrito_id: str, horizonte: int = 1):
        _, _, d, servicio = cargar_analisis(request, distrito_id, horizonte)
        return servicio.contexto(distrito_id, horizonte, d.probabilidad)

    @app.post("/distritos/{distrito_id}/escenarios")
    def escenario(request: Request, distrito_id: str, entrada: Escenario, horizonte: int = 1):
        datos, h, d, servicio = cargar_analisis(request, distrito_id, horizonte)
        contexto = servicio.contexto(distrito_id, horizonte, d.probabilidad)
        probabilidad = servicio.simular(distrito_id, horizonte, entrada.cambios, contexto["senales"])
        return {
            "base": d.probabilidad,
            "probabilidad": probabilidad,
            "alerta": probabilidad >= h.umbral_efectivo(datos.umbral),
        }

    @app.post("/distritos/{distrito_id}/explicaciones")
    def explicacion(request: Request, distrito_id: str, horizonte: int = 1, entrada: Pregunta | None = None):
        datos, h, d, servicio = cargar_analisis(request, distrito_id, horizonte)
        contexto = servicio.contexto(distrito_id, horizonte, d.probabilidad)
        return servicio.explicar(
            distrito_id,
            horizonte,
            {
                "distrito": d.admin_name,
                "pais": d.country,
                "origen": datos.origen.isoformat(),
                "objetivo": h.objetivo.isoformat(),
                "probabilidad": d.probabilidad,
                "umbral": h.umbral_efectivo(datos.umbral),
                "ipc_origen": d.ipc_actual,
                "evaluacion": h.evaluacion.model_dump(
                    mode="json", exclude={"curva_pr", "rondas", "comparacion_modelos"}
                ),
                **contexto,
            },
            pregunta=entrada,
            cliente=ip_cliente(request),
        )

    def servicio_libre(request: Request, horizonte: int):
        datos = cargar(request)
        h = next((item for item in datos.horizontes if item.anios == horizonte), None)
        if h is None:
            raise HTTPException(422, "Selecciona un horizonte de 1, 2 o 3 años.")
        servicio = request.app.state.analisis
        if servicio is None:
            raise HTTPException(503, "Regenera los artefactos anuales para usar el formulario.")
        return datos, h, servicio

    @app.get("/entrada-libre")
    def plantilla_libre(request: Request):
        _, _, servicio = servicio_libre(request, 1)
        return servicio.plantilla_libre()

    @app.post("/entrada-libre")
    def entrada_libre(request: Request, entrada: EntradaLibre, horizonte: int = 1):
        datos, h, servicio = servicio_libre(request, horizonte)
        resultado = servicio.estimar_libre(entrada, horizonte)
        umbral = h.umbral_efectivo(datos.umbral)
        return {**resultado, "umbral": umbral, "alerta": resultado["probabilidad"] >= umbral}

    @app.post("/entrada-libre/explicaciones")
    def explicacion_libre(request: Request, entrada: EntradaLibre, horizonte: int = 1):
        datos, h, servicio = servicio_libre(request, horizonte)
        resultado = servicio.estimar_libre(entrada, horizonte)
        umbral = h.umbral_efectivo(datos.umbral)
        clave = "libre|" + "|".join(
            [
                resultado["distrito_id"] or "",
                resultado["pais"],
                resultado["distrito"],
                *(f"{k}={v}" for k, v in sorted(entrada.valores.items())),
            ]
        )
        if resultado["distrito_id"]:
            aviso = (
                "Escenario sobre un distrito del dataset: parte de sus entradas de febrero de 2020 y "
                "cambia solo los valores ingresados."
            )
        else:
            aviso = (
                "Entrada manual de un usuario, no un distrito del dataset. Los atributos no ingresados "
                "toman la mediana de la última ronda. Si el país no está en el dataset, el modelo "
                "ignora el país y su desempeño esperado es el de la validación con países no vistos."
            )
        return servicio.explicar(
            clave,
            horizonte,
            {
                "aviso": aviso,
                "probabilidad_de_origen": resultado["base"],
                "distrito": resultado["distrito"],
                "pais": resultado["pais"],
                "pais_en_entrenamiento": resultado["pais_conocido"],
                "origen": datos.origen.isoformat(),
                "objetivo": h.objetivo.isoformat(),
                "probabilidad": resultado["probabilidad"],
                "umbral": umbral,
                "valores_ingresados": entrada.valores,
                "atributos_completados_con_mediana": resultado["completados"],
                "validacion_con_paises_no_vistos": resultado["validacion_paises"],
                "xai": resultado["xai"],
            },
            pregunta=entrada.pregunta,
            cliente=ip_cliente(request),
        )

    return app


app = crear_app()
