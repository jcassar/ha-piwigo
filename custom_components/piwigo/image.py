"""The random photo: an image entity showing a random photo of the chosen albums, changing on a timer.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .api import PiwigoError
from .const import (
    CONF_RANDOM_ALBUMS,
    CONF_RANDOM_INTERVAL,
    CONF_RANDOM_SIZE,
    DEFAULT_RANDOM_INTERVAL,
    DEFAULT_RANDOM_SIZE,
    LOGGER,
)
from .coordinator import Photo, PiwigoConfigEntry, PiwigoCoordinator, derivative, to_photo
from .entity import PiwigoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: PiwigoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """The random photo."""
    async_add_entities([PiwigoRandomPhoto(hass, entry.runtime_data.coordinator)])


class PiwigoRandomPhoto(PiwigoEntity, ImageEntity):
    """A random photo of the albums the options name (all of them when none), a new one every few minutes."""

    _attr_translation_key = "random_photo"

    def __init__(self, hass: HomeAssistant, coordinator: PiwigoCoordinator) -> None:
        PiwigoEntity.__init__(self, coordinator, "random_photo")
        ImageEntity.__init__(self, hass)
        options = coordinator.config_entry.options
        self._albums = [int(a) for a in options.get(CONF_RANDOM_ALBUMS) or [] if str(a).isdigit()]
        self._interval = timedelta(minutes=int(options.get(CONF_RANDOM_INTERVAL, DEFAULT_RANDOM_INTERVAL)))
        self._size = str(options.get(CONF_RANDOM_SIZE, DEFAULT_RANDOM_SIZE))
        self.photo: Photo | None = None
        self._url: str | None = None
        self._cache: tuple[str, bytes] | None = None  # (url, bytes) of the photo shown

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self.async_next_photo(write=False)
        self.async_on_remove(async_track_time_interval(self.hass, self._tick, self._interval))

    @callback
    def _tick(self, _now: datetime) -> None:
        self.hass.async_create_task(self.async_next_photo(), eager_start=True)

    async def async_next_photo(self, write: bool = True) -> None:
        """Picks another random photo."""
        client = self.coordinator.client
        try:
            images, _ = await client.async_images(self._albums or None, order="random", per_page=1)
        except PiwigoError as err:
            LOGGER.warning("Could not pick a random photo: %s", err)
            return
        if not images:
            self.photo, self._url = None, None
        else:
            self.photo = to_photo(images[0], self.coordinator.server_tz)
            self._url = client.local_url(derivative(images[0], self._size))
        self._cache = None
        self._attr_image_last_updated = dt_util.utcnow()
        if write:
            self.async_write_ha_state()

    async def async_image(self) -> bytes | None:
        """The photo's bytes, fetched from Piwigo once per photo."""
        url = self._url
        if url is None:
            return None
        if self._cache and self._cache[0] == url:
            return self._cache[1]
        try:
            content, content_type = await self.coordinator.client.async_fetch(url)
        except PiwigoError as err:
            LOGGER.warning("Could not fetch the random photo: %s", err)
            return None
        self._attr_content_type = content_type or "image/jpeg"
        self._cache = (url, content)
        return content

    @property
    def entity_picture(self) -> str | None:
        """Home Assistant's address for the picture, changed with each photo: the address alone stays the same from
        one photo to the next, and browsers then keep showing the photo they cached."""
        url = super().entity_picture
        if url is None or self._attr_image_last_updated is None:
            return url
        return f"{url}&v={int(self._attr_image_last_updated.timestamp() * 1000)}"

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.photo is None:
            return None
        out = self.photo.as_dict()
        data = self.coordinator.data
        out["album_names"] = [a.fullname for a in (data.album(i) for i in self.photo.albums) if a is not None]
        return out
