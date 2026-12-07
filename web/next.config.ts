import type { NextConfig } from "next";

// La web no tiene lógica de riesgo: todo pasa por la API (mismo origen vía /api → cookie de sesión).
const api = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const config: NextConfig = {
  // Solo en la imagen de producción (docker/web.prod.Dockerfile); en desarrollo no cambia nada.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/:path*` }];
  },
};

export default config;
