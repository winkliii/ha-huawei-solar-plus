"""Tests for the Fotovoltaic page in the sidebar."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant

from custom_components.huawei_solar_plus import panel
from custom_components.huawei_solar_plus.const import CONF_SHOW_PANEL

from .conftest import make_config_entry


def _with_frontend(hass: HomeAssistant):
    hass.config.components.add("frontend")
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()


async def test_panel_shown_by_default_and_removed_when_off(hass: HomeAssistant) -> None:
    """The page appears with the default options and goes away when turned off."""
    _with_frontend(hass)
    entry = make_config_entry(slave_ids=[1])
    entry.add_to_hass(hass)

    with (
        patch.object(panel.panel_custom, "async_register_panel", AsyncMock()) as reg,
        patch.object(panel.frontend, "async_remove_panel") as rem,
        patch.object(panel.frontend, "add_extra_js_url") as extra,
    ):
        await panel.async_update_panel(hass)
        await panel.async_update_panel(hass)  # idempotent
        reg.assert_awaited_once()
        kwargs = reg.await_args.kwargs
        assert kwargs["frontend_url_path"] == panel.PANEL_URL_PATH
        assert kwargs["webcomponent_name"] == panel.PANEL_COMPONENT
        assert kwargs["module_url"].startswith(panel.STATIC_URL + "/")
        hass.http.async_register_static_paths.assert_awaited_once()
        extra.assert_called_once()
        assert panel.ROOF_CARD in extra.call_args.args[1]

        hass.config_entries.async_update_entry(entry, options={CONF_SHOW_PANEL: False})
        await panel.async_update_panel(hass)
        rem.assert_called_once_with(hass, panel.PANEL_URL_PATH)


async def test_no_panel_without_frontend(hass: HomeAssistant) -> None:
    """Without the frontend (e.g. headless setups) nothing is registered."""
    make_config_entry(slave_ids=[1]).add_to_hass(hass)
    with patch.object(panel.panel_custom, "async_register_panel", AsyncMock()) as reg:
        await panel.async_update_panel(hass)
    reg.assert_not_awaited()


def test_roof_card_script_is_shipped() -> None:
    from pathlib import Path

    f = Path(panel.__file__).parent / "frontend" / f"{panel.ROOF_CARD}.js"
    assert "customElements.define" in f.read_text(encoding="utf-8")


def test_panel_script_is_shipped() -> None:
    """The web component file exists where the static path points."""
    assert (panel._FRONTEND_DIR / f"{panel.PANEL_COMPONENT}.js").is_file()


async def test_forecast_issue_only_without_forecast(hass: HomeAssistant) -> None:
    """No forecast integration: a repair issue; one installed: nothing to install."""
    from homeassistant.helpers import issue_registry as ir
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.huawei_solar_plus import forecast
    from custom_components.huawei_solar_plus.const import DOMAIN

    assert forecast.check_forecast(hass) == []
    assert ir.async_get(hass).async_get_issue(DOMAIN, forecast.ISSUE_NO_FORECAST)

    MockConfigEntry(domain="solar_forecast_free").add_to_hass(hass)
    MockConfigEntry(domain="solcast_solar").add_to_hass(hass)
    assert forecast.check_forecast(hass) == ["solar_forecast_free", "solcast_solar"]
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, forecast.ISSUE_NO_FORECAST) is None
    )


async def test_charger_hint_only_without_emma(hass: HomeAssistant) -> None:
    """SDongle / inverter only: one note that the EV charger needs an EMMA."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    from huawei_solar import EMMADevice, SDongleDevice
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.huawei_solar_plus import hints

    entry = MockConfigEntry(domain="huawei_solar_plus")
    entry.add_to_hass(hass)
    emma = [SimpleNamespace(device=MagicMock(spec=EMMADevice))]
    dongle = [SimpleNamespace(device=MagicMock(spec=SDongleDevice))]
    target = (
        "custom_components.huawei_solar_plus.hints.persistent_notification.async_create"
    )
    with patch(target) as note:
        await hints.async_charger_hint(hass, entry, emma)
        assert not note.called
        await hints.async_charger_hint(hass, entry, dongle)
        assert "EMMA" in note.call_args.args[1]
        await hints.async_charger_hint(hass, entry, dongle)  # only once
        assert note.call_count == 1
