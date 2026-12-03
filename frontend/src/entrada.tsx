import { useState } from "react";
import { pedir, porcentaje, useApi } from "./api";

interface Campo {
  variable: string;
  etiqueta: string;
  mediana: number;
  min: number;
  max: number;
  entero: boolean;
}
interface ValidacionPaises {
  modelo: string;
  umbral: number;
  paises_evaluados: number;
  paises_sobre_azar: number;
  mediana: {
    azar: number;
    ap_con_pais: number;
    ap_sin_pais: number;
    f1_sin_pais: number;
    f1_persistencia: number;
  };
}
interface Plantilla {
  campos: Campo[];
  paises_conocidos: string[];
  validacion_paises: Record<string, ValidacionPaises> | null;
}
interface Resultado {
  pais: string;
  distrito: string;
  distrito_id: string | null;
  pais_conocido: boolean;
  base: number | null;
  probabilidad: number;
  umbral: number;
  alerta: boolean;
  completados: string[];
  validacion_paises: ValidacionPaises | null;
  xai?: {
    valor_base: number;
    contribuciones: { variable: string; aporte: number }[];
  } | null;
}
interface Explicacion {
  texto: string;
  fuentes: { titulo: string; url: string }[];
  aviso?: string | null;
}
export interface DistritoOpcion {
  distrito_id: string;
  nombre: string;
  country: string;
}

const numero = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 });
const pp = (n: number) => (n > 0 ? "+" : "") + numero.format(n * 100) + " pp";
const NUEVO = "__nuevo__";

