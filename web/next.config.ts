import type { NextConfig } from "next";

// La web no tiene lógica de riesgo: todo pasa por la API (mismo origen vía /api → cookie de sesión).
const api = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const config: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/:path*` }];
  },
};

export default config;
