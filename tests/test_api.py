"""The ws.php client: addresses, keys, errors, pictures, uploads.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import re

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.piwigo.api import (
    IMAGE_MAX,
    PiwigoAuthError,
    PiwigoClient,
    PiwigoConnectionError,
    PiwigoResponseError,
    _flatten,
    normalize_url,
    valid_api_key,
)
from custom_components.piwigo.coordinator import derivative, parse_datetime, server_timezone, to_album, to_photo

from .conftest import KEY, PICTURE, URL, WS, FakePiwigo


@pytest.mark.parametrize(
    ("raw", "url"),
    [
        ("piwigo.test", "https://piwigo.test"),
        ("http://192.168.1.5/piwigo/", "http://192.168.1.5/piwigo"),
        ("https://piwigo.test/ws.php?format=json", "https://piwigo.test"),
        ("https://piwigo.test/index.php?/category/2", "https://piwigo.test"),
        ("https://piwigo.test/gallery/identification.php", "https://piwigo.test/gallery"),
    ],
)
def test_normalize_url(raw: str, url: str) -> None:
    assert normalize_url(raw) == url


def test_api_key_format() -> None:
    assert valid_api_key(KEY)
    assert not valid_api_key("pkid-20261217-short:secret")
    assert not valid_api_key("abcdefghijabcdefghijabcdefghij")  # an old auth key, not an API key


def test_flatten() -> None:
    assert _flatten({"cat_id": [1, 2], "recursive": True, "order": None, "per_page": 5}) == [
        ("cat_id[]", "1"),
        ("cat_id[]", "2"),
        ("recursive", "true"),
        ("per_page", "5"),
    ]


async def test_local_url(hass: HomeAssistant) -> None:
    """Pictures are fetched from the configured address only, whatever scheme Piwigo wrote."""
    session = async_get_clientsession(hass)
    client = PiwigoClient(session, URL, KEY)
    assert client.local_url("http://piwigo.test/i.php?/upload/a-xl.jpg") == f"{URL}/i.php?/upload/a-xl.jpg"
    assert client.local_url("i.php?/upload/a-xl.jpg") == f"{URL}/i.php?/upload/a-xl.jpg"
    assert client.local_url("./_data/i/a.jpg") == f"{URL}/_data/i/a.jpg"
    assert client.local_url("http://piwigo.test/i.php?/../../etc/passwd") is None
    assert client.local_url(None) is None

    sub = PiwigoClient(session, "https://example.test/gallery", KEY)
    assert sub.local_url("http://example.test/gallery/i.php?/x.jpg") == "https://example.test/gallery/i.php?/x.jpg"
    assert sub.local_url("i.php?/x.jpg") == "https://example.test/gallery/i.php?/x.jpg"
    assert sub.local_url("https://elsewhere.test/other/x.jpg") is None


async def test_key_header(hass: HomeAssistant, piwigo: FakePiwigo, aioclient_mock: AiohttpClientMocker) -> None:
    """The key goes in Piwigo's X-PIWIGO-API header, never in the address."""
    client = PiwigoClient(async_get_clientsession(hass), URL, KEY)
    status = await client.async_get_status()
    assert status["username"] == "homeassistant"
    method, url, _data, headers = aioclient_mock.mock_calls[-1]
    assert headers["X-PIWIGO-API"] == KEY
    assert KEY not in str(url) and url.query["method"] == "pwg.session.getStatus"
    assert await client.async_get_version() == "16.5.0"
    assert client.ws_url == WS


async def test_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Refusals, errors, other pages and a dead server, each as its own exception."""
    client = PiwigoClient(async_get_clientsession(hass), URL, KEY)

    aioclient_mock.get(WS, json={"stat": "fail", "err": 401, "message": "Access denied"})
    with pytest.raises(PiwigoAuthError, match="Access denied"):
        await client.call("pwg.getInfos")
    assert await client.async_get_version() is None

    aioclient_mock.clear_requests()
    aioclient_mock.get(WS, json={"stat": "fail", "err": 1003, "message": "Missing parameters"})
    with pytest.raises(PiwigoResponseError, match="1003: Missing parameters"):
        await client.call("pwg.images.getInfo")

    aioclient_mock.clear_requests()
    aioclient_mock.get(WS, status=403, text="<html>Cloudflare says no</html>")
    with pytest.raises(PiwigoAuthError, match="403"):
        await client.call("pwg.session.getStatus")

    aioclient_mock.clear_requests()
    aioclient_mock.get(WS, status=200, text="<html>a login page</html>")
    with pytest.raises(PiwigoResponseError, match="not Piwigo's API"):
        await client.call("pwg.session.getStatus")

    aioclient_mock.clear_requests()
    aioclient_mock.get(WS, text="{not json")
    with pytest.raises(PiwigoResponseError):
        await client.call("pwg.session.getStatus")

    aioclient_mock.clear_requests()
    aioclient_mock.get(WS, exc=aiohttp.ClientError("refused"))
    with pytest.raises(PiwigoConnectionError, match="refused"):
        await client.call("pwg.session.getStatus")


async def test_odd_answers(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Older Piwigo's wrapped lists, and answers that are not what was asked for."""
    client = PiwigoClient(async_get_clientsession(hass), URL, None)
    aioclient_mock.get(
        f"{WS}?method=pwg.categories.getList",
        json={"stat": "ok", "result": {"categories": {"category": [{"id": 5, "name": "Old"}]}}},
    )
    aioclient_mock.get(
        f"{WS}?method=pwg.categories.getImages",
        json={"stat": "ok", "result": {"images": {"image": [{"id": 9}]}, "paging": {"total_count": "x"}}},
    )
    aioclient_mock.get(f"{WS}?method=pwg.images.getInfo", json={"stat": "ok", "result": None})
    aioclient_mock.get(f"{WS}?method=pwg.session.getStatus", json={"stat": "ok", "result": []})
    assert [a["id"] for a in await client.async_albums()] == [5]
    assert await client.async_images() == ([{"id": 9}], 1)
    assert await client.async_get_status() == {}
    with pytest.raises(PiwigoResponseError):
        await client.async_image_info(9)
    _method, _url, _data, headers = aioclient_mock.mock_calls[-1]
    assert "X-PIWIGO-API" not in headers  # no key: no header

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{WS}?method=pwg.categories.getImages", json={"stat": "ok", "result": None})
    assert await client.async_images([1]) == ([], 0)


