"""How sure the orientation guess is, in percent."""

from __future__ import annotations

from typing import Any

FULL_DAYS = (
    8  # this many clear days (partly clear count half) give full marks for the days
)
MAX_SPREAD = 90  # degrees of azimuth that fit almost as well = no information


def precision(result: dict[str, Any] | None) -> int | None:
    """0 to 100: enough clear days, a narrow azimuth and a shape that fits the production."""
    if not result or not result.get("planes"):
        return None
    n = len(result.get("clear_days") or []) + 0.5 * len(
        result.get("partly_clear_days") or []
    )
    if not n and result.get("days"):
        n = len(result["days"])
    days = min(1.0, n / FULL_DAYS)
    spreads = [float(p.get("azimuth_pm") or 0) for p in result["planes"]]
    narrow = max(0.0, 1.0 - max(spreads, default=0.0) / MAX_SPREAD)
    e_best, e_flat = result.get("err_best"), result.get("err_flat")
    fit = max(0.0, 1.0 - e_best / e_flat) if e_best is not None and e_flat else 1.0
    return round(100 * days * narrow * fit)
