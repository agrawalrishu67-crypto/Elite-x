"use client";
import { useState } from "react";
import { Problem, RangeBar, TfPicker } from "@/components/ui";
import { pct, signed, when, type Summary, type Tf } from "@/lib/api";
import { useData } from "@/lib/useData";

type Row = { name: string; label: string; decided: number; rate: number | null; low: number; high: number; baseline: number | null; verdict: string };
type Data = { candles: number; from: number; to: number; cost: number; patterns: { method: string; rows: Row[] }; setups: (Summary & { strategy: string; entry_type: string })[]; hour_claim: { hours: number; rate: number | null; low: number; high: number } | null };
const ENTRY: Record<string, string> = { candlestick: "Candlestick", fvg: "Fair value gap", ifvg: "Inverse gap", fibonacci: "Golden zone", retest: "Retest", fake_breakout: "Fake breakout", "All A+": "All A+ setups", "All Regular": "All regular setups" };

export default function Statistics() {
  const [tf, setTf] = useState<Tf>("5m");
  const { data: d, error, loading, reload } = useData<Data>(`stats/${tf}`);
  const h = d?.hour_claim;
  return (
    <main className="page" aria-busy={loading}>
      <div className="bar"><h1>Statistics</h1><TfPicker value={tf} onChange={setTf} /></div>
      {error && <Problem text={error} retry={reload} />}
      {d && <>
        <p className="lead">Measured on {d.candles.toLocaleString("en-GB")} closed {tf} candles, {when(d.from)} to {when(d.to)}. Past results do not promise future ones.</p>
        <section>
          <h2>Candle patterns</h2>
          <p>{d.patterns.method} A pattern is only useful if its whole range sits to the right of the baseline, which is what any random candle achieved.</p>
          <div className="scroll"><table className="stats">
            <thead><tr><th>Pattern</th><th className="r">Examples</th><th className="r">Worked</th><th className="barcol">Likely range, with baseline</th><th>Result</th></tr></thead>
            <tbody>{d.patterns.rows.map((r) => <tr key={r.name}><th>{r.label}</th><td className="r num">{r.decided}</td><td className="r num">{pct(r.rate)}</td><td className="barcol"><RangeBar rate={r.rate} low={r.low} high={r.high} base={r.baseline} /></td><td>{r.verdict}</td></tr>)}</tbody>
          </table></div>
        </section>
        <section>
          <h2>Lecture setups</h2>
          <p>Entered at the next open and held to the first target, the stop, or 96 candles. If one candle touched both, it counts as a stop. Each trade pays {d.cost.toFixed(2)} USD for spread and slippage. R is one unit of risk.</p>
          {d.setups.length ? <div className="scroll"><table className="stats">
            <thead><tr><th>Setup</th><th>Entry</th><th className="r">Trades</th><th className="r">Win rate</th><th className="r">Average R</th><th className="r">Likely range</th><th className="r">Worst run, R</th><th>Result</th></tr></thead>
            <tbody>{d.setups.map((s) => <tr key={s.strategy + s.entry_type}><th>{s.strategy === "power_of_3" ? "Power of 3" : "Breakout"}</th><td>{ENTRY[s.entry_type] ?? s.entry_type}</td><td className="r num">{s.n}</td><td className="r num">{pct(s.win_rate)}</td><td className="r num">{signed(s.expectancy)}</td><td className="r num">{s.exp_low == null ? "–" : `${signed(s.exp_low)} to ${signed(s.exp_high)}`}</td><td className="r num">{signed(-s.max_drawdown, 1)}</td><td>{s.verdict}</td></tr>)}</tbody>
          </table></div> : <p>No completed setups in this window.</p>}
          <p className="muted">Several rows are compared at once, so one can look good by luck. Treat a result as real only if it holds on later candles too.</p>
        </section>
        {h && h.rate != null && <section>
          <h2>Does the first half hour run the wrong way?</h2>
          <p>The lectures say about 70% of hourly candles first move against their final direction. In {h.hours} complete hours here it happened {pct(h.rate)} of the time, likely between {pct(h.low)} and {pct(h.high)}. Pure chance gives 25%.</p>
          <RangeBar rate={h.rate} low={h.low} high={h.high} base={0.25} />
        </section>}
      </>}
      {!d && !error && <p className="muted">Measuring</p>}
    </main>
  );
}
