"use client";

import Link from "next/link";
import { useState } from "react";
import { Cabecera, Cifras, Escenarios, type Rec } from "@/components/recomendaciones/idea";
import { Cargando, Encabezado, ErrorCaja, Selector, Tarjeta, Vacio } from "@/components/ui";
import { qs, type S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const ESTADOS = [
  { valor: "", texto: "Todas" },
  { valor: "permitido", texto: "Permitidas" },
  { valor: "en_pausa", texto: "En pausa" },
  { valor: "bloqueado", texto: "Bloqueadas" },
  { valor: "no_viable", texto: "No viables" },
];

export default function RecomendacionesPage() {
  const [estado, setEstado] = useState("");
  const [symbol, setSymbol] = useState("");
  const simbolos = useApi<S<"SymbolOut">[]>("/symbols");
  const { data, error, cargando, recargar } = useApi<Rec[]>(`/recommendations${qs({ estado, symbol, limit: 50 })}`);

  return (
    <>
      <Encabezado titulo="Ideas" subtitulo="Escenarios con probabilidad histórica. No son predicciones." />
      <div className="mb-4 grid grid-cols-2 gap-3">
        <Selector label="Estado" value={estado} onChange={setEstado} opciones={ESTADOS} />
        <Selector
          label="Símbolo"
          value={symbol}
          onChange={setSymbol}
          opciones={[{ valor: "", texto: "Todos" }, ...(simbolos.data ?? []).map((s) => ({ valor: s.code, texto: s.code }))]}
        />
      </div>
      {error && <ErrorCaja error={error} reintentar={recargar} />}
      {cargando && !data && <Cargando />}
      {data && data.length === 0 && (
        <Vacio titulo="Aún no hay ideas." texto="Las estrategias generan señales al cerrar sus velas." />
      )}
      <ul className="space-y-3">
        {data?.map((r) => (
          <li key={r.id}>
            <Link href={`/recomendaciones/${r.id}`} className="block">
              <Tarjeta className="transition hover:bg-panel-2">
                <Cabecera r={r} />
                <Cifras r={r} />
                {r.decision !== "permitido" && r.reasons[0] && (
                  <p className="mt-3 text-sm text-neutral-300">• {String(r.reasons[0].message)}</p>
                )}
                <div className="mt-3 border-t border-borde pt-3">
                  <Escenarios h={r.hist_stats} />
                </div>
              </Tarjeta>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
