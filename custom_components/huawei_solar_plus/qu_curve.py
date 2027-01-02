"""Read-only Q-U characteristic curve and the active reactive power mode of a SUN2000.

From Huawei "Solar Inverter Modbus Interface Definitions" (issue 05, 2023-02-16):

* 40154, 21 registers (one block): number of points (U16, 2..10), then ten pairs of
  U/Un (U16, gain 10, %, 80..136) and Q/S (I16, gain 1000, -0.6..0.6).
* 35304, U16, read-only: the reactive power adjustment mode in use
  (0 power factor, 1 absolute value, 2 Q/S, 3 Q-U curve, 4 cos phi-P/Pn curve,
  5 PF-U curve, 6 Q-P curve).

These registers are not in the huawei-solar library; they are added here as
read-only definitions. Huawei Solar Plus never writes them (the user chose "display
only"); the curve is set in FusionSolar.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from huawei_solar import register_names as rn
from huawei_solar.register_definitions.base import RegisterDefinition, Result
from huawei_solar.register_definitions.number import U16Register
from huawei_solar.registers import REGISTERS

Q_U_CURVE = rn.RegisterName("q_u_characteristic_curve")
REACTIVE_ADJUSTMENT_MODE = rn.RegisterName("reactive_power_adjustment_mode")
MAX_POINTS = 10

ADJUSTMENT_MODES = {
    0: "power_factor",
    1: "absolute_value",
    2: "q_s",
    3: "q_u_curve",
    4: "cos_phi_p_pn_curve",
    5: "pf_u_curve",
    6: "q_p_curve",
}


class QUCurveRegister(RegisterDefinition[dict[str, Any] | None]):
    """The whole Q-U curve block, decoded to {count, points: [(u_un %, q_s)]}."""

    format = "H" + "Hh" * MAX_POINTS
    length = 1 + 2 * MAX_POINTS
    format_size = 1 + 2 * MAX_POINTS

    def decode(self, values: tuple[Any, ...]) -> Result[dict[str, Any] | None]:
        count = int(values[0])
        if not 2 <= count <= MAX_POINTS:
            return Result(None, None)
        points = [
            (round(values[1 + 2 * i] / 10, 1), round(values[2 + 2 * i] / 1000, 3))
            for i in range(count)
        ]
        return Result({"count": count, "points": points}, None)


def register() -> None:
    """Add the read-only definitions to the library's register map (once)."""
    REGISTERS.setdefault(Q_U_CURVE, QUCurveRegister(40154))
    REGISTERS.setdefault(
        REACTIVE_ADJUSTMENT_MODE, U16Register(ADJUSTMENT_MODES, 1, 35304)
    )


def count(value: Any) -> int | None:
    return value["count"] if isinstance(value, dict) else None


def point(index: int, part: int):
    """Value of point `index` (0-based): part 0 = U/Un %, 1 = Q/S; None beyond the count."""

    def get(value: Any) -> float | None:
        if not isinstance(value, dict) or index >= len(value["points"]):
            return None
        return value["points"][index][part]

    return get


register()

_LOGGER = logging.getLogger(__name__)
INTERVAL = timedelta(minutes=30)


class QUCurveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Reads the two registers on their own: an inverter without them must not break setup."""

    def __init__(self, hass: HomeAssistant, entry: Any, device: Any) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"huawei_solar_plus q-u curve {device.serial_number}",
            update_interval=INTERVAL,
        )
        self.device = device
        self._missing: set[str] = set()

    async def _async_update_data(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in (REACTIVE_ADJUSTMENT_MODE, Q_U_CURVE):
            if name in self._missing:
                continue
            try:
                out.update(await self.device.batch_update([name]))
            except Exception as err:
                _LOGGER.debug(
                    "%s not readable on %s: %s", name, self.device.serial_number, err
                )
                if "IllegalDataAddress" in type(err).__name__ + str(err):
                    self._missing.add(
                        name
                    )  # the inverter does not have it: stop asking
        return out


def sensor_descriptions() -> list[Any]:
    from .sensor_descriptions.types import HuaweiSolarSensorEntityDescription as D

    return [
        D(
            key=REACTIVE_ADJUSTMENT_MODE,
            device_class=SensorDeviceClass.ENUM,
            options=list(ADJUSTMENT_MODES.values()),
            icon="mdi:sine-wave",
            entity_category=EntityCategory.DIAGNOSTIC,
        ),
        D(
            key=f"{Q_U_CURVE}#points",
            translation_key="q_u_curve_points",
            icon="mdi:chart-bell-curve",
            entity_category=EntityCategory.DIAGNOSTIC,
            value_conversion_function=count,
        ),
        *(
            D(
                key=f"{Q_U_CURVE}#point_{n}_{part}",
                translation_key=f"q_u_curve_point_{n}_{part}",
                native_unit_of_measurement=PERCENTAGE if part == "u_un" else None,
                suggested_display_precision=1 if part == "u_un" else 3,
                icon="mdi:chart-bell-curve",
                entity_category=EntityCategory.DIAGNOSTIC,
                value_conversion_function=point(n - 1, 0 if part == "u_un" else 1),
            )
            for n in range(1, MAX_POINTS + 1)
            for part in ("u_un", "q_s")
        ),
    ]
