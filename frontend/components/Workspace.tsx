"use client";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Chart, type ChartHandle, type Layers, type Point, type Tool } from "@/components/Chart";
import { AskBoth } from "@/components/Consensus";
import { PositionSize } from "@/components/PositionSize";
import { Details, Explained, Verdict } from "@/components/Report";
import { useApp } from "@/components/Shell";
import { Check, Problem, TfPicker } from "@/components/ui";
import { api, ApiError, PROVIDER, SECONDS, TIMEFRAMES, when, type Analysis, type ChartData, type Drawing, type Provider, type Tf } from "@/lib/api";
import { useData } from "@/lib/useData";

const LAYERS: [keyof Layers, string][] = [["formations", "Chart patterns"], ["setups", "Setups with stop and target"], ["blocks", "Order blocks"], ["po3", "Power of 3 phases"], ["structure", "BOS and CHoCH"], ["gaps", "Fair value gaps"], ["inverse", "Inverse gaps"], ["liquidity", "Liquidity zones"], ["swings", "Swing labels"]];
export const PATTERNS: [string, string][] = [["bullish_engulfing", "Bullish engulfing"], ["bearish_engulfing", "Bearish engulfing"], ["hammer", "Hammer"], ["shooting_star", "Shooting star"], ["morning_star", "Morning star"], ["evening_star", "Evening star"], ["bullish_pin", "Bullish pin bar"], ["bearish_pin", "Bearish pin bar"], ["bullish_marubozu", "Bullish marubozu"], ["bearish_marubozu", "Bearish marubozu"], ["doji", "Doji"]];
const START: Layers = { blocks: true, formations: true, setups: true, po3: true, structure: true, gaps: true, inverse: false, liquidity: true, swings: false, past: false };

const isTf = (x: string | null): x is Tf => !!x && (TIMEFRAMES as readonly string[]).includes(x);
const local = (ts: number) => { const d = new Date(ts * 1000); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); };

