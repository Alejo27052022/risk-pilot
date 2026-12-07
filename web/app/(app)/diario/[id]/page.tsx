"use client";

import { useParams } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { Pnl } from "@/components/diario/pnl";
import { Aviso, Boton, Cargando, Dato, Encabezado, ErrorCaja, Tarjeta } from "@/components/ui";
import { api, ApiError, type S } from "@/lib/api";
import { fecha, num } from "@/lib/format";
import { useApi } from "@/lib/use-api";

type Entrada = S<"JournalOut">;
const MAX = 5 * 1024 * 1024;
const TIPOS = ["image/png", "image/jpeg", "image/webp"];
const AREA =
  "w-full rounded-xl border border-borde bg-panel-2 px-4 py-3 text-base text-neutral-100 outline-none focus:border-acento focus:ring-2 focus:ring-acento/20";

function Formulario({ e0, sugerencias }: { e0: Entrada; sugerencias: string[] }) {
  const [e, setE] = useState(e0);
  const [motivo, setMotivo] = useState(e0.reason);
  const [notas, setNotas] = useState(e0.notes);
  const [errores, setErrores] = useState<string[]>(e0.mistakes);
  const [nuevo, setNuevo] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [guardado, setGuardado] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [subiendo, setSubiendo] = useState(false);
  const [errImg, setErrImg] = useState<string | null>(null);
  const [vista, setVista] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const fileRef = useRef<HTMLInputElement>(null);
  const idM = useId();
  const idN = useId();
  const idE = useId();
  const idF = useId();

  useEffect(() => () => { if (vista) URL.revokeObjectURL(vista); }, [vista]);

  const marcar = () => setGuardado(false);
  function anadir(t: string) {
    const v = t.trim();
    if (!v) return;
    if (v.length > 40) return setErr("Cada error admite hasta 40 caracteres.");
    if (errores.some((x) => x.toLowerCase() === v.toLowerCase())) return setNuevo("");
    setErrores([...errores, v]);
    setNuevo("");
    setErr(null);
    marcar();
  }

  async function guardar() {
    setGuardando(true);
    setErr(null);
    try {
      const r = await api<Entrada>(`/journal/${e.id}`, {
        method: "PUT",
        json: { reason: motivo, mistakes: errores, notes: notas },
      });
      setE(r);
      setGuardado(true);
    } catch (x) {
      setErr(x instanceof ApiError ? x.message : "No se pudo guardar.");
    } finally {
      setGuardando(false);
    }
  }

  async function subir(f: File | undefined) {
    if (!f) return;
    setErrImg(null);
    if (!TIPOS.includes(f.type)) return setErrImg("Usa una imagen PNG, JPG o WebP.");
    if (f.size > MAX) return setErrImg("La imagen supera 5 MB.");
    setVista(URL.createObjectURL(f));
    setSubiendo(true);
    try {
      const fd = new FormData();
      fd.append("file", f);
      setE(await api<Entrada>(`/journal/${e.id}/screenshot`, { method: "POST", body: fd }));
      setVersion((v) => v + 1);
      setVista(null);
    } catch (x) {
      setVista(null);
      setErrImg(
        x instanceof ApiError && x.status === 413
          ? "La imagen supera 5 MB."
          : x instanceof ApiError
            ? x.message
            : "No se pudo subir la captura.",
      );
    } finally {
      setSubiendo(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const libres = sugerencias.filter((s) => !errores.some((x) => x.toLowerCase() === s.toLowerCase()));

  return (
    <div className="space-y-4">
      <Tarjeta>
        <div className="grid grid-cols-2 gap-4">
          <Dato etiqueta="Símbolo" valor={e.symbol ?? "—"} />
          <Dato etiqueta="Lado" valor={e.side === "buy" ? "Compra" : e.side === "sell" ? "Venta" : "—"} />
          <div>
            <p className="text-xs text-tenue">Resultado</p>
            <p className="mt-0.5 text-lg">
              <Pnl v={e.pnl} />
            </p>
          </div>
          <Dato etiqueta="Volumen" valor={e.volume != null ? `${num(e.volume, 4)} lotes` : "—"} />
          <Dato etiqueta="Apertura" valor={fecha(e.opened_at)} />
          <Dato etiqueta="Precio de entrada" valor={e.price_open != null ? num(e.price_open, 5) : "—"} />
          <Dato etiqueta="Cierre" valor={fecha(e.closed_at)} />
          <Dato etiqueta="Precio de salida" valor={e.price_close != null ? num(e.price_close, 5) : "—"} />
        </div>
      </Tarjeta>

      <Tarjeta titulo="Motivo">
        <label htmlFor={idM} className="mb-1.5 block text-sm text-neutral-300">
          ¿Por qué entraste?
        </label>
        <textarea
          id={idM}
          rows={4}
          maxLength={5000}
          value={motivo}
          onChange={(x) => { setMotivo(x.target.value); marcar(); }}
          className={AREA}
        />
      </Tarjeta>

      <Tarjeta titulo="Errores">
        {errores.length > 0 && (
          <ul className="mb-3 flex flex-wrap gap-2">
            {errores.map((m) => (
              <li key={m} className="flex items-center gap-1 rounded-full border border-borde bg-panel-2 py-1 pl-3 pr-1 text-sm">
                {m}
                <button
                  type="button"
                  aria-label={`Quitar ${m}`}
                  onClick={() => { setErrores(errores.filter((x) => x !== m)); marcar(); }}
                  className="grid size-8 place-items-center rounded-full text-tenue hover:text-bloq"
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
        )}
        <label htmlFor={idE} className="mb-1.5 block text-sm text-neutral-300">
          Añadir error
        </label>
        <div className="flex gap-2">
          <input
            id={idE}
            value={nuevo}
            maxLength={40}
            onChange={(x) => setNuevo(x.target.value)}
            onKeyDown={(x) => { if (x.key === "Enter") { x.preventDefault(); anadir(nuevo); } }}
            placeholder="p. ej. mover el stop"
            className="h-12 min-w-0 flex-1 rounded-xl border border-borde bg-panel-2 px-4 text-base outline-none focus:border-acento focus:ring-2 focus:ring-acento/20"
          />
          <Boton type="button" variante="secundario" onClick={() => anadir(nuevo)} className="h-12">
            Añadir
          </Boton>
        </div>
        {libres.length > 0 && (
          <div className="mt-3">
            <p className="mb-1.5 text-xs text-tenue">Sugeridos (los que ya usaste)</p>
            <div className="flex flex-wrap gap-2">
              {libres.slice(0, 10).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => anadir(s)}
                  className="min-h-11 rounded-full border border-dashed border-borde px-3 text-sm text-tenue hover:text-neutral-100"
                >
                  + {s}
                </button>
              ))}
            </div>
          </div>
        )}
      </Tarjeta>

      <Tarjeta titulo="Notas">
        <label htmlFor={idN} className="sr-only">
          Notas
        </label>
        <textarea
          id={idN}
          rows={4}
          maxLength={10000}
          value={notas}
          onChange={(x) => { setNotas(x.target.value); marcar(); }}
          className={AREA}
        />
      </Tarjeta>

      <Tarjeta titulo="Captura">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {vista ? (
          <img src={vista} alt="Vista previa de la captura" className="mb-3 w-full rounded-xl border border-borde" />
        ) : e.has_screenshot ? (
          <img
            src={`/api/journal/${e.id}/screenshot?v=${version}`}
            alt="Captura de la operación"
            className="mb-3 w-full rounded-xl border border-borde"
          />
        ) : (
          <p className="mb-3 text-sm text-tenue">Sin captura todavía.</p>
        )}
        <label htmlFor={idF} className="sr-only">
          Subir captura
        </label>
        <input
          ref={fileRef}
          id={idF}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="hidden"
          onChange={(x) => subir(x.target.files?.[0])}
        />
        <Boton type="button" variante="secundario" bloque cargando={subiendo} onClick={() => fileRef.current?.click()}>
          {e.has_screenshot ? "Reemplazar captura" : "Subir captura"}
        </Boton>
        <p className="mt-2 text-xs text-tenue">PNG, JPG o WebP, hasta 5 MB.</p>
        {errImg && (
          <div className="mt-3">
            <Aviso tipo="bloq">{errImg}</Aviso>
          </div>
        )}
      </Tarjeta>

      {err && <Aviso tipo="bloq">{err}</Aviso>}
      <Boton bloque cargando={guardando} onClick={guardar}>
        Guardar
      </Boton>
      <p role="status" className="h-5 text-center text-sm text-ok">
        {guardado ? "Guardado ✓" : ""}
      </p>
    </div>
  );
}

export default function DetalleDiario() {
  const { id } = useParams<{ id: string }>();
  const entrada = useApi<Entrada>(`/journal/${id}`);
  const errores = useApi<S<"MistakeOut">[]>("/journal/mistakes?limit=50");
  return (
    <>
      <Encabezado titulo="Operación" atras="/diario" />
      {entrada.error ? (
        <ErrorCaja error={entrada.error} reintentar={entrada.recargar} />
      ) : !entrada.data ? (
        <Cargando />
      ) : (
        <Formulario e0={entrada.data} sugerencias={(errores.data ?? []).map((m) => m.mistake)} />
      )}
    </>
  );
}
