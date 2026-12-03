import sys
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.config import ARTEFACTOS
from backend.app.pronosticos import Pronosticos

st.set_page_config(page_title="Pronóstico de crisis alimentaria", layout="wide")


@st.cache_data
def cargar(modificacion):
    return Pronosticos.cargar(ARTEFACTOS)


try:
    datos = cargar((ARTEFACTOS / "pronosticos_anuales.json").stat().st_mtime_ns)
except (OSError, ValidationError):
    st.error("Genera los artefactos con entrenar_anual.py y vuelve a cargar.")
    st.stop()

st.title("Pronóstico de crisis alimentaria")
st.caption(f"ODS 2 · Ronda de origen {datos.origen:%Y-%m} · Riesgo de IPC 3 o superior")
horizonte = st.radio(
    "Horizonte",
    datos.horizontes,
    format_func=lambda h: f"{h.anios} año(s) · {h.objetivo:%Y-%m}",
    horizontal=True,
)
st.info(f"Fecha objetivo {horizonte.objetivo:%Y-%m} · Pronóstico histórico con IPC objetivo sin etiqueta")
mapa, evaluacion = st.tabs(["Mapa y distritos", "Evaluación"])
with mapa:
    tabla = pd.DataFrame(d.model_dump() for d in horizonte.distritos)
    pais = st.selectbox("País", ["Todos", *sorted(tabla.country.unique())])
    if pais != "Todos":
        tabla = tabla[tabla.country.eq(pais)]
    a, b, c = st.columns(3)
    a.metric("Distritos", len(tabla))
    b.metric("Alertas", int(tabla.alerta.sum()))
    c.metric("Umbral", f"{horizonte.umbral_efectivo(datos.umbral):.3%}")
    puntos = tabla.dropna(subset=["lat", "lon"]).copy()
    puntos["color"] = [[160, 44, 41] if a else [47, 123, 140] for a in puntos.alerta]
    puntos["riesgo"] = puntos.probabilidad.map("{:.3%}".format)
    if not puntos.empty:
        st.pydeck_chart(
            pdk.Deck(
                layers=[
                    pdk.Layer(
                        "ScatterplotLayer",
                        puntos,
                        get_position="[lon, lat]",
                        get_fill_color="color",
                        radius_min_pixels=4,
                        radius_max_pixels=7,
                        pickable=True,
                    )
                ],
                initial_view_state=pdk.ViewState(
                    latitude=puntos.lat.mean(),
                    longitude=puntos.lon.mean(),
                    zoom=1.4 if pais == "Todos" else 4.5,
                ),
                tooltip={"text": "{admin_name}\n{riesgo}"},
            )
        )
    st.caption("Naranja oscuro: alerta · Azul: bajo el umbral")
    opciones = tabla.sort_values("probabilidad", ascending=False).set_index("distrito_id")
    elegido = st.selectbox(
        "Consultar distrito",
        opciones.index,
        format_func=lambda i: f"{opciones.loc[i, 'admin_name']} · {opciones.loc[i, 'country']}",
    )
    if elegido:
        st.dataframe(
            pd.DataFrame(
                [
                    {"Objetivo": h.objetivo, "Probabilidad": d.probabilidad, "Alerta": d.alerta}
                    for h in datos.horizontes
                    for d in h.distritos
                    if d.distrito_id == elegido
                ]
            ),
            hide_index=True,
            column_config={"Probabilidad": st.column_config.NumberColumn(format="percent")},
        )
with evaluacion:
    st.subheader("Prueba histórica por horizonte")
    st.caption(
        "Persistencia usa la fase IPC de origen. El recall de entradas mide cuántas crisis nuevas fueron alertadas."
    )
    metricas = pd.DataFrame(
        [
            {
                "Años": h.anios,
                **h.evaluacion.model_dump(exclude={"curva_pr", "matriz", "matriz_persistencia", "seleccion"}),
            }
            for h in datos.horizontes
        ]
    )
    st.dataframe(metricas, hide_index=True)
    detalle = horizonte.evaluacion
    if detalle.seleccion:
        st.write(detalle.seleccion.modelo, detalle.seleccion.motivo)
    if detalle.comparacion_modelos:
        st.subheader("Comparación de cinco cajas negras y regresión logística")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Modelo": c.modelo,
                        "Tipo": c.tipo,
                        "Estado": c.estado,
                        "Seleccionado": c.seleccionado,
                        "AP validación": c.validacion.get("average_precision") if c.validacion else None,
                        "AP prueba": c.average_precision,
                        "F1 prueba": c.f1,
                        "Brier": c.brier,
                        "Ajuste segundos": c.segundos_ajuste,
                    }
                    for c in detalle.comparacion_modelos
                ]
            ),
            hide_index=True,
        )
    if detalle.matriz and detalle.matriz_persistencia:
        st.dataframe(
            pd.DataFrame(
                {
                    "Modelo": detalle.matriz.model_dump(),
                    "Persistencia": detalle.matriz_persistencia.model_dump(),
                }
            )
        )
    if detalle.curva_pr:
        st.scatter_chart(pd.DataFrame(p.model_dump() for p in detalle.curva_pr), x="recall", y="precision")
