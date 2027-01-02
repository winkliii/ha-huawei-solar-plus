"""The roof card of the Fotovoltaic page: the panel planes and how sure their orientation is.

From the built-in forecast when it runs, otherwise from Dynamic Battery (its planes and its
own orientation guess), read over the websocket command ``huawei_solar_plus/roof``.
"""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import forecast, layout
from .const import DOMAIN
from .prognoza.precision import precision

WS_TYPE = f"{DOMAIN}/roof"
_DATA_WS = "roof_ws_registered"


@callback
def roof_data(hass: HomeAssistant) -> dict[str, Any] | None:
    for coord in hass.data.get(forecast.DATA_KEY, {}).values():
        data = coord.roof()
        for i, p in enumerate(data.get("planes") or []):
            p.setdefault("id", f"p{i}")
        return data
    for entry in hass.config_entries.async_entries("solar_forecast_free"):
        coord = getattr(entry, "runtime_data", None)
        if coord is None or not hasattr(coord, "orientation"):
            continue
        return _dynamic_battery(entry, coord)
    return None


def _dynamic_battery(entry: Any, coord: Any) -> dict[str, Any]:
    res = coord.orientation() or {}
    found = res.get("planes") or []
    by_sub = {p.get("subentry_id"): p for p in found if p.get("subentry_id")}
    planes = []
    for i, sub in enumerate(
        s for s in entry.subentries.values() if s.subentry_type == "plane"
    ):
        guess = by_sub.get(sub.subentry_id) or (
            found[i] if i < len(found) and not by_sub else {}
        )
        planes.append(
            {
                "id": sub.subentry_id,
                "name": re.sub(r"\s*\(.*\)\s*$", "", sub.title) or sub.title,
                "azimuth": float(sub.data.get("azimuth", 180)),
                "tilt": float(sub.data.get("tilt", 30)),
                "kwp": float(sub.data.get("kwp", 0)),
                "azimuth_pm": guess.get("azimuth_pm"),
                "azimuth_found": guess.get("azimuth"),
                "tilt_found": guess.get("tilt"),
            }
        )
    return {
        "source": "dynamic_battery",
        "learned": bool(found),
        "planes": planes,
        "kwp": round(sum(p["kwp"] for p in planes), 2),
        "precision": precision(res) if found else None,
        "clear_days": len(res.get("clear_days") or []),
        "partly_clear_days": len(res.get("partly_clear_days") or []),
        "needed_days": 3,
        "shaded_hours": res.get("shaded_hours") or [],
        "checked": res.get("at"),
        "reason": res.get("reason"),
    }


@websocket_api.websocket_command({vol.Required("type"): WS_TYPE})
@callback
def ws_roof(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    connection.send_result(msg["id"], roof_data(hass))


@callback
def async_register(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get(_DATA_WS):
        websocket_api.async_register_command(hass, ws_roof)
        data[_DATA_WS] = True
    layout.async_register(hass)
    if getattr(hass, "http", None) is not None:
        from . import ortho

        ortho.async_register(hass)
