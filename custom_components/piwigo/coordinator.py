"""The coordinator: the albums, the photo count, the latest upload and today's uploads, read every five minutes;
fires piwigo_new_photos when photos were added.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MAX_PER_PAGE, PiwigoAuthError, PiwigoClient, PiwigoError
from .const import ATTR_CONFIG_ENTRY_ID, DOMAIN, EVENT_MAX_PHOTOS, EVENT_NEW_PHOTOS, LOGGER, SIZES, UPDATE_INTERVAL


def parse_datetime(value: Any, tz: tzinfo | None = None) -> datetime | None:
    """A Piwigo date-time ("2026-12-17 09:28:21", the server's clock), in the server's time zone tz (Home Assistant's
    when unknown)."""
    if not isinstance(value, str) or not value.strip():
        return None
    parsed = dt_util.parse_datetime(value.strip().replace(" ", "T", 1))
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz or dt_util.get_default_time_zone())
    return parsed


def server_timezone(current: Any) -> tzinfo | None:
    """Piwigo's time zone, from its clock (pwg.session.getStatus: current_datetime) against ours, to the quarter
    hour. Piwigo writes its dates without a zone, often in UTC. None when the clock cannot be read."""
    parsed = dt_util.parse_datetime(str(current or "").strip().replace(" ", "T", 1))
    if parsed is None:
        return None
    minutes = round((parsed.replace(tzinfo=UTC) - dt_util.utcnow()).total_seconds() / 900) * 15
    if abs(minutes) > 14 * 60:
        return None
    return timezone(timedelta(minutes=minutes))


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class Album:
    """One album, as pwg.categories.getList gives it."""

    id: int
    name: str
    fullname: str
    parent: int | None
    photos: int  # in the album itself
    total: int  # with its sub-albums
    sub_albums: int
    last_upload: datetime | None
    url: str | None
    thumbnail: str | None

    def as_dict(self) -> dict[str, Any]:
        """The album as attributes and events show it."""
        return {
            "id": self.id,
            "name": self.name,
            "fullname": self.fullname,
            "photos": self.photos,
            "total": self.total,
            "url": self.url,
        }


def to_album(raw: dict[str, Any], tz: tzinfo | None = None) -> Album:
    """An album from Piwigo's JSON."""
    name = str(raw.get("name") or "").strip()
    parent = raw.get("id_uppercat")
    return Album(
        id=_int(raw.get("id")),
        name=name,
        fullname=str(raw.get("fullname") or name).strip(),
        parent=_int(parent) if parent not in (None, "", "0", 0) else None,
        photos=_int(raw.get("nb_images")),
        total=_int(raw.get("total_nb_images"), _int(raw.get("nb_images"))),
        sub_albums=_int(raw.get("nb_categories")),
        last_upload=parse_datetime(raw.get("max_date_last") or raw.get("date_last"), tz),
        url=raw.get("url") or None,
        thumbnail=raw.get("tn_url") or None,
    )


def with_fullnames(albums: list[Album]) -> list[Album]:
    """Each album's full name ("Pets / Brie"), from its parents' names."""
    by_id = {album.id: album for album in albums}
    for album in albums:
        names, parent, seen = [album.name], album.parent, {album.id}
        while parent is not None and parent in by_id and parent not in seen:
            seen.add(parent)
            names.insert(0, by_id[parent].name)
            parent = by_id[parent].parent
        album.fullname = " / ".join(names)
    return albums


def derivative(raw: dict[str, Any], size: str) -> str | None:
    """A photo's picture at a Piwigo size (thumb, xlarge ...), or the nearest larger, else the original."""
    derivatives = raw.get("derivatives") if isinstance(raw.get("derivatives"), dict) else {}
    sizes = SIZES[SIZES.index(size) :] if size in SIZES else SIZES
    for name in sizes:
        url = (derivatives.get(name) or {}).get("url") if isinstance(derivatives.get(name), dict) else None
        if url:
            return str(url)
    return raw.get("element_url") or None


@dataclass
class Photo:
    """One photo, as pwg.categories.getImages gives it."""

    id: int
    name: str
    file: str
    date_available: datetime | None
    date_creation: datetime | None
    page_url: str | None
    thumbnail: str | None
    albums: list[int]
    width: int | None
    height: int | None

    def as_dict(self) -> dict[str, Any]:
        """The photo as attributes and events show it."""
        return {
            "id": self.id,
            "name": self.name,
            "file": self.file,
            "date_available": self.date_available.isoformat() if self.date_available else None,
            "date_creation": self.date_creation.isoformat() if self.date_creation else None,
            "page_url": self.page_url,
            "thumbnail": self.thumbnail,
            "albums": self.albums,
        }


def to_photo(raw: dict[str, Any], tz: tzinfo | None = None) -> Photo:
    """A photo from Piwigo's JSON."""
    cats = raw.get("categories")
    if isinstance(cats, dict):  # older Piwigo wrapped the list
        cats = cats.get("category") or []
    albums = [_int(c.get("id")) for c in (cats or []) if isinstance(c, dict) and c.get("id") is not None]
    file = str(raw.get("file") or "")
    return Photo(
        id=_int(raw.get("id")),
        name=str(raw.get("name") or file).strip(),
        file=file,
        date_available=parse_datetime(raw.get("date_available"), tz),
        date_creation=parse_datetime(raw.get("date_creation"), tz),
        page_url=raw.get("page_url") or None,
        thumbnail=derivative(raw, "thumb"),
        albums=albums,
        width=_int(raw.get("width"), 0) or None,
        height=_int(raw.get("height"), 0) or None,
    )


@dataclass
class PiwigoData:
    """What the coordinator read."""

    photos: int
    albums: list[Album] = field(default_factory=list)
    latest: Photo | None = None
    uploads_today: int = 0

    def album(self, album_id: int | str) -> Album | None:
        """An album by its ID."""
        return next((a for a in self.albums if str(a.id) == str(album_id)), None)


@dataclass
class PiwigoRuntime:
    """What one config entry keeps."""

    client: PiwigoClient
    status: dict[str, Any]
    version: str | None
    coordinator: PiwigoCoordinator
    upload_client: PiwigoClient | None = None  # with the admin's key, when the options give one
    # (photo ID, size) -> its picture's address on the gallery, from the frame card's random picks, the newest last.
    photo_urls: OrderedDict[tuple[int, str], str] = field(default_factory=OrderedDict)


type PiwigoConfigEntry = ConfigEntry[PiwigoRuntime]


class PiwigoCoordinator(DataUpdateCoordinator[PiwigoData]):
    """Reads the albums, the photo count, the latest upload and today's uploads."""

    config_entry: PiwigoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PiwigoConfigEntry, client: PiwigoClient) -> None:
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.last_photo_id: int | None = None  # the newest photo seen: newer ones fire the event
        self.server_tz: tzinfo | None = None  # Piwigo's time zone, from its clock

    async def _async_update_data(self) -> PiwigoData:
        try:
            status = await self.client.async_get_status()
            tz = self.server_tz = server_timezone(status.get("current_datetime")) or self.server_tz
            albums = with_fullnames([to_album(raw, tz) for raw in await self.client.async_albums()])
            latest, total = await self.client.async_images(order="date_available desc, id desc", per_page=1)
            # Since Home Assistant's midnight, written on Piwigo's clock.
            midnight = dt_util.start_of_local_day()
            if tz is not None:
                midnight = midnight.astimezone(tz)
            _, today = await self.client.async_images(
                per_page=1, min_date_available=midnight.strftime("%Y-%m-%d %H:%M:%S")
            )
            # New photos: those with a higher ID than the highest seen (IDs only grow; dates can be set back).
            top, _ = await self.client.async_images(order="id desc", per_page=1)
            top_id = to_photo(top[0]).id if top else None
            new: list[Photo] = []
            if top_id is not None and self.last_photo_id is not None and top_id > self.last_photo_id:
                recent, _ = await self.client.async_images(order="id desc", per_page=MAX_PER_PAGE)
                new = [p for p in (to_photo(raw, tz) for raw in recent) if p.id > self.last_photo_id]
        except PiwigoAuthError as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
        except PiwigoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        data = PiwigoData(
            photos=total, albums=albums, latest=to_photo(latest[0], tz) if latest else None, uploads_today=today
        )
        if new:
            self._fire_new_photos(data, new)
        if top_id is not None:
            self.last_photo_id = max(top_id, self.last_photo_id or 0)
        return data

    def _fire_new_photos(self, data: PiwigoData, new: list[Photo]) -> None:
        """piwigo_new_photos: how many, which ones (the newest first), and in which albums."""
        album_ids = sorted({a for photo in new for a in photo.albums})
        albums = [a.as_dict() for a in (data.album(i) for i in album_ids) if a is not None]
        self.hass.bus.async_fire(
            EVENT_NEW_PHOTOS,
            {
                ATTR_CONFIG_ENTRY_ID: self.config_entry.entry_id,
                "count": len(new),
                "album_ids": album_ids,
                "albums": albums,
                "photos": [photo.as_dict() for photo in new[:EVENT_MAX_PHOTOS]],
            },
        )
