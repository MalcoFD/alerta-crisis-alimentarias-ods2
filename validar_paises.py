"""Validación dejando un país fuera: mide cómo rinde el modelo en un país que no vio al entrenar.

Respalda el formulario de entrada libre (Perú u otro país fuera del dataset). Para cada horizonte usa
el modelo y el umbral elegidos en pronosticos_anuales.json, entrena con pares cuya etiqueta es
anterior a la prueba (2019-2020) y evalúa la prueba de cada país dos veces: con el país en el
entrenamiento y sin él. Solo entran países con al menos 5 crisis y 5 no crisis en la prueba.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import average_precision_score, f1_score

from backend.app.modelos import ajustar, candidatos, probabilidad
from entrenar_anual import particionar

RAIZ = Path(__file__).resolve().parent
MINIMO_POR_CLASE = 5


def validar(origenes, numericas, pronosticos):
    variables = [*numericas, "country"]
    resultado = {}
    for h in pronosticos["horizontes"]:
        anios, umbral = h["anios"], h["umbral"]
        seleccion = h["evaluacion"]["seleccion"]
        modelo = dict(candidatos(numericas))[seleccion["modelo"]]
        busqueda = seleccion.get("busqueda")
        if busqueda:
            modelo.set_params(**{f"clasificador__{k}": v for k, v in busqueda["mejores_parametros"].items()})
        pares, _, prueba = particionar(origenes, anios)
        entreno = pares[pares.objetivo.lt(prueba.date.min())]
        con_pais = probabilidad(ajustar(clone(modelo), entreno, variables), prueba[variables])
        paises = []
        for pais in sorted(prueba.country.unique()):
            filas = prueba.country.eq(pais).to_numpy()
            y = prueba.crisis.to_numpy()[filas]
            if y.sum() < MINIMO_POR_CLASE or (~y).sum() < MINIMO_POR_CLASE:
                continue
            sin_pais = probabilidad(
                ajustar(clone(modelo), entreno[entreno.country.ne(pais)], variables), prueba[variables][filas]
            )
            persistencia = prueba.ipc_actual.to_numpy()[filas] >= 3
            paises.append(
                {
                    "pais": pais,
                    "filas": int(filas.sum()),
                    "crisis": int(y.sum()),
                    "azar": float(y.mean()),
                    "ap_con_pais": float(average_precision_score(y, con_pais[filas])),
                    "ap_sin_pais": float(average_precision_score(y, sin_pais)),
                    "f1_con_pais": float(f1_score(y, con_pais[filas] >= umbral)),
                    "f1_sin_pais": float(f1_score(y, sin_pais >= umbral)),
                    "f1_persistencia": float(f1_score(y, persistencia)),
                }
            )
        tabla = pd.DataFrame(paises)
        resultado[str(anios)] = {
            "modelo": seleccion["modelo"],
            "umbral": umbral,
            "paises": paises,
            "mediana": {
                c: float(np.median(tabla[c]))
                for c in (
                    "azar",
                    "ap_con_pais",
                    "ap_sin_pais",
                    "f1_con_pais",
                    "f1_sin_pais",
                    "f1_persistencia",
                )
            },
            "paises_sobre_azar": int((tabla.ap_sin_pais > tabla.azar).sum()),
            "paises_evaluados": len(paises),
        }
        print(
            f"{anios} año(s): {len(paises)} países, AP mediana sin el país {resultado[str(anios)]['mediana']['ap_sin_pais']:.3f}",
            flush=True,
        )
    return resultado


if __name__ == "__main__":
    matriz = pd.read_parquet(RAIZ / "data" / "rondas_preparadas.parquet")
    numericas = pd.read_csv(RAIZ / "data" / "features_numericas.csv", header=None)[0].tolist()
    pronosticos = json.loads((RAIZ / "artifacts" / "pronosticos_anuales.json").read_text(encoding="utf-8"))
    salida = validar(matriz, numericas, pronosticos)
    (RAIZ / "artifacts" / "validacion_paises.json").write_text(
        json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8"
    )
