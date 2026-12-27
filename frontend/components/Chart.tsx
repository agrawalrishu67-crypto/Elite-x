"use client";
import {
  CandlestickSeries, ColorType, createChart, createSeriesMarkers, CrosshairMode, LineStyle,
  type IChartApi, type IPrimitivePaneRenderer, type IPrimitivePaneView, type ISeriesApi, type ISeriesMarkersPluginApi, type ISeriesPrimitive,
  type Logical, type SeriesAttachedParameter, type SeriesMarker, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Candle, ChartData, Drawing, Tf } from "@/lib/api";

export type Layers = { blocks: boolean; structure: boolean; swings: boolean; gaps: boolean; inverse: boolean; liquidity: boolean; po3: boolean; setups: boolean; formations: boolean; past: boolean };
export type Point = { ts: number; price: number };
export type Tool = "line" | "box" | "note" | "pick" | null;

const GOLD = "#d4a63a", BONE = "#a9a498", IVORY = "#efe9dc", GOOD = "#4fae8c", BAD = "#cf6a4c";
const rgba = (hex: string, a: number) => `rgba(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(",")},${a})`;

type Shape = { i1: number; i2: number | null; p1: number; p2?: number; poly?: [number, number][]; color: string; fill?: number; dash?: number[]; width?: number; label?: string; at?: "start" | "end" | "middle"; below?: boolean; dy?: number };

/** Draws zones, lines and labels in candle-index space, so they follow zooming and scrolling. */
class Overlay implements ISeriesPrimitive<Time> {
  shapes: Shape[] = [];
  private p: SeriesAttachedParameter<Time> | null = null;
  attached(p: SeriesAttachedParameter<Time>) { this.p = p; }
  detached() { this.p = null; }
  set(shapes: Shape[]) { this.shapes = shapes; this.p?.requestUpdate(); }

  private view(z: "bottom" | "top"): IPrimitivePaneView {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target) => target.useMediaCoordinateSpace(({ context: c, mediaSize: m }) => {
        if (!this.p) return;
        const ts = this.p.chart.timeScale(), se = this.p.series;
        const placed: [number, number, number, number][] = [];
        c.font = '500 11px "Archivo Variable", sans-serif';
        c.textBaseline = "middle";
        for (const s of this.shapes) {
          const a = ts.logicalToCoordinate(s.i1 as Logical), b = s.i2 == null ? m.width : ts.logicalToCoordinate(s.i2 as Logical), y1 = se.priceToCoordinate(s.p1);
          if (a == null || b == null || y1 == null || b < 0 || a > m.width) continue;
          const x1 = Math.max(a, -2), x2 = Math.min(Math.max(b, a + 2), m.width + 2);
          c.setLineDash(s.dash ?? []);
          c.lineWidth = s.width ?? 1;
          c.strokeStyle = s.color;
          let ly = y1 + (s.below ? 1 : -1) * (s.dy ?? 9);
          if (s.poly) {
            if (z === "bottom") {
              c.beginPath();
              s.poly.forEach(([i, p], n) => {
                const x = ts.logicalToCoordinate(i as Logical), y = se.priceToCoordinate(p);
                if (x == null || y == null) return;
                if (n === 0) c.moveTo(x, y); else c.lineTo(x, y);
              });
              c.stroke();
            }
            const endY = se.priceToCoordinate(s.poly[s.poly.length - 1][1]);
            ly = (endY ?? y1) + (s.below ? 1 : -1) * (s.dy ?? 9);
          } else if (s.p2 !== undefined) {
            const y2 = se.priceToCoordinate(s.p2);
            if (y2 == null) continue;
            const top = Math.min(y1, y2), h = Math.max(1, Math.abs(y2 - y1));
            if (z === "bottom") {
              if (s.fill) { c.fillStyle = rgba(s.color, s.fill); c.fillRect(x1, top, x2 - x1, h); }
              if (s.width !== 0) c.strokeRect(x1 + 0.5, top + 0.5, x2 - x1 - 1, h - 1);
            }
            ly = h >= 14 ? top + h / 2 : top - 8;
          } else if (z === "bottom") {
            c.beginPath(); c.moveTo(x1, Math.round(y1) + 0.5); c.lineTo(x2, Math.round(y1) + 0.5); c.stroke();
          }
          if (z === "top" && s.label) {
            const w = c.measureText(s.label).width;
            const px = s.poly ? ts.logicalToCoordinate(s.poly[s.poly.length - 1][0] as Logical) : null;
            const lx = px != null ? px - w / 2 : s.at === "end" ? x2 - w - 6 : s.at === "middle" ? (x1 + x2 - w) / 2 : x1 + 5;
            const box: [number, number, number, number] = [lx - 3, ly - 7, lx + w + 3, ly + 7];
            if (lx < 0 || lx + w > m.width || placed.some((q) => box[0] < q[2] && box[2] > q[0] && box[1] < q[3] && box[3] > q[1])) continue;
            placed.push(box);
            c.fillStyle = "rgba(0,0,0,0.72)";
            c.fillRect(box[0], box[1], box[2] - box[0], 14);
            c.fillStyle = s.color;
            c.fillText(s.label, lx, ly + 0.5);
          }
        }
        c.setLineDash([]);
      }),
    };
    return { zOrder: () => z, renderer: () => renderer };
  }
  private views = [this.view("bottom"), this.view("top")];
  paneViews() { return this.views; }
}

