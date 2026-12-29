"""Simulated business assumptions for causal arrivals and offline comparisons."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np

business_assumptions = {"parameter_source": "simulated_assumption", "time_unit": "hour"}
DEFAULT_SEED = 2028


@dataclass(frozen=True)
class Profile:
    peak_hours: tuple[int, ...]
    peak_factor: float
    base_rate: float = 3.0
    dispersion: float = 2.0
    parameter_source: str = "simulated_assumption"

    def intensity(self, hour: int) -> float:
        return self.base_rate * (self.peak_factor if hour in self.peak_hours else 1)


PROFILES = {
    "weekday": Profile(tuple(range(8, 18)), 1.5),
    "pre_holiday": Profile(tuple(range(9, 17)), 2.5),
    "month_end": Profile(tuple(range(13, 20)), 3),
    "near_cutoff": Profile((15, 16), 5),
    "key_account_batch": Profile((10,), 10, dispersion=0.5),
}


def _key(seed, stream, identity):
    return int.from_bytes(
        hashlib.blake2b(f"{seed}:{stream}:{identity}".encode(), digest_size=16).digest(), "big"
    )


@dataclass(frozen=True)
class DeterministicStreaming:
    """Prefix quotas for replay. Independent ID-keyed streams for synthetic marks and profiles."""

    seed: int = DEFAULT_SEED

    def generate(
        self,
        orders: Iterable[dict[str, Any]],
        demand_multiplier: float = 1.0,
        *,
        profile: Profile | None = None,
    ) -> list[dict[str, Any]]:
        if not math.isfinite(demand_multiplier) or demand_multiplier <= 0:
            raise ValueError("demand_multiplier must be finite and positive")
        out = []
        emitted = 0
        for i, order in enumerate(orders, start=1):
            if profile is None:
                target = max(1, round(i * demand_multiplier))
                count = target - emitted
                emitted = target
            else:
                # Independent stochastic rounding for the simulated hourly multiplier.
                ratio = (
                    demand_multiplier * profile.intensity(order["order_hour"]) / profile.base_rate
                )
                draw = _key(self.seed, "volume", order["order_id"]) / 2**128
                count = math.floor(ratio) + (draw < ratio % 1)
            if count:
                out.append(dict(order))
            for copy_idx in range(1, count):
                clone = dict(order)
                clone["order_id"] = f"{order['order_id']}-SURGE{copy_idx}-{i - 1:03d}"
                # Independent reproducible substream for each simulated copy.
                clone["arrival_seed"] = _key(self.seed, f"copy-{copy_idx}", order["order_id"])
                out.append(clone)
        return out


def deterministic_streaming(orders, demand_multiplier, *, seed=DEFAULT_SEED):
    return DeterministicStreaming(seed).generate(orders, demand_multiplier)


@dataclass(frozen=True)
class NonHomogeneousPoissonProcess:
    """Exact hourly increments of a piecewise-constant NHPP."""

    seed: int = DEFAULT_SEED

    def generate(self, profile: Profile, hours: int = 24) -> list[int]:
        rng = np.random.default_rng(_key(self.seed, "nhpp", "counts"))
        return [int(rng.poisson(profile.intensity(h % 24))) for h in range(hours)]


@dataclass(frozen=True)
class NegativeBinomial:
    """Hourly counts with variance mu + mu**2 / dispersion."""

    seed: int = DEFAULT_SEED

    def generate(self, profile: Profile, hours: int = 24) -> list[int]:
        rng = np.random.default_rng(_key(self.seed, "nb", "counts"))
        r = profile.dispersion
        return [
            int(rng.negative_binomial(r, r / (r + profile.intensity(h % 24)))) for h in range(hours)
        ]


def legacy_benchmark(
    orders: list[dict[str, Any]],
    demand_multiplier: float,
) -> list[dict[str, Any]]:
    """Noncausal historical benchmark only. Reads the full day."""
    if abs(demand_multiplier - 1.0) <= 1e-9:
        return [dict(o) for o in orders]
    if demand_multiplier <= 0.0:
        raise ValueError(f"demand_multiplier must be > 0, got {demand_multiplier}")

    sorted_base = sorted(orders, key=lambda o: (o["order_hour"], o["order_id"]))
    n = len(sorted_base)
    if n == 0:
        return []

    target_n = max(1, round(n * demand_multiplier))
    if target_n <= n:
        # Deterministic strided subsample
        indices = [min(n - 1, int(i * n / target_n)) for i in range(target_n)]
        out = [dict(sorted_base[idx]) for idx in indices]
        out.sort(key=lambda o: (o["order_hour"], o["order_id"]))
        return out

    out = [dict(o) for o in sorted_base]
    extra_needed = target_n - n
    copy_idx = 1
    while extra_needed > 0:
        take = min(n, extra_needed)
        # Evenly strided deterministic indices across intraday arrivals
        if take == n:
            chosen_indices = list(range(n))
        else:
            chosen_indices = [int(i * n / take) for i in range(take)]
        for k, idx in enumerate(chosen_indices):
            clone = dict(sorted_base[idx])
            clone["order_id"] = f"{clone['order_id']}-SURGE{copy_idx}-{k:03d}"
            out.append(clone)
        extra_needed -= take
        copy_idx += 1

    out.sort(key=lambda o: (o["order_hour"], o["order_id"]))
    return out
