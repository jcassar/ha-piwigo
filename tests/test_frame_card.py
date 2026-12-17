"""The frame card: its registration, its websocket commands, and the photo view behind its signed addresses.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from http import HTTPStatus
from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.piwigo.const import DOMAIN, PHOTO_URLS_KEPT
from custom_components.piwigo.frontend import FRAME_CARD_FILE, async_register_frontend, remember_photo_url

from .conftest import KEY, PICTURE, URL, FakePiwigo


@pytest.fixture
async def frame(hass: HomeAssistant, setup_integration: MockConfigEntry) -> MockConfigEntry:
    """The gallery, with the card and its photo view registered as with a frontend."""
    hass.config.components.add("frontend")
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        await async_register_frontend(hass)
    assert add_js.call_args[0][1].startswith("/piwigo/piwigo-frame-card.js?v=")
    return setup_integration


def picture_fetches(aioclient_mock: AiohttpClientMocker) -> list[str]:
    return [str(c[1]) for c in aioclient_mock.mock_calls if "i.php" in str(c[1])]


async def test_card_file() -> None:
    """The card's file defines the card and lists it in the card picker."""
    text = FRAME_CARD_FILE.read_text(encoding="utf-8")
    assert 'customElements.define("piwigo-frame-card"' in text and "window.customCards" in text
    assert "piwigo/random_photos" in text


async def test_not_registered_without_frontend(hass: HomeAssistant) -> None:
    assert "frontend" not in hass.config.components
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        await async_register_frontend(hass)
    add_js.assert_not_called()


async def test_card_served(hass: HomeAssistant, frame: MockConfigEntry, hass_client) -> None:
    client = await hass_client()
    resp = await client.get("/piwigo/piwigo-frame-card.js?v=1")
    assert resp.status == HTTPStatus.OK
    assert "piwigo-frame-card" in await resp.text()
    # Browsers must ask each time, so an update reaches them on a refresh; unchanged, a 304.
    assert resp.headers["Cache-Control"] == "no-cache" and resp.content_type == "text/javascript"
    etag = resp.headers["ETag"]
    resp = await client.get("/piwigo/piwigo-frame-card.js", headers={"If-None-Match": etag})
    assert resp.status == HTTPStatus.NOT_MODIFIED


async def test_galleries(hass: HomeAssistant, frame: MockConfigEntry, hass_ws_client) -> None:
    """Each gallery with its albums by full name, for the card's settings."""
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/galleries"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    (gallery,) = msg["result"]["galleries"]
    assert gallery["entry_id"] == frame.entry_id and gallery["title"] == "Piwigo (piwigo.test)"
    assert [a["name"] for a in gallery["albums"]] == ["Family", "Family / Christmas 2026", "Family / Summer", "Ranch"]
    assert gallery["albums"][0] == {"id": 1, "name": "Family", "photos": 3}


