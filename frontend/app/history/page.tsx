"use client";
import Link from "next/link";
import { useState } from "react";
import { Explained, Verdict } from "@/components/Report";
import { Problem } from "@/components/ui";
import { api, ApiError, when, type Analysis } from "@/lib/api";
import { useData } from "@/lib/useData";

export default function History() {
  const { data, error, reload, setData } = useData<Analysis[]>("analyses");
  const [err, setErr] = useState<string | null>(null), [done, setDone] = useState(false);
  async function more() {
    try { const l = await api<Analysis[]>(`analyses?before=${data!.at(-1)!.id}`); setData([...data!, ...l]); setDone(l.length < 30); } catch (e) { setErr((e as ApiError).message); }
  }
  async function remove(id: number) {
    try { await api(`analyses/${id}`, { method: "DELETE" }); setData(data!.filter((a) => a.id !== id)); } catch (e) { setErr((e as ApiError).message); }
  }
  return (
    <main className="page">
      <h1>History</h1>
      {error && <Problem text={error} retry={reload} />}{err && <Problem text={err} />}
      {data && data.length === 0 && <p className="lead">Choose Explain this chart on the <Link href="/">Chart</Link> page and the analysis is kept here, with the exact chart it was written for.</p>}
      <ul className="history">{data?.map((a) => (
        <li key={a.id}><details><summary><span>{when(a.data_ts)}</span><span>{a.tf}</span><span>{a.report.status === "SETUP" ? `${a.report.grade} ${a.report.direction!.toLowerCase()} setup` : "No setup"}</span><span className="muted">{a.report.market_bias}</span></summary>
          <div className="two"><Explained e={a.explanation} /><Verdict r={a.report} /></div>
          <p><Link href={`/?tf=${a.tf}&until=${a.data_ts}`}>Open this chart in replay</Link> <button type="button" className="link" onClick={() => remove(a.id)}>Delete analysis</button></p>
        </details></li>
      ))}</ul>
      {data && data.length >= 30 && !done && <button type="button" className="btn" onClick={more}>Show older</button>}
    </main>
  );
}
