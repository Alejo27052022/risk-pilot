import { NavInferior } from "@/components/nav";

// Shell de la app autenticada (proxy.ts ya exige la cookie; la API valida la sesión).
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <main
        className="mx-auto w-full max-w-md px-4 pt-6"
        style={{ paddingBottom: "calc(5.5rem + env(safe-area-inset-bottom))" }}
      >
        {children}
      </main>
      <NavInferior />
    </>
  );
}
