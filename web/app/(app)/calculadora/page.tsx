"use client";

import { Suspense } from "react";
import { Calculadora } from "@/components/calculadora/calculadora";
import { Cargando } from "@/components/ui";

export default function CalculadoraPage() {
  return (
    <Suspense fallback={<Cargando />}>
      <Calculadora />
    </Suspense>
  );
}
