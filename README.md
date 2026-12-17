<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/logo_wordmark_dark.png">
  <img alt="Piwigo for Home Assistant" src="https://raw.githubusercontent.com/jcassar/ha-piwigo/main/images/logo_wordmark.png">
</picture>

# Your photo gallery, in Home Assistant 📷

Your family's photos already live in Piwigo. This brings them into Home Assistant: a random photo for your
dashboards, every album in the Media panel to browse and cast to the TV, an event when new photos arrive, and an
action that puts a camera's snapshot straight into an album.

Read from your own Piwigo with an API key. No cloud, no YAML.

[![Latest release](https://img.shields.io/github/release/jcassar/ha-piwigo.svg)](https://github.com/jcassar/ha-piwigo/releases)
[![Validate](https://github.com/jcassar/ha-piwigo/actions/workflows/validate.yaml/badge.svg)](https://github.com/jcassar/ha-piwigo/actions/workflows/validate.yaml)
[![Tests](https://github.com/jcassar/ha-piwigo/actions/workflows/tests.yaml/badge.svg)](https://github.com/jcassar/ha-piwigo/actions/workflows/tests.yaml)
[![Home Assistant 2026.2 or newer](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41bdf5.svg)](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md)
[![Piwigo 16 or newer](https://img.shields.io/badge/Piwigo-16%2B-ff7700.svg)](https://piwigo.org)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](https://github.com/jcassar/ha-piwigo/blob/main/LICENSE)

## What you get

**🖼️ A random photo for your dashboards.** An image entity showing a random photo of the albums you choose,
changing every few minutes (you pick how often, and how large). Put it in a picture card, or on a wall tablet.
The **Next random photo** action changes it right away.
[Devices and entities](https://github.com/jcassar/ha-piwigo/blob/main/docs/entities.md)

**🎞️ A photo frame card.** The *Piwigo photo frame* card turns a dashboard, or a wall tablet, into a digital
photo frame: random photos of the albums you choose, changing on their own with a cross-fade, with their name,
date and album. Tap for the next one, or the one before. It comes with the integration: nothing to add by hand.
[The frame card](https://github.com/jcassar/ha-piwigo/blob/main/docs/frame-card.md)

**📺 Every album in the Media panel.** Browse your albums and sub-albums in Home Assistant's **Media** panel, and
play a photo or a video on a Chromecast, a smart TV or any media player that shows pictures.

**🔔 An event when new photos arrive.** `piwigo_new_photos` fires when photos were added, with how many, which
ones and in which albums. Reload the kitchen photo frame, tell the family on their phones, or post the newest
picture to a Telegram group. [Automations](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md#the-new-photos-event)

**📊 Sensors.** Photos, albums, the latest upload (with its thumbnail), uploads today, Piwigo's version, and a
photo count for each album you choose.

**📤 Uploads from Home Assistant.** The `piwigo.upload` action adds a file, or a camera's snapshot, to an album,
with a title, a description and tags. The doorbell rang? The snapshot is in the *Front door* album.
[Actions](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md)

## Safe to try

- **Free and open source.** GPL-3.0 licensed, no account with anyone, nothing sent anywhere but your Piwigo.
- **Least privilege.** Reading needs only an API key of a user that sees the albums you want in Home Assistant.
  Uploads, which Piwigo allows only to admins, use a separate key that you add only if you want them.
- **Private.** Your photos go from Piwigo to Home Assistant; the API keys are never shown, and the diagnostics
  download leaves them out, with the username.
- **Easy to remove.** Delete the integration, and its device and entities go with it. Revoke the key in Piwigo.

> **This is not part of the Home Assistant project, and it is not made by the Piwigo team.** It is a community
> project, not made, endorsed or supported by either, and it comes as-is, without warranty. Piwigo is a trademark
> of Piwigo.com; the name is used only to say which gallery this works with.

## Get it

You need Home Assistant 2026.2 or newer, and Piwigo 16 or newer (for its API keys).

1. **Install** Piwigo from HACS: **HACS → ⋮ → Custom repositories**, add `https://github.com/jcassar/ha-piwigo`
   as an **Integration**, then install **Piwigo** and restart Home Assistant.
2. **Make an API key** in Piwigo, signed in as the user Home Assistant should see the gallery as: your profile →
   **API keys** → **New key**. Copy the whole key (`pkid-…:…`); Piwigo shows the secret only once.
3. **Add the integration**: Settings → Devices & services → Add integration → **Piwigo**. Enter the gallery's
   address and paste the key.

Done. Your gallery is in Settings → Devices & services → Piwigo. Its **Configure** button picks the album
sensors, the random photo's albums, and the upload key.
[Installation and setup, step by step](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md)

## More

- **Something not working?** The [troubleshooting page](https://github.com/jcassar/ha-piwigo/blob/main/docs/troubleshooting.md)
  covers the usual suspects; for the rest, [open an issue](https://github.com/jcassar/ha-piwigo/issues).
- **Documentation:** [installation](https://github.com/jcassar/ha-piwigo/blob/main/docs/installation.md),
  [entities](https://github.com/jcassar/ha-piwigo/blob/main/docs/entities.md),
  [the frame card](https://github.com/jcassar/ha-piwigo/blob/main/docs/frame-card.md),
  [actions and the event](https://github.com/jcassar/ha-piwigo/blob/main/docs/actions.md),
  [troubleshooting](https://github.com/jcassar/ha-piwigo/blob/main/docs/troubleshooting.md).
- **Contributing:** start with the [development guide](https://github.com/jcassar/ha-piwigo/blob/main/docs/development.md).
- **License:** Copyright (C) JP Cassar, Cassar & Son Industries L.L.C. This program is free software: you can
  redistribute it and/or modify it under the terms of the
  [GNU General Public License](https://github.com/jcassar/ha-piwigo/blob/main/LICENSE) as published by the Free
  Software Foundation, either version 3 of the License, or (at your option) any later version. It is distributed
  in the hope that it will be useful, but WITHOUT ANY WARRANTY.
