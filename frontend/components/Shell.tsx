"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api, ApiError, when, type Status } from "@/lib/api";
import { useData } from "@/lib/useData";

type User = { email: string; role: string };
const Ctx = createContext<{ user: User; status: Status | null; reloadStatus: () => void } | null>(null);
export const useApp = () => useContext(Ctx)!;

const NAV = [["/", "Trade"], ["/chart", "Chart"], ["/compare", "Compare"], ["/learn", "Learn"], ["/statistics", "Statistics"], ["/backtest", "Backtest"], ["/news", "Releases"], ["/risk", "Risk"], ["/trades", "My trades"], ["/history", "History"], ["/settings", "Settings"]];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname(), router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [down, setDown] = useState<string | null>(null);
  const open = path === "/login";

  useEffect(() => {
    if (open) { setUser(null); return; }
    if (user) return;
    api<User>("auth/me").then(setUser).catch((e: ApiError) => (e.status === 401 ? router.replace("/login") : setDown(e.message)));
  }, [open, user, router]);

  if (open) return <>{children}</>;
  if (!user) return <main className="center">{down ? <p className="error" role="alert">{down}</p> : <p className="muted">Opening ELITE-X</p>}</main>;
  return <Inner user={user} path={path}>{children}</Inner>;
}

function Inner({ user, path, children }: { user: User; path: string; children: React.ReactNode }) {
  const { data: status, reload } = useData<Status>("status", 60_000);
  const latest = status?.timeframes.reduce((m, t) => Math.max(m, t.last_close), 0) ?? 0;
  const empty = status && !status.timeframes.length;
  return (
    <Ctx.Provider value={{ user, status, reloadStatus: reload }}>
      <header className="top">
        <Link href="/" className="brand">ELITE-X</Link>
        <nav aria-label="Main">
          {NAV.map(([h, l]) => <Link key={h} href={h} aria-current={path === h ? "page" : undefined}>{l}</Link>)}
        </nav>
        <p className="feed">
          {status && <><span className={status.market_open ? "dot on" : "dot"} />{status.market_open ? "Market open" : "Market closed"}{latest > 0 && <span className="muted">, data to {when(latest)}</span>}</>}
        </p>
      </header>
      {status?.synthetic && <p className="banner" role="status">Practice data. These candles are random numbers, not gold prices. Do not use them to study XAUUSD. Real prices replace them once Twelve Data is connected.</p>}
      {empty && path !== "/settings" && <p className="banner" role="status">There are no candles yet. <Link href="/settings">Connect Twelve Data or import a CSV file</Link> to begin.</p>}
      {children}
    </Ctx.Provider>
  );
}
