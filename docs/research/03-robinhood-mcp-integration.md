# Connecting the Desk to Robinhood through MCP
_Research brief 03 · what Robinhood's Trading MCP offers and how the desk will use it_

> **Summary.** Robinhood runs an official Trading MCP server for AI agents. Agents trade only in a separate, separately funded *Agentic* account. The desk will connect in three phases: paper and CSV import now, read-only MCP next, and live orders last, with one human confirmation per order.

## What Robinhood offers

- **Launch.** Robinhood announced Agentic Trading on May 27, 2026, launching in beta with equities only ([Robinhood newsroom](https://robinhood.com/us/en/newsroom/robinhood-is-now-open-to-agents/)). Its product page now lists equities, options and crypto through the MCP server ([Robinhood](https://robinhood.com/us/en/agents/external-agents)).
- **Ring-fenced account.** You open a dedicated Agentic account; the agent can only use the money you deposit there, not your main portfolio ([Robinhood newsroom](https://robinhood.com/newsroom/robinhood-is-now-open-to-agents)). It can read your other accounts but place trades only in the Agentic one ([Robinhood](https://robinhood.com/us/en/support/articles/built-in-trading-agent-overview/)).
- **Endpoint.** `https://agent.robinhood.com/mcp/trading`, authenticated in your MCP client. For Claude Code the documented command is `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading`; in Claude Desktop it is added as a custom connector ([Robinhood](https://robinhood.com/us/en/support/articles/agentic-trading-overview/)).

### Tools the desk cares about

From Robinhood's tool list ([Robinhood](https://robinhood.com/us/en/support/articles/fkiBw290/)):

| Purpose | Tools | Desk use |
|---|---|---|
| Account | `get_portfolio`, `get_accounts` | equity and buying power for sizing |
| Quotes and depth | `get_equity_quotes` (up to 20 symbols), `get_equity_price_book` (Level 2, up to 4) | live context for tickets |
| Bars and indicators | `get_equity_historicals`, `get_equity_technical_indicators` | feed the agents' bars |
| Scanning | `create_scan`, `run_scan`, `get_scanner_filter_specs` | morning stocks-in-play list |
| Calendar | `get_earnings_calendar`, `get_earnings_results` | event risk on tickets |
| Orders | `review_equity_order`, `place_equity_order`, `cancel_equity_order`, `get_equity_orders` | live execution with preview |
| Results | `get_realized_pnl`, `get_pnl_trade_history` | timestamped fills for the journal |
| Options | `review_option_order`, `place_option_order`, chains and quotes | later; needs options approval |

### Robinhood's own controls, and their limits

Robinhood sends a push notification for every agent trade, shows a real-time activity feed and P&L, has a one-tap disconnect, and has agents preview orders with you "when appropriate" ([Robinhood newsroom](https://robinhood.com/us/en/newsroom/robinhood-is-now-open-to-agents/)). Its help page also says that if you have told the agent to act without asking, it can trade without confirmation ([Robinhood](https://robinhood.com/us/en/support/articles/fkiBw290/)). Robinhood's disclosures warn that agents can misread instructions, act on stale data or behave unpredictably ([InvestmentNews](https://www.investmentnews.com/fintech/robinhood-just-made-a-bold-move-into-ai-powered-trading-for-the-retail-market/266771)).

The desk therefore adds its own gate in front of Robinhood's instead of relying on the agent's judgment about when to ask.

## Integration plan

### Phase 0: now

- Agents trade the **paper** account against bars (`desk demo`, `desk scan`, `desk paper-fill`).
- Your real trades come in from Robinhood's account activity CSV (`desk import-robinhood`), linked to the plans you wrote with `desk plan`.

### Phase 1: read-only MCP

Use the Trading MCP only for data: bars, scans, earnings calendar, and `get_pnl_trade_history` for timestamped fills (the CSV has dates only, so hour-of-day statistics need this). No order tools are called in this phase.

### Phase 2: live orders, one confirmation each

1. An agent proposes a ticket; the risk gate checks it (`desk scan`).
2. You approve it at a terminal by typing the exact phrase, for example `BUY 40 MP` (`desk approve`). There is no flag or setting that skips this, and the prompt refuses piped input.
3. The approved ticket is written to `journal/live_queue/`.
4. In Claude Code with the Robinhood MCP connected, Claude reads the queue, calls `review_equity_order`, shows you Robinhood's preview and warnings, and calls `place_equity_order` only after you confirm that specific order in chat (rules in `CLAUDE.md`).
5. The fill is journaled with `desk record-fill`, and exits follow the ticket's stop and close plan.

**Never** give the agent a standing instruction to trade without asking, and fund the Agentic account only with money you can afford to lose entirely.

## A paper sandbox with real data: Alpaca

Robinhood's Agentic account trades real money, and I found no paper mode for it. Alpaca offers a free paper account, its official MCP server defaults to paper trading, and it needs a deliberate key and setting change to go live ([Alpaca docs](https://docs.alpaca.markets/us/docs/alpaca-mcp-server)). That makes it a good place to run agents on live market data before Phase 2.

## What not to use

Several unofficial Robinhood MCP servers wrap the `robin_stocks` library and ask for your Robinhood username and password in environment variables; one says plainly that it uses an unofficial API that may break without notice ([PyPI](https://pypi.org/project/robinhood-mcp)). With an official OAuth server available, there is no reason to hand your main-account password to third-party code.
