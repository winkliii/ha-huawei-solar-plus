"""Tests for the switch-over from the original huawei_solar integration."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from huawei_solar import Result, register_names as rn
from pytest_homeassistant.common import MockConfigEntry

from custom_components.huawei_solar_plus.const import DOMAIN
from custom_components.huawei_solar_plus.migration import OLD_DOMAIN

from .conftest import make_config_entry, make_sun2000_device, patch_setup_devices

SERIAL = "HV2210000001"


def _device():
    return make_sun2000_device(
        unit_id=1, registers={rn.DEVICE_STATUS: Result("On-grid", None)}
    )


def _old_entry(*, disabled: bool) -> MockConfigEntry:
    return MockConfigEntry(
        domain=OLD_DOMAIN,
        title="Original",
        unique_id=SERIAL,
        entry_id="old_entry_id",
        data={"host": "192.168.1.100", "port": 502, "slave_ids": [1]},
        disabled_by=ConfigEntryDisabler.USER if disabled else None,
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry):
    entry.add_to_hass(hass)
    with patch_setup_devices(_device()) as mocks:
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return mocks


async def test_refuses_to_poll_while_original_enabled(hass: HomeAssistant) -> None:
    """Never open a second Modbus connection while the original polls."""
    _old_entry(disabled=False).add_to_hass(hass)
    entry = make_config_entry(slave_ids=[1])

    mocks = await _setup(hass, entry)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    mocks["create_tcp_client"].assert_not_called()
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"old_integration_active_{entry.entry_id}"
    )
    assert issue is not None


async def test_other_installation_does_not_block(hass: HomeAssistant) -> None:
    """An original entry for another inverter does not block setup."""
    old = MockConfigEntry(
        domain=OLD_DOMAIN,
        unique_id="OTHER",
        data={"host": "192.168.1.200", "port": 502, "slave_ids": [1]},
    )
    old.add_to_hass(hass)
    entry = make_config_entry(slave_ids=[1])

    await _setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED


async def test_takes_over_entities_of_disabled_original(hass: HomeAssistant) -> None:
    """Entities keep their entity ID and user settings and move to this domain."""
    old = _old_entry(disabled=True)
    old.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    moved = ent_reg.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{SERIAL}_input_power",
        config_entry=old,
        suggested_object_id="inverter_input_power",
    )
    ent_reg.async_update_entity(
        moved.entity_id,
        name="PV acum",
        disabled_by=er.RegistryEntryDisabler.CONFIG_ENTRY,
    )
    by_user = ent_reg.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{SERIAL}_pv_01_voltage",
        config_entry=old,
        suggested_object_id="inverter_pv_1_voltage",
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    # Old unique-ID suffix from before the original's 1.2 migration.
    legacy = ent_reg.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{SERIAL}_charger_temperature_sensor",
        config_entry=old,
        suggested_object_id="charger_charger_temperature",
    )
    entry = make_config_entry(slave_ids=[1])

    await _setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    taken = ent_reg.async_get(moved.entity_id)
    assert taken is not None
    assert taken.entity_id == "sensor.inverter_input_power"
    assert taken.platform == DOMAIN
    assert taken.config_entry_id == entry.entry_id
    assert taken.name == "PV acum"
    # Disabled only because the old entry was disabled: on again.
    assert taken.disabled_by is None
    # Turned off by the user: stays off.
    assert ent_reg.async_get(by_user.entity_id).disabled_by is (
        er.RegistryEntryDisabler.USER
    )
    assert hass.states.get("sensor.inverter_input_power") is not None
    assert (
        ent_reg.async_get(legacy.entity_id).unique_id == f"{SERIAL}_charger_temperature"
    )
    # Nothing left on the original entry, no duplicate "_2" entity.
    assert not er.async_entries_for_config_entry(ent_reg, old.entry_id)
    assert hass.states.get("sensor.inverter_input_power_2") is None
    assert ir.async_get(hass).async_get_issue(
        DOMAIN, f"entities_adopted_{entry.entry_id}"
    )


async def test_restores_entity_ids_after_original_was_deleted(
    hass: HomeAssistant,
) -> None:
    """When the original entry is gone, the old entity IDs come back."""
    old = _old_entry(disabled=True)
    old.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    ent = ent_reg.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{SERIAL}_input_power",
        config_entry=old,
        suggested_object_id="my_custom_pv_power",
    )
    ent_reg.async_remove(ent.entity_id)
    await hass.config_entries.async_remove(old.entry_id)
    await hass.async_block_till_done()
    entry = make_config_entry(slave_ids=[1])

    await _setup(hass, entry)

    restored = ent_reg.async_get("sensor.my_custom_pv_power")
    assert restored is not None
    assert restored.platform == DOMAIN
    assert hass.states.get("sensor.my_custom_pv_power") is not None


async def test_copies_device_area(hass: HomeAssistant) -> None:
    """The area of the original device is copied to ours."""
    old = _old_entry(disabled=True)
    old.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    old_dev = dev_reg.async_get_or_create(
        config_entry_id=old.entry_id, identifiers={(OLD_DOMAIN, SERIAL)}
    )
    from homeassistant.helpers import area_registry as ar

    area = ar.async_get(hass).async_create("Pivnita")
    dev_reg.async_update_device(old_dev.id, area_id=area.id)
    entry = make_config_entry(slave_ids=[1])

    await _setup(hass, entry)

    new_dev = dev_reg.async_get_device_by_identifier((DOMAIN, SERIAL), entry.entry_id)
    assert new_dev is not None
    assert new_dev.area_id == area.id


async def test_adoption_can_be_switched_off(hass: HomeAssistant) -> None:
    """With the option off, nothing is taken over."""
    old = _old_entry(disabled=True)
    old.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    ent = ent_reg.async_get_or_create(
        "sensor", OLD_DOMAIN, f"{SERIAL}_input_power", config_entry=old
    )
    entry = make_config_entry(slave_ids=[1])
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"adopt_entities": False})

    with patch_setup_devices(_device()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert ent_reg.async_get(ent.entity_id).platform == OLD_DOMAIN


async def test_config_flow_aborts_while_original_enabled(hass: HomeAssistant) -> None:
    """The config flow does not even probe the device."""
    _old_entry(disabled=False).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    # First it offers to take the original over; declining it aborts.
    assert result["step_id"] == "import_original"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"import_from": "manual"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "old_integration_active"


async def test_config_flow_takes_over_original(hass: HomeAssistant) -> None:
    """One click: settings copied, original disabled, entities kept and enabled."""
    old = MockConfigEntry(
        domain=OLD_DOMAIN,
        title="EMMA-A02",
        unique_id=SERIAL,
        entry_id="old_entry_id",
        data={
            "host": "192.168.1.100",
            "port": 502,
            "slave_ids": [1],
            "enable_parameter_configuration": True,
            "username": None,
            "password": None,
        },
    )
    old.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    ent = ent_reg.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{SERIAL}_input_power",
        config_entry=old,
        suggested_object_id="inverter_input_power",
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "import_original"

    with patch_setup_devices(_device()):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"import_from": old.entry_id}
        )
        assert result["step_id"] == "optimizers"
        # Nothing is disabled before the last answer.
        assert old.disabled_by is None
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"all_optimizers": False, "panels_without_optimizer": 4}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "EMMA-A02"
    assert result["data"]["host"] == "192.168.1.100"
    assert result["data"]["slave_ids"] == [1]
    assert result["data"]["enable_parameter_configuration"] is True
    assert result["result"].unique_id == SERIAL
    assert result["result"].options["all_optimizers"] is False
    assert result["result"].options["panels_without_optimizer"] == 4
    # The original is disabled, not deleted.
    assert old.disabled_by is ConfigEntryDisabler.USER
    assert hass.config_entries.async_get_entry(old.entry_id) is not None

    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    taken = ent_reg.async_get(ent.entity_id)
    assert taken.entity_id == "sensor.inverter_input_power"
    assert taken.platform == DOMAIN
    assert taken.config_entry_id == entry.entry_id
    assert taken.disabled_by is None
    assert hass.states.get("sensor.inverter_input_power") is not None


async def test_config_flow_no_offer_when_already_taken_over(
    hass: HomeAssistant,
) -> None:
    """An original already taken over is not offered again."""
    _old_entry(disabled=True).add_to_hass(hass)
    make_config_entry(slave_ids=[1], unique_id=SERIAL).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
