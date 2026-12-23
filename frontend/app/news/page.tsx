"use client";
import { useState } from "react";
import { Problem, TfPicker } from "@/components/ui";
import { Tf, when } from "@/lib/api";
import { useData } from "@/lib/useData";

type Ev = { ts: number; title: string; source: string; url: string; importance: string };
type Row = { ts: number; title: string; before_range: number; after_range: number; move: number; direction: string; reversed_first_move: boolean };
type Group = {
  family: string; scheduled: number; events: number; enough: boolean; window: string; note: string; rows: Row[];
  typical_range_after?: number; typical_range_before?: number; times_wider?: number | null; up?: number; down?: number; flat?: number; first_move_reversed?: number;
};
type News = {
  upcoming: Ev[]; recent: Ev[]; reactions: Group[]; tf: Tf; checked_seconds_ago: number | null; problems: string[];
  candles: { from: number; to: number; count: number } | null; sources: { name: string; url: string }[];
};

const AGE = (s: number | null) => (s == null ? "never" : s < 3600 ? "less than an hour ago" : s < 86400 ? `${Math.round(s / 3600)} hours ago` : `${Math.round(s / 86400)} days ago`);

function Event({ e }: { e: Ev }) {
  return (
    <li data-weight={e.importance}>
      <time dateTime={new Date(e.ts * 1000).toISOString()}>{when(e.ts)}</time>
      <span>{e.title}</span>
      <a href={e.url} target="_blank" rel="noreferrer noopener">{e.source}</a>
    </li>
  );
}

export default function NewsPage() {
  const [tf, setTf] = useState<Tf>("5m");
  const { data, error, reload } = useData<News>(`news/${tf}`);
  return (
    <main className="page">
      <h1>Scheduled releases</h1>
      <p className="lead">
        The dates below come from the bodies that publish them. Elite-X does not forecast what a release will say, and it does not
        guess what the price will do afterwards. What it can show is how gold moved around the same releases in your own stored candles.
      </p>
      <TfPicker value={tf} onChange={setTf} label="Timeframe for the measurements" />
      {error && <Problem text={error} retry={reload} />}
      {data?.problems.map((p) => <p key={p} className="judgement no">{p}</p>)}
      {data && <>
        <section>
          <h2>Coming up</h2>
          {!data.upcoming.length && <p className="muted">Nothing scheduled in the next three weeks, or the calendar has not been fetched yet.</p>}
          <ul className="events">{data.upcoming.map((e) => <Event key={`${e.ts}${e.title}`} e={e} />)}</ul>
          <p className="muted small">Calendar checked {AGE(data.checked_seconds_ago)}. Sources: {data.sources.map((s, i) => <span key={s.url}>{i > 0 && ", "}<a href={s.url} target="_blank" rel="noreferrer noopener">{s.name}</a></span>)}.</p>
        </section>
        <section>
          <h2>What gold did around past releases</h2>
          {!data.candles && <p className="muted">There are not enough stored candles on this timeframe to measure anything.</p>}
          {data.candles && <p className="muted small">Measured on {data.candles.count.toLocaleString()} candles of {tf}, {when(data.candles.from)} to {when(data.candles.to)}.</p>}
          {!data.reactions.length && data.candles && <p className="muted">No past release in the calendar falls inside your stored candles yet.</p>}
          {data.reactions.map((g) => (
            <article key={g.family} className="reaction">
              <h3>{g.family}</h3>
              {g.enough ? <>
                <p>
                  In the {g.window} after the release, the price covered {g.typical_range_after} on a typical occasion, against {g.typical_range_before} in
                  the quiet window before it{g.times_wider ? ` — about ${g.times_wider} times as wide` : ""}. It ended higher on {g.up} of
                  these {g.events}, lower on {g.down} and unchanged on {g.flat}, and the first candle pointed the wrong way {g.first_move_reversed} times.
                </p>
                <div className="scroll"><table>
                  <caption>The last {g.rows.length} of these releases</caption>
                  <thead><tr><th>Released</th><th className="r">Range before</th><th className="r">Range after</th><th className="r">Move</th><th>First candle</th></tr></thead>
                  <tbody>{[...g.rows].reverse().map((r) => (
                    <tr key={r.ts}>
                      <td>{when(r.ts)}</td><td className="r">{r.before_range.toFixed(2)}</td><td className="r">{r.after_range.toFixed(2)}</td>
                      <td className="r" data-dir={r.direction}>{r.move > 0 ? "+" : ""}{r.move.toFixed(2)}</td>
                      <td>{r.reversed_first_move ? "Pointed the wrong way" : "Pointed the same way"}</td>
                    </tr>
                  ))}</tbody>
                </table></div>
              </> : <p className="muted">{g.note}</p>}
              {g.enough && <p className="muted small">{g.note}</p>}
            </article>
          ))}
        </section>
      </>}
    </main>
  );
}