async def test_fetch(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    client = PiwigoClient(async_get_clientsession(hass), URL, KEY)
    aioclient_mock.get(f"{URL}/_data/i/ok.jpg", content=PICTURE, headers={"Content-Type": "image/jpeg"})
    aioclient_mock.get(f"{URL}/_data/i/missing.jpg", status=404)
    aioclient_mock.get(f"{URL}/_data/i/huge.jpg", content=b"x" * (IMAGE_MAX + 1))
    aioclient_mock.get(re.compile(r"/_data/i/down\.jpg"), exc=aiohttp.ClientError("down"))
    assert await client.async_fetch(f"{URL}/_data/i/ok.jpg") == (PICTURE, "image/jpeg")
    with pytest.raises(PiwigoResponseError, match="404"):
        await client.async_fetch(f"{URL}/_data/i/missing.jpg")
    with pytest.raises(PiwigoResponseError, match="413"):
        await client.async_fetch(f"{URL}/_data/i/huge.jpg")
    with pytest.raises(PiwigoConnectionError):
        await client.async_fetch(f"{URL}/_data/i/down.jpg")


async def test_upload(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """pwg.images.addSimple as a multipart POST, the method in the address so the key header is taken."""
    client = PiwigoClient(async_get_clientsession(hass), URL, KEY)
    aioclient_mock.post(WS, json={"stat": "ok", "result": {"image_id": 7, "url": f"{URL}/picture.php?/7"}})
    aioclient_mock.get(WS, json={"stat": "ok", "result": {"moved_from_lounge": [{"image_id": "7", "category_id": "4"}]}})
    result = await client.async_upload(PICTURE, "door.jpg", "image/jpeg", 4, name="Door", comment="Hi", tags=["a", "b"])
    assert result == {"image_id": 7, "url": f"{URL}/picture.php?/7"}
    # Then pwg.images.uploadCompleted, so Piwigo takes the photo out of its lounge into the album.
    method, url, _, headers = aioclient_mock.mock_calls[-1]
    assert url.query["method"] == "pwg.images.uploadCompleted" and headers["X-PIWIGO-API"] == KEY
    assert url.query["image_id"] == "7" and url.query["category_id"] == "4"
    method, url, data, headers = aioclient_mock.mock_calls[-2]
    assert method.lower() == "post" and url.query["method"] == "pwg.images.addSimple"
    assert isinstance(data, aiohttp.FormData) and headers["X-PIWIGO-API"] == KEY
    fields = {f[0]["name"]: f[2] for f in data._fields}
    assert fields["category"] == "4" and fields["name"] == "Door" and fields["tags"] == "a,b"
    assert fields["image"] == PICTURE

    aioclient_mock.clear_requests()
    aioclient_mock.post(WS, json={"stat": "ok", "result": True})
    assert await client.async_upload(PICTURE, "x.jpg", "image/jpeg", 4) == {}


def test_parsing() -> None:
    """Dates in Home Assistant's zone, odd values, sizes falling back to larger ones."""
    assert parse_datetime("2026-12-17 08:00:00").hour == 8
    assert parse_datetime("2026-12-17T08:00:00+00:00").utcoffset().total_seconds() == 0
    assert parse_datetime("") is None and parse_datetime(None) is None and parse_datetime("soon") is None
    raw = {"derivatives": {"xlarge": {"url": "u-xl"}, "thumb": None}, "element_url": "orig"}
    assert derivative(raw, "medium") == "u-xl"
    assert derivative(raw, "xxlarge") == "orig"
    assert derivative({}, "unknown") is None
    album = to_album({"id": "7", "name": " A ", "id_uppercat": "0", "nb_images": "x"})
    assert (album.id, album.name, album.fullname, album.parent, album.photos, album.total) == (7, "A", "A", None, 0, 0)
    photo = to_photo({"id": 3, "file": "a.jpg", "categories": {"category": [{"id": "2"}]}, "width": None})
    assert (photo.name, photo.albums, photo.width) == ("a.jpg", [2], None)


def test_server_timezone() -> None:
    """Piwigo's zone from its clock against ours (frozen at 2026-12-17 09:00 UTC), to the quarter hour."""
    assert server_timezone("2026-12-17 09:00:04").utcoffset(None).total_seconds() == 0
    assert server_timezone("2026-12-17 03:00:00").utcoffset(None).total_seconds() == -6 * 3600
    assert server_timezone("2026-12-17 14:44:00").utcoffset(None).total_seconds() == 5.75 * 3600
    assert server_timezone("2026-12-19 09:00:00") is None  # a clock that far off is not a zone
    assert server_timezone(None) is None
    utc = server_timezone("2026-12-17 09:00:00")
    assert parse_datetime("2026-12-17 08:00:00", utc).isoformat() == "2026-12-17T08:00:00+00:00"
