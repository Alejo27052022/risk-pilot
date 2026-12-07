"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  aNumero,
  Aviso,
  Boton,
  CampoNumero,
  Cargando,
  Encabezado,
  ErrorCaja,
  Segmentos,
  Selector,
  Tarjeta,
} from "@/components/ui";
import { api, ApiError, type Decision, type S } from "@/lib/api";
import { num, usd } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { Resultado } from "./resultado";

const CLAVE = "rp-calculadora";
const EMOCIONES = [
  { v: "revancha", t: "Revancha" },
  { v: "fomo", t: "FOMO" },
  { v: "aburrimiento", t: "Aburrimiento" },
  { v: "exceso_confianza", t: "Exceso de confianza" },
];

type Form = {
  symbol: string;
  side: "buy" | "sell";
  entry: string;
  sl: string;
  tp: string;
  lot: string;
  origen: string; // "manual" o id de cuenta
  balance: string;
  trades: string;
  pnl: string;
  perdidas: string;
  emociones: string[];
};
const VACIO: Form = {
  symbol: "", side: "buy", entry: "", sl: "", tp: "", lot: "", origen: "manual",
  balance: "", trades: "", pnl: "", perdidas: "", emociones: [],
};

export function Calculadora() {
  const params = useSearchParams();
  const simbolos = useApi<S<"SymbolOut">[]>("/symbols");
  const cuentas = useApi<S<"AccountOut">[]>("/accounts");
  const checklist = useApi<S<"ChecklistOut">[]>("/psychology/checklist");

  const [f, setF] = useState<Form>(VACIO);
  const [marcas, setMarcas] = useState<Record<number, boolean>>({});
  const [errores, setErrores] = useState<Record<string, string>>({});
  const [enviando, setEnviando] = useState(false);
  const [errApi, setErrApi] = useState<string | null>(null);
  const [dec, setDec] = useState<Decision | null>(null);
  const resRef = useRef<HTMLDivElement>(null);
  const listo = useRef(false);

  // Restaura sessionStorage y luego aplica los query params (tienen prioridad).
  useEffect(() => {
    let g: Form = VACIO;
    try {
      const raw = sessionStorage.getItem(CLAVE);
      if (raw) g = { ...VACIO, ...JSON.parse(raw) };
    } catch {}
    const q = (k: string) => params.get(k);
    if (q("symbol")) g = { ...g, symbol: q("symbol")!.toUpperCase() };
    if (q("side") === "buy" || q("side") === "sell") g = { ...g, side: q("side") as "buy" | "sell" };
    for (const k of ["entry", "sl", "tp"] as const) if (q(k)) g = { ...g, [k]: q(k)! };
    setF(g);
    listo.current = true;
  }, [params]);

  useEffect(() => {
    if (listo.current) sessionStorage.setItem(CLAVE, JSON.stringify(f));
  }, [f]);

  // Símbolo por defecto cuando llega la lista.
  useEffect(() => {
    if (simbolos.data?.length && !simbolos.data.some((s) => s.code === f.symbol))
      setF((p) => ({ ...p, symbol: simbolos.data![0].code }));
  }, [simbolos.data, f.symbol]);

  // Cuenta sincronizada por defecto si hay una y aún no se eligió nada.
  useEffect(() => {
    if (!cuentas.data) return;
    const ok = f.origen === "manual" || cuentas.data.some((c) => String(c.id) === f.origen);
    if (!ok) setF((p) => ({ ...p, origen: cuentas.data![0] ? String(cuentas.data![0].id) : "manual" }));
  }, [cuentas.data, f.origen]);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((p) => ({ ...p, [k]: v }));
  const simbolo = useMemo(() => simbolos.data?.find((s) => s.code === f.symbol), [simbolos.data, f.symbol]);
  const items = checklist.data?.filter((i) => i.active) ?? [];

  async function evaluar(e: React.FormEvent) {
    e.preventDefault();
    const er: Record<string, string> = {};
    const entry = aNumero(f.entry), sl = aNumero(f.sl), tp = aNumero(f.tp), lot = aNumero(f.lot);
    if (entry === null || entry <= 0) er.entry = "Escribe el precio de entrada.";
    if (sl === null || sl <= 0) er.sl = "Escribe el stop loss.";
    if (tp === null || tp <= 0) er.tp = "Escribe el take profit.";
    if (f.lot.trim() !== "" && (lot === null || lot <= 0)) er.lot = "Lote no válido.";
    const manual = f.origen === "manual" || f.origen === "";
    const balance = aNumero(f.balance);
    if (manual && (balance === null || balance <= 0)) er.balance = "Escribe tu balance.";
    for (const k of ["trades", "perdidas"] as const)
      if (f[k].trim() !== "" && (aNumero(f[k]) === null || aNumero(f[k])! < 0)) er[k] = "Número no válido.";
    if (f.pnl.trim() !== "" && aNumero(f.pnl) === null) er.pnl = "Número no válido.";
    setErrores(er);
    if (Object.keys(er).length) return;

    setEnviando(true);
    setErrApi(null);
    try {
      const body = {
        plan: { symbol: f.symbol, side: f.side, entry, sl, tp, lot, emotion_tags: f.emociones },
        ...(manual
          ? {
              manual: {
                balance,
                trades_today: aNumero(f.trades) ?? 0,
                realized_pnl_today: aNumero(f.pnl) ?? 0,
                consecutive_losses: aNumero(f.perdidas) ?? 0,
              },
            }
          : { account_id: Number(f.origen) }),
        checklist: items.map((i) => ({ item_id: i.id, checked: !!marcas[i.id] })),
      };
      setDec(await api<Decision>("/risk/evaluate", { method: "POST", json: body }));
      setTimeout(() => resRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (x) {
      setDec(null);
      setErrApi((x as ApiError).message);
    } finally {
      setEnviando(false);
    }
  }

  if (simbolos.cargando || cuentas.cargando || checklist.cargando) return <Cargando />;
  if (simbolos.error) return <ErrorCaja error={simbolos.error} reintentar={simbolos.recargar} />;

  return (
    <>
      <Encabezado titulo="Calculadora" subtitulo="Planea la operación y deja que el motor decida." />
      <form onSubmit={evaluar} className="space-y-4" noValidate>
        <Tarjeta titulo="Operación">
          <div className="space-y-4">
            <Selector
              label="Símbolo"
              value={f.symbol}
              onChange={(v) => set("symbol", v)}
              opciones={(simbolos.data ?? []).map((s) => ({ valor: s.code, texto: s.code }))}
            />
            {simbolo && (
              <p className="-mt-2 text-xs text-tenue">
                Spread {num(simbolo.spread, 4)} · contrato {num(simbolo.contract_size, 4)} · lote mín.{" "}
                {num(simbolo.min_lot, 4)} · paso {num(simbolo.lot_step, 4)} · comisión {usd(simbolo.commission_per_lot)}/lote
              </p>
            )}
            <Segmentos
              label="Dirección"
              value={f.side}
              onChange={(v) => set("side", v)}
              opciones={[
                { valor: "buy", texto: "Compra", tono: "ok" },
                { valor: "sell", texto: "Venta", tono: "bloq" },
              ]}
            />
            <CampoNumero label="Entrada" value={f.entry} onChange={(v) => set("entry", v)} error={errores.entry} ayuda="Precio de gráfico (Bid). El spread se suma aparte." />
            <CampoNumero label="Stop loss" value={f.sl} onChange={(v) => set("sl", v)} error={errores.sl} />
            <CampoNumero label="Take profit" value={f.tp} onChange={(v) => set("tp", v)} error={errores.tp} />
            <CampoNumero label="Lote (opcional)" value={f.lot} onChange={(v) => set("lot", v)} error={errores.lot} ayuda="Vacío = el motor sugiere el máximo." />
          </div>
        </Tarjeta>

        <Tarjeta titulo="Cuenta">
          <div className="space-y-4">
            <Selector
              label="Origen del balance"
              value={f.origen}
              onChange={(v) => set("origen", v)}
              opciones={[
                ...(cuentas.data ?? []).map((c) => ({
                  valor: String(c.id),
                  texto: `${c.broker} ${c.login}${c.is_demo ? " (demo)" : ""}${c.balance != null ? ` · ${usd(c.balance)}` : ""}`,
                })),
                { valor: "manual", texto: "Balance manual" },
              ]}
            />
            {f.origen === "manual" && (
              <>
                <CampoNumero label="Balance" sufijo="USD" value={f.balance} onChange={(v) => set("balance", v)} error={errores.balance} />
                <details className="rounded-xl border border-borde px-3 py-2">
                  <summary className="flex min-h-11 cursor-pointer items-center text-sm text-tenue">Datos del día (opcional)</summary>
                  <div className="space-y-4 pb-2 pt-2">
                    <CampoNumero label="Operaciones hoy" value={f.trades} onChange={(v) => set("trades", v)} error={errores.trades} />
                    <CampoNumero label="P&L de hoy" sufijo="USD" value={f.pnl} onChange={(v) => set("pnl", v)} error={errores.pnl} />
                    <CampoNumero label="Pérdidas seguidas" value={f.perdidas} onChange={(v) => set("perdidas", v)} error={errores.perdidas} />
                  </div>
                </details>
              </>
            )}
          </div>
        </Tarjeta>

        {items.length > 0 && (
          <Tarjeta titulo="Checklist">
            <ul className="space-y-1">
              {items.map((i) => (
                <li key={i.id}>
                  <label className="flex min-h-11 cursor-pointer items-start gap-3 py-2 text-sm">
                    <input
                      type="checkbox"
                      className="mt-0.5 size-5 accent-[var(--color-acento)]"
                      checked={!!marcas[i.id]}
                      onChange={(e) => setMarcas((p) => ({ ...p, [i.id]: e.target.checked }))}
                    />
                    <span>
                      {i.text} {i.required && <span className="text-xs text-tenue">(obligatorio)</span>}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </Tarjeta>
        )}

        <Tarjeta titulo="¿Cómo te sientes? (opcional)">
          <div className="flex flex-wrap gap-2">
            {EMOCIONES.map((m) => {
              const on = f.emociones.includes(m.v);
              return (
                <button
                  key={m.v}
                  type="button"
                  aria-pressed={on}
                  onClick={() => set("emociones", on ? f.emociones.filter((x) => x !== m.v) : [...f.emociones, m.v])}
                  className={`h-11 rounded-full border px-4 text-sm ${on ? "border-pausa bg-pausa-bg text-pausa" : "border-borde bg-panel-2 text-tenue"}`}
                >
                  {on ? "✓ " : ""}
                  {m.t}
                </button>
              );
            })}
          </div>
        </Tarjeta>

        {errApi && <Aviso tipo="bloq">{errApi}</Aviso>}
        <Boton type="submit" bloque cargando={enviando}>
          Evaluar plan
        </Boton>
        <p className="text-center text-xs text-tenue">Si un plan sale Bloqueado, no lo operes. El motor manda.</p>
      </form>

      {dec && (
        <div ref={resRef} className="mt-6 scroll-mt-4">
          <Resultado d={dec} simbolo={simbolo} />
        </div>
      )}
    </>
  );
}
