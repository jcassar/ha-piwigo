<!-- Copyright (c) 2026 Cassar & Son Industries L.L.C. SPDX-License-Identifier: GPL-3.0-or-later -->
# Development

```bash
python -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest --cov
```

The tests use `pytest-homeassistant-custom-component` against a made-up gallery: `tests/conftest.py` answers
Piwigo's web service methods (`FakePiwigo`), and the pictures. Nothing in it is real.

GitHub Actions runs the tests on every push, on the oldest Home Assistant this integration supports and on the
newest, with `hassfest` and the HACS validation.

## How it works

- `api.py` calls Piwigo's web service, `ws.php?format=json&method=…`, with the API key in Piwigo's
  `X-PIWIGO-API` header (Piwigo 16). Lists go as `cat_id[]=…`. Picture addresses are rebuilt on the configured
  URL (Piwigo behind a proxy often writes `http://`), and nothing outside the gallery is fetched.
- `coordinator.py` reads, every five minutes: the session (`pwg.session.getStatus`, which also checks the key and
  gives Piwigo's clock), the albums (`pwg.categories.getList`), the newest photo by date and the photo count, today's
  uploads, and the highest photo ID (`pwg.categories.getImages`). A higher ID than last time fires
  `piwigo_new_photos`.
- `sensor.py` and `image.py` are the entities; `media_source.py` the Media panel; `services.py` the actions.
  Uploads use `pwg.images.addSimple`, a multipart POST that only admins may call.
- `tools/gen_logo.py` draws the icon and the README's banners.

[← Back to the README](../README.md)
