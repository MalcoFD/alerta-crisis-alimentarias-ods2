import { useState } from "react";
import { ErrorApi, pedir, porcentaje, segmento, useApi } from "./api";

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
  xai?: {
    metodo: string;
    valor_base: number;
    probabilidad: number;
    residuo: number;
    referencias: number;
    alcance: string;
    contribuciones: {
      variable: string;
      valor: number | string | null;
      aporte: number;
    }[];
  } | null;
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
  aviso?: string | null;
  truncada?: boolean;
}

// API Gateway corta a los 30 s; el servidor responde dentro de ~25 s y el navegador espera 28 s.
const ESPERA_CHAT_MS = 28_000;
const AVISO_SIN_BUSQUEDA =
  "La búsqueda externa no respondió; se respondió solo con los datos del proyecto.";

// Un fallo de la búsqueda externa se puede salvar repitiendo la pregunta sin ella. Los errores con
// detalle del servidor (sin clave, límite de uso) no mejoran al repetir, y los 429 tampoco.
function puedeRespaldar(e: unknown) {
  if ((e as Error).name === "AbortError") return true;
  return (
    e instanceof ErrorApi &&
    e.estado !== 429 &&
    (e.estado === 502 || e.estado === 504 || !e.conDetalle)
  );
}

function mensajeChat(e: unknown) {
  if ((e as Error).name === "AbortError")
    return "La consulta tardó demasiado. Inténtalo de nuevo o desactiva las fuentes externas.";
  const base = (e as Error).message;
  return e instanceof ErrorApi && e.estado === 429 && e.espera
    ? `${base} (reintenta en ${e.espera} s)`
    : base;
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
  const salud = useApi<{ chat: boolean }>("/health");
  const chatDisponible = salud?.datos?.chat !== false;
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
  async function preguntarGemini(pregunta: string, buscar: boolean) {
    const control = new AbortController();
    const limite = setTimeout(() => control.abort(), ESPERA_CHAT_MS);
    try {
      return await pedir<Explicacion>(
        ruta + "/explicaciones?horizonte=" + horizonte,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: control.signal,
          body: JSON.stringify({
            pregunta,
            buscar,
            turnos: chat.slice(-3).map((t) => ({
              pregunta: t.pregunta,
              respuesta: t.respuesta.texto,
            })),
          }),
        },
      );
    } finally {
      clearTimeout(limite);
    }
  }
  async function consultar(texto: string) {
    const pregunta = texto.trim();
    if (!pregunta || pendiente || !chatDisponible) return;
    enviar(pregunta);
    fallarChat("");
    try {
      let respuesta: Explicacion;
      try {
        respuesta = await preguntarGemini(pregunta, buscarWeb);
      } catch (e) {
        if (!buscarWeb || !puedeRespaldar(e)) throw e;
        respuesta = await preguntarGemini(pregunta, false);
        respuesta = {
          ...respuesta,
          aviso: respuesta.aviso ?? AVISO_SIN_BUSQUEDA,
        };
      }
      guardarChat([...chat, { pregunta, respuesta }]);
      escribir("");
    } catch (e) {
      fallarChat(mensajeChat(e));
      escribir(pregunta);
    } finally {
      enviar("");
    }
  }
  return (
    <>
      {contexto.xai && (
        <section className="panel ficha-detalle evidencia">
          <h3>Atribuciones calculadas del modelo</h3>
          <p>
            {contexto.xai.metodo}. Riesgo de referencia{" "}
            {porcentaje(contexto.xai.valor_base)}
            {" → "}estimación del distrito{" "}
            {porcentaje(contexto.xai.probabilidad)}. Los aportes positivos
            aumentan la estimación respecto a la referencia; los negativos la
            reducen.
          </p>
          <ul>
            {contexto.xai.contribuciones.slice(0, 3).map((c) => (
              <li key={c.variable}>
                <strong>{c.variable}</strong>: {pp(c.aporte)}
              </li>
            ))}
          </ul>
          <details>
            <summary>
              Ver las {contexto.xai.contribuciones.length} contribuciones y su
              reconstrucción
            </summary>
            <div
              className="tabla"
              tabIndex={0}
              role="region"
              aria-label="Atribuciones SHAP por variable"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Variable</th>
                    <th scope="col">Valor de entrada</th>
                    <th scope="col">Contribución</th>
                  </tr>
                </thead>
                <tbody>
                  {contexto.xai.contribuciones.map((c) => (
                    <tr key={c.variable}>
                      <th scope="row">{c.variable}</th>
                      <td>
                        {c.valor === null
                          ? "Sin dato"
                          : typeof c.valor === "number"
                            ? numero.format(c.valor)
                            : c.valor}
                      </td>
                      <td>{pp(c.aporte)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p>
              Referencia: {contexto.xai.referencias} filas históricas. Residuo
              de reconstrucción: {contexto.xai.residuo.toExponential(2)}.
            </p>
          </details>
          <p>
            {contexto.xai.alcance} Gemini utiliza esta evidencia para explicar
            el resultado.
          </p>
        </section>
      )}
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
          {!chatDisponible && (
            <p role="status" className="aviso-chat">
              El chat con Gemini está desactivado en este despliegue porque el
              servidor no tiene configurada la clave. El resto del panel
              funciona con normalidad.
            </p>
          )}
          {!chat.length && !pendiente && chatDisponible && (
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
                {respuesta.aviso && (
                  <p role="note" className="aviso-chat">
                    {respuesta.aviso}
                  </p>
                )}
                <p className="explicacion-texto">{respuesta.texto}</p>
                {respuesta.truncada && (
                  <p role="note" className="aviso-chat">
                    La respuesta se cortó por longitud. Haz una pregunta más
                    específica para ver el resto.
                  </p>
                )}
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
              <p role="status">
                Gemini está respondiendo a «{pendiente}»
                {buscarWeb
                  ? " (con fuentes externas puede tardar hasta 30 s)"
                  : ""}
                …
              </p>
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
                disabled={!!pendiente || !chatDisponible}
                onChange={(e) => escribir(e.target.value)}
              />
            </label>
            <label className="chat-busqueda">
              <input
                type="checkbox"
                checked={buscarWeb}
                disabled={!!pendiente || !chatDisponible}
                onChange={(e) => activarBusqueda(e.target.checked)}
              />{" "}
              Consultar fuentes externas si están disponibles
            </label>
            <button
              type="submit"
              disabled={!mensaje.trim() || !!pendiente || !chatDisponible}
            >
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
