"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [state, setState] = useState<{ needs_owner: boolean; needs_code: boolean } | null>(null);
  const [f, setF] = useState({ email: "", password: "", setup_code: "" });
  const [err, setErr] = useState<string | null>(null), [busy, setBusy] = useState(false);
  useEffect(() => { api<{ needs_owner: boolean; needs_code: boolean }>("auth/state").then(setState).catch((e: ApiError) => setErr(e.message)); }, []);
  const first = state?.needs_owner;
  return (
    <main className="login">
      <div className="mark" aria-hidden="true">
        <svg viewBox="0 0 480 300" preserveAspectRatio="xMidYMid meet">
          {/* the Power of 3: a quiet range, a sweep below it, then the move */}
          <path d="M0 176H262M0 226H262" stroke="#6b5626" strokeDasharray="3 4" />
          {[[20, 200, 214, 190, 220, 0], [52, 212, 192, 186, 218, 1], [84, 194, 208, 184, 216, 0], [116, 208, 190, 182, 214, 1], [148, 192, 216, 186, 222, 0], [180, 214, 200, 194, 222, 1], [212, 202, 254, 196, 276, 0], [244, 252, 206, 200, 282, 1], [276, 206, 164, 156, 212, 1], [308, 166, 122, 112, 172, 1], [340, 124, 136, 114, 144, 0], [372, 134, 82, 74, 140, 1], [404, 84, 44, 34, 92, 1], [436, 46, 26, 14, 56, 1]].map(([x, o, c, h, l, up]) => (
            <g key={x} stroke={up ? "#d4a63a" : "#8b8c92"} fill={up ? "#d4a63a" : "#000"} strokeWidth="1.5"><path d={`M${x + 9} ${h}V${l}`} /><rect x={x} y={Math.min(o, c)} width="18" height={Math.abs(c - o)} /></g>
          ))}
        </svg>
      </div>
      <form onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setErr(null);
        try { await api(first ? "auth/signup" : "auth/login", { json: first ? f : { email: f.email, password: f.password } }); router.replace("/"); }
        catch (x) { setErr((x as ApiError).message); setBusy(false); }
      }}>
        <h1 className="brand">ELITE-X</h1>
        <p>{first ? "Create the owner account. This form closes once it exists." : "Read the XAUUSD chart by your own rules, and see how often they work."}</p>
        <label>Email<input type="email" required autoComplete="username" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></label>
        <label>Password<input type="password" required minLength={first ? 10 : 1} autoComplete={first ? "new-password" : "current-password"} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />{first && <small>At least 10 characters</small>}</label>
        {first && state?.needs_code && <label>Setup code<input required value={f.setup_code} onChange={(e) => setF({ ...f, setup_code: e.target.value })} /><small>The SETUP_CODE value from the server&apos;s .env file</small></label>}
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn gold wide" disabled={busy || !state}>{first ? "Create account" : "Sign in"}</button>
      </form>
    </main>
  );
}
