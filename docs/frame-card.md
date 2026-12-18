<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# The frame card

The **Piwigo photo frame** card is a digital photo frame on a dashboard: random photos of your gallery, a new one
every few seconds or minutes, with a cross-fade. It is made for wall tablets and kiosk dashboards, and works on any
dashboard.

Home Assistant's own picture cards show an image entity, but browsers keep the picture they already loaded, and the
change is abrupt. This card loads each photo before it shows it, fades from one to the next, and keeps going on its
own, without the random photo entity.

## Add it

The card comes with the integration: Home Assistant loads it in every dashboard, so there is no resource to add.

1. Edit a dashboard, **Add card**, and search for **Piwigo photo frame**. The picker shows a preview with your
   photos.
2. The card's editor sets everything, no YAML needed: pick the **albums** by name from your gallery (with their
   photo counts; leave it empty for every album), how often the photo changes, the photo size, the fit, the shape,
   the caption and the slow zoom. With several galleries, it also asks which one.
3. Save.

<p align="center">
  <img width="420" alt="The frame card's editor: an Albums field with two albums picked by name, then Seconds between photos, Photo size, Fit and Aspect ratio, and switches for the caption and the slow zoom." src="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/screenshot_editor.png">
</p>

For a full-screen frame, put it alone in a view of type **Panel (single card)**, and leave the aspect ratio empty:
it then fills the screen.

## Settings

```yaml
type: custom:piwigo-frame-card
albums: [12, 34]     # album IDs, their sub-albums included; leave it out for every album
interval: 30         # seconds between photos, 5 to 86400
size: xlarge         # Piwigo size: medium, large, xlarge, xxlarge, 3xlarge, 4xlarge
fit: contain         # contain: the whole photo, on a blurred copy of itself; cover: fills the card, cropped
aspect_ratio: 16:9   # the card's shape; leave it out to fill a panel view or a section's rows (4:3 elsewhere)
caption: true        # the photo's name (a link to it in Piwigo), date and album
ken_burns: false     # true: a slow zoom on each photo
entry: Piwigo (photos.example.com)   # only with several galleries: the gallery's title or config entry ID
```

In YAML, an album is given by its ID: the number in its address in Piwigo (`index.php?/category/12` is album 12).
`aspect_ratio: auto` is the same as leaving it out.

**Size.** `xlarge` suits most tablets; pick `xxlarge` or larger for a TV or a 4K screen. Larger sizes take longer to
load, and Piwigo makes each size the first time it is asked for, so the first photos can be slow.

## Using it

- A tap on the right two thirds shows the next photo; on the left third, the one before (the last 30 are kept).
- The photo's name opens it in Piwigo.
- The card stops while its page is hidden (another tab, the screen off) and shows a new photo when it is back.

## How it works

The card asks the integration over Home Assistant's websocket for ten random photos at a time
(`piwigo/random_photos`), and gets for each an address on Home Assistant, signed for six hours, that serves the photo
from Piwigo. The browser never talks to Piwigo, so the card works from outside your network wherever Home Assistant
does, and the API key never leaves Home Assistant. The photos are the ones the integration's API key can see.

`piwigo/galleries` lists each gallery with its albums (ID, full name, photo count), for anyone building on the card.
