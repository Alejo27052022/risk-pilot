"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const I = {
  inicio: "M3 11.5 12 4l9 7.5M5 10v10h5v-6h4v6h5V10",
  calcular: "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm2 3h8v4H8zM8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01M16 18h.01",
  ideas: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3Z",
  diario: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Zm0 13a3 3 0 0 1 3-3h11M9 8h6",
  mas: "M5 12h.01M12 12h.01M19 12h.01",
};

const ITEMS = [
  { href: "/", texto: "Inicio", icono: I.inicio },
  { href: "/calculadora", texto: "Calcular", icono: I.calcular },
  { href: "/recomendaciones", texto: "Ideas", icono: I.ideas },
  { href: "/diario", texto: "Diario", icono: I.diario },
  { href: "/mas", texto: "Más", icono: I.mas },
];

function activo(path: string, href: string) {
  return href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
}

export function NavInferior() {
  const path = usePathname();
  // Las secciones que cuelgan de "Más" lo marcan como activo.
  const deMas = ["/configuracion", "/estrategias", "/cuentas", "/psicologia", "/revisiones", "/notificaciones"].some(
    (p) => path.startsWith(p),
  );
  return (
    <nav
      aria-label="Navegación principal"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-borde bg-fondo/95 backdrop-blur supports-[backdrop-filter]:bg-fondo/80"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      <ul className="mx-auto grid max-w-md grid-cols-5">
        {ITEMS.map((it) => {
          const on = activo(path, it.href) || (it.href === "/mas" && deMas);
          return (
            <li key={it.href}>
              <Link
                href={it.href}
                aria-current={on ? "page" : undefined}
                className={`flex h-16 flex-col items-center justify-center gap-1 text-[11px] font-medium transition ${
                  on ? "text-acento" : "text-tenue hover:text-neutral-200"
                }`}
              >
                <svg
                  viewBox="0 0 24 24"
                  className="size-6"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={on ? 2.2 : 1.8}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden
                >
                  <path d={it.icono} />
                </svg>
                {it.texto}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
