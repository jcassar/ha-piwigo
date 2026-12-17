"""Set-up, sensors, the new photos event, failures, diagnostics, unloading.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY, STATE_UNAVAILABLE
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.piwigo.const import CONF_ALBUM_SENSORS, CONF_UPLOAD_KEY, DOMAIN, EVENT_NEW_PHOTOS
from custom_components.piwigo.diagnostics import async_get_config_entry_diagnostics

from .conftest import ADMIN_KEY, KEY, URL, WS, FakePiwigo, image


def entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str | None:
    """The entity_id of one of our entities, by its unique_id."""
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


def state(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str):
    found = entity_id(hass, entry, platform, key)
    assert found, key
    return hass.states.get(found)


async def refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_setup(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """The gallery's sensors, on one service device."""
    entry = setup_integration
    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, entry, "sensor", "photos").state == "4"
    assert state(hass, entry, "sensor", "albums").state == "4"
    # Since Home Assistant's midnight (US/Pacific: 08:00 on Piwigo's UTC clock): the 08:00 photo, not the 07:00 one.
    assert state(hass, entry, "sensor", "uploads_today").state == "1"
    assert state(hass, entry, "sensor", "version").state == "16.5.0"
    latest = state(hass, entry, "sensor", "latest_upload")
    assert latest.state == "2026-12-17T08:00:00+00:00"  # Piwigo's 08:00, read as UTC
    assert latest.attributes["id"] == 101  # the newest by date, not by ID
    assert latest.attributes["name"] == "The tree"
    assert latest.attributes["album_names"] == ["Family / Christmas 2026"]
    assert latest.attributes["entity_picture"].endswith("tree-th.jpg")

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    assert devices[0].manufacturer == "Piwigo" and devices[0].sw_version == "16.5.0"
    assert devices[0].configuration_url == URL
    assert entity_id(hass, entry, "sensor", "album_2") is None  # no album sensors unless chosen


async def test_album_sensors(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """An album chosen in the options gets a photo count sensor; a vanished album's is unavailable."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options={CONF_ALBUM_SENSORS: ["1", "99"]})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    family = state(hass, config_entry, "sensor", "album_1")
    assert family.state == "3"
    assert family.attributes["sub_albums"] == 2 and family.attributes["photos_in_album"] == 0
    assert family.attributes["fullname"] == "Family" and family.attributes["last_upload"].startswith("2026-12-17")
    assert family.attributes["friendly_name"].endswith("Album Family")
    assert family.attributes["entity_picture"].endswith("one-th.jpg")
    assert state(hass, config_entry, "sensor", "album_99").state == STATE_UNAVAILABLE


async def test_new_photos_event(hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry) -> None:
    """Photos added since the last reading fire piwigo_new_photos; the first reading fires nothing."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_PHOTOS, events.append)
    await refresh(hass, setup_integration)
    assert events == []

    piwigo.images.append(image(104, "snow.jpg", [2, 4], "2026-12-17 08:30:00"))
    piwigo.images.append(image(105, "sled.jpg", [2], "2026-12-17 08:31:00"))
    await refresh(hass, setup_integration)
    assert len(events) == 1
    data = events[0].data
    assert data["config_entry_id"] == setup_integration.entry_id
    assert data["count"] == 2
    assert [p["id"] for p in data["photos"]] == [105, 104]
    assert data["album_ids"] == [2, 4]
    assert [a["name"] for a in data["albums"]] == ["Christmas 2026", "Ranch"]
    assert state(hass, setup_integration, "sensor", "photos").state == "6"

    await refresh(hass, setup_integration)
    assert len(events) == 1


async def test_setup_auth_failed(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """A refused key starts a reauthentication."""
    piwigo.fail["pwg.session.getStatus"] = (401, "Invalid api_key")
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert [f["step_id"] for f in hass.config_entries.flow.async_progress()] == ["reauth_confirm"]


async def test_setup_as_guest(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """Piwigo answering as to a visitor means the key was not taken."""
    piwigo.status["status"] = "guest"
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_not_ready(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Piwigo down: retried later."""
    aioclient_mock.get(WS, exc=aiohttp.ClientError("down"))
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_update_failures(hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry) -> None:
    """A failed reading makes the sensors unavailable; a refused key starts a reauthentication."""
    entry = setup_integration
    piwigo.fail["pwg.categories.getList"] = (500, "boom")
    await refresh(hass, entry)
    assert state(hass, entry, "sensor", "photos").state == STATE_UNAVAILABLE

    piwigo.fail = {}
    await refresh(hass, entry)
    assert state(hass, entry, "sensor", "photos").state == "4"

    piwigo.fail["pwg.session.getStatus"] = (401, "Invalid api_key")
    await refresh(hass, entry)
    assert [f["step_id"] for f in hass.config_entries.flow.async_progress()] == ["reauth_confirm"]


async def test_diagnostics(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """The keys, the username and the session token are redacted."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options={CONF_UPLOAD_KEY: ADMIN_KEY})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = repr(diag)
    assert KEY not in text and ADMIN_KEY not in text and "0123456789abcdef" not in text
    assert diag["entry"][CONF_API_KEY] == "**REDACTED**"
    assert diag["status"]["username"] == "**REDACTED**"
    assert diag["upload_key"] is True
    assert diag["data"]["photos"] == 4 and diag["data"]["latest"]["id"] == 101


async def test_unload(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """Unloading removes the entities."""
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert setup_integration.state is ConfigEntryState.NOT_LOADED
