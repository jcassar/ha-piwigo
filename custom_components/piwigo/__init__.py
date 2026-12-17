"""The Piwigo integration: your photo gallery in Home Assistant.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import PiwigoAuthError, PiwigoClient, PiwigoError
from .const import CONF_UPLOAD_KEY, DOMAIN
from .coordinator import PiwigoConfigEntry, PiwigoCoordinator, PiwigoRuntime
from .frontend import async_register_frontend
from .services import async_setup_services
from .websocket import async_register_websocket

PLATFORMS: list[Platform] = [Platform.IMAGE, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registers the actions (piwigo.upload, piwigo.next_random_photo), and the frame card with its websocket
    commands and photo view."""
    async_setup_services(hass)
    async_register_websocket(hass)
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PiwigoConfigEntry) -> bool:
    """Connects to one gallery with one API key."""
    session = async_get_clientsession(hass)
    client = PiwigoClient(session, entry.data[CONF_URL], entry.data[CONF_API_KEY])
    try:
        status = await client.async_get_status()
    except PiwigoAuthError as err:
        raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
    except PiwigoError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    if status.get("status") == "guest":  # the key was not taken: Piwigo answered as to a visitor
        raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed")
    upload_key = entry.options.get(CONF_UPLOAD_KEY)
    coordinator = PiwigoCoordinator(hass, entry, client)
    entry.runtime_data = PiwigoRuntime(
        client=client,
        status=status,
        version=await client.async_get_version() or status.get("version"),
        coordinator=coordinator,
        upload_client=PiwigoClient(session, entry.data[CONF_URL], upload_key) if upload_key else None,
    )
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PiwigoConfigEntry) -> bool:
    """Disconnects."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
