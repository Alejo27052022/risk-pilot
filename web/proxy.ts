import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Solo comprueba si hay cookie de sesión para redirigir rápido. Quien valida la sesión es la API (401).
const COOKIE = "riesgo_session";
const PUBLICAS = ["/login", "/registro"];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const conSesion = request.cookies.has(COOKIE);
  const publica = PUBLICAS.some((p) => pathname === p || pathname.startsWith(`${p}/`));

  if (!conSesion && !publica) {
    const url = new URL("/login", request.url);
    if (pathname !== "/") url.searchParams.set("next", pathname);
    return NextResponse.redirect(url);
  }
  if (conSesion && publica) return NextResponse.redirect(new URL("/", request.url));
  return NextResponse.next();
}

export const config = {
  // Todo menos la API reescrita, los estáticos de Next y archivos con extensión (iconos, manifest…).
  matcher: ["/((?!api|_next/static|_next/image|.*\\.[a-zA-Z0-9]+$).*)"],
};