export function EntradaLibre({
  horizonte,
  distritos,
  inicial,
}: {
  horizonte: number;
  distritos: DistritoOpcion[];
  inicial?: DistritoOpcion;
}) {
  const plantilla = useApi<Plantilla>("/entrada-libre");
  const paises = [...new Set(distritos.map((d) => d.country))].sort();
  const [pais, elegirPais] = useState(inicial?.country ?? paises[0] ?? NUEVO);
  const [distritoId, elegirDistrito] = useState(inicial?.distrito_id ?? "");
  const [paisNuevo, escribirPais] = useState("Perú");
  const [distritoNuevo, escribirDistrito] = useState("");
  const [valores, editar] = useState<Record<string, string>>({});
  const [resultado, guardar] = useState<Resultado>();
  const [explicacion, explicar] = useState<Explicacion>();
  const [pregunta, preguntar] = useState("");
  const [espera, esperar] = useState<"calculo" | "gemini">();
  const [error, fallar] = useState("");
  const nuevo = pais === NUEVO;
  const opciones = distritos.filter((d) => d.country === pais);
  const elegido = opciones.find((d) => d.distrito_id === distritoId);

  function cuerpo(extra: object = {}) {
    const numericos = Object.fromEntries(
      Object.entries(valores)
        .filter(([, v]) => v !== "")
        .map(([k, v]) => [k, Number(v)]),
    );
    return JSON.stringify(
      nuevo
        ? {
            pais: paisNuevo,
            distrito: distritoNuevo || "Sin nombre",
            valores: numericos,
            ...extra,
          }
        : {
            pais,
            distrito: elegido?.nombre ?? "",
            distrito_id: distritoId,
            valores: numericos,
            ...extra,
          },
    );
  }
  async function enviar(ruta: string, extra?: object) {
    return pedir<never>(ruta + "?horizonte=" + horizonte, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: cuerpo(extra),
    });
  }
  async function calcular() {
    esperar("calculo");
    fallar("");
    guardar(undefined);
    explicar(undefined);
    try {
      guardar((await enviar("/entrada-libre")) as Resultado);
    } catch (e) {
      fallar((e as Error).message);
    } finally {
      esperar(undefined);
    }
  }
  async function consultarGemini() {
    esperar("gemini");
    fallar("");
    try {
      const texto =
        pregunta.trim() || "Explica este resultado y qué tan confiable es.";
      explicar(
        (await enviar("/entrada-libre/explicaciones", {
          pregunta: { pregunta: texto, buscar: false },
        })) as Explicacion,
      );
    } catch (e) {
      fallar((e as Error).message);
    } finally {
      esperar(undefined);
    }
  }
  function limpiar() {
    editar({});
    guardar(undefined);
    explicar(undefined);
  }

  if (plantilla?.error) return <p role="alert">{plantilla.error}</p>;
  if (!plantilla?.datos) return <p role="status">Cargando formulario…</p>;
  const validacion =
    resultado?.validacion_paises ??
    plantilla.datos.validacion_paises?.[String(horizonte)] ??
    null;
  const listo = nuevo
    ? paisNuevo.trim().length >= 2 && valores.ipc_actual && valores.ipc_anterior
    : !!elegido;

  return (
    <section className="entrada-libre" aria-labelledby="titulo-entrada-libre">
      <h2 id="titulo-entrada-libre">
        Ensayar entradas con el modelo entrenado · {horizonte}{" "}
        {horizonte === 1 ? "año" : "años"}
      </h2>
      <div className="comparacion">
        <form
          className="panel ficha-detalle formulario"
          onSubmit={(e) => {
            e.preventDefault();
            void calcular();
          }}
        >
          <div className="campos dos">
            <label>
              País
              <select
                value={pais}
                disabled={!!espera}
                onChange={(e) => {
                  elegirPais(e.target.value);
                  elegirDistrito(
                    distritos.find((d) => d.country === e.target.value)
                      ?.distrito_id ?? "",
                  );
                  limpiar();
                }}
              >
                {paises.map((p) => (
                  <option key={p}>{p}</option>
                ))}
                <option value={NUEVO}>Otro país (fuera del dataset)</option>
              </select>
            </label>
            {nuevo ? (
              <label>
                Nombre del país
                <input
                  value={paisNuevo}
                  maxLength={60}
                  disabled={!!espera}
                  onChange={(e) => {
                    escribirPais(e.target.value);
                    guardar(undefined);
                  }}
                />
              </label>
            ) : (
              <label>
                Distrito
                <select
                  value={distritoId}
                  disabled={!!espera}
                  onChange={(e) => {
                    elegirDistrito(e.target.value);
                    limpiar();
                  }}
                >
                  {opciones.map((d) => (
                    <option key={d.distrito_id} value={d.distrito_id}>
                      {d.nombre}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {nuevo && (
              <label>
                Distrito o provincia
                <input
                  value={distritoNuevo}
                  maxLength={80}
                  placeholder="Huancavelica"
                  disabled={!!espera}
                  onChange={(e) => escribirDistrito(e.target.value)}
                />
              </label>
            )}
          </div>
          <p>
            {nuevo
              ? "Fase IPC actual y anterior son obligatorias. Un campo vacío toma la mediana de los 1 012 distritos de 2020."
              : "Deja vacío un campo para conservar el valor del distrito en febrero de 2020. Usa valores dentro del rango del país."}
          </p>
          <div className="campos">
            {plantilla.datos.campos.map((c) => (
              <label key={c.variable}>
                {c.etiqueta}
                <input
                  type="number"
                  name={c.variable}
                  step={c.entero ? 1 : "any"}
                  min={c.min}
                  max={c.max}
                  autoComplete="off"
                  required={
                    nuevo &&
                    (c.variable === "ipc_actual" ||
                      c.variable === "ipc_anterior")
                  }
                  disabled={!!espera}
                  value={valores[c.variable] ?? ""}
                  onChange={(e) => {
                    editar({ ...valores, [c.variable]: e.target.value });
                    guardar(undefined);
                    explicar(undefined);
                  }}
                />
                <small>
                  Mediana {numero.format(c.mediana)} · Rango global{" "}
                  {numero.format(c.min)} a {numero.format(c.max)}
                </small>
              </label>
            ))}
          </div>
          <button disabled={!!espera || !listo} type="submit">
            {espera === "calculo" ? "Calculando…" : "Calcular riesgo"}
          </button>
          {error && (
            <p role="alert" className="error-analisis">
              {error}
            </p>
          )}
        </form>
        <section className="panel ficha-detalle">
          <h3>Resultado</h3>
          {!resultado ? (
            <p>Completa el formulario y calcula el riesgo.</p>
          ) : (
            <>
              <p role="status">
                <strong>
                  {resultado.base !== null &&
                    porcentaje(resultado.base) + " → "}
                  {porcentaje(resultado.probabilidad)}
                </strong>
                {resultado.base !== null &&
                  " · " + pp(resultado.probabilidad - resultado.base)}{" "}
                · umbral {porcentaje(resultado.umbral)} ·{" "}
                {resultado.alerta ? "Alerta" : "Bajo el umbral"}
              </p>
              {!resultado.pais_conocido && (
                <p className="aviso-chat">
                  {resultado.pais} no está en el entrenamiento: el modelo ignora
                  el país. Resultado orientativo.
                </p>
              )}
              {resultado.completados.length > 0 && (
                <p>
                  {resultado.completados.length} atributos no ingresados tomaron
                  la mediana de 2020.
                </p>
              )}
              {resultado.xai && (
                <>
                  <p>Lo que más movió la estimación (SHAP):</p>
                  <ul>
                    {resultado.xai.contribuciones.slice(0, 5).map((c) => (
                      <li key={c.variable}>
                        <strong>{c.variable}</strong>: {pp(c.aporte)}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <div className="respuesta">
                <label>
                  Pregunta a Gemini (opcional)
                  <input
                    value={pregunta}
                    maxLength={500}
                    placeholder="¿Qué pesa más en este resultado?"
                    disabled={!!espera}
                    onChange={(e) => preguntar(e.target.value)}
                  />
                </label>
                <button
                  type="button"
                  disabled={!!espera}
                  onClick={() => void consultarGemini()}
                >
                  {espera === "gemini" ? "Consultando…" : "Explicar con Gemini"}
                </button>
                {explicacion && (
                  <>
                    {explicacion.aviso && (
                      <p className="aviso-chat">{explicacion.aviso}</p>
                    )}
                    <p className="explicacion-texto">{explicacion.texto}</p>
                    {explicacion.fuentes.length > 0 && (
                      <ul>
                        {explicacion.fuentes.map((f) => (
                          <li key={f.url}>
                            <a href={f.url} target="_blank" rel="noreferrer">
                              {f.titulo}
                            </a>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </div>
            </>
          )}
          {validacion && (
            <p className="nota-validacion">
              Con países no vistos ({validacion.paises_evaluados} evaluados
              dejando cada uno fuera), la AP mediana fue{" "}
              {numero.format(validacion.mediana.ap_sin_pais)} frente a{" "}
              {numero.format(validacion.mediana.ap_con_pais)} con el país
              conocido y {numero.format(validacion.mediana.azar)} al azar.
            </p>
          )}
        </section>
      </div>
    </section>
  );
}
