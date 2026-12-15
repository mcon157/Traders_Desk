"""American put by physics-informed neural network (DeepXDE).

Port of the DeepXDE "American Put Option" demo
(https://deepxde.readthedocs.io/en/latest/demos/pinn_forward/american.put.html), written for this
desk. Optional dependency: pip install -e ".[pinn]" and choose a backend, for example
DDE_BACKEND=pytorch (GPU) or DDE_BACKEND=tensorflow (CPU works).

Formulation (time to maturity tau = T - t):
    L(V) = -V_tau + 0.5 sigma^2 S^2 V_SS + r S V_S - r V
    linear complementarity:  L(V) <= 0,  V >= (K - S)+,  (V - (K - S)+) * L(V) = 0
The complementarity is enforced with the Fischer-Burmeister function
    phi(a, b) = sqrt(a^2 + b^2) - (a + b),  a = V - payoff,  b = -L(V)
plus soft penalties relu(L(V)) and relu(payoff - V). Conditions: V(S, 0) = (K - S)+,
V(0, tau) = K, V(S_max, tau) = 0. Anchor points near the strike resolve the payoff kink.

Why bother when the binomial tree is exact enough? One training run gives the whole surface
V(S, tau) at once, smooth Greeks by automatic differentiation, and the free boundary S*(tau) as a
level set; and the price is homogeneous in (S, K), so a net trained at K = 1 prices any strike as
K * v(S / K, tau). The same machinery extends to inputs such as sigma (fast implied-vol inversion
across a chain) or to inverse problems (calibrating volatility from market prices). For one
contract at one volatility, desk.pricing.american is faster and is the production pricer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np


@dataclass
class PINNConfig:
    K: float = 1.0
    r: float = 0.05
    sigma: float = 0.2
    T: float = 1.0
    S_max: float = 4.0
    layers: tuple = (2, 128, 128, 128, 128, 1)
    n_domain: int = 6000
    n_boundary: int = 1500
    n_initial: int = 1500
    n_anchor: int = 1000
    adam_iters: int = 12000
    lr: float = 1e-3
    lbfgs: bool = True
    resample_period: int = 1000
    loss_weights: tuple = (1, 10, 5, 100, 100, 100)   # relu(LV), payoff floor, Fischer-Burmeister, IC, S=0, S=Smax
    seed: int = 0


def build_and_train(cfg: PINNConfig = PINNConfig(), verbose: bool = False):
    """Train the PINN. Returns the trained deepxde Model."""
    os.environ.setdefault("DDE_BACKEND", "pytorch")
    import deepxde as dde
    from deepxde import backend as bkd

    dde.config.set_random_seed(cfg.seed)
    K, r, sig = cfg.K, cfg.r, cfg.sigma

    geom = dde.geometry.Interval(0.0, cfg.S_max)
    time = dde.geometry.TimeDomain(0.0, cfg.T)
    geomtime = dde.geometry.GeometryXTime(geom, time)

    def pde(x, V):
        S = x[:, 0:1]
        V_S = dde.grad.jacobian(V, x, i=0, j=0)
        V_tau = dde.grad.jacobian(V, x, i=0, j=1)
        V_SS = dde.grad.hessian(V, x, i=0, j=0)
        LV = -V_tau + 0.5 * sig**2 * S**2 * V_SS + r * S * V_S - r * V
        payoff = bkd.relu(K - S)
        a = V - payoff
        b = -LV
        fb = bkd.pow(a**2 + b**2 + 1e-8, 0.5) - (a + b)
        return [bkd.relu(LV), bkd.relu(payoff - V), fb]

    ic = dde.icbc.IC(geomtime, lambda x: np.maximum(K - x[:, 0:1], 0.0), lambda _, on_initial: on_initial)
    bc_low = dde.icbc.DirichletBC(geomtime, lambda x: np.full((len(x), 1), K),
                                  lambda x, on_b: on_b and np.isclose(x[0], 0.0))
    bc_high = dde.icbc.DirichletBC(geomtime, lambda x: np.zeros((len(x), 1)),
                                   lambda x, on_b: on_b and np.isclose(x[0], cfg.S_max))

    rng = np.random.default_rng(cfg.seed)
    anchors = np.column_stack([rng.uniform(0.5 * K, 1.5 * K, cfg.n_anchor), rng.uniform(0.0, cfg.T, cfg.n_anchor)])
    data = dde.data.TimePDE(geomtime, pde, [ic, bc_low, bc_high], num_domain=cfg.n_domain,
                            num_boundary=cfg.n_boundary, num_initial=cfg.n_initial, anchors=anchors)
    net = dde.nn.FNN(list(cfg.layers), "tanh", "Glorot normal")
    model = dde.Model(data, net)
    model.compile("adam", lr=cfg.lr, loss_weights=list(cfg.loss_weights))
    model.train(iterations=cfg.adam_iters, display_every=max(cfg.adam_iters // 10, 1) if verbose else 10**9)
    if cfg.lbfgs:
        model.compile("L-BFGS", loss_weights=list(cfg.loss_weights))
        model.train(callbacks=[dde.callbacks.PDEPointResampler(period=cfg.resample_period)],
                    display_every=10**9)
    return model


def pinn_price(model, S, tau) -> np.ndarray:
    S = np.atleast_1d(np.asarray(S, dtype=float))
    tau = np.broadcast_to(np.asarray(tau, dtype=float), S.shape)
    return model.predict(np.column_stack([S, tau]).astype(np.float32)).ravel()


def pinn_price_any_strike(model, cfg: PINNConfig, S, K, tau) -> np.ndarray:
    """Homogeneity: V(S; K) = (K / K0) * V(S * K0 / K; K0), same r, sigma, tau."""
    scale = K / cfg.K
    return scale * pinn_price(model, np.asarray(S) / scale, tau)


def pinn_boundary(model, cfg: PINNConfig, taus, n_s: int = 2000, tol: float = 1e-3) -> np.ndarray:
    """Free boundary S*(tau): largest S where V is within tol of the payoff (K - S)."""
    S = np.linspace(1e-3, cfg.K, n_s)
    out = []
    for tau in np.atleast_1d(taus):
        gap = pinn_price(model, S, tau) - (cfg.K - S)
        inside = S[gap < tol * cfg.K]
        out.append(inside.max() if len(inside) else np.nan)
    return np.array(out)
