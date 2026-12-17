"""piwigo.upload: a file or a camera snapshot, with the upload key or an admin's main key, and every refusal.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.piwigo.const import CONF_UPLOAD_KEY, DOMAIN

from .conftest import ADMIN_KEY, PICTURE, FakePiwigo

SNAPSHOT = "custom_components.piwigo.services._snapshot"


@pytest.fixture
async def uploader(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> MockConfigEntry:
    """The gallery, with an admin's upload key in the options."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options={CONF_UPLOAD_KEY: ADMIN_KEY})
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def _fields(form) -> dict:
    return {f[0]["name"]: f[2] for f in form._fields}


async def test_upload_file(hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry, tmp_path: Path) -> None:
    """A file from an allowed folder, with a title, description and tags; the answer gives the photo's ID."""
    photo = tmp_path / "door.jpg"
    photo.write_bytes(PICTURE)
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    result = await hass.services.async_call(
        DOMAIN,
        "upload",
        {"album_id": 4, "file": str(photo), "name": "Front door", "comment": "Hello", "tags": ["door", "camera"]},
        blocking=True,
        return_response=True,
    )
    assert result == {"image_id": 200, "url": "https://piwigo.test/picture.php?/200", "file": "door.jpg"}
    fields = _fields(piwigo.uploads[-1])
    assert fields["category"] == "4" and fields["name"] == "Front door" and fields["tags"] == "door,camera"
    assert fields["image"] == PICTURE
    # The upload is then completed, so Piwigo puts the photo in its album at once (not after 5 minutes in its lounge).
    assert piwigo.completed == [("200", "4")]


async def test_upload_not_completed(
    hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry, tmp_path: Path, caplog
) -> None:
    """When Piwigo refuses to complete the upload, the photo is still uploaded: it reaches its album later."""
    photo = tmp_path / "door.jpg"
    photo.write_bytes(PICTURE)
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    piwigo.fail["pwg.images.uploadCompleted"] = (403, "Invalid security token")
    result = await hass.services.async_call(
        DOMAIN, "upload", {"album_id": 4, "file": str(photo)}, blocking=True, return_response=True
    )
    assert result["image_id"] == 200
    assert "Piwigo will add it to album 4 within 5 minutes" in caplog.text


async def test_upload_camera(hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry) -> None:
    """A camera's snapshot, named after the camera and the time."""
    with patch(SNAPSHOT, return_value=(PICTURE, "image/jpeg")):
        result = await hass.services.async_call(
            DOMAIN,
            "upload",
            {"config_entry_id": uploader.entry_id, "album_id": 2, "camera": "camera.front_door"},
            blocking=True,
            return_response=True,
        )
    assert result["image_id"] == 200 and result["file"].startswith("front_door_") and result["file"].endswith(".jpg")
    assert _fields(piwigo.uploads[-1])["image"] == PICTURE

    with patch(SNAPSHOT, side_effect=HomeAssistantError("no picture")), pytest.raises(HomeAssistantError, match="no picture"):
        await hass.services.async_call(
            DOMAIN, "upload", {"album_id": 2, "camera": "camera.front_door"}, blocking=True
        )


async def test_upload_with_admin_main_key(hass: HomeAssistant, piwigo: FakePiwigo, config_entry: MockConfigEntry) -> None:
    """No upload key, but the main key's user is an admin: the main key uploads."""
    piwigo.status["status"] = "admin"
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    with patch(SNAPSHOT, return_value=(PICTURE, "image/png")):
        result = await hass.services.async_call(
            DOMAIN, "upload", {"album_id": 2, "camera": "camera.x"}, blocking=True, return_response=True
        )
    assert result["file"].endswith(".png")


async def test_upload_refusals(
    hass: HomeAssistant, piwigo: FakePiwigo, setup_integration: MockConfigEntry, tmp_path: Path
) -> None:
    """A low-privilege key alone cannot upload; files outside the allowed folders are not read."""
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": "/etc/passwd"}, blocking=True)
    assert err.value.translation_key == "upload_needs_admin"


async def test_upload_file_errors(hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry, tmp_path: Path) -> None:
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": "/etc/passwd"}, blocking=True)
    assert err.value.translation_key == "file_not_allowed"
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": str(tmp_path / "none.jpg")}, blocking=True)
    assert err.value.translation_key == "file_unreadable"
    big = tmp_path / "big.jpg"
    big.write_bytes(b"x")
    with patch("custom_components.piwigo.services.MAX_UPLOAD", 0), pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": str(big)}, blocking=True)
    assert err.value.translation_key == "file_too_large"


async def test_upload_piwigo_errors(
    hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry, tmp_path: Path
) -> None:
    """Piwigo refusing the key, or failing the upload."""
    photo = tmp_path / "a.jpg"
    photo.write_bytes(PICTURE)
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    piwigo.fail["pwg.images.addSimple"] = (401, "Access denied")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": str(photo)}, blocking=True)
    assert err.value.translation_key == "upload_refused"
    piwigo.fail["pwg.images.addSimple"] = (500, "The uploaded file exceeds the upload_max_filesize")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "file": str(photo)}, blocking=True)
    assert err.value.translation_key == "upload_failed"


async def test_upload_entry_choice(hass: HomeAssistant, piwigo: FakePiwigo, uploader: MockConfigEntry) -> None:
    """The gallery named must exist; with two galleries one must be named; a source is required."""
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "upload", {"config_entry_id": "nope", "album_id": 2, "camera": "camera.x"}, blocking=True
        )
    assert err.value.translation_key == "entry_not_found"

    with pytest.raises(Exception):  # noqa: B017 (voluptuous: neither file nor camera)
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2}, blocking=True)

    second = MockConfigEntry(domain=DOMAIN, title="Second", data=dict(uploader.data), unique_id="second")
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "camera": "camera.x"}, blocking=True)
    assert err.value.translation_key == "entry_ambiguous"

    for entry in (uploader, second):
        await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "upload", {"album_id": 2, "camera": "camera.x"}, blocking=True)
    assert err.value.translation_key == "entry_not_found"
