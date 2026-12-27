"use client";
import Link from "next/link";
import { useState } from "react";
import { Chart, type Layers } from "@/components/Chart";
import { Problem } from "@/components/ui";
import { TIMEFRAMES, price, when, type ChartData, type Tf } from "@/lib/api";
import { useData } from "@/lib/useData";

type Multi = { bias: string; summary: string; conflicts: string[]; rows: { timeframe: Tf; role: string; bias: string; phase: string; status: string; zone: string | null; price: number; atr: number; closed_at: number }[] };
const LAYERS: Layers = { blocks: false, formations: false, setups: true, po3: false, structure: true, gaps: true, inverse: false, liquidity: false, swings: false, past: false };
const NONE = new Set<string>();
const PHASE: Record<string, string> = { none: "None", accumulation: "Accumulation", manipulation: "Manipulation", distribution: "Distribution" };

function Pane({ start }: { start: Tf }) {
  const [tf, setTf] = useState(start);
  const { data, error, reload } = useData<ChartData>(`chart/${tf}?bars=600`, 60_000);
  const d = data?.report.timeframe === tf ? data : null;
  return (
    <section className="pane" aria-label={`${tf} chart`}>
      <div className="bar">
        <label className="inline">Timeframe <select value={tf} onChange={(e) => setTf(e.target.value as Tf)}>{TIMEFRAMES.map((t) => <option key={t}>{t}</option>)}</select></label>
        {d && <span>{d.report.market_bias}</span>}
        <span className="grow" /><Link href={`/?tf=${tf}`}>Open full chart</Link>
      </div>
      {d ? <Chart data={d} tf={tf} layers={LAYERS} patterns={NONE} compact /> : <div className="hole">{error ? <Problem text={error} retry={reload} /> : <p className="muted">Loading {tf} candles</p>}</div>}
    </section>
  );
}

export default function Compare() {
  const { data: m, error, reload } = useData<Multi>("multi", 60_000);
  return (
    <main className="page wide">
      <h1>Compare timeframes</h1>
      {error && <Problem text={error} retry={reload} />}
      {m && <>
        <p className="lead">{m.summary}</p>
        {m.conflicts.length > 0 && <ul className="warn">{m.conflicts.map((c) => <li key={c}>{c}</li>)}</ul>}
      </>}
      <div className="panes"><Pane start="4h" /><Pane start="1h" /><Pane start="15m" /><Pane start="5m" /></div>
      {m && m.rows.length > 0 && <div className="scroll"><table>
        <thead><tr><th>Timeframe</th><th>Used for</th><th>Structure</th><th>Power of 3 phase</th><th>Price position</th><th>Setup</th><th className="r">Average range</th><th>Closed at</th></tr></thead>
        <tbody>{m.rows.map((r) => <tr key={r.timeframe}><th>{r.timeframe}</th><td>{r.role}</td><td>{r.bias}</td><td>{PHASE[r.phase] ?? r.phase}</td><td className="cap">{r.zone ?? "Unknown"}</td><td>{r.status === "SETUP" ? "Yes" : "No"}</td><td className="r num">{price(r.atr)}</td><td>{when(r.closed_at)}</td></tr>)}</tbody>
      </table></div>}
    </main>
  );
}
