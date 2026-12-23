"use client";
import { BaselineSeries, ColorType, createChart, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { Check, Problem } from "@/components/ui";
import { api, ApiError, pct, price, signed, TIMEFRAMES, when, type Summary, type Tf } from "@/lib/api";

type Row = { entry_ts: number; exit_ts: number; direction: number; strategy: string; entry_type: string; grade: string; entry: number; stop: number; target: number; rr: number; outcome: string; r: number; session: string; bars_held: number | null };
type Out = {
  trades: number; from: number | null; to: number | null; candles: number; summary: Summary; filters_used: number;
  money: { start: number; risk_pct: number; end: number; return_pct: number; max_drawdown_pct: number };
  curve: { ts: number; value: number }[]; split: { first: Summary; second: Summary; held: boolean; text: string } | null;
  months: (Summary & { month: string })[]; by_type: (Summary & { name: string })[]; rows: Row[]; notes: string[];
};

const STRATEGIES = [["power_of_3", "Power of 3"], ["breakout_retest", "Breakout and retest"]];
const ENTRIES = [["candlestick", "Candlestick"], ["fvg", "Fair value gap"], ["ifvg", "Inverse gap"], ["fibonacci", "Golden zone"], ["retest", "Retest"], ["fake_breakout", "Fake breakout"]];
const SESSIONS = ["Asia", "London", "London and New York", "New York"];
const OUTCOME: Record<string, string> = { target: "Target", stop: "Stop", timeout: "Timed out" };
const day = (ts: number | null) => (ts ? new Date(ts * 1000).toISOString().slice(0, 10) : "");

function Curve({ data, start }: { data: Out["curve"]; start: number }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const c = createChart(el.current!, { autoSize: true, layout: { background: { type: ColorType.Solid, color: "#000" }, textColor: "#a9a498", fontFamily: '"Archivo Variable", sans-serif', fontSize: 11 }, grid: { vertLines: { visible: false }, horzLines: { color: "#12100b" } }, rightPriceScale: { borderColor: "#2a2519" }, timeScale: { borderColor: "#2a2519" } });
    const s = c.addSeries(BaselineSeries, { baseValue: { type: "price", price: start }, topLineColor: "#d4a63a", topFillColor1: "rgba(212,166,58,.25)", topFillColor2: "rgba(212,166,58,0)", bottomLineColor: "#cf6a4c", bottomFillColor1: "rgba(207,106,76,0)", bottomFillColor2: "rgba(207,106,76,.25)", lineWidth: 2 });
    let last = 0;
    s.setData(data.map((p) => ({ time: (last = Math.max(p.ts, last + 1)) as UTCTimestamp, value: p.value })));
    c.timeScale().fitContent();
    return () => c.remove();
  }, [data, start]);
  return <div ref={el} className="equity" role="img" aria-label={`Balance over the test, ending at ${data.at(-1)?.value.toFixed(2)}`} />;
}

function Table({ title, rows, head }: { title: string; rows: (Summary & { name?: string; month?: string })[]; head: string }) {
  return (
    <div className="scroll"><table>
      <caption className="muted small">{title}</caption>
      <thead><tr><th>{head}</th><th className="r">Trades</th><th className="r">Won</th><th className="r">Average R</th><th className="r">Worst run</th><th>Result</th></tr></thead>
      <tbody>{rows.map((x) => <tr key={x.name ?? x.month}><th className="cap">{x.name ?? x.month}</th><td className="r num">{x.n}{x.n < 30 && <small> few</small>}</td><td className="r num">{pct(x.win_rate)}</td><td className="r num">{signed(x.expectancy)}</td><td className="r num">{signed(-x.max_drawdown, 1)}</td><td>{x.verdict}</td></tr>)}</tbody>
    </table></div>
  );
}

