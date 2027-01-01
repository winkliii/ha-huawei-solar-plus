"""Sensors of the built-in forecast (the same names as Dynamic Battery / Solcast use)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from .coordinator import ForecastCoordinator
from .engine import Forecast


def _day(offset: int) -> tuple[datetime, datetime]:
    start = dt_util.start_of_local_day(dt_util.now().date() + timedelta(days=offset))
    return dt_util.as_utc(start), dt_util.as_utc(start + timedelta(days=1))


def _hour(offset: int) -> tuple[datetime, datetime]:
    h = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(
        hours=offset
    )
    return h, h + timedelta(hours=1)


def _energy_day(offset: int) -> Callable[[Forecast], float]:
    return lambda f: round(f.energy(*_day(offset)), 3)


def _day_attrs(offset: int) -> Callable[[Forecast], dict[str, Any]]:
    def attrs(f: Forecast) -> dict[str, Any]:
        s, e = _day(offset)
        return {
            "estimate": round(f.energy(s, e), 3),
            "estimate10": round(f.energy(s, e, "p10"), 3),
            "estimate90": round(f.energy(s, e, "p90"), 3),
            "detailedForecast": f.blocks(s, e, timedelta(minutes=30)),
        }

    return attrs


def _peak(f: Forecast) -> tuple[datetime, float] | None:
    return f.peak(*_day(0))


@dataclass(frozen=True, kw_only=True)
class ForecastSensorDescription(SensorEntityDescription):
    """How one value is taken from the forecast."""

    value: Callable[[Forecast], Any]
    attrs: Callable[[Forecast], dict[str, Any]] | None = None


DESCRIPTIONS: tuple[ForecastSensorDescription, ...] = (
    ForecastSensorDescription(
        key="forecast_today",
        translation_key="forecast_today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=_energy_day(0),
        attrs=_day_attrs(0),
    ),
    ForecastSensorDescription(
        key="forecast_tomorrow",
        translation_key="forecast_tomorrow",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=_energy_day(1),
        attrs=_day_attrs(1),
    ),
    ForecastSensorDescription(
        key="forecast_remaining_today",
        translation_key="forecast_remaining_today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=lambda f: round(f.energy(dt_util.utcnow(), _day(0)[1]), 3),
    ),
    ForecastSensorDescription(
        key="forecast_this_hour",
        translation_key="forecast_this_hour",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value=lambda f: round(f.energy(*_hour(0)) * 1000),
    ),
    ForecastSensorDescription(
        key="forecast_next_hour",
        translation_key="forecast_next_hour",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value=lambda f: round(f.energy(*_hour(1)) * 1000),
    ),
    ForecastSensorDescription(
        key="power_now",
        translation_key="forecast_power_now",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value=lambda f: round((f.power_at(dt_util.utcnow()) or 0) * 1000),
    ),
    ForecastSensorDescription(
        key="peak_forecast_today",
        translation_key="peak_forecast_today",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        value=lambda f: round(p[1] * 1000) if (p := _peak(f)) else None,
    ),
    ForecastSensorDescription(
        key="peak_time_today",
        translation_key="peak_time_today",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda f: p[0] if (p := _peak(f)) else None,
    ),
)


class ForecastSensor(CoordinatorEntity[ForecastCoordinator], SensorEntity):
    """One value of the built-in forecast."""

    _attr_has_entity_name = True
    entity_description: ForecastSensorDescription

    def __init__(
        self, coordinator: ForecastCoordinator, desc: ForecastSensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = desc
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_forecast_{desc.key}"
        self._attr_device_info = device_info(entry_id)

    @property
    def native_value(self) -> Any:
        return (
            self.entity_description.value(self.coordinator.data)
            if self.coordinator.data
            else None
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs
        return fn(self.coordinator.data) if fn and self.coordinator.data else None


class CalibrationSensor(CoordinatorEntity[ForecastCoordinator], SensorEntity):
    """The correction learned from the real production, with everything learned."""

    _attr_has_entity_name = True
    _attr_translation_key = "calibration_factor"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: ForecastCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_forecast_calibration_factor"
        self._attr_device_info = device_info(entry_id)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        return round(self.coordinator.factor, 4)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**self.coordinator.learned, "last_error": self.coordinator.last_error}


def device_info(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_forecast")},
        name="Prognoză producție",
        manufacturer="Open-Meteo",
        model="Huawei Solar Plus forecast",
        entry_type=DeviceEntryType.SERVICE,
    )


def forecast_entities(coordinator: ForecastCoordinator) -> list[SensorEntity]:
    return [ForecastSensor(coordinator, d) for d in DESCRIPTIONS] + [
        CalibrationSensor(coordinator)
    ]
