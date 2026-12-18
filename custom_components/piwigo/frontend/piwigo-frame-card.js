/* The frame card of Home Assistant's piwigo integration: a digital photo frame, random photos of your gallery that
 * change on their own, with a cross-fade.
 *
 *   type: custom:piwigo-frame-card
 *   entry: ...            # optional: a config entry ID or title, when there are several galleries
 *   albums: [12, 34]      # optional: album IDs (their sub-albums too); every album when left out
 *   interval: 30          # optional: seconds between photos (5 to 86400)
 *   size: xlarge          # optional: Piwigo size: medium, large, xlarge, xxlarge, 3xlarge, 4xlarge
 *   fit: contain          # optional: contain (whole photo, blurred copy behind) or cover (fills the card, cropped)
 *   aspect_ratio: 16:9    # optional: the card's shape (16:9, 4:3, 1:1, 1.5 ...); without it (or auto) the card
 *                         #   fills its place (a panel view, a section's rows), else 4:3
 *   caption: true         # optional: false to hide the photo's name, date and album
 *   ken_burns: false      # optional: true for a slow zoom on each photo
 *
 * Everything can be set in the card's visual editor (piwigo-frame-card-editor, below): the albums are picked by
 * name from the gallery (piwigo/galleries); YAML works as well.
 *
 * A tap on the right side shows the next photo, on the left side the one before; the photo's name opens it in
 * Piwigo. Photos come over the websocket (piwigo/random_photos), a few at a time, each loaded before it is shown, at
 * an address Home Assistant signed for a few hours; the card pauses while its page is hidden. Plain JavaScript, no
 * build step and no library.
 *
 * Copyright (c) 2026 Cassar & Son Industries L.L.C.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const FRAME_SIZES = ["medium", "large", "xlarge", "xxlarge", "3xlarge", "4xlarge"];
const FRAME_BATCH = 10; // photos asked for at once
const FRAME_HISTORY = 30; // photos kept to go back to
const FRAME_URL_AGE = 5 * 3600 * 1000; // signed addresses work 6 h: older ones are dropped, never shown
const FRAME_ICONS = {
  left: "M15.41,16.58L10.83,12L15.41,7.41L14,6L8,12L14,18L15.41,16.58Z",
  right: "M8.59,16.58L13.17,12L8.59,7.41L10,6L16,12L10,18L8.59,16.58Z",
  image: "M21,17H7V3H21M21,1H7A2,2 0 0,0 5,3V17A2,2 0 0,0 7,19H21A2,2 0 0,0 23,17V3A2,2 0 0,0 21,1M3,5H1V21A2,2 0 0,0 3,23H19V21H3M15.96,10.29L13.21,13.83L11.25,11.47L8.5,15H19.5L15.96,10.29Z",
};

const fesc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const ficon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${FRAME_ICONS[name]}"/></svg>`;

/** "16:9" → 0.5625, "1.5" → 0.667 (height over width); null when not given or not understood. */
function frameRatio(value) {
  if (value === undefined || value === null || value === "") return null;
  const parts = String(value).split(/[:x/]/).map(Number);
  const r = parts.length === 2 ? parts[1] / parts[0] : 1 / parts[0];
  return Number.isFinite(r) && r > 0.1 && r < 10 ? r : null;
}

/** albums: [12, 34], "12, 34" or 12 → [12, 34]. */
function frameAlbums(value) {
  const list = Array.isArray(value) ? value : String(value ?? "").split(/[\s,;]+/);
  return list.map((a) => parseInt(a, 10)).filter((a) => Number.isInteger(a) && a > 0);
}

class PiwigoFrameCard extends HTMLElement {
  static getStubConfig() {
    return { interval: 30, size: "xlarge", fit: "contain", caption: true };
  }

  /** The card's visual editor (piwigo-frame-card-editor): albums picked by name, from the gallery itself. */
  static getConfigElement() {
    return document.createElement("piwigo-frame-card-editor");
  }

