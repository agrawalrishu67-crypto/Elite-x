# Detection rules

These are the app's own definitions, written from course material the owner supplied. Thresholds the material left open were chosen for this app and are marked †. ATR is the average true range of recent candles. One pip is 0.10 USD.

## Candle patterns
- **Doji**: body at most 10% of the range†.
- **Engulfing**: opposite-colour body covers the previous body and is at least half an ATR†.
- **Hammer, shooting star**: rejection wick at least 60% of the range and twice the body†, after a fall or a rise.
- **Pin bar**: same shape without that prior move.
- **Morning star, evening star**: large candle, small one, then a close past the first one's midpoint.
- **Marubozu**: body at least 85% of a range of 1.3 ATR or more†.

## Structure
- A swing needs three candles on each side†. A higher low counts only once the high after it breaks.
- **BOS**: close beyond the last swing with the trend. **CHoCH**: close beyond the protected swing against the trend that then holds. A quick return is a failed break.

## Gaps
- **Fair value gap**: the first and third of three candles do not overlap.
- **Inverse gap**: a strong candle closes through a gap, which then acts from the other side. Tradeable only while untouched and at the top or bottom of the recent range.

## Liquidity
Swing highs and lows, equal highs and lows, and the previous trading day's high and low (day changes at 17:00 New York). A wick beyond that closes back is a sweep; a close beyond is a break.

## Setups
- **Power of 3**: a quiet range, a sweep of one side, a close back inside, then an entry by candle pattern, fair value gap, inverse gap, or the 0.5 to 0.618 retracement. **A+** means an inverse gap entry or a sweep of a major older level. The rest are Regular.
- **Breakout and retest**: close beyond the range, a retest candle, then a close beyond that candle. If it closes the other way, it is a fake breakout and the setup reverses.

Entry is the next candle's open. The stop goes beyond the sweep or the retest candle. Targets are the next untouched liquidity at 1R or more†. A setup unresolved after 96 candles is closed at market†.

## Not automated
Judging news, reading order flow, and choosing between setups. The course's claim that about 70% of hourly candles first run the wrong way is tested on your own data in Statistics.
