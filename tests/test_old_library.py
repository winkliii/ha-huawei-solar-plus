"""The original integration's older huawei-solar may be the one loaded in memory."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.huawei_solar_plus import lib
from custom_components.huawei_solar_plus.const import DOMAIN


async def test_waits_for_restart_with_the_old_library(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "1.2.3.4", "port": 502})
    entry.add_to_hass(hass)
    with (
        patch.object(lib, "LIB_OK", False),
        patch("homeassistant.components.persistent_notification.async_create") as note,
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state.name == "SETUP_RETRY"
    assert "Restart Home Assistant" in note.call_args.args[1]
