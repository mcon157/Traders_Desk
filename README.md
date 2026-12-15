# Traders Desk

A trading desk you run from a Linux machine. **Agents propose trades in stocks, options and crypto; a risk gate checks them; paper books run around the clock; live orders need you; and every decision is journaled and explained** in Markdown and PDF, so you can compare your trading with your agents' in the same units and read back *why* each trade was taken.

Focus: high-volatility **materials and technology** stocks (critical minerals, lithium, copper, uranium and reactors, semiconductors, quantum), their **options**, and **crypto** (BTC, ETH, SOL). Built for a small account (default $500 split into a $250 equities book and a $250 crypto book, profits reinvested) and for **Robinhood's official Trading MCP**, one confirmation per live order.

> **New here, or new to coding?** Start with **[GETTING_STARTED.md](GETTING_STARTED.md)**: a step-by-step install and use guide for every part of the desk ([PDF](docs/pdf/getting-started.pdf)).

> Educational software, not investment advice. Read [DISCLAIMER.md](DISCLAIMER.md). Most day traders lose money, and at small size fees are the biggest opponent; this desk exists to measure, cheaply and honestly, whether you and your agents can beat them.

![Demo review, page 1 (synthetic data)](docs/img/demo-review.png)

## What it does

| | |
|---|---|
| **Stock agent** | `orb`: opening-range breakout on "stocks in play" (Zarattini, Barbon & Aziz 2024). Bullish and bearish signals, each with a thesis, the numbers behind it, an invalidation level and its full scan. |
| **Options overlay** | Prices calls and puts as American options on a binomial tree (the model the DeepXDE American-put demo validates against), compares implied vol with forecast realized vol, maps the stock's stop and target into option terms, avoids puts inside the early-exercise region, and sizes by premium at risk. Bearish signals become puts. [Brief 04](docs/research/04-american-options-pinn-overlay.md). |
| **PINN** | DeepXDE port of the American-put demo (`desk/pricing/pinn_american.py`) with a validation script against the tree. |
| **Crypto agent** | `crypto-breakout`: 1-hour volatility breakout, long-only spot, ATR stops, trailing stop, time stop, and a **fee gate** that rejects trades whose target is under 3x the venue's round-trip cost. [Brief 05](docs/research/05-crypto-and-fees.md). |
| **Paper books** | Stateful, restart-safe, bar-by-bar: entries, stops, targets, trailing and time stops, end-of-day flattening, venue fees and slippage. The same code runs backtests and the live paper loop. |
| **24/7 runner** | `desk run` under systemd: crypto every minute, equities during the session, daily PDF reviews, phone alerts (ntfy), heartbeat, `desk halt` kill switch, daily loss stops. [Deploy guide](docs/deploy-linux.md). |
| **Risk gate** | Per-book risk profiles: % of equity at risk per trade, daily loss stop, position caps, separate option caps, no-entry cutoff, stop required, no shorting. |
| **Live orders** | Never sent by this code. Live tickets wait for you to type the exact phrase (`BUY 2 MP ...`) at a terminal; then an MCP client (Claude Code + Robinhood Trading MCP) places each with Robinhood's preview and your yes. See [CLAUDE.md](CLAUDE.md). |
| **Your trades** | `desk plan` before a trade, `desk import-robinhood` after; your trades get R-multiples and decision records too. |
| **Reports** | Scoreboard by source, equity curves, R-multiples, every agent scan (ORB names, option contracts, crypto bars and fee-gate rejections), and a card per trade with the plan, the outcome and a chart. |

## Quick start

```bash
git clone https://github.com/mcon157/Traders_Desk.git
cd Traders_Desk
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
desk demo                                   # synthetic equities week: ORB + options overlay
desk backtest-crypto --synthetic --days 60  # crypto agent on edge-free data: shows fee drag
desk price-option --S 40 --K 40 --days 7 --vol 0.6 --kind put
```

Run it around the clock on Linux: `bash deploy/install_linux.sh` ([guide](docs/deploy-linux.md)).

## Daily use

```bash
desk status                          # heartbeat, book equity (start + realized), open positions
desk halt --reason "CPI day"         # no new entries; open positions still exit by their rules
desk resume
desk plan                            # your own trade plan, before you trade
desk import-robinhood ~/Downloads/robinhood_activity.csv
desk analyze --book crypto
desk report review --book equities --since 2026-12-01
desk fetch-crypto --days 30 && desk backtest-crypto   # test the crypto agent on real candles
```

## Repository layout

```
config/desk.yaml            mode, books ($ and risk profile), fee venues, agent parameters, runner, alerts
config/universe.yaml        materials + tech stock universe by theme
desk/agents/                orb.py, options_overlay.py, crypto_breakout.py, llm_reviewer.py
desk/pricing/               black_scholes.py, american.py (tree, Greeks, IV, S*), vol.py, pinn_american.py (DeepXDE)
desk/broker/                paper_book.py (live loop + backtests), paper.py, robinhood_mcp.py (queue + fills)
desk/pipeline.py            agent -> overlay -> gate -> approval -> book (shared by demo, backtests, runner)
desk/runner.py              the always-on loop
desk/crypto.py              Coinbase/Kraken public candles, resampling, fee math
desk/ledger.py              book equity with profits reinvested
desk/risk.py, approval.py   the gate and the human-in-the-loop
desk/reports/               Markdown builders, figure CSVs, Markdown -> PDF
scripts/                    plain plotting scripts (one CSV per figure) and the PINN validation
deploy/                     systemd user service + installer
docs/research/              briefs 01-05 (PDFs in docs/pdf/)
```

`journal/`, `data/private/` and `reports/out/` are git-ignored: they hold your real trades.

## Research briefs

1. [Materials and technology universe](docs/research/01-materials-tech-universe.md)
2. [Aggressive intraday playbook](docs/research/02-aggressive-intraday-playbook.md)
3. [Connecting to Robinhood through MCP](docs/research/03-robinhood-mcp-integration.md)
4. [American options, PINNs, and the options overlay](docs/research/04-american-options-pinn-overlay.md)
5. [Crypto on a $500 desk: fees decide everything](docs/research/05-crypto-and-fees.md)

PDFs: `docs/pdf/`, rebuilt with `desk report docs`. Architecture: [docs/architecture.md](docs/architecture.md).

## Roadmap

- [x] Journal, risk gate, approval, paper books, ORB agent, Robinhood CSV import, MD/PDF reviews
- [x] American pricer, options overlay, DeepXDE PINN port, crypto agent with fee gate, 24/7 runner
- [ ] Robinhood Trading MCP read-only phase: bars, scans, option quotes, timestamped P&L history
- [ ] Alpaca paper adapter (real-time data and paper fills for stocks and crypto)
- [ ] PINN with sigma as an input: whole-chain implied vols in one pass
- [ ] More agents: gap-and-go, VWAP reclaim, news/catalyst triage (LLM), maker-only crypto entries
- [ ] Live phase: queue processing in Claude Code with per-order confirmation

## License

MIT. See [LICENSE](LICENSE).
