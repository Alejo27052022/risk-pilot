// Respuesta de GET /dashboard (sin schema tipado en el OpenAPI): ver api/src/riesgo_api/routers/dashboard.py.
export type PnlPeriodos = { day: number; week: number; month: number; by_day: { day: string; pnl: number }[] };
export type PuntoCurva = { at: string; balance: number; equity: number };
export type DiaEstado = {
  status: string;
  reasons: string[];
  paused_until: string | null;
  trades_used: number;
  trades_limit: number;
  trades_remaining: number;
  profile: string | null;
  daily_loss_limit_pct: number;
  timezone: string;
};
export type BacktestFila = { partition: string; symbol: string; n_trades: number; expectancy_r: number | null };
export type EstrategiaFila = {
  strategy: string;
  n_trades: number;
  win_rate: number;
  total_pnl: number;
  avg_pnl: number;
  expectancy_r: number | null;
  n_with_risk: number;
  backtest: BacktestFila[];
};
export type Dashboard = {
  account_id: number;
  balance: number | null;
  pnl: PnlPeriodos;
  balance_curve: PuntoCurva[];
  day: DiaEstado;
  mistakes: { mistake: string; count: number }[];
  strategies: EstrategiaFila[];
};
