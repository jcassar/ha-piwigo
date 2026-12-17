"""A small client for Piwigo's web service API (ws.php, JSON; API key auth as Piwigo 16 has it).

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from .const import LOGGER

TIMEOUT = aiohttp.ClientTimeout(total=30)
UPLOAD_TIMEOUT = aiohttp.ClientTimeout(total=300)
# A photo larger than this is not fetched (the derivatives HA asks for are well under).
IMAGE_MAX = 25 * 1024 * 1024
# Piwigo's limit for pwg.categories.getImages ($conf['ws_max_images_per_page']).
MAX_PER_PAGE = 500
# "pkid-20261217-<20 letters or digits>:<40 letters or digits>", as Piwigo makes them.
API_KEY_RE = re.compile(r"^pkid-\d{8}-[a-z0-9]{20}:[a-z0-9]{40}$", re.IGNORECASE)


class PiwigoError(Exception):
    """Something went wrong talking to Piwigo."""


class PiwigoConnectionError(PiwigoError):
    """Piwigo could not be reached."""


class PiwigoAuthError(PiwigoError):
    """Piwigo refused the API key (or the call needs more rights than the key's user has)."""


class PiwigoResponseError(PiwigoError):
    """Piwigo answered with an error, or not with its API's JSON."""

    def __init__(self, code: int | str, detail: str) -> None:
        super().__init__(f"{code}: {detail}" if detail else str(code))
        self.code = code
        self.detail = detail


def normalize_url(url: str) -> str:
    """The gallery's base URL: https:// added when missing; no trailing slash, ws.php, index.php or query."""
    url = url.strip()
    if url and "://" not in url:
        url = f"https://{url}"
    url = url.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    for tail in ("/ws.php", "/index.php", "/identification.php", "/admin.php"):
        if url.lower().endswith(tail):
            url = url[: -len(tail)]
    return url.rstrip("/")


def valid_api_key(key: str) -> bool:
    """Whether the text looks like a Piwigo API key (ID:secret)."""
    return bool(API_KEY_RE.match(key.strip()))


def _flatten(params: dict[str, Any]) -> list[tuple[str, str]]:
    """Query parameters, with lists as name[]=a&name[]=b and booleans as true/false, None left out."""
    out: list[tuple[str, str]] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)):
            out.extend((f"{key}[]", str(item)) for item in value)
        elif isinstance(value, bool):
            out.append((key, "true" if value else "false"))
        else:
            out.append((key, str(value)))
    return out


