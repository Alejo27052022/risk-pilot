"use client";

import { useState } from "react";
import { aNumero, Aviso, Boton, Campo, CampoNumero, Interruptor, Tarjeta } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export function AltaCuenta({ alCrear }: { alCrear: () => void }) {
  const [login, setLogin] = useState("");
  const [server, setServer] = useState("");
  const [demo, setDemo] = useState(true);
  const [clave, setClave] = useState("");
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    const n = aNumero(login);
    if (!n || n <= 0 || !server.trim() || !clave) return setError("Completa login, servidor y contraseña de inversor.");
    setCargando(true);
    setError(null);
    try {
      await api("/accounts", {
        method: "POST",
        json: { login: Math.trunc(n), server: server.trim(), is_demo: demo, investor_password: clave },
      });
      setLogin("");
      setServer("");
      setClave("");
      alCrear();
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? "Revisa los datos: el login debe ser numérico y todos los campos son obligatorios."
          : err instanceof ApiError
            ? err.message
            : "Error inesperado.",
      );
    } finally {
      setCargando(false);
    }
  }

  return (
    <Tarjeta titulo="Añadir cuenta">
      <form onSubmit={enviar} className="space-y-3" noValidate>
        <Aviso tipo="info">
          Usa la contraseña de inversor (solo lectura). Risk Pilot nunca envía órdenes.
        </Aviso>
        <CampoNumero label="Login de MT5" value={login} onChange={(v) => setLogin(v.replace(/[.,-]/g, ""))} />
        <Campo label="Servidor (p. ej. Exness-MT5Trial)" value={server} onChange={setServer} autoComplete="off" />
        <Campo label="Contraseña de inversor" type="password" value={clave} onChange={setClave} autoComplete="off" ayuda="Se guarda cifrada y no se vuelve a mostrar." />
        <Interruptor label="Es una cuenta demo" checked={demo} onChange={setDemo} />
        {!demo && (
          <Aviso tipo="pausa">
            Cuenta REAL: Risk Pilot solo la lee y te avisa de tus reglas; no opera por ti. Verifica que la contraseña sea
            la de inversor y no la de trading.
          </Aviso>
        )}
        {error && <Aviso tipo="bloq">{error}</Aviso>}
        <Boton type="submit" bloque cargando={cargando}>
          Guardar cuenta
        </Boton>
      </form>
    </Tarjeta>
  );
}
