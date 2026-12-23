"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/Shell";
import { Problem } from "@/components/ui";
import { api, ApiError, TIMEFRAMES, when } from "@/lib/api";

const SOURCE: Record<string, string> = { twelvedata: "Twelve Data", csv: "imported CSV", synthetic: "practice data" };

export default function Settings() {
  const { user, status: s, reloadStatus } = useApp(), router = useRouter();
  const [msg, setMsg] = useState<string | null>(null), [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = e.currentTarget; setBusy(true); setErr(null); setMsg(null);
    try { const r = await api<{ imported: number; skipped: number }>("candles/import", { form: new FormData(f) }); setMsg(`Imported ${r.imported} candles.${r.skipped ? ` Kept ${r.skipped} that Twelve Data had already supplied.` : ""}`); f.reset(); reloadStatus(); }
    catch (x) { setErr((x as ApiError).message); }
    setBusy(false);
  }
  return (
    <main className="page">
      <h1>Settings</h1>
      {s && <section>
        <h2>Price data</h2>
        <p>{s.provider ? `Twelve Data is connected. ${s.credits_used} of ${s.credits_limit} requests used today.` : "Twelve Data is not connected. Add TWELVEDATA_API_KEY to the server's .env file and restart the server."}{s.sources.length > 0 && ` Stored candles come from ${s.sources.map((x) => SOURCE[x] ?? x).join(" and ")}.`}</p>
        {Object.entries(s.errors).map(([tf, e]) => <p key={tf} className="error">{tf}: {e}</p>)}
        {s.timeframes.length > 0 && <div className="scroll"><table><thead><tr><th>Timeframe</th><th className="r">Candles</th><th>From</th><th>To</th></tr></thead><tbody>{s.timeframes.map((t) => <tr key={t.tf}><th>{t.tf}</th><td className="r num">{t.count.toLocaleString("en-GB")}</td><td>{when(t.first)}</td><td>{when(t.last_close)}</td></tr>)}</tbody></table></div>}
        <p className="muted">Times use this device&apos;s time zone, {Intl.DateTimeFormat().resolvedOptions().timeZone}.</p>
      </section>}
      {user.role === "owner" && <section>
        <h2>Import candles</h2>
        <p>Add XAUUSD history from a CSV file with time, open, high, low and close columns. It fills gaps and never replaces Twelve Data prices.</p>
        <form className="import" onSubmit={upload}>
          <label>CSV file<input type="file" name="file" accept=".csv,.txt" required /></label>
          <label>Timeframe<select name="tf" defaultValue="5m">{TIMEFRAMES.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>File time zone<select name="utc_offset" defaultValue="0">{Array.from({ length: 27 }, (_, i) => i - 12).map((h) => <option key={h} value={h * 60}>UTC{h >= 0 ? "+" : "−"}{Math.abs(h)}</option>)}<option value={330}>UTC+5:30</option></select></label>
          <button className="btn gold" disabled={busy}>{busy ? "Importing" : "Import candles"}</button>
        </form>
        {msg && <p role="status">{msg}</p>}{err && <Problem text={err} />}
      </section>}
      {s && <section><h2>AI explanations</h2>
        <p>{s.ai.includes("claude") ? "Claude is connected." : "Claude is not connected. Add ANTHROPIC_API_KEY to the server's .env file and restart the server."}</p>
        <p>{s.ai.includes("chatgpt") ? "ChatGPT is connected." : "ChatGPT is not connected. Add OPENAI_API_KEY to the server's .env file and restart the server."}</p>
        <p className="muted">With both connected, choose one beside Explain this chart. They receive the finished report only, never your trades or account details.</p></section>}
      <section><h2>Account</h2><p>Signed in as {user.email}.</p>
        <button type="button" className="btn" onClick={async () => { try { await api("auth/logout", { method: "POST" }); router.replace("/login"); } catch (e) { setErr((e as ApiError).message); } }}>Sign out everywhere</button></section>
    </main>
  );
}
