"""The "Fotovoltaic" page in the sidebar.

A custom panel (panel_custom) whose web component lives in ``frontend/``. It finds the
entities of this integration by their translation key, so it works on any installation
without a dashboard to configure. It is shown while at least one config entry has the
``show_panel`` option on (the default) and removed when the last one turns it off or unloads.
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_SHOW_PANEL, DOMAIN

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "huawei-solar-plus"
PANEL_COMPONENT = "huawei-solar-plus-panel"
ROOF_CARD = "huawei-solar-plus-roof-card"
PANEL_TITLE = "Fotovoltaic"
PANEL_ICON = "mdi:solar-power"
STATIC_URL = "/huawei_solar_plus_static"
_FRONTEND_DIR = Path(__file__).parent / "frontend"
_DATA_STATIC = "panel_static_registered"
_DATA_SHOWN = "panel_shown"


async def _version(hass: HomeAssistant) -> str:
    """Cache-busting query string: the integration version."""
    try:
        integration = await async_get_integration(hass, DOMAIN)
    except Exception:
        return "0"
    return str(integration.version or "0")


def wants_panel(hass: HomeAssistant) -> bool:
    """Whether any loaded-or-loading entry wants the page."""
    return any(
        entry.options.get(CONF_SHOW_PANEL, True) and entry.disabled_by is None
        for entry in hass.config_entries.async_entries(DOMAIN)
    )


async def async_update_panel(hass: HomeAssistant) -> None:
    """Show or hide the page according to the entries' options."""
    data = hass.data.setdefault(DOMAIN, {})
    # The frontend is not loaded in some setups (and in tests): no page then.
    if "frontend" not in hass.config.components or hass.http is None:
        return

    if not data.get(_DATA_STATIC):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(_FRONTEND_DIR), cache_headers=False)]
        )
        # the roof card also works on any dashboard: type: custom:huawei-solar-plus-roof-card
        frontend.add_extra_js_url(
            hass, f"{STATIC_URL}/{ROOF_CARD}.js?v={await _version(hass)}"
        )
        data[_DATA_STATIC] = True

    if not wants_panel(hass):
        if data.pop(_DATA_SHOWN, False):
            frontend.async_remove_panel(hass, PANEL_URL_PATH)
        return

    if data.get(_DATA_SHOWN):
        return

    try:
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            sidebar_title=PANEL_TITLE,
            sidebar_icon=PANEL_ICON,
            module_url=f"{STATIC_URL}/{PANEL_COMPONENT}.js?v={await _version(hass)}",
            require_admin=False,
            config={},
        )
    except ValueError as err:
        # Another panel already uses this URL.
        _LOGGER.warning("Could not add the Fotovoltaic page: %s", err)
        return
    data[_DATA_SHOWN] = True
