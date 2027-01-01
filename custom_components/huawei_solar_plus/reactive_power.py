"""Huawei Solar Plus: reactive power (Q, cos phi, Q-U curve) - read-only by default.

Why: injecting inductive reactive power lowers the voltage at the grid
connection point, which can keep an inverter from derating on overvoltage.

Safety rules implemented here:

* All settings are shown read-only (configuration sensors).
* Writing is only possible when the user enables the option
  "Allow changing reactive power" in the integration options (off by default).
  The grid operator's connection rules may require specific values.
* The inverter reports (register 30298) whether the EMMA holds the power factor
  and Q/S settings. Those stay read-only (see types.HuaweiSolarEntity).
* After a write the value is read back. If it later changes to something else
  (e.g. the EMMA overwrote it), a repair issue is raised. The write is NOT
  repeated automatically: that would fight the EMMA and wear the flash.
* Grid code is shown read-only (diagnostic). Grid code, AFCI and factory reset
  are never writable from this integration.

The EMMA has no Modbus registers of its own for reactive power (checked in the
huawei-solar library register map and the EMMA user manual, issue 10,
2025-07-25), so there is no "write it on the EMMA" route.
The curve *points* (40133 cos phi-P, 40175 PF-U, 40354 Q-P, Q-U points) are not
defined in the huawei-solar library yet; only the Q-U curve model and its
trigger / exit thresholds are.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.number import NumberMode
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from huawei_solar import register_names as rn, register_values as rv

from .const import DOMAIN
from .sensor_descriptions.types import HuaweiSolarSensorEntityDescription

_LOGGER = logging.getLogger(__name__)

ISSUE_OVERWRITTEN = "reactive_overwritten"


def _grid_code_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, tuple | list) and value:
        return str(value[0])
    return str(value)


# Read-only view of the reactive power settings of a SUN2000 inverter.
# Sorted by register address (batch reads).
REACTIVE_SENSOR_DESCRIPTIONS: tuple[HuaweiSolarSensorEntityDescription, ...] = (
    HuaweiSolarSensorEntityDescription(
        key=rn.Q_U_CHARACTERISTIC_CURVE_MODEL,
        icon="mdi:chart-bell-curve",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.Q_U_SCHEDULING_TRIGGER_POWER_PERCENTAGE,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.POWER_FACTOR_2,
        device_class=SensorDeviceClass.POWER_FACTOR,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.REACTIVE_POWER_COMPENSATION,
        icon="mdi:sine-wave",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.REACTIVE_POWER_ADJUSTMENT_TIME,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.REACTIVE_POWER_COMPENSATION_AT_NIGHT,
        icon="mdi:weather-night",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.CHARACTERISTIC_CURVE_REACTIVE_POWER_ADJUSTMENT_TIME,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.Q_U_SCHEDULING_EXIT_POWER_PERCENTAGE,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.GRID_CODE,
        icon="mdi:transmission-tower",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_conversion_function=_grid_code_text,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.REACTIVE_POWER_CONTROL_MODE,
        device_class=SensorDeviceClass.ENUM,
        options=[m.name.lower() for m in rv.ReactivePowerControlMode],
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    HuaweiSolarSensorEntityDescription(
        key=rn.REACTIVE_POWER_TARGET_POWER_FACTOR,
        device_class=SensorDeviceClass.POWER_FACTOR,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

# Registers that can be written when the user enables the option.
# (register, min, max, step, unit)
REACTIVE_WRITABLE: dict[rn.RegisterName, tuple[float, float, float, str | None]] = {
    rn.POWER_FACTOR_2: (-1.0, 1.0, 0.001, None),
    rn.REACTIVE_POWER_COMPENSATION: (-1.0, 1.0, 0.001, None),
    rn.REACTIVE_POWER_ADJUSTMENT_TIME: (1, 120, 1, UnitOfTime.SECONDS),
    rn.Q_U_SCHEDULING_TRIGGER_POWER_PERCENTAGE: (0, 100, 1, PERCENTAGE),
    rn.Q_U_SCHEDULING_EXIT_POWER_PERCENTAGE: (0, 100, 1, PERCENTAGE),
}

# Never writable, in any form.
FORBIDDEN_REGISTERS = frozenset({rn.GRID_CODE})


def validate_reactive_value(register: rn.RegisterName, value: float) -> None:
    """Reject values the inverter would refuse or that make no sense."""
    if register == rn.POWER_FACTOR_2 and 0 < abs(value) < 0.8:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_power_factor",
        )


def make_number_descriptions() -> list[Any]:
    """Number descriptions for the writable reactive power registers."""
    from .number import HuaweiSolarNumberEntityDescription

    return [
        HuaweiSolarNumberEntityDescription(
            key=register,
            translation_key=f"{register}_write",
            native_min_value=minimum,
            native_max_value=maximum,
            native_step=step,
            native_unit_of_measurement=unit,
            mode=NumberMode.BOX,
            entity_category=EntityCategory.CONFIG,
            icon="mdi:sine-wave",
        )
        for register, (minimum, maximum, step, unit) in REACTIVE_WRITABLE.items()
    ]


class OverwriteWatch:
    """Remember what we wrote; report once when something else changes it."""

    def __init__(self, tolerance: float) -> None:
        self.tolerance = tolerance
        self.written: float | None = None
        self.overwritten_by: float | None = None

    def wrote(self, value: float) -> None:
        self.written = value
        self.overwritten_by = None

    @callback
    def check(self, hass, issue_id: str, name: str, current: Any) -> None:
        if self.written is None or current is None:
            return
        try:
            differs = abs(float(current) - self.written) > self.tolerance
        except TypeError, ValueError:
            return
        if not differs:
            return
        _LOGGER.warning(
            "%s was set to %s but now reads %s: something else (probably the EMMA) "
            "changed it. Not writing it again automatically",
            name,
            self.written,
            current,
        )
        self.overwritten_by = float(current)
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_OVERWRITTEN,
            translation_placeholders={
                "name": name,
                "written": str(self.written),
                "current": str(current),
            },
        )
        # stop watching: never fight the EMMA in a loop
        self.written = None


def raise_write_not_allowed() -> None:
    """Writing without the option turned on."""
    raise HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="reactive_write_disabled",
    )
