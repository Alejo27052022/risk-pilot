"use client";

import { useParams, useRouter } from "next/navigation";
import { Cabecera, Cifras, Escenarios, type Rec } from "@/components/recomendaciones/idea";
import { Boton, Cargando, Encabezado, ErrorCaja, Motivos, Tarjeta } from "@/components/ui";
import { qs } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export default function IdeaDetallePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: r, error, cargando, recargar } = useApi<Rec>(`/recommendations/${id}`);

  return (
    <>
      <Encabezado titulo="Idea" atras="/recomendaciones" />
      {error && <ErrorCaja error={error} reintentar={recargar} />}
      {cargando && !r && <Cargando />}
      {r && (
        <div className="space-y-4">
          <Tarjeta>
            <Cabecera r={r} />
            <Cifras r={r} />
            <p className="mt-3 text-xs text-tenue">
              Generada {fecha(r.generated_at)}
              {r.expires_at && ` · vence ${fecha(r.expires_at)}`} · reglas v{r.rule_set_version}
              {r.lot != null && ` · lote ${r.lot}`}
            </p>
          </Tarjeta>
          {r.reasons.length > 0 && (
            <Tarjeta titulo="Motivos">
              <Motivos motivos={r.reasons as { code: string; message: string }[]} />
            </Tarjeta>
          )}
          <Tarjeta titulo="Escenario histórico">
            <Escenarios h={r.hist_stats} />
          </Tarjeta>
          <Boton
            bloque
            onClick={() =>
              router.push(
                `/calculadora${qs({ symbol: r.symbol, side: r.side, entry: r.entry, sl: r.sl, tp: r.tp })}`,
              )
            }
          >
            Llevar a la calculadora
          </Boton>
        </div>
      )}
    </>
  );
}
