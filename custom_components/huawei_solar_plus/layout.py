"""The buildings of the roof card: which roof face is on which building, which optimizer string is
on which face, and how many panels without an optimizer each face has.

The faces (planes) come from the forecast (built-in or Dynamic Battery, see ``roof.py``); the
optimizers from the inverters (string number, position, rated power, live output). The layout is
set from the card and kept in a Store, so it is the same everywhere.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALL_OPTIMIZERS,
    CONF_PANEL_WP,
    CONF_PANELS_WITHOUT_OPTIMIZER,
    DEFAULT_PANEL_WP,
    DOMAIN,
)

WS_GET = f"{DOMAIN}/layout"
WS_SAVE = f"{DOMAIN}/layout/save"
_DATA_WS = "layout_ws_registered"
_DATA_STORE = "layout_store"
STORE_KEY = f"{DOMAIN}.layout"
RATED_RE = re.compile(r"(\d{3,4})W", re.IGNORECASE)


def _store(hass: HomeAssistant) -> Store:
    data = hass.data.setdefault(DOMAIN, {})
    if _DATA_STORE not in data:
        data[_DATA_STORE] = Store(hass, 1, STORE_KEY)
    return data[_DATA_STORE]


def without_optimizer(hass: HomeAssistant) -> tuple[int, int]:
    """Panels without an optimizer and their power (W), from the integration options."""
    count, wp = 0, DEFAULT_PANEL_WP
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.options.get(CONF_ALL_OPTIMIZERS, True):
            continue
        count += int(entry.options.get(CONF_PANELS_WITHOUT_OPTIMIZER, 0) or 0)
        wp = int(entry.options.get(CONF_PANEL_WP, wp) or wp)
    return count, wp


@callback
def optimizers(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every optimizer with its string, position, rated power and the last values read."""
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)

    def name_of(ident: str) -> str | None:
        """The device's name as Home Assistant shows it (the one given by the user, or
        taken over from the original integration)."""
        dev = dev_reg.async_get_device(identifiers={(DOMAIN, ident)})
        return (dev.name_by_user or dev.name) if dev else None

    out: list[dict[str, Any]] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        for dd in getattr(entry, "runtime_data", None) or []:
            infos = getattr(dd, "optimizer_system_infos", None)
            if not infos:
                continue
            coord = getattr(dd, "optimizer_update_coordinator", None)
            data = (coord.data if coord else None) or {}
            inv = str(getattr(dd.device, "serial_number", "") or entry.entry_id)
            inv_name = name_of(inv)
            for addr, info in infos.items():
                rt = data.get(addr)
                m = RATED_RE.search(getattr(info, "model", "") or "")
                rated = getattr(info, "rated_power", None) or (
                    int(m.group(1)) if m else None
                )
                status = getattr(getattr(rt, "running_status", None), "name", None)
                out.append(
                    {
                        "key": f"{inv}:{info.string_number}",
                        "inverter": inv,
                        "inverter_name": inv_name,
                        # only a name the user gave: the default one is the serial again
                        "name": getattr(
                            dev_reg.async_get_device(identifiers={(DOMAIN, info.sn)}),
                            "name_by_user",
                            None,
                        ),
                        "string": info.string_number,
                        "position": info.position_in_current_string,
                        "sn": info.sn,
                        "model": info.model,
                        "rated": rated,
                        "power": rt.output_power if rt else None,
                        "voltage": rt.input_voltage if rt else None,
                        "temperature": rt.temperature if rt else None,
                        "status": status.lower() if status else None,
                        "entity": ent_reg.async_get_entity_id(
                            "sensor", DOMAIN, f"{info.sn}_output_power"
                        ),
                    }
                )
    out.sort(key=lambda o: (o["inverter"], o["string"], o["position"] or 0, o["sn"]))
    return out


def _nearest_face(planes: list[dict[str, Any]], found: dict[str, Any]) -> str | None:
    """The face whose orientation is closest to the one learned for a string."""
    az, tilt = found.get("azimuth"), found.get("tilt")
    if az is None or not planes:
        return None

    def dist(p: dict[str, Any]) -> float:
        d = abs(float(p.get("azimuth", 180)) - float(az)) % 360
        return min(d, 360 - d) + 0.5 * abs(float(p.get("tilt", 30)) - float(tilt or 30))

    best = min(planes, key=dist)
    return best["id"] if dist(best) <= 60 else None


