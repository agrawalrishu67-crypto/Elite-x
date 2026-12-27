# Architecture

```
browser ── Caddy (HTTPS) ─┬─ web   Next.js, React, Lightweight Charts
                          └─ api   FastAPI ── PostgreSQL
                                     ├─ Twelve Data (prices)
                                     └─ Claude or OpenAI API (wording only, optional)
```

| Folder | Holds |
|---|---|
| `backend/app/engine` | Pure functions from closed candles to patterns, structure, gaps, levels, setups, report and statistics. No network, database or clock |
| `backend/app/market` | Price provider interface, Twelve Data adapter, storage, CSV import, background refresh |
| `backend/app/ai` | Claude and ChatGPT explanations and verdicts, number check, fixed-wording fallback |
| `backend/app/trades.py`, `risk.py`, `risk_engine.py` | Trade import and analysis, position size, account limits |
| `backend/app/engine/order_blocks.py` | Order block zones and whether each is fresh, tapped or broken |
| `backend/app/engine/formations.py` | Classic chart patterns and the state each one is in |
| `backend/app/backtest.py` | Filters over the setups the engine already found, with a money curve and an out-of-sample split |
| `backend/app/news/sources.py` | Official calendar feeds behind one swappable interface, with a shipped FOMC fallback that labels itself |
| `backend/app/news/service.py`, `reactions.py` | Stores the calendar; measures what the price did around past releases |
| `backend/app/main.py`, `security.py` | Routes, sessions, limits |
| `frontend/app/trade/page.tsx` | The trade summary in words, from `GET /api/now/{tf}` |
| `frontend/components/Chart.tsx` | Chart and overlay drawing |

## Decisions that matter

**No look-ahead.** Every detection records the candle on which it became knowable, and later candles never change that. `tests/test_causality.py` recalculates on shortened histories and requires identical results. Replay uses the same path: the server only loads candles that had closed by the chosen time.

**Only closed candles are analysed.** The forming candle is drawn but no rule reads it.

**No edge on random data.** `test_random_data_shows_no_edge` runs the setups on random walks. A result clearly above zero there would mean a detector cheats.

**Pessimistic fills.** Entry at the next open, cost on every trade, and a candle that touches both stop and target counts as a stop.

**One model is never enough.** `ai/consensus.py` sends the same report to Claude and ChatGPT separately, with no sight of each other's answer. BUY or SELL needs three things to line up: both models choose it, and the engine's own rules found a setup in that direction with no conflicts. Anything else is WAIT, and the reason says which test failed. Each model also rates five factors, so you can see where they differ even when they reach the same answer.

**The model does not analyse.** Code produces the report. Claude or ChatGPT rephrases it, and unknown numbers cause its text to be discarded.

## Security

Argon2 password hashes; HttpOnly, SameSite=Strict session cookie; signing out revokes every session; sign-up closes after the owner account, with a setup code in production; request limits on sign-in, uploads and explanations; validated input; only Caddy's ports are public.

Rate limits and the price poller live in memory, so run one API process. Move them to Redis before adding more.

## Adding things

- Another price source: implement `Provider` in `market/provider.py`.
- Another language: interface text is in the page components and report text in `engine/analysis.py`. Both need extracting into message files first.
