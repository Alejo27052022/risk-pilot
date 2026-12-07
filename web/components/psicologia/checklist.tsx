"use client";

import { useState } from "react";
import { Aviso, Boton, Campo, Cargando, ErrorCaja, Interruptor, Tarjeta, Vacio } from "@/components/ui";
import { api, ApiError, type S } from "@/lib/api";
import { useApi } from "@/lib/use-api";

type Item = S<"ChecklistOut">;

export function Checklist() {
  const { data, error, cargando, recargar } = useApi<Item[]>("/psychology/checklist?include_inactive=true");
  const [err, setErr] = useState<string | null>(null);
  const [confirmar, setConfirmar] = useState<number | null>(null);
  const [nuevo, setNuevo] = useState("");
  const [nuevoOblig, setNuevoOblig] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [editando, setEditando] = useState<number | null>(null);
  const [texto, setTexto] = useState("");

  async function accion(fn: () => Promise<unknown>) {
    setOcupado(true);
    setErr(null);
    try {
      await fn();
      await recargar();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Error inesperado.");
    } finally {
      setOcupado(false);
    }
  }

  const activos = (data ?? []).filter((i) => i.active);
  const inactivos = (data ?? []).filter((i) => !i.active);

  // Reordena intercambiando posiciones con el vecino (posiciones únicas para no quedar ambiguas).
  function mover(i: number, dir: -1 | 1) {
    const a = activos[i];
    const b = activos[i + dir];
    if (!a || !b) return;
    const pa = a.position;
    const pb = b.position === pa ? pa + dir : b.position;
    accion(async () => {
      await api(`/psychology/checklist/${a.id}`, { method: "PUT", json: { position: pb } });
      await api(`/psychology/checklist/${b.id}`, { method: "PUT", json: { position: pa } });
    });
  }

  return (
    <Tarjeta titulo="Checklist antes de operar">
      <div className="space-y-3">
        {cargando && !data && <Cargando />}
        <ErrorCaja error={error} reintentar={recargar} />
        {err && <Aviso tipo="bloq">{err}</Aviso>}
        {data && activos.length === 0 && <Vacio titulo="Sin elementos activos" texto="Añade tu primera condición." />}
        <ul className="space-y-2">
          {activos.map((it, i) => (
            <li key={it.id} className="rounded-xl border border-borde bg-panel-2 p-3">
              {editando === it.id ? (
                <div className="space-y-2">
                  <Campo label="Texto" value={texto} onChange={setTexto} />
                  <div className="flex gap-2">
                    <Boton
                      cargando={ocupado}
                      disabled={!texto.trim()}
                      onClick={() =>
                        accion(async () => {
                          await api(`/psychology/checklist/${it.id}`, { method: "PUT", json: { text: texto } });
                          setEditando(null);
                        })
                      }
                    >
                      Guardar
                    </Boton>
                    <Boton variante="fantasma" onClick={() => setEditando(null)}>
                      Cancelar
                    </Boton>
                  </div>
                </div>
              ) : (
                <>
                  <p className="text-sm">{it.text}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Boton
                      variante={it.required ? "secundario" : "fantasma"}
                      aria-pressed={it.required}
                      disabled={ocupado}
                      onClick={() =>
                        accion(() => api(`/psychology/checklist/${it.id}`, { method: "PUT", json: { required: !it.required } }))
                      }
                    >
                      {it.required ? "✓ Obligatorio" : "Opcional"}
                    </Boton>
                    <Boton variante="fantasma" aria-label="Subir" disabled={ocupado || i === 0} onClick={() => mover(i, -1)}>
                      ↑
                    </Boton>
                    <Boton variante="fantasma" aria-label="Bajar" disabled={ocupado || i === activos.length - 1} onClick={() => mover(i, 1)}>
                      ↓
                    </Boton>
                    <Boton
                      variante="fantasma"
                      onClick={() => {
                        setEditando(it.id);
                        setTexto(it.text);
                      }}
                    >
                      Editar
                    </Boton>
                    {confirmar === it.id ? (
                      <span className="flex items-center gap-1.5 text-sm">
                        ¿Seguro?
                        <Boton
                          variante="peligro"
                          cargando={ocupado}
                          onClick={() =>
                            accion(async () => {
                              await api(`/psychology/checklist/${it.id}`, { method: "DELETE" });
                              setConfirmar(null);
                            })
                          }
                        >
                          Sí
                        </Boton>
                        <Boton variante="fantasma" onClick={() => setConfirmar(null)}>
                          No
                        </Boton>
                      </span>
                    ) : (
                      <Boton variante="fantasma" onClick={() => setConfirmar(it.id)}>
                        Desactivar
                      </Boton>
                    )}
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>

        <form
          className="space-y-2 border-t border-borde pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!nuevo.trim()) return;
            accion(async () => {
              await api("/psychology/checklist", { method: "POST", json: { text: nuevo, required: nuevoOblig } });
              setNuevo("");
            });
          }}
        >
          <Campo label="Nueva condición" value={nuevo} onChange={setNuevo} />
          <Interruptor label="Obligatoria" checked={nuevoOblig} onChange={setNuevoOblig} />
          <Boton type="submit" bloque variante="secundario" cargando={ocupado} disabled={!nuevo.trim()}>
            Añadir
          </Boton>
        </form>

        {inactivos.length > 0 && (
          <details className="border-t border-borde pt-3">
            <summary className="min-h-11 cursor-pointer py-2 text-sm text-tenue">Desactivados ({inactivos.length})</summary>
            <ul className="space-y-2">
              {inactivos.map((it) => (
                <li key={it.id} className="flex items-center justify-between gap-2 text-sm text-tenue">
                  <span className="min-w-0">{it.text}</span>
                  <Boton
                    variante="secundario"
                    disabled={ocupado}
                    onClick={() => accion(() => api(`/psychology/checklist/${it.id}`, { method: "PUT", json: { active: true } }))}
                  >
                    Reactivar
                  </Boton>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Tarjeta>
  );
}
