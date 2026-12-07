"use client";

import { EstadoEstrategia } from "@/components/estrategias/estado";
import { Cargando, Encabezado, ErrorCaja, FilaEnlace, Tarjeta, Vacio } from "@/components/ui";
import type { S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function EstrategiasPage() {
  const { data, error, cargando, recargar } = useApi<S<"StrategyOut">[]>("/strategies");
  return (
    <>
      <Encabezado titulo="Estrategias" atras="/mas" subtitulo="Ninguna opera sola: solo generan ideas para evaluar." />
      {error && <ErrorCaja error={error} reintentar={recargar} />}
      {cargando && !data && <Cargando />}
      {data?.length === 0 && <Vacio titulo="Sin estrategias registradas." />}
      <div className="space-y-3">
        {data?.map((s) => (
          <Tarjeta key={s.key} className="p-1">
            <FilaEnlace
              href={`/estrategias/${s.key}`}
              titulo={s.name}
              detalle={`${s.key} · ${s.kind} · ${s.symbols.join(", ")} · ${s.timeframe}`}
              derecha={<EstadoEstrategia estado={s.status} />}
            />
            {s.status_reason && <p className="px-3 pb-3 text-sm text-tenue">{s.status_reason}</p>}
          </Tarjeta>
        ))}
      </div>
    </>
  );
}
