"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PushToggle } from "@/components/push-toggle";
import { Boton, Encabezado, FilaEnlace, Tarjeta } from "@/components/ui";
import { api, type Usuario } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const SECCIONES = [
  { href: "/configuracion", titulo: "Reglas de riesgo", detalle: "Límites, perfiles por capital y noticias" },
  { href: "/configuracion/simbolos", titulo: "Símbolos", detalle: "Contrato, spread, comisión y lotes" },
  { href: "/psicologia", titulo: "Checklist y estado emocional", detalle: "Antes de cada operación" },
  { href: "/estrategias", titulo: "Estrategias", detalle: "Validación fuera de muestra y riesgo de ruina" },
  { href: "/cuentas", titulo: "Cuentas MT5", detalle: "Solo lectura con contraseña de inversor" },
  { href: "/revisiones", titulo: "Revisiones con IA", detalle: "Revisión de planes y resumen semanal" },
];

export default function MasPage() {
  const router = useRouter();
  const { data: yo } = useApi<Usuario>("/auth/me");
  const [saliendo, setSaliendo] = useState(false);

  async function salir() {
    setSaliendo(true);
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
    router.refresh();
  }

  return (
    <>
      <Encabezado titulo="Más" subtitulo={yo ? yo.email : undefined} />
      <div className="space-y-4">
        <Tarjeta className="p-1">
          <ul>
            {SECCIONES.map((s) => (
              <li key={s.href}>
                <FilaEnlace href={s.href} titulo={s.titulo} detalle={s.detalle} />
              </li>
            ))}
          </ul>
        </Tarjeta>
        <Tarjeta titulo="Notificaciones">
          <PushToggle />
        </Tarjeta>
        <Boton variante="secundario" bloque onClick={salir} cargando={saliendo}>
          Cerrar sesión
        </Boton>
        <p className="px-2 text-center text-xs text-tenue">
          Risk Pilot no promete ganancias ni predice precios. Solo te ayuda a cumplir tus reglas.
        </p>
      </div>
    </>
  );
}
