# Traders Desk: Install and Use Guide
_For people with little or no coding experience · every step, from an empty computer to a desk that runs around the clock_

> **Read this first.** Traders Desk starts in **paper mode**: every trade is simulated, and no money moves. It never places a real-money order by itself; real orders (Part 12) need you to approve each one. This is educational software, not investment advice. Most people who day trade lose money, so practice on paper for weeks before you risk anything.

## What you will do

| Part | What | Time |
|---|---|---|
| 1-2 | Check what you need and learn three terminal basics | 10 min |
| 3-5 | Install the tools, download the desk, set it up | 20-30 min |
| 6-7 | Run the practice demos and read the reports | 15 min |
| 8 | Change settings (money per book, risk, coins) | 5 min |
| 9 | Leave it running 24/7 on Linux, with phone alerts | 15 min |
| 10-11 | Track your own Robinhood trades; test on real crypto prices | as needed |
| 12 | Real money (optional, advanced) | later |
| 13-14 | Troubleshooting and a command cheat sheet | reference |

## Part 1. What you need

- **A computer.** To leave the desk running day and night you need **Linux** (Ubuntu, Linux Mint, Fedora, Pop!_OS and similar). To try it out, **Windows 10/11** or a **Mac** also work; only the 24/7 background service in Part 9 is Linux-only.
- **An internet connection.**
- **About 30-45 minutes** the first time.
- **Optional:** a phone for alerts (Part 9), and a Robinhood account if you want to import your own trades (Part 10) or, much later, trade real money (Part 12).

You do not need any money, broker account or programming knowledge to follow Parts 1-9.

## Part 2. Terminal basics

A **terminal** is a window where you type commands instead of clicking. Everything in this guide is a command you can copy and paste.

**Open a terminal**

- **Linux:** press `Ctrl` + `Alt` + `T`, or search your apps for "Terminal".
- **Mac:** press `Cmd` + `Space`, type `Terminal`, press `Enter`.
- **Windows:** open the Start menu, type `PowerShell`, open **Windows PowerShell**.

**Run a command**

1. Copy the command from a grey box in this guide.
2. Paste it into the terminal: `Ctrl` + `Shift` + `V` on Linux, `Cmd` + `V` on Mac, `Ctrl` + `V` (or right-click) on Windows.
3. Press `Enter` and wait until the terminal shows its prompt again (the line ending in `$`, `%` or `>`).

**Three things worth knowing**

- `cd` means "change directory" (go into a folder). `cd ~` goes to your home folder.
- Lines starting with `#` inside the grey boxes are notes. Pasting them is harmless.
- When a command asks for your **password**, nothing appears while you type. That is normal: type it and press `Enter`.

## Part 3. Install the tools (one time)

You need **Python 3.10 or newer** (the language the desk is written in) and **Git** (to download and update it).

### Linux (Ubuntu, Debian, Mint, Pop!_OS)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
python3 --version
```

The last line should print `Python 3.10` or a higher number. On **Fedora** use `sudo dnf install -y python3 python3-pip git` instead.

### Mac

1. Download Python from [python.org/downloads](https://www.python.org/downloads/) and run the installer.
2. In Terminal, type `git --version` and press `Enter`. If Git is missing, the Mac offers to install it ("Command Line Tools"): accept.
3. Check: `python3 --version` should print 3.10 or higher.

### Windows

1. Download Python from [python.org/downloads](https://www.python.org/downloads/). In the installer, **tick "Add python.exe to PATH"** before clicking Install.
2. Download Git from [git-scm.com](https://git-scm.com/download/win) and install it with the default options. (You can skip Git and use the ZIP download in Part 4 instead.)
3. Close PowerShell, open a new one, and check: `py --version` should print 3.10 or higher.

## Part 4. Download Traders Desk

**Option A, with Git (recommended: makes updating easy)**

```bash
cd ~
git clone https://github.com/mcon157/Traders_Desk.git
cd Traders_Desk
```

**Option B, without Git**

1. Open [github.com/mcon157/Traders_Desk](https://github.com/mcon157/Traders_Desk) in your browser.
2. Click the green **Code** button, then **Download ZIP**.
3. Unzip it into your home folder and rename the folder from `Traders_Desk-main` to `Traders_Desk`.
4. In the terminal: `cd ~/Traders_Desk` (Windows: `cd $HOME\Traders_Desk`).

From now on, every command in this guide is run from inside this `Traders_Desk` folder.

## Part 5. Set it up (one time)

This creates a private "box" for the desk's Python packages (a **virtual environment**, folder `.venv`), installs everything, and runs the built-in self-checks.

**Linux and Mac**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[data,dev]"
pytest
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[data,dev]"
pytest
```

