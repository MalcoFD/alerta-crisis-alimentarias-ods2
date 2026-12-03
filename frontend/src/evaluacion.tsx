import { porcentaje } from "./api";

export interface Matriz {
  tn: number;
  fp: number;
  fn: number;
  tp: number;
}
export interface Evidencia {
  comparacion_modelos?: {
    modelo: string;
    tipo: string;
    estado: string;
    seleccionado: boolean;
    motivo?: string | null;
    umbral: number;
    average_precision?: number | null;
    f1?: number | null;
    precision?: number | null;
    recall?: number | null;
    brier?: number | null;
    segundos_ajuste: number;
    matriz?: Matriz | null;
    validacion?: { average_precision: number } | null;
  }[];
  matriz?: Matriz | null;
  matriz_persistencia?: Matriz | null;
  curva_pr?: { precision: number; recall: number }[];
  positivos?: number | null;
  primera_fecha_origen?: string | null;
  ultima_etiqueta_entrenamiento?: string | null;
  recall_persistencia?: number | null;
  rondas?: {
    objetivo: string;
    umbral: number;
    filas: number;
    matriz: Matriz;
    matriz_persistencia: Matriz;
    f1: number;
    f1_persistencia: number;
    crisis_nuevas: number;
    crisis_nuevas_detectadas: number;
  }[];
  seleccion?: {
    modelo: string;
    motivo: string;
    validacion: {
      origen: string;
      origenes?: string[];
      filas: number;
      positivos: number;
      ajuste_filas: number;
      average_precision: Record<string, number>;
    } | null;
  } | null;
}

