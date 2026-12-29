"""Fixtures: a made-up Piwigo gallery answering ws.php on a mocked HTTP session.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
try:  # The newest test harness patches habluetooth.util.recover_adapter, which newer habluetooth releases dropped.
    import habluetooth.util as _habluetooth_util

    if not hasattr(_habluetooth_util, "recover_adapter"):  # pragma: no cover
        async def _recover_adapter(*args: Any, **kwargs: Any) -> bool:
            return False

        _habluetooth_util.recover_adapter = _recover_adapter
except ImportError:  # pragma: no cover
    pass
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.piwigo.const import DOMAIN

URL = "https://piwigo.test"
WS = f"{URL}/ws.php"
KEY = "pkid-20261217-abcdefghij0123456789:" + "a1" * 20
ADMIN_KEY = "pkid-20261217-zyxwvutsrq9876543210:" + "b2" * 20
PICTURE = b"\xff\xd8\xff\xe0 a made-up jpeg"
NOW = "2026-12-17 09:00:00"


def derivatives(stem: str) -> dict[str, Any]:
    """Piwigo's derivative list, with the http:// address Piwigo writes behind a proxy."""
    sizes = {"square": "sq", "thumb": "th", "medium": "me", "xlarge": "xl", "xxlarge": "xx"}
    return {
        size: {"url": f"http://piwigo.test/i.php?/upload/2026/12/{stem}-{tag}.jpg", "width": 100, "height": 75}
        for size, tag in sizes.items()
    }


ALBUMS: list[dict[str, Any]] = [
    {"id": 1, "name": "Family", "id_uppercat": None, "nb_images": 0, "total_nb_images": 3,
     "nb_categories": 2, "date_last": None, "max_date_last": "2026-12-17 08:00:00",
     "url": f"{URL}/index.php?/category/1", "tn_url": f"{URL}/i.php?/upload/2026/12/one-th.jpg"},
    {"id": 2, "name": "Christmas 2026", "id_uppercat": "1", "nb_images": 2,
     "total_nb_images": 2, "nb_categories": 0, "date_last": "2026-12-17 08:00:00",
     "max_date_last": "2026-12-17 08:00:00", "url": f"{URL}/index.php?/category/2", "tn_url": None},
    {"id": 3, "name": "Summer", "id_uppercat": "1", "nb_images": 1,
     "total_nb_images": 1, "nb_categories": 0, "date_last": "2026-07-04 12:00:00",
     "max_date_last": "2026-07-04 12:00:00", "url": f"{URL}/index.php?/category/3", "tn_url": None},
    {"id": 4, "name": "Ranch", "id_uppercat": None, "nb_images": 2, "total_nb_images": 2,
     "nb_categories": 0, "date_last": "2026-12-17 07:00:00", "max_date_last": "2026-12-17 07:00:00",
     "url": f"{URL}/index.php?/category/4", "tn_url": None},
]


def image(image_id: int, file: str, albums: list[int], date: str, *, name: str | None = None) -> dict[str, Any]:
    stem = file.rsplit(".", 1)[0]
    return {
        "id": image_id,
        "file": file,
        "name": name if name is not None else stem,
        "comment": None,
        "date_available": date,
        "date_creation": "2026-12-16 18:30:00",
        "width": 4000,
        "height": 3000,
        "page_url": f"{URL}/picture.php?/{image_id}",
        "element_url": f"http://piwigo.test/upload/2026/12/{file}",
        "derivatives": derivatives(stem),
        "categories": [{"id": a, "url": f"{URL}/index.php?/category/{a}"} for a in albums],
    }


IMAGES: list[dict[str, Any]] = [
    image(101, "tree.jpg", [2], "2026-12-17 08:00:00", name="The tree"),
    image(102, "horses.jpg", [2, 4], "2026-12-17 07:00:00"),
    image(103, "lake.mp4", [3], "2026-07-04 12:00:00"),
    image(100, "barn.jpg", [4], "2026-12-01 10:00:00"),
]


