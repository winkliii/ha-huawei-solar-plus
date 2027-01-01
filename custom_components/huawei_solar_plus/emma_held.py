"""Huawei Solar Plus: show which inverter settings the EMMA holds.

When an EMMA manages the installation, some inverter settings are read-only
on the inverter (the FusionSolar app says "set it on the energy manager").
The original integration hides those entities. This diagnostic sensor lists
them, so it is clear why an entity is missing and where to change it.
"""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo

from huawei_solar import SUN2000Device
from huawei_solar.device import sun2000 as _sun2000

from .types import HuaweiSolarEntity

HELD_BY_EMMA = SensorEntityDescription(
    key="settings_held_by_emma",
    translation_key="settings_held_by_emma",
    entity_category=EntityCategory.DIAGNOSTIC,
    icon="mdi:lock-outline",
)


def held_settings(device: SUN2000Device) -> list[str]:
    """Return the register names of the settings the EMMA holds on this inverter."""
    candidates = getattr(_sun2000, "_PARAMETER_LOCK_REGISTER_FLAGS", {})
    return sorted(
        str(name)
        for name in candidates
        if device.is_parameter_held_by_energy_manager(name)
    )


class HeldByEmmaSensor(HuaweiSolarEntity, SensorEntity):
    """Number of inverter settings held by the EMMA; the list is an attribute."""

    _attr_should_poll = False

    def __init__(self, device: SUN2000Device, device_info: DeviceInfo) -> None:
        self.device = device
        self.entity_description = HELD_BY_EMMA
        self._attr_device_info = device_info
        self._attr_unique_id = f"{device.serial_number}_{HELD_BY_EMMA.key}"
        settings = held_settings(device)
        self._attr_native_value = len(settings)
        self._attr_extra_state_attributes = {
            "settings": settings,
            "change_in": "EMMA (FusionSolar app → EMMA → settings)",
        }
