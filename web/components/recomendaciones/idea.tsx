"use client";

import type { S } from "@/lib/api";
import { EstadoBadge } from "@/components/ui";
import { num, pct } from "@/lib/format";

export type Rec = S<"RecommendationOut">;

export const ESTADO_ESTRATEGIA: Record<string, string> = {
  habilitada: "Habilitada",
  observacion: "Solo observación",
  desactivada: "Desactivada",
};

type Escenario = { particion: string; n: number; win_rate: number; expectativa_r: number };

/** Texto del escenario histórico: probabilidad pasada, nunca certeza. */
export function Escenarios({ h }: { h: Rec["hist_stats"] }) {
  if (!h?.disponible) return <p className="text-sm text-tenue">Sin historial validado.</p>;
  const esc = (h.escenarios ?? []) as Escenario[];
  return (
    <div className="space-y-1 text-sm text-neutral-300">
      {esc.map((e) => (
        <p key={e.particion}>
          {e.particion === "reserva" ? "Reserva" : "En validación"}, {e.n} operaciones: ganó el{" "}
          {num(e.win_rate * 100, 0)} %, expectativa {num(e.expectativa_r, 2)} R.
        </p>
      ))}
      <p className="text-xs text-tenue">{(h.aviso as string) ?? "Es historia, no una predicción."}</p>
    </div>
  );
}

export function Cabecera({ r }: { r: Rec }) {
  return (
    <div className="flex items-start justify-between gap-2">
      <div className="min-w-0">
        <p className="truncate font-semibold">
          {r.symbol} · {r.side === "buy" ? "Compra" : "Venta"}
        </p>
        <p className="truncate text-sm text-tenue">
          {r.strategy_name}
          {r.strategy_status !== "habilitada" && ` · ${ESTADO_ESTRATEGIA[r.strategy_status] ?? r.strategy_status}`}
        </p>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        <EstadoBadge estado={r.decision} />
        <span className="text-xs text-tenue">{r.vigente ? "Vigente" : "Vencida"}</span>
      </div>
    </div>
  );
}

export function Cifras({ r }: { r: Rec }) {
  return (
    <dl className="num mt-3 grid grid-cols-3 gap-2 text-sm">
      {[
        ["Entrada", num(r.entry, 5)],
        ["SL", num(r.sl, 5)],
        ["TP", num(r.tp, 5)],
        ["Riesgo", r.risk_usd != null ? `$${num(r.risk_usd, 2)}` : "—"],
        ["Riesgo %", r.risk_pct != null ? pct(r.risk_pct) : "—"],
        ["R:R neto", r.rr_net != null ? num(r.rr_net, 2) : "—"],
      ].map(([k, v]) => (
        <div key={k}>
          <dt className="text-xs text-tenue">{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}
