"""The frame card's websocket commands: piwigo/galleries, the galleries and their albums; piwigo/random_photos, a few
random photos at addresses the browser can load (Home Assistant's photo view, signed for a few hours).

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .api import PiwigoError
from .const import DOMAIN, PHOTO_URL, PHOTO_URL_LIFETIME, SIZES
from .coordinator import PiwigoConfigEntry, derivative, to_photo
from .frontend import remember_photo_url

MAX_PHOTOS = 20  # the most photos one piwigo/random_photos answer gives


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Registers the commands."""
    websocket_api.async_register_command(hass, ws_galleries)
    websocket_api.async_register_command(hass, ws_random_photos)


def _entries(hass: HomeAssistant) -> list[PiwigoConfigEntry]:
    return [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]


def _entry(hass: HomeAssistant, wanted: str | None) -> PiwigoConfigEntry | None:
    """The gallery a card names, by config entry ID or title; the only one when it names none."""
    entries = _entries(hass)
    if not wanted:
        return entries[0] if len(entries) == 1 else None
    return next((e for e in entries if wanted in (e.entry_id, e.title)), None)


@websocket_api.websocket_command({vol.Required("type"): "piwigo/galleries"})
@callback
def ws_galleries(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Every loaded gallery, with its albums (ID, full name, photos)."""
    out = []
    for entry in _entries(hass):
        data = entry.runtime_data.coordinator.data
        albums = sorted(data.albums if data else [], key=lambda a: a.fullname.casefold())
        out.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "albums": [{"id": a.id, "name": a.fullname, "photos": a.total} for a in albums],
            }
        )
    connection.send_result(msg["id"], {"galleries": out})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "piwigo/random_photos",
        vol.Optional("entry"): str,
        vol.Optional("albums", default=[]): [vol.Coerce(int)],
        vol.Optional("size", default="xlarge"): vol.In(SIZES),
        vol.Optional("count", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_PHOTOS)),
    }
)
@websocket_api.async_response
async def ws_random_photos(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A few random photos of the albums (every album when none), each with its picture's signed address, its name,
    dates and albums."""
    entry = _entry(hass, msg.get("entry"))
    if entry is None:
        connection.send_error(msg["id"], "not_found", "No Piwigo gallery by that name is set up")
        return
    runtime = entry.runtime_data
    try:
        images, total = await runtime.client.async_images(msg["albums"] or None, order="random", per_page=msg["count"])
    except PiwigoError as err:
        connection.send_error(msg["id"], "piwigo_error", str(err))
        return
    data = runtime.coordinator.data
    size = msg["size"]
    photos = []
    for raw in images:
        photo = to_photo(raw, runtime.coordinator.server_tz)
        url = runtime.client.local_url(derivative(raw, size))
        if not photo.id or url is None:
            continue
        remember_photo_url(entry, photo.id, size, url)
        path = PHOTO_URL.format(entry_id=entry.entry_id, image_id=photo.id, size=size)
        albums = [a for a in (data.album(i) for i in photo.albums) if a is not None] if data else []
        photos.append(
            {
                **photo.as_dict(),
                "url": async_sign_path(hass, path, PHOTO_URL_LIFETIME),
                "width": photo.width,
                "height": photo.height,
                "album_names": [a.fullname for a in albums],
            }
        )
    connection.send_result(msg["id"], {"photos": photos, "total": total})
