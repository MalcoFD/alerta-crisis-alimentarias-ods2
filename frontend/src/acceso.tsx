import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { type ErrorApi, SIN_ACCESO, guardarClave, pedir } from "./api";

type Estado = "comprobando" | "cerrado" | "sin-servicio" | "abierto";

/** Las contraseñas del panel son ASCII sin espacios (ver infra/variables.tf). */
const CLAVE_VALIDA = /^[!-~]+$/;

/** Muestra el panel solo si la API acepta la consulta; si no, pide la contraseña. */
export function Acceso({ children }: { children: ReactNode }) {
  const [estado, cambiar] = useState<Estado>("comprobando");
  const [clave, escribir] = useState("");
  const [visible, mostrar] = useState(false);
  const [error, avisar] = useState("");
  const [enviando, enviar] = useState(false);
  const [espera, esperar] = useState(0);

  function comprobar(trasEnviar: boolean) {
    return pedir("/acceso").then(
      () => {
        avisar("");
        cambiar("abierto");
      },
      (fallo: ErrorApi) => {
        const esperada = fallo.estado === 401 || fallo.estado === 429;
        // Al llegar por primera vez todavía no hay ningún error que contar.
        avisar(fallo.estado === 401 && !trasEnviar ? "" : fallo.message);
        esperar(fallo.estado === 429 ? Math.ceil(fallo.espera || 60) : 0);
        cambiar(esperada || trasEnviar ? "cerrado" : "sin-servicio");
      },
    );
  }

  useEffect(() => {
    const cerrar = () => cambiar("cerrado");
    window.addEventListener(SIN_ACCESO, cerrar);
    void comprobar(false);
    return () => window.removeEventListener(SIN_ACCESO, cerrar);
  }, []);

  useEffect(() => {
    if (!espera) return;
    const reloj = window.setTimeout(() => {
      esperar(espera - 1);
      if (espera === 1) avisar("");
    }, 1000);
    return () => window.clearTimeout(reloj);
  }, [espera]);

  async function entrar(evento: FormEvent) {
    evento.preventDefault();
    const limpia = clave.trim();
    if (!CLAVE_VALIDA.test(limpia)) {
      avisar("La contraseña no lleva espacios, tildes ni eñes.");
      return;
    }
    enviar(true);
    avisar("");
    guardarClave(limpia);
    await comprobar(true);
    enviar(false);
  }

  if (estado === "abierto") return children;
  if (estado === "comprobando")
    return (
      <p className="acceso-cargando" role="status">
        <span className="giro" aria-hidden="true" />
        Comprobando el acceso…
      </p>
    );
  return (
    <section className="panel acceso" aria-labelledby="acceso-titulo">
      <header>
        <img src="/favicon.svg" alt="" width="56" height="56" />
        <h1 id="acceso-titulo">Alerta temprana de crisis alimentarias</h1>
        <p>Riesgo por distrito a 1, 2 y 3 años · ODS 2, Hambre cero</p>
      </header>
      {estado === "sin-servicio" ? (
        <div className="acceso-cuerpo">
          <p className="acceso-error" role="alert">
            {error}
          </p>
          <button
            type="button"
            className="acceso-entrar"
            onClick={() => window.location.reload()}
          >
            Volver a intentar
          </button>
        </div>
      ) : (
        <form className="acceso-cuerpo" onSubmit={entrar} noValidate>
          <label htmlFor="clave">Contraseña de acceso</label>
          <div className="acceso-campo">
            <input
              id="clave"
              type={visible ? "text" : "password"}
              autoComplete="current-password"
              autoCapitalize="none"
              spellCheck={false}
              autoFocus
              value={clave}
              aria-invalid={Boolean(error)}
              aria-describedby="acceso-aviso"
              onChange={(e) => {
                escribir(e.target.value);
                if (!espera) avisar("");
              }}
            />
            <button
              type="button"
              aria-pressed={visible}
              aria-controls="clave"
              onClick={() => mostrar(!visible)}
            >
              {visible ? "Ocultar" : "Mostrar"}
            </button>
          </div>
          <div id="acceso-aviso" aria-live="polite">
            {error && <p className="acceso-error">{error}</p>}
          </div>
          <button
            type="submit"
            className="acceso-entrar"
            disabled={enviando || espera > 0 || !clave.trim()}
          >
            {enviando && <span className="giro" aria-hidden="true" />}
            {espera > 0
              ? `Espera ${espera} s`
              : enviando
                ? "Comprobando…"
                : "Entrar al panel"}
          </button>
          <p className="acceso-ayuda">
            ¿No la tienes? Pídesela a quien te compartió el enlace.
          </p>
        </form>
      )}
    </section>
  );
}
