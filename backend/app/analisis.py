import json
import logging
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

import joblib
import pandas as pd
from fastapi import HTTPException
from pydantic import BaseModel, Field, FiniteFloat

from .gemini import ClienteGemini
from .xai import explicar_prediccion

logger = logging.getLogger(__name__)
VIGENCIA_CON_BUSQUEDA_S = 6 * 3600
VIGENCIA_SIN_BUSQUEDA_S = 3600
MAX_RESPUESTAS_EN_CACHE = 256
VARIABLES = {
    "lluvia_anom_acum_6m": "Anomalía acumulada de lluvia (6 meses, escala original)",
    "ndvi_anom_3m": "Anomalía media de vegetación NDVI (3 meses, escala original)",
    "muertes_log_12m": "Muertes registradas por conflicto (12 meses, log(1 + total))",
    "precio_var_12m": "Variación del precio de alimentos (12 meses, diferencia de logaritmos)",
}


# Entradas que pide el formulario de un país o distrito nuevo. Son las que más pesan en SHAP
# (estado IPC y ubicación) y las cuatro señales del simulador. El resto de los atributos toma
# la mediana de la última ronda y se informa como completado.
CAMPOS_LIBRES = {
    "ipc_actual": "Fase IPC actual (1 a 5)",
    "ipc_anterior": "Fase IPC de la evaluación anterior (1 a 5)",
    "ipc_max_ult4": "Fase IPC máxima en las últimas 4 evaluaciones",
    "rondas_crisis_ult4": "Evaluaciones en crisis (IPC 3 o más) de las últimas 4",
    **VARIABLES,
    "densidad_pob_log": "Densidad de población (log(1 + hab/km²))",
    "lat": "Latitud del distrito",
    "lon": "Longitud del distrito",
}
ENTEROS_IPC = ("ipc_actual", "ipc_anterior", "ipc_max_ult4", "rondas_crisis_ult4")


class Escenario(BaseModel):
    cambios: dict[str, FiniteFloat] = Field(default_factory=dict, max_length=4)


class Turno(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500)
    respuesta: str = Field(min_length=1, max_length=12000)


class Pregunta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500, pattern=r"\S")
    turnos: list[Turno] = Field(default_factory=list, max_length=3)
    buscar: bool = False


class EntradaLibre(BaseModel):
    pais: str = Field(min_length=2, max_length=60, pattern=r"\S")
    distrito: str = Field(min_length=1, max_length=80, pattern=r"\S")
    distrito_id: str | None = Field(default=None, max_length=40)
    valores: dict[str, FiniteFloat] = Field(default_factory=dict, max_length=len(CAMPOS_LIBRES))
    pregunta: Pregunta | None = None


