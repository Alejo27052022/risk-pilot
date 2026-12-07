import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Risk Pilot",
    short_name: "Risk Pilot",
    description: "Gestión de riesgo y disciplina de trading. Primero el riesgo, después la operación.",
    lang: "es",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#0b0f14",
    theme_color: "#0b0f14",
    categories: ["finance", "productivity"],
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Calcular riesgo", url: "/calculadora", icons: [{ src: "/icon-192.png", sizes: "192x192" }] },
      { name: "Recomendaciones", url: "/recomendaciones", icons: [{ src: "/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
