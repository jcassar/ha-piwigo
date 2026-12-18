<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/logo_wordmark_dark.png">
  <img alt="Piwigo for Home Assistant" src="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/logo_wordmark.png">
</picture>

# Your photo gallery, in Home Assistant 📷

Your family's photos already live in Piwigo. This brings them into Home Assistant: a photo frame on the wall
tablet, every album in the Media panel to cast to the TV, an event when new photos arrive, and the doorbell's
snapshot straight into an album.

Talks straight to your own Piwigo, with an API key. No cloud, no YAML.

[![Latest release](https://img.shields.io/github/release/jcassar/ha-piwigo.svg)](https://github.com/jcassar/ha-piwigo/releases)
[![Validate](https://github.com/jcassar/ha-piwigo/actions/workflows/validate.yaml/badge.svg)](https://github.com/jcassar/ha-piwigo/actions/workflows/validate.yaml)
[![Tests](https://github.com/jcassar/ha-piwigo/actions/workflows/tests.yaml/badge.svg)](https://github.com/jcassar/ha-piwigo/actions/workflows/tests.yaml)
[![Home Assistant 2026.2 or newer](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41bdf5.svg)](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md)
[![Piwigo 16 or newer](https://img.shields.io/badge/Piwigo-16%2B-ff7700.svg)](https://piwigo.org)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](https://github.com/jcassar/ha-piwigo/blob/main/LICENSE)

<p align="center">
  <img width="604" alt="The Piwigo photo frame card in a Home Assistant dashboard: a mountain lake reflecting its forested slopes fills the card, with the photo's name, date and album at the bottom." src="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/screenshot_frame.jpg">
</p>
<p align="center"><sub>The photo frame card: a new photo of the albums you chose every 30 seconds, with a
cross-fade. (Sample photo: <a href="https://commons.wikimedia.org/wiki/File:Heather_Lake,_US.jpg">Heather Lake</a>,
CC0, from Unsplash via Wikimedia Commons.)</sub></p>

## Sound familiar?

- Thousands of photos in the gallery, and nobody looks at them anymore.
- The wall tablet shows the weather. It could show last summer's trip.
- The doorbell camera caught the delivery, and the picture is lost in a camera app.

## What you get

**🎞️ A photo frame on any dashboard.** The *Piwigo photo frame* card shows random photos of the albums you choose,
a new one every few seconds or minutes, with a cross-fade, and their name, date and album. Tap for the next one,
or the one before; a slow zoom if you like. Each photo is loaded before it shows, so it never appears half drawn.
In a panel view it fills a wall tablet's screen. It comes with the integration, and its editor sets everything,
albums picked by name: no YAML, nothing to add by hand.
[The frame card](https://github.com/jcassar/ha-piwigo/blob/main/docs/frame-card.md)

<p align="center">
  <img width="300" alt="The photo frame card on a phone: the same mountain lake shown whole, on a blurred copy of itself, with its name, date and album." src="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/screenshot_frame_phone.jpg">
</p>

**📺 Every album in the Media panel.** Browse your albums and sub-albums in Home Assistant's **Media** panel, and
play a photo or a video on a Chromecast, a smart TV or any media player that shows pictures.

**🔔 An event when new photos arrive.** `piwigo_new_photos` fires when photos were added, with how many, which
ones and in which albums. Tell the family on their phones, or post the newest picture to a Telegram group.
[Automations](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md#the-new-photos-event)

**📤 Snapshots into an album.** The `piwigo.upload` action adds a file, or a camera's snapshot, to an album, with
a title, a description and tags. The doorbell rang? The snapshot is in the *Front door* album.
[Actions](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md)

**🖼️ A random photo entity, and sensors.** An image entity with a random photo, for any picture card, and the
**Next random photo** action. Sensors for photos, albums, the latest upload (with its thumbnail), uploads today,
Piwigo's version, and a photo count for each album you choose.
[Devices and entities](https://github.com/jcassar/ha-piwigo/blob/main/docs/entities.md)

## Safe to try

- **Free and open source.** GPL-3.0 licensed, no account with anyone, nothing sent anywhere but your Piwigo.
- **Least privilege.** Reading needs only an API key of a user that sees the albums you want in Home Assistant.
  Uploads, which Piwigo allows only to admins, use a separate key that you add only if you want them.
- **Private.** Photos go from Piwigo through Home Assistant to your browser; the API keys never leave Home
  Assistant.
- **Easy to remove.** Delete the integration, and its device and entities go with it. Revoke the key in Piwigo.

> **This is not part of the Home Assistant project, and it is not made by the Piwigo team.** It is a community
> project, not made, endorsed or supported by either, and it comes as-is, without warranty. Piwigo is a trademark
> of Piwigo.com; the name is used only to say which gallery this works with.

## Get it

You need Home Assistant 2026.2 or newer, and Piwigo 16 or newer (for its API keys).

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jcassar&repository=ha-piwigo&category=integration)

1. **Make an API key in Piwigo**, signed in as the user Home Assistant should see the gallery as: your profile →
   **API keys** → **New key**. Copy the whole key (`pkid-…:…`); Piwigo shows the secret only once.
2. **Install** Piwigo from the Marketplace of your Home Assistant.
3. **Add the integration**: Settings → Devices & services → Add integration → **Piwigo**. Enter the gallery's
   address, for example `https://photos.example.com`, and paste the key.

Done. Your gallery is in Settings → Devices & services → Piwigo. Its **Configure** button picks the album
sensors, the random photo's albums, and the upload key. Then add the **Piwigo photo frame** card to a dashboard.
[Installation and setup, step by step](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md)

## More

- **Something not working?** The [troubleshooting page](https://github.com/jcassar/ha-piwigo/blob/main/docs/troubleshooting.md)
  covers the usual suspects; for the rest, [open an issue](https://github.com/jcassar/ha-piwigo/issues).
- **Documentation:** [the frame card](https://github.com/jcassar/ha-piwigo/blob/main/docs/frame-card.md),
  [entities](https://github.com/jcassar/ha-piwigo/blob/main/docs/entities.md),
  [actions and the event](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md),
  [installation](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md),
  [troubleshooting](https://github.com/jcassar/ha-piwigo/blob/main/docs/troubleshooting.md).
- **Privacy:** the diagnostics download leaves out the API keys and the username.
- **Contributing:** start with the [development guide](https://github.com/jcassar/ha-piwigo/blob/main/docs/development.md).
- **License:** Copyright (C) JP Cassar, Cassar & Son Industries L.L.C. This program is free software: you can
  redistribute it and/or modify it under the terms of the
  [GNU General Public License](https://github.com/jcassar/ha-piwigo/blob/main/LICENSE) as published by the Free
  Software Foundation, either version 3 of the License, or (at your option) any later version. It is distributed
  in the hope that it will be useful, but WITHOUT ANY WARRANTY.
