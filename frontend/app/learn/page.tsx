"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Candles } from "@/components/Candles";
import { Problem, RangeBar, TfPicker } from "@/components/ui";
import { pct, price, SECONDS, signed, when, type Tf } from "@/lib/api";
import { useData } from "@/lib/useData";

type Side = { trigger: string; path: string; supports: string[]; against: string[]; invalidated_by: string };
type Lesson = {
  timeframe: Tf; forming: boolean; candle: { ts: number; o: number; h: number; l: number; c: number }; seconds_left: number | null; share: { body: number; upper: number; lower: number }; reading: string; last_patterns: string[];
  bullish: Side; bearish: Side; limits: string[];
  similar: { n: number; up: number; rate_up: number; low: number; high: number; base_up: number; clear: boolean; median_range: number; examples: { ts: number; next_direction: number; next_move: number }[] };
};

const PATTERNS: { key: string; name: string; rows: number[][]; forms: string; means: string; fails: string }[] = [
  { key: "doji", name: "Doji", rows: [[30, 58, 26, 54], [55, 86, 26, 56]], forms: "Open and close finish almost level, with wicks on both sides.", means: "Neither side won the candle. It marks a pause, not a direction.", fails: "In a quiet range dojis appear constantly and mean nothing." },
  { key: "bullish_engulfing", name: "Engulfing", rows: [[72, 76, 50, 54], [56, 60, 34, 38], [36, 84, 32, 80]], forms: "The body covers the whole body of the candle before it, in the opposite direction.", means: "The other side took back everything the last candle gained.", fails: "In the middle of a range, or when the candle is already so large that the stop is far away." },
  { key: "hammer", name: "Hammer", rows: [[88, 92, 66, 70], [70, 74, 50, 54], [54, 66, 14, 64]], forms: "After a fall, a small body near the top with a lower wick at least twice its size.", means: "Sellers pushed down and were bought back before the close.", fails: "When the next candle closes below the wick." },
  { key: "shooting_star", name: "Shooting star", rows: [[16, 38, 12, 34], [34, 56, 30, 52], [52, 92, 40, 42]], forms: "After a rise, a small body near the bottom with an upper wick at least twice its size.", means: "Buyers reached higher prices and could not hold them.", fails: "When the next candle closes above the wick." },
  { key: "morning_star", name: "Morning star", rows: [[90, 94, 48, 52], [48, 54, 36, 44], [48, 84, 46, 80]], forms: "A strong fall, a small hesitant candle, then a strong rise past the middle of the first.", means: "Selling ran out and buyers took over across three candles.", fails: "When the third candle does not pass the first candle's midpoint." },
  { key: "evening_star", name: "Evening star", rows: [[14, 56, 10, 52], [56, 68, 50, 60], [56, 58, 20, 24]], forms: "A strong rise, a small hesitant candle, then a strong fall past the middle of the first.", means: "Buying ran out and sellers took over across three candles.", fails: "When the middle candle is as large as the others, so there was no hesitation." },
  { key: "bullish_pin", name: "Pin bar", rows: [[60, 74, 56, 70], [68, 72, 52, 56], [56, 66, 10, 62]], forms: "The hammer or shooting star shape, with one wick at least 60% of the candle, but without the fall or rise beforehand.", means: "Price was rejected at the tip. The lectures want that tip to take liquidity.", fails: "When the wick does not reach any older high or low." },
];