/** Candle times shifted so the axis reads in the viewer's own time zone. Daily candles keep their date. */
function axisTimes(ks: Candle[], tf: Tf): UTCTimestamp[] {
  let last = 0;
  return ks.map((k) => {
    const t = tf === "1d" ? k.ts : k.ts - new Date(k.ts * 1000).getTimezoneOffset() * 60;
    last = Math.max(t, last + 1); // a clock change must not make times run backwards
    return last as UTCTimestamp;
  });
}

function shapesFor(d: ChartData, on: Layers, drawings: Drawing[], pending: Point | null, idx: (ts: number) => number): Shape[] {
  const o = d.overlays, out: Shape[] = [], n = d.candles.length, recent = d.candles[Math.max(0, n - 400)]?.ts ?? 0;
  const opt = (ts: number | null) => (ts == null ? null : idx(ts));
  for (const a of drawings) {
    if (a.t1 > (d.candles.at(-1)?.ts ?? 0)) continue; // in replay, a drawing on a later candle stays hidden
    if (a.kind === "line") out.push({ i1: 0, i2: null, p1: a.p1, color: IVORY, label: a.text || a.p1.toFixed(2), at: "end" });
    else if (a.kind === "box") out.push({ i1: Math.min(idx(a.t1), idx(a.t2!)), i2: Math.max(idx(a.t1), idx(a.t2!)), p1: a.p1, p2: a.p2!, color: IVORY, fill: 0.08, label: a.text });
    else out.push({ i1: idx(a.t1), i2: idx(a.t1) + 1, p1: a.p1, color: IVORY, width: 2, label: a.text });
  }
  if (pending) out.push({ i1: idx(pending.ts), i2: idx(pending.ts) + 1, p1: pending.price, color: IVORY, width: 3, label: "First corner" });
  if (on.setups) {
    const list = on.past ? o.setups : o.setups.filter((s) => s.known >= recent).slice(-3);
    for (const s of list) {
      const i = idx(s.known), e = opt(s.exit) ?? Math.max(i + 6, n - 1), t = s.targets[0];
      if (t) out.push({ i1: i, i2: e, p1: s.entry, p2: t.price, color: GOOD, fill: 0.14, width: 0 });
      out.push({ i1: i, i2: e, p1: s.entry, p2: s.stop, color: BAD, fill: 0.16, width: 0 });
      out.push({ i1: i, i2: e, p1: s.entry, color: IVORY, label: `${s.grade} ${s.direction > 0 ? "long" : "short"}`, below: s.direction < 0 });
    }
  }
  if (on.structure) for (const e of (on.past ? o.structure : o.structure.slice(-10)))
    out.push({ i1: idx(e.from), i2: idx(e.to), p1: e.level, color: e.kind === "BOS" ? GOLD : e.kind === "CHoCH" ? IVORY : "#7d786d", dash: e.kind === "BOS" ? [] : [5, 3], label: e.kind, at: "middle", below: e.direction < 0 });
  if (on.po3) for (const r of (on.past ? o.ranges : o.ranges.slice(-3))) {
    out.push({ i1: idx(r.start), i2: idx(r.end), p1: r.high, p2: r.low, color: GOLD, fill: 0.05, dash: [3, 3], label: "Accumulation" });
    if (r.manipulation && r.extreme != null && r.phase !== "breakout")
      out.push({ i1: idx(r.manipulation), i2: opt(r.reclaim) ?? n - 1, p1: r.swept_side > 0 ? r.high : r.low, p2: r.extreme, color: BAD, fill: 0.14, label: "Manipulation" });
    if (r.reclaim && r.phase === "distribution")
      out.push({ i1: idx(r.reclaim), i2: Math.min(idx(r.reclaim) + 24, n - 1), p1: r.high, p2: r.low, color: GOOD, fill: 0.05, width: 0, label: "Distribution" });
  }
  if (on.inverse) {
    const l = on.past ? o.inverse_gaps : o.inverse_gaps.filter((g) => g.status !== "failed").slice(-4);
    for (const g of l) out.push({ i1: idx(g.from), i2: opt(g.to), p1: g.top, p2: g.bottom, color: g.direction > 0 ? GOLD : BONE, fill: 0.1, dash: [4, 3], label: `${g.direction > 0 ? "Bullish" : "Bearish"} IFVG`, at: "end" });
  }
  if (on.gaps) {
    const l = on.past ? o.gaps : o.gaps.filter((g) => g.status === "open" || g.status === "tapped").slice(-8);
    for (const g of l) out.push({ i1: idx(g.from), i2: opt(g.to), p1: g.top, p2: g.bottom, color: g.direction > 0 ? GOLD : BONE, fill: 0.15, width: 0, label: `${g.direction > 0 ? "Bullish" : "Bearish"} FVG`, at: g.to ? "start" : "end" });
  }
  if (on.blocks) {
    const l = on.past ? o.order_blocks : o.order_blocks.filter((b) => b.status !== "broken").slice(-6);
    for (const b of l) {
      const colour = b.direction > 0 ? GOLD : BONE;
      out.push({ i1: idx(b.from), i2: opt(b.to), p1: b.top, p2: b.bottom, color: colour, fill: b.status === "fresh" ? 0.2 : 0.1, dash: [1, 2],
                 label: `${b.direction > 0 ? "Bullish" : "Bearish"} OB${b.status === "tapped" ? ", tapped" : ""}`, at: "end", below: b.direction < 0 });
    }
  }
  if (on.liquidity) {
    const name = (x: { kind: string; side: number }) => x.kind === "previous_day" ? `Previous day ${x.side > 0 ? "high" : "low"}` : x.kind === "equal" ? `Equal ${x.side > 0 ? "highs" : "lows"}` : x.side > 0 ? "Buy-side liquidity" : "Sell-side liquidity";
    const last = d.candles.at(-1)!.c;
    const near = (side: number) => o.liquidity.filter((x) => x.status === "intact" && x.side === side && side * (x.price - last) > 0).sort((a, b) => Math.abs(a.price - last) - Math.abs(b.price - last)).slice(0, 4);
    const l = on.past ? o.liquidity : [...near(1), ...near(-1), ...o.liquidity.filter((x) => x.status === "swept").slice(-3)];
    for (const x of l) out.push({ i1: idx(x.from), i2: opt(x.to), p1: x.price, color: x.status === "intact" ? "#cfc8b8" : "#7d786d", dash: [2, 3], label: x.status === "swept" ? "Swept" : name(x), at: x.to ? "end" : "end", below: x.side < 0 });
  }
  if (on.formations) {
    const list = on.past ? o.formations : o.formations.filter((f) => f.state === "forming" || (f.to ?? 0) >= recent);
    for (const f of list.slice(-14)) {
      const colour = f.state === "forming" ? GOLD : f.state === "confirmed" ? (f.direction > 0 ? GOOD : BAD) : "#6f6a60";
      const dash = f.state === "forming" ? [5, 3] : f.state === "confirmed" ? [] : [2, 4];
      const pts = f.points.map((p) => [idx(p.at), p.price] as [number, number]);
      const endI = opt(f.to) ?? n - 1;
      if (pts.length > 2) out.push({ i1: pts[0][0], i2: pts.at(-1)![0], p1: pts[0][1], poly: pts, color: colour, dash, width: 1.5 });
      out.push({
        i1: idx(f.line.from.at), i2: endI, p1: f.line.from.price,
        poly: [[idx(f.line.from.at), f.line.from.price], [endI, f.line.to.price]],
        color: colour, dash: f.state === "confirmed" ? [] : [4, 3], width: 1.5,
        label: `${f.label}${f.state === "forming" ? "" : f.state === "confirmed" ? " confirmed" : f.state === "failed" ? " failed" : " expired"}`,
        below: f.direction < 0,
      });
    }
  }
  if (on.swings) for (const s of o.swings.slice(-60)) out.push({ i1: idx(s.at), i2: idx(s.at), p1: s.price, color: BONE, width: 0.01, label: s.label, at: "middle", below: s.label.endsWith("L") });
  return out;
}

