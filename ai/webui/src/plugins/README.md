Created: 2026 December 3

# Web GUI Plugins

---

## Table of Contents

- [1.0 Purpose](#10-purpose)
- [2.0 plugin.yaml](#20-pluginyaml)
- [3.0 Rules](#30-rules)
- [4.0 Core Plugins](#40-core-plugins)
- [Version History](#version-history)

---

## 1.0 Purpose

A plugin is one screen of the web GUI (`design-7d400678` §11.0). Each plugin is a folder in this folder holding a `plugin.yaml`. The server (`ai/webui/src/plugins.py`) reads every such folder at start, lists the plugin in the screen registry of `GET /api/shell` and registers its routes. The shell loads the screen module when the operator selects the screen in the sidebar.

[Return to Table of Contents](#table-of-contents)

---

## 2.0 plugin.yaml

```yaml
id: tests            # equals the folder name; matches ^[a-z][a-z0-9-]*$
label: Tests         # sidebar label; non-empty string
order: 60            # integer; sidebar position, then id
screen: screen.js    # ES module in the folder exporting render(api)
routes: routes.py    # optional; Python file in the folder defining register(app, ctx)
help: {}             # optional; not used yet
```

`render(api)` receives `api.element` (the context panel), `api.get(path)` and `api.post(path, body)` (JSON; `post` sends the request token), `api.on(eventType, callback)` (live events, such as `state`), `api.open(screenId, params)` (selects another screen and passes `params` to it) and `api.params` (the `params` of `api.open`; undefined when the screen was selected in the sidebar).

`register(app, ctx)` adds routes to `app`, an aiohttp sub-application mounted at `/api/<id>/`. `ctx` provides `project_root`, `ai_dir`, `state_dir()`, `manifest()`, `write_lock` (one `asyncio.Lock` per process), `publish(event_type, data)` and `hub` (the event hub; the services in `ai/webui/src/services/` compare its `generation` to reuse cached results).

[Return to Table of Contents](#table-of-contents)

---

## 3.0 Rules

1. `id` equals the folder name and matches `^[a-z][a-z0-9-]*$`; two plugins cannot share an id. The ids `shell` and `events` are reserved for the server's `/api/shell` and `/api/events`.
2. `label` is a non-empty string; `order` is an integer.
3. `screen` names a `.js` file directly in the folder; `routes`, if set, names a `.py` file directly in the folder that defines `register(app, ctx)`.
4. An invalid plugin stops the server start with one line naming the folder and the field.
5. A plugin's routes exist only under `/api/<id>/`; the server's security rules (`design-7d400678` §6.0) apply to them.
6. `GET /plugins/<id>/<file>` serves only `.js` and `.css` files directly in the plugin folder.
7. Front-end code uses no inline script, no inline style attribute and no external URL (Content-Security-Policy).

[Return to Table of Contents](#table-of-contents)

---

## 4.0 Core Plugins

| Plugin | Label | Order | Routes | Purpose |
|---|---|---|---|---|
| `dashboard` | Dashboard | 10 | `GET /api/dashboard/` | Engine, context budget and git cards; Waiting for you; pipeline counts; notices (read-only) |
| `items` | Work items | 20 | `GET /api/items/`, `GET /api/items/{uuid}` | Work items table with search, stage filter and Show closed; details panel with document links (read-only) |
| `docs` | Documents | 30 | `GET /api/docs/`, `GET /api/docs/view?path=` | Governance documents of the manifest's `documents:` kinds with search, kind filter and Show closed; structured view of one document (read-only; change-b82c3087) |

All use the services in `ai/webui/src/services/` (change-1577d969, change-b82c3087).

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-12-03 | Initial document (change-12dc7ae4) |
| 1.1 | 2026-12-03 | §2.0 api.open, api.params, ctx.hub; §3.0 reserved ids; §4.0 core plugins (change-1577d969) |
| 1.2 | 2026-12-04 | §4.0 core plugin docs (change-b82c3087) |

---

Copyright (c) 2026 William Watson. MIT License.
