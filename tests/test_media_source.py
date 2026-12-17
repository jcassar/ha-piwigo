"""The media source: albums, sub-albums, photos and videos, one or two galleries, failures.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import pytest

from homeassistant.components import media_source
from homeassistant.components.media_player import BrowseError
from homeassistant.components.media_source import Unresolvable
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.piwigo.const import DOMAIN

from .conftest import FakePiwigo, image

ROOT = "media-source://piwigo"


@pytest.fixture
async def media(hass: HomeAssistant, setup_integration: MockConfigEntry) -> MockConfigEntry:
    assert await async_setup_component(hass, "media_source", {})
    await hass.async_block_till_done()
    return setup_integration


async def test_browse(hass: HomeAssistant, media: MockConfigEntry) -> None:
    """One gallery: its top albums at the root; an album shows its sub-albums, then its photos."""
    root = await media_source.async_browse_media(hass, ROOT)
    assert root.title == "Piwigo"
    assert [c.title for c in root.children] == ["Family (3)", "Ranch (2)"]
    assert root.children[0].media_content_id == f"{ROOT}/{media.entry_id}/a/1"
    assert root.children[0].thumbnail == "https://piwigo.test/i.php?/upload/2026/12/one-th.jpg"

    family = await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}/a/1")
    assert family.title == "Family"
    assert [c.title for c in family.children] == ["Christmas 2026 (2)", "Summer (1)"]

    christmas = await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}/a/2")
    assert [c.title for c in christmas.children] == ["The tree", "horses"]
    assert christmas.children[0].can_play and christmas.children[0].media_content_type == "image/jpeg"
    assert christmas.children[0].thumbnail == "https://piwigo.test/i.php?/upload/2026/12/tree-th.jpg"

    summer = await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}/a/3")
    assert summer.children[0].media_class == "video" and summer.children[0].media_content_type == "video/mp4"

    same = await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}")
    assert [c.title for c in same.children] == ["Family (3)", "Ranch (2)"]


async def test_browse_pages(hass: HomeAssistant, piwigo: FakePiwigo, media: MockConfigEntry) -> None:
    """An album of more than one page of photos is read page after page."""
    piwigo.images = [image(1000 + n, f"p{n}.jpg", [4], "2026-01-01 00:00:00") for n in range(501)]
    ranch = await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}/a/4")
    assert len(ranch.children) == 501


async def test_resolve(hass: HomeAssistant, media: MockConfigEntry) -> None:
    """A photo plays at the XXL size, a video as its file, both on the configured https address."""
    photo = await media_source.async_resolve_media(hass, f"{ROOT}/{media.entry_id}/p/101", None)
    assert photo.url == "https://piwigo.test/i.php?/upload/2026/12/tree-xx.jpg"
    assert photo.mime_type == "image/jpeg"
    video = await media_source.async_resolve_media(hass, f"{ROOT}/{media.entry_id}/p/103", None)
    assert video.url == "https://piwigo.test/upload/2026/12/lake.mp4" and video.mime_type == "video/mp4"


async def test_resolve_errors(hass: HomeAssistant, piwigo: FakePiwigo, media: MockConfigEntry) -> None:
    for identifier in (f"{media.entry_id}/a/1", "nope/p/1", f"{media.entry_id}/p/999"):
        with pytest.raises(Unresolvable):
            await media_source.async_resolve_media(hass, f"{ROOT}/{identifier}", None)
    piwigo.images[0]["derivatives"] = {}
    piwigo.images[0]["element_url"] = None
    with pytest.raises(Unresolvable):
        await media_source.async_resolve_media(hass, f"{ROOT}/{media.entry_id}/p/101", None)


async def test_browse_errors(hass: HomeAssistant, piwigo: FakePiwigo, media: MockConfigEntry) -> None:
    for identifier in ("nope", f"{media.entry_id}/x/1"):
        with pytest.raises(BrowseError):
            await media_source.async_browse_media(hass, f"{ROOT}/{identifier}")
    piwigo.fail["pwg.categories.getList"] = (500, "boom")
    with pytest.raises(BrowseError):
        await media_source.async_browse_media(hass, f"{ROOT}/{media.entry_id}/a/1")


async def test_two_galleries(hass: HomeAssistant, piwigo: FakePiwigo, media: MockConfigEntry) -> None:
    """Two galleries: the root lists them."""
    other = MockConfigEntry(
        domain=DOMAIN, title="Piwigo (second)", data=dict(media.data),
        unique_id=f"{media.data[CONF_URL]}#second",
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await hass.async_block_till_done()
    root = await media_source.async_browse_media(hass, ROOT)
    assert sorted(c.title for c in root.children) == ["Piwigo (piwigo.test)", "Piwigo (second)"]
    gallery = await media_source.async_browse_media(hass, f"{ROOT}/{other.entry_id}")
    assert gallery.title == "Piwigo (second)"