If Windows says "running scripts is disabled on this system", run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer `Y`, and run the `Activate.ps1` line again.

**What success looks like:** the prompt now starts with `(.venv)`, the install ends with "Successfully installed ...", and `pytest` ends with a green line such as `31 passed`. Any line saying `failed` or `error` means something went wrong; see Part 13.

> **Every time you open a new terminal** you must step back into the folder and the box before using the desk:
>
> Linux/Mac: `cd ~/Traders_Desk` then `source .venv/bin/activate`
>
> Windows: `cd $HOME\Traders_Desk` then `.venv\Scripts\Activate.ps1`
>
> If you forget, the terminal answers `desk: command not found`.

## Part 6. Your first run: practice with made-up data

These three commands need no internet and no account. They use **synthetic** (computer-generated) prices with fake symbols such as `DEMO-A`, so the numbers say nothing about real markets; they show you how the desk works.

**6.1 A practice week of stock and option trading**

```bash
desk demo
```

It takes under a minute, prints a scoreboard, and writes a report. Open it:

- Linux: `xdg-open reports/out/demo/review.pdf`
- Mac: `open reports/out/demo/review.pdf`
- Windows: `start reports\out\demo\review.pdf`

**6.2 Two months of crypto trading on data with no edge**

```bash
desk backtest-crypto --synthetic --days 60
```

The report is `reports/out/backtest-crypto/review.pdf`. The made-up prices are random by design, so no strategy can win on them; the loss you see is mostly what fees and slippage cost. That is the lesson: at a small account size, fees are the biggest opponent.

**6.3 The option calculator**

```bash
desk price-option --S 40 --K 40 --days 7 --vol 0.6 --kind put
```

This prices a put option (stock at $40, strike $40, 7 days left, 60% volatility): its value, its sensitivities (the "Greeks"), and the early-exercise boundary. Change the numbers to explore.

## Part 7. How to read a report

Each review PDF has a **scoreboard**, **charts**, a **trades table**, **"How the agents decided"** (every candidate an agent looked at and why it took or skipped it), and a **trade card** for each trade: the plan before entry, the numbers behind it, what happened, and an automatic post-mortem.

| Word | Meaning |
|---|---|
| Paper trade | A simulated trade. No money moves. |
| Book | A separate pot of money: `equities` (stocks and options) and `crypto`. Each starts at $250 by default; profits stay in the book and are reinvested. |
| Source | Who made the trade: `human` (you), `orb-5m` (stock agent), `orb-5m+options`, `crypto-breakout`. |
| Stop | The price where the trade is admitted wrong and closed. |
| Target | The price where profit is taken. |
| Trailing stop | A stop that follows the price up once a trade is winning, to lock in profit. |
| R | The amount you planned to lose if the stop hit. A trade that made twice that is +2R; a normal loss is about -1R. |
| Win % | Share of trades that made money. Low is fine if winners are much bigger than losers. |
| Expectancy / Exp. R | Average result per trade, in dollars / in R. Above zero over many trades is the goal. |
| Profit factor | Total won divided by total lost. Above 1 means net profit. |
| Max DD | Maximum drawdown: the largest drop from a high point. |
| Fee gate | The crypto agent's rule: skip any trade whose target is less than 3x what it costs to get in and out. |
| Halt | The kill switch: no new trades; open ones still close by their rules. |

