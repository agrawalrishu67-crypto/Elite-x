"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError, price, type Report } from "@/lib/api";
import { useData } from "@/lib/useData";

type Sizing = { direction: string; lots: number; budget: number; stop_distance: number; stop_pips: number; loss: number; targets: { price: number; rr: number; profit: number }[]; warnings: string[] };
type Checked = { verdict: string; reasons: string[]; risk_pct: number; risk_per_trade: number; sizing: Sizing | null; day: { used: number; cap: number }; notice: string };
type Limits = { balance: number; risk_pct: number };

export function PositionSize({ r }: { r: Report }) {
  const { data: limits } = useData<Limits>("limits");
  const mine = (limits?.balance ?? 0) > 0;
  const [f, setF] = useState({ balance: "", risk_pct: "", entry: "", stop: "", target: "" });
  const [out, setOut] = useState<Sizing | null>(null), [checked, setChecked] = useState<Checked | null>(null), [err, setErr] = useState<string | null>(null);
  const s = r.status === "SETUP" ? r : null;
  useEffect(() => { if (limits) setF((f) => ({ ...f, risk_pct: f.risk_pct || String(limits.risk_pct) })); }, [limits]);
  useEffect(() => {
    if (s) setF((f) => ({ ...f, entry: ((s.entry_zone![0] + s.entry_zone![1]) / 2).toFixed(2), stop: s.stop_loss!.toFixed(2), target: s.take_profit[0]?.price.toFixed(2) ?? "" }));
  }, [s?.data_timestamp, s?.stop_loss]); // eslint-disable-line react-hooks/exhaustive-deps
  const field = (k: keyof typeof f, label: string, required = true) => (
    <label>{label}<input inputMode="decimal" type="number" step="any" min="0" required={required} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
  );
  const sizing = checked?.sizing ?? out;
  return (
    <details className="tool">
      <summary>Position size</summary>
      <form onSubmit={async (e) => {
        e.preventDefault();
        const plan = { entry: +f.entry, stop: +f.stop, targets: f.target ? [+f.target] : [] };
        try {
          if (mine) { setChecked(await api<Checked>("risk/check", { json: { ...plan, risk_pct: +f.risk_pct } })); setOut(null); }
          else { setOut(await api<Sizing>("risk", { json: { ...plan, balance: +f.balance, risk_pct: +f.risk_pct } })); setChecked(null); }
          setErr(null);
        } catch (x) { setErr((x as ApiError).message); setOut(null); setChecked(null); }
      }}>
        <div className="grid2">{!mine && field("balance", "Account balance, USD")}{field("risk_pct", "Risk, %")}{field("entry", "Entry")}{field("stop", "Stop loss")}{field("target", "Take profit, optional", false)}</div>
        <button className="btn">Calculate size</button>
        {mine && <p className="muted small">Using the balance and limits from <Link href="/risk">Risk</Link>.</p>}
      </form>
      {err && <p className="error" role="alert">{err}</p>}
      {(sizing || checked) && <div role="status">
        {checked && <p className={`judgement ${checked.verdict === "Within your limits" ? "ok" : "no"}`}>{checked.verdict}</p>}
        {checked?.reasons.map((x) => <p key={x} className="small">{x}</p>)}
        {sizing && <table className="plan num"><tbody>
          <tr><th>Size</th><td>{sizing.lots.toFixed(2)} lots {sizing.direction.toLowerCase()}</td></tr>
          <tr className="bad"><th>Loss at stop</th><td>{sizing.loss.toFixed(2)} <small>of {sizing.budget.toFixed(2)} allowed, {sizing.stop_pips} pips</small></td></tr>
          {sizing.targets.map((t) => <tr key={t.price} className="good"><th>Profit at {price(t.price)}</th><td>{t.profit.toFixed(2)} <small>{t.rr.toFixed(2)}R</small></td></tr>)}
        </tbody></table>}
        {sizing && sizing.warnings.length > 0 && <ul className="warn">{sizing.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
        <p className="muted small">Assumes 100 ounces a lot and 0.30 USD spread plus slippage. Check your broker&apos;s contract size. Place every trade yourself.</p>
      </div>}
    </details>
  );
}
