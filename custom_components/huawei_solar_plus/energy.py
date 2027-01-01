"""Energy dashboard: the built-in production forecast."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant

from . import forecast


async def async_get_solar_forecast(
    hass: HomeAssistant, config_entry_id: str
) -> dict[str, dict[str, float | int]] | None:
    """Hourly P50 forecast (Wh) for the Energy dashboard."""
    coord = forecast.coordinator(hass, config_entry_id)
    fc = coord.data if coord else None
    if fc is None or fc.first is None or fc.last is None:
        return None
    hours: dict[str, float | int] = {}
    cur = fc.first.replace(minute=0, second=0, microsecond=0)
    while cur < fc.last:
        nxt = cur + timedelta(hours=1)
        hours[cur.isoformat()] = round(fc.energy(cur, nxt) * 1000)
        cur = nxt
    return {"wh_hours": hours}
