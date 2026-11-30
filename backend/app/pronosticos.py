from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field

Probabilidad = Annotated[float, Field(ge=0, le=1)]


class Matriz(BaseModel):
    tn: int
    fp: int
    fn: int
    tp: int


class PuntoPR(BaseModel):
    precision: Probabilidad
    recall: Probabilidad


class Validacion(BaseModel):
    origen: date
    origenes: list[date] = Field(default_factory=list)
    filas: int
    ajuste_filas: int
    positivos: int
    average_precision: dict[str, Probabilidad]
    especificidad: Probabilidad | None = None


class Seleccion(BaseModel):
    modelo: str
    motivo: str
    validacion: Validacion | None


class EvaluacionRonda(BaseModel):
    origen: date
    objetivo: date
    ultima_etiqueta_entrenamiento: date
    umbral: Probabilidad
    filas: int
    matriz: Matriz
    matriz_persistencia: Matriz
    f1: Probabilidad
    f1_persistencia: Probabilidad
    crisis_nuevas: int
    crisis_nuevas_detectadas: int


class Evaluacion(BaseModel):
    positivos: int | None = None
    primera_fecha_origen: date | None = None
    ultima_etiqueta_entrenamiento: date | None = None
    matriz: Matriz | None = None
    matriz_persistencia: Matriz | None = None
    recall_persistencia: Probabilidad | None = None
    curva_pr: list[PuntoPR] = Field(default_factory=list)
    rondas: list[EvaluacionRonda] = Field(default_factory=list)
    seleccion: Seleccion | None = None
    filas: int
    entrenamiento_filas: int
    primera_fecha_objetivo: date
    ultima_fecha_objetivo: date
    f1: Probabilidad
    precision: Probabilidad
    recall: Probabilidad
    recall_entradas: Probabilidad
    average_precision: Probabilidad
    f1_persistencia: Probabilidad


class Distrito(BaseModel):
    distrito_id: str
    admin_name: str | None
    country: str
    lat: Annotated[float, Field(ge=-90, le=90)] | None
    lon: Annotated[float, Field(ge=-180, le=180)] | None
    ipc_actual: float
    probabilidad: Probabilidad
    alerta: bool


class Horizonte(BaseModel):
    anios: int
    umbral: Probabilidad | None = None
    objetivo: date
    evaluacion: Evaluacion
    distritos: list[Distrito]

    def umbral_efectivo(self, anterior):
        return anterior if self.umbral is None else self.umbral


class RondaExplorada(BaseModel):
    date: str
    casos: int
    crisis: int


class Pronosticos(BaseModel):
    exploracion: list[RondaExplorada] = Field(default_factory=list)
    origen: date
    umbral: Probabilidad
    horizontes: list[Horizonte]

    @classmethod
    def cargar(cls, carpeta: Path):
        archivo = carpeta / "pronosticos_anuales.json"
        return cls.model_validate_json(archivo.read_bytes())
