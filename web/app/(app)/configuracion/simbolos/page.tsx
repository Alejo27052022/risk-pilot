"use client";

import { useState } from "react";
import { aNumero, Aviso, Boton, Cargando, CampoNumero, Encabezado, ErrorCaja, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, type S } from "@/lib/api";
import { num } from "@/lib/format";
import { useApi } from "@/lib/use-api";

type Simbolo = S<"SymbolOut">;

function Editor({ sim, alTerminar }: { sim: Simbolo; alTerminar: (guardado: boolean) => void }) {
  const [f, setF] = useState({
    contrato: String(sim.contract_size),
    spread: String(sim.spread),
    comision: String(sim.commission_per_lot),
    lotMin: String(sim.min_lot),
    paso: String(sim.lot_step),
    digitos: String(sim.digits),
  });
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }));

  async function guardar() {
    const v = Object.values(f).map(aNumero);
    if (v.some((n) => n === null)) return setError("Completa todos los campos con números.");
    setCargando(true);
    setError(null);
    try {
      await api(`/symbols/${sim.code}`, {
        method: "PUT",
        json: {
          contract_size: v[0],
          spread: v[1],
          commission_per_lot: v[2],
          min_lot: v[3],
          lot_step: v[4],
          digits: Math.trunc(v[5]!),
        },
      });
      alTerminar(true);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 422
          ? "Valores no válidos: contrato, lote mínimo y paso deben ser mayores que 0; spread y comisión no pueden ser negativos."
          : e instanceof ApiError
            ? e.message
            : "Error inesperado.",
      );
    } finally {
      setCargando(false);
    }
  }

  return (
    <div className="mt-3 space-y-3">
      <Aviso tipo="pausa">El spread y el contrato cambian el riesgo calculado.</Aviso>
      <div className="grid grid-cols-2 gap-3">
        <CampoNumero label="Contrato" value={f.contrato} onChange={set("contrato")} />
        <CampoNumero label="Spread" value={f.spread} onChange={set("spread")} />
        <CampoNumero label="Comisión por lote y lado" sufijo="USD" value={f.comision} onChange={set("comision")} />
        <CampoNumero label="Dígitos" value={f.digitos} onChange={set("digitos")} />
        <CampoNumero label="Lote mínimo" value={f.lotMin} onChange={set("lotMin")} />
        <CampoNumero label="Paso de lote" value={f.paso} onChange={set("paso")} />
      </div>
      {error && <Aviso tipo="bloq">{error}</Aviso>}
      <div className="flex gap-2">
        <Boton onClick={guardar} cargando={cargando} className="flex-1">
          Guardar
        </Boton>
        <Boton variante="secundario" onClick={() => alTerminar(false)}>
          Cancelar
        </Boton>
      </div>
    </div>
  );
}

export default function SimbolosPage() {
  const { data, error, cargando, recargar } = useApi<Simbolo[]>("/symbols");
  const [editando, setEditando] = useState<string | null>(null);

  return (
    <>
      <Encabezado titulo="Símbolos" atras="/configuracion" subtitulo="Datos que usa la calculadora de riesgo" />
      <div className="space-y-4">
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {data?.length === 0 && <Vacio titulo="Sin símbolos" texto="Ejecuta el seed de la API para crear XAUUSD y BTCUSD." />}
        {data?.map((s) => (
          <Tarjeta
            key={s.code}
            titulo={s.code}
            accion={
              editando !== s.code && (
                <Boton variante="secundario" onClick={() => setEditando(s.code)} aria-label={`Editar ${s.code}`}>
                  Editar
                </Boton>
              )
            }
          >
            <p className="text-sm text-tenue">
              Código del broker: {s.broker_code} ·{" "}
              {s.source === "broker" ? "Actualizado desde MT5" : "Editado a mano"}
            </p>
            {editando === s.code ? (
              <Editor
                sim={s}
                alTerminar={(g) => {
                  setEditando(null);
                  if (g) recargar();
                }}
              />
            ) : (
              <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                {[
                  ["Contrato", num(s.contract_size, 4)],
                  ["Spread", num(s.spread, 4)],
                  ["Comisión por lote y lado", `${num(s.commission_per_lot, 4)} USD`],
                  ["Dígitos", String(s.digits)],
                  ["Lote mínimo", num(s.min_lot, 4)],
                  ["Paso de lote", num(s.lot_step, 4)],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-tenue">{k}</dt>
                    <dd className="num font-semibold">{v}</dd>
                  </div>
                ))}
              </dl>
            )}
          </Tarjeta>
        ))}
      </div>
    </>
  );
}
