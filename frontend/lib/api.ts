export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, init: { method?: string; json?: unknown; form?: FormData; signal?: AbortSignal } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/${path}`, {
      method: init.method ?? (init.json !== undefined || init.form ? "POST" : "GET"),
      headers: init.json !== undefined ? { "content-type": "application/json" } : undefined,
      body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined),
      signal: init.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "The server could not be reached. Check your connection and try again.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const d = body?.detail;
    const msg = Array.isArray(d) ? d.map((x: { msg: string; loc: string[] }) => x.msg.replace(/^Value error, /, "")).join(" ") : d;
    if (res.status === 401 && !path.startsWith("auth/") && typeof window !== "undefined") window.location.assign("/login");
    throw new ApiError(res.status, msg ?? "The server did not answer correctly. Try again in a moment.");
  }
  return body as T;
}

export const TIMEFRAMES = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"] as const;
export type Tf = (typeof TIMEFRAMES)[number];
export const SECONDS: Record<Tf, number> = { "1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400 };

export type Candle = { ts: number; o: number; h: number; l: number; c: number };
export type Target = { price: number; source: string; rr: number };
export type Report = {
  status: "SETUP" | "NO_SETUP"; timeframe: Tf; market_bias: string; price: number; atr: number; direction: string | null; grade: string | null;
  strategy: string | null; entry_type: string | null; entry_zone: [number, number] | null; stop_loss: number | null; stop_pips: number | null;
  take_profit: Target[]; risk_reward: number | null; market_structure: string; liquidity_analysis: string; fvg_analysis: string;
  power_of_3: { phase: string; text: string }; premium_discount: { high: number; low: number; position: number; name: string } | null;
  confirmation_conditions: string[]; invalidation_conditions: string[]; conflicts: string[]; reasoning: string; data_timestamp: number;
  chart_patterns: { name: string; label: string; state: "forming" | "confirmed" | "failed" | "expired"; direction: number; level: number; candles_ago: number }[];
};
type Zone = { direction: number; top: number; bottom: number; from: number; known: number; to: number | null; status: string };
export type Overlays = {
  patterns: { name: string; label: string; direction: number; start: number; known: number }[];
  structure: { kind: string; direction: number; level: number; from: number; to: number; known: number }[];
  swings: { label: string; at: number; price: number; known: number }[];
  gaps: Zone[];
  inverse_gaps: (Zone & { location: string; well_placed: boolean })[];
  order_blocks: (Zone & { body_top: number; body_bottom: number })[];
  liquidity: { kind: string; side: number; price: number; from: number; known: number; to: number | null; status: string }[];
  ranges: { start: number; end: number; high: number; low: number; phase: string; swept_side: number; manipulation: number | null; extreme_at: number | null; extreme: number | null; reclaim: number | null }[];
  formations: { name: string; label: string; direction: number; state: "forming" | "confirmed" | "failed" | "expired";
    points: { at: number; price: number }[]; start: number; known: number; to: number | null;
    line: { from: { at: number; price: number }; to: { at: number; price: number } }; level: number | null;
    neckline?: number | number[]; upper?: number; lower?: number; head?: number; pole?: number; neutral?: boolean; at?: number }[];
  setups: { strategy: string; entry_type: string; grade: string; direction: number; entry: number; stop: number; targets: Target[]; conditions: string[]; invalidation: string; outcome: string; r: number | null; anchor: number; known: number; exit: number | null }[];
};
export type ChartData = { candles: Candle[]; forming: Candle | null; overlays: Overlays; report: Report; next_until: number | null; missing: number; error: string | null };
export type Drawing = { id: number; tf: Tf; kind: "line" | "box" | "note"; t1: number; p1: number; t2: number | null; p2: number | null; text: string };
export type Explanation = { headline: string; what_happened: string; setup: string; risks: string[]; watch_next: string[]; source: string; notice: string | null };
export type Analysis = { id: number; created_at: string; tf: Tf; data_ts: number; report: Report; explanation: Explanation };
export type Provider = "claude" | "chatgpt";
export const PROVIDER: Record<Provider, string> = { claude: "Claude", chatgpt: "ChatGPT" };
export type Status = {
  provider: string | null; ai: Provider[]; market_open: boolean; credits_used: number; credits_limit: number; sources: string[]; synthetic: boolean;
  timeframes: { tf: Tf; count: number; first: number; last_close: number }[]; errors: Record<string, string>;
};
export type Summary = {
  n: number; wins: number; win_rate: number | null; win_low: number; win_high: number; expectancy: number | null; exp_low: number | null; exp_high: number | null;
  profit_factor: number | null; max_drawdown: number; verdict: string;
};

export const price = (x: number | null | undefined) => (x == null ? "–" : x.toFixed(2));
export const pct = (x: number | null | undefined, d = 0) => (x == null ? "–" : `${(x * 100).toFixed(d)}%`);
export const signed = (x: number | null | undefined, d = 2) => (x == null ? "–" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`);
export const when = (ts: number, tf?: Tf) =>
  new Date(ts * 1000).toLocaleString("en-GB", tf === "1d"
    ? { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }
    : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const outcomeText = (o: string) => ({ target: "Reached first target", stop: "Hit the stop", timeout: "Closed after 96 candles", open: "Still open", waiting: "Waiting for entry" })[o] ?? o;