export default function Backtest() {
  const [f, setF] = useState({ tf: "5m" as Tf, start: "", end: "", strategies: STRATEGIES.map((s) => s[0]), entry_types: [] as string[], grades: ["A+", "Regular"], directions: ["long", "short"], sessions: [] as string[], with_trend: false, min_rr: "0", risk_pct: "1", balance: "10000" });
  const [out, setOut] = useState<Out | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [all, setAll] = useState(false);
  const toggle = (k: "strategies" | "entry_types" | "grades" | "directions" | "sessions", v: string) => (on: boolean) =>
    setF({ ...f, [k]: on ? [...f[k], v] : f[k].filter((x) => x !== v) });

  async function test(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      setAll(false);
      setOut(await api<Out>("backtest", { json: {
        tf: f.tf, start: f.start ? Date.parse(`${f.start}T00:00:00Z`) / 1000 : null, end: f.end ? Date.parse(`${f.end}T23:59:59Z`) / 1000 : null,
        strategies: f.strategies, entry_types: f.entry_types, grades: f.grades, directions: f.directions, sessions: f.sessions,
        with_trend: f.with_trend, min_rr: +f.min_rr, risk_pct: +f.risk_pct, balance: +f.balance } }));
    } catch (x) { setErr((x as ApiError).message); setOut(null); }
    setBusy(false);
  }

  return (
    <main className="page">
      <h1>Backtest</h1>
      <p className="lead">Replay the app&apos;s own setups over your stored candles. It changes nothing and places nothing. Every trade pays the spread and slippage you set on the Risk page.</p>
      <form onSubmit={test} className="filters">
        <div className="grid2">
          <label>Timeframe<select value={f.tf} onChange={(e) => setF({ ...f, tf: e.target.value as Tf })}>{TIMEFRAMES.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>Risk a trade, %<input type="number" step="any" min="0.01" max="100" value={f.risk_pct} onChange={(e) => setF({ ...f, risk_pct: e.target.value })} /></label>
          <label>From<input type="date" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></label>
          <label>To<input type="date" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></label>
          <label>Starting balance, USD<input type="number" step="any" min="1" value={f.balance} onChange={(e) => setF({ ...f, balance: e.target.value })} /></label>
          <label>Least reward for the risk<input type="number" step="0.1" min="0" max="20" value={f.min_rr} onChange={(e) => setF({ ...f, min_rr: e.target.value })} /></label>
        </div>
        <fieldset><legend>Setups</legend>{STRATEGIES.map(([k, l]) => <Check key={k} checked={f.strategies.includes(k)} onChange={toggle("strategies", k)}>{l}</Check>)}</fieldset>
        <fieldset><legend>Entries</legend><p className="muted small">None ticked means every entry.</p>{ENTRIES.map(([k, l]) => <Check key={k} checked={f.entry_types.includes(k)} onChange={toggle("entry_types", k)}>{l}</Check>)}</fieldset>
        <fieldset><legend>Grade and side</legend>
          {["A+", "Regular"].map((g) => <Check key={g} checked={f.grades.includes(g)} onChange={toggle("grades", g)}>{g} setups</Check>)}
          {["long", "short"].map((d) => <Check key={d} checked={f.directions.includes(d)} onChange={toggle("directions", d)}>{d === "long" ? "Longs" : "Shorts"}</Check>)}
          <Check checked={f.with_trend} onChange={(v) => setF({ ...f, with_trend: v })}>Only with the structure</Check>
        </fieldset>
        <fieldset><legend>Sessions</legend><p className="muted small">None ticked means every hour.</p>{SESSIONS.map((s) => <Check key={s} checked={f.sessions.includes(s)} onChange={toggle("sessions", s)}>{s}</Check>)}</fieldset>
        <button className="btn gold" disabled={busy}>{busy ? "Testing" : "Run the test"}</button>
      </form>
      {err && <Problem text={err} />}
      {out && (out.trades === 0 ? <p role="status">No setup matched. Widen the filters or the dates.</p> : <div role="status" className="results">
        <section>
          <h2>{out.trades} trades, {when(out.from!)} to {when(out.to!)}</h2>
          <dl className="figures num">
            <div><dt>Average per trade</dt><dd>{signed(out.summary.expectancy)}R</dd><small>{out.summary.exp_low == null ? "too few trades" : `likely ${signed(out.summary.exp_low)} to ${signed(out.summary.exp_high)}`}</small></div>
            <div><dt>Win rate</dt><dd>{pct(out.summary.win_rate)}</dd><small>likely {pct(out.summary.win_low)} to {pct(out.summary.win_high)}</small></div>
            <div><dt>Profit factor</dt><dd>{out.summary.profit_factor?.toFixed(2) ?? "–"}</dd><small>won per 1 lost</small></div>
            <div><dt>Balance</dt><dd>{out.money.end.toFixed(0)}</dd><small>{signed(out.money.return_pct, 1)}% from {out.money.start.toFixed(0)}</small></div>
            <div><dt>Largest drop</dt><dd>{out.money.max_drawdown_pct.toFixed(1)}%</dd><small>at {out.money.risk_pct}% a trade</small></div>
          </dl>
          <p className={`judgement ${out.summary.verdict.startsWith("Positive") ? "ok" : out.summary.verdict.startsWith("Negative") ? "no" : ""}`}>{out.summary.verdict}</p>
          <Curve data={out.curve} start={out.money.start} />
        </section>
        {out.split && <section><h2>Does it hold across the period?</h2><p>{out.split.text}</p>
          <Table title="" head="Half" rows={[{ ...out.split.first, name: "First half" }, { ...out.split.second, name: "Second half" }]} /></section>}
        <section><h2>Where it came from</h2>
          <Table title="By setup and entry" head="Setup" rows={out.by_type} />
          {out.months.length > 1 && <Table title="By month" head="Month" rows={out.months} />}
        </section>
        <section><h2>{all ? `Last ${out.rows.length} trades` : `Last ${Math.min(out.rows.length, 25)} trades`}</h2>
          <div className="scroll"><table><thead><tr><th>Entered</th><th>Side</th><th>Setup</th><th className="r">Entry</th><th className="r">Stop</th><th className="r">Target</th><th>Ended</th><th className="r">R</th><th className="r">Candles held</th></tr></thead>
            <tbody>{[...out.rows].reverse().slice(0, all ? undefined : 25).map((x) => <tr key={`${x.entry_ts}-${x.entry}`}><td>{when(x.entry_ts)}</td><td>{x.direction > 0 ? "Long" : "Short"}</td><td className="cap">{x.grade} {x.entry_type.replace("_", " ")}</td><td className="r num">{price(x.entry)}</td><td className="r num">{price(x.stop)}</td><td className="r num">{price(x.target)}</td><td>{OUTCOME[x.outcome] ?? x.outcome}</td><td className={`r num ${x.r > 0 ? "good" : x.r < 0 ? "bad" : ""}`}>{signed(x.r)}</td><td className="r num">{x.bars_held ?? "–"}</td></tr>)}</tbody></table></div>
          {!all && out.rows.length > 25 && <button type="button" className="btn" onClick={() => setAll(true)}>Show all {out.rows.length}{out.trades > out.rows.length && ` of ${out.trades}`}</button>}
        </section>
        <ul className="limits">{out.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        <p className="muted small">Tested on {out.candles.toLocaleString("en-GB")} stored candles{out.from && `, ${day(out.from)} to ${day(out.to)}`}. A backtest is not a promise.</p>
      </div>)}
    </main>
  );
}
