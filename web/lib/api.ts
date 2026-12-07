// Cliente de la API. Todo va por /api (mismo origen, reescrito por next.config.ts) para que la cookie de sesión
// httpOnly viaje sola. La web no decide nada de riesgo: solo muestra lo que responde la API.
// Tipos generados del OpenAPI: `pnpm gen:api` (con la API levantada) → lib/api-types.ts.
import type { components } from "./api-types";

export type S<K extends keyof components["schemas"]> = components["schemas"][K];
export type Usuario = S<"UserOut">;
export type Setup = S<"SetupOut">;
export type Decision = S<"EvaluateOut">;
export type Estado = "permitido" | "en_pausa" | "bloqueado" | "no_viable";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type FastApiDetail = string | { msg?: string; loc?: (string | number)[] }[] | undefined;

function mensaje(status: number, detail: FastApiDetail): string {
  if (typeof detail === "string") return detail;
  if (status === 422) return "Revisa los datos del formulario.";
  if (status === 401) return "Tu sesión terminó. Vuelve a iniciar sesión.";
  if (status >= 500) return "El servidor no responde bien. Inténtalo en un momento.";
  return `Error ${status}`;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  let r: Response;
  try {
    r = await fetch(`/api${path}`, {
      credentials: "same-origin",
      cache: "no-store",
      ...rest,
      headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
  } catch {
    throw new ApiError(0, "Sin conexión con el servidor.");
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => undefined);
  if (!r.ok) throw new ApiError(r.status, mensaje(r.status, data?.detail));
  return data as T;
}

/** Construye un query string ignorando valores vacíos. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