class Analisis:
    def __init__(self, ruta, origen):
        bundle = joblib.load(ruta / "modelos_anuales.joblib")
        if bundle["origen"] != origen.isoformat():
            raise ValueError("Los artefactos corresponden a rondas distintas.")
        self.modelos = bundle["modelos"]
        self.variables = bundle["variables"]
        self.referencias_xai = bundle.get("referencias_xai", {})
        self.cache_xai = {}
        entradas = pd.read_parquet(ruta / "entradas_anuales.parquet")
        self.entradas = entradas.assign(admin_code=entradas.admin_code.astype(str)).set_index("admin_code")
        prueba = pd.read_parquet(ruta / "prueba_anual.parquet")
        self.prueba = prueba.assign(admin_code=prueba.admin_code.astype(str))
        self.cache = {}
        self.consulta = Lock()
        self.gemini = ClienteGemini()
        ruta_paises = ruta / "validacion_paises.json"
        self.campos_libres = {k: v for k, v in CAMPOS_LIBRES.items() if k in self.variables}
        self.validacion_paises = (
            json.loads(ruta_paises.read_text(encoding="utf-8")) if ruta_paises.is_file() else None
        )

    def plantilla_libre(self):
        campos = []
        for variable, etiqueta in self.campos_libres.items():
            muestra = self.entradas[variable].dropna()
            campos.append(
                {
                    "variable": variable,
                    "etiqueta": etiqueta,
                    "mediana": float(muestra.median()),
                    "min": float(muestra.min()),
                    "max": float(muestra.max()),
                    "entero": variable in ENTEROS_IPC,
                }
            )
        return {
            "campos": campos,
            "paises_conocidos": sorted(self.entradas.country.unique()),
            "validacion_paises": self.validacion_paises,
        }

    def fila_libre(self, entrada):
        """Fila de entrada del formulario. Un distrito del dataset parte de sus valores de 2020 y
        se valida con el rango de su país; uno nuevo parte de la mediana de los 1 012 distritos."""
        desconocidas = set(entrada.valores) - set(self.campos_libres)
        if desconocidas:
            raise HTTPException(422, "El formulario solo admite los campos listados.")
        numericas = [v for v in self.variables if v != "country"]
        if entrada.distrito_id is not None:
            if entrada.distrito_id not in self.entradas.index:
                raise HTTPException(404, "Distrito no encontrado.")
            fila = self.entradas.loc[entrada.distrito_id, self.variables].copy()
            rango = self.entradas[self.entradas.country.eq(fila.country)]
            alcance = "en el país"
            completados = []
        else:
            faltan = [
                v
                for v in ("ipc_actual", "ipc_anterior")
                if v in self.campos_libres and v not in entrada.valores
            ]
            if faltan:
                raise HTTPException(
                    422, "Indica la fase IPC actual y la anterior: son las entradas que más pesan."
                )
            fila = self.entradas[numericas].median().astype(object)
            fila["country"] = entrada.pais.strip()
            rango = self.entradas
            alcance = "en los 1 012 distritos"
            derivados = ("ipc_cambio", "ipc_max_ult4", "rondas_crisis_ult4")
            completados = [v for v in numericas if v not in entrada.valores and v not in derivados]
        for variable, valor in entrada.valores.items():
            muestra = rango[variable].dropna()
            if muestra.empty or not muestra.min() <= valor <= muestra.max():
                raise HTTPException(
                    422, f"{CAMPOS_LIBRES[variable]} está fuera del rango observado {alcance}."
                )
            if variable in ENTEROS_IPC and valor != int(valor):
                raise HTTPException(422, f"{CAMPOS_LIBRES[variable]} debe ser un número entero.")
            fila[variable] = valor
        if {"ipc_actual", "ipc_anterior", "ipc_max_ult4", "rondas_crisis_ult4", "ipc_cambio"} <= set(
            fila.index
        ):
            if entrada.distrito_id is None:
                if "ipc_max_ult4" not in entrada.valores:
                    fila["ipc_max_ult4"] = max(fila.ipc_actual, fila.ipc_anterior)
                if "rondas_crisis_ult4" not in entrada.valores:
                    fila["rondas_crisis_ult4"] = float(fila.ipc_actual >= 3) + float(fila.ipc_anterior >= 3)
            if {"ipc_actual", "ipc_anterior"} & set(entrada.valores):
                fila["ipc_cambio"] = fila.ipc_actual - fila.ipc_anterior
            if fila.ipc_max_ult4 < max(fila.ipc_actual, fila.ipc_anterior):
                raise HTTPException(
                    422, "La fase máxima reciente no puede ser menor que la actual o la anterior."
                )
        return fila, completados

    def estimar_libre(self, entrada, horizonte):
        fila, completados = self.fila_libre(entrada)
        conocido = fila.country in set(self.entradas.country)
        base = None
        if entrada.distrito_id is not None:
            base = self.estimar(self.entradas.loc[entrada.distrito_id], horizonte)
        referencia = self.referencias_xai.get(horizonte)
        xai = (
            None
            if referencia is None
            else explicar_prediccion(self.modelos[horizonte], fila, referencia, self.variables)
        )
        return {
            "pais": fila.country,
            "distrito": entrada.distrito.strip(),
            "pais_conocido": conocido,
            "distrito_id": entrada.distrito_id,
            "base": base,
            "probabilidad": self.estimar(fila, horizonte),
            "completados": completados,
            "xai": xai,
            "validacion_paises": None
            if self.validacion_paises is None
            else self.validacion_paises.get(str(horizonte)),
        }

    def contexto(self, distrito, horizonte, base):
        fila = self.entradas.loc[distrito]
        pais = self.entradas[self.entradas.country.eq(fila.country)]
        senales = []
        for variable, etiqueta in VARIABLES.items():
            muestra = pais[variable].dropna()
            valor = fila[variable]
            if muestra.empty:
                continue
            mediana = float(muestra.median())
            modificado = fila.copy()
            modificado[variable] = mediana
            comparado = self.estimar(modificado, horizonte)
            senales.append(
                {
                    "variable": variable,
                    "etiqueta": etiqueta,
                    "valor": None if pd.isna(valor) else float(valor),
                    "mediana_pais": mediana,
                    "min": float(muestra.min()),
                    "max": float(muestra.max()),
                    "delta_vs_mediana": base - comparado if pd.notna(valor) else None,
                }
            )
        prueba = self.prueba[
            self.prueba.admin_code.eq(distrito) & self.prueba.anios.eq(horizonte)
        ].sort_values("objetivo", ascending=False)
        historico = json.loads(
            prueba.drop(columns=["admin_code", "anios"]).to_json(orient="records", date_format="iso")
        )
        clave_xai = (distrito, horizonte)
        with self.consulta:
            xai = self.cache_xai.get(clave_xai)
        if xai is None:
            referencia = self.referencias_xai.get(horizonte)
            if referencia is not None:
                xai = explicar_prediccion(self.modelos[horizonte], fila, referencia, self.variables)
                with self.consulta:
                    if len(self.cache_xai) >= MAX_RESPUESTAS_EN_CACHE:
                        self.cache_xai.pop(next(iter(self.cache_xai)))
                    self.cache_xai[clave_xai] = xai
        return {"senales": senales, "historico": historico, "xai": xai}

    def estimar(self, fila, horizonte):
        tabla = fila[self.variables].to_frame().T.infer_objects()
        return float(self.modelos[horizonte].predict_proba(tabla)[0, 1])

    def simular(self, distrito, horizonte, valores, senales):
        limites = {s["variable"]: (s["min"], s["max"]) for s in senales}
        for variable, valor in valores.items():
            if variable not in limites:
                raise HTTPException(422, "Selecciona una señal editable de la ficha.")
            minimo, maximo = limites[variable]
            if not minimo <= valor <= maximo:
                raise HTTPException(
                    422, f"El cambio en {VARIABLES[variable]} está fuera del rango observado."
                )
        fila = self.entradas.loc[distrito].copy()
        for variable, valor in valores.items():
            fila[variable] = valor
        return self.estimar(fila, horizonte)

    def explicar(self, distrito, horizonte, evidencia, pregunta=None, cliente="anonimo"):
        hoy = datetime.now(UTC).date().isoformat()
        buscar = True if pregunta is None else pregunta.buscar
        # Solo se reutilizan las preguntas sin historial: dependen únicamente de los datos del distrito.
        guardable = pregunta is None or not pregunta.turnos
        texto = " ".join(pregunta.pregunta.casefold().split()) if pregunta else ""
        clave = (distrito, horizonte, hoy, buscar, texto)
        if guardable:
            with self.consulta:
                entrada = self.cache.get(clave)
                if entrada:
                    resultado, momento = entrada
                    vigencia = VIGENCIA_CON_BUSQUEDA_S if resultado["busqueda"] else VIGENCIA_SIN_BUSQUEDA_S
                    if monotonic() - momento < vigencia:
                        return dict(resultado)
                    del self.cache[clave]
        resultado = self.gemini.consultar(hoy, evidencia, buscar=buscar, pregunta=pregunta, cliente=cliente)
        # Una respuesta de respaldo no se guarda: así la búsqueda se reintenta cuando vuelva a estar disponible.
        if guardable and not resultado["aviso"]:
            with self.consulta:
                if len(self.cache) >= MAX_RESPUESTAS_EN_CACHE:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[clave] = (resultado, monotonic())
        return resultado