## Part 8. Change the settings

All settings are in one file, `config/desk.yaml`. Make a backup first:

```bash
cp config/desk.yaml config/desk.backup.yaml
```

Open it in a text editor:

- Linux: `xdg-open config/desk.yaml` (or `nano config/desk.yaml` to edit inside the terminal: save with `Ctrl` + `O`, `Enter`, exit with `Ctrl` + `X`)
- Mac: `open -e config/desk.yaml`
- Windows: `notepad config\desk.yaml`

**Rules for this file:** keep the spaces at the start of each line exactly as they are (use spaces, never the Tab key); text after `#` is a note; keep the `name: value` pattern.

| To change | Find this line | Example |
|---|---|---|
| Money in the stock book | `books:` > `equities:` > `start_equity:` | `start_equity: 250` |
| Money in the crypto book | `books:` > `crypto:` > `start_equity:` | `start_equity: 250` |
| Coins to trade | `books:` > `crypto:` > `symbols:` | `[BTC-USD, ETH-USD, SOL-USD]` |
| Crypto exchange fees to assume | `books:` > `crypto:` > `venue:` | `kraken_pro`, `coinbase_advanced_us`, `robinhood_crypto`, `alpaca` |
| Max loss per trade (% of the book) | `risk_profiles:` > `aggressive:` > `max_risk_per_trade_pct:` | `2.0` |
| Stop trading for the day after losing | `max_daily_loss_pct:` | `6.0` |
| Turn the options overlay off | `options_overlay:` | `false` |
| Turn the crypto or stock part of the 24/7 runner off | `runner:` > `crypto:` / `equities:` | `false` |

After saving, if the 24/7 service is running (Part 9), restart it: `systemctl --user restart traders-desk`. If the desk reports a "YAML" error, an indent is probably off: restore the backup with `cp config/desk.backup.yaml config/desk.yaml`.

## Part 9. Run it 24/7 on Linux

**9.1 Install the background service** (from the `Traders_Desk` folder):

```bash
bash deploy/install_linux.sh
```

It sets up the box from Part 5 if needed, runs the self-checks, and installs a service that starts automatically, restarts after errors or a reboot, and keeps running when you log out. It may ask for your password once.

**9.2 Check that it is alive**

```bash
source .venv/bin/activate
desk status
```

You should see `runner heartbeat ...s ago (OK)`, `accepting new entries`, and one line per book with its equity. `STALE` means the service stopped or the computer slept (Part 13).

**9.3 Everyday controls**

| What | Command |
|---|---|
| Status, money in each book, open trades | `desk status` |
| Stop new trades (open ones still close by their rules) | `desk halt --reason "news day"` |
| Allow new trades again | `desk resume` |
| Watch the live log (press `Ctrl` + `C` to stop watching) | `journalctl --user -u traders-desk -f` |
| Stop the service | `systemctl --user stop traders-desk` |
| Start it again | `systemctl --user start traders-desk` |
| Restart after changing settings | `systemctl --user restart traders-desk` |

**9.4 Keep the computer awake.** A sleeping computer stops the desk. In your system settings, under **Power**, set automatic suspend to **Off** or **Never**. (Advanced alternative: `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target`; undo with `unmask`.)

**9.5 Daily reports** appear in `reports/out/`: `crypto_YYYY-MM-DD/review.pdf` a few minutes after midnight UTC (about 7 pm Eastern), and `equities_YYYY-MM-DD/review.pdf` at 4:20 pm Eastern on weekdays. Open the `reports/out` folder in your file manager.

**9.6 Phone alerts (free, about 5 minutes)**

