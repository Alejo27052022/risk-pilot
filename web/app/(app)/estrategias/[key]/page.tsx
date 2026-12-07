"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { EstadoEstrategia } from "@/components/estrategias/estado";
import { Cargando, Encabezado, ErrorCaja, Segmentos, Tarjeta, Vacio } from "@/components/ui";
import type { S } from "@/lib/api";
import { num } from "@/lib/format";
import { useApi } from "@/lib/use-api";

type Bt = S<"BacktestOut">;
const PARTICIONES = ["exploracion", "validacion", "reserva"];
const NOMBRE: Record<string, string> = { exploracion: "Exploración", validacion: "Validación", reserva: "Reserva" };
type M = Record<string, number | null | undefined>;

function Fila({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-2 py-1 text-sm">
      <dt className="text-tenue">{k}</dt>
      <dd className="num">{v}</dd>
    </div>
  );
}

function Metricas({ b }: { b: Bt }) {
  const r = (b.metrics?.r ?? {}) as M;
  const u = (b.metrics?.usd ?? {}) as M;
  const wr = u.win_rate ?? r.acierto;
  return (
    <>
      <dl className="divide-y divide-borde">
        <Fila k="Operaciones" v={String(b.n_trades)} />
        <Fila k="Aciertos" v={wr != null ? `${num(wr * 100, 1)} %` : "—"} />
        <Fila k="Expectativa" v={`${num(r.r_medio, 2)} R · ${num(u.expectativa_usd, 2)} USD`} />
        <Fila k="Factor de beneficio" v={num(u.factor_beneficio ?? r.factor_beneficio, 2)} />
        <Fila k="Caída máxima" v={`${num(r.max_caida_r, 1)} R · ${num(u.max_caida_usd, 2)} USD`} />
        <Fila k="Racha perdedora" v={String(u.racha_perdedora ?? r.racha_perdedora ?? "—")} />
      </dl>
      {b.ruin.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 text-xs text-tenue">Probabilidad de ruina según capital (simulación, no pronóstico)</p>
          {b.ruin.map((q) => {
            const p = Math.min(100, q.p_ruin * 100);
            return (
              <div key={q.capital} className="mb-1.5">
                <div className="flex justify-between text-xs">
                  <span>{num(q.capital, 0)} USD</span>
                  <span className="num">{num(p, 1)} %</span>
                </div>
                <div
                  role="progressbar"
                  aria-valuenow={p}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`Ruina con ${q.capital} USD`}
                  className="h-2 overflow-hidden rounded-full bg-panel-2"
                >
                  <div className="h-full bg-bloq" style={{ width: `${Math.max(p, 1)}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}

export default function EstrategiaDetallePage() {
  const { key } = useParams<{ key: string }>();
  const { data: s, error, cargando, recargar } = useApi<S<"StrategyOut">>(`/strategies/${key}`);
  const [costo, setCosto] = useState("exness");

  const costos = s ? [...new Set(s.backtests.map((b) => b.cost_scenario))] : [];
  const actual = costos.includes(costo) ? costo : (costos[0] ?? "");
  const porSimbolo = s ? s.symbols.map((sym) => [sym, s.backtests.filter((b) => b.symbol === sym && b.cost_scenario === actual)] as const) : [];

  return (
    <>
      <Encabezado titulo={s?.name ?? "Estrategia"} atras="/estrategias" subtitulo={s ? `${s.key} · ${s.timeframe}` : undefined} />
      {error && <ErrorCaja error={error} reintentar={recargar} />}
      {cargando && !s && <Cargando />}
      {s && (
        <div className="space-y-4">
          <Tarjeta>
            <EstadoEstrategia estado={s.status} />
            <p className="mt-2 text-sm text-neutral-300">{s.status_reason}</p>
            {s.hypothesis && <p className="mt-2 text-sm text-tenue">Hipótesis: {s.hypothesis}</p>}
          </Tarjeta>
          <p className="text-xs text-tenue">
            Exploración: donde se diseñó la estrategia (puede estar sobreajustada). Validación y reserva son datos no vistos y
            se abren una sola vez: son las que cuentan.
          </p>
          {costos.length > 1 && (
            <Segmentos label="Escenario de costos" value={actual} onChange={setCosto} opciones={costos.map((c) => ({ valor: c, texto: c }))} />
          )}
          {s.backtests.length === 0 && <Vacio titulo="Sin backtests todavía." />}
          {porSimbolo.map(([sym, bts]) => (
            <div key={sym} className="space-y-3">
              <h2 className="text-lg font-semibold">{sym}</h2>
              {PARTICIONES.map((p) => {
                const b = bts.find((x) => x.partition === p);
                return (
                  <Tarjeta key={p} titulo={NOMBRE[p]}>
                    {b && b.n_trades > 0 ? <Metricas b={b} /> : <p className="text-sm text-tenue">{b ? "Sin operaciones." : "Aún sin abrir."}</p>}
                  </Tarjeta>
                );
              })}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
