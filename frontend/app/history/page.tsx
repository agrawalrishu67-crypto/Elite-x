"use client";
import Link from "next/link";
import { useState } from "react";
import { Verdict as Call, type VerdictRecord } from "@/components/Consensus";
import { Explained, Verdict } from "@/components/Report";
import { Problem } from "@/components/ui";
import { api, ApiError, when, type Analysis } from "@/lib/api";
import { useData } from "@/lib/useData";

export default function History() {
  const [tab, setTab] = useState<"analyses" | "verdicts">("analyses");
  return (
    <main className="page">
      <h1>History</h1>
      <div className="seg" role="group" aria-label="Kind">
        <button type="button" aria-pressed={tab === "analyses"} onClick={() => setTab("analyses")}>Explanations</button>
        <button type="button" aria-pressed={tab === "verdicts"} onClick={() => setTab("verdicts")}>Buy, sell or wait</button>
      </div>
      {tab === "analyses" ? <Explanations /> : <Verdicts />}
    </main>
  );
}

function Verdicts() {
  const { data, error, reload, setData } = useData<VerdictRecord[]>("verdicts");
  const [err, setErr] = useState<string | null>(null);
  async function remove(id: number) {
    try { await api(`verdicts/${id}`, { method: "DELETE" }); setData(data!.filter((v) => v.id !== id)); } catch (e) { setErr((e as ApiError).message); }
  }
  return (
    <>
      {error && <Problem text={error} retry={reload} />}{err && <Problem text={err} />}
      {data?.length === 0 && <p className="lead">Choose Ask both models on the <Link href="/chart">Chart</Link> page and the answer is kept here.</p>}
      <ul className="history">{data?.map((v) => (
        <li key={v.id}><details><summary><span>{when(v.data_ts)}</span><span>{v.tf}</span><span className={`call small ${v.action.toLowerCase()}`}>{v.action}</span></summary>
          <Call c={v.consensus} />
          <p><Link href={`/chart?tf=${v.tf}&until=${v.data_ts}`}>Open this chart in replay</Link> <button type="button" className="link" onClick={() => remove(v.id)}>Delete</button></p>
        </details></li>
      ))}</ul>
    </>
  );
}

function Explanations() {
  const { data, error, reload, setData } = useData<Analysis[]>("analyses");
  const [err, setErr] = useState<string | null>(null), [done, setDone] = useState(false);
  async function more() {
    try { const l = await api<Analysis[]>(`analyses?before=${data!.at(-1)!.id}`); setData([...data!, ...l]); setDone(l.length < 30); } catch (e) { setErr((e as ApiError).message); }
  }
  async function remove(id: number) {
    try { await api(`analyses/${id}`, { method: "DELETE" }); setData(data!.filter((a) => a.id !== id)); } catch (e) { setErr((e as ApiError).message); }
  }
  return (
    <>
      {error && <Problem text={error} retry={reload} />}{err && <Problem text={err} />}
      {data && data.length === 0 && <p className="lead">Choose Explain this chart on the <Link href="/chart">Chart</Link> page and the analysis is kept here, with the exact chart it was written for.</p>}
      <ul className="history">{data?.map((a) => (
        <li key={a.id}><details><summary><span>{when(a.data_ts)}</span><span>{a.tf}</span><span>{a.report.status === "SETUP" ? `${a.report.grade} ${a.report.direction!.toLowerCase()} setup` : "No setup"}</span><span className="muted">{a.report.market_bias}</span></summary>
          <div className="two"><Explained e={a.explanation} /><Verdict r={a.report} /></div>
          <p><Link href={`/chart?tf=${a.tf}&until=${a.data_ts}`}>Open this chart in replay</Link> <button type="button" className="link" onClick={() => remove(a.id)}>Delete analysis</button></p>
        </details></li>
      ))}</ul>
      {data && data.length >= 30 && !done && <button type="button" className="btn" onClick={more}>Show older</button>}
    </>
  );
}
