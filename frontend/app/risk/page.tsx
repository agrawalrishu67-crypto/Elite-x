"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Problem } from "@/components/ui";
import { api, ApiError, when } from "@/lib/api";
import { useData } from "@/lib/useData";

type Limits = { balance: number; risk_pct: number; daily_loss_pct: number; weekly_loss_pct: number; max_trades_day: number; cost: number; contract_oz: number; lot_step: number };
type Status = {
  balance: number; trading_day_note: string; risk_per_trade: number; stops: string[]; last_import: number | null; caveat: string;
  day: { loss: number; used: number; cap: number; share: number; trades: number; max_trades: number };
  week: { loss: number; used: number; cap: number; share: number };
};

function Bar({ used, cap, label }: { used: number; cap: number; label: string }) {
  const share = cap > 0 ? Math.min(1, used / cap) : 0;
  return (
    <div className="limitbar">
      <div className="bar"><span>{label}</span><span className="grow" /><span className="num">{used.toFixed(2)} of {cap.toFixed(2)}</span></div>
      <div className="track" role="img" aria-label={`${label}: ${used.toFixed(2)} used of ${cap.toFixed(2)}`}><i style={{ width: `${share * 100}%` }} data-full={share >= 1 || undefined} /></div>
    </div>
  );
}

export default function Risk() {
  const { data: st, error, reload } = useData<Status>("risk/status");
  const { data: saved } = useData<Limits>("limits");
  const [f, setF] = useState<Limits | null>(null);
  const [msg, setMsg] = useState<string | null>(null), [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (saved && !f) setF(saved); }, [saved, f]);
  const field = (k: keyof Limits, label: string, hint?: string) => (
    <label>{label}<input type="number" step="any" min="0" inputMode="decimal" value={f![k]} onChange={(e) => setF({ ...f!, [k]: e.target.value === "" ? 0 : +e.target.value })} />{hint && <small>{hint}</small>}</label>
  );
  return (
    <main className="page">
      <h1>Risk</h1>
      <p className="lead">Decide these limits now, while nothing is at stake. The chart uses them when it sizes a trade.</p>
      {error && <Problem text={error} retry={reload} />}
      {st && st.balance > 0 && <section>
        <h2>Where today stands</h2>
        {st.stops.map((s) => <p key={s} className="judgement no">{s}</p>)}
        {!st.stops.length && <p className="judgement ok">Inside every limit</p>}
        <Bar used={st.day.used} cap={st.day.cap} label="Lost today" />
        <Bar used={st.week.used} cap={st.week.cap} label="Lost this week" />
        <p>{st.day.trades} of {st.day.max_trades} trades today. Risk allowed on one trade: {st.risk_per_trade.toFixed(2)}.</p>
        <p className="muted small">{st.trading_day_note} {st.caveat} {st.last_import ? `Your last imported trade closed ${when(st.last_import)}.` : "You have not imported any trades yet."} <Link href="/trades">Import trades</Link></p>
      </section>}
      {f && <section>
        <h2>My limits</h2>
        <form className="limits" onSubmit={async (e) => {
          e.preventDefault(); setMsg(null); setErr(null);
          try { await api("limits", { method: "PUT", json: f }); setMsg("Saved."); reload(); } catch (x) { setErr((x as ApiError).message); }
        }}>
          <div className="grid2">
            {field("balance", "Account balance, USD")}
            {field("risk_pct", "Risk on one trade, %", "1% or less is the usual advice")}
            {field("daily_loss_pct", "Stop for the day after losing, %")}
            {field("weekly_loss_pct", "Stop for the week after losing, %")}
            {field("max_trades_day", "Most trades in a day")}
            {field("cost", "Spread and slippage, USD an ounce", "What your broker really charges")}
            {field("contract_oz", "Ounces in one lot", "100 at most brokers")}
            {field("lot_step", "Smallest lot step", "0.01 at most brokers")}
          </div>
          <button className="btn gold">Save limits</button>
        </form>
        {msg && <p role="status">{msg}</p>}{err && <Problem text={err} />}
      </section>}
      {st && st.balance === 0 && <p>Set your balance above and this page will track what today and this week have cost, against the limits you chose.</p>}
      <p className="muted small">Totals come from imported closed trades only. Nothing here places or closes a trade.</p>
    </main>
  );
}
