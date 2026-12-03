import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, useMap } from "react-leaflet";
import { useSearchParams } from "react-router";
import {
  EvidenciaEvaluacion,
  Metodo,
  type Evidencia,
  type RondaExplorada,
} from "./evaluacion";
import { AnalisisDistrito } from "./analisis";
import { EntradaLibre } from "./entrada";
import { porcentaje, useApi } from "./api";

interface Distrito {
  distrito_id: string;
  admin_name: string | null;
  country: string;
  lat: number | null;
  lon: number | null;
  ipc_actual: number;
  probabilidad: number;
  alerta: boolean;
}
interface Evaluacion extends Evidencia {
  filas: number;
  entrenamiento_filas: number;
  primera_fecha_objetivo: string;
  ultima_fecha_objetivo: string;
  f1: number;
  precision: number;
  recall: number;
  recall_entradas: number;
  average_precision: number;
  f1_persistencia: number;
}
interface Horizonte {
  anios: number;
  umbral?: number | null;
  objetivo: string;
  evaluacion: Evaluacion;
  distritos: Distrito[];
}
interface Pronosticos {
  exploracion?: RondaExplorada[];
  origen: string;
  umbral: number;
  horizontes: Horizonte[];
}

const fecha = new Intl.DateTimeFormat("es", {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});
const formatoUmbral = new Intl.NumberFormat("es-PE", {
  style: "percent",
  maximumFractionDigits: 3,
});
const entero = new Intl.NumberFormat("es-PE");
const bordeAlerta = "#152b3e";
const fechaTexto = (iso: string) => fecha.format(new Date(iso));
const nombre = (d: Distrito) => d.admin_name || d.distrito_id;
const color = (p: number) =>
  p >= 0.75
    ? "#a02c29"
    : p >= 0.5
      ? "#d17238"
      : p >= 0.25
        ? "#2f7b8c"
        : "#427b56";

function Encuadre({ puntos }: { puntos: Distrito[] }) {
  const mapa = useMap();
  useEffect(() => {
    const posiciones = puntos.flatMap((d) =>
      d.lat === null || d.lon === null
        ? []
        : [[d.lat, d.lon] as [number, number]],
    );
    if (posiciones.length)
      mapa.fitBounds(posiciones, {
        padding: [24, 24],
        maxZoom: 7,
        animate: false,
      });
  }, [mapa, puntos]);
  return null;
}