const IDEAS: { name: string; rows: number[][]; zone?: { from: number; to: number; top: number; bottom: number }; text: string }[] = [
  { name: "Break of structure", rows: [[10, 34, 8, 32], [32, 58, 30, 54], [54, 56, 36, 40], [40, 46, 32, 44], [44, 74, 42, 72], [72, 90, 68, 86]], zone: { from: 1, to: 5, top: 59, bottom: 57 }, text: "The trend continues when a candle closes beyond the last swing in its own direction. A higher low only counts once the high after it has broken." },
  { name: "Change of character", rows: [[30, 60, 28, 56], [56, 58, 40, 44], [44, 88, 42, 84], [84, 86, 58, 60], [60, 62, 26, 30], [30, 36, 16, 20]], zone: { from: 1, to: 5, top: 41, bottom: 39 }, text: "The first break against the trend, through the swing that protected it. The break has to hold: a close straight back is a failed break. Best read on 4h and daily." },
  { name: "Fair value gap", rows: [[14, 28, 10, 24], [24, 74, 22, 70], [70, 88, 50, 82], [82, 84, 40, 60], [60, 92, 56, 88]], zone: { from: 0.8, to: 5, top: 50, bottom: 28 }, text: "Three candles where the first and third do not overlap. The space between them traded one way only, and price often comes back to it." },
  { name: "Inverse gap", rows: [[84, 88, 72, 76], [76, 78, 30, 34], [34, 46, 22, 30], [30, 92, 28, 88], [88, 90, 60, 64], [64, 96, 62, 94]], zone: { from: 0.8, to: 6, top: 72, bottom: 46 }, text: "A gap that a strong candle closes through swaps sides. The lectures use only fresh ones, at the top or bottom of a range and never in the middle." },
  { name: "Liquidity", rows: [[50, 54, 26, 30], [30, 52, 26, 48], [48, 50, 26, 32], [32, 50, 26, 46], [46, 48, 8, 38], [38, 78, 36, 74]], zone: { from: 0, to: 5, top: 27, bottom: 25 }, text: "Stops collect beyond obvious highs and lows. A sweep is a wick through the level that closes back inside. A close beyond it is a break instead." },
  { name: "Power of 3", rows: [[44, 54, 40, 52], [52, 54, 38, 42], [42, 53, 39, 50], [50, 52, 14, 30], [30, 58, 26, 56], [56, 84, 54, 82], [82, 98, 78, 94]], zone: { from: 0, to: 3, top: 54, bottom: 38 }, text: "A quiet range builds orders, one side is swept, then price leaves the other way. Wait for the candle to close and enter on the next." },
];

function Scenario({ s, name }: { s: Side; name: string }) {
  return (
    <div className="scenario">
      <h3>{name}</h3>
      <p><strong>{s.trigger}</strong> would support it. {s.path}</p>
      {s.supports.length > 0 && <p>In favour: {s.supports.join("; ")}.</p>}
      {s.against.length > 0 && <p>Against: {s.against.join("; ")}.</p>}
      <p className="wrong">Wrong if: {s.invalidated_by.toLowerCase()}</p>
    </div>
  );
}

function BigCandle({ k }: { k: Lesson["candle"] }) {
  const up = k.c >= k.o, r = k.h - k.l || 1, y = (v: number) => 14 + ((k.h - v) / r) * 172;
  return (
    <svg viewBox="0 0 190 200" className="big num" role="img" aria-label={`Open ${price(k.o)}, high ${price(k.h)}, low ${price(k.l)}, close ${price(k.c)}`}>
      <g stroke={up ? "#d4a63a" : "#9a9ca3"} fill={up ? "#d4a63a" : "#1d1e21"} strokeWidth="2"><path d={`M45 ${y(k.h)}V${y(k.l)}`} /><rect x="22" width="46" y={y(Math.max(k.o, k.c))} height={Math.max(2, Math.abs(y(k.o) - y(k.c)))} /></g>
      <g fill="#a9a498" fontSize="12"><text x="84" y={y(k.h) + 4}>High {price(k.h)}</text><text x="84" y={y(k.l) + 4}>Low {price(k.l)}</text></g>
    </svg>
  );
}

