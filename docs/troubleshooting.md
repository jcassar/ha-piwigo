<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Troubleshooting

| What you see | Why, and what to do |
|---|---|
| "That is not a Piwigo API key" | Paste the whole key: `pkid-YYYYMMDD-…` (the ID), a colon, then the 40-character secret. |
| "Piwigo refused the API key" | The key expired, was revoked, or was copied short. Make a new one in your Piwigo profile, **API keys**. |
| "Something answered, but not Piwigo's web service" | The address is not the gallery's root (where `ws.php` is), or a sign-in page, a proxy or a firewall (Cloudflare's bot protection, for one) answered instead. Open `<address>/ws.php?format=json&method=pwg.getVersion` in a browser: it should show `{"stat":"ok","result":"16…"}`. |
| Photos: 0, albums: 0 | The key's user sees no album. Give it albums in Piwigo (each album's **Permissions**). |
| Home Assistant asks to re-authenticate | The key expired. Make a new one, then **Reconfigure** or follow the repair. |
| The random photo is blank | Piwigo could not make or send that size. Try a smaller **Random photo size**; check Home Assistant's log. |
| Casting a photo fails | The media player fetches the photo from Piwigo itself: it must reach Piwigo's address (and trust its certificate). |
| "Uploads need an admin's API key" | Add an **Upload API key** of an admin or webmaster in the options. |
| "Home Assistant may not read …" | Add the file's folder to `allowlist_external_dirs`. |
| The upload fails with a size message | PHP's `upload_max_filesize` and `post_max_size` on the Piwigo server are smaller than the photo. |
| No `piwigo_new_photos` event | The event compares with the last reading: photos added before Home Assistant started, or that the key's user cannot see, do not count. |

For more, turn on debug logging (**Settings → Devices & services → Piwigo → ⋮ → Enable debug logging**), and
download the diagnostics (they leave out the keys and the username).

[← Back to the README](../README.md)