class FakePiwigo:
    """Piwigo's ws.php, by method. Tests change its data, or set fail = {method: (err, message)}."""

    def __init__(self) -> None:
        self.status: dict[str, Any] = {
            "username": "homeassistant",
            "status": "generic",
            "theme": "modus",
            "language": "en_US",
            "pwg_token": "0123456789abcdef",
            "charset": "utf-8",
            "current_datetime": NOW,
            "version": "16.5.0",
            "available_sizes": ["square", "thumb", "medium", "xlarge", "xxlarge"],
        }
        self.admin_status = {**self.status, "username": "admin", "status": "webmaster"}
        self.albums = copy.deepcopy(ALBUMS)
        self.images = copy.deepcopy(IMAGES)
        self.fail: dict[str, tuple[int, str]] = {}
        self.uploads: list[Any] = []
        self.completed: list[tuple[str, str]] = []  # (image_id, category_id) of pwg.images.uploadCompleted

    def _descendants(self, album_id: int) -> set[int]:
        out = {album_id}
        for album in self.albums:
            if album["id_uppercat"] is not None and int(album["id_uppercat"]) in out:
                out.add(album["id"])
        return out

    def result(self, method: str, query: Any, key: str | None) -> Any:
        if method in self.fail:
            code, message = self.fail[method]
            return {"stat": "fail", "err": code, "message": message}
        if method == "pwg.session.getStatus":
            if key == ADMIN_KEY:
                return {"stat": "ok", "result": self.admin_status}
            return {"stat": "ok", "result": self.status}
        if method == "pwg.getVersion":
            return {"stat": "ok", "result": "16.5.0"}
        if method == "pwg.categories.getList":
            parent = query.get("cat_id")
            if query.get("recursive") == "true":
                cats = self.albums
            elif parent:
                own = [a for a in self.albums if a["id"] == int(parent)]
                cats = own + [a for a in self.albums if a["id_uppercat"] == parent]
            else:
                cats = [a for a in self.albums if a["id_uppercat"] is None]
            return {"stat": "ok", "result": {"categories": cats}}
        if method == "pwg.categories.getImages":
            images = list(self.images)
            cats = [int(c) for c in query.getall("cat_id[]", [])]
            if cats:
                wanted: set[int] = set()
                for cat in cats:
                    wanted |= self._descendants(cat) if query.get("recursive") == "true" else {cat}
                images = [i for i in images if wanted & {c["id"] for c in i["categories"]}]
            if query.get("f_min_date_available"):
                images = [i for i in images if i["date_available"] >= query["f_min_date_available"]]
            if query.get("order") == "id desc":
                images.sort(key=lambda i: -i["id"])
            elif query.get("order") == "date_available desc, id desc":
                images.sort(key=lambda i: (i["date_available"], i["id"]), reverse=True)
            per_page, page = int(query.get("per_page", 100)), int(query.get("page", 0))
            shown = images[page * per_page : (page + 1) * per_page]
            return {
                "stat": "ok",
                "result": {
                    "paging": {"page": page, "per_page": per_page, "count": len(shown), "total_count": len(images)},
                    "images": shown,
                },
            }
        if method == "pwg.images.getInfo":
            found = [i for i in self.images if str(i["id"]) == query.get("image_id")]
            if not found:
                return {"stat": "fail", "err": 404, "message": "image_id not found"}
            return {"stat": "ok", "result": found[0]}
        if method == "pwg.images.uploadCompleted":  # empties the lounge: the photo goes to its album
            if key != ADMIN_KEY and self.status["status"] not in ("admin", "webmaster"):
                return {"stat": "fail", "err": 401, "message": "Access denied"}
            self.completed.append((query.get("image_id"), query.get("category_id")))
            return {"stat": "ok", "result": {"moved_from_lounge": [], "category": {"id": query.get("category_id")}}}
        if method == "pwg.images.addSimple":
            if key != ADMIN_KEY and self.status["status"] not in ("admin", "webmaster"):
                return {"stat": "fail", "err": 401, "message": "Access denied"}
            return {"stat": "ok", "result": {"image_id": 200, "url": f"{URL}/picture.php?/200"}}
        return {"stat": "fail", "err": 501, "message": "Method name is not valid"}  # pragma: no cover


@pytest.fixture
def piwigo(aioclient_mock: AiohttpClientMocker) -> FakePiwigo:
    """The made-up gallery, answering every ws.php call and the pictures."""
    fake = FakePiwigo()

    async def answer(method: str, url: Any, data: Any) -> AiohttpClientMockResponse:
        key = None
        # The mocker records the headers of each call; the last one is this call.
        key = (aioclient_mock.mock_calls[-1][3] or {}).get("X-PIWIGO-API")
        if method.upper() == "POST":
            fake.uploads.append(data)
        body = fake.result(url.query.get("method", ""), url.query, key)
        return AiohttpClientMockResponse(method, url, json=body)

    aioclient_mock.get(WS, side_effect=answer)
    aioclient_mock.post(WS, side_effect=answer)
    aioclient_mock.get(re.compile(r"^https://piwigo\.test/i\.php\?"), content=PICTURE, headers={"Content-Type": "image/jpeg"})
    return fake


@pytest.fixture(autouse=True)
def piwigo_clock(freezer: Any) -> None:
    """Now is NOW on Piwigo's clock, which runs in UTC (Home Assistant's tests run in US/Pacific)."""
    freezer.move_to(f"{NOW}+00:00")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Lets Home Assistant load the integration from custom_components."""
    return


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A gallery set up with a low-privilege user's key."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Piwigo (piwigo.test)",
        data={CONF_URL: URL, CONF_API_KEY: KEY},
        unique_id=f"{URL}#homeassistant",
    )


@pytest.fixture
async def setup_integration(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> MockConfigEntry:
    """The gallery, set up and loaded."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