1. Install the **ntfy** app (Google Play or the App Store).
2. Make a private channel name. In the terminal: `python3 -c "import secrets; print('desk-' + secrets.token_hex(8))"`. Copy what it prints (for example `desk-3f9a1c0b7e2d4a61`). Anyone who knows this name can read your alerts, so keep it secret.
3. In the ntfy app, tap **+** (Subscribe to topic) and paste the name.
4. Open the desk's private settings file: `nano .env`. Add a line `NTFY_TOPIC=desk-3f9a1c0b7e2d4a61` (your name), then save (`Ctrl` + `O`, `Enter`, `Ctrl` + `X`).
5. Restart: `systemctl --user restart traders-desk`. Your phone should show **"Desk runner started"** within a minute.

You will get alerts for each paper entry and exit, each daily report, errors, and (in real-money mode) every trade waiting for your approval.

**9.7 Update to a newer version**

```bash
cd ~/Traders_Desk
systemctl --user stop traders-desk
git pull
source .venv/bin/activate
pip install -e ".[data,dev]"
systemctl --user start traders-desk
```

**9.8 Uninstall**

```bash
systemctl --user disable --now traders-desk
rm ~/.config/systemd/user/traders-desk.service
systemctl --user daemon-reload
```

Then delete the `Traders_Desk` folder. Copy the `journal` and `reports` folders somewhere first if you want to keep your trade history.

## Part 10. Track your own Robinhood trades

The desk scores your trades the same way it scores the agents', so you can compare.

**10.1 Before a trade, write your plan** (optional, but it is what gives your trades an R and a trade card):

```bash
desk plan
```

It asks for the symbol, entry, stop, target, the setup name, why you are taking the trade, and what would prove you wrong, then suggests a size that fits your risk settings.

**10.2 Download your Robinhood history.** In the Robinhood app: **Account** (person icon) > **Menu** (three bars) > **Reports and statements** > **Account activity report** > **Generate new report**, then choose the dates. Robinhood says most reports take about 2 hours and some up to 24; it notifies you when the file is ready to download. Crypto, futures and spending-account activity are not included in this report.

**10.3 Import it** (replace the file name with yours; importing the same trades twice is safe, duplicates are skipped):

```bash
desk import-robinhood ~/Downloads/your_report.csv
```

**10.4 See the results**

```bash
desk analyze
desk report review --since 2026-12-01
```

The report is written to `reports/out/review_all_<date>/review.pdf`. Robinhood's report has dates but not times, so the "P&L by hour" chart only covers trades with timestamps (paper trades and real-money trades recorded by the desk).

## Part 11. Test the crypto agent on real prices

```bash
desk fetch-crypto --days 30
desk backtest-crypto
```

The first command downloads 30 days of one-minute prices for BTC, ETH and SOL from Coinbase's public data (no account needed). The second replays them through the crypto agent and writes `reports/out/backtest-crypto/review.pdf`. Compare exchanges by adding `--venue alpaca` or `--venue robinhood_crypto`. A good result on one month proves little; a bad one is worth taking seriously.

## Part 12. Real money (optional, advanced)

> **Only after weeks of paper trading, and only with money you can afford to lose entirely.** In real-money mode the desk still never places an order by itself: it proposes trades, you approve each one by typing it out, and the order goes through Robinhood's own preview and your confirmation.

1. **Robinhood account.** You need a regular Robinhood individual investing account in good standing. The separate **Agentic** account that agents trade in is opened the first time you connect an agent; fund it only with the amount you are prepared to risk.
2. **Claude Code.** Install Claude Code by following Anthropic's instructions ([docs.claude.com](https://docs.claude.com)).
3. **Connect Robinhood to Claude Code.** In a terminal run `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading`, start Claude Code, type `/mcp`, choose **robinhood-trading** and sign in.
4. **Switch the desk to real-money mode.** In `config/desk.yaml` set `mode: live` and set `start_equity` to the amount in your Agentic account; restart the service.
5. **Approve.** When an agent finds a trade, your phone shows **"Approval needed"**. At the terminal run `desk approve`, read the ticket, and type the exact phrase shown (for example `BUY 2 MP`) to approve it. Anything else declines it.
6. **Place it.** Open Claude Code in the `Traders_Desk` folder and say "process the live queue". It follows the rules in `CLAUDE.md`: it shows you Robinhood's order preview and asks you to confirm each order before placing it.
7. **Protect it.** The desk does not manage real-money exits for you. Right after the entry fills, place the protective stop (in the Robinhood app, or by asking Claude Code, which again shows a preview and asks), and close day trades before the market closes.
8. **Record it.** Tell the desk what happened, for example `desk record-fill --ticket <ticket id> --price 12.34 --qty 2`, and for the exit add `--note stop`, `--note target` or `--note close`.
9. **To stop at any time:** `desk halt`, set `mode: paper`, and disconnect the Robinhood connector in Claude Code.

