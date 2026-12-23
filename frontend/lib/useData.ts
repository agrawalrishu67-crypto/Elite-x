"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";

/** Loads a path, keeps the previous data while reloading, and ignores answers that arrive out of order. */
export function useData<T>(path: string | null, everyMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [loadedPath, setLoadedPath] = useState<string | null>(null); // which path the data on screen belongs to
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const ctl = useRef<AbortController | null>(null);

  const load = useCallback(async () => {
    if (!path) return;
    ctl.current?.abort();
    const c = (ctl.current = new AbortController());
    setLoading(true);
    try {
      const d = await api<T>(path, { signal: c.signal });
      if (!c.signal.aborted) { setData(d); setLoadedPath(path); setError(null); setLoading(false); }
    } catch (e) {
      if (c.signal.aborted) return;
      setError(e instanceof ApiError ? e.message : "Something went wrong while loading.");
      if (e instanceof ApiError && e.status === 409) setData(null);
      setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    load();
    const t = everyMs ? setInterval(() => { if (!document.hidden) load(); }, everyMs) : undefined;
    return () => { clearInterval(t); ctl.current?.abort(); };
  }, [load, everyMs]);

  return { data, loadedPath, error, loading, reload: load, setData };
}
