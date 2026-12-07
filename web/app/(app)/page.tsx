"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PanelCuenta } from "@/components/inicio/panel-cuenta";
import { ReglasResumen } from "@/components/inicio/reglas-resumen";
import { Aviso, Cargando, ErrorCaja, Motivos, Selector, Tarjeta } from "@/components/ui";
import type { S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const CLAVE = "rp.cuenta";

function saludo(): string {
  const h = new Date().getHours();
  return h < 12 ? "Buenos días" : h < 19 ? "Buenas tardes" : "Buenas noches";
}

const ACCESOS = [
  { href: "/calculadora", t: "Calcular una operación" },
  { href: "/recomendaciones", t: "Ver ideas" },
  { href: "/psicologia", t: "Registrar cómo me siento" },
];

export default function Inicio() {
  const cuentas = useApi<S<"AccountOut">[]>("/accounts");
  const stop = useApi<S<"StopDayOut">>("/psychology/stop-day");
  const [sel, setSel] = useState<number | null>(null);
  const [hola, setHola] = useState("Hola");

  useEffect(() => {
    setHola(saludo());
    const g = Number(localStorage.getItem(CLAVE));
    if (g) setSel(g);
  }, []);

  const lista = cuentas.data ?? [];
  const activa = lista.find((c) => c.id === sel) ?? lista[0];

  function elegir(id: number) {
    setSel(id);
    localStorage.setItem(CLAVE, String(id));
  }

  return (
    <>
      <header className="mb-5">
        <h1 className="text-2xl font-semibold tracking-tight">{hola}</h1>
        <p className="mt-1 text-sm text-tenue">Primero el riesgo, después la operación.</p>
      </header>
      <div className="space-y-4">
        {stop.data?.stop && (
          <Aviso tipo="bloq">
            <p className="mb-2 font-semibold">Se recomienda parar por hoy</p>
            <Motivos motivos={stop.data.reasons} />
          </Aviso>
        )}

        {cuentas.error ? (
          <ErrorCaja error={cuentas.error} reintentar={cuentas.recargar} />
        ) : !cuentas.data ? (
          <Cargando />
        ) : activa ? (
          <>
            {lista.length > 1 && (
              <Selector
                label="Cuenta"
                value={String(activa.id)}
                onChange={(v) => elegir(Number(v))}
                opciones={lista.map((c) => ({
                  valor: String(c.id),
                  texto: `${c.broker} · ${c.login}${c.is_demo ? " (demo)" : ""}`,
                }))}
              />
            )}
            <PanelCuenta key={activa.id} cuentaId={activa.id} />
          </>
        ) : (
          <>
            <Aviso tipo="info">
              <p className="font-semibold">Conecta tu cuenta MT5 (solo lectura)</p>
              <p className="mt-1">Con la contraseña de inversor vemos tu estado del día, tu P&amp;L y tu diario.</p>
              <Link href="/cuentas" className="mt-2 inline-block font-semibold underline underline-offset-4">
                Ir a Cuentas
              </Link>
            </Aviso>
            <ReglasResumen />
          </>
        )}

        <Tarjeta titulo="Accesos rápidos" className="p-1">
          <ul>
            {ACCESOS.map((a) => (
              <li key={a.href}>
                <Link
                  href={a.href}
                  className="flex min-h-11 items-center justify-between rounded-xl px-3 py-2.5 font-medium transition hover:bg-panel-2"
                >
                  {a.t}
                  <span aria-hidden className="text-tenue">›</span>
                </Link>
              </li>
            ))}
          </ul>
        </Tarjeta>
      </div>
    </>
  );
}
