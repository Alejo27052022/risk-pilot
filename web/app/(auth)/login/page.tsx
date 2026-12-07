"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Alerta, Boton, Campo, EMAIL_RE } from "@/components/auth-ui";
import { api, type Setup, type Usuario } from "@/lib/api";

function destinoSeguro(next: string | null): string {
  // Solo rutas internas: evita redirecciones abiertas (?next=https://…).
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

function Login() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [clave, setClave] = useState("");
  const [errores, setErrores] = useState<{ email?: string; clave?: string }>({});
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);
  const [registroAbierto, setRegistroAbierto] = useState(false);

  useEffect(() => {
    api<Setup>("/auth/setup")
      .then((s) => setRegistroAbierto(s.registration_open))
      .catch(() => {});
  }, []);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    const err: typeof errores = {};
    if (!EMAIL_RE.test(email.trim())) err.email = "Escribe un correo válido.";
    if (!clave) err.clave = "Escribe tu contraseña.";
    setErrores(err);
    setError("");
    if (Object.keys(err).length) return;
    setCargando(true);
    try {
      await api<Usuario>("/auth/login", { method: "POST", json: { email: email.trim(), password: clave } });
      router.replace(destinoSeguro(params.get("next")));
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo iniciar sesión.");
      setCargando(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Iniciar sesión</h1>
        <p className="mt-1 text-neutral-400">Entra para revisar tu riesgo antes de operar.</p>
      </div>

      {registroAbierto && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
          Todavía no hay ninguna cuenta.{" "}
          <Link href="/registro" className="font-semibold underline underline-offset-4">
            Crea la tuya
          </Link>
          .
        </div>
      )}

      <form onSubmit={enviar} noValidate className="space-y-4">
        {error && <Alerta>{error}</Alerta>}
        <Campo
          label="Correo"
          type="email"
          value={email}
          onChange={setEmail}
          autoComplete="email"
          error={errores.email}
          autoFocus
        />
        <Campo
          label="Contraseña"
          type="password"
          value={clave}
          onChange={setClave}
          autoComplete="current-password"
          error={errores.clave}
        />
        <Boton cargando={cargando}>{cargando ? "Entrando…" : "Entrar"}</Boton>
      </form>

      {registroAbierto && (
        <p className="text-center text-sm text-neutral-500">
          ¿Primera vez?{" "}
          <Link href="/registro" className="font-medium text-emerald-400 hover:text-emerald-300">
            Crear cuenta
          </Link>
        </p>
      )}
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}
