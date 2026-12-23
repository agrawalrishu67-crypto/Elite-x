"use client";
import { TIMEFRAMES, type Tf } from "@/lib/api";

export function TfPicker({ value, onChange, options = TIMEFRAMES, label = "Timeframe" }: { value: Tf; onChange: (t: Tf) => void; options?: readonly Tf[]; label?: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((t) => <button key={t} type="button" aria-pressed={t === value} onClick={() => onChange(t)}>{t}</button>)}
    </div>
  );
}
export function Check({ checked, onChange, children }: { checked: boolean; onChange: (v: boolean) => void; children: React.ReactNode }) {
  return <label className="check"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span>{children}</span></label>;
}
export const Problem = ({ text, retry }: { text: string; retry?: () => void }) => (
  <p className="error" role="alert">{text}{retry && <> <button type="button" className="link" onClick={retry}>Try again</button></>}</p>
);
/** A rate with its uncertainty range and the baseline it has to beat. */
export function RangeBar({ rate, low, high, base }: { rate: number | null; low: number; high: number; base?: number | null }) {
  if (rate == null) return <span className="muted">–</span>;
  const x = (v: number) => `${v * 100}%`;
  return (
    <span className="range" role="img" aria-label={`${(rate * 100).toFixed(0)}%, likely between ${(low * 100).toFixed(0)}% and ${(high * 100).toFixed(0)}%${base != null ? `, baseline ${(base * 100).toFixed(0)}%` : ""}`}>
      <i className="span" style={{ left: x(low), width: x(high - low) }} />
      {base != null && <i className="base" style={{ left: x(base) }} />}
      <i className="pt" style={{ left: x(rate) }} />
    </span>
  );
}
