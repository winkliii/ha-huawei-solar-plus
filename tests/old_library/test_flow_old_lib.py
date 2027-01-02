"""Whole take-over flow with huawei-solar 3.2.4 (the original integration's) in memory.

Run by CI on its own (see .github/workflows/tests.yml): the older library first on the path,
without the shared conftest (which needs the newer library).
"""

from unittest.mock import patch

import huawei_solar
import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry


async def test_take_over_with_old_library(
    hass: HomeAssistant, enable_custom_integrations
) -> None:
    if hasattr(huawei_solar, "SmartLoadDevice"):
        pytest.skip("needs the older huawei-solar 3.2.4 first on the path")
    old = MockConfigEntry(
        domain="huawei_solar",
        title="EMMA-A02",
        unique_id="SN1",
        data={"host": "192.168.1.10", "port": 502, "slave_ids": [0]},
    )
    old.add_to_hass(hass)
    with patch("homeassistant.requirements.async_process_requirements"):
        r = await hass.config_entries.flow.async_init(
            "huawei_solar_plus", context={"source": SOURCE_USER}
        )
    assert r["step_id"] == "import_original", r
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"import_from": old.entry_id}
    )
    assert r["step_id"] == "optimizers"
    with patch("homeassistant.components.persistent_notification.async_create") as note:
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"],
            {"all_optimizers": True, "panels_without_optimizer": 0, "panel_wp": 450},
        )
        await hass.async_block_till_done()
    assert r["type"] is FlowResultType.CREATE_ENTRY, r
    assert old.disabled_by is ConfigEntryDisabler.USER
    new = hass.config_entries.async_entries("huawei_solar_plus")[0]
    assert new.data["host"] == "192.168.1.10"
    assert new.state.name == "SETUP_RETRY"
    texts = [c.args[1] for c in note.call_args_list]
    assert any("Restart Home Assistant" in t for t in texts), texts
