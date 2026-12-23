"use client";
import { useEffect, useState } from "react";
import { api, ApiError, price, type Report } from "@/lib/api";

type Out = { direction: string; lots: number; budget: number; stop_distance: number; stop_pips: number; loss: number; targets: { price: number; rr: number; profit: number }[]; warnings: string[] };

export function PositionSize({ r }: { r: Report }) {
  const [f, setF] = useState({ balance: "", risk_pct: "1", entry: "", stop: "", target: "" });
  const [out, setOut] = useState<Out | null>(null), [err, setErr] = useState<string | null>(null);
  const s = r.status === "SETUP" ? r : null;
  useEffect(() => {
    if (s) setF((f) => ({ ...f, entry: ((s.entry_zone![0] + s.entry_zone![1]) / 2).toFixed(2), stop: s.stop_loss!.toFixed(2), target: s.take_profit[0]?.price.toFixed(2) ?? "" }));
  }, [s?.data_timestamp, s?.stop_loss]); // eslint-disable-line react-hooks/exhaustive-deps
  const field = (k: keyof typeof f, label: string, required = true) => (
    <label>{label}<input inputMode="decimal" type="number" step="any" min="0" required={required} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
  );
  return (
    <details className="tool">
      <summary>Position size</summary>
      <form onSubmit={async (e) => {
        e.preventDefault();
        try {
          setOut(await api<Out>("risk", { json: { balance: +f.balance, risk_pct: +f.risk_pct, entry: +f.entry, stop: +f.stop, targets: f.target ? [+f.target] : [] } }));
          setErr(null);
        } catch (x) { setErr((x as ApiError).message); setOut(null); }
      }}>
        <div className="grid2">{field("balance", "Account balance, USD")}{field("risk_pct", "Risk, %")}{field("entry", "Entry")}{field("stop", "Stop loss")}{field("target", "Take profit, optional", false)}</div>
        <button className="btn">Calculate size</button>
      </form>
      {err && <p className="error" role="alert">{err}</p>}
      {out && <div role="status">
        <table className="plan num"><tbody>
          <tr><th>Size</th><td>{out.lots.toFixed(2)} lots {out.direction.toLowerCase()}</td></tr>
          <tr className="bad"><th>Loss at stop</th><td>{out.loss.toFixed(2)} <small>of {out.budget.toFixed(2)} allowed, {out.stop_pips} pips</small></td></tr>
          {out.targets.map((t) => <tr key={t.price} className="good"><th>Profit at {price(t.price)}</th><td>{t.profit.toFixed(2)} <small>{t.rr.toFixed(2)}R</small></td></tr>)}
        </tbody></table>
        {out.warnings.length > 0 && <ul className="warn">{out.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
        <p className="muted small">Assumes 100 ounces a lot and 0.30 USD spread plus slippage. Check your broker&apos;s contract size.</p>
      </div>}
    </details>
  );
}
