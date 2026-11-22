import { useState } from "react";
import { pedir, porcentaje, segmento, useApi } from "./api";

interface Senal {
  variable: string;
  etiqueta: string;
  valor: number | null;
  mediana_pais: number;
  min: number;
  max: number;
  delta_vs_mediana: number | null;
}
interface Contexto {
  senales: Senal[];
  historico: {
    date: string;
    objetivo: string;
    ipc_actual: number;
    ipc_objetivo: number;
    probabilidad: number;
  }[];
}
interface Escenario {
  base: number;
  probabilidad: number;
  alerta: boolean;
}
interface Explicacion {
  texto: string;
  fuentes: { titulo: string; url: string }[];
  fecha_consulta: string;
  modelo: string;
  busqueda: boolean;
}
const numero = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 });
const pp = (n: number) => (n > 0 ? "+" : "") + numero.format(n * 100) + " pp";

function Panel({
  contexto,
  ruta,
  horizonte,
  pais,
  nombre,
}: {
  contexto: Contexto;
  ruta: string;
  horizonte: number;
  pais: string;
  nombre: string;
}) {
  const [cambios, editar] = useState<Record<string, string>>({});
  const [escenario, estimar] = useState<Escenario>();
  const [chat, guardarChat] = useState<
    { pregunta: string; respuesta: Explicacion }[]
  >([]);
  const [mensaje, escribir] = useState("");
  const [buscarWeb, activarBusqueda] = useState(false);
  const [pendiente, enviar] = useState("");
  const [errorChat, fallarChat] = useState("");
  const [espera, esperar] = useState<"escenario">();
  const [error, fallar] = useState("");
  async function calcular() {
    esperar("escenario");
    fallar("");
    estimar(undefined);
    try {
      const numericos = Object.fromEntries(
        Object.entries(cambios)
          .filter(([, v]) => v !== "")
          .map(([k, v]) => [k, Number(v)]),
      );
      estimar(
        await pedir<Escenario>(ruta + "/escenarios?horizonte=" + horizonte, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cambios: numericos }),
        }),
      );
    } catch (e) {
      fallar((e as Error).message);
    } finally {
      esperar(undefined);
    }
  }
  async function consultar(texto: string) {
    const pregunta = texto.trim();
    if (!pregunta || pendiente) return;
    enviar(pregunta);
    fallarChat("");
    try {
      const respuesta = await pedir<Explicacion>(
        ruta + "/explicaciones?horizonte=" + horizonte,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            pregunta,
            buscar: buscarWeb,
            turnos: chat.slice(-3).map((t) => ({
              pregunta: t.pregunta,
              respuesta: t.respuesta.texto,
            })),
          }),
        },
      );
      guardarChat([...chat, { pregunta, respuesta }]);
      escribir("");
    } catch (e) {
      fallarChat((e as Error).message);
      escribir(pregunta);
    } finally {
      enviar("");
    }
  }
  return (
    <>
      <div className="comparacion">
        <section className="panel ficha-detalle">
          <h3>Señales en febrero de 2020</h3>
          <p>
            El cambio en riesgo se mide al reemplazar solo esa señal por la
            mediana del país. Sirve para explorar la sensibilidad del modelo.
          </p>
          <div
            className="tabla"
            tabIndex={0}
            role="region"
            aria-label="Señales observadas"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Señal</th>
                  <th scope="col">Distrito</th>
                  <th scope="col">Mediana</th>
                  <th scope="col">Original − mediana</th>
                </tr>
              </thead>
              <tbody>
                {contexto.senales.map((s) => (
                  <tr key={s.variable}>
                    <th scope="row">{s.etiqueta}</th>
                    <td>
                      {s.valor === null ? "Sin dato" : numero.format(s.valor)}
                    </td>
                    <td>{numero.format(s.mediana_pais)}</td>
                    <td>
                      {s.delta_vs_mediana === null
                        ? "—"
                        : pp(s.delta_vs_mediana)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="panel ficha-detalle">
          <h3>Pronósticos históricos frente al IPC observado</h3>
          <p>
            Rondas de prueba del distrito con el mismo horizonte. El IPC
            observado procede del dataset.
          </p>
          {contexto.historico.length ? (
            <div
              className="tabla"
              tabIndex={0}
              role="region"
              aria-label="Predicciones históricas"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Origen</th>
                    <th scope="col">Objetivo</th>
                    <th scope="col">Riesgo estimado</th>
                    <th scope="col">IPC observado</th>
                  </tr>
                </thead>
                <tbody>
                  {contexto.historico.map((fila) => (
                    <tr key={fila.objetivo}>
                      <td>{fila.date.slice(0, 7)}</td>
                      <th scope="row">{fila.objetivo.slice(0, 7)}</th>
                      <td>
                        <meter
                          min={0}
                          max={1}
                          value={fila.probabilidad}
                          aria-label="Riesgo histórico"
                        />{" "}
                        {porcentaje(fila.probabilidad)}
                      </td>
                      <td>{fila.ipc_objetivo}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>
              Este distrito carece de pares etiquetados en la prueba para este
              horizonte.
            </p>
          )}
        </section>
      </div>
      <div className="comparacion">
        <form
          className="panel ficha-detalle formulario"
          onSubmit={(e) => {
            e.preventDefault();
            void calcular();
          }}
        >
          <h3>Ensayar cambios en las entradas</h3>
          <p>
            Usa valores dentro del rango observado en el país. Deja vacío un
            campo para conservar su valor de origen.
          </p>
          <div className="campos">
            {contexto.senales.map((s) => (
              <label key={s.variable}>
                {s.etiqueta}
                <input
                  type="number"
                  name={s.variable}
                  step="any"
                  min={s.min}
                  max={s.max}
                  autoComplete="off"
                  disabled={!!espera}
                  value={cambios[s.variable] ?? ""}
                  onChange={(e) => {
                    editar({ ...cambios, [s.variable]: e.target.value });
                    estimar(undefined);
                  }}
                />
                <small>
                  Origen{" "}
                  {s.valor === null ? "sin dato" : numero.format(s.valor)} ·
                  Rango {numero.format(s.min)} a {numero.format(s.max)}
                </small>
              </label>
            ))}
          </div>
          <button disabled={!!espera} type="submit">
            {espera === "escenario" ? "Calculando…" : "Calcular escenario"}
          </button>
          {escenario && (
            <p role="status">
              <strong>
                {porcentaje(escenario.base)} →{" "}
                {porcentaje(escenario.probabilidad)}
              </strong>{" "}
              · {pp(escenario.probabilidad - escenario.base)} ·{" "}
              {escenario.alerta ? "Alerta" : "Bajo el umbral"}
            </p>
          )}
          <p>
            El escenario modifica entradas hipotéticas del modelo entrenado
            sobre la ronda de 2020.
          </p>
        </form>
        <section className="panel ficha-detalle">
          <h3>Chat de explicabilidad con Gemini</h3>
          <p>
            Pregunta por este distrito y horizonte. Puedes pedir que explique
            una señal o que compare el modelo con persistencia.
          </p>
          {!chat.length && !pendiente && (
            <button
              type="button"
              onClick={() =>
                void consultar(
                  "¿Qué significa este pronóstico para el distrito?",
                )
              }
            >
              Explicar este pronóstico
            </button>
          )}
          <div role="log" aria-label="Conversación con Gemini">
            {chat.map(({ pregunta, respuesta }, indice) => (
              <div className="respuesta" key={indice}>
                <p className="chat-pregunta">
                  <strong>Tú</strong> {pregunta}
                </p>
                <p>
                  <strong>Gemini</strong> ·{" "}
                  {respuesta.busqueda
                    ? "Con fuentes externas"
                    : "Datos del proyecto"}
                </p>
                <p className="explicacion-texto">{respuesta.texto}</p>
                {respuesta.fuentes.length > 0 && (
                  <ul>
                    {respuesta.fuentes.map((f, i) => (
                      <li key={i}>
                        <a href={f.url} target="_blank" rel="noreferrer">
                          {f.titulo}
                        </a>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
            {pendiente && (
              <p role="status">Gemini está respondiendo a «{pendiente}»…</p>
            )}
          </div>
          {errorChat && <p role="alert">{errorChat}</p>}
          <form
            className="chat-form"
            onSubmit={(e) => {
              e.preventDefault();
              void consultar(mensaje);
            }}
          >
            <label>
              Tu pregunta
              <textarea
                name="pregunta"
                rows={2}
                maxLength={500}
                value={mensaje}
                disabled={!!pendiente}
                onChange={(e) => escribir(e.target.value)}
              />
            </label>
            <label className="chat-busqueda">
              <input
                type="checkbox"
                checked={buscarWeb}
                disabled={!!pendiente}
                onChange={(e) => activarBusqueda(e.target.checked)}
              />{" "}
              Consultar fuentes externas si están disponibles
            </label>
            <button type="submit" disabled={!mensaje.trim() || !!pendiente}>
              Enviar pregunta
            </button>
            {chat.length > 0 && (
              <button
                type="button"
                disabled={!!pendiente}
                onClick={() => {
                  guardarChat([]);
                  escribir("");
                  fallarChat("");
                }}
              >
                Limpiar chat
              </button>
            )}
          </form>
          <p>
            <a
              href={
                "https://www.google.com/search?q=" +
                encodeURIComponent(
                  nombre +
                    " " +
                    pais +
                    " IPC FEWS NET seguridad alimentaria " +
                    (2020 + horizonte),
                )
              }
              target="_blank"
              rel="noreferrer"
            >
              Buscar la evaluación de la fecha objetivo
            </a>
            {" · "}
            <a
              href={
                "https://www.google.com/search?q=" +
                encodeURIComponent(
                  nombre +
                    " " +
                    pais +
                    " IPC FEWS NET latest food security outlook",
                )
              }
              target="_blank"
              rel="noreferrer"
            >
              Buscar la evaluación más reciente
            </a>
          </p>
        </section>
      </div>
      {error && (
        <p className="error-analisis" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

export function AnalisisDistrito({
  distrito,
  nombre,
  horizonte,
  pais,
}: {
  distrito: string;
  nombre: string;
  horizonte: number;
  pais: string;
}) {
  const ruta = "/distritos/" + segmento(distrito);
  const contexto = useApi<Contexto>(ruta + "/analisis?horizonte=" + horizonte);
  return (
    <section className="analisis-distrital">
      <h2>
        {nombre} · análisis a {horizonte} {horizonte === 1 ? "año" : "años"}
      </h2>
      {contexto?.error ? (
        <p role="alert">{contexto.error}</p>
      ) : contexto?.datos ? (
        <Panel
          contexto={contexto.datos}
          ruta={ruta}
          horizonte={horizonte}
          pais={pais}
          nombre={nombre}
        />
      ) : (
        <p role="status">Cargando señales y evaluación histórica…</p>
      )}
    </section>
  );
}
