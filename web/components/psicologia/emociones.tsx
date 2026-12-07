"use client";

import { useMemo, useState } from "react";
import { Aviso, Boton, Cargando, ErrorCaja, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, qs, type S } from "@/lib/api";
import { fecha } from "@/lib/format";
import { useApi } from "@/lib/use-api";

const ESCALA = [
  { n: 1, t: "Muy mal" },
  { n: 2, t: "Mal" },
  { n: 3, t: "Normal" },
  { n: 4, t: "Bien" },
  { n: 5, t: "Muy bien" },
];
const ETIQUETAS = [
  { v: "revancha", t: "Revancha" },
  { v: "fomo", t: "FOMO" },
  { v: "aburrimiento", t: "Aburrimiento" },
  { v: "exceso_confianza", t: "Exceso de confianza" },
];
const nombreEtiqueta = (v: string) => ETIQUETAS.find((e) => e.v === v)?.t ?? v;

export function Emociones({ alGuardar }: { alGuardar: () => void }) {
  const desde = useMemo(() => new Date(Date.now() - 7 * 864e5).toISOString(), []);
  const hist = useApi<S<"EmotionOut">[]>(`/psychology/emotions${qs({ desde, limit: 50 })}`);
  const [score, setScore] = useState<number | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);

  async function guardar() {
    if (score === null) return;
    setCargando(true);
    setError(null);
    setOk(false);
    try {
      await api("/psychology/emotions", { method: "POST", json: { score, tags } });
      setScore(null);
      setTags([]);
      setOk(true);
      hist.recargar();
      alGuardar();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Error inesperado.");
    } finally {
      setCargando(false);
    }
  }

  return (
    <Tarjeta titulo="¿Cómo te sientes?">
      <div className="space-y-4">
        <fieldset>
          <legend className="sr-only">Estado de ánimo de 1 a 5</legend>
          <div className="grid grid-cols-5 gap-1.5">
            {ESCALA.map((e) => (
              <button
                key={e.n}
                type="button"
                aria-pressed={score === e.n}
                onClick={() => setScore(e.n)}
                className={`flex min-h-16 flex-col items-center justify-center rounded-xl border px-0.5 text-center transition ${
                  score === e.n ? "border-acento bg-panel-2 text-neutral-100" : "border-borde bg-panel-2 text-tenue"
                }`}
              >
                <span className="num text-xl font-semibold">{e.n}</span>
                <span className="text-[11px] leading-tight">{e.t}</span>
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium text-neutral-300">Etiquetas (si aplican)</legend>
          <div className="flex flex-wrap gap-2">
            {ETIQUETAS.map((e) => {
              const on = tags.includes(e.v);
              return (
                <button
                  key={e.v}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setTags(on ? tags.filter((x) => x !== e.v) : [...tags, e.v])}
                  className={`min-h-11 rounded-xl border px-3 text-sm font-medium transition ${
                    on ? "border-pausa bg-pausa-bg text-pausa" : "border-borde bg-panel-2 text-tenue"
                  }`}
                >
                  <span aria-hidden>{on ? "✓ " : ""}</span>
                  {e.t}
                </button>
              );
            })}
          </div>
        </fieldset>
        {error && <Aviso tipo="bloq">{error}</Aviso>}
        {ok && <Aviso tipo="ok">Registrado.</Aviso>}
        <Boton bloque onClick={guardar} disabled={score === null} cargando={cargando}>
          Registrar
        </Boton>

        <div className="border-t border-borde pt-3">
          <h3 className="mb-2 text-sm font-semibold text-tenue">Últimos 7 días</h3>
          {hist.cargando && !hist.data && <Cargando filas={1} />}
          <ErrorCaja error={hist.error} reintentar={hist.recargar} />
          {hist.data?.length === 0 && <Vacio titulo="Sin registros esta semana" />}
          <ul className="divide-y divide-borde">
            {hist.data?.map((h) => (
              <li key={h.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                <span className="text-tenue">{fecha(h.created_at)}</span>
                <span className="min-w-0 flex-1 truncate text-right text-xs text-tenue">
                  {h.tags.map(nombreEtiqueta).join(", ")}
                </span>
                <span className="num font-semibold">
                  {h.score}/5 <span className="text-xs font-normal text-tenue">{ESCALA[h.score - 1]?.t}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Tarjeta>
  );
}
