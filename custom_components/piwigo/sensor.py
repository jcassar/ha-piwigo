"""Sensors: photos, albums, the latest upload, today's uploads, Piwigo's version, and one per chosen album.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_ALBUM_SENSORS
from .coordinator import PiwigoConfigEntry, PiwigoCoordinator, PiwigoData
from .entity import PiwigoEntity


@dataclass(frozen=True, kw_only=True)
class PiwigoSensorDescription(SensorEntityDescription):
    """A gallery sensor: its value and attributes from the coordinator's reading."""

    value: Callable[[PiwigoData], Any]
    attributes: Callable[[PiwigoData], dict[str, Any]] | None = None
    picture: Callable[[PiwigoData], str | None] | None = None


def _latest_attributes(data: PiwigoData) -> dict[str, Any]:
    photo = data.latest
    if photo is None:
        return {}
    out = photo.as_dict()
    out["album_names"] = [a.fullname for a in (data.album(i) for i in photo.albums) if a is not None]
    return out


SENSORS: tuple[PiwigoSensorDescription, ...] = (
    PiwigoSensorDescription(
        key="photos",
        translation_key="photos",
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d.photos,
    ),
    PiwigoSensorDescription(
        key="albums",
        translation_key="albums",
        state_class=SensorStateClass.TOTAL,
        value=lambda d: len(d.albums),
    ),
    PiwigoSensorDescription(
        key="latest_upload",
        translation_key="latest_upload",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d: d.latest.date_available if d.latest else None,
        attributes=_latest_attributes,
        picture=lambda d: d.latest.thumbnail if d.latest else None,
    ),
    PiwigoSensorDescription(
        key="uploads_today",
        translation_key="uploads_today",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: d.uploads_today,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: PiwigoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """The gallery's sensors, and one for each album the options name."""
    coordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = [PiwigoSensor(coordinator, description) for description in SENSORS]
    entities.append(PiwigoVersionSensor(coordinator))
    for album_id in entry.options.get(CONF_ALBUM_SENSORS) or []:
        album = coordinator.data.album(album_id)
        entities.append(PiwigoAlbumSensor(coordinator, str(album_id), album.fullname if album else f"#{album_id}"))
    async_add_entities(entities)


class PiwigoSensor(PiwigoEntity, SensorEntity):
    """A gallery sensor."""

    entity_description: PiwigoSensorDescription

    def __init__(self, coordinator: PiwigoCoordinator, description: PiwigoSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | datetime | None:
        return self.entity_description.value(self.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attributes = self.entity_description.attributes
        return attributes(self.data) if attributes else None

    @property
    def entity_picture(self) -> str | None:
        picture = self.entity_description.picture
        return picture(self.data) if picture else None


class PiwigoVersionSensor(PiwigoEntity, SensorEntity):
    """Piwigo's version (read at start-up)."""

    _attr_translation_key = "version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: PiwigoCoordinator) -> None:
        super().__init__(coordinator, "version")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.config_entry.runtime_data.version


class PiwigoAlbumSensor(PiwigoEntity, SensorEntity):
    """One album's photo count, its sub-albums included."""

    _attr_translation_key = "album"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: PiwigoCoordinator, album_id: str, name: str) -> None:
        super().__init__(coordinator, f"album_{album_id}")
        self.album_id = album_id
        self._attr_translation_placeholders = {"album": name}

    @property
    def available(self) -> bool:
        return super().available and self.data.album(self.album_id) is not None

    @property
    def native_value(self) -> int | None:
        album = self.data.album(self.album_id)
        return album.total if album else None

    @property
    def entity_picture(self) -> str | None:
        album = self.data.album(self.album_id)
        return album.thumbnail if album else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        album = self.data.album(self.album_id)
        if album is None:
            return None
        return {
            "album_id": album.id,
            "fullname": album.fullname,
            "photos_in_album": album.photos,
            "sub_albums": album.sub_albums,
            "last_upload": album.last_upload.isoformat() if album.last_upload else None,
            "url": album.url,
        }
