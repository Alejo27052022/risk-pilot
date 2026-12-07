"use client";

import { useId, useState } from "react";

export function Campo({
  label,
  type = "text",
  value,
  onChange,
  autoComplete,
  error,
  ayuda,
  autoFocus,
}: {
  label: string;
  type?: "text" | "email" | "password";
  value: string;
  onChange: (v: string) => void;
  autoComplete?: string;
  error?: string;
  ayuda?: string;
  autoFocus?: boolean;
}) {
  const id = useId();
  const [ver, setVer] = useState(false);
  const esClave = type === "password";
  const descr = error ? `${id}-error` : ayuda ? `${id}-ayuda` : undefined;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-neutral-300">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type={esClave && ver ? "text" : type}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete={autoComplete}
          autoFocus={autoFocus}
          aria-invalid={!!error}
          aria-describedby={descr}
          className={`h-12 w-full rounded-xl border bg-panel-2 px-4 text-base text-neutral-100 outline-none transition-colors placeholder:text-neutral-600 focus:border-acento focus:ring-2 focus:ring-acento/20 ${
            esClave ? "pr-20" : ""
          } ${error ? "border-red-500/70" : "border-borde"}`}
        />
        {esClave && (
          <button
            type="button"
            onClick={() => setVer((v) => !v)}
            className="absolute inset-y-0 right-0 px-4 text-sm text-neutral-400 hover:text-neutral-200"
            aria-label={ver ? "Ocultar contraseña" : "Mostrar contraseña"}
          >
            {ver ? "Ocultar" : "Mostrar"}
          </button>
        )}
      </div>
      {error ? (
        <p id={`${id}-error`} className="text-sm text-red-400">
          {error}
        </p>
      ) : ayuda ? (
        <p id={`${id}-ayuda`} className="text-sm text-neutral-500">
          {ayuda}
        </p>
      ) : null}
    </div>
  );
}

export function Boton({ cargando, children }: { cargando: boolean; children: React.ReactNode }) {
  return (
    <button
      type="submit"
      disabled={cargando}
      className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-acento font-semibold text-neutral-950 transition hover:brightness-110 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-60"
    >
      {cargando && (
        <span className="size-4 animate-spin rounded-full border-2 border-neutral-950/30 border-t-neutral-950" />
      )}
      {children}
    </button>
  );
}

export function Alerta({ children }: { children: React.ReactNode }) {
  return (
    <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
      {children}
    </div>
  );
}

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
