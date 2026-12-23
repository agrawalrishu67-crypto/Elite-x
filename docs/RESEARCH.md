# What the evidence says

Collected in December 2026. "Abstract only" means the full paper was not read, so treat those as leads, not proof.

**Short version:** no solid public evidence was found that these chart methods make money on spot gold by themselves. ELITE-X therefore measures every rule on your candles and shows the uncertainty instead of promising a win rate.

| Topic | Finding |
|---|---|
| Fair value gaps | Price reacted at gaps about 5 points more often than at random levels, in futures including gold, but costs used up the difference. [Barot 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7148099), abstract only |
| Sweeps and CHoCH | On four currency pairs, swept levels tended to continue rather than reverse, and the rules did not work as taught. [Mahadzva 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7430998), abstract only |
| Power of 3 | On Nasdaq futures the model added no direction beyond the daily trend: right 62 to 71% of the time with the trend, 25 to 30% against it. [Taylor 2026](https://arxiv.org/abs/2610.35887), abstract only |
| Stops near obvious levels | The best supported idea here. Real bank order data showed stop orders grouped just beyond round numbers in currencies. [Osler, New York Fed](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html) and her later staff report |
| Retail results | European regulators reported that 74 to 89% of retail CFD accounts lose money. [ESMA](https://www.esma.europa.eu/sites/default/files/library/esma35-43-1135_notice_of_pi_decisions_on_cfds_and_binary_options.pdf) |

No study was found that tests order blocks, CHoCH, inverse gaps or the golden zone on spot gold.

## What that means when using the app

- **Sample size.** Confirming an average gain of 0.2R takes roughly 200 to 800 trades. Under 30, the app says there are too few.
- **Many comparisons.** With twenty rows, one will often look good by luck. Check it again on candles that came later.
- **Costs.** The default is 0.30 USD an ounce. One broker-feed study averaged about 0.75, so set `TRADE_COST_USD` to what your broker really charges.
- **Hourly candle claim.** In a random walk the first half hour ends opposite to the full hour 25% of the time. That is the figure to beat, not zero.
