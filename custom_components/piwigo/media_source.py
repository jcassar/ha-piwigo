"""The media source: browse the gallery's albums in Home Assistant's Media panel, and cast photos and videos.

Identifiers: "<entry id>" (the top albums), "<entry id>/a/<album id>" (an album: its sub-albums, then its photos),
"<entry id>/p/<photo id>" (a photo or video).

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import mimetypes
from typing import Any

from homeassistant.components.media_player import BrowseError, MediaClass
from homeassistant.components.media_source import BrowseMediaSource, MediaSource, MediaSourceItem, PlayMedia, Unresolvable
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import MAX_PER_PAGE, PiwigoError
from .const import DOMAIN
from .coordinator import PiwigoConfigEntry, derivative, to_album, to_photo

# The most photos an album lists (pages of 500).
MAX_BROWSE = 2000
# The size a photo is cast at.
PLAY_SIZE = "xxlarge"
VIDEO_EXTENSIONS = {"mp4", "m4v", "mov", "webm", "ogv", "ogg", "mkv", "avi", "mpg", "mpeg"}


async def async_get_media_source(hass: HomeAssistant) -> PiwigoMediaSource:
    """The Piwigo media source."""
    return PiwigoMediaSource(hass)


def _is_video(file: str) -> bool:
    return file.rsplit(".", 1)[-1].lower() in VIDEO_EXTENSIONS if "." in file else False


def _mime(name: str, default: str) -> str:
    return mimetypes.guess_type(name.split("?", 1)[-1] if "?" in name else name)[0] or default


class PiwigoMediaSource(MediaSource):
    """Albums and photos of every Piwigo gallery set up."""

    name = "Piwigo"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(DOMAIN)
        self.hass = hass

    def _entries(self) -> list[PiwigoConfigEntry]:
        return [e for e in self.hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]

    def _entry(self, entry_id: str) -> PiwigoConfigEntry | None:
        return next((e for e in self._entries() if e.entry_id == entry_id), None)

    # ---- playing

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        """A photo's large picture, or a video's file."""
        parts = item.identifier.split("/")
        if len(parts) != 3 or parts[1] != "p" or not parts[2].isdigit():
            raise Unresolvable(f"Not a Piwigo photo: {item.identifier}")
        entry = self._entry(parts[0])
        if entry is None:
            raise Unresolvable("That Piwigo gallery is not set up")
        client = entry.runtime_data.client
        try:
            info = await client.async_image_info(int(parts[2]))
        except PiwigoError as err:
            raise Unresolvable(f"Piwigo did not give photo {parts[2]}: {err}") from err
        file = str(info.get("file") or "")
        if _is_video(file) and info.get("element_url"):
            url = client.local_url(info["element_url"])
            if url:
                return PlayMedia(url, _mime(file, "video/mp4"))
        url = client.local_url(derivative(info, PLAY_SIZE))
        if not url:
            raise Unresolvable(f"Photo {parts[2]} has no picture")
        return PlayMedia(url, _mime(url, _mime(file, "image/jpeg")))

    # ---- browsing

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """The galleries, an album list, or an album."""
        identifier = item.identifier or ""
        entries = self._entries()
        if not identifier:
            if len(entries) == 1:
                return await self._browse_album(entries[0], None, root=True)
            return BrowseMediaSource(
                domain=DOMAIN,
                identifier="",
                media_class=MediaClass.DIRECTORY,
                media_content_type="",
                title="Piwigo",
                can_play=False,
                can_expand=True,
                children_media_class=MediaClass.DIRECTORY,
                children=[
                    BrowseMediaSource(
                        domain=DOMAIN,
                        identifier=e.entry_id,
                        media_class=MediaClass.DIRECTORY,
                        media_content_type="",
                        title=e.title,
                        can_play=False,
                        can_expand=True,
                    )
                    for e in entries
                ],
            )
        parts = identifier.split("/")
        entry = self._entry(parts[0])
        if entry is None:
            raise BrowseError("That Piwigo gallery is not set up")
        if len(parts) == 1:
            return await self._browse_album(entry, None, root=len(entries) == 1)
        if len(parts) == 3 and parts[1] == "a" and parts[2].isdigit():
            return await self._browse_album(entry, int(parts[2]))
        raise BrowseError(f"Not a Piwigo album: {identifier}")

    async def _browse_album(self, entry: PiwigoConfigEntry, album_id: int | None, *, root: bool = False) -> BrowseMediaSource:
        client = entry.runtime_data.client
        try:
            tz = entry.runtime_data.coordinator.server_tz
            albums = [to_album(raw, tz) for raw in await client.async_albums(album_id, recursive=False)]
            photos: list[dict[str, Any]] = []
            if album_id is not None:
                page = 0
                while len(photos) < MAX_BROWSE:
                    images, total = await client.async_images(
                        [album_id], recursive=False, per_page=MAX_PER_PAGE, page=page
                    )
                    photos.extend(images)
                    page += 1
                    if not images or len(photos) >= total:
                        break
        except PiwigoError as err:
            raise BrowseError(f"Piwigo did not answer: {err}") from err

        title = "Piwigo" if root else entry.title
        if album_id is not None:
            album = entry.runtime_data.coordinator.data.album(album_id)
            title = album.name if album else f"Album {album_id}"
        children: list[BrowseMediaSource] = [
            BrowseMediaSource(
                domain=DOMAIN,
                identifier=f"{entry.entry_id}/a/{album.id}",
                media_class=MediaClass.DIRECTORY,
                media_content_type="",
                title=f"{album.name} ({album.total})",
                can_play=False,
                can_expand=True,
                thumbnail=client.local_url(album.thumbnail),
            )
            for album in albums
        ]
        for raw in photos[:MAX_BROWSE]:
            photo = to_photo(raw, tz)
            video = _is_video(photo.file)
            children.append(
                BrowseMediaSource(
                    domain=DOMAIN,
                    identifier=f"{entry.entry_id}/p/{photo.id}",
                    media_class=MediaClass.VIDEO if video else MediaClass.IMAGE,
                    media_content_type=_mime(photo.file, "video/mp4" if video else "image/jpeg"),
                    title=photo.name,
                    can_play=True,
                    can_expand=False,
                    thumbnail=client.local_url(photo.thumbnail),
                )
            )
        return BrowseMediaSource(
            domain=DOMAIN,
            identifier=entry.entry_id if album_id is None else f"{entry.entry_id}/a/{album_id}",
            media_class=MediaClass.DIRECTORY,
            media_content_type="",
            title=title,
            can_play=False,
            can_expand=True,
            children_media_class=MediaClass.IMAGE if photos and not albums else MediaClass.DIRECTORY,
            children=children,
        )
