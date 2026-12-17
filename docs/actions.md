<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Actions and the event

## piwigo.upload

Adds a photo to an album: a file Home Assistant can read, or a camera's snapshot. It needs an **Upload API key**
of an admin or webmaster in the integration's options (or a main key that is an admin's).

| Field | Required | What it is |
|---|---|---|
| `album_id` | yes | The album's number: in its address (`…/index.php?/category/12`), or an album sensor's `album_id`. |
| `file` | one of these two | A file's path, in a folder listed in `allowlist_external_dirs`. |
| `camera` | | A camera entity: its snapshot is uploaded, named after the camera and the time. |
| `name` | no | The photo's title. Default: the file's name. |
| `comment` | no | The photo's description. |
| `tags` | no | Tags (Piwigo makes the new ones). |
| `config_entry_id` | with two galleries | Which gallery. |

It answers with the new photo's `image_id`, its `url` and the `file` name:

```yaml
alias: Doorbell snapshot to Piwigo
triggers:
  - trigger: state
    entity_id: binary_sensor.doorbell
    to: "on"
actions:
  - action: piwigo.upload
    data:
      album_id: 12
      camera: camera.front_door
      tags: [doorbell]
    response_variable: uploaded
  - action: notify.mobile_app_phone
    data:
      message: "Someone at the door"
      data:
        url: "{{ uploaded.url }}"
```

A file:

```yaml
action: piwigo.upload
data:
  album_id: 4
  file: /media/snapshots/garden.jpg
  name: Garden, this morning
```

`configuration.yaml` must allow the folder:

```yaml
homeassistant:
  allowlist_external_dirs:
    - /media/snapshots
```

## piwigo.next_random_photo

Shows another random photo now. Target the **Random photo** image entity.

## The new photos event

`piwigo_new_photos` fires when the gallery has photos it did not have at the last reading (every five minutes;
the first reading after a start fires nothing). Its data:

| Key | What it is |
|---|---|
| `config_entry_id` | The gallery. |
| `count` | How many new photos. |
| `album_ids` | The albums they are in. |
| `albums` | Those albums: `id`, `name`, `fullname`, `photos`, `total`, `url`. |
| `photos` | The new photos, newest first (up to 50): `id`, `name`, `file`, `date_available`, `date_creation`, `page_url`, `thumbnail`, `albums`. |

Reload a photo frame when its album gets new photos (album 5 here; the frame is a Fully Kiosk Browser tablet):

```yaml
alias: Photo frame - new photos
triggers:
  - trigger: event
    event_type: piwigo_new_photos
conditions:
  - "{{ 5 in trigger.event.data.album_ids }}"
actions:
  - action: button.press
    target:
      entity_id: button.kitchen_tablet_load_start_url
```

Tell the family:

```yaml
alias: New photos in Piwigo
triggers:
  - trigger: event
    event_type: piwigo_new_photos
actions:
  - action: notify.family
    data:
      message: >-
        {{ trigger.event.data.count }} new photo(s) in
        {{ trigger.event.data.albums | map(attribute='name') | join(', ') }}
```

[← Back to the README](../README.md)
