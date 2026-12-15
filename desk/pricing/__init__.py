"""Option pricing for the desk.

- black_scholes: European prices, Greeks, implied vol (closed form)
- american:      CRR binomial American prices, Greeks, implied vol, early-exercise boundary
                 (the production pricer: fast, accurate, no training)
- vol:           realized-volatility estimators and a forecast from bars
- pinn_american: physics-informed neural network for the American put (DeepXDE), following the
                 DeepXDE demo; trained once, it gives the whole V(S, tau) surface and the free boundary
"""
