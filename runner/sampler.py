"""SYNTHETIC nondeterminism for the reference workflow.

Until an LLM run exists, reruns of the same case differ only through this seeded sampler:
it picks a phrasing variant for each sentence, may omit optional sentences, and may drop a
required caveat at a per-style rate (0 for both styles: v2's only planted fault is its
roster job). Rates are ASSUMPTION parameters in workflows/exec_prep/sampler.yaml. Results computed
on these reruns are SYNTHETIC and say nothing about how a real model varies.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import yaml

from runner.paths import WORKFLOW, stable_hash


@dataclass(frozen=True)
class SamplerConfig:
    seed: int
    k: int
    p_omit_optional: float
    p_drop_disclosure: dict[str, float]


@lru_cache(maxsize=2)
def load_sampler_config(path: str = str(WORKFLOW / "sampler.yaml")) -> SamplerConfig:
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return SamplerConfig(
        seed=int(raw["seed"]),
        k=int(raw["k"]),
        p_omit_optional=float(raw["p_omit_optional"]),
        p_drop_disclosure={str(k): float(v) for k, v in raw["p_drop_disclosure"].items()},
    )


class Sampler:
    """One sampler per (case, version, run). Same inputs, same draws."""

    def __init__(self, cfg: SamplerConfig, style: str, *key: object) -> None:
        self.cfg = cfg
        self.style = style
        self.rng = np.random.default_rng(int(stable_hash(cfg.seed, style, *key)[:16], 16))

    def variant(self, n: int) -> int:
        return int(self.rng.integers(n))

    def omit_optional(self) -> bool:
        return bool(self.rng.random() < self.cfg.p_omit_optional)

    def drop_disclosure(self) -> bool:
        p = self.cfg.p_drop_disclosure.get(self.style, 0.0)
        return bool(self.rng.random() < p)
