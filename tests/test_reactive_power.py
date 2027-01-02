"""Tests for the Huawei Solar Plus reactive power settings."""

from __future__ import annotations

import pytest
from homeassistant.components.number import (
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from huawei_solar import Result, register_names as rn, register_values as rv

from custom_components.huawei_solar_plus.const import DOMAIN

from .conftest import (
    as_mock,
    make_config_entry,
    make_sun2000_device,
    patch_setup_devices,
)

REGS = {
    rn.POWER_FACTOR_2: Result(1.0, None),
    rn.REACTIVE_POWER_COMPENSATION: Result(0.0, None),
    rn.Q_U_CHARACTERISTIC_CURVE_MODEL: Result(0, None),
}


async def _setup(hass: HomeAssistant, *, allow: bool, held=None):
    inverter = make_sun2000_device(
        registers=dict(REGS),
        parameters_held_by_energy_manager=held,
    )
    entry = make_config_entry(enable_parameter_configuration=True)
    entry.add_to_hass(hass)
    if allow:
        hass.config_entries.async_update_entry(
            entry, options={"allow_reactive_power_write": True}
        )
    with patch_setup_devices(inverter):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, inverter


def _number_id(hass: HomeAssistant, serial: str, register: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        NUMBER_DOMAIN, DOMAIN, f"{serial}_{register}_write"
    )


async def test_read_only_by_default(hass: HomeAssistant) -> None:
    """Without the option there is a read-only sensor and no writable number."""
    _entry, inverter = await _setup(hass, allow=False)
    reg = er.async_get(hass)

    sensor_id = reg.async_get_entity_id(
        "sensor", DOMAIN, f"{inverter.serial_number}_{rn.POWER_FACTOR_2}"
    )
    assert sensor_id is not None
    assert float(hass.states.get(sensor_id).state) == 1.0
    assert _number_id(hass, inverter.serial_number, rn.POWER_FACTOR_2) is None
    # grid code never writable
    assert _number_id(hass, inverter.serial_number, rn.GRID_CODE) is None


async def test_write_with_option_and_overwrite_detection(hass: HomeAssistant) -> None:
    """With the option: write, then a later different value raises a repair issue once."""
    entry, inverter = await _setup(hass, allow=True)
    number_id = _number_id(hass, inverter.serial_number, rn.POWER_FACTOR_2)
    assert number_id is not None

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: number_id, ATTR_VALUE: 0.95},
        blocking=True,
    )
    await hass.async_block_till_done()
    as_mock(inverter.set).assert_awaited_with(rn.POWER_FACTOR_2, 0.95)
    assert hass.states.get(number_id).attributes["last_written"] == 0.95

    # something else (the EMMA) puts it back to 1.0
    await inverter.set(rn.POWER_FACTOR_2, 1.0)
    coordinator = entry.runtime_data[0].configuration_update_coordinator
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    issues = [
        i
        for (domain, issue_id), i in ir.async_get(hass).issues.items()
        if domain == DOMAIN and issue_id.startswith("reactive_overwritten_")
    ]
    assert len(issues) == 1
    state = hass.states.get(number_id)
    assert state.attributes["overwritten_to"] == 1.0
    # no automatic re-write
    writes = [c for c in as_mock(inverter.set).await_args_list if c.args[1] == 0.95]
    assert len(writes) == 1


async def test_invalid_power_factor_rejected(hass: HomeAssistant) -> None:
    """A power factor between -0.8 and 0.8 is refused before writing."""
    _entry, inverter = await _setup(hass, allow=True)
    number_id = _number_id(hass, inverter.serial_number, rn.POWER_FACTOR_2)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            NUMBER_DOMAIN,
            SERVICE_SET_VALUE,
            {ATTR_ENTITY_ID: number_id, ATTR_VALUE: 0.5},
            blocking=True,
        )
    as_mock(inverter.set).assert_not_called()


async def test_held_by_emma_stays_read_only(hass: HomeAssistant) -> None:
    """When the inverter says the EMMA holds the power factor, writing fails."""
    _entry, inverter = await _setup(
        hass, allow=True, held=rv.ParameterLockFlags.POWER_FACTOR
    )
    number_id = _number_id(hass, inverter.serial_number, rn.POWER_FACTOR_2)

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            NUMBER_DOMAIN,
            SERVICE_SET_VALUE,
            {ATTR_ENTITY_ID: number_id, ATTR_VALUE: 0.95},
            blocking=True,
        )
    as_mock(inverter.set).assert_not_called()
    assert hass.states.get(number_id).attributes["controlled_by"] == "EMMA"


async def test_options_flow(hass: HomeAssistant) -> None:
    """The option is off by default and can be turned on."""
    entry, _inverter = await _setup(hass, allow=False)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    with patch_setup_devices(make_sun2000_device(registers=dict(REGS))):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"adopt_entities": True, "allow_reactive_power_write": True},
        )
        await hass.async_block_till_done()
    assert entry.options["allow_reactive_power_write"] is True


def test_dangerous_settings_never_writable() -> None:
    """Grid code, AFCI and factory reset: no entity description, no service."""
    import dataclasses

    from custom_components.huawei_solar_plus import number, select, switch
    from custom_components.huawei_solar_plus.const import SERVICES
    from custom_components.huawei_solar_plus.reactive_power import REACTIVE_WRITABLE

    keys: set[str] = set(REACTIVE_WRITABLE)
    for module in (number, select, switch):
        for value in vars(module).values():
            items = value if isinstance(value, tuple) else (value,)
            for item in items:
                if dataclasses.is_dataclass(item) and hasattr(item, "key"):
                    keys.add(str(item.key))
    forbidden = ("grid_code", "afci", "factory", "arc_fault", "reset_to_default")
    assert not [k for k in keys if any(f in k for f in forbidden)]
    assert not [s for s in SERVICES if any(f in s for f in forbidden)]


def test_q_u_curve_decode() -> None:
    """The 21-register block at 40154 gives the points (U/Un gain 10, Q/S gain 1000)."""
    from custom_components.huawei_solar_plus import qu_curve

    reg = qu_curve.QUCurveRegister(40154)
    raw = (6, 950, 300, 980, 150, 1000, 0, 1065, -300, 1075, -450, 1085, -500) + (
        0,
        0,
    ) * 4
    v = reg.decode(raw).value
    assert v["count"] == 6
    assert v["points"][0] == (95.0, 0.3) and v["points"][5] == (108.5, -0.5)
    assert qu_curve.point(3, 1)(v) == -0.3 and qu_curve.point(6, 0)(v) is None
    assert qu_curve.count(v) == 6 and reg.decode((0,) + (0,) * 20).value is None
    assert qu_curve.REGISTERS[qu_curve.Q_U_CURVE].length == 21
