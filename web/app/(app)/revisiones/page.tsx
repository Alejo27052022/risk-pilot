"use client";

import { useState } from "react";
import { Aviso, Boton, Cargando, Encabezado, ErrorCaja, FilaEnlace, Segmentos, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, qs, type S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

type Filtro = "todas" | "plan" | "semanal";
const VEREDICTO: Record<string, string> = {
  alineado: "Alineado",
  con_reservas: "Con reservas",
  no_alineado: "No alineado",
  sin_veredicto: "Sin veredicto",
};
const NOMBRE: Record<string, string> = { plan: "Revisión de plan", semanal: "Resumen semanal" };

export default function RevisionesPage() {
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const { data, error, cargando, recargar } = useApi<S<"ReviewSummary">[]>(
    `/ai/reviews${qs({ kind: filtro === "todas" ? null : filtro })}`,
  );
  const [generando, setGenerando] = useState(false);
  const [msg, setMsg] = useState<{ tipo: "ok" | "info" | "bloq"; texto: string } | null>(null);

  async function generar() {
    setGenerando(true);
    setMsg(null);
    try {
      const r = await api<S<"WeeklyOut">>("/ai/weekly", { method: "POST" });
      if (r.created) {
        setMsg({ tipo: "ok", texto: "Resumen semanal generado." });
        recargar();
      } else setMsg({ tipo: "info", texto: "Sin actividad esta semana." });
    } catch (e) {
      setMsg({
        tipo: "bloq",
        texto:
          e instanceof ApiError && e.status === 503
            ? "Falta configurar la clave de Claude (ANTHROPIC_API_KEY)."
            : e instanceof ApiError
              ? e.message
              : "Error inesperado.",
      });
    } finally {
      setGenerando(false);
    }
  }

  return (
    <>
      <Encabezado titulo="Revisiones con IA" atras="/mas" />
      <div className="space-y-4">
        <Aviso tipo="info">La IA revisa disciplina y riesgo; no predice precios.</Aviso>
        <Boton bloque onClick={generar} cargando={generando}>
          Generar resumen semanal ahora
        </Boton>
        {msg && <Aviso tipo={msg.tipo}>{msg.texto}</Aviso>}
        <Segmentos
          label="Mostrar"
          value={filtro}
          onChange={setFiltro}
          opciones={[
            { valor: "todas", texto: "Todas" },
            { valor: "plan", texto: "Planes" },
            { valor: "semanal", texto: "Semanales" },
          ]}
        />
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {data?.length === 0 && <Vacio titulo="Sin revisiones" texto="Aparecerán aquí al revisar un plan o generar un resumen." />}
        {data && data.length > 0 && (
          <Tarjeta className="p-1">
            <ul>
              {data.map((r) => (
                <li key={r.id}>
                  <FilaEnlace
                    href={`/revisiones/${r.id}`}
                    titulo={NOMBRE[r.kind] ?? r.kind}
                    detalle={`${fecha(r.created_at)}${r.ref_id ? ` · plan #${r.ref_id}` : ""}${r.verdict ? ` · ${VEREDICTO[r.verdict] ?? r.verdict}` : ""}`}
                  />
                </li>
              ))}
            </ul>
          </Tarjeta>
        )}
      </div>
    </>
  );
}
