"""Config flow: set-up, errors, reauthentication, reconfiguration, options.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from unittest.mock import patch

import aiohttp
import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.piwigo.const import (
    CONF_ALBUM_SENSORS,
    CONF_RANDOM_ALBUMS,
    CONF_RANDOM_INTERVAL,
    CONF_RANDOM_SIZE,
    CONF_UPLOAD_KEY,
    DOMAIN,
)

from .conftest import ADMIN_KEY, KEY, URL, WS, FakePiwigo

OTHER_KEY = "pkid-20261217-0000000000aaaaaaaaaa:" + "c3" * 20


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_user_flow(hass: HomeAssistant, piwigo: FakePiwigo) -> None:
    """The address (without https://, with /index.php) and the key: the entry is made."""
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: "piwigo.test/index.php", CONF_API_KEY: f"  {KEY} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Piwigo (piwigo.test)"
    assert result["data"] == {CONF_URL: URL, CONF_API_KEY: KEY}
    assert result["result"].unique_id == f"{URL}#homeassistant"


@pytest.mark.parametrize(
    ("url", "key", "fail", "field", "error"),
    [
        ("ftp://piwigo.test", KEY, None, CONF_URL, "invalid_url"),
        (URL, "not-a-key", None, CONF_API_KEY, "invalid_key_format"),
        (URL, KEY, (401, "Invalid api_key"), CONF_API_KEY, "invalid_auth"),
        (URL, KEY, (500, "boom"), "base", "not_piwigo"),
    ],
)
async def test_user_errors(
    hass: HomeAssistant, piwigo: FakePiwigo, url: str, key: str, fail, field: str, error: str
) -> None:
    """Each mistake is shown on its field."""
    if fail:
        piwigo.fail["pwg.session.getStatus"] = fail
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: url, CONF_API_KEY: key})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {field: error}


async def test_user_guest(hass: HomeAssistant, piwigo: FakePiwigo) -> None:
    """Piwigo answering as to a visitor: the key was not taken."""
    piwigo.status["status"] = "guest"
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY})
    assert result["errors"] == {CONF_API_KEY: "invalid_auth"}


async def test_user_cannot_connect(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(WS, exc=aiohttp.ClientError("down"))
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_unknown(hass: HomeAssistant, piwigo: FakePiwigo) -> None:
    with patch("custom_components.piwigo.api.PiwigoClient.async_get_status", side_effect=RuntimeError):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY}
        )
    assert result["errors"] == {"base": "unknown"}


async def test_not_piwigo(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A web page answering instead of ws.php."""
    aioclient_mock.get(WS, text="<html>Hello</html>")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY})
    assert result["errors"] == {"base": "not_piwigo"}


async def test_already_configured(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    config_entry.add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry) -> None:
    """A new key for the same user is saved; a key of another user is refused."""
    entry = setup_integration
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "bad"})
    assert result["errors"] == {CONF_API_KEY: "invalid_key_format"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: OTHER_KEY})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == OTHER_KEY

    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: ADMIN_KEY})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "wrong_user"


async def test_reconfigure(hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry) -> None:
    """A new address for the same user is saved; another user's key is refused."""
    entry = setup_integration
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "ftp://x", CONF_API_KEY: KEY})
    assert result["errors"] == {CONF_URL: "invalid_url"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: f"{URL}/ws.php?format=json", CONF_API_KEY: OTHER_KEY}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_URL: URL, CONF_API_KEY: OTHER_KEY}

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: ADMIN_KEY})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "wrong_user"


async def test_options(hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry) -> None:
    """Albums, the random photo, and an admin's upload key (checked)."""
    entry = setup_integration
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    labels = [o["label"] for o in result["data_schema"].schema[CONF_ALBUM_SENSORS].config["options"]]
    assert labels == ["Family (3)", "Family / Christmas 2026 (2)", "Family / Summer (1)", "Ranch (2)"]
    form = {CONF_ALBUM_SENSORS: ["2"], CONF_RANDOM_ALBUMS: ["1"], CONF_RANDOM_INTERVAL: 10, CONF_RANDOM_SIZE: "large"}

    result = await hass.config_entries.options.async_configure(result["flow_id"], {**form, CONF_UPLOAD_KEY: KEY})
    assert result["errors"] == {CONF_UPLOAD_KEY: "upload_not_admin"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**form, CONF_UPLOAD_KEY: "x"})
    assert result["errors"] == {CONF_UPLOAD_KEY: "invalid_key_format"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**form, CONF_UPLOAD_KEY: ADMIN_KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {**form, CONF_UPLOAD_KEY: ADMIN_KEY}
    await hass.async_block_till_done()
    assert entry.runtime_data.upload_client is not None  # reloaded with the upload key

    # Emptying the key turns uploads off; an album no longer visible stays selectable.
    piwigo.albums = piwigo.albums[:1]
    await entry.runtime_data.coordinator.async_refresh()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    labels = [o["label"] for o in result["data_schema"].schema[CONF_ALBUM_SENSORS].config["options"]]
    assert labels == ["Family (3)", "#2"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**form, CONF_UPLOAD_KEY: ""})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_UPLOAD_KEY not in entry.options


async def test_options_entry_not_loaded(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """The options open even when the gallery is not loaded (no album list then)."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"].schema[CONF_ALBUM_SENSORS].config["options"] == []
