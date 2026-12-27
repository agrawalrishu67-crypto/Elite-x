# ELITE-X

A private XAUUSD chart-intelligence web app for learning and analysis. It marks the chart by a fixed set of rules, explains what it sees, lets you replay history candle by candle, and measures how often each rule worked.

It never places an order, never predicts the next candle, and never shows a win probability for a setup. Trading stays manual.

For a direction, Claude and ChatGPT judge the same report separately. If they disagree with each other, or with the rules the engine applied, the answer is WAIT.

| Page | What it does |
|---|---|
| Trade | A summary of the same reading in words: the candle forming now, the price action behind it, and buy, sell or wait with entry, stop, targets and size. Nothing is placed for you |
| Chart | The main screen. Candles with chart patterns, candle patterns, order blocks, BOS and CHoCH, fair value and inverse gaps, liquidity, Power of 3 phases and setups. Replay, drawings, position size, written explanation, and a buy, sell or wait verdict from two models |
| Compare | Four timeframes side by side, with conflicts between them |
| Learn | Next-candle practice (both scenarios, what would prove each wrong, similar past candles) and lessons on each pattern |
| Statistics | Every pattern against a baseline and every setup after costs, with uncertainty ranges |
| Backtest | Replays the app's own setups over a date range with filters, costs and an out-of-sample split |
| Releases | What the US Bureau of Labor Statistics and the Federal Reserve have scheduled, and how gold actually moved around the same releases in your own candles. No forecasts |
| Risk | Your balance and limits, what today and this week have cost, and whether one more trade fits |
| My trades | Imports a MetaTrader report or CSV and compares your trades with the rules |
| History | Saved explanations and verdicts, each linked to the chart it was made from |

## Run it on your computer

You need [Docker](https://docs.docker.com/get-docker/).

```sh
cp .env.example .env      # fill in JWT_SECRET, POSTGRES_PASSWORD and TWELVEDATA_API_KEY
docker compose up -d --build
```

Open http://localhost:3000 and create the owner account.

No Twelve Data key yet? `docker compose exec api python -m scripts.seed_synthetic` fills the empty database with random candles so you can try the screens. They are not gold prices, and the app says so on every page. The first real prices delete them.

To put it on AWS, follow [docs/DEPLOY_AWS.md](docs/DEPLOY_AWS.md).

## Keys

Keys go only in `.env` on the server. The browser never receives them.

- `TWELVEDATA_API_KEY` supplies prices. The app counts requests and stops at your plan's limit. Twelve Data's basic licences are for personal use, so check their terms before letting other people in.
- `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` are optional. Claude (`claude-opus-5-6`) or ChatGPT (`gpt-6.2-sol`) then rewrites the finished report in plain English. Connect both and you choose on the chart. They get the report only, never your trades. If the text contains a number that is not in the report, the app discards it and uses fixed wording.
  - Claude: this model requires 30-day data retention at Anthropic. If a safety filter declines a request, Anthropic may answer with a fallback model.
  - ChatGPT: this uses the OpenAI API, which is billed apart from a ChatGPT subscription. Requests are sent with storage off. Change the model with `OPENAI_MODEL`.

## Develop

```sh
# API: Python 3.13 and PostgreSQL with databases elitex and elitex_test (user and password elitex)
cd backend && pip install -r requirements-dev.txt
export JWT_SECRET=$(openssl rand -hex 32) COOKIE_SECURE=false
alembic upgrade head && uvicorn app.main:app --reload
pytest -q && ruff check .

# Web: Node 24
cd frontend && npm install && npm run dev
```

API reference: http://localhost:8000/api/docs while the API runs.

## Read more

- [docs/RULES.md](docs/RULES.md): exactly how each pattern and setup is detected
- [docs/RESEARCH.md](docs/RESEARCH.md): what published evidence says about these methods
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the code fits together

Charts by [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) (Apache 2.0).

## The release calendar

Dates come from two official feeds, read directly and stored:

- The BLS news release schedule, `https://www.bls.gov/schedule/news_release/bls.ics`
- The Federal Reserve's own FOMC calendar page, `https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm`

The server needs outbound access to both. It refetches at most once an hour, and a failed fetch leaves the stored
calendar in place and says on the page that it may be out of date. No event is ever written by a model, and the app
does not predict what a release will say. To add a paid headlines provider later, write a function returning
`list[Event]` and add it to `SOURCES` in `backend/app/news/sources.py`; nothing else changes.

## Order blocks

The last candle against a move, where that move both displaces price and leaves a fair value gap
behind it. The zone is that candle's full range and it is known only at the candle that finished the
move. Each zone is then fresh, tapped once price returns to it, or broken once a candle closes
through its far side. A zone is a place where price reacted before, not a promise that it will again.

## Chart patterns

`backend/app/engine/formations.py` finds double tops and bottoms, triple tops and bottoms, head and
shoulders and its inverse, ascending, descending and symmetrical triangles, rising and falling wedges,
and bull and bear flags. Each one is found only from pivots that are already confirmed, so a shape
never appears on a candle that had not closed, and each is then followed:

| State | Means |
|---|---|
| forming | The shape is complete and price has not left it |
| confirmed | A candle closed through the line that defines it |
| failed | Price went the other way, beyond the shape, first |
| expired | Neither happened within a fair number of candles |

A shape is not a forecast. On random practice candles these shapes confirm about as often as they fail,
and a test holds the detector to that, so nothing here can pretend to an edge it does not have.
