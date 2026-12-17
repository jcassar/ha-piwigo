"""The random photo: picked at start, served by Home Assistant, changed on the timer or by the action.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus

from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.piwigo.const import CONF_RANDOM_ALBUMS, CONF_RANDOM_INTERVAL, CONF_RANDOM_SIZE, DOMAIN

from .conftest import PICTURE, FakePiwigo
from .test_init import entity_id


async def _setup(hass: HomeAssistant, entry: MockConfigEntry, **options) -> str:
    entry.add_to_hass(hass)
    if options:
        hass.config_entries.async_update_entry(entry, options=options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    found = entity_id(hass, entry, "image", "random_photo")
    assert found
    return found


async def test_random_photo(
    hass: HomeAssistant,
    hass_client,
    piwigo: FakePiwigo,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A random photo of the chosen albums, at the chosen size, through Home Assistant's image proxy."""
    image = await _setup(
        hass, config_entry, **{CONF_RANDOM_ALBUMS: ["3", "x"], CONF_RANDOM_INTERVAL: 2, CONF_RANDOM_SIZE: "medium"}
    )
    state = hass.states.get(image)
    assert state.attributes["id"] == 103 and state.attributes["album_names"] == ["Family / Summer"]
    first = state.state

    getimages = [c for c in aioclient_mock.mock_calls if c[1].query.get("order") == "random"]
    assert getimages[-1][1].query.getall("cat_id[]") == ["3"]

    client = await hass_client()
    resp = await client.get(state.attributes["entity_picture"])
    assert resp.status == HTTPStatus.OK and await resp.read() == PICTURE
    fetched = [str(c[1]) for c in aioclient_mock.mock_calls if "i.php" in str(c[1])]
    assert fetched == ["https://piwigo.test/i.php?/upload/2026/12/lake-me.jpg"]  # https, at the medium size
    resp = await client.get(state.attributes["entity_picture"])
    assert await resp.read() == PICTURE
    assert len([c for c in aioclient_mock.mock_calls if "i.php" in str(c[1])]) == 1  # fetched once per photo

    # The timer picks a photo again (the state is when it last changed).
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(image).state != first
    # ... and its picture's address changes with it, so browsers do not keep showing the cached photo.
    picture = hass.states.get(image).attributes["entity_picture"]
    assert picture != state.attributes["entity_picture"] and "&v=" in picture
    resp = await client.get(picture)
    assert resp.status == HTTPStatus.OK


async def test_next_random_photo_action(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """piwigo.next_random_photo shows another photo now; with no photo the entity shows none."""
    image = await _setup(hass, config_entry)
    assert hass.states.get(image).attributes["id"] == 101
    piwigo.images.reverse()
    await hass.services.async_call(DOMAIN, "next_random_photo", target={"entity_id": image}, blocking=True)
    assert hass.states.get(image).attributes["id"] == 100

    piwigo.images = []
    await hass.services.async_call(DOMAIN, "next_random_photo", target={"entity_id": image}, blocking=True)
    assert "id" not in hass.states.get(image).attributes


async def test_random_photo_failures(
    hass: HomeAssistant, hass_client, piwigo: FakePiwigo, aioclient_mock: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Piwigo failing keeps the photo shown; a picture that cannot be fetched gives none."""
    image = await _setup(hass, config_entry)
    piwigo.fail["pwg.categories.getImages"] = (500, "boom")
    await hass.services.async_call(DOMAIN, "next_random_photo", target={"entity_id": image}, blocking=True)
    assert hass.states.get(image).attributes["id"] == 101

    piwigo.fail = {}
    piwigo.images[0]["derivatives"] = {}
    piwigo.images[0]["element_url"] = "https://piwigo.test/upload/missing.jpg"
    aioclient_mock.get("https://piwigo.test/upload/missing.jpg", status=404)
    await hass.services.async_call(DOMAIN, "next_random_photo", target={"entity_id": image}, blocking=True)
    client = await hass_client()
    resp = await client.get(hass.states.get(image).attributes["entity_picture"])
    assert resp.status != HTTPStatus.OK

    piwigo.images[0]["element_url"] = None
    await hass.services.async_call(DOMAIN, "next_random_photo", target={"entity_id": image}, blocking=True)
    resp = await client.get(hass.states.get(image).attributes["entity_picture"])
    assert resp.status != HTTPStatus.OK
