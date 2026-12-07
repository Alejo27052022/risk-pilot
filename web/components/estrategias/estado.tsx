import { Aviso } from "@/components/ui";

const T: Record<string, { t: string; c: string }> = {
  habilitada: { t: "Habilitada", c: "bg-ok-bg text-ok" },
  observacion: { t: "Solo observación", c: "bg-pausa-bg text-pausa" },
  desactivada: { t: "Desactivada", c: "bg-panel-2 text-tenue" },
};

export function EstadoEstrategia({ estado }: { estado: string }) {
  const e = T[estado] ?? { t: estado, c: "bg-panel-2 text-tenue" };
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${e.c}`}>{e.t}</span>;
}

export { Aviso };
