"use client";

import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Cargando, Dato, ErrorCaja, EstadoBadge, Motivos, Segmentos, Tarjeta, Vacio } from "@/components/ui";
import { fecha, hora, num, pct, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { qs } from "@/lib/api";
import type { Dashboard, EstrategiaFila } from "./tipos";

const tono = (v: number) => (v > 0 ? "ok" : v < 0 ? "bloq" : undefined);
const signoTxt = (v: number) => (v > 0 ? "Ganancia" : v < 0 ? "Pérdida" : "Sin cambio");

function EstadoDia({ d }: { d: Dashboard }) {
  const { day } = d;
  const motivos = day.reasons.map((m, i) => ({ code: String(i), message: m }));
  return (
    <Tarjeta className="space-y-3">
      <p className="text-sm text-tenue">Estado del día</p>
      <EstadoBadge estado={day.status} grande />
      <Motivos motivos={motivos} />
      {day.status === "en_pausa" && day.paused_until && (
        <p className="text-sm text-pausa">Pausa hasta las {hora(day.paused_until, day.timezone)}.</p>
      )}
      <p className="text-base">
        Te quedan <b className="num">{day.trades_remaining}</b> de <b className="num">{day.trades_limit}</b> operaciones.
      </p>
      <p className="text-sm text-tenue">
        Límite de pérdida diaria: {pct(day.daily_loss_limit_pct)}
        {day.profile ? ` · Perfil: ${day.profile}` : ""}
      </p>
    </Tarjeta>
  );
}

function Periodos({ d }: { d: Dashboard }) {
  const items = [
    ["Hoy", d.pnl.day],
    ["Semana", d.pnl.week],
    ["Mes", d.pnl.month],
  ] as const;
  return (
    <Tarjeta titulo="Resultado">
      <div className="grid grid-cols-3 gap-3">
        {items.map(([e, v]) => (
          <Dato key={e} etiqueta={e} valor={usd(v, true)} tono={tono(v)} pie={signoTxt(v)} />
        ))}
      </div>
    </Tarjeta>
  );
}

function Curva({ d, dias, setDias }: { d: Dashboard; dias: number; setDias: (n: number) => void }) {
  const datos = d.balance_curve.map((p) => ({ t: new Date(p.at).getTime(), balance: p.balance, equity: p.equity }));
  return (
    <Tarjeta titulo="Curva de balance" accion={<span className="num text-sm">{usd(d.balance)}</span>}>
      <div className="mb-3">
        <Segmentos
          label="Periodo"
          value={String(dias)}
          onChange={(v) => setDias(Number(v))}
          opciones={[
            { valor: "7", texto: "7 días" },
            { valor: "30", texto: "30 días" },
            { valor: "90", texto: "90 días" },
          ]}
        />
      </div>
      {datos.length < 2 ? (
        <Vacio titulo="Aún no hay curva" texto="Se dibuja con las fotos de balance de cada sincronización." />
      ) : (
        <div className="h-48 w-full" role="img" aria-label="Curva de balance y equity">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={datos} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--color-borde)" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="t"
                type="number"
                scale="time"
                domain={["dataMin", "dataMax"]}
                tickFormatter={(t) => fecha(new Date(t), undefined, false)}
                tick={{ fill: "var(--color-tenue)", fontSize: 11 }}
                tickCount={4}
                stroke="var(--color-borde)"
              />
              <YAxis
                domain={["auto", "auto"]}
                width={52}
                tickFormatter={(v) => num(v, 0)}
                tick={{ fill: "var(--color-tenue)", fontSize: 11 }}
                stroke="var(--color-borde)"
              />
              <Tooltip
                contentStyle={{ background: "var(--color-panel-2)", border: "1px solid var(--color-borde)", borderRadius: 12 }}
                labelFormatter={(t) => fecha(new Date(Number(t)))}
                formatter={(v, n) => [usd(Number(v)), n === "balance" ? "Balance" : "Equity"]}
              />
              <Area type="monotone" dataKey="equity" stroke="var(--color-info)" fill="var(--color-info)" fillOpacity={0.08} strokeWidth={1.5} />
              <Area type="monotone" dataKey="balance" stroke="var(--color-ok)" fill="var(--color-ok)" fillOpacity={0.15} strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
      <p className="mt-2 text-xs text-tenue">
        <span className="text-ok">■</span> Balance · <span className="text-info">■</span> Equity
      </p>
    </Tarjeta>
  );
}

function Errores({ d }: { d: Dashboard }) {
  return (
    <Tarjeta titulo="Errores más repetidos">
      {d.mistakes.length === 0 ? (
        <p className="text-sm text-tenue">Todavía no has etiquetado errores en el diario.</p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {d.mistakes.map((m) => (
            <li key={m.mistake} className="rounded-full border border-borde bg-panel-2 px-3 py-1 text-sm">
              {m.mistake} <span className="num text-tenue">×{m.count}</span>
            </li>
          ))}
        </ul>
      )}
    </Tarjeta>
  );
}

function bt(e: EstrategiaFila): string {
  const v = e.backtest.filter((b) => b.expectancy_r !== null);
  if (!v.length) return "sin validar";
  const n = v.reduce((s, b) => s + b.n_trades, 0);
  const media = n > 0 ? v.reduce((s, b) => s + (b.expectancy_r as number) * b.n_trades, 0) / n : 0;
  return `${num(media, 2)} R (${n})`;
}

function Estrategias({ d }: { d: Dashboard }) {
  return (
    <Tarjeta titulo="Expectativa real vs backtest">
      {d.strategies.length === 0 ? (
        <p className="text-sm text-tenue">Aún no hay operaciones cerradas.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-tenue">
              <tr>
                <th className="py-1 pr-2 font-medium">Estrategia</th>
                <th className="py-1 pr-2 text-right font-medium">Ops</th>
                <th className="py-1 pr-2 text-right font-medium">Real</th>
                <th className="py-1 text-right font-medium">Backtest</th>
              </tr>
            </thead>
            <tbody>
              {d.strategies.map((e) => (
                <tr key={e.strategy} className="border-t border-borde">
                  <td className="py-2 pr-2">{e.strategy}</td>
                  <td className="num py-2 pr-2 text-right">{e.n_trades}</td>
                  <td className="num py-2 pr-2 text-right">{e.expectancy_r === null ? "—" : `${num(e.expectancy_r, 2)} R`}</td>
                  <td className="num py-2 text-right text-tenue">{bt(e)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-tenue">Backtest fuera de muestra. Es observación, no una promesa.</p>
    </Tarjeta>
  );
}

export function PanelCuenta({ cuentaId }: { cuentaId: number }) {
  const [dias, setDias] = useState(30);
  const { data, error, cargando, recargar } = useApi<Dashboard>(
    `/dashboard${qs({ account_id: cuentaId, curve_days: dias })}`,
  );
  if (error) return <ErrorCaja error={error} reintentar={recargar} />;
  if (!data) return cargando ? <Cargando /> : null;
  return (
    <div className="space-y-4">
      <EstadoDia d={data} />
      <Periodos d={data} />
      <Curva d={data} dias={dias} setDias={setDias} />
      <Errores d={data} />
      <Estrategias d={data} />
    </div>
  );
}