def default_layout(
    planes: list[dict[str, Any]],
    opts: list[dict[str, Any]],
    extra: int,
    learned: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One building with every face; each string on the face its learned orientation points
    to, otherwise on the face with the most kWp still free."""
    free = {p["id"]: float(p.get("kwp") or 0) * 1000 for p in planes}
    strings: dict[str, float] = {}
    for o in opts:
        strings[o["key"]] = strings.get(o["key"], 0) + float(o["rated"] or 450)
    assign: dict[str, str] = {}
    for key, w in sorted(strings.items(), key=lambda kv: -kv[1]):
        if not free:
            break
        pid = _nearest_face(planes, (learned or {}).get(key) or {}) or max(
            free, key=lambda k: free[k]
        )
        assign[key] = pid
        free[pid] -= w
    extra_on: dict[str, int] = {}
    if extra and free:
        extra_on[max(free, key=lambda k: free[k])] = extra
    return {
        "buildings": [
            {"id": "b1", "name": "Casa", "planes": [p["id"] for p in planes]}
        ],
        "strings": assign,
        "extra": extra_on,
        "saved": False,
    }


def detected_planes(learned: dict[str, Any]) -> list[dict[str, Any]]:
    """The faces found by grouping the optimizers by their learned orientation."""
    return [
        {
            "id": f["id"],
            "name": f"Fața {i}",
            "azimuth": f["azimuth"],
            "tilt": f["tilt"],
            "kwp": f["kwp"],
            "detected": True,
            "precision": f.get("precision"),
        }
        for i, f in enumerate(learned.get("faces") or [], 1)
    ]


def marked_planes(
    marked: list[dict[str, Any]],
    learned: dict[str, Any],
    wp: int,
    by_string: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The faces marked on the satellite image, with the panels the history puts on each.

    A string put on a face by hand (``by_string``: string key → face id) sends all its panels
    there; they take that face's places and the history shares out only the other panels.
    """
    from .string_orient import assign_marked  # imports this module

    per = learned.get("optimizers") or {}
    ids = {f["id"] for f in marked}
    pinned = {
        sn: by_string[v.get("key")]
        for sn, v in per.items()
        if by_string and by_string.get(v.get("key")) in ids
    }
    left = dict(Counter(pinned.values()))
    rest_faces = [
        {**f, "count": max(0, int(f.get("count") or 0) - left.get(f["id"], 0))}
        for f in marked
    ]
    auto, tilts = assign_marked(
        {sn: v for sn, v in per.items() if sn not in pinned}, rest_faces
    )
    panels = {**auto, **pinned}
    for fid in set(pinned.values()):
        ts = [
            float(per[sn]["tilt"])
            for sn, f in pinned.items()
            if f == fid and per[sn].get("tilt") is not None
        ]
        if ts:
            tilts[fid] = round(sorted(ts)[len(ts) // 2])
    rated = {sn: float(v.get("kwp") or 0) for sn, v in per.items()}
    planes = []
    for f in marked:
        mine = [sn for sn, fid in panels.items() if fid == f["id"]]
        kwp = sum(rated[sn] for sn in mine) or int(f.get("count") or 0) * wp / 1000
        planes.append(
            {
                "id": f["id"],
                "name": f.get("name") or "Față",
                "azimuth": float(f["azimuth"]),
                "tilt": float(
                    f["tilt"] if f.get("tilt") is not None else tilts.get(f["id"], 30)
                ),
                "tilt_given": f.get("tilt") is not None,
                "kwp": round(kwp, 3),
                "count": int(f.get("count") or 0),
                "marked": True,
                "pts": f.get("pts") or [],
            }
        )
    return planes, panels


def detected_layout(
    planes: list[dict[str, Any]], learned: dict[str, Any], extra: int
) -> dict[str, Any]:
    """One building with the detected faces, every panel on the face its history points to."""
    faces = learned.get("faces") or []
    return {
        "buildings": [{"id": "b1", "name": "Casa", "planes": [f["id"] for f in faces]}],
        "strings": {},
        "panels": {sn: f["id"] for f in faces for sn in f["panels"]},
        "hidden": [p["id"] for p in planes if not p.get("detected")],
        "extra": {faces[0]["id"]: extra} if extra and faces else {},
        "saved": False,
    }


def _clean(layout: dict[str, Any], planes: list[dict[str, Any]]) -> dict[str, Any]:
    """Drop faces that no longer exist; a face not on any building (and not hidden) goes on
    the first one."""
    ids = [p["id"] for p in planes]
    hidden = [h for h in layout.get("hidden") or [] if h in ids]
    buildings = [dict(b) for b in layout.get("buildings") or []] or [
        {"id": "b1", "name": "Casa", "planes": []}
    ]
    seen: set[str] = set()
    for b in buildings:
        b["planes"] = [p for p in b.get("planes") or [] if p in ids and p not in seen]
        seen.update(b["planes"])
    buildings[0]["planes"] += [p for p in ids if p not in seen and p not in hidden]
    return {
        "panels": {k: v for k, v in (layout.get("panels") or {}).items() if v in ids},
        "hidden": [h for h in hidden if h not in seen],
        "buildings": buildings,
        "strings": {k: v for k, v in (layout.get("strings") or {}).items() if v in ids},
        "extra": {
            k: int(v) for k, v in (layout.get("extra") or {}).items() if k in ids
        },
        "saved": bool(layout.get("saved", True)),
    }


def _vi(hass: HomeAssistant, s: dict[str, Any]) -> float | None:
    try:
        return round(
            float(hass.states.get(s["v"]).state) * float(hass.states.get(s["i"]).state)
        )
    except AttributeError, TypeError, ValueError:
        return None


TODAY_CACHE_S = 240  # the 5-minute statistics change at most every 5 minutes


def pv_strings(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every PV input of every inverter, with its voltage / current entities."""
    ent_reg = er.async_get(hass)
    out: list[dict[str, Any]] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        for dd in getattr(entry, "runtime_data", None) or []:
            count = getattr(dd.device, "pv_string_count", None)
            inv = str(getattr(dd.device, "serial_number", "") or "")
            if not count or not inv:
                continue
            for i in range(1, int(count) + 1):
                v = ent_reg.async_get_entity_id(
                    "sensor", DOMAIN, f"{inv}_pv_{i:02}_voltage"
                )
                c = ent_reg.async_get_entity_id(
                    "sensor", DOMAIN, f"{inv}_pv_{i:02}_current"
                )
                if v and c:
                    dev = dr.async_get(hass).async_get_device(
                        identifiers={(DOMAIN, inv)}
                    )
                    out.append(
                        {
                            "key": f"{inv}:{i}",
                            "inverter": inv,
                            "inverter_name": (dev.name_by_user or dev.name)
                            if dev
                            else None,
                            "string": i,
                            "v": v,
                            "i": c,
                        }
                    )
    return out


async def today_energy(
    hass: HomeAssistant, opts: list[dict[str, Any]], strings: list[dict[str, Any]]
) -> tuple[dict[str, float], dict[str, float]]:
    """kWh produced today: per optimizer (its power) and per PV input (voltage x current),
    from the recorder's 5-minute statistics since local midnight."""
    import time

    cache = hass.data.setdefault(DOMAIN, {}).setdefault("today_cache", {})
    if cache.get("at", 0) > time.monotonic() - TODAY_CACHE_S:
        return cache["opt"], cache["pv"]
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import (
            statistics_during_period,
        )
    except ImportError:
        return {}, {}
    ids = {o["entity"] for o in opts if o.get("entity")}
    for s in strings:
        ids |= {s["v"], s["i"]}
    if not ids:
        return {}, {}
    start = dt_util.as_utc(dt_util.start_of_local_day())
    try:
        stats = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            start,
            None,
            ids,
            "5minute",
            None,
            {"mean"},
        )
    except Exception:
        return {}, {}

    def means(eid: str) -> dict[Any, float]:
        return {
            r["start"]: float(r["mean"])
            for r in stats.get(eid, [])
            if r.get("mean") is not None
        }

    opt = {}
    for o in opts:
        m = means(o.get("entity") or "")
        if m:
            opt[o["sn"]] = round(sum(max(0.0, w) for w in m.values()) / 12 / 1000, 3)
    pv = {}
    for s in strings:
        v, c = means(s["v"]), means(s["i"])
        both = [max(0.0, v[t] * c[t]) for t in v if t in c]
        if both:
            pv[s["key"]] = round(sum(both) / 12 / 1000, 3)
    cache.update(at=time.monotonic(), opt=opt, pv=pv)
    return opt, pv


async def layout_data(hass: HomeAssistant) -> dict[str, Any]:
    from . import string_orient  # imports this module
    from .roof import roof_data  # roof imports this module

    roof = roof_data(hass) or {"planes": []}
    planes = roof.get("planes") or []
    opts = optimizers(hass)
    extra, wp = without_optimizer(hass)
    so = string_orient.get(hass)
    learned = (so.result if so else {}) or {}
    stored = await _store(hass).async_load()
    marked = (stored or {}).get("marked") or []
    if marked:
        # the string dropdown in the editor puts a whole string on a face by hand
        by_string = (stored or {}).get("strings") or {}
        mp, auto = marked_planes(marked, learned, wp, by_string)
        planes = mp  # the marked faces replace the forecast's and the detected ones
        keys = {sn: v.get("key") for sn, v in (learned.get("optimizers") or {}).items()}
        stored = {
            **stored,
            "panels": {
                sn: f for sn, f in auto.items() if keys.get(sn) not in by_string
            },
        }
    else:
        planes = planes + detected_planes(learned)
    roof = {**roof, "planes": planes}
    if not stored:
        stored = (
            detected_layout(planes, learned, extra)
            if learned.get("faces")
            else default_layout(planes, opts, extra, learned.get("strings"))
        )
    layout = _clean(stored, planes)
    strings = pv_strings(hass)
    today_opt, today_pv = await today_energy(hass, opts, strings)
    with_opt = {o["key"] for o in opts}
    return {
        "roof": roof,
        "layout": layout,
        "optimizers": opts,
        "without_optimizer": extra,
        "panel_wp": wp,
        "string_orient": learned,
        "marked": marked,
        "today": today_opt,
        "pv_strings": [
            {
                "key": s["key"],
                "inverter": s["inverter"],
                "inverter_name": s.get("inverter_name"),
                "string": s["string"],
                "today_kwh": today_pv.get(s["key"]),
                "power": _vi(hass, s),
                "optimizers": s["key"] in with_opt,
            }
            for s in strings
        ],
        "home": {
            "latitude": hass.config.latitude,
            "longitude": hass.config.longitude,
        },
    }


@websocket_api.websocket_command({vol.Required("type"): WS_GET})
@websocket_api.async_response
async def ws_layout(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    data = await layout_data(hass)
    data["admin"] = bool(connection.user and connection.user.is_admin)
    connection.send_result(msg["id"], data)


_NAME = vol.All(str, vol.Length(min=1, max=40))
_ID = vol.All(str, vol.Length(min=1, max=64))


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SAVE,
        vol.Required("buildings"): vol.All(
            [
                {
                    vol.Optional("id"): _ID,
                    vol.Required("name"): _NAME,
                    vol.Required("planes"): [_ID],
                    # where the building stands (clicked on the satellite map): [lat, lon]
                    vol.Optional("pos"): vol.Any(
                        None,
                        vol.All([vol.Coerce(float)], vol.Length(min=2, max=2)),
                    ),
                }
            ],
            vol.Length(min=1, max=20),
        ),
        vol.Optional("strings", default={}): {_ID: _ID},
        vol.Optional("panels", default={}): {_ID: _ID},
        vol.Optional("hidden", default=[]): [_ID],
        vol.Optional("marked", default=[]): vol.All(
            [
                {
                    vol.Required("id"): _ID,
                    vol.Optional("name", default=""): vol.All(str, vol.Length(max=40)),
                    vol.Required("azimuth"): vol.All(
                        vol.Coerce(float), vol.Range(min=0, max=360)
                    ),
                    vol.Optional("tilt"): vol.Any(
                        None, vol.All(vol.Coerce(float), vol.Range(min=0, max=90))
                    ),
                    vol.Required("count"): vol.All(
                        vol.Coerce(int), vol.Range(min=0, max=500)
                    ),
                    vol.Optional("pts", default=[]): vol.All(
                        [vol.All([vol.Coerce(float)], vol.Length(min=2, max=2))],
                        vol.Length(max=3),
                    ),
                }
            ],
            vol.Length(max=20),
        ),
        vol.Optional("extra", default={}): {
            _ID: vol.All(vol.Coerce(int), vol.Range(min=0, max=500))
        },
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_layout_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    buildings = [
        {
            "id": b.get("id") or uuid.uuid4().hex[:8],
            "name": b["name"].strip() or "Casa",
            "planes": b["planes"],
            **({"pos": b["pos"]} if b.get("pos") else {}),
        }
        for b in msg["buildings"]
    ]
    await _store(hass).async_save(
        {
            "buildings": buildings,
            "strings": msg["strings"],
            "panels": msg["panels"],
            "hidden": msg["hidden"],
            "marked": msg["marked"],
            "extra": {k: v for k, v in msg["extra"].items() if v},
            "saved": True,
        }
    )
    connection.send_result(msg["id"], await layout_data(hass))


@callback
def async_register(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get(_DATA_WS):
        websocket_api.async_register_command(hass, ws_layout)
        websocket_api.async_register_command(hass, ws_layout_save)
        data[_DATA_WS] = True
