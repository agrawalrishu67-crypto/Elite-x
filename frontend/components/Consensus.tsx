"use client";
import { useState } from "react";
import { api, ApiError, type Tf } from "@/lib/api";

type Stance = string;
type Model = { name: string; action: string; headline: string; reasons: string[]; against: string[]; missing_evidence: string[]; stances: Record<string, Stance> };
export type Consensus = {
  action: "BUY" | "SELL" | "WAIT"; explanation: string; rules_action: string; models: Record<string, Model>; problems: string[];
  agreements: { factor: string; stance: Stance }[]; disagreements: Record<string, string>[]; missing_evidence: string[]; notice: string;
};
export type VerdictRecord = { id: number; created_at: string; tf: Tf; data_ts: number; action: string; consensus: Consensus };

const WORD: Record<string, string> = { "supports buying": "Buy", "supports selling": "Sell", "neutral or unclear": "Unclear" };

export function Verdict({ c }: { c: Consensus }) {
  const models = Object.values(c.models);
  return (
    <div className="consensus">
      <p className={`call ${c.action.toLowerCase()}`}>{c.action}</p>
      <p>{c.explanation}</p>
      {c.problems.map((p) => <p key={p} className="error">{p}</p>)}
      {models.length > 0 && (
        <div className="opinions">
          {models.map((m) => (
            <div key={m.name}>
              <h4>{m.name} says {m.action}</h4>
              <p>{m.headline}</p>
              {m.reasons.length > 0 && <ul>{m.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
              {m.against.length > 0 && <ul className="warn">{m.against.map((r) => <li key={r}>{r}</li>)}</ul>}
            </div>
          ))}
        </div>
      )}
      {models.length === 2 && (
        <table className="factors"><thead><tr><th>Factor</th>{models.map((m) => <th key={m.name}>{m.name}</th>)}<th>Same?</th></tr></thead>
          <tbody>
            {[...c.agreements.map((a) => ({ factor: a.factor, same: true, v: [a.stance, a.stance] })),
              ...c.disagreements.map((d) => ({ factor: d.factor, same: false, v: models.map((m) => d[m.name]) }))]
              .map((r) => <tr key={r.factor} className={r.same ? "" : "differ"}><th className="cap">{r.factor}</th>{r.v.map((v, i) => <td key={i}>{WORD[v] ?? v}</td>)}<td>{r.same ? "Agree" : "Differ"}</td></tr>)}
          </tbody></table>
      )}
      {c.missing_evidence.length > 0 && <><h4>What neither model could check</h4><ul>{c.missing_evidence.map((m) => <li key={m}>{m}</li>)}</ul></>}
      <p className="muted small">{c.notice}</p>
    </div>
  );
}

export function AskBoth({ tf, until, ready }: { tf: Tf; until: number | null; ready: boolean }) {
  const [out, setOut] = useState<VerdictRecord | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  return (
    <section className="tool open">
      <h3>Buy, sell or wait</h3>
      <p className="muted small">Claude and ChatGPT judge this report on their own. The answer is a direction only when they agree with each other and with the rules.</p>
      <button type="button" className="btn wide" disabled={busy} onClick={async () => {
        setBusy(true); setErr(null);
        try { setOut(await api<VerdictRecord>("verdicts", { json: { tf, until } })); } catch (e) { setErr((e as ApiError).message); }
        setBusy(false);
      }}>{busy ? "Both models are reading the report" : "Ask both models"}</button>
      {!ready && <p className="muted small">Both keys are needed for a direction. With one or none, the answer is always WAIT.</p>}
      {err && <p className="error" role="alert">{err}</p>}
      {out && <div role="status"><Verdict c={out.consensus} /></div>}
    </section>
  );
}
