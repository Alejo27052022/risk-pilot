"use client";

import { useState } from "react";
import { Aviso, Boton, Dato, EstadoBadge, Motivos, Tarjeta } from "@/components/ui";
import { api, ApiError, type Decision, type S } from "@/lib/api";
import { fecha, num, pct, usd } from "@/lib/format";

type Revision = S<"PlanReviewOut">;

export function Resultado({ d, simbolo }: { d: Decision; simbolo?: S<"SymbolOut"> }) {
  const [rev, setRev] = useState<Revision | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function revisar() {
    setCargando(true);
    setError(null);
    try {
      setRev(await api<Revision>("/ai/review-plan", { method: "POST", json: { plan_id: d.plan_id } }));
    } catch (e) {
      const err = e as ApiError;
      setError(err.status === 503 ? "El revisor IA no está configurado." : err.message);
    } finally {
      setCargando(false);
    }
  }

  const tono = d.status === "permitido" ? "ok" : d.status === "en_pausa" ? "pausa" : "bloq";
  return (
    <div className="space-y-4">
      <Tarjeta>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <EstadoBadge estado={d.status} grande />
          {d.rule_set_version != null && <span className="text-xs text-tenue">Reglas v{d.rule_set_version}</span>}
        </div>
        {d.status === "no_viable" && (
          <p className="mt-3 text-sm text-neutral-300">Con este capital no cabe ni el lote mínimo.</p>
        )}
        {d.status === "en_pausa" && d.paused_until && (
          <div className="mt-3">
            <Aviso tipo="pausa">En pausa hasta {fecha(d.paused_until)}</Aviso>
          </div>
        )}
        {d.reasons.length > 0 && (
          <div className="mt-3">
            <Motivos motivos={d.reasons} />
          </div>
        )}
        <div className="mt-4 grid grid-cols-2 gap-4">
          <Dato etiqueta="Riesgo" valor={usd(d.risk_usd)} tono={tono} pie={d.risk_pct != null ? pct(d.risk_pct) : undefined} />
          <Dato etiqueta="Beneficio neto" valor={usd(d.reward_usd)} />
          <Dato etiqueta="R:R neto" valor={d.rr_net != null ? num(d.rr_net, 2) : "—"} />
          <Dato etiqueta="Lote evaluado" valor={d.lot != null ? num(d.lot, 2) : "—"} pie={d.max_lot != null ? `Máximo: ${num(d.max_lot, 2)}` : undefined} />
        </div>
        {simbolo && (
          <p className="mt-3 text-xs text-tenue">
            Contrato {num(simbolo.contract_size, 4)} · spread {num(simbolo.spread, 4)} aparte del precio de gráfico.
          </p>
        )}
      </Tarjeta>

      <Tarjeta titulo="Revisión con IA">
        {!rev && (
          <>
            <p className="mb-3 text-sm text-tenue">Una segunda mirada a tu plan. No cambia la decisión del motor.</p>
            <Boton variante="secundario" bloque cargando={cargando} onClick={revisar}>
              Revisar con IA
            </Boton>
          </>
        )}
        {error && (
          <div className="mt-3">
            <Aviso tipo="info">{error}</Aviso>
          </div>
        )}
        {rev && (
          <div className="space-y-3 text-sm">
            <p className="text-neutral-200">{rev.veredicto}</p>
            {rev.puntos_a_revisar.length > 0 && (
              <div>
                <p className="mb-1 font-medium">Puntos a revisar</p>
                <ul className="list-disc space-y-1 pl-5 text-neutral-300">
                  {rev.puntos_a_revisar.map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </div>
            )}
            {rev.recordatorio_reglas.length > 0 && (
              <div>
                <p className="mb-1 font-medium">Recordatorio de tus reglas</p>
                <ul className="list-disc space-y-1 pl-5 text-tenue">
                  {rev.recordatorio_reglas.map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Tarjeta>
    </div>
  );
}