class PiwigoClient:
    """Talks to one Piwigo gallery with one API key."""

    def __init__(self, session: aiohttp.ClientSession, url: str, api_key: str | None) -> None:
        self._session = session
        self.url = normalize_url(url)
        self._key = (api_key or "").strip()
        self._root = urlsplit(self.url).path  # "" or "/piwigo"

    @property
    def ws_url(self) -> str:
        """The web service's address."""
        return f"{self.url}/ws.php"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._key:
            headers["X-PIWIGO-API"] = self._key
        return headers

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        form: aiohttp.FormData | None = None,
        timeout: aiohttp.ClientTimeout = TIMEOUT,
    ) -> Any:
        """One API method: its result. A form sends it as a POST (uploads)."""
        query = [("format", "json"), ("method", method), *_flatten(params or {})]
        try:
            async with self._session.request(
                "POST" if form is not None else "GET",
                self.ws_url,
                params=query,
                data=form,
                headers=self._headers(),
                timeout=timeout,
                allow_redirects=False,
            ) as resp:
                text = await resp.text()
                body = _json(text)
                if not isinstance(body, dict) or "stat" not in body:
                    if resp.status in (401, 403):
                        raise PiwigoAuthError(f"HTTP {resp.status}")
                    raise PiwigoResponseError(resp.status, f"not Piwigo's API ({_short(text)})")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise PiwigoConnectionError(str(err) or type(err).__name__) from err
        if body.get("stat") == "ok":
            return body.get("result")
        code, message = body.get("err"), str(body.get("message") or "")
        if code == 401 or str(code) == "401":
            raise PiwigoAuthError(message or "Access denied")
        raise PiwigoResponseError(code if code is not None else resp.status, message)

    # ---- reading

    async def async_get_status(self) -> dict[str, Any]:
        """The session the key opens: username, status (admin, webmaster, normal, generic, guest), sizes ..."""
        result = await self.call("pwg.session.getStatus")
        return result if isinstance(result, dict) else {}

    async def async_get_version(self) -> str | None:
        """Piwigo's version."""
        try:
            result = await self.call("pwg.getVersion")
        except PiwigoError:
            return None
        return str(result) if result else None

    async def async_albums(self, parent: int | None = None, *, recursive: bool = True) -> list[dict[str, Any]]:
        """The albums the key can see: every one (recursive), or the direct children of parent (0 or None: root)."""
        result = await self.call(
            "pwg.categories.getList",
            {"cat_id": parent or None, "recursive": recursive, "thumbnail_size": "thumb"},
        )
        cats = result.get("categories") if isinstance(result, dict) else None
        if isinstance(cats, dict):  # older Piwigo wrapped the list
            cats = cats.get("category") or cats.get("categories")
        albums = [c for c in (cats or []) if isinstance(c, dict)]
        if parent:  # Piwigo lists the parent itself first
            albums = [c for c in albums if str(c.get("id")) != str(parent)]
        return albums

    async def async_images(
        self,
        albums: list[int] | None = None,
        *,
        order: str | None = None,
        per_page: int = 100,
        page: int = 0,
        recursive: bool = True,
        min_date_available: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """(photos, total count): photos of the albums (none: every album the key can see)."""
        result = await self.call(
            "pwg.categories.getImages",
            {
                "cat_id": list(albums) if albums else None,
                "recursive": recursive,
                "order": order,
                "per_page": max(1, min(per_page, MAX_PER_PAGE)),
                "page": page,
                "f_min_date_available": min_date_available,
            },
        )
        if not isinstance(result, dict):
            return [], 0
        images = result.get("images")
        if isinstance(images, dict):  # older Piwigo wrapped the list
            images = images.get("image") or images.get("images")
        images = [i for i in (images or []) if isinstance(i, dict)]
        paging = result.get("paging") if isinstance(result.get("paging"), dict) else {}
        try:
            total = int(paging.get("total_count", len(images)))
        except (TypeError, ValueError):
            total = len(images)
        return images, total

    async def async_image_info(self, image_id: int) -> dict[str, Any]:
        """One photo: file, name, sizes, albums, tags."""
        result = await self.call("pwg.images.getInfo", {"image_id": image_id, "comments_per_page": 1})
        if not isinstance(result, dict):
            raise PiwigoResponseError(404, "image not found")
        return result

    # ---- pictures

    def local_url(self, url: str | None) -> str | None:
        """A picture's address on this gallery: its path on the configured URL, whatever scheme or host Piwigo
        wrote in it (Piwigo behind a proxy often writes http://). None for anything outside the gallery, so no other
        address is ever fetched."""
        if not url:
            return None
        parts = urlsplit(str(url))
        path = parts.path
        if not parts.netloc and not path.startswith("/"):  # relative to the gallery ("i.php?/upload/...")
            path = f"{self._root}/{path.removeprefix('./')}"
        if ".." in path or ".." in parts.query or not path.startswith(f"{self._root}/"):
            return None
        rest = path[len(self._root) :]
        return f"{self.url}{rest}" + (f"?{parts.query}" if parts.query else "")

    async def async_fetch(self, url: str) -> tuple[bytes, str]:
        """A picture of this gallery (local_url's answer): its bytes and content type."""
        try:
            async with self._session.get(url, timeout=TIMEOUT, allow_redirects=True) as resp:
                if resp.status != 200:
                    raise PiwigoResponseError(resp.status, "picture not found")
                content = b""
                async for chunk in resp.content.iter_chunked(65536):
                    content += chunk
                    if len(content) > IMAGE_MAX:
                        raise PiwigoResponseError(413, "picture too large")
                return content, resp.content_type
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise PiwigoConnectionError(str(err) or type(err).__name__) from err

    # ---- writing

    async def async_upload(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        album: int,
        *,
        name: str | None = None,
        comment: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Adds a photo to an album (pwg.images.addSimple, admin only): {"image_id", "url"}."""
        form = aiohttp.FormData()
        form.add_field("category", str(album))
        if name:
            form.add_field("name", name)
        if comment:
            form.add_field("comment", comment)
        if tags:
            form.add_field("tags", ",".join(tags))
        form.add_field("image", content, filename=filename, content_type=content_type)
        result = await self.call("pwg.images.addSimple", form=form, timeout=UPLOAD_TIMEOUT)
        result = result if isinstance(result, dict) else {}
        if result.get("image_id"):
            await self.async_upload_completed(int(result["image_id"]), album)
        return result

    async def async_upload_completed(self, image_id: int, album: int) -> None:
        """Tells Piwigo the upload is over (pwg.images.uploadCompleted, admin only), as its own uploader does. Piwigo
        13 and newer first put new photos in a waiting zone, the lounge, and add them to their albums only then, or
        after 5 minutes (lounge_max_duration); until then the photo is in no album and no list shows it. When this
        call fails, the photo still reaches its album after those 5 minutes."""
        try:
            await self.call("pwg.images.uploadCompleted", {"image_id": image_id, "category_id": album})
        except PiwigoError as err:
            LOGGER.warning("Photo %s uploaded; Piwigo will add it to album %s within 5 minutes: %s", image_id, album, err)


def _json(text: str) -> Any:
    if text.lstrip()[:1] not in ("{", "["):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _short(text: str) -> str:
    return re.sub(r"\s+", " ", text)[:120]