async def test_random_photos(
    hass: HomeAssistant,
    frame: MockConfigEntry,
    hass_ws_client,
    hass_client_no_auth,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Random photos of the albums, each at an address signed for the browser, served by Home Assistant."""
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/random_photos", "albums": [4], "size": "medium", "count": 5})
    msg = await ws.receive_json()
    assert msg["success"], msg
    photos = msg["result"]["photos"]
    assert {p["id"] for p in photos} == {100, 102} and msg["result"]["total"] == 2
    horses = next(p for p in photos if p["id"] == 102)
    assert horses["album_names"] == ["Family / Christmas 2026", "Ranch"]
    assert horses["width"] == 4000 and horses["page_url"] == f"{URL}/picture.php?/102"
    assert horses["url"].startswith(f"/api/piwigo/photo/{frame.entry_id}/102/medium?authSig=")
    call = [c for c in aioclient_mock.mock_calls if c[1].query.get("order") == "random"][-1]
    assert call[1].query.getall("cat_id[]") == ["4"] and call[1].query["per_page"] == "5"

    client = await hass_client_no_auth()
    resp = await client.get(horses["url"])
    assert resp.status == HTTPStatus.OK and await resp.read() == PICTURE
    assert resp.headers["Content-Type"] == "image/jpeg" and "max-age" in resp.headers["Cache-Control"]
    # The address picked was remembered: no pwg.images.getInfo call, the medium size fetched.
    assert not [c for c in aioclient_mock.mock_calls if c[1].query.get("method") == "pwg.images.getInfo"]
    assert picture_fetches(aioclient_mock)[-1] == "https://piwigo.test/i.php?/upload/2026/12/horses-me.jpg"

    # Unsigned, the view needs a signed-in user.
    resp = await client.get(f"/api/piwigo/photo/{frame.entry_id}/102/medium")
    assert resp.status == HTTPStatus.UNAUTHORIZED


async def test_random_photos_every_album(hass: HomeAssistant, frame: MockConfigEntry, hass_ws_client) -> None:
    """Without albums, every photo; by gallery title too."""
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/random_photos", "entry": "Piwigo (piwigo.test)"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    assert len(msg["result"]["photos"]) == 4 and msg["result"]["total"] == 4
    assert msg["result"]["photos"][0]["url"].split("?")[0].endswith("/xlarge")


async def test_random_photos_errors(
    hass: HomeAssistant, frame: MockConfigEntry, piwigo: FakePiwigo, hass_ws_client
) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/random_photos", "entry": "nope"})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "not_found"

    piwigo.fail["pwg.categories.getImages"] = (500, "boom")
    await ws.send_json({"id": 2, "type": "piwigo/random_photos"})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "piwigo_error"

    await ws.send_json({"id": 3, "type": "piwigo/random_photos", "size": "huge"})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "invalid_format"


async def test_random_photos_skips_outside_pictures(
    hass: HomeAssistant, frame: MockConfigEntry, piwigo: FakePiwigo, hass_ws_client
) -> None:
    """A photo whose picture is outside the gallery is left out, never fetched."""
    for img in piwigo.images:
        if img["id"] == 100:
            img["derivatives"] = {}
            img["element_url"] = "https://piwigo.test/upload/../../etc/barn.jpg"
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/random_photos", "albums": [4]})
    msg = await ws.receive_json()
    assert [p["id"] for p in msg["result"]["photos"]] == [102]


async def test_photo_view(
    hass: HomeAssistant, frame: MockConfigEntry, piwigo: FakePiwigo, hass_client, aioclient_mock: AiohttpClientMocker
) -> None:
    """Signed in, any photo the key can see, its address asked of Piwigo when not picked before; 404 otherwise."""
    client = await hass_client()
    base = f"/api/piwigo/photo/{frame.entry_id}"
    resp = await client.get(f"{base}/101/xxlarge")
    assert resp.status == HTTPStatus.OK and await resp.read() == PICTURE
    assert picture_fetches(aioclient_mock)[-1] == "https://piwigo.test/i.php?/upload/2026/12/tree-xx.jpg"
    infos = [c for c in aioclient_mock.mock_calls if c[1].query.get("method") == "pwg.images.getInfo"]
    assert len(infos) == 1
    resp = await client.get(f"{base}/101/xxlarge")  # remembered now
    assert resp.status == HTTPStatus.OK
    assert len([c for c in aioclient_mock.mock_calls if c[1].query.get("method") == "pwg.images.getInfo"]) == 1

    for path in (
        f"{base}/999/xlarge",  # no such photo
        f"{base}/101/huge",  # no such size
        f"{base}/abc/xlarge",
        "/api/piwigo/photo/nope/101/xlarge",  # no such gallery
    ):
        assert (await client.get(path)).status == HTTPStatus.NOT_FOUND, path

    # A picture outside the gallery is never fetched.
    for img in piwigo.images:
        if img["id"] == 100:
            img["derivatives"] = {}
            img["element_url"] = "https://piwigo.test/upload/../../etc/barn.jpg"
    assert (await client.get(f"{base}/100/xlarge")).status == HTTPStatus.NOT_FOUND
    assert not [u for u in picture_fetches(aioclient_mock) if "etc" in u]

    # Unloaded, the gallery gives nothing.
    await hass.config_entries.async_unload(frame.entry_id)
    assert (await client.get(f"{base}/101/xxlarge")).status == HTTPStatus.NOT_FOUND


async def test_photo_urls_kept(hass: HomeAssistant, frame: MockConfigEntry) -> None:
    """The remembered addresses are capped, the oldest forgotten first; one used again moves to the end."""
    for i in range(PHOTO_URLS_KEPT + 3):
        remember_photo_url(frame, i, "xlarge", f"u{i}")
    remember_photo_url(frame, 3, "xlarge", "u3")
    urls = frame.runtime_data.photo_urls
    assert len(urls) == PHOTO_URLS_KEPT
    assert (0, "xlarge") not in urls and next(reversed(urls)) == (3, "xlarge")


async def test_no_gallery(hass: HomeAssistant, hass_ws_client, piwigo: FakePiwigo) -> None:
    """With two galleries and none named, the card must say which."""
    for n in (1, 2):
        entry = MockConfigEntry(
            domain=DOMAIN, title=f"G{n}", data={"url": URL, "api_key": KEY}, unique_id=f"{URL}#u{n}"
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "piwigo/random_photos"})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "not_found"
    await ws.send_json({"id": 2, "type": "piwigo/galleries"})
    msg = await ws.receive_json()
    assert [g["title"] for g in msg["result"]["galleries"]] == ["G1", "G2"]
