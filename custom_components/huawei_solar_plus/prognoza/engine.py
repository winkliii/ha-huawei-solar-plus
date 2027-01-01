"""Turn Open-Meteo answers into a PV forecast (P10 / P50 / P90).

No Home Assistant imports: everything here is plain data in, plain data out.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from .const import FALLBACK_P10, FALLBACK_P90
from .solar import Plane, SystemParams, Weather, clip, percentile, system_power

PERIOD = timedelta(minutes=15)
HOUR = timedelta(hours=1)


@dataclass(slots=True)
class Period:
    """One 15-minute forecast period (average power in kW)."""

    start: datetime  # UTC, aware
    raw: float  # uncalibrated, unclipped P50
    p50: float
    p10: float
    p90: float


@dataclass(slots=True)
class Forecast:
    """The full forecast, sorted by period start."""

    periods: list[Period] = field(default_factory=list)
    issued: datetime | None = None
    ensemble_hours: int = 0
    factor: float = 1.0
    limit: float | None = None

    def _iter(self, start: datetime, end: datetime) -> Iterable[tuple[Period, float]]:
        """Yield periods overlapping [start, end) with the overlapping hours."""
        for per in self.periods:
            p_end = per.start + PERIOD
            if p_end <= start:
                continue
            if per.start >= end:
                break
            overlap = (min(p_end, end) - max(per.start, start)).total_seconds()
            if overlap > 0:
                yield per, overlap / 3600

    def energy(self, start: datetime, end: datetime, attr: str = "p50") -> float:
        """Energy in kWh between start and end."""
        return sum(getattr(p, attr) * h for p, h in self._iter(start, end))

    def power_at(self, when: datetime, attr: str = "p50") -> float | None:
        """Average power (kW) of the period containing `when`."""
        for per in self.periods:
            if per.start <= when < per.start + PERIOD:
                return getattr(per, attr)
        return None

    def peak(self, start: datetime, end: datetime) -> tuple[datetime, float] | None:
        """Highest P50 period between start and end."""
        best: tuple[datetime, float] | None = None
        for per, _ in self._iter(start, end):
            if best is None or per.p50 > best[1]:
                best = (per.start, per.p50)
        return best

    def blocks(
        self, start: datetime, end: datetime, length: timedelta
    ) -> list[dict[str, Any]]:
        """Average power per block of `length` (Solcast detailedForecast format)."""
        out: list[dict[str, Any]] = []
        cur = start
        hours = length.total_seconds() / 3600
        while cur < end:
            nxt = cur + length
            out.append(
                {
                    "period_start": cur,
                    "pv_estimate": round(self.energy(cur, nxt) / hours, 4),
                    "pv_estimate10": round(self.energy(cur, nxt, "p10") / hours, 4),
                    "pv_estimate90": round(self.energy(cur, nxt, "p90") / hours, 4),
                }
            )
            cur = nxt
        return out

    @property
    def first(self) -> datetime | None:
        """Start of the first period."""
        return self.periods[0].start if self.periods else None

    @property
    def last(self) -> datetime | None:
        """End of the last period."""
        return self.periods[-1].start + PERIOD if self.periods else None


def parse_time(value: str) -> datetime:
    """Open-Meteo answers with timezone=UTC give naive ISO times."""
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def _weather(block: dict[str, list], i: int, suffix: str = "") -> Weather | None:
    try:
        vals = [
            block[f"{name}{suffix}"][i]
            for name in (
                "shortwave_radiation",
                "diffuse_radiation",
                "direct_normal_irradiance",
                "temperature_2m",
                "wind_speed_10m",
            )
        ]
    except KeyError, IndexError:
        return None
    if vals[0] is None:
        return None
    ghi, dhi, dni, temp, wind = vals
    return Weather(
        ghi=float(ghi),
        dhi=float(dhi if dhi is not None else ghi),
        dni=float(dni or 0.0),
        temp=float(temp if temp is not None else 15.0),
        wind=float(wind if wind is not None else 2.0),
    )


def deterministic_raw(
    data: dict[str, Any],
    planes: list[Plane],
    params: SystemParams,
    lat: float,
    lon: float,
) -> list[tuple[datetime, float]]:
    """Raw power per 15-minute period from the forecast API answer.

    Open-Meteo radiation values are averages over the *preceding* interval, so
    the value stamped 10:15 belongs to the period starting 10:00.
    """
    block = data.get("minutely_15") or {}
    times = block.get("time") or []
    out: list[tuple[datetime, float]] = []
    for i, stamp in enumerate(times):
        end = parse_time(stamp)
        start = end - PERIOD
        weather = _weather(block, i)
        if weather is None:
            continue
        mid = start + PERIOD / 2
        out.append((start, system_power(planes, params, weather, mid, lat, lon)))
    return out


def ensemble_percentiles(
    answers: list[dict[str, Any]],
    planes: list[Plane],
    params: SystemParams,
    lat: float,
    lon: float,
) -> dict[str, tuple[float, float, float]]:
    """Raw P10 / P50 / P90 power per hour from one or more ensemble answers.

    All members of all models are pooled. Keys are ISO strings of the hour
    start (UTC) so the result can be stored as JSON.
    """
    pool: dict[datetime, list[float]] = {}
    for data in answers:
        block = data.get("hourly") or {}
        times = block.get("time") or []
        suffixes = [
            "",
            *sorted(
                key.removeprefix("shortwave_radiation")
                for key in block
                if key.startswith("shortwave_radiation_member")
            ),
        ]
        for i, stamp in enumerate(times):
            start = parse_time(stamp) - HOUR
            mid = start + HOUR / 2
            for suffix in suffixes:
                weather = _weather(block, i, suffix)
                if weather is None:
                    continue
                pool.setdefault(start, []).append(
                    system_power(planes, params, weather, mid, lat, lon)
                )
    return {
        start.isoformat(): (
            percentile(values, 10),
            percentile(values, 50),
            percentile(values, 90),
        )
        for start, values in sorted(pool.items())
        if len(values) >= 3
    }


def build_forecast(
    raw: list[tuple[datetime, float]],
    ensemble: dict[str, tuple[float, float, float]],
    factor: float,
    limit: float | None,
    total_kwp: float,
    issued: datetime | None = None,
) -> Forecast:
    """Combine the deterministic P50 with the ensemble spread."""
    small = 0.02 * max(total_kwp, 0.1)
    periods: list[Period] = []
    used_hours: set[str] = set()
    for start, power in raw:
        hour_key = start.replace(minute=0, second=0, microsecond=0).isoformat()
        spread = ensemble.get(hour_key)
        if spread is None:
            low, high = power * FALLBACK_P10, power * FALLBACK_P90
        else:
            used_hours.add(hour_key)
            e10, e50, e90 = spread
            if e50 > small:
                low = min(power, power * e10 / e50)
                high = max(power, power * e90 / e50)
            else:
                low = min(power, e10)
                high = max(power, e90)
        periods.append(
            Period(
                start=start,
                raw=power,
                p50=clip(power * factor, limit),
                p10=clip(low * factor, limit),
                p90=clip(high * factor, limit),
            )
        )
    periods.sort(key=lambda p: p.start)
    return Forecast(
        periods=periods,
        issued=issued,
        ensemble_hours=len(used_hours),
        factor=factor,
        limit=limit,
    )
