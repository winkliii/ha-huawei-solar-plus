"""Production forecast: the one already installed, or the built-in one.

When Dynamic Battery, Solcast, Forecast.Solar or Open-Meteo Solar Forecast is set
up, nothing needs installing: the Fotovoltaic page uses it and Huawei Solar Plus
says so once. Without any, the built-in forecast starts (Open-Meteo, free, no
account): it reads the panels and the inverter from the Huawei devices and learns
the correction factor and the panel orientation from the real production.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import CONF_FORECAST, DOMAIN, FORECAST_AUTO, FORECAST_OFF, FORECAST_ON

if TYPE_CHECKING:
    from .prognoza.coordinator import ForecastCoordinator

# In order of preference (the page uses the first one found).
FORECAST_DOMAINS = {
    "solar_forecast_free": "Dynamic Battery",
    "solcast_solar": "Solcast",
    "forecast_solar": "Forecast.Solar",
    "open_meteo_solar_forecast": "Open-Meteo Solar Forecast",
}
ISSUE_NO_FORECAST = "no_forecast"
DATA_KEY = f"{DOMAIN}_forecast"
DYNAMIC_BATTERY_URL = (
    "https://my.home-assistant.io/redirect/hacs_repository/"
    "?owner=winkliii&repository=DynamicBattery&category=integration"
)


@callback
def installed_forecasts(hass: HomeAssistant) -> list[str]:
    """Other forecast integrations with at least one enabled config entry."""
    return [
        domain
        for domain in FORECAST_DOMAINS
        if any(e.disabled_by is None for e in hass.config_entries.async_entries(domain))
    ]


@callback
def coordinator(hass: HomeAssistant, entry_id: str) -> ForecastCoordinator | None:
    return hass.data.get(DATA_KEY, {}).get(entry_id)


@callback
def wanted(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Does this entry run the built-in forecast? (only one entry does)."""
    mode = entry.options.get(CONF_FORECAST, FORECAST_AUTO)
    if mode == FORECAST_OFF or (mode == FORECAST_AUTO and installed_forecasts(hass)):
        return False
    running = hass.data.get(DATA_KEY, {})
    return not running or entry.entry_id in running


async def async_start(
    hass: HomeAssistant, entry: ConfigEntry
) -> ForecastCoordinator | None:
    """Create the built-in forecast when it is wanted (the first data comes in the background)."""
    if not wanted(hass, entry):
        return None
    from .prognoza.coordinator import ForecastCoordinator

    coord = ForecastCoordinator(hass, entry)
    hass.data.setdefault(DATA_KEY, {})[entry.entry_id] = coord
    entry.async_create_background_task(
        hass, coord.async_refresh(), f"{DOMAIN} forecast first"
    )
    return coord


async def async_stop(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if coord := hass.data.get(DATA_KEY, {}).pop(entry.entry_id, None):
        await coord.async_shutdown()


@callback
def check_forecast(hass: HomeAssistant) -> list[str]:
    """Raise the repair issue only when there is no forecast at all; return the others."""
    found = installed_forecasts(hass)
    if found or hass.data.get(DATA_KEY):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NO_FORECAST)
    else:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_NO_FORECAST,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            learn_more_url=DYNAMIC_BATTERY_URL,
            translation_key=ISSUE_NO_FORECAST,
        )
    return found


async def async_announce(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Once per entry (at install): say which forecast the page uses."""
    store: Store[dict[str, bool]] = Store(hass, 1, f"{DOMAIN}.forecast_announced")
    done = await store.async_load() or {}
    if done.get(entry.entry_id):
        return
    ro = (hass.config.language or "").startswith("ro")
    others = [FORECAST_DOMAINS[d] for d in installed_forecasts(hass)]
    coord = coordinator(hass, entry.entry_id)
    if others:
        names = ", ".join(others)
        msg = (
            f"Prognoza de producție: ai deja {names}, deci nu e nevoie de prognoza inclusă. "
            "Pagina Fotovoltaic o folosește pe a ta."
            if ro
            else f"Production forecast: you already have {names}, so the built-in forecast is not "
            "needed. The Fotovoltaic page uses yours."
        )
    elif coord is not None:
        from .prognoza.coordinator import detect_system

        sysinfo = detect_system(hass)
        src = {
            "optimizers": f"{sysinfo['optimizers']} optimizatoare"
            if ro
            else f"{sysinfo['optimizers']} optimizers",
            "inverter": "puterea invertorului" if ro else "the inverter power",
            "default": "valoare implicită" if ro else "a default value",
        }[sysinfo["kwp_source"]]
        msg = (
            "Prognoza de producție inclusă a pornit (Open-Meteo, gratuită, fără cont). "
            f"Panouri: {sysinfo['kwp']} kWp (din {src}). Învață singură din producția ta "
            "factorul de corecție și orientarea panourilor.\n\n"
            "**Detecția automată a orientării se face în decursul mai multor zile însorite** "
            "(cel puțin 3 zile senine din ultimele 14). Până atunci prognoza socotește panourile "
            "spre sud, la 30°, iar factorul de corecție se potrivește după primele 3 zile. "
            "Primești o notificare când orientarea e învățată."
            if ro
            else "The built-in production forecast has started (Open-Meteo, free, no account). "
            f"Panels: {sysinfo['kwp']} kWp (from {src}). It learns the correction factor and the "
            "panel orientation from your production by itself.\n\n"
            "**The automatic orientation detection takes several sunny days** (at least 3 clear "
            "days out of the last 14). Until then the forecast assumes panels facing south at 30°, "
            "and the correction factor settles after the first 3 days. You get a notification "
            "when the orientation is learned."
        )
    else:
        return
    persistent_notification.async_create(
        hass, msg, title="Huawei Solar Plus", notification_id=f"{DOMAIN}_forecast"
    )
    done[entry.entry_id] = True
    await store.async_save(done)


__all__ = ["FORECAST_ON"]
