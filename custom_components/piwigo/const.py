"""Constants for the Piwigo integration.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from datetime import timedelta
import logging

DOMAIN = "piwigo"
LOGGER = logging.getLogger(__package__)

DEFAULT_URL = "https://photos.example.com"
UPDATE_INTERVAL = timedelta(minutes=5)

ATTR_CONFIG_ENTRY_ID = "config_entry_id"

# Fired when photos the API key can see were added since the last reading.
EVENT_NEW_PHOTOS = "piwigo_new_photos"
# The most photos one event lists (the count is always the full one).
EVENT_MAX_PHOTOS = 50

# Options.
CONF_ALBUM_SENSORS = "album_sensors"  # album IDs (strings) that get their own photo count sensor
CONF_RANDOM_ALBUMS = "random_albums"  # album IDs the random photo comes from; empty: every album
CONF_RANDOM_INTERVAL = "random_interval"  # minutes between random photos
CONF_RANDOM_SIZE = "random_size"  # Piwigo derivative size of the random photo
CONF_UPLOAD_KEY = "upload_api_key"  # an admin's API key, for piwigo.upload only

DEFAULT_RANDOM_INTERVAL = 5
DEFAULT_RANDOM_SIZE = "xlarge"
# Piwigo's derivative sizes, smallest first (pwg.session.getStatus: available_sizes).
SIZES = ["square", "thumb", "2small", "xsmall", "small", "medium", "large", "xlarge", "xxlarge", "3xlarge", "4xlarge"]

# Uploads go through Piwigo's pwg.images.addSimple, which needs an admin or webmaster.
UPLOAD_STATUSES = {"admin", "webmaster"}

# The frame card (frontend/piwigo-frame-card.js), and the photos it shows, through Home Assistant at signed addresses.
FRAME_CARD_URL = "/piwigo/piwigo-frame-card.js"
PHOTO_URL = "/api/piwigo/photo/{entry_id}/{image_id}/{size}"
PHOTO_URL_LIFETIME = timedelta(hours=6)  # how long a signed photo address works
PHOTO_URLS_KEPT = 500  # (photo, size) -> picture address, remembered from the random picks
