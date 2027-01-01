"""Huawei Solar Plus binary sensors (EV charger connector)."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from huawei_solar import SmartAcGunDevice

from .charger_session import CHARGING, VEHICLE_CONNECTED, ChargerBinarySensor
from .types import HuaweiSolarConfigEntry, HuaweiSolarDeviceData

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HuaweiSolarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    device_datas: list[HuaweiSolarDeviceData] = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    for ucs in device_datas:
        if isinstance(ucs.device, SmartAcGunDevice):
            entities.extend(
                ChargerBinarySensor(ucs.update_coordinator, desc, ucs.device_info)
                for desc in (VEHICLE_CONNECTED, CHARGING)
            )
    async_add_entities(entities)
