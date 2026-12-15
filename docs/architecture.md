# Architecture

```mermaid
flowchart LR
    D1[Crypto candles<br/>Coinbase public API] --> CA[crypto-breakout agent<br/>fee gate]
    D2[Stock bars + option chains<br/>yfinance / Robinhood MCP] --> ORB[orb agent]
    ORB --> OV[options overlay<br/>American pricer, vol edge, S*]
    H[You: desk plan] --> R
    CA --> R[Risk gate<br/>per-book profiles]
    OV --> R
    R -->|blocked| J[(Journal)]
    R -->|paper| PB[Paper books<br/>equities / crypto]
    R -->|live| P{desk approve<br/>typed phrase}
    P --> Q[live_queue/]
    Q --> M[MCP client + Robinhood Trading MCP<br/>preview, your yes, place]
    M --> F[desk record-fill]
    RH[Robinhood activity CSV] --> I[desk import-robinhood]
    PB --> J
    F --> J
    I --> J
    J --> L[Ledger<br/>equity = start + realized]
    L --> R
    J --> AN[Round trips + metrics<br/>you vs each agent]
    AN --> REP[Markdown + PDF reviews]
    RUN[desk run under systemd<br/>heartbeat, HALT, alerts] -.drives.-> CA
    RUN -.drives.-> ORB
    RUN -.drives.-> PB
```

## Pieces

| Module | Job |
|---|---|
| `desk/models.py` | `DecisionRecord` (why), `OrderTicket` (what: equity, option or crypto, with book and exit rules), `Fill` |
| `desk/agents/` | `orb.py`, `options_overlay.py`, `crypto_breakout.py` propose tickets with reasoning and scans; `llm_reviewer.py` argues against them |
| `desk/pricing/` | Black-Scholes, CRR American (price, tree Greeks, IV, exercise boundary), realized vol, DeepXDE PINN |
| `desk/pipeline.py` | The one path every proposal takes: overlay, review, gate, approval, book |
| `desk/risk.py` | Sizing (whole shares, contracts, fractional coins) and the gate, with separate option caps |
| `desk/ledger.py` | Book equity with profits reinvested; feeds sizing and the daily loss stop |
| `desk/broker/paper_book.py` | Stateful bar-by-bar paper execution with fees; shared by backtests and the runner |
| `desk/broker/robinhood_mcp.py` | Writes approved live tickets for the MCP client and records fills coming back |
| `desk/runner.py` | Always-on loop: crypto every minute, equities in session, reviews, alerts, heartbeat, HALT |
| `desk/crypto.py` | Public candle feeds, resampling, round-trip cost |
| `desk/reports/` | Markdown builders, figure CSVs, Markdown-to-PDF |

## Design rules

1. **Agents propose, they never execute.** Execution belongs to a paper book, or to you and the MCP client for live orders.
2. **Every trade carries its argument.** No ticket without a thesis, signals and an invalidation level; yours included.
3. **Everything is in R.** Results are comparable across sizes, assets and sources.
4. **Costs are first-class.** Venue fees and slippage are charged on every paper fill, and crypto signals must clear a fee gate.
5. **Backtest code = live code.** The paper book and pipeline are the same in `desk backtest-crypto`, `desk demo` and `desk run`.
6. **Paper is conservative.** Stops inside the entry bar count as hit; stop beats target inside one bar.
7. **Private data stays private.** `journal/`, `data/private/` and `reports/out/` are git-ignored because the repo is public.
