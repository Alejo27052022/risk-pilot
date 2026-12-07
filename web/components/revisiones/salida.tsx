"use client";

import { Aviso } from "@/components/ui";

type Json = Record<string, unknown>;

function parsear(texto: string): Json | null {
  const t = texto.trim().replace(/^```(?:json)?\s*|\s*```$/g, "");
  try {
    const v = JSON.parse(t);
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Json) : null;
  } catch {
    return null;
  }
}

const VEREDICTOS: Record<string, { t: string; tipo: "ok" | "pausa" | "bloq" | "info" }> = {
  alineado: { t: "Alineado con tus reglas", tipo: "ok" },
  con_reservas: { t: "Con reservas", tipo: "pausa" },
  no_alineado: { t: "No alineado con tus reglas", tipo: "bloq" },
  sin_veredicto: { t: "Sin veredicto", tipo: "info" },
};

const titulo = (k: string) => {
  const s = k.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
};

function Valor({ v }: { v: unknown }) {
  if (Array.isArray(v))
    return (
      <ul className="list-disc space-y-1 pl-5">
        {v.map((x, i) => (
          <li key={i}>{typeof x === "string" ? x : JSON.stringify(x)}</li>
        ))}
      </ul>
    );
  if (v && typeof v === "object") return <pre className="whitespace-pre-wrap text-xs">{JSON.stringify(v, null, 2)}</pre>;
  return <p className="whitespace-pre-wrap">{String(v)}</p>;
}

/** Muestra la salida de la IA: JSON de plan (veredicto + puntos), JSON genérico por secciones, o texto. */
export function SalidaRevision({ texto }: { texto: string }) {
  const j = parsear(texto);
  if (!j) return <p className="whitespace-pre-wrap text-sm leading-relaxed">{texto}</p>;
  const { veredicto, ...resto } = j;
  const ver = typeof veredicto === "string" ? (VEREDICTOS[veredicto] ?? { t: veredicto, tipo: "info" as const }) : null;
  return (
    <div className="space-y-4 text-sm text-neutral-300">
      {ver && <Aviso tipo={ver.tipo}>Veredicto: {ver.t}</Aviso>}
      {Object.entries(resto).map(([k, v]) => (
        <section key={k}>
          <h3 className="mb-1 font-semibold text-neutral-100">{titulo(k)}</h3>
          <Valor v={v} />
        </section>
      ))}
    </div>
  );
}
