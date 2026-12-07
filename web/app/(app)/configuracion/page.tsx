"use client";

import Link from "next/link";
import { Aviso, Cargando, Encabezado, ErrorCaja, Tarjeta } from "@/components/ui";
import { FormularioReglas } from "@/components/configuracion/formulario-reglas";
import { diferencias } from "@/components/configuracion/reglas";
import type { S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

export default function ConfiguracionPage() {
  const { data, error, cargando, recargar } = useApi<S<"RulesOut">>("/config/rules");
  const sig = data?.next;

  return (
    <>
      <Encabezado
        titulo="Reglas de riesgo"
        atras="/mas"
        subtitulo={data ? `Versión vigente ${data.current.version}` : undefined}
        accion={
          <Link href="/configuracion/simbolos" className="inline-flex min-h-11 items-center text-sm text-acento underline underline-offset-4">
            Símbolos
          </Link>
        }
      />
      <div className="space-y-4">
        <Aviso tipo="info">
          Endurecer una regla aplica al instante. Relajarla entra en vigor mañana a las 00:00 (para que no se cambie en
          caliente después de perder).
        </Aviso>
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {data && (
          <>
            {sig && (
              <Tarjeta titulo={`Cambio programado para ${fecha(sig.effective_from)}`}>
                <ul className="space-y-1 text-sm text-neutral-300">
                  {diferencias(data.current.values, sig.values).map((d) => (
                    <li key={d}>• {d}</li>
                  ))}
                </ul>
                {sig.note && <p className="mt-2 text-sm text-tenue">Nota: {sig.note}</p>}
              </Tarjeta>
            )}
            <FormularioReglas
              key={data.current.version + "-" + (sig?.version ?? 0)}
              inicial={data.current.values as S<"RuleConfig">}
              alGuardar={recargar}
            />
          </>
        )}
      </div>
    </>
  );
}
