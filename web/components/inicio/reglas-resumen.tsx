"use client";

import { Cargando, Dato, ErrorCaja, Tarjeta } from "@/components/ui";
import { fecha, pct, num } from "@/lib/format";
import type { S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const v = (o: Record<string, unknown>, k: string): number | null => (typeof o[k] === "number" ? (o[k] as number) : null);

export function ReglasResumen() {
  const { data, error, cargando, recargar } = useApi<S<"RulesOut">>("/config/rules");
  if (error) return <ErrorCaja error={error} reintentar={recargar} />;
  if (!data) return cargando ? <Cargando filas={1} /> : null;
  const x = data.current.values;
  return (
    <Tarjeta titulo={`Tus reglas vigentes (v${data.current.version})`}>
      <div className="grid grid-cols-2 gap-4">
        <Dato etiqueta="Riesgo máx. por operación" valor={v(x, "max_risk_pct") === null ? "—" : pct(v(x, "max_risk_pct"))} />
        <Dato etiqueta="Pérdida diaria máx." valor={v(x, "daily_loss_pct") === null ? "—" : pct(v(x, "daily_loss_pct"))} />
        <Dato etiqueta="Operaciones por día" valor={v(x, "max_trades_day") ?? "—"} />
        <Dato etiqueta="R:R mínimo" valor={v(x, "min_rr") === null ? "—" : num(v(x, "min_rr"), 2)} />
      </div>
      {data.next && (
        <p className="mt-3 rounded-xl bg-pausa-bg px-3 py-2 text-sm text-amber-200">
          Hay una versión pendiente (v{data.next.version}) que entra en vigor el {fecha(data.next.effective_from)}.
        </p>
      )}
    </Tarjeta>
  );
}
