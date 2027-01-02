"""The orientation of every optimizer string, learned from the history Home Assistant already has.

Each optimizer's output power is kept by the recorder as hourly means (long-term statistics),
often for months. Summed per string, that is the string's production hour by hour. The weather
of the same days (Open-Meteo, up to 92 days back) goes through the same fit as the built-in
forecast (``prognoza/orient.py``: clear and partly clear days, shade recognised), one plane per
string. So the orientation is known right away instead of after weeks of new sunny days, and
for every string on its own (a string sits on one roof face).

Runs a few minutes after start and then every day at sunset (today's production included); the result is kept in a Store and shown
by the roof card. Nothing is written to the inverter.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_sunset
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import layout
from .const import DOMAIN
from .prognoza import orient
from .prognoza.api import OpenMeteoClient, OpenMeteoError
from .prognoza.precision import precision
from .prognoza.solar import SystemParams

_LOGGER = logging.getLogger(__name__)

HISTORY_DAYS = (
    365  # as much history as the optimizers usually have; weather from the archive
)
RECENT_DAYS = (
    90  # fallback when the archive does not answer (forecast API, max 92 past days)
)
MIN_SHARE = 0.8  # an hour counts only if most optimizers of the string have a value
START_DELAY = 180  # seconds after start, so the recorder and the optimizers are up
MAX_AGE = timedelta(hours=20)
SUNSET_OFFSET = timedelta(minutes=15)
FACE_JOIN = 22.0
LONE_JOIN = 45.0
TILT_WEIGHT = 2.0
SMALL_FACE = 3  # a group this small joins a near bigger face (single fits are noisy)
SURE = 60  # precision from which a panel's own fit is trusted
NORTH = 60  # degrees around north where an unsure fit is not believed
STORE_KEY = f"{DOMAIN}.string_orient"
_DATA = "string_orient"
WS_RUN = f"{DOMAIN}/string_orient/run"


SHIFT_HOURS = (
    1.0  # a week whose midday moved more than this against the others has a wrong clock
)


def _local_day(h: str) -> str:
    return dt_util.as_local(dt_util.parse_datetime(h)).date().isoformat()


def shifted_days(per_entity: dict[str, dict[str, float]]) -> set[str]:
    """Local days of the weeks whose production midpoint is hours off the rest.

    A wrong clock or time zone on Home Assistant while the history was recorded moves
    all production by whole hours; fitted as it is, a west face comes out as north.
    The midpoint of the production (over all panels, in UTC hours) hardly moves over the
    year for a fixed roof, so weeks far from the median are left out.
    """
    weeks: dict[tuple[int, int], list[float]] = {}
    days_of: dict[tuple[int, int], set[str]] = {}
    for hours in per_entity.values():
        for h, w in hours.items():
            if w <= 0:
                continue
            t = dt_util.parse_datetime(h)
            if t is None:
                continue
            day = dt_util.as_local(t).date()
            wk = tuple(day.isocalendar()[:2])
            acc = weeks.setdefault(wk, [0.0, 0.0])
            acc[0] += w * (t.hour + t.minute / 60 + 0.5)
            acc[1] += w
            days_of.setdefault(wk, set()).add(day.isoformat())
    mids = {wk: a[0] / a[1] for wk, a in weeks.items() if a[1] > 0}
    if len(mids) < 3:
        return set()
    # median weighted by energy
    order = sorted(mids, key=lambda k: mids[k])
    total, run, ref = sum(weeks[k][1] for k in order), 0.0, mids[order[0]]
    for k in order:
        run += weeks[k][1]
        if run >= total / 2:
            ref = mids[k]
            break
    bad: set[str] = set()
    for wk, m in mids.items():
        if abs(m - ref) > SHIFT_HOURS:
            bad |= days_of[wk]
    return bad


CLIP_NEAR = 0.92  # an hour at >= 92 % of the inverter's ceiling is (partly) cut
CLIP_PLATEAU = (
    5  # ... and a cut inverter stays near it for hours on a clear day (a free one ~3 h)
)


def clipped_hours(
    per_entity: dict[str, dict[str, float]], by_inv: dict[str, list[str]]
) -> dict[str, set[str]]:
    """Hours in which an inverter cut the panels' power at its AC limit (oversized DC).

    With more panels than the inverter takes (e.g. 20 kWp on 12 kW) the midday production is
    flat for hours; the shape of the day then tells nothing about the orientation and the fit
    drifts to east / west. Only inverters that really plateau are touched: on the clear days
    the hours near the ceiling (the 90th percentile of the hourly total: a flat top fills it)
    must last at least CLIP_PLATEAU hours on 5 days; for them those hours are left out.
    """
    out: dict[str, set[str]] = {}
    for inv, ents in by_inv.items():
        tot: dict[str, float] = {}
        for e in ents:
            for h, w in per_entity.get(e, {}).items():
                tot[h] = tot.get(h, 0.0) + w
        vals = sorted(v for v in tot.values() if v > 0)
        if len(vals) < 100:
            continue
        ceil = vals[int(len(vals) * 0.90)]
        if ceil <= 0:
            continue
        near = [h for h, v in tot.items() if v >= CLIP_NEAR * ceil]
        top = [h for h, v in tot.items() if v >= 0.95 * ceil]
        per_day: dict[str, int] = {}
        for h in top:
            d = _local_day(h)
            per_day[d] = per_day.get(d, 0) + 1
        long_days = [d for d, n in per_day.items() if n >= CLIP_PLATEAU]
        if len(long_days) < 5:
            continue
        out[inv] = set(near)
    return out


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
            # at sunset: today's production is then almost whole and still recorded
            async_track_sunset(self.hass, self._scheduled, offset=SUNSET_OFFSET)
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
        return (await self._history())[0]

    async def _history(
        self,
    ) -> tuple[dict[str, Any], dict[str, dict[str, dict[str, float]]]]:
        """(per string, per optimizer serial number): local day → UTC hour → kWh."""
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
            return {}, {}
        end = dt_util.now()  # today's hours so far count too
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
        shifted = shifted_days(per_entity)
        self.skipped_days = len(shifted)
        for hours in per_entity.values():
            for h in [h for h in hours if _local_day(h) in shifted]:
                del hours[h]
        by_inv: dict[str, list[str]] = {}
        for o in layout.optimizers(self.hass):
            if o.get("entity"):
                by_inv.setdefault(str(o.get("inverter")), []).append(o["entity"])
        clipped = clipped_hours(per_entity, by_inv)
        self.clipped_hours = sum(len(v) for v in clipped.values())
        for inv, hs in clipped.items():
            for e in by_inv[inv]:
                for h in hs:
                    per_entity.get(e, {}).pop(h, None)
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
        panels: dict[str, dict[str, dict[str, float]]] = {}
        for o in layout.optimizers(self.hass):
            hours = per_entity.get(o.get("entity") or "", {})
            for h, w in hours.items():
                day = dt_util.as_local(dt_util.parse_datetime(h)).date().isoformat()
                panels.setdefault(o.get("sn") or o["key"], {}).setdefault(day, {})[
                    h
                ] = w / 1000.0
        return out, panels

    skipped_days = 0
    clipped_hours = 0

    async def async_run(self) -> dict[str, Any]:
        if self._running:
            return self.result
        self._running = True
        try:
            return await self._run()
        finally:
            self._running = False

    async def _run(self) -> dict[str, Any]:
        prod, panels = await self._history()
        if not prod:
            return self.result
        lat, lon = float(self.hass.config.latitude), float(self.hass.config.longitude)
        client = OpenMeteoClient(async_get_clientsession(self.hass), lat, lon)
        end = dt_util.now().date()
        start = end - timedelta(days=HISTORY_DAYS)
        try:
            data = await client.past_range(start.isoformat(), end.isoformat())
        except OpenMeteoError as err:
            _LOGGER.info(
                "String orientation: no weather archive (%s), last %s days",
                err,
                RECENT_DAYS,
            )
            try:
                data = await client.past_hourly(RECENT_DAYS)
            except OpenMeteoError as err2:
                _LOGGER.info(
                    "String orientation: no past weather from Open-Meteo: %s", err2
                )
                return self.result
        weather = orient.weather_hours(data, lat, lon)
        rated: dict[str, float] = {}
        opts = layout.optimizers(self.hass)
        for o in opts:
            rated[o["key"]] = rated.get(o["key"], 0.0) + float(o["rated"] or 450)
        params = SystemParams()
        cache: dict[tuple[int, int], dict[str, float]] = {}

        def one(actual: dict[str, dict[str, float]], kwp: float, start: dict) -> dict:
            return orient.fit(
                [
                    {
                        "azimuth": float(start.get("azimuth") or 180.0),
                        "tilt": float(start.get("tilt") or 30.0),
                        "kwp": kwp,
                        "name": "x",
                    }
                ],
                params,
                lat,
                lon,
                weather,
                actual,
                None,
                cache,
            )

        def fit_all() -> tuple[dict[str, Any], dict[str, Any]]:
            res: dict[str, Any] = {}
            for key, actual in prod.items():
                kwp = rated.get(key, 450.0) / 1000.0
                r = one(actual, kwp, {})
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
            per: dict[str, Any] = {}
            for o in opts:
                actual = panels.get(o.get("sn") or "")
                if not actual:
                    continue
                r = one(
                    actual, float(o["rated"] or 450) / 1000.0, res.get(o["key"]) or {}
                )
                p = (r.get("planes") or [{}])[0]
                if p.get("azimuth") is None:
                    continue
                per[o["sn"]] = {
                    "key": o["key"],
                    "position": o.get("position"),
                    "azimuth": p["azimuth"],
                    "tilt": p["tilt"],
                    "kwp": float(o["rated"] or 450) / 1000.0,
                    "precision": precision(r),
                }
            return res, per

        strings, per = await self.hass.async_add_executor_job(fit_all)
        self.result = {
            "at": dt_util.utcnow().isoformat(),
            "history_days": HISTORY_DAYS,
            "skipped_days": self.skipped_days,
            "clipped_hours": self.clipped_hours,
            "strings": strings,
            "optimizers": per,
            "faces": group_faces(per),
        }
        await self._store.async_save(self.result)
        _LOGGER.debug("String orientation learned: %s", strings)
        return self.result


def _adist(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _mean(members: list[dict[str, Any]]) -> dict[str, float]:
    w = sum(m["kwp"] for m in members) or 1.0
    sx = sum(math.sin(math.radians(m["azimuth"])) * m["kwp"] for m in members)
    sy = sum(math.cos(math.radians(m["azimuth"])) * m["kwp"] for m in members)
    az = (math.degrees(math.atan2(sx, sy)) + 360) % 360
    return {"azimuth": az, "tilt": sum(m["tilt"] * m["kwp"] for m in members) / w}


def _far(a: dict[str, float], b: dict[str, float]) -> float:
    # tilt weighs more: a garage with a flatter roof facing the same way is another face
    return _adist(a["azimuth"], b["azimuth"]) + TILT_WEIGHT * abs(a["tilt"] - b["tilt"])


def _axes(per: dict[str, Any]) -> list[float]:
    """The building's four directions, from the panels whose orientation is sure.

    Roof faces of a house are 90 degrees apart; the rotation is the mean of the sure
    azimuths modulo 90 (a circular mean over a 90 degree period).
    """
    sure = [v for v in per.values() if (v.get("precision") or 0) >= SURE]
    if not sure:
        return []
    sx = sum(math.sin(math.radians(v["azimuth"] * 4)) * v["precision"] for v in sure)
    sy = sum(math.cos(math.radians(v["azimuth"] * 4)) * v["precision"] for v in sure)
    rot = math.degrees(math.atan2(sx, sy)) / 4
    return [(rot + k * 90) % 360 for k in range(4)]


def _snap_unsure(per: dict[str, Any]) -> dict[str, Any]:
    """A panel whose fit is unsure and points north goes to the nearest direction of the
    building that is not north (panels are not mounted facing north; an unsure north fit is
    a low, afternoon-shifted face shaded in the morning, or a nearly flat one)."""
    axes = [a for a in _axes(per) if _adist(a, 0) > NORTH]
    out = {}
    for sn, v in per.items():
        if (
            axes
            and (v.get("precision") or 0) < SURE
            and _adist(v["azimuth"], 0) <= NORTH
        ):
            v = {
                **v,
                "azimuth": round(min(axes, key=lambda a: _adist(a, v["azimuth"]))),
                "snapped": True,
            }
        out[sn] = v
    return out


def group_faces(per: dict[str, Any]) -> list[dict[str, Any]]:
    """Optimizers with the same learned orientation form one roof face.

    Agglomerative: the two closest groups merge while their orientations are within
    ``FACE_JOIN`` (azimuth degrees + 2 x tilt degrees); a small group (up to ``SMALL_FACE`` panels)
    then joins the nearest bigger face within ``LONE_JOIN`` (a single optimizer's fit is the noisiest).
    """
    per = _snap_unsure(per)
    groups = [[{"sn": sn, **v}] for sn, v in per.items()]
    while len(groups) > 1:
        means = [_mean(g) for g in groups]
        best = None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                d = _far(means[i], means[j])
                if best is None or d < best[0]:
                    best = (d, i, j)
        if best is None or best[0] > FACE_JOIN:
            break
        _, i, j = best
        groups[i] += groups.pop(j)
    big = [g for g in groups if len(g) > SMALL_FACE]
    for g in sorted((g for g in groups if len(g) <= SMALL_FACE), key=len):
        if big:
            near = min(big, key=lambda b: _far(_mean(b), _mean(g)))
            if _far(_mean(near), _mean(g)) <= LONE_JOIN:
                near += g
                continue
        big.append(g)
    faces = []
    for g in sorted(big, key=lambda g: -sum(m["kwp"] for m in g)):
        m = _mean(g)
        w = sum(x["kwp"] for x in g) or 1.0
        faces.append(
            {
                "azimuth": round(m["azimuth"]),
                "tilt": round(m["tilt"]),
                "kwp": round(w, 3),
                "precision": round(sum(x["precision"] * x["kwp"] for x in g) / w),
                "panels": sorted(
                    (x["sn"] for x in g),
                    key=lambda sn: (per[sn]["key"], per[sn].get("position") or 0),
                ),
            }
        )
    for i, f in enumerate(faces, 1):
        f["id"] = f"det{i}"
    return faces


def assign_marked(
    per: dict[str, Any], marked: list[dict[str, Any]]
) -> tuple[dict[str, str], dict[str, float]]:
    """Put every optimizer on one of the faces the user marked on the satellite image.

    A marked face brings what the history cannot tell well: its exact direction (measured
    on the image) and how many panels it has. The history only decides which panel is on
    which face (and the tilt the user did not give). Greedy by regret: the panel with the
    clearest preference goes first, a face takes no more panels than marked; an unsure fit
    counts little, so the counts decide for it.

    Returns (serial → face id, face id → tilt learned from its panels).
    """
    faces = [f for f in marked if f.get("azimuth") is not None]
    if not faces or not per:
        return {}, {}
    cap = {f["id"]: int(f.get("count") or 0) for f in faces}

    def cost(v: dict[str, Any], f: dict[str, Any]) -> float:
        w = max(0.15, min(1.0, (v.get("precision") or 0) / 100))
        c = _adist(v["azimuth"], float(f["azimuth"]))
        if f.get("tilt") is not None:
            c += TILT_WEIGHT * abs(v["tilt"] - float(f["tilt"]))
        return w * c

    out: dict[str, str] = {}
    todo = dict(per)
    while todo:
        open_ = [f for f in faces if cap[f["id"]] > 0] or faces
        pick = None
        for sn, v in todo.items():
            cs = sorted((cost(v, f), i) for i, f in enumerate(open_))
            regret = cs[1][0] - cs[0][0] if len(cs) > 1 else math.inf
            key = (regret, -cs[0][0], v.get("precision") or 0)
            if pick is None or key > pick[0]:
                pick = (key, sn, open_[cs[0][1]]["id"])
        assert pick is not None
        _, sn, fid = pick
        out[sn] = fid
        cap[fid] -= 1
        del todo[sn]
    # faces on the same direction without a tilt given (house and garage): the history
    # cannot tell them apart by direction, so the steeper panels go to the bigger face
    done: set[str] = set()
    for f in faces:
        if f["id"] in done or f.get("tilt") is not None:
            continue
        same = [
            g
            for g in faces
            if g.get("tilt") is None
            and _adist(float(g["azimuth"]), float(f["azimuth"])) <= 15
        ]
        done.update(g["id"] for g in same)
        if len(same) < 2:
            continue
        members = sorted(
            (sn for sn, fid in out.items() if fid in {g["id"] for g in same}),
            key=lambda sn: -per[sn]["tilt"],
        )
        i = 0
        for g in sorted(same, key=lambda g: -int(g.get("count") or 0)):
            n = int(g.get("count") or 0)
            for sn in members[i : i + n]:
                out[sn] = g["id"]
            i += n
        for sn in members[i:]:
            out[sn] = same[0]["id"]
    tilts: dict[str, float] = {}
    for f in faces:
        ms = [per[sn] for sn, fid in out.items() if fid == f["id"]]
        w = sum(max(0.1, (m.get("precision") or 0) / 100) for m in ms)
        if ms:
            tilts[f["id"]] = round(
                sum(m["tilt"] * max(0.1, (m.get("precision") or 0) / 100) for m in ms)
                / w
            )
    return out, tilts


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
