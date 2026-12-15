"""Load config/desk.yaml and resolve paths relative to the repo root."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path=None):
    path = Path(path) if path else ROOT / "config" / "desk.yaml"
    with open(path) as f:
        cfg = yaml.safe_load(f)
    cfg["_root"] = str(ROOT)
    if cfg.get("mode") not in ("paper", "live"):
        raise ValueError(f"mode must be 'paper' or 'live', got {cfg.get('mode')!r}")
    return cfg


def resolve(cfg, key):
    """Path for a config entry such as 'journal_dir', relative to the repo root."""
    p = Path(cfg[key])
    return p if p.is_absolute() else Path(cfg["_root"]) / p


def active_limits(cfg, book: str | None = None):
    """Risk limits for a book (its risk_profile), or the default profile."""
    from .risk import RiskLimits

    profile = cfg["books"][book]["risk_profile"] if book else cfg.get("risk_profile", "aggressive")
    return RiskLimits(name=profile, **cfg["risk_profiles"][profile])


def venue(cfg, book: str = "crypto") -> dict:
    return cfg["venues"][cfg["books"][book]["venue"]]
