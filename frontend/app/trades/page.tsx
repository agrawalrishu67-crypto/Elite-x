"use client";
import { BaselineSeries, ColorType, createChart, type UTCTimestamp } from "lightweight-charts";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Problem } from "@/components/ui";
import { api, ApiError, pct, price, signed, when, type Summary } from "@/lib/api";
import { useData } from "@/lib/useData";

type Row = { id: number; direction: number; lots: number; open_ts: number; close_ts: number; open_price: number; close_price: number; sl: number | null; net: number; r: number | null; session: string; trend: string | null; setup: string | null; note: string };
type Data = { n: number; money: Summary; total: number; r: Summary | null; with_stop: number; covered: number; equity: { ts: number; value: number }[]; groups: Record<string, (Summary & { name: string })[]>; findings: { level: string; title: string; text: string }[]; trades: Row[]; note: string };
const ZONES = Array.from({ length: 27 }, (_, i) => i - 12);

function Equity({ data }: { data: Data["equity"] }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const c = createChart(el.current!, { autoSize: true, layout: { background: { type: ColorType.Solid, color: "#000" }, textColor: "#a9a498", fontFamily: '"Archivo Variable", sans-serif', fontSize: 11 }, grid: { vertLines: { visible: false }, horzLines: { color: "#12100b" } }, rightPriceScale: { borderColor: "#2a2519" }, timeScale: { borderColor: "#2a2519" } });
    const s = c.addSeries(BaselineSeries, { baseValue: { type: "price", price: 0 }, topLineColor: "#d4a63a", topFillColor1: "rgba(212,166,58,.25)", topFillColor2: "rgba(212,166,58,0)", bottomLineColor: "#cf6a4c", bottomFillColor1: "rgba(207,106,76,0)", bottomFillColor2: "rgba(207,106,76,.25)", lineWidth: 2 });
    let last = 0;
    s.setData(data.map((p) => ({ time: (last = Math.max(p.ts, last + 1)) as UTCTimestamp, value: p.value })));
    c.timeScale().fitContent();
    return () => c.remove();
  }, [data]);
  return <div ref={el} className="equity" role="img" aria-label={`Running total, ending at ${signed(data.at(-1)?.value)}`} />;
}

function Note({ t }: { t: Row }) {
  const [v, setV] = useState(t.note), [saved, setSaved] = useState(t.note), [err, setErr] = useState<string | null>(null);
  return <>
    <input aria-label={`Note for the trade opened ${when(t.open_ts)}`} maxLength={2000} placeholder="Add a note" value={v} onChange={(e) => setV(e.target.value)}
      onBlur={async () => { if (v === saved) return; try { await api(`trades/${t.id}`, { method: "PATCH", json: { note: v } }); setSaved(v); setErr(null); } catch (e) { setErr((e as ApiError).message); } }} />
    {err && <small className="error" role="alert">{err}</small>}
  </>;
}

