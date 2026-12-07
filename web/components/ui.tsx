"use client";

// Sistema de diseño de Risk Pilot. Mobile-first, tema oscuro, español.
// Regla: un estado de riesgo nunca se comunica solo con color: siempre icono + texto.
import Link from "next/link";
import { useId } from "react";
import type { Estado } from "@/lib/api";

export { Alerta, Boton as BotonEnviar, Campo, EMAIL_RE } from "./auth-ui";

// ---------------------------------------------------------------- estado de riesgo
const ESTADOS: Record<Estado, { texto: string; icono: string; clase: string }> = {
  permitido: { texto: "Permitido", icono: "✓", clase: "bg-ok-bg text-ok border-ok/30" },
  en_pausa: { texto: "En pausa", icono: "‖", clase: "bg-pausa-bg text-pausa border-pausa/30" },
  bloqueado: { texto: "Bloqueado", icono: "✕", clase: "bg-bloq-bg text-bloq border-bloq/30" },
  no_viable: { texto: "No viable", icono: "⊘", clase: "bg-bloq-bg text-bloq border-bloq/30" },
};

export function estadoTexto(e: string): string {
  return ESTADOS[e as Estado]?.texto ?? e;
}

export function EstadoBadge({ estado, grande = false }: { estado: string; grande?: boolean }) {
  const e = ESTADOS[estado as Estado] ?? { texto: estado, icono: "•", clase: "bg-panel-2 text-tenue border-borde" };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold ${e.clase} ${
        grande ? "px-4 py-1.5 text-base" : "px-2.5 py-0.5 text-xs"
      }`}
    >
      <span aria-hidden>{e.icono}</span>
      {e.texto}
    </span>
  );
}

/** Lista de motivos del motor de riesgo ({code, message}). */
export function Motivos({ motivos }: { motivos: { code: string; message: string }[] | null | undefined }) {
  if (!motivos?.length) return null;
  return (
    <ul className="space-y-1.5">
      {motivos.map((m, i) => (
        <li key={`${m.code}-${i}`} className="flex gap-2 text-sm text-neutral-300">
          <span aria-hidden className="mt-0.5 text-bloq">
            •
          </span>
          <span>{m.message}</span>
        </li>
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- estructura
export function Encabezado({
  titulo,
  subtitulo,
  atras,
  accion,
}: {
  titulo: string;
  subtitulo?: string;
  atras?: string;
  accion?: React.ReactNode;
}) {
  return (
    <header className="mb-5 flex items-start justify-between gap-3">
      <div className="min-w-0">
        {atras && (
          <Link href={atras} className="mb-1 inline-block text-sm text-tenue hover:text-neutral-200">
            ← Volver
          </Link>
        )}
        <h1 className="text-2xl font-semibold tracking-tight">{titulo}</h1>
        {subtitulo && <p className="mt-1 text-sm text-tenue">{subtitulo}</p>}
      </div>
      {accion}
    </header>
  );
}

export function Tarjeta({
  children,
  titulo,
  accion,
  className = "",
}: {
  children: React.ReactNode;
  titulo?: string;
  accion?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-2xl border border-borde bg-panel p-4 ${className}`}>
      {(titulo || accion) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          {titulo && <h2 className="text-sm font-semibold uppercase tracking-wide text-tenue">{titulo}</h2>}
          {accion}
        </div>
      )}
      {children}
    </section>
  );
}

/** Cifra con etiqueta. `tono` colorea el valor (además del signo/texto). */
export function Dato({
  etiqueta,
  valor,
  tono,
  pie,
}: {
  etiqueta: string;
  valor: React.ReactNode;
  tono?: "ok" | "pausa" | "bloq";
  pie?: React.ReactNode;
}) {
  const color = tono === "ok" ? "text-ok" : tono === "pausa" ? "text-pausa" : tono === "bloq" ? "text-bloq" : "";
  return (
    <div className="min-w-0">
      <p className="text-xs text-tenue">{etiqueta}</p>
      <p className={`num mt-0.5 truncate text-lg font-semibold ${color}`}>{valor}</p>
      {pie && <p className="mt-0.5 text-xs text-tenue">{pie}</p>}
    </div>
  );
}

export function Aviso({
  tipo = "info",
  children,
}: {
  tipo?: "info" | "ok" | "pausa" | "bloq";
  children: React.ReactNode;
}) {
  const c = {
    info: "border-info/30 bg-info-bg text-blue-200",
    ok: "border-ok/30 bg-ok-bg text-emerald-200",
    pausa: "border-pausa/30 bg-pausa-bg text-amber-200",
    bloq: "border-bloq/30 bg-bloq-bg text-red-200",
  }[tipo];
  return (
    <div role={tipo === "bloq" ? "alert" : "status"} className={`rounded-xl border px-4 py-3 text-sm ${c}`}>
      {children}
    </div>
  );
}

export function Vacio({ titulo, texto, accion }: { titulo: string; texto?: string; accion?: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-borde px-5 py-8 text-center">
      <p className="font-medium">{titulo}</p>
      {texto && <p className="mx-auto mt-1 max-w-xs text-sm text-tenue">{texto}</p>}
      {accion && <div className="mt-4">{accion}</div>}
    </div>
  );
}

export function Cargando({ filas = 3 }: { filas?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Cargando">
      {Array.from({ length: filas }).map((_, i) => (
        <div key={i} className="h-20 animate-pulse rounded-2xl bg-panel" />
      ))}
    </div>
  );
}

export function ErrorCaja({ error, reintentar }: { error: { message: string } | null; reintentar?: () => void }) {
  if (!error) return null;
  return (
    <Aviso tipo="bloq">
      <div className="flex items-center justify-between gap-3">
        <span>{error.message}</span>
        {reintentar && (
          <button onClick={reintentar} className="shrink-0 font-semibold underline underline-offset-4">
            Reintentar
          </button>
        )}
      </div>
    </Aviso>
  );
}

