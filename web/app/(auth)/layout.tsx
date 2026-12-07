export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col justify-center px-5 py-10">
      <div className="mx-auto w-full max-w-sm">
        <div className="mb-8 flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-xl bg-emerald-500/15 text-lg font-bold text-emerald-400">
            RP
          </div>
          <div>
            <p className="text-lg font-semibold leading-tight">Risk Pilot</p>
            <p className="text-sm text-neutral-500">Primero el riesgo, después la operación.</p>
          </div>
        </div>
        {children}
      </div>
    </main>
  );
}
