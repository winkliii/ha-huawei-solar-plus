"""Huawei Solar Plus: derived EV-charger entities (not in the original integration).

The SCharger connector (SmartAcGun) reports a work status and a lifetime energy
counter. From those we derive:

* ``binary_sensor.<connector>_vehicle_connected`` - a cable / vehicle is plugged in
* ``binary_sensor.<connector>_charging`` - energy is flowing to the vehicle
* ``sensor.<connector>_charging_session_energy`` - kWh charged since the vehicle
  was plugged in (kept after unplugging, until the next plug-in)

Nothing is written to the charger.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import callback
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.util import dt as dt_util
from huawei_solar import register_names as rn, register_values as rv

from .types import HuaweiSolarCoordinatorEntity
from .update_coordinator import HuaweiSolarUpdateCoordinator

WS = rv.ChargerGunWorkStatus

# Statuses in which no vehicle is connected (or the state is not meaningful).
NOT_CONNECTED_STATUSES = frozenset({WS.STANDBY, WS.UPGRADING})
CHARGING_STATUSES = frozenset(
    {WS.CHARGING, WS.CHARGING_STARTING, WS.GREEN_POWER_CHARGING}
)

SESSION_REGISTERS = [rn.CHARGER_GUN_WORK_STATUS, rn.CHARGER_GUN_TOTAL_ENERGY_CHARGED]

VEHICLE_CONNECTED = BinarySensorEntityDescription(
    key="charger_vehicle_connected",
    translation_key="charger_vehicle_connected",
    device_class=BinarySensorDeviceClass.PLUG,
)
CHARGING = BinarySensorEntityDescription(
    key="charger_charging",
    translation_key="charger_charging",
    device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
)
SESSION_ENERGY = SensorEntityDescription(
    key="charger_session_energy",
    translation_key="charger_session_energy",
    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    device_class=SensorDeviceClass.ENERGY,
    state_class=SensorStateClass.TOTAL,
    suggested_display_precision=2,
)


def _status(coordinator: HuaweiSolarUpdateCoordinator) -> WS | None:
    data = coordinator.data or {}
    result = data.get(rn.CHARGER_GUN_WORK_STATUS)
    if result is None:
        return None
    try:
        return WS(result.value)
    except ValueError:
        return None


class _SessionEntity(HuaweiSolarCoordinatorEntity):
    def __init__(
        self,
        coordinator: HuaweiSolarUpdateCoordinator,
        description: Any,
        device_info: DeviceInfo | ChildDeviceInfo,
    ) -> None:
        super().__init__(coordinator, {"register_names": list(SESSION_REGISTERS)})
        self.entity_description = description
        self._attr_device_info = device_info
        self._attr_unique_id = f"{coordinator.device.serial_number}_{description.key}"


class ChargerBinarySensor(_SessionEntity, BinarySensorEntity):
    """Vehicle connected / charging, from the connector work status."""

    @callback
    @override
    def _async_update_attrs(self) -> None:
        status = _status(self.coordinator)
        if status is None:
            self._attr_available = False
            self._attr_is_on = None
            return
        self._attr_available = True
        if self.entity_description.key == CHARGING.key:
            self._attr_is_on = status in CHARGING_STATUSES
        else:
            self._attr_is_on = status not in NOT_CONNECTED_STATUSES
        self._attr_extra_state_attributes = {"work_status": status.name.lower()}


class ChargerSessionEnergySensor(_SessionEntity, RestoreSensor):
    """kWh charged since the vehicle was plugged in."""

    _start_energy: float | None = None
    _session_start: datetime | None = None
    _connected: bool | None = None

    @override
    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None:
            start = last.attributes.get("start_energy")
            if isinstance(start, (int, float)):
                self._start_energy = float(start)
            if started := last.attributes.get("session_start"):
                self._session_start = dt_util.parse_datetime(str(started))
            self._connected = last.attributes.get("vehicle_connected")
        if (last_sensor := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = last_sensor.native_value
        await super().async_added_to_hass()

    @callback
    @override
    def _async_update_attrs(self) -> None:
        status = _status(self.coordinator)
        data = self.coordinator.data or {}
        total_result = data.get(rn.CHARGER_GUN_TOTAL_ENERGY_CHARGED)
        if status is None or total_result is None or total_result.value is None:
            self._attr_available = False
            return
        total = float(total_result.value)
        connected = status not in NOT_CONNECTED_STATUSES

        if connected and (self._connected is False or self._start_energy is None):
            # a new plug-in: start a new session
            self._start_energy = total
            self._session_start = dt_util.utcnow()
        if self._start_energy is not None and total < self._start_energy:
            # counter reset (e.g. replaced connector)
            self._start_energy = total
        self._connected = connected

        self._attr_available = True
        if self._start_energy is not None:
            self._attr_native_value = round(total - self._start_energy, 3)
        self._attr_extra_state_attributes = {
            "start_energy": self._start_energy,
            "session_start": self._session_start.isoformat()
            if self._session_start
            else None,
            "vehicle_connected": connected,
            "work_status": status.name.lower(),
        }