export default function Trades() {
  const { data: d, error, reload } = useData<Data>("trades");
  const [offset, setOffset] = useState("180"), [msg, setMsg] = useState<string | null>(null), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false), [sure, setSure] = useState(false), [all, setAll] = useState(false);
  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget, body = new FormData(form);
    setBusy(true); setErr(null); setMsg(null);
    try {
      const r = await api<{ gold: number; other_symbols: number; unreadable: number }>("trades/import", { form: body });
      setMsg(`Imported ${r.gold} XAUUSD trades.${r.other_symbols ? ` Skipped ${r.other_symbols} in other symbols.` : ""}${r.unreadable ? ` ${r.unreadable} rows could not be read.` : ""}`);
      form.reset(); reload();
    } catch (x) { setErr((x as ApiError).message); }
    setBusy(false);
  }
  const m = d?.money;
  return (
    <main className="page">
      <h1>My trades</h1>
      <form className="import" onSubmit={upload}>
        <label>MetaTrader report (HTML or XLSX) or a CSV file<input type="file" name="file" required accept=".html,.htm,.xlsx,.csv" /></label>
        <label>Broker server time<select name="utc_offset" value={offset} onChange={(e) => setOffset(e.target.value)}>{ZONES.map((h) => <option key={h} value={h * 60}>UTC{h >= 0 ? "+" : "−"}{Math.abs(h)}</option>)}<option value={330}>UTC+5:30</option></select></label>
        <button className="btn gold" disabled={busy}>{busy ? "Importing" : "Import trades"}</button>
        <p className="muted small">In MetaTrader 5, open History, right-click, choose Report. Many brokers run on UTC+2 in winter and UTC+3 in summer; compare a trade time with your clock if unsure. Importing the same file again updates it without duplicates.</p>
      </form>
      {msg && <p role="status">{msg}</p>}{err && <Problem text={err} />}{error && <Problem text={error} retry={reload} />}
      {d && d.n === 0 && <p className="lead">Import your history to see your win rate against what your wins and losses need, when you trade best, and whether your entries matched the lecture rules.</p>}
      {d && m && d.n > 0 && <>
        <section>
          <h2>{d.n} trades, {signed(d.total)} in total</h2>
          <Equity data={d.equity} />
          <dl className="figures num">
            <div><dt>Win rate</dt><dd>{pct(m.win_rate)}</dd><small>likely {pct(m.win_low)} to {pct(m.win_high)}</small></div>
            <div><dt>Average per trade</dt><dd>{signed(m.expectancy)}</dd><small>{m.exp_low == null ? "too few trades" : `likely ${signed(m.exp_low)} to ${signed(m.exp_high)}`}</small></div>
            <div><dt>Profit factor</dt><dd>{m.profit_factor == null ? "–" : m.profit_factor.toFixed(2)}</dd><small>money won per 1 lost</small></div>
            <div><dt>Largest drop</dt><dd>{m.max_drawdown.toFixed(2)}</dd><small>from a peak</small></div>
            <div><dt>Average R</dt><dd>{d.r ? signed(d.r.expectancy) : "–"}</dd><small>{d.r?.n ?? 0} trades with a usable stop</small></div>
          </dl>
          <p className="muted">{m.verdict === "Not distinguishable from zero" ? "This record is still consistent with having no edge either way." : m.verdict === "Too few examples" ? "Under 30 trades is too few to judge the method." : m.verdict === "Positive after costs" ? "The result is positive beyond what luck usually explains." : "The result is negative beyond what luck usually explains."}</p>
        </section>
        {d.findings.length > 0 && <section><h2>What stands out</h2><ul className="findings">{d.findings.map((f) => <li key={f.title} data-level={f.level}><h3>{f.title}</h3><p>{f.text}</p></li>)}</ul></section>}
        <section>
          <h2>Where the results come from</h2><p>{d.note}</p>
          {d.covered < d.n && <p className="muted">{d.covered} of {d.n} trades fall inside the stored candles and could be compared with the lecture rules. Import older candles in <Link href="/settings">Settings</Link> to cover the rest.</p>}
          <div className="groups">{Object.entries(d.groups).filter(([, v]) => v.length).map(([k, v]) => <div key={k} className="scroll"><table><thead><tr><th>{k}</th><th className="r">Trades</th><th className="r">Won</th><th className="r">Average</th></tr></thead>
            <tbody>{v.map((g) => <tr key={g.name}><th>{g.name}</th><td className="r num">{g.n}{g.n < 30 && <small> few</small>}</td><td className="r num">{pct(g.win_rate)}</td><td className="r num">{signed(g.expectancy)}</td></tr>)}</tbody></table></div>)}</div>
        </section>
        <section>
          <h2>Every trade</h2>
          <div className="scroll"><table className="trades"><thead><tr><th>Opened</th><th>Side</th><th className="r">Lots</th><th className="r">Entry</th><th className="r">Exit</th><th className="r">Net</th><th className="r">R</th><th>Against the lecture rules</th><th>Note</th></tr></thead>
            <tbody>{(all ? d.trades : d.trades.slice(0, 50)).map((t) => <tr key={t.id}><td>{t.setup ? <Link href={`/chart?tf=5m&until=${t.open_ts - (t.open_ts % 300)}`}>{when(t.open_ts)}</Link> : when(t.open_ts)}</td><td>{t.direction > 0 ? "Buy" : "Sell"}</td><td className="r num">{t.lots}</td><td className="r num">{price(t.open_price)}</td><td className="r num">{price(t.close_price)}</td><td className={`r num ${t.net > 0 ? "good" : t.net < 0 ? "bad" : ""}`}>{signed(t.net)}</td><td className="r num">{signed(t.r)}</td><td>{t.setup ? `${t.setup}${t.trend ? `, ${t.trend.toLowerCase()}` : ""}` : "No candles for this date"}</td><td><Note t={t} /></td></tr>)}</tbody></table></div>
          {!all && d.trades.length > 50 && <button type="button" className="btn" onClick={() => setAll(true)}>Show all {d.trades.length}</button>}
          <p>{sure ? <><span>Delete all {d.n} trades and their notes? This cannot be undone. </span><button type="button" className="btn small" onClick={async () => { try { await api("trades", { method: "DELETE" }); setSure(false); setMsg("Deleted all trades."); reload(); } catch (e) { setErr((e as ApiError).message); } }}>Delete trades</button> <button type="button" className="link" onClick={() => setSure(false)}>Keep them</button></> : <button type="button" className="link" onClick={() => setSure(true)}>Delete all trades</button>}</p>
        </section>
      </>}
    </main>
  );
}
