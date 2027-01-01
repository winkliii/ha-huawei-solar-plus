"""Switch-over from the original Huawei Solar integration (domain ``huawei_solar``).

Huawei Solar Plus uses the same unique IDs as the original integration
(``<serial number>_<register name>``). That makes it possible to take over the
entities of the original integration, so that entity IDs, names, areas,
history and long-term statistics are kept, and dashboards and automations
keep working.

Two paths are supported:

1. The original config entry is *disabled* (recommended). Its entities are
   still in the entity registry but not loaded. Before our platforms are set
   up they are moved to this integration with
   ``EntityRegistry.async_update_entity_platform``.

2. The original config entry was already *deleted*. The entity registry keeps
   the deleted entries for a while (``deleted_entities``). After our entities
   are created, each one whose unique ID was used by the original
   integration gets the old entity ID back (when it is free), together with
   the user's name, icon and area.

Both Modbus gateways (inverter, SDongle, EMMA, SmartLogger) accept only a
limited number of connections. Therefore this integration refuses to connect
while an enabled original config entry exists: the two must never poll at the
same time.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)

from .const import CONF_ADOPT_ENTITIES, DOMAIN

_LOGGER = logging.getLogger(__name__)

OLD_DOMAIN = "huawei_solar"

ISSUE_OLD_ACTIVE = "old_integration_active"
ISSUE_ADOPTED = "entities_adopted"

# Unique-ID suffixes that the original integration renamed in its config entry
# version 1.2. An original entry that never ran that migration still carries
# the old suffixes; we translate them while adopting.
OLD_UNIQUE_ID_SUFFIXES: dict[str, str] = {}


def register_old_suffixes(mapping: dict[str, str]) -> None:
    """Share the suffix mapping defined in __init__ (avoids a circular import)."""
    OLD_UNIQUE_ID_SUFFIXES.update(mapping)


def _new_unique_id(unique_id: str) -> str:
    for old_suffix, new_suffix in OLD_UNIQUE_ID_SUFFIXES.items():
        if unique_id.endswith(f"_{old_suffix}"):
            return f"{unique_id[: -len(old_suffix)]}{new_suffix}"
    return unique_id


def _same_installation(old: ConfigEntry, entry: ConfigEntry) -> bool:
    """Whether an original config entry talks to the same gateway as ours."""
    if old.unique_id and entry.unique_id and old.unique_id == entry.unique_id:
        return True
    if old.data.get("host") and entry.data.get("host"):
        return old.data["host"] == entry.data["host"]
    if "host" not in old.data and "host" not in entry.data:
        # serial (RTU) connection: "port" is the serial device path
        return bool(old.data.get("port")) and old.data.get("port") == entry.data.get(
            "port"
        )
    return False


@callback
def active_old_entries(hass: HomeAssistant, entry: ConfigEntry) -> list[ConfigEntry]:
    """Return the enabled original config entries for the same installation."""
    return [
        old
        for old in hass.config_entries.async_entries(OLD_DOMAIN)
        if old.disabled_by is None and _same_installation(old, entry)
    ]


@callback
def any_active_old_entry(hass: HomeAssistant) -> bool:
    """Whether any enabled original config entry exists (used by the config flow)."""
    return any(
        old.disabled_by is None for old in hass.config_entries.async_entries(OLD_DOMAIN)
    )


@callback
def report_old_active(
    hass: HomeAssistant, entry: ConfigEntry, old: ConfigEntry
) -> None:
    """Create a repair issue telling the user to disable the original entry."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"{ISSUE_OLD_ACTIVE}_{entry.entry_id}",
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=ISSUE_OLD_ACTIVE,
        translation_placeholders={"old_title": old.title, "title": entry.title},
    )


