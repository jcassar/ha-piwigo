"""Diagnostics: the settings without the keys, the session the key opens, and the latest reading.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .const import CONF_UPLOAD_KEY
from .coordinator import PiwigoConfigEntry

TO_REDACT = {CONF_API_KEY, CONF_UPLOAD_KEY, "pwg_token", "username", "email"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: PiwigoConfigEntry) -> dict[str, Any]:
    """The diagnostics of one gallery."""
    runtime = entry.runtime_data
    coordinator = runtime.coordinator
    data = coordinator.data
    out: dict[str, Any] = {
        "entry": dict(entry.data),
        "options": dict(entry.options),
        "version": runtime.version,
        "status": runtime.status,
        "upload_key": runtime.upload_client is not None,
        "last_update_success": coordinator.last_update_success,
        "data": None
        if data is None
        else {
            "photos": data.photos,
            "uploads_today": data.uploads_today,
            "albums": [album.as_dict() for album in data.albums],
            "latest": asdict(data.latest) if data.latest else None,
        },
    }
    return async_redact_data(out, TO_REDACT)
