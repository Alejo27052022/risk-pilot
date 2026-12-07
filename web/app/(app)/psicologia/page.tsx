"use client";

import { Aviso, Cargando, Encabezado, ErrorCaja, Motivos } from "@/components/ui";
import { Checklist } from "@/components/psicologia/checklist";
import { Emociones } from "@/components/psicologia/emociones";
import type { S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function PsicologiaPage() {
  const stop = useApi<S<"StopDayOut">>("/psychology/stop-day");
  const d = stop.data;
  return (
    <>
      <Encabezado titulo="Psicología" atras="/mas" subtitulo="Disciplina antes de cada operación" />
      <div className="space-y-4">
        {stop.cargando && !d && <Cargando filas={1} />}
        <ErrorCaja error={stop.error} reintentar={stop.recargar} />
        {d &&
          (d.stop ? (
            <Aviso tipo="bloq">
              <p className="mb-2 font-semibold">‖ Se recomienda parar el día</p>
              <Motivos motivos={d.reasons} />
            </Aviso>
          ) : (
            <Aviso tipo="ok">
              Puedes seguir, según tus reglas. Pérdidas seguidas hoy: {d.consecutive_losses} de {d.threshold}.
            </Aviso>
          ))}
        <Emociones alGuardar={stop.recargar} />
        <Checklist />
      </div>
    </>
  );
}
