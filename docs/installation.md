<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Installation and setup

You need Home Assistant 2026.2 or newer, and Piwigo 16 or newer: the integration signs in with Piwigo's API keys,
which came with version 16.

## 1. Install the integration

### From the Marketplace

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jcassar&repository=ha-piwigo&category=integration)

Or by hand: open **Marketplace**, choose **Add from link**, and enter `https://github.com/jcassar/ha-piwigo`.
Then open **Piwigo** and select **Install**, and restart Home Assistant.

### By hand

Copy `custom_components/piwigo` into your Home Assistant's `config/custom_components/` folder, and restart
Home Assistant.

## 2. Choose who Home Assistant is in Piwigo

Home Assistant sees exactly what the key's user sees. The safest is a user of its own:

1. In Piwigo's administration: **Users → Add a user**, for example `homeassistant`, with the status **Normal**.
   Do not make it an admin.
2. **Albums**: give it the albums you want in Home Assistant (each album's **Permissions**, or a group).
   Private albums it is not given stay out of Home Assistant.
3. Sign in as that user and open your profile: **API keys → New key**. Give it a name (`Home Assistant`) and a
   lifetime. Copy the whole key, `pkid-…:…`, ID and secret: Piwigo shows the secret only once.

Piwigo e-mails the user a week before a key expires (when the user has an e-mail address). When it has expired,
Home Assistant asks for a new one: **Settings → Devices & services → Piwigo → Reconfigure**.

## 3. Add the gallery

**Settings → Devices & services → Add integration → Piwigo**, then:

| Field | What to enter |
|---|---|
| URL | The gallery's address, as you open it in a browser: `https://photos.example.com`, or `http://192.168.1.10/piwigo`. |
| API key | The key from step 2, `pkid-…:…`. |

## 4. Options

**Settings → Devices & services → Piwigo → Configure**:

| Option | What it does |
|---|---|
| Album sensors | Each album chosen gets a sensor with its photo count, sub-albums included. |
| Random photo albums | Where the random photo comes from, sub-albums included. None chosen: every album the key sees. |
| Random photo interval | How often the random photo changes, in minutes (default 5). |
| Random photo size | The size Piwigo makes it at: **XL** (1224 px, the default) suits a tablet; **L** loads faster. |
| Upload API key | Only for the `piwigo.upload` action: a key of an **admin** or **webmaster** (Piwigo lets no one else add photos). Leave it empty to keep uploads off. |

The upload key is kept apart on purpose: everything else keeps using the low-privilege key.

[← Back to the README](../README.md)
