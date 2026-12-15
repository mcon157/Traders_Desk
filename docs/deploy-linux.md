# Running the desk 24/7 on a Linux desktop

The runner (`desk run`) is one Python process that polls every 60 seconds. It is light: a few
HTTP requests a minute and some pandas. Any always-on Linux desktop is enough.

## Install

```bash
git clone https://github.com/mcon157/Traders_Desk.git
cd Traders_Desk
bash deploy/install_linux.sh
```

The script creates `.venv`, installs the package with the `data` extra (yfinance), runs the tests,
installs `~/.config/systemd/user/traders-desk.service`, starts it, and enables *linger* so the
service survives logout and starts at boot.

## Day-to-day

| Task | Command |
|---|---|
| Is it alive? books, equity, open positions | `.venv/bin/desk status` |
| Live log | `journalctl --user -u traders-desk -f` or `tail -f journal/runner.log` |
| Stop new entries (positions still exit by their rules) | `.venv/bin/desk halt --reason "news"` |
| Allow entries again | `.venv/bin/desk resume` |
| Stop the process | `systemctl --user stop traders-desk` |
| After editing `config/desk.yaml` | `systemctl --user restart traders-desk` |
| Daily reviews | `reports/out/crypto_YYYY-MM-DD/review.pdf`, `reports/out/equities_YYYY-MM-DD/review.pdf` |

## Phone alerts

Install the free **ntfy** app, subscribe to a long random topic name, and put the same name in
`.env` as `NTFY_TOPIC=...` (then restart the service). You get a push for every paper entry and
exit, the daily reviews, runner errors, and, in live mode, every ticket waiting for approval.
Anyone who guesses the topic can read it, so use a random string; messages never contain account
details.

## Keep the machine awake

A sleeping desktop stops the runner. Either set "never suspend" in your desktop's power settings,
or (systemd systems) `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target`.
Undo with `unmask`. A small UPS helps if power blips are common; after any outage the service
restarts on boot and the paper books resume from `journal/books/*.json`.

## What runs when

- **Crypto book, 24/7:** new 1-minute candles from Coinbase's public API every minute; exits
  checked on every candle; the breakout agent evaluates each symbol once per closed bar
  (1-hour bars by default).
- **Equities book, 09:30-16:00 ET on weekdays:** 1-minute bars from yfinance (delayed, paper
  only); the ORB agent decides at 09:35; the options overlay checks the listed chain for a
  cheaper way to express each signal; everything is flattened by 15:55.
- **Reviews:** crypto at 00:10 UTC for the previous UTC day; equities at 16:20 ET.

## Paper vs. live

The runner trades only the paper books. With `mode: live` it still never sends an order: it
writes proposals as pending tickets and pushes an alert; you approve each one at a terminal with
`desk approve` (typed phrase), and an MCP client places it with the broker's own preview and your
confirmation (see `CLAUDE.md` and research brief 03).

## Security notes

- The service runs as your user, with systemd sandboxing that only lets it write inside the repo
  and `/tmp`.
- No broker credentials live in this repo or its `.env`. The Robinhood Trading MCP uses OAuth in
  your MCP client.
- `journal/`, `data/private/` and `reports/out/` are git-ignored; do not commit them to the
  public repo.
