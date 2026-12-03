import { useEffect, useState } from "react";

// En local y con Docker la API cuelga de /api (proxy de Vite o de nginx). Al publicar el front
// aparte, en Amplify, VITE_API_URL apunta al API Gateway, cuyas rutas no llevan el prefijo /api.
const BASE_API =
  (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "") || "/api";

const LLAVE = "clave-acceso";
export const SIN_ACCESO = "sin-acceso";

/** La contraseña dura lo que la pestaña del navegador. */
export const guardarClave = (clave: string) =>
  sessionStorage.setItem(LLAVE, clave);

function conClave(opciones?: RequestInit): RequestInit | undefined {
  const clave = sessionStorage.getItem(LLAVE);
  if (!clave) return opciones;
  const headers = new Headers(opciones?.headers);
  headers.set("Authorization", "Bearer " + clave);
  return { ...opciones, headers };
}

/** Error de la API con el estado HTTP (0 si no hubo respuesta) y los segundos de Retry-After. */
export class ErrorApi extends Error {
  constructor(
    mensaje: string,
    readonly estado = 0,
    readonly espera = 0,
    readonly conDetalle = false,
  ) {
    super(mensaje);
    this.name = "ErrorApi";
  }
}

export async function pedir<T>(
  ruta: string,
  opciones?: RequestInit,
): Promise<T> {
  let respuesta: Response;
  try {
    respuesta = await fetch(BASE_API + ruta, conClave(opciones));
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ErrorApi(
      "No se pudo conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.",
    );
  }
  if (!respuesta.ok) {
    if (respuesta.status === 401) window.dispatchEvent(new Event(SIN_ACCESO));
    const error = await respuesta.json().catch(() => ({}));
    const conDetalle = typeof error.detail === "string";
    throw new ErrorApi(
      conDetalle ? error.detail : "No se pudo completar la consulta.",
      respuesta.status,
      Number(respuesta.headers.get("Retry-After")) || 0,
      conDetalle,
    );
  }
  return respuesta.json();
}

export function useApi<T>(ruta: string | null) {
  const [resultado, guardar] = useState<{
    ruta: string;
    datos?: T;
    error?: string;
  }>();
  useEffect(() => {
    if (!ruta) return;
    const controlador = new AbortController();
    pedir<T>(ruta, { signal: controlador.signal }).then(
      (datos) => guardar({ ruta, datos }),
      (error: Error) => {
        if (!controlador.signal.aborted)
          guardar({ ruta, error: error.message });
      },
    );
    return () => controlador.abort();
  }, [ruta]);
  return resultado?.ruta === ruta ? resultado : undefined;
}

export const segmento = encodeURIComponent;
export const porcentaje = (n: number) =>
  new Intl.NumberFormat("es-PE", {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(n);