@callback
def clear_old_active(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the repair issue once the original entry is disabled."""
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_OLD_ACTIVE}_{entry.entry_id}")


@dataclass
class AdoptionResult:
    """What the switch-over did (also shown in diagnostics)."""

    moved: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    restored: list[str] = field(default_factory=list)
    # taken over, but not provided any more (e.g. replaced by an EMMA entity)
    stale: list[str] = field(default_factory=list)
    devices_copied: int = 0


@callback
def adopt_disabled_entries(hass: HomeAssistant, entry: ConfigEntry) -> AdoptionResult:
    """Move the entities of disabled original entries to this config entry.

    Must run before the platforms are forwarded, so that the entities are not
    loaded yet (a requirement of async_update_entity_platform).
    """
    result = AdoptionResult()
    if not entry.options.get(CONF_ADOPT_ENTITIES, True):
        return result

    ent_reg = er.async_get(hass)
    for old in hass.config_entries.async_entries(OLD_DOMAIN):
        if old.disabled_by is None or not _same_installation(old, entry):
            continue
        for ent in list(er.async_entries_for_config_entry(ent_reg, old.entry_id)):
            new_uid = _new_unique_id(ent.unique_id)
            if ent_reg.async_get_entity_id(ent.domain, DOMAIN, new_uid):
                result.skipped.append(ent.entity_id)
                continue
            try:
                kwargs = {}
                if new_uid != ent.unique_id:
                    kwargs["new_unique_id"] = new_uid
                ent_reg.async_update_entity_platform(
                    ent.entity_id,
                    DOMAIN,
                    new_config_entry_id=entry.entry_id,
                    # Our own devices get linked when the entity is added.
                    new_device_id=None,
                    **kwargs,
                )
            except ValueError as err:
                _LOGGER.warning("Could not take over %s: %s", ent.entity_id, err)
                result.skipped.append(ent.entity_id)
            else:
                result.moved.append(ent.entity_id)
                # Disabling the original entry disabled its entities with it
                # ("disabled by config entry"). They belong to an enabled
                # entry now, so switch them back on; entities the user turned
                # off by hand (or that are off by default) stay off.
                if ent.disabled_by is er.RegistryEntryDisabler.CONFIG_ENTRY:
                    ent_reg.async_update_entity(ent.entity_id, disabled_by=None)

    if result.moved:
        _LOGGER.info(
            "Took over %s entities from the original Huawei Solar integration",
            len(result.moved),
        )
    return result


@callback
def restore_deleted_entity_ids(
    hass: HomeAssistant, entry: ConfigEntry, result: AdoptionResult
) -> None:
    """Give our entities the entity IDs the deleted original entities had."""
    if not entry.options.get(CONF_ADOPT_ENTITIES, True):
        return

    ent_reg = er.async_get(hass)
    deleted = {
        (key[0], _new_unique_id(key[2])): value
        for key, value in ent_reg.deleted_entities.items()
        if key[1] == OLD_DOMAIN
    }
    if not deleted:
        return

    for ent in list(er.async_entries_for_config_entry(ent_reg, entry.entry_id)):
        old = deleted.get((ent.domain, ent.unique_id))
        if old is None or old.entity_id == ent.entity_id:
            continue
        if ent_reg.async_is_registered(old.entity_id) or hass.states.get(old.entity_id):
            continue
        kwargs = {"new_entity_id": old.entity_id}
        if old.name is not None and ent.name is None:
            kwargs["name"] = old.name
        if old.icon is not None and ent.icon is None:
            kwargs["icon"] = old.icon
        if old.area_id is not None and ent.area_id is None:
            kwargs["area_id"] = old.area_id
        try:
            ent_reg.async_update_entity(ent.entity_id, **kwargs)
        except ValueError as err:
            _LOGGER.warning(
                "Could not give %s back its old entity ID %s: %s",
                ent.entity_id,
                old.entity_id,
                err,
            )
            continue
        result.restored.append(old.entity_id)


@callback
def copy_device_settings(
    hass: HomeAssistant, entry: ConfigEntry, result: AdoptionResult
) -> None:
    """Copy area and user-given name from the original devices to ours."""
    if not entry.options.get(CONF_ADOPT_ENTITIES, True):
        return
    dev_reg = dr.async_get(hass)
    old_devices: dict[str, dr.DeviceEntry] = {}
    for old_entry in hass.config_entries.async_entries(OLD_DOMAIN):
        for old_device in dr.async_entries_for_config_entry(
            dev_reg, old_entry.entry_id
        ):
            for domain, ident in old_device.identifiers:
                if domain == OLD_DOMAIN:
                    old_devices[ident] = old_device
    if not old_devices:
        return
    for device in dr.async_entries_for_config_entry(dev_reg, entry.entry_id):
        for domain, ident in device.identifiers:
            if domain != DOMAIN:
                continue
            old = old_devices.get(ident)
            if old is None:
                continue
            changes = {}
            if old.area_id and not device.area_id:
                changes["area_id"] = old.area_id
            if old.name_by_user and not device.name_by_user:
                changes["name_by_user"] = old.name_by_user
            if changes:
                dev_reg.async_update_device(device.id, **changes)
                result.devices_copied += 1


@callback
def report_adoption(
    hass: HomeAssistant, entry: ConfigEntry, result: AdoptionResult
) -> None:
    """Tell the user, once, what was taken over and what is left to do."""
    if not (result.moved or result.restored):
        return
    ent_reg = er.async_get(hass)
    result.stale = sorted(
        entity_id
        for entity_id in result.moved
        if hass.states.get(entity_id) is None
        and (ent := ent_reg.async_get(entity_id)) is not None
        and ent.disabled_by is None
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"{ISSUE_ADOPTED}_{entry.entry_id}",
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_ADOPTED,
        translation_placeholders={
            "moved": str(len(result.moved)),
            "restored": str(len(result.restored)),
            "stale": ", ".join(result.stale) or "-",
        },
    )
