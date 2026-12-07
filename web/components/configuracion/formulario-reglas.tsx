"use client";

import { useState } from "react";
import { aNumero, Aviso, Boton, Campo, CampoNumero, Interruptor, Selector, Tarjeta } from "@/components/ui";
import { api, ApiError, type S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { EMOCIONES, ETIQUETAS, IMPACTOS, nEnt, TIPOS, ZONAS, type Perfil, type Reglas, type Tipo } from "./reglas";

type PerfilF = { name: string; min: string; max: string; ops: string; riesgo: string; tipos: Tipo[] };

const s = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(v).replace(".", ","));

function aForm(r: Reglas) {
  return {
    ops: s(r.max_trades_day),
    opsCorto: s(r.max_trades_day_short_mode),
    perdida: s(r.daily_loss_pct),
    riesgo: s(r.max_risk_pct),
    rr: s(r.min_rr),
    sl: r.require_sl,
    checklist: r.require_checklist,
    pausa: s(r.pause_after_loss_min),
    racha: s(r.stop_day_consecutive_losses),
    emociones: r.stop_day_emotion_tags,
    expira: r.require_pending_expiration,
    noticiasMin: s(r.news_block_min),
    impactos: r.news_impacts,
    sinCal: r.news_fail_closed,
    zona: r.timezone,
    loosen: r.loosen_next_day,
    perfiles: (r.profiles ?? []).map(
      (p): PerfilF => ({
        name: p.name,
        min: s(p.min_balance),
        max: s(p.max_balance),
        ops: s(p.max_trades_day),
        riesgo: s(p.max_risk_pct),
        tipos: p.allowed_kinds as Tipo[],
      }),
    ),
  };
}
type Form = ReturnType<typeof aForm>;

function alternar<T>(lista: T[], v: T): T[] {
  return lista.includes(v) ? lista.filter((x) => x !== v) : [...lista, v];
}

