"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Alerta, Boton, Campo, EMAIL_RE } from "@/components/auth-ui";
import { api, type Setup, type Usuario } from "@/lib/api";

export default function RegistroPage() {
  const router = useRouter();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [email, setEmail] = useState("");
  const [clave, setClave] = useState("");
  const [repite, setRepite] = useState("");
  const [errores, setErrores] = useState<{ email?: string; clave?: string; repite?: string }>({});
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  useEffect(() => {
    api<Setup>("/auth/setup")
      .then(setSetup)
      .catch((e) => setError(e instanceof Error ? e.message : "No se pudo consultar el servidor."));
  }, []);

  const min = setup?.min_password ?? 12;

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    const err: typeof errores = {};
    if (!EMAIL_RE.test(email.trim())) err.email = "Escribe un correo válido.";
    if (clave.length < min) err.clave = `Usa al menos ${min} caracteres.`;
    if (repite !== clave) err.repite = "Las contraseñas no coinciden.";
    setErrores(err);
    setError("");
    if (Object.keys(err).length) return;
    setCargando(true);
    try {
      await api<Usuario>("/auth/register", { method: "POST", json: { email: email.trim(), password: clave } });
      router.replace("/");
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo crear la cuenta.");
      setCargando(false);
    }
  }

  if (setup && !setup.registration_open) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-semibold">Crear cuenta</h1>
        <div className="rounded-xl border border-neutral-800 bg-neutral-900 px-4 py-4 text-neutral-300">
          Ya existe una cuenta. Risk Pilot es de un solo usuario, así que no se pueden crear más.
        </div>
        <Link
          href="/login"
          className="flex h-12 w-full items-center justify-center rounded-xl bg-emerald-500 font-semibold text-neutral-950 hover:bg-emerald-400"
        >
          Ir a iniciar sesión
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Crear cuenta</h1>
        <p className="mt-1 text-neutral-400">
          Se crea con tus reglas por defecto: riesgo máx. 3 % por operación y 5 % de pérdida diaria. Podrás
          cambiarlas después.
        </p>
      </div>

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
          autoComplete="new-password"
          error={errores.clave}
          ayuda={`Mínimo ${min} caracteres. Una frase larga es más segura y fácil de recordar.`}
        />
        <Campo
          label="Repite la contraseña"
          type="password"
          value={repite}
          onChange={setRepite}
          autoComplete="new-password"
          error={errores.repite}
        />
        <Boton cargando={cargando || !setup}>{cargando ? "Creando cuenta…" : "Crear cuenta"}</Boton>
      </form>

      <p className="text-center text-sm text-neutral-500">
        ¿Ya tienes cuenta?{" "}
        <Link href="/login" className="font-medium text-emerald-400 hover:text-emerald-300">
          Inicia sesión
        </Link>
      </p>
    </div>
  );
}
