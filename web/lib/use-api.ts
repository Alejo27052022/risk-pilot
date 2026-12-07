"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";

/** GET con estado de carga/error y recarga. Un 401 cierra la sesión y lleva al login. `path=null` no pide nada. */
export function useApi<T>(path: string | null) {
  const router = useRouter();
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<ApiError | null>(null);
  const [cargando, setCargando] = useState(path !== null);
  const vivo = useRef(true);

  const cargar = useCallback(async () => {
    if (path === null) return;
    setCargando(true);
    try {
      const d = await api<T>(path);
      if (vivo.current) {
        setData(d);
        setError(null);
      }
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, "Error inesperado");
      if (err.status === 401) {
        await api("/auth/logout", { method: "POST" }).catch(() => {});
        router.replace("/login");
        return;
      }
      if (vivo.current) setError(err);
    } finally {
      if (vivo.current) setCargando(false);
    }
  }, [path, router]);

  useEffect(() => {
    vivo.current = true;
    cargar();
    return () => {
      vivo.current = false;
    };
  }, [cargar]);

  return { data, error, cargando, recargar: cargar, setData };
}
