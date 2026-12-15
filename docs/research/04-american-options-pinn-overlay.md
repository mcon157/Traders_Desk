# American Options, PINNs, and the Options Overlay
_Research brief 04 · what the DeepXDE American-put demo teaches, and the strategy built from it_

> **Summary.** The DeepXDE demo solves the American put as a free-boundary problem with a physics-informed neural network. The desk uses the same mathematics in two ways: a fast binomial pricer for live decisions, and a DeepXDE PINN port for research and validation. The refined strategy built on top, the **options overlay**, takes the ORB agent's signals and buys calls or puts only when the American model says the option is cheap relative to how much the stock is actually moving. Puts also give the desk its short side, which Robinhood does not offer agents through stock short sales.

## What the demo does

The demo writes the American put in time to maturity τ = T − t with the Black-Scholes operator L(V) = −V_τ + ½σ²S²V_SS + rSV_S − rV, and poses early exercise as a linear complementarity problem: L(V) ≤ 0, V ≥ (K − S)⁺, and their product is zero ([DeepXDE demo](https://deepxde.readthedocs.io/en/latest/demos/pinn_forward/american.put.html)). The complementarity condition is enforced with the Fischer-Burmeister function φ(a, b) = √(a² + b²) − (a + b), with a = V − payoff and b = −L(V), plus soft penalties relu(L(V)) and relu(payoff − V). The test case is K = 1, r = 0.05, σ = 0.2, T = 1 on S ∈ [0, 4] ([DeepXDE demo](https://deepxde.readthedocs.io/en/latest/demos/pinn_forward/american.put.html)).

The network is four hidden layers of 128 tanh units, trained with Adam (12,000 iterations) and then L-BFGS with periodic resampling of collocation points. Extra anchor points between 0.5K and 1.5K resolve the payoff kink at the strike ([DeepXDE demo](https://deepxde.readthedocs.io/en/latest/demos/pinn_forward/american.put.html)). Accuracy is checked against a 2,000-step binomial tree as a relative L2 error ([DeepXDE demo](https://deepxde.readthedocs.io/en/latest/demos/pinn_forward/american.put.html)).

## What the desk takes from it

| Piece | Where | Used for |
|---|---|---|
| CRR binomial American pricer, Greeks from tree nodes, American implied vol, exercise boundary S* | `desk/pricing/american.py` | every live decision: fast, deterministic, no training |
| DeepXDE PINN port of the demo, with strike scaling and boundary extraction | `desk/pricing/pinn_american.py` | research and validation; the base for σ-as-input and calibration work |
| Validation script and figure | `scripts/validate_pinn_american.py`, `scripts/plot_pinn_vs_binomial.py` | reproduces the demo's comparison on your machine |
| Realized-vol forecast (Garman-Klass intraday + 20-day daily) | `desk/pricing/vol.py` | the "how much is it actually moving" side of the vol edge |

**Honest assessment of the PINN.** For one contract at one volatility, the binomial tree is faster and more accurate, so it is the production pricer. A PINN earns its place when one training run must answer many questions: the whole V(S, τ) surface at once, smooth Greeks by automatic differentiation, the free boundary as a level set, and (because the put price is homogeneous in S and K) any strike from one net trained at K = 1. The natural next steps are adding σ as a network input, which allows instant implied-vol inversion across a whole chain, and inverse problems such as calibrating a volatility function to market prices.

**Test runs here.** A reduced CPU run (64-unit network, 3,000 Adam steps, no L-BFGS) reached a 6.4% relative L2 error against the N = 2,000 tree; the full demo settings are what `scripts/validate_pinn_american.py` runs by default, and they belong on a GPU or a patient CPU.

## The options overlay strategy

The ORB agent says *what* to trade and *where it is wrong*. The overlay decides *how*: stock, call, or put.

1. **Direction to right.** Bullish ORB signal: call. Bearish ORB signal: put. Without the overlay, bearish signals are dropped because shorting is off.
2. **Liquidity first.** 1 to 10 days to expiry, |delta| between 0.35 and 0.65, bid-ask spread under 10% of mid, minimum open interest and volume.
3. **Price it as American.** Solve the market's implied vol from the quote mid on the binomial tree (early exercise included), then reprice the same contract at the stock's forecast realized vol.
4. **Vol edge.** Buy only if the model value at forecast vol is at least the ask. In words: the option is priced for less movement than the stock has been delivering.
5. **Translate the stock plan into option terms.** Reprice the contract with the stock at its stop (a few minutes later) and at its target (after the expected hold), at the entry IV, minus the exit half-spread. That yields the option's stop, target and payoff ratio; require at least 1.5.
6. **Respect the exercise boundary.** For puts, compute S* today. A put with the stock at or below S* is worth only K − S: no time value, short-stock exposure with worse fills. The overlay skips those strikes.
7. **Size by premium at risk.** The option risk cap (default 10% of the equities book) limits what one contract may lose at its stop. If a single contract is already too much, the trade is skipped and the report says why.

Every option ticket records IV, forecast vol, vol edge, Greeks, days to expiry, spread, the exercise boundary, the underlying stop and target, and the contracts it rejected, so the review PDF shows the whole argument.

## The small-account reality

With $250 in the equities book and a 10% option risk cap, one contract can risk $25 at its stop. That rules out most liquid options on $40+ stocks, whose premiums are several dollars (several hundred per contract). In the synthetic demo only options on the cheapest name qualified. Two honest ways to live with that:

- keep the cap and let the overlay trade only when a cheap, liquid contract exists (the default), or
- raise `max_option_risk_pct` knowingly. One contract is then a large bet; the review's R-multiples will show whether it is paying.

## Caveats

- The model holds IV constant over the trade (sticky strike). After news spikes IV often falls, which hurts long options even when the stock moves the right way.
- yfinance option quotes are delayed. They are fine for paper trading and for testing the logic, not for live pricing. In the live path, quotes come from the Robinhood Trading MCP (`get_option_quotes`, `review_option_order`).
- American calls on non-dividend stocks are priced like European calls; the American machinery matters for puts and for dividend payers.

## Try it

```bash
desk price-option --S 40 --K 40 --days 7 --vol 0.6 --kind put     # price, Greeks, S*
desk price-option --S 40 --K 40 --days 7 --price 1.25 --kind put  # implied vol from a quote
desk demo                                                          # synthetic week with the overlay
DDE_BACKEND=pytorch python scripts/validate_pinn_american.py       # the demo's PINN vs. the tree
python scripts/plot_pinn_vs_binomial.py
```
