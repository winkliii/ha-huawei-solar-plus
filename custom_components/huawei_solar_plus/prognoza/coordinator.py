"""Built-in forecast: Open-Meteo weather, the system read from Huawei, learning from production."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from statistics import median
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..layout import without_optimizer
from .api import OpenMeteoClient, OpenMeteoError, OpenMeteoRateLimited
from .const import (
    API_INTERVAL,
    CACHE_MAX_AGE,
    CALIBRATION_DAYS,
    CALIBRATION_MAX,
    CALIBRATION_MIN,
    CALIBRATION_MIN_DAYS,
    DC_AC_GUESS,
    DEFAULT_KWP,
    ENSEMBLE_INTERVAL,
    ENSEMBLE_MODELS,
    FORECAST_DAYS,
    MIN_API_INTERVAL,
    ORIENT_DAYS,
    TICK,
)
from .engine import (
    HOUR,
    Forecast,
    build_forecast,
    deterministic_raw,
    ensemble_percentiles,
)
from .solar import Plane, SystemParams

_LOGGER = logging.getLogger(__name__)

OPTIMIZER_RE = re.compile(r"SUN2000-(\d{3,4})W-P", re.IGNORECASE)
INVERTER_RE = re.compile(r"SUN2000-(\d+(?:\.\d+)?)K", re.IGNORECASE)


def detect_system(hass: HomeAssistant) -> dict[str, Any]:
    """Panels, inverter power and the production sensor, read from Huawei Solar Plus."""
    entries = {e.entry_id for e in hass.config_entries.async_entries(DOMAIN)}
    opt_w = 0.0
    optimizers = 0
    inverter_kw = 0.0
    for dev in dr.async_get(hass).devices.values():
        if not entries & dev.config_entries or not dev.model:
            continue
        if m := OPTIMIZER_RE.search(dev.model):
            opt_w += float(m.group(1))
            optimizers += 1
        elif m := INVERTER_RE.search(dev.model):
            inverter_kw += float(m.group(1))
    if opt_w:
        extra, wp = without_optimizer(hass)
        kwp, source = (opt_w + extra * wp) / 1000, "optimizers"
    elif inverter_kw:
        kwp, source = inverter_kw * DC_AC_GUESS, "inverter"
    else:
        kwp, source = DEFAULT_KWP, "default"
    ent_reg = er.async_get(hass)
    emma = [
        e.entity_id
        for e in ent_reg.entities.values()
        if e.platform == DOMAIN
        and e.translation_key == "pv_yield_today"
        and not e.disabled_by
    ]
    inv = [
        e.entity_id
        for e in ent_reg.entities.values()
        if e.platform == DOMAIN
        and e.translation_key == "daily_yield_energy"
        and not e.disabled_by
    ]
    return {
        "kwp": round(kwp, 2),
        "kwp_source": source,
        "optimizers": optimizers,
        "inverter_kw": inverter_kw or None,
        "production": emma[:1] or inv,
    }


def calibration_ratio(
    actual: dict[str, float],
    hist: dict[str, float],
    factor: float,
    limit: float | None,
    kwp: float,
) -> float | None:
    """Ratio real / forecast for one day, using only unclipped daylight hours."""
    sum_actual = sum_raw = 0.0
    hours = 0
    for key, real in actual.items():
        raw = hist.get(key)
        if raw is None or raw < 0.05 * kwp:
            continue
        expected = raw * factor
        if limit and (expected >= 0.85 * limit or real >= 0.85 * limit):
            continue  # clipping hides the true potential of the hour
        sum_actual += real
        sum_raw += raw
        hours += 1
    if hours < 3 or sum_raw <= 0:
        return None
    ratio = sum_actual / sum_raw
    return ratio if 0.2 <= ratio <= 3 else None  # snow / outage is no signal


class ForecastCoordinator(DataUpdateCoordinator[Forecast]):
    """The built-in forecast of one Huawei Solar Plus entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} forecast",
            update_interval=TICK,
        )
        self.latitude = float(hass.config.latitude)
        self.longitude = float(hass.config.longitude)
        self.params = SystemParams()
        self.client = OpenMeteoClient(
            async_get_clientsession(hass), self.latitude, self.longitude
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.forecast.{entry.entry_id}"
        )
        self._cache: dict[str, Any] = {}
        self._loaded = False
        self.last_api_call: datetime | None = None
        self.last_error: str | None = None
        self.system: dict[str, Any] = {}

    # ------------------------------------------------------------------ system
    @property
    def kwp(self) -> float:
        return float(self.system.get("kwp") or DEFAULT_KWP)

    @property
    def limit(self) -> float | None:
        return self.system.get("inverter_kw")

    @property
    def orientation(self) -> list[dict[str, float]]:
        """Learned orientation: [{azimuth, tilt, share}] (south 30° until learned)."""
        return self._cache.get("orient") or [
            {"azimuth": 180.0, "tilt": 30.0, "share": 1.0}
        ]

    @property
    def planes(self) -> list[Plane]:
        return [
            Plane(azimuth=o["azimuth"], tilt=o["tilt"], kwp=self.kwp * o["share"])
            for o in self.orientation
        ]

    @property
    def model_hash(self) -> str:
        return repr(
            [
                self.latitude,
                self.longitude,
                [(p.azimuth, p.tilt, p.kwp) for p in self.planes],
            ]
        )

    @property
    def factor(self) -> float:
        return float((self._cache.get("calib") or {}).get("factor", 1.0))

    @property
    def calibration_days(self) -> dict[str, float]:
        return dict((self._cache.get("calib") or {}).get("days", {}))

    @property
    def learned(self) -> dict[str, Any]:
        """What the forecast has learned, for the sensors' attributes."""
        orient = self._cache.get("orient_result") or {}
        return {
            "kwp": self.kwp,
            "kwp_source": self.system.get("kwp_source"),
            "optimizers": self.system.get("optimizers"),
            "inverter_kw": self.limit,
            "production_sensors": self.system.get("production"),
            "orientation": self.orientation,
            "orientation_learned": bool(self._cache.get("orient")),
            "orientation_checked": self._cache.get("orient_checked"),
            "orientation_clear_days": len(orient.get("days") or []),
            "calibration_days": self.calibration_days,
        }

    def roof(self) -> dict[str, Any]:
        """What the Fotovoltaic page draws: the planes in use and how sure the guess is."""
        from .orient import MIN_CLEAR_DAYS
        from .precision import precision

        res = self._cache.get("orient_result") or {}
        spread = [p.get("azimuth_pm") for p in res.get("planes") or []]
        planes = [
            {
                "azimuth": o["azimuth"],
                "tilt": o["tilt"],
                "kwp": round(self.kwp * o["share"], 2),
                "azimuth_pm": spread[i] if i < len(spread) else None,
            }
            for i, o in enumerate(self.orientation)
        ]
        return {
            "source": "builtin",
            "learned": bool(self._cache.get("orient")),
            "planes": planes,
            "kwp": self.kwp,
            "kwp_source": self.system.get("kwp_source"),
            "optimizers": self.system.get("optimizers"),
            "precision": precision(res) if res.get("planes") else None,
            "clear_days": len(res.get("clear_days") or []),
            "partly_clear_days": len(res.get("partly_clear_days") or []),
            "needed_days": MIN_CLEAR_DAYS,
            "shaded_hours": res.get("shaded_hours") or [],
            "checked": res.get("at"),
            "reason": res.get("reason"),
        }

    def _ts(self, key: str) -> datetime | None:
        v = self._cache.get(key)
        return dt_util.parse_datetime(v) if v else None

    # ------------------------------------------------------------------ update
    async def _async_update_data(self) -> Forecast:
        if not self._loaded:
            self._cache = await self._store.async_load() or {}
            self._loaded = True
        self.system = detect_system(self.hass)
        now = dt_util.utcnow()
        await self._fetch_if_due(now)
        det = self._cache.get("det")
        if not det:
            raise UpdateFailed(self.last_error or "No forecast data yet")
        raw = deterministic_raw(
            det, self.planes, self.params, self.latitude, self.longitude
        )
        await self._calibrate(now)
        self._maybe_orient(now)
        ens = self._cache.get("ens", {})
        pct = (
            {k: tuple(v) for k, v in ens.get("p", {}).items()}
            if ens.get("hash") == self.model_hash
            else {}
        )
        issued = self._ts("det_at")
        forecast = build_forecast(
            raw, pct, self.factor, self.limit, self.kwp, issued=issued
        )  # type: ignore[arg-type]
        self._remember_hours(forecast, now)
        self._store.async_delay_save(lambda: self._cache, 5)
        return forecast

    async def _fetch_if_due(self, now: datetime) -> None:
        backoff = self._ts("backoff_until")
        if backoff and now < backoff:
            self.last_error = f"Rate limited until {backoff.isoformat()}"
            return
        if self.last_api_call and now - self.last_api_call < MIN_API_INTERVAL:
            return
        det_at = self._ts("det_at")
        det_due = (
            det_at is None
            or not self._cache.get("det")
            or now - det_at >= API_INTERVAL
            or self._cache.get("det_loc") != [self.latitude, self.longitude]
        )
        ens = self._cache.get("ens", {})
        ens_at = self._ts("ens_at")
        ens_due = (
            ens.get("hash") != self.model_hash
            or ens_at is None
            or now - ens_at >= ENSEMBLE_INTERVAL
        )
        if not det_due and not ens_due:
            return
        self.last_api_call = now
        try:
            if det_due:
                det = await self.client.forecast(FORECAST_DAYS)
                self._cache["det"] = {"minutely_15": det["minutely_15"]}
                self._cache["det_at"] = now.isoformat()
                self._cache["det_loc"] = [self.latitude, self.longitude]
            if ens_due:
                await self._fetch_ensemble(now)
            self.last_error = None
        except OpenMeteoRateLimited as err:
            self._cache["backoff_until"] = (now + err.retry_after).isoformat()
            self._failure(now, str(err))
        except OpenMeteoError as err:
            self._failure(now, str(err))

    async def _fetch_ensemble(self, now: datetime) -> None:
        answers: list[dict[str, Any]] = []
        for model in ENSEMBLE_MODELS:
            try:
                answers.append(await self.client.ensemble(model, FORECAST_DAYS))
            except OpenMeteoRateLimited:
                raise
            except OpenMeteoError as err:
                _LOGGER.debug("Ensemble model %s not available: %s", model, err)
        if answers:
            self._cache["ens"] = {
                "hash": self.model_hash,
                "p": ensemble_percentiles(
                    answers, self.planes, self.params, self.latitude, self.longitude
                ),
            }
            self._cache["ens_at"] = now.isoformat()

    def _failure(self, now: datetime, message: str) -> None:
        self.last_error = message
        det_at = self._ts("det_at")
        if det_at and now - det_at < CACHE_MAX_AGE and self._cache.get("det"):
            _LOGGER.warning(
                "Open-Meteo update failed (%s); using data from %s", message, det_at
            )
            return
        raise UpdateFailed(f"Open-Meteo update failed: {message}")

    # ------------------------------------------------------------- calibration
    def _remember_hours(self, forecast: Forecast, now: datetime) -> None:
        """Keep the raw forecast of each coming hour, to compare with the production later."""
        hist: dict[str, float] = self._cache.setdefault("hist", {})
        start = now.replace(minute=0, second=0, microsecond=0) + HOUR
        for i in range(24):
            h = start + HOUR * i
            hist[h.isoformat()] = round(
                sum(p.raw * 0.25 for p in forecast.periods if h <= p.start < h + HOUR),
                4,
            )
        cutoff = now - timedelta(days=CALIBRATION_DAYS + 2)
        for key in [k for k in hist if (dt_util.parse_datetime(k) or now) < cutoff]:
            del hist[key]

    async def _calibrate(self, now: datetime) -> None:
        """Once a day, compare yesterday's forecast with the real production."""
        if not self.system.get("production"):
            return
        today = dt_util.as_local(now).date()
        calib: dict[str, Any] = self._cache.setdefault(
            "calib", {"days": {}, "factor": 1.0}
        )
        if calib.get("checked") == today.isoformat():
            return
        calib["checked"] = today.isoformat()
        day = today - timedelta(days=1)
        try:
            actual = await self.actual_hours(day)
        except Exception as err:
            _LOGGER.debug("Calibration skipped: %s", err)
            return
        ratio = calibration_ratio(
            actual, self._cache.get("hist", {}), self.factor, self.limit, self.kwp
        )
        if ratio is not None:
            calib["days"][day.isoformat()] = round(ratio, 4)
        keep = sorted(calib["days"])[-CALIBRATION_DAYS:]
        calib["days"] = {k: calib["days"][k] for k in keep}
        values = list(calib["days"].values())
        calib["factor"] = (
            round(min(CALIBRATION_MAX, max(CALIBRATION_MIN, median(values))), 4)
            if len(values) >= CALIBRATION_MIN_DAYS
            else 1.0
        )

    async def actual_hours(self, day: Any) -> dict[str, float]:
        """Real production per hour (kWh, UTC hour start) from the long-term statistics."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import (
            statistics_during_period,
        )

        sensors = set(self.system.get("production") or [])
        if not sensors:
            return {}
        start_local = dt_util.start_of_local_day(day)
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            dt_util.as_utc(start_local),
            dt_util.as_utc(start_local + timedelta(days=1)),
            sensors,
            "hour",
            {"energy": "kWh"},
            {"change"},
        )
        out: dict[str, float] = {}
        for rows in stats.values():
            for row in rows:
                value = row.get("change")
                if value is None:
                    continue
                begin = row["start"]
                when = (
                    dt_util.utc_from_timestamp(begin)
                    if isinstance(begin, (int, float))
                    else dt_util.as_utc(begin)
                )
                out[when.isoformat()] = out.get(when.isoformat(), 0.0) + max(
                    0.0, float(value)
                )
        return out

    # ------------------------------------------------------------- orientation
    def _maybe_orient(self, now: datetime) -> None:
        """At the start and then once a day in the evening, learn the orientation again."""
        if not self.system.get("production"):
            return
        local = dt_util.as_local(now)
        checked = self._cache.get("orient_checked")
        if checked == local.date().isoformat() or (checked and local.hour < 18):
            return
        self._cache["orient_checked"] = local.date().isoformat()
        self.config_entry.async_create_background_task(
            self.hass, self.async_learn_orientation(), f"{DOMAIN} forecast orientation"
        )

    async def async_learn_orientation(self) -> dict[str, Any]:
        """Find the orientation whose daily shape matches the production of the clear days."""
        from . import orient

        try:
            data = await self.client.past_hourly(ORIENT_DAYS)
        except OpenMeteoError as err:
            return {"error": str(err)}
        weather = orient.weather_hours(data, self.latitude, self.longitude)
        today = dt_util.as_local(dt_util.utcnow()).date()
        actual: dict[str, dict[str, float]] = {}
        for back in range(1, ORIENT_DAYS + 1):
            day = today - timedelta(days=back)
            try:
                hours = await self.actual_hours(day)
            except Exception:
                continue
            if hours:
                actual[day.isoformat()] = hours
        now_planes = [
            {
                "azimuth": o["azimuth"],
                "tilt": o["tilt"],
                "kwp": self.kwp * o["share"],
                "name": str(i),
            }
            for i, o in enumerate(self.orientation)
        ]

        def fit(planes: list[dict[str, Any]]) -> dict[str, Any]:
            return orient.fit(
                planes,
                self.params,
                self.latitude,
                self.longitude,
                weather,
                actual,
                self.limit,
            )

        result = await self.hass.async_add_executor_job(fit, now_planes)
        if len(now_planes) == 1 and result.get("planes"):
            # an east-west roof: two halves, one each way, may fit much better than one plane
            half = self.kwp / 2
            ew = await self.hass.async_add_executor_job(
                fit,
                [
                    {"azimuth": 90.0, "tilt": 20.0, "kwp": half, "name": "0"},
                    {"azimuth": 270.0, "tilt": 20.0, "kwp": half, "name": "1"},
                ],
            )
            a = [p["azimuth"] for p in ew.get("planes") or []]
            apart = len(a) == 2 and abs((a[0] - a[1] + 180) % 360 - 180) >= 60
            if apart and ew.get("err_best", 1e9) < 0.8 * result.get("err_best", 0):
                ew["worth"] = True
                result = ew
        keep = (
            "days",
            "clear_days",
            "partly_clear_days",
            "shaded_hours",
            "planes",
            "improvement",
            "err_best",
            "err_flat",
            "worth",
            "reason",
        )
        self._cache["orient_result"] = {
            **{k: result.get(k) for k in keep},
            "at": dt_util.utcnow().isoformat(),
        }
        if result.get("worth") and result.get("planes"):
            total = sum(p["kwp"] for p in result["planes"]) or 1.0
            self._cache["orient"] = [
                {
                    "azimuth": float(p["azimuth"]),
                    "tilt": float(p["tilt"]),
                    "share": p["kwp"] / total,
                }
                for p in result["planes"]
            ]
            self._cache.pop("ens", None)  # the percentiles were for the old orientation
            self._notify_orientation()
            await self.async_request_refresh()
        self._store.async_delay_save(lambda: self._cache, 5)
        return result

    def _notify_orientation(self) -> None:
        ro = (self.hass.config.language or "").startswith("ro")
        txt = ", ".join(
            f"{o['azimuth']:.0f}° / {o['tilt']:.0f}°" for o in self.orientation
        )
        days = len((self._cache.get("orient_result") or {}).get("days") or [])
        persistent_notification.async_create(
            self.hass,
            (
                f"Prognoza inclusă a învățat din producția a {days} zile senine orientarea panourilor: "
                f"{txt} (azimut / înclinare). De acum prognoza o folosește."
                if ro
                else f"The built-in forecast learned the panel orientation from {days} clear days: "
                f"{txt} (azimuth / tilt). The forecast uses it from now on."
            ),
            title="Huawei Solar Plus",
            notification_id=f"{DOMAIN}_forecast_orient",
        )
