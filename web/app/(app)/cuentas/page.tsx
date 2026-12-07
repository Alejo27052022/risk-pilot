"use client";

import { useState } from "react";
import { AltaCuenta } from "@/components/cuentas/alta";
import { Aviso, Boton, Cargando, Dato, Encabezado, ErrorCaja, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, type S } from "@/lib/api";
import { fecha, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export default function CuentasPage() {
  const { data, error, cargando, recargar } = useApi<S<"AccountOut">[]>("/accounts");
  const [confirmar, setConfirmar] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [borrando, setBorrando] = useState(false);

  async function eliminar(id: number) {
    setBorrando(true);
    setErr(null);
    try {
      await api(`/accounts/${id}`, { method: "DELETE" });
      setConfirmar(null);
      await recargar();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Error inesperado.");
    } finally {
      setBorrando(false);
    }
  }

  return (
    <>
      <Encabezado titulo="Cuentas MT5" atras="/mas" subtitulo="Solo lectura" />
      <div className="space-y-4">
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {err && <Aviso tipo="bloq">{err}</Aviso>}
        {data?.length === 0 && <Vacio titulo="Sin cuentas" texto="Añade una cuenta para que el puente pueda sincronizarla." />}
        {data?.map((a) => (
          <Tarjeta key={a.id}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold capitalize">
                  {a.broker} <span className="num">{a.login}</span>
                </p>
                <p className="truncate text-sm text-tenue">{a.server}</p>
              </div>
              <span
                className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                  a.is_demo ? "border-info/30 bg-info-bg text-info" : "border-pausa/30 bg-pausa-bg text-pausa"
                }`}
              >
                {a.is_demo ? "Demo" : "Real"}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <Dato etiqueta="Balance" valor={a.balance != null ? usd(a.balance) : "—"} />
              <Dato etiqueta="Equity" valor={a.equity != null ? usd(a.equity) : "—"} />
            </div>
            <p className="mt-2 text-sm text-tenue">
              Última sincronización: {a.last_sync_at ? fecha(a.last_sync_at) : "nunca"} · Contraseña{" "}
              {a.has_password ? "guardada ✓" : "no guardada"}
            </p>
            <div className="mt-3">
              {confirmar === a.id ? (
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span>¿Eliminar esta cuenta y sus datos?</span>
                  <Boton variante="peligro" cargando={borrando} onClick={() => eliminar(a.id)}>
                    Sí, eliminar
                  </Boton>
                  <Boton variante="fantasma" onClick={() => setConfirmar(null)}>
                    No
                  </Boton>
                </div>
              ) : (
                <Boton variante="fantasma" onClick={() => setConfirmar(a.id)}>
                  Eliminar
                </Boton>
              )}
            </div>
          </Tarjeta>
        ))}

        <AltaCuenta alCrear={recargar} />

        <Tarjeta titulo="Conectar el puente">
          <ol className="list-decimal space-y-2 pl-5 text-sm text-neutral-300">
            <li>
              En el servidor, crea un token para el puente con <code className="rounded bg-panel-2 px-1">riesgo-api create-token</code>.
            </li>
            <li>
              En el <code className="rounded bg-panel-2 px-1">.env</code> del puente define MT5_LOGIN, MT5_SERVER y
              MT5_PASSWORD (la de inversor), más el token.
            </li>
            <li>
              Con MT5 abierto en tu PC, ejecuta <code className="rounded bg-panel-2 px-1">riesgo-bridge</code>. La
              sincronización aparecerá arriba.
            </li>
          </ol>
        </Tarjeta>
      </div>
    </>
  );
}
