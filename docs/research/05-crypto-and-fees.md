# Crypto on a $500 Desk: Fees Decide Everything
_Research brief 05 · venues, costs, the evidence on intraday crypto, and how the crypto agent is set up_

> **Summary.** At entry-level fee tiers, getting in and out of a crypto position costs about 0.6% to 2% of the position. Published intraday edges in Bitcoin are a few hundredths of a percent per trade. Classic high-frequency trading is therefore not possible at this size: the desk's crypto agent trades fewer, larger moves on 1-hour bars, and a fee gate refuses any trade whose target is not at least three times its round-trip cost.

## What it costs to trade

| Venue (entry tier) | Maker | Taker | Round trip, taker both sides + 0.05% slippage each way |
|---|---|---|---|
| Robinhood Crypto, default route | no commission; cost is in the spread | about 0.95% each way | about 2.0% |
| Coinbase Advanced (US) | 0.50% | 0.90% | 1.9% |
| Kraken Pro, Tier 1 | 0.40% | 0.80% | 1.7% |
| Alpaca | 0.15% | 0.25% | 0.6% |

Sources: on Robinhood's default route, Robinhood Crypto has received $0.95 of every $100 traded since June 15, 2026, inside the spread, for example $0.95 of a 0.96% buy spread ([Robinhood](https://robinhood.com/support/articles/crypto-order-routing/)). Coinbase set US entry-level spot fees at 0.50% maker and 0.90% taker on September 16, 2026 ([Securities.io](https://www.securities.io/coinbase-lowers-advanced-trading-fees-with-tiers-starting-at-10-000/)). Kraken Pro's Tier 1 is 40 bps maker and 80 bps taker ([Kraken](https://blog.kraken.com/product/pro/new-kraken-pro-fee-tiers)). Alpaca's first tier is 0.15% maker and 0.25% taker ([Alpaca docs](https://docs.alpaca.markets/docs/crypto-fees)); Alpaca crypto is available only in some US states. These numbers live in `config/desk.yaml` under `venues`; check your own fee screen and edit them.

## What the evidence says about short-horizon crypto

Shen, Urquhart and Wang found intraday time-series momentum in Bitcoin and showed it is driven by liquidity provision ([Financial Review, 2022](https://research.birmingham.ac.uk/en/publications/bitcoin-intraday-time-series-momentum/)). The size of the edge is the point: their rules earned about 0.03% to 0.10% per trade before costs, with break-even costs of 3 to 10 basis points, so they lose money at a 25 bp exchange fee unless levered ([accepted manuscript](https://reading-9.eprints-hosting.org/100181/3/21Sep2021Bitcoin%20Intraday%20Time-Series%20Momentum.R2.pdf)). A retail account paying 60 to 200 bp per round trip is 10 to 60 times above that break-even.

## What the desk does about it

**The fee gate.** For every signal, the crypto agent computes the round-trip cost at the configured venue and rejects the trade unless the target distance is at least `fee_multiple` (default 3) times that cost. It also reports **fees in R**: the round-trip cost divided by the stop distance. A trade whose fees eat 0.5R needs a large edge just to break even.

**Longer bars.** On 15-minute bars with Kraken fees, the round trip cost a median 1.7R per trade, and the gate rejected every otherwise valid breakout in a 30-day synthetic run (97 of 97). The default is therefore 1-hour bars: break the last 24 hours' high, above EMA50, on 1.5x median volume; stop 2 ATR, target 6 ATR, trailing stop 3 ATR after +1R, 2-day time stop, 2-hour cooldown.

**A clean cost test.** `desk backtest-crypto --synthetic` generates prices with volatility regimes but no drift and no momentum, so no strategy has an edge on it. Over 60 synthetic days from a $250 book, the 1-hour breakout agent lost $102 at Kraken fees ($68 of it fees, 34 trades) and $60 at Alpaca fees ($25 fees, 35 trades). On a market with no edge, the venue choice alone changed the loss by about 40%. These are outputs of the repo's own simulator, not market results; run the same command on real candles (`desk fetch-crypto --days 30`, then `desk backtest-crypto`) before trusting any setting.

**Spot, long-only, no leverage.** The crypto risk profile lets one position use the whole crypto book, caps risk at 2% of book equity per trade and 6% per day, and allows two open positions.

**Compounding.** Book equity is the start plus realized P&L, so sizes grow as the book grows and shrink after losses: earnings are reinvested without extra steps.

## Practical choices for you

1. **Venue.** Robinhood is convenient and its Trading MCP supports crypto orders for agents (`place_crypto_order`), but its default-route cost is the highest in the table. If Alpaca crypto is available in Tennessee, it is the cheapest here and also offers paper trading; otherwise Kraken Pro.
2. **Order type.** Limit (maker) entries roughly halve the cost on Kraken and Coinbase. The paper book charges maker fees for limit fills and taker fees for market and stop fills.
3. **Symbols.** BTC, ETH and SOL against USD: deepest books, tightest spreads. Weekend and late-night liquidity is thinner.
4. **Expect few trades.** On 1-hour bars with a fee gate, a quiet week may bring none. That is the agent declining to pay fees for noise.