function Explorar({ datos }: { datos: Pronosticos }) {
  const [parametros, fijar] = useSearchParams();
  const [busqueda, buscar] = useState("");
  const h =
    datos.horizontes.find(
      (h) => String(h.anios) === parametros.get("horizonte"),
    ) ?? datos.horizontes[0];
  const pais = parametros.get("pais") ?? "";
  const distrito = parametros.get("distrito");
  const abiertos = parametros.get("vista") === "evaluacion";
  const metodo = parametros.get("vista") === "metodologia";
  const umbral = h.umbral ?? datos.umbral;
  const paises = useMemo(
    () => [...new Set(h.distritos.map((d) => d.country))].sort(),
    [h],
  );
  const puntos = useMemo(
    () => h.distritos.filter((d) => !pais || d.country === pais),
    [h, pais],
  );
  const seleccionado = puntos.find((d) => d.distrito_id === distrito);
  const ranking = puntos
    .filter((d) =>
      nombre(d)
        .toLocaleLowerCase("es")
        .includes(busqueda.trim().toLocaleLowerCase("es")),
    )
    .sort((a, b) => b.probabilidad - a.probabilidad)
    .slice(0, 8);
  function cambiar(clave: string, valor: string, quitar?: string) {
    const prox = new URLSearchParams(parametros);
    if (valor) prox.set(clave, valor);
    else prox.delete(clave);
    if (quitar) prox.delete(quitar);
    fijar(prox);
  }
  return (
    <>
      <header className="intro">
        <div>
          <p className="origen">
            Datos de origen <strong>{fechaTexto(datos.origen)}</strong>
          </p>
          <h1>Pronóstico de crisis alimentaria</h1>
          <p>Riesgo de IPC 3 o superior por distrito en la fecha objetivo.</p>
        </div>
        <div className="corte">
          <span>Fecha objetivo</span>
          <strong>{fechaTexto(h.objetivo)}</strong>
          <small>Pronóstico histórico · IPC objetivo sin etiqueta</small>
        </div>
      </header>
      <div className="barra">
        <fieldset className="horizontes">
          <legend>Horizonte</legend>
          {datos.horizontes.map((item) => (
            <button
              key={item.anios}
              type="button"
              aria-pressed={item.anios === h.anios}
              onClick={() => cambiar("horizonte", String(item.anios))}
            >
              <strong>
                {item.anios} {item.anios === 1 ? "año" : "años"}
              </strong>
              <span>{fechaTexto(item.objetivo)}</span>
            </button>
          ))}
        </fieldset>
        <div className="navegacion" aria-label="Vista">
          <button
            type="button"
            aria-pressed={!abiertos && !metodo}
            onClick={() => cambiar("vista", "")}
          >
            Mapa
          </button>
          <button
            type="button"
            aria-pressed={abiertos}
            onClick={() => cambiar("vista", "evaluacion")}
          >
            Evaluación
          </button>
          <button
            type="button"
            aria-pressed={metodo}
            onClick={() => cambiar("vista", "metodologia")}
          >
            Metodología
          </button>
        </div>
      </div>
      {metodo ? (
        <Metodo rondas={datos.exploracion ?? []} />
      ) : abiertos ? (
        <section className="panel evaluacion">
          <h2>Prueba histórica por horizonte</h2>
          <p>
            Cada modelo se evaluó con observaciones posteriores a su
            entrenamiento. Umbral de alerta {formatoUmbral.format(umbral)}.
          </p>
          <div
            className="tabla"
            tabIndex={0}
            role="region"
            aria-label="Tabla de evaluación"
          >
            <table>
              <thead>
                <tr>
                  {[
                    "Horizonte",
                    "Prueba",
                    "Average Precision",
                    "F1",
                    "F1 persistencia",
                    "Precisión",
                    "Recall",
                    "Recall de entradas",
                  ].map((v) => (
                    <th scope="col" key={v}>
                      {v}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {datos.horizontes.map(({ evaluacion: e, anios }) => (
                  <tr key={anios} className={anios === h.anios ? "activo" : ""}>
                    <th scope="row">
                      {anios} {anios === 1 ? "año" : "años"}
                    </th>
                    <td>{entero.format(e.filas)}</td>
                    {[
                      e.average_precision,
                      e.f1,
                      e.f1_persistencia,
                      e.precision,
                      e.recall,
                      e.recall_entradas,
                    ].map((v, i) => (
                      <td key={i}>{porcentaje(v)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            La prueba del horizonte activo cubre objetivos entre{" "}
            {fechaTexto(h.evaluacion.primera_fecha_objetivo)} y{" "}
            {fechaTexto(h.evaluacion.ultima_fecha_objetivo)}. Persistencia usa
            la fase IPC de origen. El recall de entradas mide cuántas crisis
            nuevas fueron alertadas.
          </p>
          {h.evaluacion.matriz &&
            h.evaluacion.matriz.tn /
              (h.evaluacion.matriz.tn + h.evaluacion.matriz.fp) <
              0.05 && (
              <p className="nota-evidencia">
                En prueba, este umbral alertó a casi todos los distritos sin
                crisis observada. El horizonte tiene alcance exploratorio.
              </p>
            )}
          <EvidenciaEvaluacion datos={h.evaluacion} />
        </section>
      ) : (
        <>
          <div className="filtros">
            <label>
              País
              <select
                name="pais"
                value={pais}
                onChange={(e) => cambiar("pais", e.target.value, "distrito")}
              >
                <option value="">Todos los países</option>
                {paises.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            <div className="resumen" aria-live="polite">
              <span>
                <strong>{entero.format(puntos.length)}</strong> distritos
              </span>
              <span>
                <strong>
                  {entero.format(puntos.filter((d) => d.alerta).length)}
                </strong>{" "}
                alertas
              </span>
              <span>
                Umbral <strong>{formatoUmbral.format(umbral)}</strong>
              </span>
            </div>
          </div>
          {h.anios === 3 && (
            <p className="nota-evidencia">
              Pronóstico exploratorio a tres años. Consulta Evaluación para ver
              cuántas falsas alertas produjo el modelo en las rondas históricas.
            </p>
          )}
          <div className="explorador">
            <section className="panel mapa" aria-labelledby="titulo-mapa">
              <h2 id="titulo-mapa">Mapa de riesgo</h2>
              <MapContainer
                center={[10, 15]}
                zoom={2}
                scrollWheelZoom={false}
                preferCanvas
              >
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <Encuadre puntos={puntos} />
                {puntos.map(
                  (d) =>
                    d.lat !== null &&
                    d.lon !== null && (
                      <CircleMarker
                        key={d.distrito_id}
                        center={[d.lat, d.lon]}
                        radius={
                          d.distrito_id === distrito ? 9 : d.alerta ? 5 : 4
                        }
                        pathOptions={{
                          color:
                            d.alerta || d.distrito_id === distrito
                              ? bordeAlerta
                              : color(d.probabilidad),
                          weight: d.alerta ? 2.5 : 1,
                          fillColor: color(d.probabilidad),
                          fillOpacity: 0.85,
                        }}
                        eventHandlers={{
                          click: () => cambiar("distrito", d.distrito_id),
                        }}
                      />
                    ),
                )}
              </MapContainer>
              <div
                className="leyenda"
                aria-label="Rangos de probabilidad y alertas"
              >
                {[0, 0.25, 0.5, 0.75].map((p) => (
                  <span key={p}>
                    <i style={{ background: color(p) }} />
                    {porcentaje(p)}–{porcentaje(p + 0.25)}
                  </span>
                ))}
                <span>
                  <i className="marca-alerta" />
                  Borde oscuro grueso · alerta
                </span>
              </div>
            </section>
            <aside className="panel distritos">
              <h2>Distritos por riesgo</h2>
              <label>
                Buscar por nombre
                <input
                  type="search"
                  name="distrito"
                  autoComplete="off"
                  value={busqueda}
                  onChange={(e) => buscar(e.target.value)}
                />
              </label>
              {seleccionado && (
                <div className="seleccion" aria-live="polite">
                  <strong>{nombre(seleccionado)}</strong>
                  <span>
                    IPC de origen {seleccionado.ipc_actual} ·{" "}
                    {seleccionado.alerta ? "Alerta" : "Bajo el umbral"}
                  </span>
                  <dl>
                    {datos.horizontes.map((ano) => {
                      const d = ano.distritos.find(
                        (item) => item.distrito_id === distrito,
                      );
                      return (
                        <div key={ano.anios}>
                          <dt>{fechaTexto(ano.objetivo)}</dt>
                          <dd>
                            {d && (
                              <meter
                                min={0}
                                max={1}
                                value={d.probabilidad}
                                aria-label={fechaTexto(ano.objetivo)}
                              />
                            )}{" "}
                            {d ? porcentaje(d.probabilidad) : "Sin dato"}
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                  <a className="enlace-analisis" href="#analisis-distrital">
                    Ver pronóstico, señales y fuentes
                  </a>
                </div>
              )}
              {ranking.length ? (
                <ol>
                  {ranking.map((d) => (
                    <li key={d.distrito_id}>
                      <button
                        type="button"
                        aria-pressed={d.distrito_id === distrito}
                        onClick={() => cambiar("distrito", d.distrito_id)}
                      >
                        <span>
                          {nombre(d)}
                          <small>
                            {d.country}
                            {d.alerta && " · Alerta"}
                          </small>
                        </span>
                        <strong>{porcentaje(d.probabilidad)}</strong>
                      </button>
                    </li>
                  ))}
                </ol>
              ) : (
                <p>No hay distritos para esta búsqueda.</p>
              )}
            </aside>
          </div>
          {seleccionado && (
            <div id="analisis-distrital">
              <AnalisisDistrito
                key={seleccionado.distrito_id + "/" + h.anios}
                distrito={seleccionado.distrito_id}
                nombre={nombre(seleccionado)}
                horizonte={h.anios}
              />
            </div>
          )}
          <EntradaLibre
            key={"libre/" + (seleccionado?.distrito_id ?? "") + "/" + h.anios}
            horizonte={h.anios}
            distritos={h.distritos.map((d) => ({
              distrito_id: d.distrito_id,
              nombre: nombre(d),
              country: d.country,
            }))}
            inicial={
              seleccionado && {
                distrito_id: seleccionado.distrito_id,
                nombre: nombre(seleccionado),
                country: seleccionado.country,
              }
            }
          />
        </>
      )}
    </>
  );
}

export function PronosticoVista() {
  const consulta = useApi<Pronosticos>("/pronosticos");
  if (consulta?.error)
    return (
      <section className="panel" role="alert">
        <h1>Pronóstico no disponible</h1>
        <p>{consulta.error}</p>
        <button type="button" onClick={() => window.location.reload()}>
          Volver a cargar
        </button>
      </section>
    );
  if (!consulta?.datos) return <p role="status">Cargando pronósticos…</p>;
  return <Explorar datos={consulta.datos} />;
}
