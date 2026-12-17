<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Devices and entities

Each gallery is one device, **Piwigo (host name)**, under **Settings → Devices & services → Piwigo**. Everything
counts what the API key's user can see. The sensors are read every five minutes.

## Sensors

| Sensor | State | Attributes |
|---|---|---|
| Photos | How many photos (and videos) | |
| Albums | How many albums, sub-albums included | |
| Latest upload | When the newest photo was added (its picture is the sensor's picture) | `id`, `name`, `file`, `date_creation`, `page_url`, `thumbnail`, `albums` (IDs), `album_names` |
| Uploads today | Photos added today, by Piwigo's clock | |
| Piwigo version | Piwigo's version (diagnostic) | |
| Album *name* | One per album chosen in the options: its photos, sub-albums included | `album_id`, `fullname`, `photos_in_album`, `sub_albums`, `last_upload`, `url` |

## Random photo

**Random photo** is an image entity: a random photo of the albums chosen in the options (all of them when none
are), a new one every few minutes. Its state is when it last changed; its attributes say which photo it is
(`id`, `name`, `file`, `date_creation`, `page_url`, `album_names`).

Home Assistant fetches the photo from Piwigo and serves it itself, so a dashboard shows it even where Piwigo is
not reachable. On a dashboard:

```yaml
type: picture-entity
entity: image.piwigo_photos_example_com_random_photo
show_name: false
show_state: false
tap_action:
  action: perform-action
  perform_action: piwigo.next_random_photo
  target:
    entity_id: image.piwigo_photos_example_com_random_photo
```

## Media panel

**Media → Piwigo** lists the top albums; an album shows its sub-albums, then its photos and videos (up to 2,000).
Select one to see it, or pick a media player first to cast it. Photos play at Piwigo's **XXL** size; videos as
their file. The player fetches them straight from Piwigo, so Piwigo's address must be one the player can reach.

[← Back to the README](../README.md)
