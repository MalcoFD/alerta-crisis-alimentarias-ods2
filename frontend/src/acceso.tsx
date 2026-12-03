import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { SIN_ACCESO, guardarClave, pedir } from "./api";

/** Muestra el panel solo si la API acepta la consulta; si no, pide la contraseña. */
export function Acceso({ children }: { children: ReactNode }) {
  const [estado, cambiar] = useState<"comprobando" | "cerrado" | "abierto">(
    "comprobando",
  );
  const [clave, escribir] = useState("");
  const [error, avisar] = useState("");
  const [enviando, enviar] = useState(false);

  function comprobar() {
    return pedir("/acceso").then(
      () => {
        avisar("");
        cambiar("abierto");
      },
      (fallo: Error) => {
        avisar(fallo.message);
        cambiar("cerrado");
      },
    );
  }

  useEffect(() => {
    const cerrar = () => cambiar("cerrado");
    window.addEventListener(SIN_ACCESO, cerrar);
    void comprobar();
    return () => window.removeEventListener(SIN_ACCESO, cerrar);
  }, []);

  async function entrar(evento: FormEvent) {
    evento.preventDefault();
    enviar(true);
    guardarClave(clave);
    await comprobar();
    enviar(false);
  }

  if (estado === "abierto") return children;
  if (estado === "comprobando")
    return <p role="status">Comprobando el acceso…</p>;
  return (
    <section className="panel acceso">
      <h1>Acceso restringido</h1>
      <form onSubmit={entrar}>
        <label htmlFor="clave">Contraseña</label>
        <input
          id="clave"
          type="password"
          autoComplete="current-password"
          required
          value={clave}
          onChange={(e) => escribir(e.target.value)}
        />
        <button type="submit" disabled={enviando}>
          {enviando ? "Comprobando…" : "Entrar"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
