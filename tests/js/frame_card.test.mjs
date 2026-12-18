// The frame card's visual editor and config handling, in Node with a minimal DOM stand-in.
// Copyright (c) 2026 Cassar & Son Industries L.L.C.
// SPDX-License-Identifier: GPL-3.0-or-later
const defs = {};
globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = {}; return this.shadowRoot; } append() {} dispatchEvent(e) { (this.events ||= []).push(e); } get isConnected() { return false; } };
globalThis.CustomEvent = class { constructor(t, o) { this.type = t; this.detail = o.detail; } };
globalThis.customElements = { get: (n) => defs[n], define: (n, c) => (defs[n] = c) };
globalThis.window = {}; globalThis.document = { hidden: false, createElement: (t) => (defs[t] ? new defs[t]() : { tag: t, setAttribute() {}, style: {}, addEventListener(n, f) { this.l = f; } }) };
await import(new URL("../../custom_components/piwigo/frontend/piwigo-frame-card.js", import.meta.url));
const Card = defs["piwigo-frame-card"], Editor = defs["piwigo-frame-card-editor"];
Card.prototype._build = function () {};
let failed = 0;
const ok = (c, m) => { if (!c) failed += 1; console.log(c ? "ok  " : "FAIL", m); };
ok(Card.getConfigElement() instanceof Editor, "getConfigElement gives the editor");
ok(window.customCards.some((c) => c.type === "piwigo-frame-card" && c.preview), "card picker entry with preview");
const e = new Editor();
e._galleries = [{ entry_id: "E1", title: "Piwigo (x)", albums: [{ id: 8, name: "Gardens", photos: 148 }, { id: 61, name: "Pets", photos: 145 }] }];
e._hass = { connection: {} };
e.setConfig({ type: "custom:piwigo-frame-card", albums: "8, 99", interval: 30 });
const sch = e._schema();
const albums = sch.find((s) => s.name === "albums").selector.select.options;
ok(albums.map((a) => a.label).join("|") === "Gardens (148)|Pets (145)|Album #99 (not found)", "albums by name, unknown kept: " + albums.map((a) => a.label).join("|"));
ok(!sch.some((s) => s.name === "entry"), "no gallery picker with one gallery");
ok(JSON.stringify(e._form.data.albums) === '["8","99"]' && e._form.data.aspect_ratio === "auto", "form data: albums as strings, ratio auto");
e._changed({ ...e._form.data, albums: ["61"], aspect_ratio: "auto", ken_burns: false });
let cfg = e.events.at(-1).detail.config;
ok(JSON.stringify(cfg.albums) === "[61]" && !("aspect_ratio" in cfg) && !("ken_burns" in cfg) && cfg.type === "custom:piwigo-frame-card", "config-changed: " + JSON.stringify(cfg));
e._changed({ ...e._form.data, albums: [], aspect_ratio: "21:9" });
cfg = e.events.at(-1).detail.config;
ok(!("albums" in cfg) && cfg.aspect_ratio === "21:9", "no albums -> every album; custom ratio kept");
e.setConfig(cfg);
ok(e._schema()[1].schema.find((s) => s.name === "aspect_ratio").selector.select.options.some((o) => o.value === "21:9"), "a YAML ratio stays in the list");
const c = new Card();
c.setConfig({ aspect_ratio: "auto", albums: [8, 61] }); ok(c._config.aspect_ratio === undefined, "card accepts aspect_ratio: auto");
c.setConfig(cfg); ok(c._config.aspect_ratio === "21:9", "card accepts the editor's config");
try { c.setConfig({ aspect_ratio: "wide" }); ok(false, "bad ratio refused"); } catch { ok(true, "bad ratio refused"); }
process.exit(failed ? 1 : 0);
