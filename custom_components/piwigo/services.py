"""Actions: piwigo.upload (a file or a camera snapshot to an album) and piwigo.next_random_photo.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.image import DOMAIN as IMAGE_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
from homeassistant.util import dt as dt_util

from .api import PiwigoAuthError, PiwigoClient, PiwigoError
from .const import ATTR_CONFIG_ENTRY_ID, DOMAIN, UPLOAD_STATUSES
from .coordinator import PiwigoConfigEntry

SERVICE_UPLOAD = "upload"
SERVICE_NEXT_RANDOM_PHOTO = "next_random_photo"

ATTR_ALBUM_ID = "album_id"
ATTR_FILE = "file"
ATTR_CAMERA = "camera"
ATTR_NAME = "name"
ATTR_COMMENT = "comment"
ATTR_TAGS = "tags"

# Largest file piwigo.upload reads (Piwigo's own limit is usually lower: PHP's upload_max_filesize).
MAX_UPLOAD = 100 * 1024 * 1024

UPLOAD_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
            vol.Required(ATTR_ALBUM_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Exclusive(ATTR_FILE, "source"): cv.string,
            vol.Exclusive(ATTR_CAMERA, "source"): cv.entity_id,
            vol.Optional(ATTR_NAME): cv.string,
            vol.Optional(ATTR_COMMENT): cv.string,
            vol.Optional(ATTR_TAGS): vol.All(cv.ensure_list, [cv.string]),
        }
    ),
    cv.has_at_least_one_key(ATTR_FILE, ATTR_CAMERA),
)


def _entry(hass: HomeAssistant, entry_id: str | None) -> PiwigoConfigEntry:
    """The gallery the action is for: the one named, or the only one."""
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    if entry_id:
        entries = [e for e in entries if e.entry_id == entry_id]
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_not_found")
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_not_found")
    if len(entries) > 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_ambiguous")
    return entries[0]


def _upload_client(entry: PiwigoConfigEntry) -> PiwigoClient:
    """The admin's client: the options' upload key, else the main key when its user is an admin."""
    runtime = entry.runtime_data
    if runtime.upload_client is not None:
        return runtime.upload_client
    if runtime.status.get("status") in UPLOAD_STATUSES:
        return runtime.client
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="upload_needs_admin")


def _read(path: Path) -> bytes:
    if path.stat().st_size > MAX_UPLOAD:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="file_too_large")
    return path.read_bytes()


async def _snapshot(hass: HomeAssistant, entity_id: str) -> tuple[bytes, str]:  # pragma: no cover
    """A camera's snapshot: (content, content type). Camera is imported only when used (it needs PyTurboJPEG)."""
    from homeassistant.components.camera import async_get_image  # noqa: PLC0415

    image = await async_get_image(hass, entity_id)
    return image.content, image.content_type


async def _source(hass: HomeAssistant, call: ServiceCall) -> tuple[bytes, str, str]:
    """(content, file name, content type) of the file or the camera's snapshot."""
    if ATTR_CAMERA in call.data:
        entity_id = call.data[ATTR_CAMERA]
        try:
            content, content_type = await _snapshot(hass, entity_id)
        except HomeAssistantError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="snapshot_failed",
                translation_placeholders={"entity_id": entity_id, "error": str(err)},
            ) from err
        content_type = content_type or "image/jpeg"
        ext = mimetypes.guess_extension(content_type) or ".jpg"
        stamp = dt_util.now().strftime("%Y%m%d-%H%M%S")
        return content, f"{entity_id.split('.', 1)[-1]}_{stamp}{'.jpg' if ext == '.jpe' else ext}", content_type
    path = Path(call.data[ATTR_FILE])
    if not hass.config.is_allowed_path(str(path)):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="file_not_allowed", translation_placeholders={"file": str(path)}
        )
    try:
        content = await hass.async_add_executor_job(_read, path)
    except OSError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="file_unreadable",
            translation_placeholders={"file": str(path), "error": err.strerror or str(err)},
        ) from err
    return content, path.name, mimetypes.guess_type(path.name)[0] or "application/octet-stream"


async def _async_upload(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    entry = _entry(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    client = _upload_client(entry)
    content, filename, content_type = await _source(hass, call)
    try:
        result = await client.async_upload(
            content,
            filename,
            content_type,
            call.data[ATTR_ALBUM_ID],
            name=call.data.get(ATTR_NAME),
            comment=call.data.get(ATTR_COMMENT),
            tags=call.data.get(ATTR_TAGS),
        )
    except PiwigoAuthError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="upload_refused") from err
    except PiwigoError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="upload_failed", translation_placeholders={"error": str(err)}
        ) from err
    await entry.runtime_data.coordinator.async_request_refresh()
    response: dict[str, Any] = {"image_id": result.get("image_id"), "url": result.get("url"), "file": filename}
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Registers the actions once, for every gallery."""
    hass.services.async_register(
        DOMAIN, SERVICE_UPLOAD, _async_upload, schema=UPLOAD_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_NEXT_RANDOM_PHOTO,
        entity_domain=IMAGE_DOMAIN,
        schema=None,
        func="async_next_photo",
    )
