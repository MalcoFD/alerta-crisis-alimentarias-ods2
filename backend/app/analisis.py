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


class Escenario(BaseModel):
    cambios: dict[str, FiniteFloat] = Field(default_factory=dict, max_length=4)


class Turno(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500)
    respuesta: str = Field(min_length=1, max_length=12000)


class Pregunta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500, pattern=r"\S")
    turnos: list[Turno] = Field(default_factory=list, max_length=3)
    buscar: bool = False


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
