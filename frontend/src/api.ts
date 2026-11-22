import { useEffect, useState } from "react";

export async function pedir<T>(
  ruta: string,
  opciones?: RequestInit,
): Promise<T> {
  const respuesta = await fetch("/api" + ruta, opciones);
  if (!respuesta.ok) {
    const error = await respuesta.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : "No se pudo completar la consulta.",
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
