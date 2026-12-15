# Aggressive Intraday Playbook
_Research brief 02 · setups, the evidence behind them, the 2026 rule changes, and the risk math_

> **Start from the base rate.** In a study of everyone who began day trading Brazilian equity futures between 2013 and 2015 and kept at it for at least 300 days, 97% lost money, only 0.4% earned more than a bank teller's wage, and there was no sign that traders improved with practice ([Chague, De-Losso & Giovannetti](https://repositorioslatinoamericanos.uchile.cl/handle/2250/5040005)). The point of this desk is to find out, with numbers, whether you and your agents are in the other 3%, and to stop early and cheaply if not.

## What changed in 2026

- **The pattern day trader rule is gone.** The SEC approved FINRA's amendments to Rule 4210 in April 2026; they replace the day-trade count and the $25,000 minimum with intraday margin standards, effective June 4, 2026 ([FINRA Regulatory Notice 26-10](https://www.finra.org/rules-guidance/notices/26-10)). Brokers may phase the change in through October 20, 2027 ([Schwab](https://advisorservices.schwab.com/story/introduction-to-pattern-day-trader-rules)).
- **Robinhood implemented it on day one:** no more day-trade restrictions or day-trade calls in Robinhood margin accounts from June 4 ([Robinhood](https://robinhood.com/us/en/support/articles/day-trading/)). A margin account still needs $2,000 of equity ([E*TRADE](https://us.etrade.com/knowledge/library/margin/pattern-day-trading-rule-change)).
- **Settlement still matters in cash accounts.** In a Robinhood Agentic cash account, proceeds from closed stock and option positions take one business day to settle. A "limited margin" Agentic account can reuse unsettled proceeds but gives no borrowing or leverage, and margin borrowing is not enabled for Agentic accounts ([Robinhood](https://robinhood.com/us/en/support/articles/fkiBw290/)). For an agent that trades several times a day, limited margin is the practical setting.

## The risk math the desk is built on

**R** is the amount you lose if the stop is hit. Every result is reported in R as well as dollars, so a $40 trade and a $400 trade, or your trade and an agent's, are directly comparable.

**Expectancy** per trade = (win rate × average win) − (loss rate × average loss). A momentum system can win only one trade in three and still be strongly positive if winners average 4R or more; a system that wins 80% of the time can still lose money if one loss is 5R.

**Streaks are certain.** At 2% risk per trade, ten losses in a row cost 1 − 0.98^10, about 18%, of the account. With a one-in-three win rate, long losing runs are normal, not a sign the system broke. That is why the aggressive profile caps risk at 2% per trade and stops new entries after a 6% daily loss (`config/desk.yaml`). Aggressive should mean high-volatility names and concentrated positions, not unbounded loss.

## Setups

Each setup below lists the rule, where it is invalidated, what the desk records, and whether an agent implements it yet.

### 1. Opening Range Breakout on stocks in play (implemented: `orb` agent)

**Evidence.** Zarattini, Barbon and Aziz tested 5-minute ORB on more than 7,000 US stocks from 2016 to 2023 and restricted it to "stocks in play", names with unusually high opening volume, usually because of news. Trading only the top 20 stocks in play produced over 1,600% net, a Sharpe ratio of 2.81 and 36% annualized alpha in their backtest ([SSRN 4729284](https://alexandria.unisg.ch/handle/20.500.14171/122125)); limiting the strategy to stocks in play helped even after transaction costs ([HSG](https://www.alexandria.unisg.ch/entities/publication/ab50f49b-4d5c-4aa8-aaa1-af7a4c131008)).

**Caveat.** An independent replication of the authors' earlier ORB paper on five index CFDs (2015 to mid-2026) reproduced the gross results but found roughly zero after trading costs ([MQL5](https://www.mql5.com/en/blogs/post/776235)). Costs, slippage and execution decide whether this edge survives for you. The paper broker charges slippage on every fill for this reason.

**Rule (as implemented).** Opening range = first 5 minutes. Relative volume = today's opening-range volume ÷ its 14-day average. Keep price ≥ $5 and 14-day ATR ≥ $0.50, take the top names by relative volume, buy a break of the opening-range high if the first candle was bullish. Stop 10% of ATR from entry. Hold to the close unless a target is configured. A bearish first candle means a short in the paper; the desk skips it because shorting is off.

**Invalidation.** Price returns to the stop: the breakout failed.

**Records.** Relative volume, OR high/low/range, ATR, gap, stop distance, the full scan (every name and why it was taken or passed).

### 2. Gap-and-go / premarket high break (planned agent)

**Idea.** A stock gapping on real news, holding above the premarket high, continues in the gap's direction. **Entry:** break of the premarket high (or first 1-minute high) on volume. **Stop:** below the low of the first pullback or the opening range. **Invalidation:** the gap starts filling, price loses VWAP. **Watch-out:** for small caps, a gap on news is often followed by a share offering; check filings. **Records:** gap %, premarket volume, catalyst text, float, distance to VWAP.

### 3. VWAP reclaim or rejection (planned agent)

**Idea.** On trend days, institutions benchmark to VWAP; a reclaim of VWAP after an early dip (or a rejection from below) often marks the direction for the rest of the session. **Entry:** first close back above VWAP with rising volume. **Stop:** below the reclaim candle's low. **Invalidation:** two closes back below VWAP. **Records:** distance from VWAP, time of day, sector ETF trend.

### 4. News and catalyst momentum (human-led, LLM-assisted)

**Idea.** DOE or DoD awards, NRC milestones, export-control headlines and earnings surprises create the stocks in play the other setups need. **Where agents help:** triaging headlines and filings into a short list with the catalyst written out. **Where you lead:** judging whether the news is material; for nuclear and materials names this is your edge. **Records:** the catalyst in one sentence, its source, time of first headline vs. your entry.

### 5. Sector sympathy (risk overlay)

When one critical-minerals or quantum name moves on news, peers often follow. That can be traded, but the desk counts same-basket positions against the open-position limit, and the review shows whether sympathy trades actually paid.

### 6. Leveraged ETFs intraday: SOXL / SOXS (planned)

3x daily-reset products amplify semiconductor moves. **Intraday only:** daily reset makes multi-day returns drift away from 3x the index. Size them by their own ATR, which the risk gate does automatically.

### 7. Short-dated options (implemented on paper: options overlay)

The highest-risk tool on this list. The options overlay (brief 04) turns ORB signals into short-dated calls or puts only when the American-model value at the stock's forecast realized vol beats the ask, and sizes by premium at risk. Bearish signals become puts, which is how the desk takes the short side. Robinhood's agent tools include options orders, but options access needs a separate upgrade ([Robinhood](https://robinhood.com/us/en/support/articles/fkiBw290/)). Keep it on paper until the option trades show a positive expectancy in R over a meaningful sample.

## How to tell whether any of this works for you

1. Run the ORB agent on paper alongside your own trading for at least 50 to 100 trades per source.
2. Compare expectancy in R, profit factor and maximum drawdown by source and by setup (`desk analyze`).
3. Read the trade cards for losing trades: was it a plan-following loss (fine) or a mistake (fixable)?
4. Only then consider the live path in brief 03, starting with a small Agentic account balance.
