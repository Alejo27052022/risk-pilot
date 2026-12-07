import type { Metadata, Viewport } from "next";
import { SwRegister } from "@/components/sw-register";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Risk Pilot", template: "%s · Risk Pilot" },
  description: "Gestión de riesgo y disciplina de trading",
  applicationName: "Risk Pilot",
  appleWebApp: { capable: true, title: "Risk Pilot", statusBarStyle: "black-translucent" },
  icons: { icon: "/icon-192.png", apple: "/apple-touch-icon.png" },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#0b0f14",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body className="min-h-dvh bg-fondo text-neutral-100 antialiased">
        {children}
        <SwRegister />
      </body>
    </html>
  );
}