export function EvidenciaEvaluacion({ datos }: { datos: Evidencia }) {
  const e = datos;
  const curva = e.curva_pr ?? [];
  const rondas = e.rondas ?? [];
  const validacion = e.seleccion?.validacion;
  const origenes = validacion?.origenes?.length
    ? validacion.origenes
    : validacion
      ? [validacion.origen]
      : [];
  return (
    <>
      {e.seleccion && (
        <section className="panel ficha-detalle evidencia">
          <h3>Selección y ajuste temporal</h3>
          <p>
            <strong>{e.seleccion.modelo}.</strong> {e.seleccion.motivo}
          </p>
          {e.seleccion.validacion && (
            <>
              <p>
                Validación en{" "}
                {origenes.map((origen) => origen.slice(0, 7)).join(", ")} ·{" "}
                {e.seleccion.validacion.filas} pares ·{" "}
                {e.seleccion.validacion.positivos} crisis observadas
              </p>
              <dl>
                {Object.entries(e.seleccion.validacion.average_precision).map(
                  ([modelo, ap]) => (
                    <div key={modelo}>
                      <dt>{modelo}</dt>
                      <dd>{porcentaje(ap)}</dd>
                    </div>
                  ),
                )}
              </dl>
            </>
          )}
          <p>
            Última etiqueta de entrenamiento{" "}
            {e.ultima_etiqueta_entrenamiento ?? "—"} · origen de la prueba{" "}
            {e.primera_fecha_origen ?? "—"}.
          </p>
        </section>
      )}
      {!!e.comparacion_modelos?.length && (
        <section className="panel ficha-detalle evidencia">
          <h3>Cinco modelos de caja negra y referencia interpretable</h3>
          <p>
            El modelo seleccionado se decide por AP de validación. Las métricas
            de prueba siguientes describen el último objetivo histórico y no se
            usan para cambiar esa selección. Brier mide el error probabilístico:
            menor es mejor.
          </p>
          <p>
            El SVM reserva una ronda histórica para calibrar sus probabilidades.
            Cuando no hay soporte suficiente se indica expresamente. Los
            umbrales pueden ser diferentes entre candidatos.
          </p>
          <div
            className="tabla"
            tabIndex={0}
            role="region"
            aria-label="Comparación de clasificadores"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Modelo</th>
                  <th scope="col">Tipo</th>
                  <th scope="col">Umbral</th>
                  <th scope="col">AP validación</th>
                  <th scope="col">AP prueba</th>
                  <th scope="col">F1 prueba</th>
                  <th scope="col">Precisión</th>
                  <th scope="col">Recall</th>
                  <th scope="col">Falsas alertas</th>
                  <th scope="col">Brier</th>
                  <th scope="col">Ajuste en segundos</th>
                </tr>
              </thead>
              <tbody>
                {e.comparacion_modelos.map((m) => (
                  <tr key={m.modelo}>
                    <th scope="row">
                      {m.modelo}
                      {m.seleccionado && " · seleccionado"}
                      {m.estado !== "evaluado" && (
                        <small> · {m.motivo ?? m.estado}</small>
                      )}
                    </th>
                    <td>
                      {m.tipo === "caja_blanca" ? "Caja blanca" : "Caja negra"}
                    </td>
                    <td>
                      {m.estado === "evaluado" ? porcentaje(m.umbral) : "—"}
                    </td>
                    <td>
                      {m.validacion
                        ? porcentaje(m.validacion.average_precision)
                        : "Sin soporte"}
                    </td>
                    <td>
                      {m.average_precision == null
                        ? "—"
                        : porcentaje(m.average_precision)}
                    </td>
                    <td>{m.f1 == null ? "—" : porcentaje(m.f1)}</td>
                    <td>
                      {m.precision == null ? "—" : porcentaje(m.precision)}
                    </td>
                    <td>{m.recall == null ? "—" : porcentaje(m.recall)}</td>
                    <td>{m.matriz?.fp ?? "—"}</td>
                    <td>{m.brier == null ? "—" : m.brier.toFixed(3)}</td>
                    <td>
                      {m.estado === "evaluado"
                        ? m.segundos_ajuste.toFixed(2)
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {!!rondas.length && (
        <section className="panel ficha-detalle evidencia">
          <h3>Resultados por ronda histórica</h3>
          <div className="tabla-rondas">
            <table>
              <thead>
                <tr>
                  <th scope="col">Fecha objetivo</th>
                  <th scope="col">Casos</th>
                  <th scope="col">Umbral</th>
                  <th scope="col">F1 modelo</th>
                  <th scope="col">F1 persistencia</th>
                  <th scope="col">Crisis nuevas detectadas</th>
                  <th scope="col">Falsas alertas del modelo</th>
                  <th scope="col">Falsas alertas de persistencia</th>
                </tr>
              </thead>
              <tbody>
                {rondas.map((ronda, i) => (
                  <tr key={ronda.objetivo}>
                    <th scope="row">
                      {ronda.objetivo.slice(0, 7)}
                      {i === rondas.length - 1 && " · prueba final"}
                    </th>
                    <td>{ronda.filas}</td>
                    <td>{porcentaje(ronda.umbral)}</td>
                    <td>{porcentaje(ronda.f1)}</td>
                    <td>{porcentaje(ronda.f1_persistencia)}</td>
                    <td>
                      {ronda.crisis_nuevas_detectadas} de {ronda.crisis_nuevas}
                    </td>
                    <td>{ronda.matriz.fp}</td>
                    <td>{ronda.matriz_persistencia.fp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <div className="comparacion evidencia">
        {e.matriz && e.matriz_persistencia && (
          <section className="panel ficha-detalle">
            <h3>Matriz de confusión</h3>
            <p>
              {e.positivos} casos de crisis observados en prueba. Especificidad
              del modelo {porcentaje(e.matriz.tn / (e.matriz.tn + e.matriz.fp))}
              .
            </p>
            <table>
              <thead>
                <tr>
                  <th scope="col">Resultado</th>
                  <th scope="col">Modelo</th>
                  <th scope="col">Persistencia</th>
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ["tp", "Crisis detectadas"],
                    ["fn", "Crisis omitidas"],
                    ["fp", "Falsas alertas"],
                    ["tn", "Sin crisis, sin alerta"],
                  ] as const
                ).map(([k, titulo]) => (
                  <tr key={k}>
                    <th scope="row">{titulo}</th>
                    <td>{e.matriz?.[k]}</td>
                    <td>{e.matriz_persistencia?.[k]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {e.recall_persistencia != null && (
              <p>Recall de persistencia {porcentaje(e.recall_persistencia)}.</p>
            )}
          </section>
        )}
        {!!curva.length && (
          <section className="panel ficha-detalle">
            <h3>Curva precisión–recall</h3>
            <svg
              viewBox="0 0 320 200"
              role="img"
              aria-label="Curva de precisión frente a recall, ambos entre cero y cien por ciento"
            >
              <path
                d="M42 18 V160 H300 M42 89 H300 M171 18 V160"
                fill="none"
                stroke="#b1c5cf"
              />
              <polyline
                fill="none"
                stroke="#236483"
                strokeWidth="3"
                points={curva
                  .map(
                    (p) =>
                      42 + 258 * p.recall + "," + (160 - 142 * p.precision),
                  )
                  .join(" ")}
              />
              <g fill="currentColor" fontSize="10">
                <text x="5" y="19">
                  100%
                </text>
                <text x="20" y="161">
                  0%
                </text>
                <text x="42" y="174">
                  0%
                </text>
                <text x="277" y="174">
                  100%
                </text>
                <text x="150" y="191">
                  Recall
                </text>
                <text x="45" y="13">
                  Precisión
                </text>
              </g>
            </svg>
          </section>
        )}
      </div>
    </>
  );
}

export type RondaExplorada = { date: string; casos: number; crisis: number };

export function Metodo({ rondas }: { rondas: RondaExplorada[] }) {
  return (
    <section className="panel ficha-detalle evidencia">
      <h2>Metodología del proyecto</h2>
      <ol>
        <li>
          <strong>Panorama.</strong> Clasificación supervisada de IPC ≥ 3 a 12,
          24 y 36 meses por distrito.
        </li>
        <li>
          <strong>Datos.</strong> Banco Mundial, Predicting Food Crises 2020. La
          última ronda de origen es febrero de 2020.
        </li>
        <li>
          <strong>Exploración.</strong> Los notebooks revisan cobertura,
          faltantes, distribución y señales. La ficha permite consultar los
          valores históricos por distrito.
        </li>
        <li>
          <strong>Preparación.</strong> Ventanas retrospectivas, imputación
          ajustada en entrenamiento y codificación del país.
        </li>
        <li>
          <strong>Selección.</strong> Se comparan Random Forest, Extra Trees,
          HistGradientBoosting, SVM RBF y MLP, junto con regresión logística
          como referencia interpretable, mediante validación temporal.
        </li>
        <li>
          <strong>Ajuste y prueba.</strong> En cada ronda se usan etiquetas
          anteriores a su origen. La validación compara modelos por Average
          Precision y elige el umbral por F1 con una especificidad mínima del 50
          %. La última ronda compara el resultado final con persistencia.
        </li>
        <li>
          <strong>Presentación.</strong> Mapa, métricas por horizonte y
          comparación entre avisos e IPC observado en prueba.
        </li>
        <li>
          <strong>Operación.</strong> API con control de disponibilidad. El
          mantenimiento requiere nuevas rondas etiquetadas y comparables.
        </li>
      </ol>
      <p>
        Los objetivos de 2021–2023 quedan fuera de la cobertura observada.
        Gemini aporta contexto cuando está disponible.
      </p>
      {!!rondas.length && (
        <section className="exploracion">
          <h3>Crisis observadas por ronda explorada</h3>
          <p>
            Esta serie reproduce el conjunto exploratorio del notebook 03. Cada
            barra muestra la proporción de rondas-distrito en IPC 3 o superior.
          </p>
          <details>
            <summary>Ver cobertura por fecha</summary>
            <div
              className="tabla"
              role="region"
              tabIndex={0}
              aria-label="Cobertura por ronda"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Ronda</th>
                    <th scope="col">Distritos</th>
                    <th scope="col">En crisis</th>
                    <th scope="col">Proporción</th>
                  </tr>
                </thead>
                <tbody>
                  {rondas.map((r) => (
                    <tr key={r.date}>
                      <th scope="row">{r.date.slice(0, 7)}</th>
                      <td>{r.casos}</td>
                      <td>{r.crisis}</td>
                      <td>
                        <meter
                          min={0}
                          max={1}
                          value={r.crisis / r.casos}
                          aria-label={"Crisis en " + r.date.slice(0, 7)}
                        />{" "}
                        {porcentaje(r.crisis / r.casos)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      )}
    </section>
  );
}
