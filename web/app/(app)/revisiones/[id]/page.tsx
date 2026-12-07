"use client";

import { useParams } from "next/navigation";
import { SalidaRevision } from "@/components/revisiones/salida";
import { Aviso, Cargando, Encabezado, ErrorCaja, Tarjeta } from "@/components/ui";
import type { S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export default function RevisionPage() {
  const { id } = useParams<{ id: string }>();
  const { data, error, cargando, recargar } = useApi<S<"ReviewDetail">>(`/ai/reviews/${id}`);
  return (
    <>
      <Encabezado
        titulo={data?.kind === "semanal" ? "Resumen semanal" : "Revisión de plan"}
        atras="/revisiones"
        subtitulo={data ? fecha(data.created_at) : undefined}
      />
      <div className="space-y-4">
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {data && (
          <>
            <Tarjeta>
              <SalidaRevision texto={data.output} />
            </Tarjeta>
            <Aviso tipo="info">La IA revisa disciplina y riesgo; no predice precios.</Aviso>
            <p className="text-xs text-tenue">Modelo: {data.model}</p>
          </>
        )}
      </div>
    </>
  );
}
