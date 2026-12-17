"""The frame card: serves frontend/piwigo-frame-card.js and loads it in every dashboard (no resource to add by hand),
and the view that gives the card its photos.

The card's file is served with Cache-Control: no-cache and an ETag: browsers ask each time whether it changed (a 304
when not), so a new version installed from HACS reaches them on their next refresh, without restarting Home
Assistant (the ?v= in its address only changes at a restart).

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import hashlib
from http import HTTPStatus
from pathlib import Path

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import PiwigoError
from .const import DOMAIN, FRAME_CARD_URL, LOGGER, PHOTO_URL, PHOTO_URLS_KEPT, SIZES
from .coordinator import PiwigoConfigEntry, derivative

FRAME_CARD_FILE = Path(__file__).parent / "frontend" / "piwigo-frame-card.js"


def remember_photo_url(entry: PiwigoConfigEntry, image_id: int, size: str, url: str) -> None:
    """Keeps a photo's picture address, so the view need not ask Piwigo for it again."""
    urls = entry.runtime_data.photo_urls
    urls[(image_id, size)] = url
    urls.move_to_end((image_id, size))
    while len(urls) > PHOTO_URLS_KEPT:
        urls.popitem(last=False)


class PiwigoPhotoView(HomeAssistantView):
    """/api/piwigo/photo/<entry>/<photo>/<size>: a photo of the gallery, fetched from Piwigo by Home Assistant. Signed
    in, or at an address the card got signed over the websocket (piwigo/random_photo)."""

    url = PHOTO_URL
    name = "api:piwigo:photo"
    requires_auth = True
    cors_allowed = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, image_id: str, size: str) -> web.StreamResponse:
        """The picture, or 404."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or not image_id.isdigit()
            or size not in SIZES
        ):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        client = entry.runtime_data.client
        url = entry.runtime_data.photo_urls.get((int(image_id), size))
        try:
            if url is None:
                info = await client.async_image_info(int(image_id))
                url = client.local_url(derivative(info, size))
                if url is None:
                    return web.Response(status=HTTPStatus.NOT_FOUND)
                remember_photo_url(entry, int(image_id), size, url)
            content, content_type = await client.async_fetch(url)
        except PiwigoError as err:
            LOGGER.debug("Photo %s not given: %s", image_id, err)
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(
            body=content,
            content_type=content_type or "image/jpeg",
            headers={"Cache-Control": "private, max-age=86400"},
        )


class PiwigoFrameCardView(HomeAssistantView):
    """/piwigo/piwigo-frame-card.js: the card's file, never kept by browsers without asking (no-cache, ETag)."""

    url = FRAME_CARD_URL
    name = "piwigo:frame_card"
    requires_auth = False  # loaded by the frontend as a module, like any dashboard resource

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """The file, or 304 when the browser's copy is the current one."""
        body = await self.hass.async_add_executor_job(FRAME_CARD_FILE.read_bytes)
        etag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
        headers = {"Cache-Control": "no-cache", "ETag": etag}
        if request.headers.get("If-None-Match") == etag:
            return web.Response(status=HTTPStatus.NOT_MODIFIED, headers=headers)
        return web.Response(body=body, content_type="text/javascript", charset="utf-8", headers=headers)


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Registers the photo view and the card's file, and adds the card to the frontend's extra modules. Does nothing
    without the web server or the frontend."""
    if getattr(hass, "http", None) is None or "frontend" not in hass.config.components:
        LOGGER.debug("No web server or frontend: the frame card is not registered")
        return
    # Imported here: the frontend is an after_dependency, absent in setups without one.
    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415
    from homeassistant.loader import async_get_integration  # noqa: PLC0415

    hass.http.register_view(PiwigoPhotoView(hass))
    version = (await async_get_integration(hass, DOMAIN)).version
    hass.http.register_view(PiwigoFrameCardView(hass))
    add_extra_js_url(hass, f"{FRAME_CARD_URL}?v={version}")
