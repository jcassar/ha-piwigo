"""Config flow: the gallery's address and an API key (Piwigo 16: your profile > API keys). Options: albums with their
own sensor, the random photo, and an admin's API key for uploads.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import PiwigoAuthError, PiwigoClient, PiwigoConnectionError, PiwigoError, normalize_url, valid_api_key
from .const import (
    CONF_ALBUM_SENSORS,
    CONF_RANDOM_ALBUMS,
    CONF_RANDOM_INTERVAL,
    CONF_RANDOM_SIZE,
    CONF_UPLOAD_KEY,
    DEFAULT_RANDOM_INTERVAL,
    DEFAULT_RANDOM_SIZE,
    DEFAULT_URL,
    DOMAIN,
    LOGGER,
    SIZES,
    UPLOAD_STATUSES,
)

KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))


async def check_key(hass: HomeAssistant, url: str, key: str) -> tuple[str | None, dict[str, Any]]:
    """(error, status): opens a session with the key. The error is a strings.json key, or None."""
    if not valid_api_key(key):
        return "invalid_key_format", {}
    client = PiwigoClient(async_get_clientsession(hass), url, key)
    try:
        status = await client.async_get_status()
    except PiwigoAuthError:
        return "invalid_auth", {}
    except PiwigoConnectionError:
        return "cannot_connect", {}
    except PiwigoError:
        return "not_piwigo", {}
    except Exception:  # noqa: BLE001
        LOGGER.exception("Unexpected error checking Piwigo")
        return "unknown", {}
    if not status.get("username") or status.get("status") == "guest":
        return "invalid_auth", {}
    return None, status


async def validate(hass: HomeAssistant, raw_url: str, key: str) -> tuple[dict[str, str], dict[str, Any], dict[str, Any]]:
    """(errors, data, status)."""
    url = normalize_url(raw_url)
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return {CONF_URL: "invalid_url"}, {}, {}
    error, status = await check_key(hass, url, key)
    if error:
        field = CONF_API_KEY if error in ("invalid_auth", "invalid_key_format") else "base"
        return {field: error}, {}, {}
    return {}, {CONF_URL: url, CONF_API_KEY: key.strip()}, status


def _unique_id(url: str, status: Mapping[str, Any]) -> str:
    return f"{url.lower()}#{status.get('username')}"


def _title(url: str) -> str:
    return f"Piwigo ({urlsplit(url).hostname})"


class PiwigoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sets up a Piwigo gallery."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PiwigoOptionsFlow:
        """Album sensors, the random photo, uploads."""
        return PiwigoOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The address and the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, data, status = await validate(self.hass, user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(_unique_id(data[CONF_URL], status))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=_title(data[CONF_URL]), data=data)
        schema = vol.Schema(
            {
                vol.Required(CONF_URL, default=user_input[CONF_URL] if user_input else DEFAULT_URL): URL_SELECTOR,
                vol.Required(CONF_API_KEY): KEY_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors, description_placeholders={"example_url": DEFAULT_URL}
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Piwigo refused the key (expired or revoked)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new key for the same user."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, data, status = await validate(self.hass, entry.data[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(_unique_id(data[CONF_URL], status))
                self._abort_if_unique_id_mismatch(reason="wrong_user")
                return self.async_update_reload_and_abort(entry, data_updates=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): KEY_SELECTOR}),
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new address or key for the same user."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, data, status = await validate(self.hass, user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                # The address may change (a new host name, https); the user must stay the same.
                if (entry.unique_id or "").rsplit("#", 1)[-1] != str(status.get("username")):
                    return self.async_abort(reason="wrong_user")
                return self.async_update_reload_and_abort(
                    entry, unique_id=_unique_id(data[CONF_URL], status), title=_title(data[CONF_URL]), data_updates=data
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_URL, default=(user_input or entry.data)[CONF_URL]): URL_SELECTOR,
                vol.Required(CONF_API_KEY, default=entry.data[CONF_API_KEY]): KEY_SELECTOR,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)


class PiwigoOptionsFlow(OptionsFlowWithReload):
    """Which albums get their own sensor, where the random photo comes from and how often it changes, and an admin's
    API key for uploads (kept apart from the read key, which can stay a low-privilege user's)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        errors: dict[str, str] = {}
        if user_input is not None:
            upload_key = str(user_input.get(CONF_UPLOAD_KEY) or "").strip()
            if upload_key:
                error, status = await check_key(self.hass, entry.data[CONF_URL], upload_key)
                if error:
                    errors[CONF_UPLOAD_KEY] = error
                elif status.get("status") not in UPLOAD_STATUSES:
                    errors[CONF_UPLOAD_KEY] = "upload_not_admin"
            if not errors:
                options = {
                    CONF_ALBUM_SENSORS: list(user_input.get(CONF_ALBUM_SENSORS) or []),
                    CONF_RANDOM_ALBUMS: list(user_input.get(CONF_RANDOM_ALBUMS) or []),
                    CONF_RANDOM_INTERVAL: int(user_input[CONF_RANDOM_INTERVAL]),
                    CONF_RANDOM_SIZE: user_input[CONF_RANDOM_SIZE],
                }
                if upload_key:
                    options[CONF_UPLOAD_KEY] = upload_key
                return self.async_create_entry(data=options)
        current = {**entry.options, **(user_input or {})}
        try:
            data = entry.runtime_data.coordinator.data
            albums = sorted(data.albums, key=lambda a: a.fullname.casefold())
        except AttributeError:  # the entry not loaded
            albums = []
        choices = [SelectOptionDict(value=str(a.id), label=f"{a.fullname} ({a.total})") for a in albums]
        known = {c["value"] for c in choices}
        # An album no longer visible stays selectable, so saving the form does not drop it silently.
        for album_id in [*current.get(CONF_ALBUM_SENSORS, []), *current.get(CONF_RANDOM_ALBUMS, [])]:
            if str(album_id) not in known:
                choices.append(SelectOptionDict(value=str(album_id), label=f"#{album_id}"))
                known.add(str(album_id))
        albums_selector = SelectSelector(
            SelectSelectorConfig(options=choices, multiple=True, mode=SelectSelectorMode.DROPDOWN)
        )
        schema = vol.Schema(
            {
                vol.Optional(CONF_ALBUM_SENSORS, default=list(current.get(CONF_ALBUM_SENSORS, []))): albums_selector,
                vol.Optional(CONF_RANDOM_ALBUMS, default=list(current.get(CONF_RANDOM_ALBUMS, []))): albums_selector,
                vol.Required(
                    CONF_RANDOM_INTERVAL, default=current.get(CONF_RANDOM_INTERVAL, DEFAULT_RANDOM_INTERVAL)
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=1440, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="min")
                ),
                vol.Required(CONF_RANDOM_SIZE, default=current.get(CONF_RANDOM_SIZE, DEFAULT_RANDOM_SIZE)): SelectSelector(
                    SelectSelectorConfig(options=SIZES, mode=SelectSelectorMode.DROPDOWN, translation_key="size")
                ),
                vol.Optional(
                    CONF_UPLOAD_KEY, description={"suggested_value": current.get(CONF_UPLOAD_KEY)}
                ): KEY_SELECTOR,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
