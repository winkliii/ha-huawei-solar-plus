"""One-time hints at install, when something needs a setting outside Home Assistant."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from huawei_solar import EMMADevice, SChargerDevice, SmartAcGunDevice

from .const import DOMAIN


async def async_charger_hint(
    hass: HomeAssistant, entry: ConfigEntry, device_datas: Iterable[Any]
) -> None:
    """Without an EMMA the Huawei EV charger cannot be reached over Modbus: say so once."""
    devices = [dd.device for dd in device_datas]
    if any(
        isinstance(d, (EMMADevice, SChargerDevice, SmartAcGunDevice)) for d in devices
    ):
        return
    store: Store[dict[str, bool]] = Store(hass, 1, f"{DOMAIN}.hints")
    done = await store.async_load() or {}
    key = f"charger_{entry.entry_id}"
    if done.get(key):
        return
    ro = (hass.config.language or "").startswith("ro")
    msg = (
        "Dacă ai și o stație de încărcare Huawei (SCharger): fără EMMA, Huawei nu o face "
        "accesibilă prin Modbus — nici prin SDongle, nici prin invertor. Datele și controlul "
        "stației (mod de lucru, curent maxim, încărcare din surplus PV) apar în Huawei Solar Plus "
        "doar cu un EMMA (EMMA-A01 / A02) în instalație; altfel stația rămâne doar în aplicația "
        "FusionSolar. Cu EMMA, pune integrarea pe adresa EMMA-ului și stația se găsește singură."
        if ro
        else "If you also have a Huawei EV charger (SCharger): without an EMMA, Huawei does not "
        "make it reachable over Modbus — neither through the SDongle nor through the inverter. "
        "Its data and controls (working mode, maximum current, PV surplus charging) appear in "
        "Huawei Solar Plus only with an EMMA (EMMA-A01 / A02) in the installation; otherwise the "
        "charger stays in the FusionSolar app only. With an EMMA, point the integration at the "
        "EMMA and the charger is found by itself."
    )
    persistent_notification.async_create(
        hass, msg, title="Huawei Solar Plus", notification_id=f"{DOMAIN}_charger_hint"
    )
    done[key] = True
    await store.async_save(done)
