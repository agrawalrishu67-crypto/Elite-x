import json
from types import SimpleNamespace

import anthropic
import httpx
import httpx2
import openai
import pytest

from app.ai import explain
from app.engine.analysis import report, run
from app.market import service as mk
from app.market.provider import ProviderError
from app.market.twelvedata import parse

from .conftest import T0
from .synthetic import walk


def test_accounts(client):
    assert client.get("/api/chart/5m").status_code == 401
    assert client.get("/api/auth/state").json()["needs_owner"]
    assert client.post("/api/auth/signup", json={"email": "a@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/auth/signup", json={"email": "a@example.com", "password": "long enough pw"}).json()["role"] == "owner"
    assert client.post("/api/auth/signup", json={"email": "b@example.com", "password": "long enough pw"}).status_code == 403
    old = client.cookies["elitex_session"]
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me", headers={"Cookie": f"elitex_session={old}"}).status_code == 401  # logout revokes the token
    assert client.post("/api/auth/login", json={"email": "A@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "A@example.com", "password": "long enough pw"}).status_code == 200


def test_login_is_rate_limited(client):
    codes = [client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}).status_code for _ in range(10)]
    assert codes[7] == 401 and codes[8:] == [429, 429]


def test_every_route_needs_a_session(client):
    open_paths = {"/api/health", "/api/auth/state", "/api/auth/signup", "/api/auth/login"}
    for path, ops in client.get("/api/openapi.json").json()["paths"].items():
        if path not in open_paths:
            for m in ops:
                p = path.replace("{tf}", "5m").replace("{id}", "1")
                assert client.request(m, p, json={}).status_code == 401, (m, path)


def test_no_data_is_an_error_not_a_guess(owner):
    r = owner.get("/api/chart/5m")
    assert r.status_code == 409 and "fewer than" in r.json()["detail"]


def test_replay_shows_only_the_past(filled):
    until = T0 + 500 * 300 + 120
    live, then = filled.get("/api/chart/5m").json(), filled.get(f"/api/chart/5m?until={until}").json()
    assert len(live["candles"]) == 900 and len(then["candles"]) == 500
    assert then["candles"][-1]["ts"] + 300 <= until
    for group in then["overlays"].values():
        for x in group:
            assert all(v <= until for k, v in x.items() if k in ("known", "to", "exit", "from") and v)


def test_pages_have_data(filled):
    assert filled.get("/api/stats/5m").json()["candles"] == 900
    assert filled.get("/api/next-candle/5m").json()["similar"]["n"] == 40
    assert [r["timeframe"] for r in filled.get("/api/multi").json()["rows"]] == ["5m"]
    assert filled.get("/api/status").json()["sources"] == ["csv"]


def test_analysis_history(filled):
    a = filled.post("/api/analyses", json={"tf": "5m"}).json()
    assert a["explanation"]["source"] == "rules" and a["explanation"]["notice"]
    assert [x["id"] for x in filled.get("/api/analyses").json()] == [a["id"]]
    assert filled.delete(f"/api/analyses/{a['id']}").status_code == 200
    assert filled.get("/api/analyses").json() == []


def test_annotations(filled):
    assert filled.post("/api/annotations", json={"tf": "5m", "kind": "box", "t1": 1, "p1": 3650}).status_code == 422
    a = filled.post("/api/annotations", json={"tf": "5m", "kind": "line", "t1": 1, "p1": 3650}).json()
    assert filled.get("/api/annotations/5m").json() == [a] and filled.get("/api/annotations/1h").json() == []
    assert filled.delete(f"/api/annotations/{a['id']}").status_code == 200


def test_trade_import_twice_keeps_one_copy(filled):
    f = {"file": ("t.csv", b"ticket,symbol,type,volume,open time,close time,open price,close price,profit\n7,XAUUSD,buy,1,2026-06-01 10:00,2026-06-01 11:00,3650,3649,-100\n")}
    for _ in range(2):
        assert filled.post("/api/trades/import", files=f).json()["saved"] == 1
    t = filled.get("/api/trades").json()
    assert t["n"] == 1
    assert filled.patch(f"/api/trades/{t['trades'][0]['id']}", json={"note": "late entry"}).status_code == 200
    filled.post("/api/trades/import", files=f)
    assert filled.get("/api/trades").json()["trades"][0]["note"] == "late entry"


def test_candle_csv(owner):
    rows = "time,open,high,low,close\n" + "\n".join(f"{T0 + i * 300},3650,3651,3649,3650.5" for i in range(70))
    r = owner.post("/api/candles/import", data={"tf": "5m"}, files={"file": ("c.csv", rows.encode())})
    assert r.json() == {"imported": 70, "skipped": 0}
    r = owner.post("/api/candles/import", data={"tf": "1h"}, files={"file": ("c.csv", rows.encode())})
    assert r.status_code == 422 and "does not match 1h" in r.json()["detail"]


def test_real_prices_replace_practice_data(db):
    mk.store(db, "5m", walk(50, t0=T0), "synthetic")
    mk.store(db, "1h", walk(50, t0=T0, tf=3600), "synthetic")
    mk.store(db, "5m", walk(3, t0=T0), "twelvedata")
    assert len(mk.load(db, "5m", 100)) == 3 and mk.load(db, "1h", 100) == []


def test_twelvedata_payload():
    now = 1_780_308_120  # 2026-06-01 10:02 UTC
    v = lambda t, o, h, low, c: {"datetime": t, "open": o, "high": h, "low": low, "close": c}
    b = parse({"meta": {"symbol": "XAU/USD"}, "status": "ok", "values": [
        v("2026-06-01 10:00:00", "3651", "3652", "3650", "3651.5"), v("2026-06-01 09:55:00", "3650", "3651.5", "3649", "3651")]}, "5m", now)
    assert [k.ts for k in b.closed] == [1_780_307_700] and b.forming.ts == 1_780_308_000
    with pytest.raises(ProviderError):
        parse({"status": "error", "code": 401, "message": "bad key"}, "5m", now)


def test_daily_limit_stops_spending(db):
    for _ in range(3):
        mk.bump(db, "x", 3, "limit")
    with pytest.raises(ProviderError, match="limit"):
        mk.bump(db, "x", 3, "limit")
    assert mk.used_today(db, "x") == 3


def reply(provider, text=None, ok=True, raises=None):
    """A stand-in client that answers in the shape of the real SDK."""
    out = explain.Explanation(headline=text, what_happened="", setup="", risks=[], watch_next=[]) if text else None

    def call(**kw):
        assert "confidence" not in str(kw.get("messages") or kw["input"])
        if raises:
            raise raises
        return SimpleNamespace(stop_reason="end_turn" if ok else "refusal", parsed_output=out, status="completed" if ok else "incomplete", output_parsed=out)
    end = SimpleNamespace(parse=call)
    return SimpleNamespace(beta=SimpleNamespace(messages=end)) if provider == "claude" else SimpleNamespace(responses=end)


@pytest.mark.parametrize(("provider", "sdk"), [("claude", anthropic), ("chatgpt", openai)])
def test_explanations_are_checked(provider, sdk):
    rep = report(run(walk(900), "5m"))
    good = explain.ask(rep, provider, reply(provider, f"Price closed at {rep['price']}."))
    assert good["source"] == provider
    bad = explain.ask(rep, provider, reply(provider, "Gold will reach 9999.99."))
    assert bad["source"] == "rules" and "discarded" in bad["notice"]
    assert explain.ask(rep, provider, reply(provider, ok=False))["source"] == "rules"
    lost = sdk.APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    assert explain.ask(rep, provider, reply(provider, raises=lost))["source"] == "rules"


@pytest.mark.parametrize("provider", ["claude", "chatgpt"])
def test_real_sdk_request_shape(provider):
    """Runs the real SDK against a fake server, so a wrong parameter name fails here."""
    web = httpx2 if provider == "claude" else httpx  # each SDK insists on its own
    rep, sent = report(run(walk(900), "5m")), {}
    text = json.dumps({"headline": "Fine", "what_happened": "", "setup": "", "risks": [], "watch_next": []})

    def server(req):
        sent.update(json.loads(req.content))
        if provider == "claude":
            return web.Response(200, json={"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [{"type": "text", "text": text}],
                                             "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        return web.Response(200, json={"id": "r", "object": "response", "created_at": 1, "status": "completed", "model": "x", "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
                                         "output": [{"id": "o", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": text, "annotations": []}]}]})
    http = web.Client(transport=web.MockTransport(server))
    client = (anthropic.Anthropic if provider == "claude" else openai.OpenAI)(api_key="test", http_client=http)
    assert explain.ask(rep, provider, client)["headline"] == "Fine"
    assert sent["model"] == ("claude-opus-5-6" if provider == "claude" else "gpt-6.2-sol")
    assert provider == "claude" or (sent["store"] is False and sent["text"]["format"]["strict"])


def test_unconnected_provider_is_refused(filled):
    r = filled.post("/api/analyses", json={"tf": "5m", "provider": "chatgpt"})
    assert r.status_code == 409 and "not connected" in r.json()["detail"]


# --- the one trade screen ---
def test_now_screen_answers_buy_sell_or_wait(client, filled):
    r = client.get("/api/now/5m")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["action"] in ("BUY", "SELL", "WAIT")
    assert out["price_action"].startswith("The last closed 5m candle is")
    assert out["source"] == "your imported file"  # the fixture stores candles as a CSV import
    assert "places no orders" in out["reminder"]
    assert out["last_closed"]["closed_at"] == out["last_closed"]["ts"] + 300
    if out["action"] == "WAIT":
        assert out["report"]["status"] == "NO_SETUP" or out["report"]["conflicts"]


def test_now_screen_never_sizes_without_a_balance(client, filled):
    out = client.get("/api/now/5m").json()
    assert out["plan"] is None


def test_now_screen_sizes_the_trade_once_a_balance_is_set(client, filled, db):
    client.put("/api/limits", json={"balance": 10000, "risk_pct": 1, "daily_loss_pct": 3, "weekly_loss_pct": 6, "max_trades_day": 5, "cost": 0.3, "contract_oz": 100, "lot_step": 0.01})
    out = client.get("/api/now/5m").json()
    if out["report"]["status"] == "SETUP":
        assert out["plan"] and out["plan"]["lots"] >= 0