## Part 13. Troubleshooting

| Problem | Fix |
|---|---|
| `desk: command not found` | Step back into the folder and the box (end of Part 5). |
| `python3: command not found`, or Windows opens the Microsoft Store when you type `python` | Install Python (Part 3). On Windows, reinstall with "Add python.exe to PATH" ticked, then open a new PowerShell. |
| `The virtual environment was not created successfully` / `ensurepip is not available` (Linux) | `sudo apt install -y python3-venv`, then repeat Part 5. |
| `pip install` fails | Check the internet connection, run `pip install --upgrade pip`, and try again. |
| `pytest` shows failures | Copy the last 20 lines of the output and ask for help (open an issue on GitHub, or paste it to Claude). |
| `desk status` says `STALE` | Run `systemctl --user status traders-desk`. If it is stopped, `systemctl --user restart traders-desk`. Check the computer is not sleeping (9.4). |
| Log shows `crypto data ... error` | The internet or Coinbase was unreachable for a moment. The desk retries every minute; nothing to do unless it continues for hours. |
| The stock book never trades | Normal on weekends and holidays. The stock agent decides once a day at 9:35 am Eastern, and many days nothing passes its filters; the daily report's "How the agents decided" section says why. |
| The crypto book rarely trades | Also normal: on 1-hour bars with the fee gate, quiet weeks bring few or no trades. |
| An error mentioning YAML after editing settings | A space is off. Restore the backup: `cp config/desk.backup.yaml config/desk.yaml`. |
| No phone alerts | Check the topic name in `.env` matches the app exactly, then restart the service. |
| A PDF will not open from the terminal | Open the `reports/out` folder in your file manager and double-click it. |

## Part 14. Command cheat sheet

| Command | What it does |
|---|---|
| `desk demo` | Practice week of stock and option trading on made-up data |
| `desk backtest-crypto --synthetic` | Crypto agent on made-up data (shows fee drag) |
| `desk fetch-crypto --days 30` | Download real one-minute crypto prices |
| `desk backtest-crypto` | Crypto agent on the downloaded real prices |
| `desk price-option --S 40 --K 40 --days 7 --vol 0.6 --kind put` | Option calculator |
| `desk status` | Is it running, money in each book, open trades |
| `desk halt` / `desk resume` | Stop / allow new trades |
| `desk plan` | Write your own trade plan |
| `desk import-robinhood FILE.csv` | Import your Robinhood history |
| `desk analyze` | Scoreboard: you vs. each agent |
| `desk report review --since 2026-12-01` | Review PDF for a period |
| `desk report trade --id T0001` | One trade as its own PDF |
| `desk approve` | Approve or decline trades waiting for you (real-money mode) |
| `desk record-fill --ticket ID --price P --qty Q` | Record a real-money fill |
| `desk -h` | List every command |

**Where your data lives:** `journal/` (every trade, plan and decision), `reports/out/` (PDF reports) and `data/private/` (downloaded prices). These folders stay on your computer: they are never uploaded to GitHub. Back them up like any important files.

**More detail:** [README.md](README.md) (overview), [docs/deploy-linux.md](docs/deploy-linux.md) (24/7 details), and the research briefs in `docs/research/` (with PDF copies in `docs/pdf/`).
