"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Problem, TfPicker } from "@/components/ui";
import { price, Tf, when } from "@/lib/api";
import { useData } from "@/lib/useData";

type Target = { price: number; source: string; rr: number };
type Report = {
  status: string; direction: string | null; grade: string | null; strategy: string | null; entry_type: string | null;
  entry_zone: [number, number] | null; stop_loss: number | null; stop_pips: number | null; take_profit: Target[];
  risk_reward: number | null; market_bias: string; price: number; reasoning: string;
  confirmation_conditions: string[]; invalidation_conditions: string[]; conflicts: string[]; data_timestamp: number;
};
type Now = {
  action: "BUY" | "SELL" | "WAIT"; tf: Tf; report: Report; price_action: string; patterns: string[];
  last_closed: { ts: number; o: number; h: number; l: number; c: number; closed_at: number };
  forming: { ts: number; o: number; h: number; l: number; c: number; closes_at: number; seconds_left: number } | null;
  market_open: boolean; higher_timeframes: Record<string, string>; source: string; reminder: string;
  plan: { lots: number; budget: number; loss: number; stop_distance: number; targets: { price: number; rr: number; profit: number }[]; warnings: string[] } | null;
};

const SETUP = (r: Report) =>
  r.strategy === "power_of_3" ? "Power of 3" : r.strategy === "breakout_retest" ? "Breakout and retest" : null;
const ENTRY: Record<string, string> = { candlestick: "candlestick", fvg: "fair value gap", ifvg: "inverse gap", fibonacci: "golden zone", retest: "retest", fake_breakout: "fake breakout" };

function Countdown({ to }: { to: number }) {
  const [left, setLeft] = useState(() => to - Math.floor(Date.now() / 1000));
  useEffect(() => {
    setLeft(to - Math.floor(Date.now() / 1000));
    const t = setInterval(() => setLeft(to - Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(t);
  }, [to]);
  if (left <= 0) return <>closing now</>;
  return <>closes in {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</>;
}

export default function TradeNow() {
  const [tf, setTf] = useState<Tf>("5m");
  const { data, error, reload } = useData<Now>(`now/${tf}`, 30000);
  const r = data?.report;
  const live = data?.forming ?? null;
  const dir = data?.action === "BUY" ? 1 : data?.action === "SELL" ? -1 : 0;
  return (
    <main className="page">
      <h1>The trade</h1>
      <p className="lead">One screen: the candle forming now, the price action behind it, and whether the rules give you a trade. Nothing is a prediction, and nothing is placed for you.</p>
      <TfPicker value={tf} onChange={setTf} label="Timeframe" />
      {error && <Problem text={error} retry={reload} />}
      {data && r && <>
        <section className={`callnow ${data.action.toLowerCase()}`}>
          <div className="verdict-big">
            <strong>{data.action}</strong>
            <span>{data.action === "WAIT" ? "No setup to take right now" : `${SETUP(r)} ${r.grade === "A+" ? "A+" : "regular"} setup, ${ENTRY[r.entry_type ?? ""] ?? r.entry_type} entry`}</span>
          </div>
          {data.action === "WAIT" && <p>{r.reasoning}</p>}
          {r.conflicts.map((c) => <p key={c} className="judgement no">{c}</p>)}
        </section>

        <section>
          <h2>Right now</h2>
          <dl className="figures">
            <div><dt>Last closed {tf}</dt><dd>{price(data.last_closed.c)}</dd><small>{when(data.last_closed.closed_at)}</small></div>
            <div><dt>Candle forming</dt><dd>{live ? price(live.c) : "–"}</dd><small>{live ? <Countdown to={live.closes_at} /> : data.market_open ? "waiting for the next price" : "the market is closed"}</small></div>
            <div><dt>Structure</dt><dd>{r.market_bias}</dd><small>on {tf}</small></div>
            {Object.entries(data.higher_timeframes).map(([k, v]) => <div key={k}><dt>{k} structure</dt><dd>{v}</dd><small>higher timeframe</small></div>)}
          </dl>
          <p>{data.price_action}</p>
          {live && <p className="muted small">The forming candle is not confirmed. The rules only read candles that have closed, so this one changes nothing until {when(live.closes_at)}.</p>}
        </section>

        {data.action !== "WAIT" && r.entry_zone && r.stop_loss !== null && <section>
          <h2>Entry, stop and targets</h2>
          <dl className="figures">
            <div><dt>Side</dt><dd className={dir > 0 ? "good" : "bad"}>{data.action}</dd><small>{r.direction}</small></div>
            <div><dt>Entry</dt><dd>{price(r.entry_zone[0])} – {price(r.entry_zone[1])}</dd><small>at the open after the signal candle</small></div>
            <div><dt>Stop loss</dt><dd>{price(r.stop_loss)}</dd><small>{r.stop_pips} pips away</small></div>
            {r.take_profit.map((t, i) => <div key={t.price}><dt>Target {i + 1}</dt><dd>{price(t.price)}</dd><small>{t.rr.toFixed(2)}R, {t.source}</small></div>)}
            {data.plan && <div><dt>Size</dt><dd>{data.plan.lots} lots</dd><small>risking {data.plan.loss.toFixed(2)} of your balance</small></div>}
          </dl>
          {!data.plan && <p className="muted">Set your account balance on the <Link href="/risk">Risk</Link> page and the size appears here.</p>}
          {data.plan?.warnings.map((w) => <p key={w} className="judgement no">{w}</p>)}
          <h3>Before you take it</h3>
          <ul className="ticks">{r.confirmation_conditions.map((c) => <li key={c}>{c}</li>)}</ul>
          <h3>What kills it</h3>
          <ul className="ticks bad-list">{r.invalidation_conditions.map((c) => <li key={c}>{c}</li>)}</ul>
        </section>}

        {data.action === "WAIT" && <section>
          <h2>What would give you a trade</h2>
          <ul className="ticks">{r.confirmation_conditions.map((c) => <li key={c}>{c}</li>)}</ul>
        </section>}

        <p className="muted small">
          {data.reminder} Prices from {data.source}, last closed candle {when(r.data_timestamp)}. {data.market_open ? "" : "The market is closed, so this will not change until it opens. "}
          <Link href={`/chart?tf=${tf}`}>Open the full chart</Link>
        </p>
      </>}
    </main>
  );
}