export type ChartHandle = { goTo: (ts: number) => void; latest: () => void };

export function Chart({ data, tf, layers, patterns, drawings = [], tool = null, pending = null, onPoint, handle, compact, follow }: {
  data: ChartData; tf: Tf; layers: Layers; patterns: Set<string>; drawings?: Drawing[]; tool?: Tool; pending?: Point | null;
  onPoint?: (p: Point) => void; handle?: React.RefObject<ChartHandle | null>; compact?: boolean; follow?: boolean;
}) {
  const el = useRef<HTMLDivElement>(null), legend = useRef<HTMLDivElement>(null);
  const api = useRef<{ chart: IChartApi; series: ISeriesApi<"Candlestick">; overlay: Overlay; marks: ISeriesMarkersPluginApi<Time>; key: string } | null>(null);
  const live = useRef({ data, tool, onPoint, rows: [] as Candle[] });
  live.current.tool = tool; live.current.onPoint = onPoint; live.current.data = data;

  useEffect(() => {
    const chart = createChart(el.current!, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#000000" }, textColor: BONE, fontFamily: '"Archivo Variable", sans-serif', fontSize: 11 },
      grid: { vertLines: { color: "#12100b" }, horzLines: { color: "#12100b" } },
      crosshair: { mode: CrosshairMode.Normal, vertLine: { color: "#6d675a", labelBackgroundColor: "#2b261a", style: LineStyle.Dashed }, horzLine: { color: "#6d675a", labelBackgroundColor: "#2b261a", style: LineStyle.Dashed } },
      rightPriceScale: { borderColor: "#2a2519", scaleMargins: { top: 0.08, bottom: 0.08 } },
      timeScale: { borderColor: "#2a2519", timeVisible: true, secondsVisible: false, rightOffset: 8, minBarSpacing: 1 },
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: GOLD, borderUpColor: GOLD, wickUpColor: GOLD, downColor: "#1d1e21", borderDownColor: "#9a9ca3", wickDownColor: "#9a9ca3",
      priceLineColor: "#6d675a", priceFormat: { type: "price", precision: 2, minMove: 0.01 },
    });
    const overlay = new Overlay();
    series.attachPrimitive(overlay);
    api.current = { chart, series, overlay, marks: createSeriesMarkers(series, []), key: "" };
    const showLegend = (i: number | null) => {
      const rows = live.current.rows, k = rows[i ?? rows.length - 1];
      if (legend.current && k) legend.current.textContent = `Open ${k.o.toFixed(2)}  High ${k.h.toFixed(2)}  Low ${k.l.toFixed(2)}  Close ${k.c.toFixed(2)}`;
    };
    chart.subscribeCrosshairMove((p) => showLegend(p.logical == null || p.logical < 0 || p.logical >= live.current.rows.length ? null : Math.round(p.logical)));
    chart.subscribeClick((p) => {
      const { tool, onPoint, data } = live.current;
      if (!tool || !onPoint || !p.point || p.logical == null) return;
      const y = series.coordinateToPrice(p.point.y), i = Math.max(0, Math.min(data.candles.length - 1, Math.round(p.logical)));
      if (y != null) onPoint({ ts: data.candles[i].ts, price: Math.round(y * 100) / 100 });
    });
    return () => { api.current = null; chart.remove(); };
  }, []);

  useEffect(() => {
    const a = api.current;
    if (!a) return;
    const rows = data.forming ? [...data.candles, data.forming] : data.candles;
    const view = a.key === tf ? a.chart.timeScale().getVisibleLogicalRange() : null;
    const before = live.current.rows, dropped = before.findIndex((k) => k.ts >= rows[0].ts);
    live.current.rows = rows;
    const times = axisTimes(rows, tf);
    a.series.setData(rows.map((k, i) => ({ time: times[i], open: k.o, high: k.h, low: k.l, close: k.c })));
    a.chart.timeScale().applyOptions({ timeVisible: tf !== "1d" });
    if (a.key !== tf) {
      a.key = tf;
      const w = compact ? 90 : el.current!.clientWidth < 600 ? 70 : 170;
      a.chart.priceScale("right").applyOptions({ autoScale: true });
      a.chart.timeScale().setVisibleLogicalRange({ from: rows.length - w, to: rows.length + (compact ? 4 : 8) });
    } else if (view && follow && before.at(-1)?.ts !== rows.at(-1)!.ts) {
      // replay: keep the zoom and stay on the newest candle
      a.chart.timeScale().setVisibleLogicalRange({ from: rows.length + 8 - (view.to - view.from), to: rows.length + 8 });
    } else if (view && dropped > 0) {
      // the oldest candles left the window, so the same candles now have lower positions
      a.chart.timeScale().setVisibleLogicalRange({ from: view.from - dropped, to: view.to - dropped });
    }
    const k = rows[rows.length - 1];
    if (legend.current) legend.current.textContent = `Open ${k.o.toFixed(2)}  High ${k.h.toFixed(2)}  Low ${k.l.toFixed(2)}  Close ${k.c.toFixed(2)}`;
  }, [data, tf, compact, follow]);

  useEffect(() => {
    const a = api.current;
    if (!a) return;
    const ks = data.candles;
    const idx = (ts: number) => {
      let lo = 0, hi = ks.length - 1;
      while (lo < hi) { const m = (lo + hi) >> 1; if (ks[m].ts < ts) lo = m + 1; else hi = m; }
      return lo;
    };
    const picked = data.overlays.patterns.filter((p) => patterns.has(p.name));
    // pattern names come last, so they give way when the space is already taken
    const names: Shape[] = compact ? [] : [...picked].reverse().map((p) => {
      const i = idx(p.known), below = p.direction > 0;
      return { i1: i, i2: i, p1: below ? ks[i].l : ks[i].h, color: below ? GOLD : "#c9c5ba", width: 0.01, label: p.label, at: "middle", below, dy: 28 };
    });
    a.overlay.set([...shapesFor(data, layers, drawings, pending, idx), ...names]);
    const times = axisTimes(ks, tf);
    const marks: SeriesMarker<Time>[] = picked.map((p) => ({
      time: times[idx(p.known)], position: p.direction > 0 ? "belowBar" : "aboveBar", shape: p.direction > 0 ? "arrowUp" : p.direction < 0 ? "arrowDown" : "circle",
      color: p.direction > 0 ? GOLD : p.direction < 0 ? "#c9c5ba" : "#7d786d", size: 0.8,
    }));
    a.marks.setMarkers(marks);
    if (handle) handle.current = {
      goTo: (ts) => { const i = idx(ts); a.chart.timeScale().setVisibleLogicalRange({ from: i - 45, to: i + 35 }); },
      latest: () => { a.chart.timeScale().setVisibleLogicalRange({ from: ks.length - 170, to: ks.length + 8 }); },
    };
  }, [data, tf, layers, patterns, drawings, pending, compact, handle]);

  return (
    <div className="chart" data-tool={tool ?? undefined}>
      <div ref={legend} className="legend num" />
      <div ref={el} className="chart-canvas" role="img" aria-label={`XAUUSD ${tf} candlestick chart, last close ${data.report.price.toFixed(2)}`} />
    </div>
  );
}