export function Workspace() {
  const { status } = useApp();
  const q = useSearchParams();
  const [tf, setTf] = useState<Tf>(isTf(q.get("tf")) ? (q.get("tf") as Tf) : "5m");
  const [until, setUntil] = useState<number | null>(Number(q.get("until")) || null);
  const [layers, setLayers] = useState(START);
  const [pats, setPats] = useState<Set<string>>(new Set(q.get("pattern") ? [q.get("pattern")!] : ["bullish_engulfing", "bearish_engulfing", "morning_star", "evening_star"]));
  const [tool, setTool] = useState<Tool>(null);
  const [pending, setPending] = useState<Point | null>(null);
  const [note, setNote] = useState<Point | null>(null);
  const [noteText, setNoteText] = useState("");
  const [playing, setPlaying] = useState(false), [speed, setSpeed] = useState(1000);
  const [said, setSaid] = useState<Analysis | null>(null), [writer, setWriter] = useState<Provider | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null);
  const handle = useRef<ChartHandle | null>(null), cursor = useRef<Record<string, number>>({});

  const { data, loadedPath, error, loading, reload } = useData<ChartData>(`chart/${tf}${until ? `?until=${until}` : ""}`, until ? undefined : 60_000);
  const { data: drawings, setData: setDrawings } = useData<Drawing[]>(`annotations/${tf}`);
  const shown = data && data.report.timeframe === tf ? data : null;
  const last = shown?.candles.at(-1), step = SECONDS[tf];

  useEffect(() => { setSaid(null); }, [tf, shown?.report.data_timestamp]);
  useEffect(() => { cursor.current = {}; }, [tf, until]);

  const forward = useCallback(() => { if (shown?.next_until) setUntil(shown.next_until); else setPlaying(false); }, [shown]);
  const back = () => { const k = shown?.candles.at(-2); if (k) { setPlaying(false); setUntil(k.ts + step); } };
  useEffect(() => {
    if (!playing || loading) return;
    const t = setTimeout(forward, speed);
    return () => clearTimeout(t);
  }, [playing, loading, forward, speed]);

  function changeTf(t: Tf) { setTf(t); setPlaying(false); setTool(null); setPending(null); setNote(null); }
  function startReplay() { const ks = shown?.candles; if (ks) setUntil(ks[Math.max(60, ks.length - 120)].ts + step); }
  function exitReplay() { setPlaying(false); setUntil(null); setTool(null); }

  async function save(body: Partial<Drawing>) {
    try {
      const d = await api<Drawing>("annotations", { json: { tf, ...body } });
      setDrawings([...(drawings ?? []), d]); setErr(null);
    } catch (e) { setErr((e as ApiError).message); }
  }
  async function erase(id: number) {
    try { await api(`annotations/${id}`, { method: "DELETE" }); setDrawings((drawings ?? []).filter((d) => d.id !== id)); setErr(null); } catch (e) { setErr((e as ApiError).message); }
  }
  function onPoint(p: Point) {
    if (tool === "pick") { setUntil(p.ts + step); setTool(null); return; }
    if (tool === "line") { save({ kind: "line", t1: p.ts, p1: p.price }); setTool(null); }
    if (tool === "note") { setNote(p); setNoteText(""); setTool(null); }
    if (tool === "box") {
      if (!pending) setPending(p);
      else { save({ kind: "box", t1: pending.ts, p1: pending.price, t2: p.ts, p2: p.price }); setPending(null); setTool(null); }
    }
  }
  const pick = (t: Tool) => { setPending(null); setNote(null); setTool(tool === t ? null : t); };

  const live = useMemo(() => {
    const fs = shown?.overlays.formations ?? [];
    const last = shown?.candles.at(-1)?.ts ?? 0;
    const fresh = last - SECONDS[tf] * 30;
    return fs.filter((f) => f.state === "forming" || (f.to ?? 0) >= fresh).slice(-10).reverse();
  }, [shown, tf]);

  const counts = useMemo(() => {
    const m: Record<string, number[]> = {};
    for (const p of shown?.overlays.patterns ?? []) (m[p.name] ??= []).push(p.known);
    return m;
  }, [shown]);
  function previous(name: string) {
    const l = counts[name];
    if (!l?.length) return;
    const i = cursor.current[name] === undefined ? l.length - 1 : (cursor.current[name] - 1 + l.length) % l.length;
    cursor.current[name] = i;
    setPats(new Set(pats).add(name));
    handle.current?.goTo(l[i]);
  }
  async function explain() {
    setBusy(true); setErr(null);
    try { setSaid(await api<Analysis>("analyses", { json: { tf, until, provider: writer ?? status?.ai[0] ?? null } })); } catch (e) { setErr((e as ApiError).message); }
    setBusy(false);
  }

  return (
    <main className="work">
      <aside className="rail" aria-label="Chart layers">
        <details open className="group"><summary>Show on chart</summary>
          {LAYERS.map(([k, l]) => <Check key={k} checked={layers[k]} onChange={(v) => setLayers({ ...layers, [k]: v })}>{l}</Check>)}
          <Check checked={layers.past} onChange={(v) => setLayers({ ...layers, past: v })}>Include finished ones</Check>
        </details>
        <details open className="group"><summary>Chart patterns on screen</summary>
          {!live.length && <p className="muted small">Nothing is forming or has settled in the last candles.</p>}
          {live.map((f) => (
            <div key={`${f.name}${f.known}`} className="prow">
              <button type="button" className="link ellipsis" title={`Go to the ${f.label.toLowerCase()}`} onClick={() => handle.current?.goTo(f.to ?? f.known)}>{f.label}</button>
              <span className={`state ${f.state}`}>{f.state === "forming" ? "forming" : f.state === "confirmed" ? (f.direction > 0 ? "broke up" : "broke down") : f.state}</span>
            </div>
          ))}
          <p className="muted small">A shape counts as confirmed only when a candle closes through its line. Until then it is just a shape.</p>
        </details>
        <details open className="group"><summary>Candle patterns</summary>
          {PATTERNS.map(([k, l]) => (
            <div key={k} className="prow">
              <Check checked={pats.has(k)} onChange={(v) => { const s = new Set(pats); if (v) s.add(k); else s.delete(k); setPats(s); }}>{l}</Check>
              <button type="button" className="count num" disabled={!counts[k]?.length} title="Go to the previous example" aria-label={`Go to the previous ${l.toLowerCase()}, ${counts[k]?.length ?? 0} found`} onClick={() => previous(k)}>{counts[k]?.length ?? 0}</button>
            </div>
          ))}
          <p className="muted small">Select a number to step back through past examples.</p>
        </details>
        <details open className="group"><summary>Drawings</summary>
          <div className="tools">
            {(["line", "box", "note"] as const).map((t) => <button key={t} type="button" className="btn small" aria-pressed={tool === t} onClick={() => pick(t)} disabled={!shown}>{t === "line" ? "Line" : t === "box" ? "Box" : "Note"}</button>)}
          </div>
          {drawings?.map((d) => (
            <div key={d.id} className="prow"><span className="ellipsis num">{d.kind === "line" ? "Line" : d.kind === "box" ? "Box" : d.text} {d.p1.toFixed(2)}</span>
              <button type="button" className="link" aria-label={`Delete ${d.kind} at ${d.p1.toFixed(2)}`} onClick={() => erase(d.id)}>Delete</button></div>
          ))}
        </details>
      </aside>

      <section className="stage" aria-label="Chart">
        <div className="bar">
          <h1>XAUUSD</h1>
          <TfPicker value={tf} onChange={changeTf} />
          <span className="grow" />
          {shown && !until && <button type="button" className="btn small" onClick={() => handle.current?.latest()}>Latest candle</button>}
          <button type="button" className="btn small" aria-pressed={!!until} onClick={() => (until ? exitReplay() : startReplay())} disabled={!until && !shown}>{until ? "Leave replay" : "Replay"}</button>
        </div>
        {error && !shown && <div className="hole"><Problem text={error} retry={reload} /></div>}
        {error && shown && <Problem text={error} retry={reload} />}
        {shown?.error && status?.provider && <p className="error" role="status">{shown.error}</p>}
        {tool && <p className="hint" role="status">{tool === "pick" ? "Click the candle where the replay should start." : tool === "line" ? "Click a price to place the line." : tool === "note" ? "Click where the note belongs." : pending ? "Click the opposite corner." : "Click the first corner of the box."}</p>}
        {note && (
          <form className="hint" onSubmit={(e) => { e.preventDefault(); if (noteText.trim()) { save({ kind: "note", t1: note.ts, p1: note.price, text: noteText.trim() }); setNote(null); } }}>
            <label className="inline">Note at {note.price.toFixed(2)} <input autoFocus maxLength={200} value={noteText} onChange={(e) => setNoteText(e.target.value)} /></label>
            <button className="btn small">Save note</button><button type="button" className="link" onClick={() => setNote(null)}>Cancel</button>
          </form>
        )}
        {shown ? <Chart data={shown} tf={tf} layers={layers} patterns={pats} drawings={drawings ?? []} tool={tool} pending={pending} onPoint={onPoint} handle={handle} follow={!!until} />
          : !error && <div className="hole"><p className="muted">Loading {tf} candles</p></div>}
        {until && (
          <div className="replay" role="group" aria-label="Replay controls">
            <button type="button" className="btn small" onClick={back} disabled={loading}>Back</button>
            <button type="button" className="btn small gold" onClick={() => setPlaying(!playing)} disabled={!playing && !shown?.next_until}>{playing ? "Pause" : "Play"}</button>
            <button type="button" className="btn small" onClick={() => { setPlaying(false); forward(); }} disabled={!shown?.next_until || loading}>Next candle</button>
            <label className="inline">Speed <select value={speed} onChange={(e) => setSpeed(+e.target.value)}><option value={2000}>Slow</option><option value={1000}>Normal</option><option value={250}>Fast</option></select></label>
            <label className="inline">Go to <input type="datetime-local" value={last ? local(last.ts + step) : ""} onChange={(e) => { const t = Date.parse(e.target.value) / 1000; if (t > 0) { setPlaying(false); setUntil(t); } }} /></label>
            <button type="button" className="btn small" aria-pressed={tool === "pick"} onClick={() => pick("pick")}>Pick a candle</button>
            <p className="muted small">Everything on screen uses only candles closed by this time.</p>
          </div>
        )}
        {shown && shown.missing > 0 && <p className="muted small pad">{shown.missing === 500 ? "At least 500" : shown.missing} candles are missing from this window during market hours, so nearby patterns may be affected.</p>}
      </section>

      <aside className="panel" aria-label="Analysis">
        {shown && <>
          <p className="muted small">{loadedPath?.includes("until=") ? "Replay, as it stood at" : "Closed candles up to"} {when(shown.report.data_timestamp)}</p>
          <Verdict r={shown.report} />
          {status && status.ai.length > 1 && <div className="seg" role="group" aria-label="Written by">{status.ai.map((a) => <button key={a} type="button" aria-pressed={a === (writer ?? status.ai[0])} onClick={() => setWriter(a)}>{PROVIDER[a]}</button>)}</div>}
          <button type="button" className="btn gold wide" onClick={explain} disabled={busy}>{busy ? "Writing the explanation" : "Explain this chart"}</button>
          {err && <p className="error" role="alert">{err}</p>}
          {said ? <div role="status"><Explained e={said.explanation} /></div> : status && !status.ai.length && <p className="muted small">No AI is connected, so explanations use fixed wording. Settings shows how to connect Claude or ChatGPT.</p>}
          <AskBoth tf={tf} until={until} ready={(status?.ai.length ?? 0) > 1} />
          <Details r={shown.report} />
          <PositionSize r={shown.report} />
          <p className="muted small">Analysis and education only. A setup means the lecture rules matched; it is not a win probability. Measured results are in Statistics.</p>
        </>}
      </aside>
    </main>
  );
}