function Chips<T extends string>({
  legend,
  opciones,
  valor,
  onChange,
}: {
  legend: string;
  opciones: { valor: T; texto: string }[];
  valor: T[];
  onChange: (v: T[]) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium text-neutral-300">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {opciones.map((o) => {
          const on = valor.includes(o.valor);
          return (
            <button
              key={o.valor}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(alternar(valor, o.valor))}
              className={`min-h-11 rounded-xl border px-3 text-sm font-medium transition ${
                on ? "border-acento bg-panel-2 text-neutral-100" : "border-borde bg-panel-2 text-tenue"
              }`}
            >
              <span aria-hidden>{on ? "✓ " : ""}</span>
              {o.texto}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function FormularioReglas({ inicial, alGuardar }: { inicial: Reglas; alGuardar: () => void }) {
  const [f, setF] = useState<Form>(() => aForm(inicial));
  const [nota, setNota] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rutas, setRutas] = useState<Record<string, string>>({});
  const [resultado, setResultado] = useState<string | null>(null);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((x) => ({ ...x, [k]: v }));
  const setPerfil = (i: number, p: Partial<PerfilF>) =>
    set(
      "perfiles",
      f.perfiles.map((x, j) => (j === i ? { ...x, ...p } : x)),
    );

  /** Error 422 de un campo global (`values.<campo>`) o de un perfil (`values.profiles.<i>.<campo>`). */
  const er = (k: string) => rutas[`values.${k}`];
  const erP = (i: number, k: string) => rutas[`values.profiles.${i}.${k}`];

  async function guardar(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setRutas({});
    setResultado(null);
    const nums = [f.ops, f.opsCorto, f.perdida, f.riesgo, f.rr, f.pausa, f.racha, f.noticiasMin];
    if (nums.some((n) => aNumero(n) === null)) return setError("Completa todos los números de límites, disciplina y noticias.");
    const perfiles: Perfil[] = [];
    for (const p of f.perfiles) {
      const min = aNumero(p.min);
      const ops = nEnt(p.ops);
      const rg = aNumero(p.riesgo);
      if (!p.name.trim() || min === null || ops === null || rg === null)
        return setError("Cada perfil necesita nombre, balance mínimo, operaciones por día y riesgo máximo.");
      if (p.tipos.length === 0) return setError(`El perfil «${p.name}» necesita al menos un tipo permitido.`);
      perfiles.push({
        name: p.name.trim(),
        min_balance: min,
        max_balance: aNumero(p.max),
        max_trades_day: ops,
        max_risk_pct: rg,
        allowed_kinds: p.tipos,
      });
    }
    const values: Reglas = {
      max_trades_day: nEnt(f.ops)!,
      max_trades_day_short_mode: nEnt(f.opsCorto)!,
      daily_loss_pct: aNumero(f.perdida)!,
      max_risk_pct: aNumero(f.riesgo)!,
      min_rr: aNumero(f.rr)!,
      require_sl: f.sl,
      pause_after_loss_min: nEnt(f.pausa)!,
      news_block_min: nEnt(f.noticiasMin)!,
      news_impacts: f.impactos,
      news_fail_closed: f.sinCal,
      stop_day_consecutive_losses: nEnt(f.racha)!,
      stop_day_emotion_tags: f.emociones,
      require_checklist: f.checklist,
      require_pending_expiration: f.expira,
      loosen_next_day: f.loosen,
      timezone: f.zona,
      profiles: perfiles,
    };
    setGuardando(true);
    try {
      const r = await api<S<"RulesChangeOut">>("/config/rules", { method: "PUT", json: { values, note: nota } });
      setResultado(
        r.immediate
          ? `Aplicado ahora (versión ${r.version}).`
          : `Programado para ${fecha(r.effective_from)}: relajaste ${r.loosened.join(", ") || "reglas"}.`,
      );
      setNota("");
      alGuardar();
    } catch (err) {
      if (err instanceof ApiError && err.status === 422 && Object.keys(err.rutas).length) {
        setRutas(err.rutas);
        const nombres = Object.keys(err.rutas).map((r) => {
          const p = r.split(".");
          const campo = p[p.length - 1];
          if (p.includes("profiles") && p.length > p.indexOf("profiles") + 1 && !Number.isNaN(Number(p[p.indexOf("profiles") + 1])))
            return `Perfil ${Number(p[p.indexOf("profiles") + 1]) + 1}`;
          return ETIQUETAS[campo] ?? err.rutas[r];
        });
        setError(`Revisa: ${[...new Set(nombres)].join(", ")}.`);
      } else setError(err instanceof ApiError ? err.message : "Error inesperado.");
    } finally {
      setGuardando(false);
    }
  }

  return (
    <form onSubmit={guardar} className="space-y-4" noValidate>
      <Tarjeta titulo="Límites">
        <div className="space-y-3">
          <CampoNumero label="Operaciones por día" value={f.ops} error={er("max_trades_day")} onChange={(v) => set("ops", v)} />
          <CampoNumero label="Operaciones por día en modo TP/SL corto" value={f.opsCorto} error={er("max_trades_day_short_mode")} onChange={(v) => set("opsCorto", v)} />
          <CampoNumero label="Pérdida diaria máxima" sufijo="%" value={f.perdida} error={er("daily_loss_pct")} onChange={(v) => set("perdida", v)} />
          <CampoNumero label="Riesgo máximo por operación" sufijo="%" value={f.riesgo} error={er("max_risk_pct")} onChange={(v) => set("riesgo", v)} />
          <CampoNumero label="R:R mínimo" value={f.rr} error={er("min_rr")} onChange={(v) => set("rr", v)} />
        </div>
      </Tarjeta>

      <Tarjeta titulo="Disciplina">
        <div className="space-y-3">
          <Interruptor label="SL obligatorio" checked={f.sl} onChange={(v) => set("sl", v)} />
          <Interruptor label="Checklist obligatorio" checked={f.checklist} onChange={(v) => set("checklist", v)} />
          <Interruptor
            label="Expiración obligatoria en pendientes"
            checked={f.expira}
            onChange={(v) => set("expira", v)}
          />
          <CampoNumero label="Pausa tras una pérdida" sufijo="min" value={f.pausa} error={er("pause_after_loss_min")} onChange={(v) => set("pausa", v)} />
          <CampoNumero label="Pérdidas seguidas para parar el día" value={f.racha} error={er("stop_day_consecutive_losses")} onChange={(v) => set("racha", v)} />
          <Chips legend="Emociones que paran el día" opciones={EMOCIONES} valor={f.emociones} onChange={(v) => set("emociones", v)} />
        </div>
      </Tarjeta>

      <Tarjeta titulo="Noticias">
        <div className="space-y-3">
          <CampoNumero label="Minutos de bloqueo alrededor de la noticia" sufijo="min" value={f.noticiasMin} error={er("news_block_min")} onChange={(v) => set("noticiasMin", v)} />
          <Chips legend="Impactos que bloquean" opciones={IMPACTOS} valor={f.impactos} onChange={(v) => set("impactos", v)} />
          <Interruptor
            label="Bloquear si no hay calendario"
            descripcion="Por precaución, sin datos de noticias no se opera."
            checked={f.sinCal}
            onChange={(v) => set("sinCal", v)}
          />
        </div>
      </Tarjeta>

      <Tarjeta titulo="Día de trading">
        <Selector
          label="Zona horaria (define cuándo empieza el día)"
          value={f.zona}
          onChange={(v) => set("zona", v)}
          opciones={ZONAS.some((z) => z.valor === f.zona) ? ZONAS : [{ valor: f.zona, texto: f.zona }, ...ZONAS]}
        />
      </Tarjeta>

      <Tarjeta titulo="Perfiles por capital">
        <div className="space-y-4">
          {f.perfiles.map((p, i) => (
            <fieldset key={i} className="space-y-3 rounded-xl border border-borde p-3">
              <legend className="px-1 text-sm font-medium text-neutral-300">Perfil {i + 1}</legend>
              <Campo label="Nombre" error={erP(i, "name")} value={p.name} onChange={(v) => setPerfil(i, { name: v })} />
              <div className="grid grid-cols-2 gap-3">
                <CampoNumero label="Balance mín." sufijo="USD" value={p.min} error={erP(i, "min_balance")} onChange={(v) => setPerfil(i, { min: v })} />
                <CampoNumero label="Balance máx." sufijo="USD" placeholder="sin tope" value={p.max} error={erP(i, "max_balance")} onChange={(v) => setPerfil(i, { max: v })} />
                <CampoNumero label="Ops/día" value={p.ops} error={erP(i, "max_trades_day")} onChange={(v) => setPerfil(i, { ops: v })} />
                <CampoNumero label="Riesgo máx." sufijo="%" value={p.riesgo} error={erP(i, "max_risk_pct")} onChange={(v) => setPerfil(i, { riesgo: v })} />
              </div>
              <Chips legend="Tipos permitidos" opciones={TIPOS} valor={p.tipos} onChange={(v) => setPerfil(i, { tipos: v })} />
              <Boton type="button" variante="fantasma" onClick={() => set("perfiles", f.perfiles.filter((_, j) => j !== i))}>
                Quitar perfil
              </Boton>
            </fieldset>
          ))}
          <Boton
            type="button"
            variante="secundario"
            bloque
            onClick={() =>
              set("perfiles", [...f.perfiles, { name: "", min: "0", max: "", ops: "1", riesgo: "1", tipos: ["swing", "intradia"] }])
            }
          >
            Añadir perfil
          </Boton>
        </div>
      </Tarjeta>

      <Tarjeta titulo="Guardar">
        <div className="space-y-3">
          <Campo label="Nota (opcional)" value={nota} onChange={setNota} />
          {error && <Aviso tipo="bloq">{error}</Aviso>}
          {resultado && <Aviso tipo="ok">{resultado}</Aviso>}
          <Boton type="submit" bloque cargando={guardando}>
            Guardar reglas
          </Boton>
        </div>
      </Tarjeta>
    </form>
  );
}
