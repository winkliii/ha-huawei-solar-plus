"""Tests for the Huawei Solar Plus EV-charger additions."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from huawei_solar import Result, register_names as rn, register_values as rv

from custom_components.huawei_solar_plus.const import (
    CONF_PROBE_CHARGER_CONNECTOR,
    CONF_SLAVE_IDS,
)

from .conftest import (
    make_config_entry,
    make_emma_device,
    make_scharger_device,
    make_smart_ac_gun_device,
    setup_integration,
)

WS = rv.ChargerGunWorkStatus


def _gun(emma, status=WS.STANDBY, total=100.0):
    return make_smart_ac_gun_device(
        unit_id=3,
        primary_device=emma,
        registers={
            rn.CHARGER_GUN_WORK_STATUS: Result(status, None),
            rn.CHARGER_GUN_TOTAL_ENERGY_CHARGED: Result(total, None),
            rn.CHARGER_GUN_OUTPUT_POWER: Result(0.0, None),
        },
    )


def _entity_id(hass: HomeAssistant, domain: str, suffix: str) -> str:
    ids = [s for s in hass.states.async_entity_ids(domain) if s.endswith(suffix)]
    assert len(ids) == 1, ids
    return ids[0]


async def test_connector_is_probed_once_and_remembered(hass: HomeAssistant) -> None:
    """Without the connector in the slave IDs it is found at charger unit + 1."""
    emma = make_emma_device()
    charger = make_scharger_device(unit_id=2, primary_device=emma)
    gun = _gun(emma)
    entry = make_config_entry(unique_id=emma.serial_number, slave_ids=[0, 2])

    await setup_integration(hass, entry, emma, sub_devices={2: charger, 3: gun})

    assert entry.data[CONF_SLAVE_IDS] == [0, 2, 3]
    assert entry.data[CONF_PROBE_CHARGER_CONNECTOR] == [3]
    assert (
        hass.states.get(_entity_id(hass, "binary_sensor", "_vehicle_connected")).state
        == "off"
    )


async def test_connector_probe_failure_is_harmless(hass: HomeAssistant) -> None:
    """When nothing answers at unit + 1 the setup continues without it."""
    from huawei_solar import ReadException

    emma = make_emma_device()
    charger = make_scharger_device(unit_id=2, primary_device=emma)
    entry = make_config_entry(unique_id=emma.serial_number, slave_ids=[0, 2])

    await setup_integration(
        hass, entry, emma, sub_devices={2: charger, 3: ReadException("no")}
    )

    assert entry.state.name == "LOADED"
    assert entry.data[CONF_SLAVE_IDS] == [0, 2]
    assert entry.data[CONF_PROBE_CHARGER_CONNECTOR] == [3]


async def test_session_energy_and_charging(hass: HomeAssistant) -> None:
    """Session energy starts at plug-in and stays after unplugging."""
    emma = make_emma_device()
    charger = make_scharger_device(unit_id=2, primary_device=emma)
    gun = _gun(emma, WS.STANDBY, 100.0)
    entry = make_config_entry(unique_id=emma.serial_number, slave_ids=[0, 2, 3])
    await setup_integration(hass, entry, emma, sub_devices={2: charger, 3: gun})

    coordinator = next(
        d.update_coordinator for d in entry.runtime_data if d.device is gun
    )
    session = _entity_id(hass, "sensor", "_charging_session_energy")
    charging = _entity_id(hass, "binary_sensor", "_charging")
    plugged = _entity_id(hass, "binary_sensor", "_vehicle_connected")

    async def step(status, total):
        await gun.set(rn.CHARGER_GUN_WORK_STATUS, status)
        await gun.set(rn.CHARGER_GUN_TOTAL_ENERGY_CHARGED, total)
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    await step(WS.STANDBY_PLUGGED, 100.0)
    assert hass.states.get(plugged).state == "on"
    assert hass.states.get(charging).state == "off"
    assert float(hass.states.get(session).state) == 0.0

    await step(WS.CHARGING, 104.5)
    assert hass.states.get(charging).state == "on"
    assert float(hass.states.get(session).state) == 4.5

    await step(WS.STANDBY, 106.25)
    assert hass.states.get(plugged).state == "off"
    assert float(hass.states.get(session).state) == 6.25

    # next plug-in starts a new session
    await step(WS.STANDBY_PLUGGED, 106.25)
    assert float(hass.states.get(session).state) == 0.0
