"use client";
import { price, PROVIDER, type Provider, type Explanation, type Report } from "@/lib/api";

const ENTRY: Record<string, string> = { candlestick: "candlestick entry", fvg: "fair value gap entry", ifvg: "inverse gap entry", fibonacci: "golden zone entry", retest: "retest entry", fake_breakout: "fake breakout entry" };

export function Verdict({ r }: { r: Report }) {
  const setup = r.status === "SETUP";
  return (
    <div className="verdict">
      <h2>{setup ? `${r.grade} ${r.direction!.toLowerCase()} setup` : "No setup"}</h2>
      <p>{setup ? `${r.strategy === "power_of_3" ? "Power of 3" : "Breakout and retest"}, ${ENTRY[r.entry_type!]}. ${r.market_bias} structure.` : r.reasoning}</p>
      {setup && (
        <table className="plan num"><tbody>
          <tr><th>Entry zone</th><td>{price(r.entry_zone![0])} to {price(r.entry_zone![1])}</td></tr>
          <tr className="bad"><th>Stop loss</th><td>{price(r.stop_loss)} <small>{r.stop_pips} pips</small></td></tr>
          {r.take_profit.map((t, i) => <tr key={i} className="good"><th>Target {i + 1}</th><td>{price(t.price)} <small>{t.rr.toFixed(1)}R, {t.source}</small></td></tr>)}
        </tbody></table>
      )}
      {r.conflicts.length > 0 && <ul className="warn">{r.conflicts.map((c) => <li key={c}>{c}</li>)}</ul>}
    </div>
  );
}

export function Details({ r }: { r: Report }) {
  const z = r.premium_discount;
  const rows: [string, React.ReactNode][] = [
    ["Structure", r.market_structure], ["Power of 3", r.power_of_3.text], ["Liquidity", r.liquidity_analysis], ["Gaps", r.fvg_analysis],
    ["Position", z ? `Price is in ${z.name.startsWith("above") || z.name.startsWith("below") ? `the area ${z.name}` : z.name}. Last swing range ${price(z.low)} to ${price(z.high)}.` : "No complete swing range yet."],
  ];
  const shapes = r.chart_patterns ?? [];
  const say = (p: Report["chart_patterns"][number]) =>
    p.state === "forming" ? `${p.label}, still forming` :
    p.state === "confirmed" ? `${p.label} broke ${p.direction > 0 ? "up" : "down"} through ${price(p.level)}, ${p.candles_ago} candles ago` :
    p.state === "failed" ? `${p.label} failed, ${p.candles_ago} candles ago` : `${p.label} ran out of time`;
  return (
    <>
      <dl className="facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {shapes.length > 0 && <><h3>Chart patterns on screen</h3><ul>{shapes.map((p, i) => <li key={`${p.name}${i}`}>{say(p)}</li>)}</ul></>}
      <h3>{r.status === "SETUP" ? "Conditions met" : "What to wait for"}</h3>
      <ul>{r.confirmation_conditions.map((c) => <li key={c}>{c}</li>)}</ul>
      {r.invalidation_conditions.length > 0 && <><h3>What would prove it wrong</h3><ul>{r.invalidation_conditions.map((c) => <li key={c}>{c}</li>)}</ul></>}
    </>
  );
}

export function Explained({ e }: { e: Explanation }) {
  return (
    <div className="explained">
      <h3>{e.headline}</h3>
      <p>{e.what_happened}</p>
      <p>{e.setup}</p>
      {e.risks.length > 0 && <><h4>Risks</h4><ul>{e.risks.map((x) => <li key={x}>{x}</li>)}</ul></>}
      {e.watch_next.length > 0 && <><h4>Watch next</h4><ul>{e.watch_next.map((x) => <li key={x}>{x}</li>)}</ul></>}
      <p className="muted small">{e.source !== "rules" ? `Written by ${PROVIDER[e.source as Provider] ?? e.source} from the measured report. Every number was checked against it.` : e.notice}</p>
    </div>
  );
}
