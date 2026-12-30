"""Numeric drift diagnostics. Thresholds are operational heuristics, not p-values."""

import numpy as np

LEVELS = ("ok", "warning", "critical")
# Absolute magnitudes. Mean and std shifts use reference standard deviations.
LIMITS = {
    "psi": (0.10, 0.25),
    "mean_shift": (0.5, 1),
    "std_shift": (0.25, 0.5),
    "missing_delta": (0.05, 0.20),
    "out_of_range": (0.05, 0.20),
}


def psi(reference, current) -> float:
    """Reference deciles, collapsing ties. Include extremes for constant features."""
    cuts = np.unique(np.quantile(reference, np.arange(1, 10) / 10))
    if np.ptp(reference) == 0:
        cuts = [reference[0], np.nextafter(reference[0], np.inf)]
    bins = [-np.inf, *cuts, np.inf]

    def frequencies(values):
        counts = np.histogram(values, bins)[0]
        return (counts / len(values) + 1e-6) / (1 + len(counts) * 1e-6)

    p, q = frequencies(reference), frequencies(current)
    return float(np.sum((q - p) * np.log(q / p)))


def check_drift(reference, current):
    if not reference or reference.keys() != current.keys():
        raise ValueError("Matching features required")
    details = {}
    worst = 0
    for name, values in reference.items():
        ref, obs = (np.asarray(v, dtype=float) for v in (values, current[name]))
        a, b = ref[np.isfinite(ref)], obs[np.isfinite(obs)]
        if not obs.size:
            raise ValueError("Current sample must be non-empty")
        if not a.size:
            raise ValueError("Reference needs a non-null sample")
        metrics = dict.fromkeys(LIMITS)
        metrics["missing_delta"] = (a.size * obs.size - b.size * ref.size) / (ref.size * obs.size)
        if b.size:
            scale = max(float(a.std()), 1e-12)
            metrics.update(
                psi=psi(a, b),
                mean_shift=float((b.mean() - a.mean()) / scale),
                std_shift=float((b.std() - a.std()) / scale),
                out_of_range=float(np.mean((b < a.min()) | (b > a.max()))),
            )
        severity = {
            k: sum(abs(v) >= t for t in LIMITS[k]) for k, v in metrics.items() if v is not None
        }
        rank = max(severity.values()) if b.size else 2
        worst = max(worst, rank)
        details[name] = dict(
            **metrics,
            level=LEVELS[rank],
            alerts=[k for k, v in severity.items() if v] if b.size else ["all_missing"],
        )
    return {"level": LEVELS[worst], "features": details}