export default function Learn() {
  const [tf, setTf] = useState<Tf>("15m");
  const { data: x, error, reload } = useData<Lesson>(`next-candle/${tf}`, 60_000);
  const [left, setLeft] = useState<number | null>(null);
  useEffect(() => {
    if (x?.seconds_left == null) { setLeft(null); return; }
    const end = Date.now() / 1000 + x.seconds_left, f = () => setLeft(Math.max(0, Math.round(end - Date.now() / 1000)));
    f(); const t = setInterval(f, 1000); return () => clearInterval(t);
  }, [x]);
  const s = x?.similar;
  return (
    <main className="page">
      <h1>Learn</h1>
      <section>
        <div className="bar"><h2>The next candle</h2><TfPicker value={tf} onChange={setTf} /></div>
        <p className="lead">Practise reading both sides. Nobody can know the next candle, so this shows what would have to happen for each view and what would prove it wrong.</p>
        {error && <Problem text={error} retry={reload} />}
        {x && x.timeframe === tf && <>
          <div className="now">
            <BigCandle k={x.candle} />
            <div>
              <h3>{x.forming ? "The candle forming now" : "The last closed candle"}</h3>
              <p>{x.reading}</p>
              <p className="muted">{when(x.candle.ts, tf)}{left != null && `, closes in ${Math.floor(left / 3600) ? `${Math.floor(left / 3600)}h ` : ""}${Math.floor((left % 3600) / 60)}m ${left % 60}s`}. Body {pct(x.share.body)}, upper wick {pct(x.share.upper)}, lower wick {pct(x.share.lower)}.</p>
              <p>{x.last_patterns.length ? `Pattern on the last closed candle: ${x.last_patterns.join(", ").toLowerCase()}.` : "The last closed candle completes no pattern."}</p>
            </div>
          </div>
          <div className="two"><Scenario s={x.bullish} name="Bullish scenario" /><Scenario s={x.bearish} name="Bearish scenario" /></div>
          {s && s.n > 0 ? <div className="similar">
            <h3>What followed the {s.n} most similar candles</h3>
            <p>{s.up} of {s.n} were followed by a rising candle ({pct(s.rate_up)}, likely between {pct(s.low)} and {pct(s.high)}). Across all candles it is {pct(s.base_up)}. {s.clear ? "That differs from normal here, but one comparison is weak evidence." : "That is no different from normal, so past look-alikes give no direction."} The next candle&apos;s usual range was {price(s.median_range)}.</p>
            <RangeBar rate={s.rate_up} low={s.low} high={s.high} base={s.base_up} />
            <ul className="examples num">{s.examples.map((e) => <li key={e.ts}><Link href={`/chart?tf=${tf}&until=${e.ts + SECONDS[tf]}`}>{when(e.ts, tf)}</Link><span className={e.next_move > 0 ? "good" : e.next_move < 0 ? "bad" : ""}>{signed(e.next_move)}</span></li>)}</ul>
            <p className="muted small">Open an example in replay and decide what you would do before you press Next candle.</p>
          </div> : <p className="muted">At least 200 candles are needed to look for similar ones.</p>}
          <ul className="limits">{x.limits.map((l) => <li key={l}>{l}</li>)}</ul>
        </>}
      </section>
      <section>
        <h2>How candles form</h2>
        <p className="lead">A candle records four prices. The body runs from open to close and the wicks reach the high and low. Gold bodies closed higher, grey ones closed lower.</p>
        <div className="lessons">{PATTERNS.map((p) => (
          <article key={p.key}><Candles rows={p.rows} title={`${p.name} example`} /><div><h3>{p.name}</h3><p>{p.forms}</p><p>{p.means}</p><p className="wrong">Weak: {p.fails.charAt(0).toLowerCase() + p.fails.slice(1)}</p><Link href={`/chart?tf=${tf}&pattern=${p.key}`}>Show on chart</Link></div></article>
        ))}</div>
      </section>
      <section>
        <h2>Reading the structure</h2>
        <p className="lead">These follow the lecture rules. Research on gold has not shown that they make money by themselves, so check each one in <Link href="/statistics">Statistics</Link>.</p>
        <div className="lessons">{IDEAS.map((p) => <article key={p.name}><Candles rows={p.rows} zone={p.zone} title={`${p.name} example`} /><div><h3>{p.name}</h3><p>{p.text}</p></div></article>)}</div>
      </section>
    </main>
  );
}
