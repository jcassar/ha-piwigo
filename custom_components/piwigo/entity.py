"""The base entity: every entity belongs to the gallery's one device.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PiwigoConfigEntry, PiwigoCoordinator, PiwigoData


def gallery_device(entry: PiwigoConfigEntry) -> DeviceInfo:
    """The gallery, as a service device."""
    runtime = entry.runtime_data
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Piwigo",
        model="Photo gallery",
        sw_version=runtime.version,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=runtime.client.url,
    )


class PiwigoEntity(CoordinatorEntity[PiwigoCoordinator]):
    """An entity fed by the coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PiwigoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = gallery_device(entry)

    @property
    def data(self) -> PiwigoData:
        """The coordinator's latest reading."""
        return self.coordinator.data
