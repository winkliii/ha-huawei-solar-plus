"""The orientation of every optimizer string, learned from the history Home Assistant already has.

Each optimizer's output power is kept by the recorder as hourly means (long-term statistics),
often for months. Summed per string, that is the string's production hour by hour. The weather
of the same days (Open-Meteo, up to 92 days back) goes through the same fit as the built-in
forecast (``prognoza/orient.py``: clear and partly clear days, shade recognised), one plane per
string. So the orientation is known right away instead of after weeks of new sunny days, and
for every string on its own (a string sits on one roof face).

Runs a few minutes after start and then every evening; the result is kept in a Store and shown
by the roof card. Nothing is written to the inverter.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import layout
from .const import DOMAIN
from .prognoza import orient
from .prognoza.api import OpenMeteoClient, OpenMeteoError
from .prognoza.precision import precision
from .prognoza.solar import SystemParams

_LOGGER = logging.getLogger(__name__)

HISTORY_DAYS = 90  # Open-Meteo gives at most 92 past days on the forecast API
MIN_SHARE = 0.8  # an hour counts only if most optimizers of the string have a value
START_DELAY = 180  # seconds after start, so the recorder and the optimizers are up
MAX_AGE = timedelta(hours=20)
RUN_AT_HOUR = 19
STORE_KEY = f"{DOMAIN}.string_orient"
_DATA = "string_orient"
WS_RUN = f"{DOMAIN}/string_orient/run"


class StringOrientation:
    """Learns and keeps the orientation of each optimizer string."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORE_KEY)
        self.result: dict[str, Any] = {}
        self._running = False
        self._unsubs: list[Any] = []

    async def async_load(self) -> None:
        self.result = await self._store.async_load() or {}

    def start(self) -> None:
        at = self.result.get("at")
        fresh = at and dt_util.utcnow() - dt_util.parse_datetime(at) < MAX_AGE
        if not fresh:
            self._unsubs.append(
                async_call_later(self.hass, START_DELAY, self._scheduled)
            )
        self._unsubs.append(
            async_track_time_change(
                self.hass, self._scheduled, hour=RUN_AT_HOUR, minute=7, second=0
            )
        )

    def stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()

    @callback
    def _scheduled(self, _now: datetime | None = None) -> None:
        self.hass.async_create_background_task(
            self.async_run(), f"{DOMAIN} string orientation"
        )

    async def production(self) -> dict[str, dict[str, dict[str, float]]]:
        """String key → local day → UTC hour start → kWh, from the optimizers' statistics."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import (
            statistics_during_period,
        )

        by_key: dict[str, list[str]] = {}
        for o in layout.optimizers(self.hass):
            if o.get("entity"):
                by_key.setdefault(o["key"], []).append(o["entity"])
        ids = {e for es in by_key.values() for e in es}
        if not ids:
            return {}
        end = dt_util.start_of_local_day()
        start = end - timedelta(days=HISTORY_DAYS)
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            dt_util.as_utc(start),
            dt_util.as_utc(end),
            ids,
            "hour",
            {"power": "W"},
            {"mean"},
        )
        per_entity: dict[str, dict[str, float]] = {}
        for eid, rows in stats.items():
            hours = per_entity.setdefault(eid, {})
            for row in rows:
                if row.get("mean") is None:
                    continue
                begin = row["start"]
                when = (
                    dt_util.utc_from_timestamp(begin)
                    if isinstance(begin, (int, float))
                    else dt_util.as_utc(begin)
                )
                hours[when.isoformat()] = max(0.0, float(row["mean"]))
        out: dict[str, dict[str, dict[str, float]]] = {}
        for key, entities in by_key.items():
            stamps = {h for e in entities for h in per_entity.get(e, {})}
            days: dict[str, dict[str, float]] = {}
            for h in stamps:
                vals = [
                    per_entity[e][h] for e in entities if h in per_entity.get(e, {})
                ]
                if len(vals) < MIN_SHARE * len(entities):
                    continue
                # the missing optimizers count as the average of the others
                kwh = sum(vals) / len(vals) * len(entities) / 1000.0
                day = dt_util.as_local(dt_util.parse_datetime(h)).date().isoformat()
                days.setdefault(day, {})[h] = kwh
            if days:
                out[key] = days
        return out

    async def async_run(self) -> dict[str, Any]:
        if self._running:
            return self.result
        self._running = True
        try:
            return await self._run()
        finally:
            self._running = False

    async def _run(self) -> dict[str, Any]:
        prod = await self.production()
        if not prod:
            return self.result
        lat, lon = float(self.hass.config.latitude), float(self.hass.config.longitude)
        client = OpenMeteoClient(async_get_clientsession(self.hass), lat, lon)
        try:
            data = await client.past_hourly(HISTORY_DAYS)
        except OpenMeteoError as err:
            _LOGGER.info("String orientation: no past weather from Open-Meteo: %s", err)
            return self.result
        weather = orient.weather_hours(data, lat, lon)
        rated: dict[str, float] = {}
        for o in layout.optimizers(self.hass):
            rated[o["key"]] = rated.get(o["key"], 0.0) + float(o["rated"] or 450)
        params = SystemParams()

        def fit_all() -> dict[str, Any]:
            res: dict[str, Any] = {}
            for key, actual in prod.items():
                kwp = rated.get(key, 450.0) / 1000.0
                r = orient.fit(
                    [{"azimuth": 180.0, "tilt": 30.0, "kwp": kwp, "name": key}],
                    params,
                    lat,
                    lon,
                    weather,
                    actual,
                    None,
                )
                p = (r.get("planes") or [{}])[0]
                res[key] = {
                    "azimuth": p.get("azimuth"),
                    "tilt": p.get("tilt"),
                    "azimuth_pm": p.get("azimuth_pm"),
                    "kwp": round(kwp, 3),
                    "days": len(actual),
                    "clear_days": len(r.get("clear_days") or []),
                    "partly_clear_days": len(r.get("partly_clear_days") or []),
                    "shaded_hours": r.get("shaded_hours") or [],
                    "precision": precision(r),
                    "reason": r.get("reason") if not r.get("planes") else None,
                }
            return res

        strings = await self.hass.async_add_executor_job(fit_all)
        self.result = {
            "at": dt_util.utcnow().isoformat(),
            "history_days": HISTORY_DAYS,
            "strings": strings,
        }
        await self._store.async_save(self.result)
        _LOGGER.debug("String orientation learned: %s", strings)
        return self.result


def get(hass: HomeAssistant) -> StringOrientation | None:
    return hass.data.get(DOMAIN, {}).get(_DATA)


@websocket_api.websocket_command({vol.Required("type"): WS_RUN})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_run(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    so = get(hass)
    if so is None:
        connection.send_error(msg["id"], "not_ready", "Not set up yet")
        return
    await so.async_run()
    connection.send_result(msg["id"], await layout.layout_data(hass))


async def async_setup(hass: HomeAssistant) -> None:
    """Once for all entries: load the last result and schedule the runs."""
    data = hass.data.setdefault(DOMAIN, {})
    if _DATA in data:
        return
    so = StringOrientation(hass)
    data[_DATA] = so
    await so.async_load()
    so.start()
    if not data.get("string_orient_ws"):
        websocket_api.async_register_command(hass, ws_run)
        data["string_orient_ws"] = True


def async_unload(hass: HomeAssistant, entry: Any) -> None:
    """When the last entry goes: stop the schedule (the Store stays)."""
    others = [
        e
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ]
    if others:
        return
    so = hass.data.get(DOMAIN, {}).pop(_DATA, None)
    if so:
        so.stop()
