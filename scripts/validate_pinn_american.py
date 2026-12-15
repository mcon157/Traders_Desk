# Train the DeepXDE American-put PINN and compare it with the binomial tree, as in the DeepXDE demo.
# Usage:  DDE_BACKEND=pytorch python scripts/validate_pinn_american.py            (full demo settings)
#         DDE_BACKEND=tensorflow python scripts/validate_pinn_american.py --quick  (short CPU check)
# Output: data/figures/pinn_vs_binomial.csv, data/figures/pinn_boundary.csv, and the relative L2 error.
# Then:   python scripts/plot_pinn_vs_binomial.py

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desk.pricing.american import crr_american
from desk.pricing.pinn_american import PINNConfig, build_and_train, pinn_boundary, pinn_price

QUICK = "--quick" in sys.argv

cfg = PINNConfig()
if QUICK:
    cfg = PINNConfig(layers=(2, 64, 64, 64, 1), n_domain=2000, n_boundary=400, n_initial=400,
                     n_anchor=400, adam_iters=3000, lbfgs=False)

model = build_and_train(cfg, verbose=True)

S = np.linspace(0.1, 2.0, 100)
ref = np.array([crr_american(s, cfg.K, cfg.T, cfg.r, cfg.sigma, steps=2000).price for s in S])
pinn = pinn_price(model, S, cfg.T)
rel_l2 = np.linalg.norm(pinn - ref) / np.linalg.norm(ref)
print(f"relative L2 error vs binomial (N=2000) at tau=T: {rel_l2:.4%}")

out = ROOT / "data" / "figures"
out.mkdir(parents=True, exist_ok=True)
pd.DataFrame({"S": S, "binomial": ref, "pinn": pinn, "payoff": np.maximum(cfg.K - S, 0)}).to_csv(
    out / "pinn_vs_binomial.csv", index=False)

taus = np.linspace(0.02, cfg.T, 25)
tree = crr_american(1.0, cfg.K, cfg.T, cfg.r, cfg.sigma, steps=2000, boundary=True)
tree_tau = cfg.T - tree.boundary_t                      # tree reports calendar time; convert to tau
tree_b = np.interp(taus, tree_tau[::-1], tree.boundary_s[::-1])
pd.DataFrame({"tau": taus, "pinn_boundary": pinn_boundary(model, cfg, taus), "binomial_boundary": tree_b}).to_csv(
    out / "pinn_boundary.csv", index=False)
print(f"wrote {out / 'pinn_vs_binomial.csv'} and {out / 'pinn_boundary.csv'}")