  setConfig(config) {
    const interval = Number(config.interval ?? 30);
    if (!Number.isFinite(interval) || interval < 5 || interval > 86400) {
      throw new Error("interval: seconds between photos, from 5 to 86400");
    }
    const size = config.size ?? "xlarge";
    if (!FRAME_SIZES.includes(size)) throw new Error(`size: one of ${FRAME_SIZES.join(", ")}`);
    const fit = config.fit ?? "contain";
    if (!["contain", "cover"].includes(fit)) throw new Error("fit: contain or cover");
    if (config.aspect_ratio === "auto") config = { ...config, aspect_ratio: undefined };
    if (config.aspect_ratio && frameRatio(config.aspect_ratio) === null) {
      throw new Error("aspect_ratio: like 16:9, 4:3 or 1.5");
    }
    const next = { ...config, interval, size, fit, albums: frameAlbums(config.albums) };
    // Only another gallery, other albums or another size start over; the rest keeps the photos and history.
    const source = (c) => JSON.stringify([c.entry || "", c.albums, c.size]);
    const changed = !this._config || source(this._config) !== source(next);
    this._config = next;
    if (changed) {
      this._queue = [];
      this._history = [];
      this._index = -1;
      this._fetching = null;
    }
    this._build();
    if (changed && this.isConnected && this._hass) this._next();
    this._schedule();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && this._config && this.isConnected) this._next();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, rows: 6, min_columns: 4, min_rows: 3 };
  }

  connectedCallback() {
    this._visibility = () => (document.hidden ? this._stop() : this._schedule(true));
    document.addEventListener("visibilitychange", this._visibility);
    if (this._config && this._hass && !this._current()) this._next();
    this._schedule();
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this._visibility);
    this._stop();
  }

  // ---- layout

  _build() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const c = this._config;
    const ratio = frameRatio(c.aspect_ratio);
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; height: 100%; }
        /* Without a ratio, the card fills the height its place gives it (a panel, a section's rows); where there is
           none (a masonry column), the 4:3 ratio applies. */
        ha-card { position: relative; overflow: hidden; background: #000; min-height: 120px;
          ${ratio ? `height: auto; aspect-ratio: ${(1 / ratio).toFixed(4)};` : "height: 100%; aspect-ratio: 4 / 3;"} }
        .stage { position: absolute; inset: 0; cursor: pointer; user-select: none; -webkit-user-select: none; }
        .layer { position: absolute; inset: 0; opacity: 0; transition: opacity 1.2s ease-in-out; }
        .layer.on { opacity: 1; }
        .layer .back { position: absolute; inset: -8%; background-size: cover; background-position: center;
          filter: blur(28px) brightness(0.55); transform: scale(1.1); }
        .layer img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: ${c.fit}; }
        .layer.zoom img { animation: kb ${Math.max(c.interval + 2, 8)}s linear both; }
        @keyframes kb { from { transform: scale(1); } to { transform: scale(1.12); } }
        .caption { position: absolute; left: 0; right: 0; bottom: 0; padding: 32px 16px 12px; color: #fff;
          background: linear-gradient(transparent, rgba(0, 0, 0, 0.65)); pointer-events: none;
          font-family: var(--ha-font-family-body, Roboto, sans-serif); text-shadow: 0 1px 3px rgba(0, 0, 0, 0.8);
          transition: opacity 0.6s; }
        .caption.off { opacity: 0; }
        .caption a { color: inherit; text-decoration: none; pointer-events: auto; font-size: 1.15em; font-weight: 500; }
        .caption a:hover { text-decoration: underline; }
        .caption .meta { opacity: 0.85; font-size: 0.9em; margin-top: 2px; }
        .nav { position: absolute; top: 50%; transform: translateY(-50%); width: 44px; height: 44px; border-radius: 50%;
          display: flex; align-items: center; justify-content: center; background: rgba(0, 0, 0, 0.35); opacity: 0;
          transition: opacity 0.3s; pointer-events: none; }
        .nav svg { width: 28px; height: 28px; fill: #fff; }
        .nav.prev { left: 12px; } .nav.next { right: 12px; }
        .stage:hover .nav { opacity: 1; }
        .empty { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center;
          justify-content: center; gap: 8px; color: var(--secondary-text-color, #aaa); padding: 16px; text-align: center;
          font-family: var(--ha-font-family-body, Roboto, sans-serif); }
        .empty svg { width: 48px; height: 48px; fill: currentColor; opacity: 0.6; }
        .empty[hidden] { display: none; }
      </style>
      <ha-card>
        <div class="stage">
          <div class="layer"><div class="back"></div><img alt=""></div>
          <div class="layer"><div class="back"></div><img alt=""></div>
          <div class="empty">${ficon("image")}<span>Loading photos…</span></div>
          <div class="caption off"></div>
          <div class="nav prev">${ficon("left")}</div>
          <div class="nav next">${ficon("right")}</div>
        </div>
      </ha-card>`;
    this._layers = [...this.shadowRoot.querySelectorAll(".layer")];
    this._front = 0;
    this.shadowRoot.querySelector(".stage").addEventListener("click", (ev) => {
      if (ev.target.closest("a")) return;
      const box = ev.currentTarget.getBoundingClientRect();
      if (ev.clientX - box.left < box.width / 3) this._previous();
      else this._next();
    });
    const photo = this._current();
    if (photo) this._show(photo, false);
  }

  // ---- photos

  _current() {
    return this._history && this._index >= 0 ? this._history[this._index] : null;
  }

  _message(text) {
    const el = this.shadowRoot?.querySelector(".empty");
    if (!el) return;
    el.hidden = !text;
    if (text) el.querySelector("span").textContent = text;
  }

  async _fill() {
    if (this._fetching) return this._fetching;
    const c = this._config;
    const msg = { type: "piwigo/random_photos", size: c.size, count: FRAME_BATCH };
    if (c.entry) msg.entry = c.entry;
    if (c.albums.length) msg.albums = c.albums;
    this._fetching = this._hass.connection
      .sendMessagePromise(msg)
      .then((res) => {
        const now = Date.now();
        const seen = new Set(this._queue.map((p) => p.id));
        const cur = this._current();
        for (const p of res.photos || []) {
          if (seen.has(p.id) || (cur && cur.id === p.id && (res.total || 0) > 1)) continue;
          seen.add(p.id);
          this._queue.push({ ...p, at: now });
        }
        if (!res.photos?.length) this._message("No photos in these albums");
      })
      .catch((err) => this._message(`Piwigo: ${err?.message || err}`))
      .finally(() => (this._fetching = null));
    return this._fetching;
  }

  _fresh(photo) {
    return Date.now() - photo.at < FRAME_URL_AGE;
  }

  async _next() {
    if (!this._hass || !this._config) return;
    if (this._busy) return;
    this._busy = true;
    try {
      // Forward in the history first (after going back), else a new photo.
      while (this._index < this._history.length - 1) {
        const photo = this._history[this._index + 1];
        if (this._fresh(photo) && (await this._load(photo))) {
          this._index += 1;
          return this._show(photo, true);
        }
        this._history.splice(this._index + 1, 1);
      }
      for (let tries = 0; tries < 3; tries += 1) {
        this._queue = this._queue.filter((p) => this._fresh(p));
        if (!this._queue.length) await this._fill();
        while (this._queue.length) {
          const photo = this._queue.shift();
          if (await (photo.ready || this._load(photo))) {
            this._history.push(photo);
            if (this._history.length > FRAME_HISTORY) this._history.shift();
            this._index = this._history.length - 1;
            this._show(photo, true);
            this._preload();
            return;
          }
        }
      }
    } finally {
      this._busy = false;
      this._schedule();
    }
  }

  async _previous() {
    if (this._busy || this._index <= 0) return;
    const photo = this._history[this._index - 1];
    if (!this._fresh(photo) || !(await this._load(photo))) {
      this._history.splice(0, this._index);
      this._index = 0;
      return;
    }
    this._index -= 1;
    this._show(photo, true);
    this._schedule();
  }

  /** Loads the photo before it is shown, so it never appears half drawn; false when it does not load. */
  _load(photo) {
    return new Promise((resolve) => {
      const img = new Image();
      img.onload = () => (img.decode ? img.decode().catch(() => {}) : Promise.resolve()).then(() => resolve(true));
      img.onerror = () => resolve(false);
      img.src = photo.url;
    });
  }

  _show(photo, fade) {
    if (!this._layers) return;
    this._shownAt = Date.now(); // for the catch-up when the page shows again
    this._message("");
    const back = this._layers[this._front];
    const front = this._layers[1 - this._front];
    front.querySelector("img").src = photo.url;
    front.querySelector("img").alt = photo.name || "";
    front.querySelector(".back").style.backgroundImage = this._config.fit === "contain" ? `url("${photo.url}")` : "";
    front.classList.toggle("zoom", Boolean(this._config.ken_burns));
    if (!fade) front.style.transition = "none";
    // Restart the zoom on the photo now in front.
    const img = front.querySelector("img");
    img.style.animation = "none";
    void img.offsetWidth;
    img.style.animation = "";
    front.classList.add("on");
    back.classList.remove("on");
    if (!fade) requestAnimationFrame(() => (front.style.transition = ""));
    this._front = 1 - this._front;
    this._caption(photo);
  }

  _caption(photo) {
    const el = this.shadowRoot.querySelector(".caption");
    if (this._config.caption === false) {
      el.classList.add("off");
      return;
    }
    const when = photo.date_creation || photo.date_available;
    const date = when
      ? new Date(when).toLocaleDateString(this._hass?.locale?.language || undefined, {
          year: "numeric",
          month: "long",
          day: "numeric",
        })
      : "";
    const album = (photo.album_names || [])[0] || "";
    const name = photo.page_url
      ? `<a href="${fesc(photo.page_url)}" target="_blank" rel="noopener noreferrer">${fesc(photo.name)}</a>`
      : `<span>${fesc(photo.name)}</span>`;
    el.innerHTML = `${name}<div class="meta">${fesc([date, album].filter(Boolean).join(" · "))}</div>`;
    el.classList.remove("off");
  }

  // ---- timer

  _schedule(now = false) {
    this._stop();
    if (!this.isConnected || !this._config || document.hidden) return;
    if (now && this._current() && !this._busy) {
      // Back on the page after a while: a new photo at once.
      if (Date.now() - (this._shownAt || 0) > this._config.interval * 1000) return void this._next();
    }
    // Counted from when the photo appeared, so the time the next one takes to load is not added to the interval.
    const wait = this._config.interval * 1000 - (Date.now() - (this._shownAt || Date.now()));
    this._timer = setTimeout(() => this._next(), Math.max(1000, wait));
  }

  /** Loads the next photo while this one shows, so the change comes on time; more photos when few are left. */
  async _preload() {
    if (this._queue.length < 3) await this._fill();
    const next = this._queue[0];
    if (next && this._fresh(next) && !next.ready) next.ready = this._load(next);
  }

  _stop() {
    clearTimeout(this._timer);
    this._timer = null;
  }
}

const FRAME_RATIOS = [
  { value: "auto", label: "Auto" },
  { value: "16:9", label: "16:9 (wide)" },
  { value: "4:3", label: "4:3" },
  { value: "3:2", label: "3:2" },
  { value: "1:1", label: "1:1 (square)" },
  { value: "3:4", label: "3:4 (portrait)" },
  { value: "9:16", label: "9:16 (tall)" },
];

const FRAME_LABELS = {
  entry: "Gallery",
  albums: "Albums",
  interval: "Seconds between photos",
  size: "Photo size",
  fit: "Fit",
  aspect_ratio: "Aspect ratio",
  caption: "Show the name, date and album",
  ken_burns: "Slow zoom on each photo",
};

const FRAME_HELPERS = {
  albums: "Their sub-albums are included. Leave empty for every album the integration's key can see.",
  interval: "From 5 seconds to a day.",
  size: "xlarge suits most tablets; xxlarge or larger for a TV.",
  fit: "Whole photo shows it all on a blurred copy of itself; Fill the card crops it.",
  aspect_ratio: "Auto fills its place: a panel, a section's rows (4:3 elsewhere). Another ratio, such as 21:9, can be set in YAML.",
};

/** The frame card's visual editor: Home Assistant's ha-form, with the gallery's albums to pick by name. */
class PiwigoFrameCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._form) this._form.hass = hass;
    if (first) this._loadGalleries();
  }

  async _loadGalleries() {
    try {
      const res = await this._hass.connection.sendMessagePromise({ type: "piwigo/galleries" });
      this._galleries = res.galleries || [];
      this._error = this._galleries.length ? "" : "No Piwigo gallery is set up: add the Piwigo integration first.";
    } catch (err) {
      this._galleries = [];
      this._error = `The albums could not be read: ${err?.message || err}`;
    }
    this._render();
  }

  _gallery() {
    const list = this._galleries || [];
    const wanted = this._config?.entry;
    return list.find((g) => wanted && (g.entry_id === wanted || g.title === wanted)) || list[0];
  }

  _schema() {
    const gallery = this._gallery();
    const albums = (gallery?.albums || []).map((a) => ({ value: String(a.id), label: `${a.name} (${a.photos})` }));
    const known = new Set(albums.map((a) => a.value));
    for (const id of frameAlbums(this._config?.albums)) {
      if (!known.has(String(id))) albums.push({ value: String(id), label: `Album #${id} (not found)` });
    }
    const schema = [];
    if ((this._galleries || []).length > 1) {
      schema.push({
        name: "entry",
        selector: { select: { mode: "dropdown", options: this._galleries.map((g) => ({ value: g.entry_id, label: g.title })) } },
      });
    }
    schema.push(
      { name: "albums", selector: { select: { multiple: true, mode: "dropdown", options: albums } } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "interval", selector: { number: { min: 5, max: 86400, step: 5, mode: "box", unit_of_measurement: "s" } } },
          { name: "size", selector: { select: { mode: "dropdown", options: FRAME_SIZES } } },
          {
            name: "fit",
            selector: {
              select: {
                mode: "dropdown",
                options: [
                  { value: "contain", label: "Whole photo" },
                  { value: "cover", label: "Fill the card" },
                ],
              },
            },
          },
          { name: "aspect_ratio", selector: { select: { mode: "dropdown", options: this._ratios() } } },
        ],
      },
      { name: "caption", selector: { boolean: {} } },
      { name: "ken_burns", selector: { boolean: {} } },
    );
    return schema;
  }

  /** The usual ratios, and the card's own when YAML gave another (such as 21:9), so the editor keeps it. */
  _ratios() {
    const own = this._config?.aspect_ratio ? String(this._config.aspect_ratio) : "auto";
    return FRAME_RATIOS.some((r) => r.value === own) ? FRAME_RATIOS : [...FRAME_RATIOS, { value: own, label: own }];
  }

  _render() {
    if (!this._config) return;
    if (!this._form) {
      this._alert = document.createElement("ha-alert");
      this._alert.setAttribute("alert-type", "warning");
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => FRAME_LABELS[s.name] ?? s.name;
      this._form.computeHelper = (s) => FRAME_HELPERS[s.name];
      this._form.addEventListener("value-changed", (ev) => this._changed(ev.detail.value));
      this.append(this._alert, this._form);
    }
    this._alert.textContent = this._error || "";
    this._alert.style.display = this._error ? "" : "none";
    const c = this._config;
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = {
      interval: 30,
      size: "xlarge",
      fit: "contain",
      caption: true,
      ken_burns: false,
      ...c,
      albums: frameAlbums(c.albums).map(String),
      aspect_ratio: c.aspect_ratio ? String(c.aspect_ratio) : "auto",
    };
  }

  _changed(value) {
    const config = { ...this._config, ...value };
    const albums = frameAlbums(value.albums);
    if (albums.length) config.albums = albums;
    else delete config.albums;
    if (!value.aspect_ratio || value.aspect_ratio === "auto") delete config.aspect_ratio;
    if (!value.entry || (this._galleries || []).length < 2) delete config.entry;
    if (!value.ken_burns) delete config.ken_burns;
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }
}

if (!customElements.get("piwigo-frame-card-editor")) {
  customElements.define("piwigo-frame-card-editor", PiwigoFrameCardEditor);
}

if (!customElements.get("piwigo-frame-card")) {
  customElements.define("piwigo-frame-card", PiwigoFrameCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "piwigo-frame-card",
    name: "Piwigo photo frame",
    description: "Random photos of your Piwigo gallery, changing on their own with a cross-fade.",
    preview: true,
    documentationURL: "https://github.com/jcassar/ha-piwigo/blob/main/docs/frame-card.md",
  });
}
