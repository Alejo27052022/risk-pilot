"use client";

import { useEffect, useState } from "react";
import { activarPush, desactivarPush, estadoPush, type EstadoPush } from "@/lib/push";
import { Aviso, Interruptor } from "./ui";

export function PushToggle() {
  const [estado, setEstado] = useState<EstadoPush | null>(null);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    estadoPush().then(setEstado);
  }, []);

  async function cambiar(on: boolean) {
    setOcupado(true);
    setError("");
    try {
      if (on) await activarPush();
      else await desactivarPush();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo cambiar las notificaciones.");
    } finally {
      setEstado(await estadoPush());
      setOcupado(false);
    }
  }

  if (estado === null) return <p className="py-2 text-sm text-tenue">Comprobando notificaciones…</p>;
  if (estado === "no_soportado")
    return <Aviso>Este navegador no admite notificaciones. En iPhone, añade la app a la pantalla de inicio.</Aviso>;
  if (estado === "denegado")
    return <Aviso tipo="pausa">Bloqueaste las notificaciones. Actívalas en los ajustes del navegador para este sitio.</Aviso>;
  return (
    <div className={ocupado ? "pointer-events-none opacity-60" : ""}>
      <Interruptor
        label="Alertas en este dispositivo"
        descripcion="Posición sin SL, límite de operaciones, pérdida diaria, reglas rotas."
        checked={estado === "activo"}
        onChange={cambiar}
      />
      {error && <p className="mt-1 text-sm text-bloq">{error}</p>}
    </div>
  );
}
