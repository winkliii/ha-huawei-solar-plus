"""Guess the panels' orientation from the production measured on clear days.

The weather of the past days (Open-Meteo) is run through the same solar model as
the forecast for many orientations; the one whose daily *shape* matches the
measured production best is suggested. Only the shape counts (each day is
normalised), so the size of the system and the calibration do not matter.
Clear days are told apart by comparing the measured irradiance with a clear-sky
estimate and by a smooth production curve; hours at the inverter limit are left
out because they are clipped.

Two corrections learned from the history itself:
- partly cloudy days still count, through their clear hours (the hour and its
  neighbours close to clear sky, some before and some after solar noon), at
  half the weight of a fully clear day;
- hours that are always weaker than the model on clear days (a tree, a
  chimney, the neighbour's house) are recognised as shade and left out, then
  the fit is run again — otherwise a morning shade pulls the result west.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from .engine import HOUR, _weather, parse_time
from .solar import Plane, SystemParams, Weather, solar_position, system_power

AZIMUTHS = list(range(0, 360, 10))
TILTS = list(range(0, 65, 5))
MIN_CLEAR_DAYS = 3
MIN_IMPROVEMENT = 0.15  # the shape must fit at least 15 % better than now
MIN_AZ_CHANGE = 15
MIN_TILT_CHANGE = 10
HOUR_CLEAR = 0.8  # one hour counts as clear above this share of clear-sky irradiance
MIN_PART_HOURS = 4
PART_WEIGHT = 0.5
SHADE_RATIO = 0.75  # an hour this much below the model on most clear days = shade
SHADE_NEXT_RATIO = (
    0.85  # next to a shaded hour (shade lasts hours, the fit is still pulled)
)
MIN_SHADE_DAYS = 3


def clear_sky_ghi(zenith_deg: float) -> float:
    """Haurwitz clear-sky global irradiance (W/m²)."""
    c = math.cos(math.radians(zenith_deg))
    return 1098.0 * c * math.exp(-0.057 / c) if c > 0.05 else 0.0


def weather_hours(
    data: dict[str, Any], lat: float, lon: float
) -> dict[str, tuple[Weather, datetime, float]]:
    """Hour start (ISO, UTC) → (weather, middle of the hour, clear-sky GHI)."""
    block = data.get("hourly") or {}
    out: dict[str, tuple[Weather, datetime, float]] = {}
    for i, stamp in enumerate(block.get("time") or []):
        start = parse_time(stamp) - HOUR
        mid = start + HOUR / 2
        w = _weather(block, i)
        if w is None:
            continue
        zenith, _ = solar_position(mid, lat, lon)
        out[start.isoformat()] = (w, mid, clear_sky_ghi(zenith))
    return out


def _peaks(values: list[float]) -> int:
    top = max(values) if values else 0
    if top <= 0:
        return 0
    v = [x / top for x in values]
    return sum(
        1
        for i in range(1, len(v) - 1)
        if v[i] > v[i - 1] + 0.08 and v[i] > v[i + 1] + 0.08
    )


def clear_days(
    weather: dict[str, tuple[Weather, datetime, float]],
    actual: dict[str, dict[str, float]],
    limit_kw: float | None,
) -> dict[str, list[str]]:
    """Day → the hours (ISO) to use, only for clear days with real production."""
    out: dict[str, list[str]] = {}
    totals = {d: sum(h.values()) for d, h in actual.items()}
    best = max(totals.values(), default=0.0)
    for day, hours in actual.items():
        keys = sorted(k for k in hours if k in weather and weather[k][2] > 50)
        if len(keys) < 5 or totals[day] < 0.4 * best:
            continue
        ghi = sum(weather[k][0].ghi for k in keys)
        cs = sum(weather[k][2] for k in keys)
        if cs <= 0 or ghi / cs < 0.75:
            continue
        if _peaks([hours[k] for k in keys]) > 2:
            continue  # clouds passing: the curve is not smooth
        if limit_kw:
            keys = [k for k in keys if hours[k] < 0.95 * limit_kw]
        if len(keys) >= 5:
            out[day] = keys
    return out


def partly_clear_days(
    weather: dict[str, tuple[Weather, datetime, float]],
    actual: dict[str, dict[str, float]],
    limit_kw: float | None,
    skip: set[str],
) -> dict[str, list[str]]:
    """Day → its clear hours, for the days that are not clear as a whole."""
    out: dict[str, list[str]] = {}
    for day, hours in actual.items():
        if day in skip:
            continue
        keys = sorted(k for k in hours if k in weather and weather[k][2] > 50)
        if len(keys) < MIN_PART_HOURS:
            continue
        clear = [weather[k][0].ghi / weather[k][2] >= HOUR_CLEAR for k in keys]
        good = [
            k
            for i, k in enumerate(keys)
            if clear[i]
            and (i == 0 or clear[i - 1])
            and (i == len(keys) - 1 or clear[i + 1])
            and hours[k] > 0
            and not (limit_kw and hours[k] >= 0.95 * limit_kw)
        ]
        if len(good) < MIN_PART_HOURS:
            continue
        noon = max(keys, key=lambda k: weather[k][2])
        if not any(k < noon for k in good) or not any(k > noon for k in good):
            continue  # one side of the day only says nothing about the azimuth
        out[day] = good
    return out


def _shape_error(
    days: dict[str, list[str]],
    actual: dict[str, dict[str, float]],
    model: dict[str, float],
    weights: dict[str, float] | None = None,
) -> float:
    err = 0.0
    for day, keys in days.items():
        w = (weights or {}).get(day, 1.0)
        m = [actual[day][k] for k in keys]
        p = [model.get(k, 0.0) for k in keys]
        sm, sp = sum(m), sum(p)
        if sm <= 0 or sp <= 0:
            err += w
            continue
        err += w * sum((a / sm - b / sp) ** 2 for a, b in zip(m, p, strict=True))
    return err


def shaded_hours(
    days: dict[str, list[str]],
    actual: dict[str, dict[str, float]],
    model: dict[str, float],
    near: set[str] | None = None,
) -> set[str]:
    """Hours of the day (UTC 'HH') measured well below the model on most clear days."""
    ratios: dict[str, list[float]] = {}
    for day, keys in days.items():
        m = [actual[day][k] for k in keys]
        p = [model.get(k, 0.0) for k in keys]
        sm, sp = sum(m), sum(p)
        if sm <= 0 or sp <= 0:
            continue
        for k, a, b in zip(keys, m, p, strict=True):
            if b / sp > 0.02:
                ratios.setdefault(k[11:13], []).append((a / sm) / (b / sp))
    out = set()
    for hh, r in ratios.items():
        if len(r) < MIN_SHADE_DAYS:
            continue
        lim = SHADE_NEXT_RATIO if hh in (near or set()) else SHADE_RATIO
        low = sum(1 for x in r if x < lim)
        if low >= 0.6 * len(r):
            out.add(hh)
    return out


def _circ(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def fit(
    planes: list[dict[str, Any]],
    params: SystemParams,
    lat: float,
    lon: float,
    weather: dict[str, tuple[Weather, datetime, float]],
    actual: dict[str, dict[str, float]],
    limit_kw: float | None,
    cache: dict[tuple[int, int], dict[str, float]] | None = None,
) -> dict[str, Any]:
    """The orientation that fits the clear days best (runs in an executor).

    ``cache`` (model output per orientation, per hour) may be shared by several fits on the
    same weather, e.g. one per optimizer.
    """
    full = clear_days(weather, actual, limit_kw)
    part = partly_clear_days(weather, actual, limit_kw, set(full))
    days = {**full, **part}
    weights = {d: (1.0 if d in full else PART_WEIGHT) for d in days}
    result: dict[str, Any] = {
        "days": sorted(days),
        "clear_days": sorted(full),
        "partly_clear_days": sorted(part),
        "shaded_hours": [],
        "planes": [],
        "worth": False,
    }
    if len(full) + PART_WEIGHT * len(part) < MIN_CLEAR_DAYS or not planes:
        result["reason"] = "few_clear_days"
        return result
    hours = sorted({k for keys in days.values() for k in keys})
    if cache is None:
        cache = {}

    def series(az: int, tilt: int) -> dict[str, float]:
        key = (az % 360, tilt)
        got = cache.setdefault(key, {})
        missing = [h for h in hours if h not in got]
        if missing:
            one = [Plane(azimuth=key[0], tilt=key[1], kwp=1.0)]
            for h in missing:
                got[h] = system_power(
                    one, params, weather[h][0], weather[h][1], lat, lon
                )
        return got

    def model(choice: list[tuple[int, int]]) -> dict[str, float]:
        out = dict.fromkeys(hours, 0.0)
        for (az, tilt), p in zip(choice, planes, strict=True):
            s = series(az, tilt)
            for h in hours:
                out[h] += float(p["kwp"]) * s[h]
        return out

    def snap(az: float, tilt: float) -> tuple[int, int]:
        return (
            round(az / 10.0) * 10 % 360,
            min(TILTS, key=lambda t: abs(t - tilt)),
        )

    def err(d: dict[str, list[str]], choice: list[tuple[int, int]]) -> float:
        return _shape_error(d, actual, model(choice), weights)

    def search(
        d: dict[str, list[str]], start: list[tuple[int, int]]
    ) -> list[tuple[int, int]]:
        best, e_best = list(start), err(d, start)
        for _ in range(3):  # coordinate descent: one plane at a time
            changed = False
            for i in range(len(planes)):
                for az in AZIMUTHS:
                    for tilt in TILTS:
                        cand = list(best)
                        cand[i] = (az, tilt)
                        e = err(d, cand)
                        if e < e_best - 1e-9:
                            best, e_best, changed = cand, e, True
            if not changed:
                break
        return best

    now = [snap(float(p["azimuth"]), float(p["tilt"])) for p in planes]
    best = search(days, now)
    shade: set[str] = set()
    for _ in range(3):  # each better fit can uncover more of the shade
        clear = {d: days[d] for d in full if d in days}
        nxt = {f"{(int(h) + d) % 24:02d}" for h in shade for d in (-1, 1)}
        new = shaded_hours(clear, actual, model(best), nxt) - shade
        if not new:
            break
        kept = {
            d: [k for k in ks if k[11:13] not in shade | new] for d, ks in days.items()
        }
        kept = {d: ks for d, ks in kept.items() if len(ks) >= MIN_PART_HOURS}
        if len(kept) < MIN_CLEAR_DAYS:
            break
        shade |= new
        days = kept
        best = search(days, best)
    result["shaded_hours"] = sorted(shade)
    err_now = err(days, now)
    err_best = err(days, best)
    improvement = 1.0 - err_best / err_now if err_now > 0 else 0.0
    out_planes = []
    for i, p in enumerate(planes):
        near = []
        for az in AZIMUTHS:
            cand = list(best)
            cand[i] = (az, best[i][1])
            if err(days, cand) <= err_best * 1.1 + 1e-9:
                near.append(az)
        spread = max((_circ(a, best[i][0]) for a in near), default=0)
        out_planes.append(
            {
                "subentry_id": p.get("subentry_id"),
                "name": p.get("name", ""),
                "kwp": p["kwp"],
                "azimuth_now": float(p["azimuth"]),
                "tilt_now": float(p["tilt"]),
                "azimuth": best[i][0],
                "tilt": best[i][1],
                "azimuth_pm": spread,
            }
        )
    changed_enough = any(
        _circ(q["azimuth"], q["azimuth_now"]) >= MIN_AZ_CHANGE
        or abs(q["tilt"] - q["tilt_now"]) >= MIN_TILT_CHANGE
        for q in out_planes
    )
    flat = dict.fromkeys(hours, 1.0)  # a shape that says nothing: the same every hour
    err_flat = _shape_error(days, actual, flat, weights)
    result.update(
        planes=out_planes,
        improvement=round(improvement, 3),
        err_best=round(err_best, 6),
        err_flat=round(err_flat, 6),
        worth=improvement >= MIN_IMPROVEMENT and changed_enough,
    )
    if not result["worth"]:
        result["reason"] = "already_good" if not changed_enough else "small_gain"
    return result
