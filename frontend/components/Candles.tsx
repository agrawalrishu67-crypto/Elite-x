/** Small candle drawings for lessons. Rows are open, high, low, close on a 0 to 100 scale. */
export function Candles({ rows, zone, title }: { rows: number[][]; zone?: { from: number; to: number; top: number; bottom: number }; title: string }) {
  const w = 26, W = rows.length * w + 8, y = (v: number) => 104 - v;
  return (
    <svg className="candles" viewBox={`0 0 ${W} 108`} role="img" aria-label={title} style={{ maxWidth: W * 1.5 }}>
      {zone && <rect x={4 + zone.from * w} width={(zone.to - zone.from) * w} y={y(zone.top)} height={Math.max(1, zone.top - zone.bottom)} fill="rgba(212,166,58,.2)" stroke="#d4a63a" strokeDasharray="3 3" />}
      {rows.map(([o, h, l, c], i) => {
        const up = c >= o, x = 4 + i * w;
        return <g key={i} stroke={up ? "#d4a63a" : "#9a9ca3"} fill={up ? "#d4a63a" : "#1d1e21"} strokeWidth="1.4"><path d={`M${x + w / 2} ${y(h)}V${y(l)}`} /><rect x={x + 5} y={y(Math.max(o, c))} width={w - 10} height={Math.max(1.5, Math.abs(c - o))} /></g>;
      })}
    </svg>
  );
}
