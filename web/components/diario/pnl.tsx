import { usd } from "@/lib/format";

/** P&L con signo, color y texto (no solo color). */
export function Pnl({ v }: { v: number | null | undefined }) {
  if (v === null || v === undefined) return <span className="num text-tenue">—</span>;
  const c = v > 0 ? "text-ok" : v < 0 ? "text-bloq" : "text-tenue";
  return (
    <span className={`num font-semibold ${c}`}>
      {v > 0 ? "▲ " : v < 0 ? "▼ " : ""}
      {usd(v, true)}
    </span>
  );
}