// ---------------------------------------------------------------- controles
type Variante = "primario" | "secundario" | "peligro" | "fantasma";
const VARIANTES: Record<Variante, string> = {
  primario: "bg-acento text-neutral-950 hover:brightness-110",
  secundario: "border border-borde bg-panel-2 text-neutral-100 hover:bg-borde",
  peligro: "border border-bloq/40 bg-bloq-bg text-bloq hover:brightness-125",
  fantasma: "text-tenue hover:bg-panel-2 hover:text-neutral-100",
};

export function Boton({
  variante = "primario",
  cargando = false,
  bloque = false,
  className = "",
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variante?: Variante; cargando?: boolean; bloque?: boolean }) {
  return (
    <button
      {...props}
      disabled={props.disabled || cargando}
      className={`inline-flex h-11 items-center justify-center gap-2 rounded-xl px-4 font-semibold transition active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50 ${
        VARIANTES[variante]
      } ${bloque ? "w-full" : ""} ${className}`}
    >
      {cargando && <span className="size-4 animate-spin rounded-full border-2 border-current/30 border-t-current" />}
      {children}
    </button>
  );
}

const INPUT =
  "h-12 w-full rounded-xl border border-borde bg-panel-2 px-4 text-base text-neutral-100 outline-none transition-colors placeholder:text-neutral-600 focus:border-acento focus:ring-2 focus:ring-acento/20 aria-[invalid=true]:border-bloq/70";

/** Campo numérico: acepta coma o punto decimal. Devuelve el texto; conviértelo con `aNumero`. */
export function CampoNumero({
  label,
  value,
  onChange,
  sufijo,
  ayuda,
  error,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  sufijo?: string;
  ayuda?: string;
  error?: string;
  placeholder?: string;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-neutral-300">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          inputMode="decimal"
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value.replace(/[^0-9.,-]/g, ""))}
          aria-invalid={!!error}
          aria-describedby={error || ayuda ? `${id}-d` : undefined}
          className={`num ${INPUT} ${sufijo ? "pr-16" : ""}`}
        />
        {sufijo && (
          <span className="pointer-events-none absolute inset-y-0 right-0 flex items-center pr-4 text-sm text-tenue">
            {sufijo}
          </span>
        )}
      </div>
      {(error || ayuda) && (
        <p id={`${id}-d`} className={`text-sm ${error ? "text-bloq" : "text-tenue"}`}>
          {error ?? ayuda}
        </p>
      )}
    </div>
  );
}

export function aNumero(v: string): number | null {
  if (v.trim() === "") return null;
  const n = Number(v.replace(",", "."));
  return Number.isFinite(n) ? n : null;
}

export function Selector<T extends string>({
  label,
  value,
  onChange,
  opciones,
}: {
  label: string;
  value: T;
  onChange: (v: T) => void;
  opciones: { valor: T; texto: string }[];
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-neutral-300">
        {label}
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as T)} className={INPUT}>
        {opciones.map((o) => (
          <option key={o.valor} value={o.valor}>
            {o.texto}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Botones segmentados (p. ej. Compra / Venta). */
export function Segmentos<T extends string>({
  label,
  value,
  onChange,
  opciones,
}: {
  label: string;
  value: T;
  onChange: (v: T) => void;
  opciones: { valor: T; texto: string; tono?: "ok" | "bloq" }[];
}) {
  return (
    <fieldset className="space-y-1.5">
      <legend className="mb-1.5 block text-sm font-medium text-neutral-300">{label}</legend>
      <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${opciones.length}, minmax(0, 1fr))` }}>
        {opciones.map((o) => {
          const activo = o.valor === value;
          const tono =
            o.tono === "ok" ? "border-ok bg-ok-bg text-ok" : o.tono === "bloq" ? "border-bloq bg-bloq-bg text-bloq" : "border-acento bg-panel-2 text-neutral-100";
          return (
            <button
              key={o.valor}
              type="button"
              aria-pressed={activo}
              onClick={() => onChange(o.valor)}
              className={`h-11 rounded-xl border text-sm font-semibold transition ${
                activo ? tono : "border-borde bg-panel-2 text-tenue hover:text-neutral-200"
              }`}
            >
              {o.texto}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function Interruptor({
  label,
  descripcion,
  checked,
  onChange,
}: {
  label: string;
  descripcion?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <label htmlFor={id} className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        {descripcion && <span className="block text-sm text-tenue">{descripcion}</span>}
      </label>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative h-7 w-12 shrink-0 rounded-full transition ${checked ? "bg-acento" : "bg-borde"}`}
      >
        <span
          className={`absolute top-0.5 size-6 rounded-full bg-white shadow transition-all ${checked ? "left-[22px]" : "left-0.5"}`}
        />
      </button>
    </div>
  );
}

/** Fila de lista enlazable (menú "Más", listas de diario…). */
export function FilaEnlace({
  href,
  titulo,
  detalle,
  derecha,
}: {
  href: string;
  titulo: React.ReactNode;
  detalle?: React.ReactNode;
  derecha?: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className="flex items-center justify-between gap-3 rounded-xl px-3 py-3 transition hover:bg-panel-2"
    >
      <div className="min-w-0">
        <p className="truncate font-medium">{titulo}</p>
        {detalle && <p className="truncate text-sm text-tenue">{detalle}</p>}
      </div>
      <div className="flex shrink-0 items-center gap-2 text-tenue">
        {derecha}
        <span aria-hidden>›</span>
      </div>
    </Link>
  );
}
