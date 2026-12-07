"use client";

import { useCallback, useEffect, useState } from "react";
import { Pnl } from "@/components/diario/pnl";
import { Boton, Cargando, Encabezado, ErrorCaja, FilaEnlace, Selector, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, qs, type S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

type Entrada = S<"JournalOut">;
type Pagina = S<"JournalPage">;
const TAM = 20;
const CLAVE = "rp.cuenta";

export default function DiarioPage() {
  const errores = useApi<S<"MistakeOut">[]>("/journal/mistakes");
  const cuentas = useApi<S<"AccountOut">[]>("/accounts");
  const [sel, setSel] = useState<number | null>(null);
  const [items, setItems] = useState<Entrada[]>([]);
  const [total, setTotal] = useState(0);
  const [cargando, setCargando] = useState(true);
  const [mas, setMas] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const lista = cuentas.data ?? [];
  // Con más de una cuenta se filtra por la elegida (la misma que usa el inicio); con una sola, sin filtro.
  const activa = lista.length > 1 ? (lista.find((c) => c.id === sel) ?? lista[0]) : undefined;
  const cuentaId = activa?.id;
  const esperando = cuentas.cargando && !cuentas.data;

  useEffect(() => {
    const g = Number(localStorage.getItem(CLAVE));
    if (g) setSel(g);
  }, []);

  const cargar = useCallback(
    async (offset: number) => {
    offset === 0 ? setCargando(true) : setMas(true);
    try {
      const p = await api<Pagina>(`/journal${qs({ limit: TAM, offset, account_id: cuentaId })}`);
      setItems((a) => (offset === 0 ? p.items : [...a, ...p.items]));
      setTotal(p.total);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "Error inesperado"));
    } finally {
      setCargando(false);
      setMas(false);
    }
    },
    [cuentaId],
  );

  useEffect(() => {
    if (!esperando) cargar(0);
  }, [cargar, esperando]);

  function elegir(id: number) {
    setSel(id);
    localStorage.setItem(CLAVE, String(id));
  }

  return (
    <>
      <Encabezado titulo="Diario" subtitulo={total ? `${total} operaciones registradas` : undefined} />
      <div className="space-y-4">
        {activa && (
          <Selector
            label="Cuenta"
            value={String(activa.id)}
            onChange={(v) => elegir(Number(v))}
            opciones={lista.map((c) => ({
              valor: String(c.id),
              texto: `${c.broker} · ${c.login}${c.is_demo ? " (demo)" : ""}`,
            }))}
          />
        )}
        {errores.data && errores.data.length > 0 && (
          <Tarjeta titulo="Errores más repetidos">
            <ul className="flex flex-wrap gap-2">
              {errores.data.map((m) => (
                <li key={m.mistake} className="rounded-full border border-borde bg-panel-2 px-3 py-1 text-sm">
                  {m.mistake} <span className="num text-tenue">×{m.count}</span>
                </li>
              ))}
            </ul>
          </Tarjeta>
        )}
        {error && <ErrorCaja error={error} reintentar={() => cargar(items.length)} />}
        {cargando || esperando ? (
          <Cargando />
        ) : items.length === 0 && !error ? (
          <Vacio
            titulo="Tu diario está vacío"
            texto="Se llena solo cuando se cierran operaciones en la cuenta sincronizada. Luego podrás añadir el motivo, los errores y una captura."
          />
        ) : (
          <>
            <Tarjeta className="p-1">
              <ul>
                {items.map((e) => (
                  <li key={e.id}>
                    <FilaEnlace
                      href={`/diario/${e.id}`}
                      titulo={
                        <>
                          {e.symbol ?? "Operación"}{" "}
                          <span className="text-sm font-normal text-tenue">
                            {e.side === "buy" ? "Compra" : e.side === "sell" ? "Venta" : ""}
                          </span>
                        </>
                      }
                      detalle={
                        <>
                          {fecha(e.closed_at ?? e.created_at)}
                          {!e.reason.trim() && <span className="ml-2 text-pausa">● Pendiente de completar</span>}
                        </>
                      }
                      derecha={<Pnl v={e.pnl} />}
                    />
                  </li>
                ))}
              </ul>
            </Tarjeta>
            {items.length < total && (
              <Boton variante="secundario" bloque cargando={mas} onClick={() => cargar(items.length)}>
                Cargar más
              </Boton>
            )}
          </>
        )}
      </div>
    </>
  );
}
