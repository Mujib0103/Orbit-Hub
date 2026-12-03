# Orbit Hub frontend foundation

Shared look, layout and browser storage for every Orbit Hub page. Read this
before building a module page (Grade Simulator, Course Roadmap, Orbit
Planner) or changing a shared file.

Owner of the shared frontend files: the design-system branch
(`feature/design-system`). Ask before editing anything listed under
"Shared files". Module code, templates and tests stay with their module
owner; `app.py`, `konten.py` and `requirements.txt` stay with the
integration lead.

## What exists

| Path | Purpose |
|---|---|
| `templates/base.html` | The template every page extends. Unchanged contract: blocks `judul` and `isi`. |
| `templates/layouts/document.html` | `<head>`, fonts, CSS/JS loading, theme boot. |
| `templates/layouts/public.html` | Floating header, mobile menu, back link, footer, toast region. |
| `templates/components/ui.html` | Jinja macros: buttons, fields, tags, alerts, empty states, page header, dialog, theme switch. |
| `templates/components/icons.html` | Icon set: `{{ icon("plus") }}`. |
| `templates/components/brand.html` | Orbit Hub mark and wordmark. |
| `templates/components/showcase.html` | Component gallery for developers (no route; see below). |
| `static/css/tokens.css` | Every color, font, spacing, radius, shadow and motion value, for both themes. |
| `static/css/base.css` | Fonts, reset, typography classes, focus style, accessibility helpers. |
| `static/css/layout.css` | Containers, `stack`, `cluster`, `grid`, `split`, page header, site header and footer. |
| `static/css/components.css` | Component styles. |
| `static/js/theme-boot.js` | Sets the theme before the first paint. |
| `static/js/theme.js` | Theme controls and cross-tab sync. |
| `static/js/ui.js` | Menu, dialogs, tabs and `toast()`. |
| `static/js/storage.js` | Personal storage contract, version 1. |
| `static/js/orbit.js` | Entry module loaded on every page. |
| `static/galaksi.css`, `static/galaksi.js` | The original catalog pages (beranda, pengantar, 404), now on the shared tokens. |
| `static/assets/fonts/` | Self-hosted OFL fonts, licences and checksums. |
| `tests/test_foundation.py` | Contract tests for all of the above. |

Shared files: everything in the table except `showcase.html`.

## Build a module page

```jinja
{% extends "base.html" %}
{% from "components/ui.html" import page_header, button, field, empty_state %}

{% block judul %}Grade Simulator · Orbit Hub{% endblock %}
{% block gaya %}<link rel="stylesheet" href="{{ url_for('static', filename='grade/grade.css') }}">{% endblock %}
{% block skrip %}<script type="module" src="{{ url_for('static', filename='grade/grade.js') }}"></script>{% endblock %}
{% block kembali %}{% endblock %}  {# hide the "Kembali ke daftar fitur" link if the page has its own navigation #}

{% block isi %}
<div class="container">
  {% call page_header("Grade Simulator", eyebrow="Modul akademik", lead="Hitung IP dan coba skenario tanpa mengubah nilai asli.") %}
    {{ button("Tambah mata kuliah", variant="primary", icon_start="plus") }}
  {% endcall %}
  …
</div>
{% endblock %}
```

Blocks, all optional:

| Block | Use |
|---|---|
| `judul` | Page `<title>`. |
| `meta` | Extra meta tags. Replaces the default description. |
| `gaya` | Module stylesheets. Loaded after the shared CSS. |
| `skrip` | Module scripts. Use `type="module"`. |
| `isi` | Page content. |
| `kembali` | Back link to the catalog. Shown on every page except `/` unless you empty it. |
| `navigasi` | `<li>` items of the main navigation. Change only together with the integration lead. |
| `kelas_badan` | Classes on `<body>`. |
| `kepala`, `kaki` | Whole header or footer. Avoid overriding. |

Rules for module code:

- Put module files in your own folders (for example `static/grade/`, `templates/grade/`). Do not edit the shared files; ask the foundation owner for a new token or component instead.
- Use tokens, never raw hex values: `color: var(--color-text-secondary)`, `padding: var(--space-4)`.
- Prefix module CSS classes with the module name (`.grade-table`, `.planner-week`) so they cannot collide with shared classes.
- Use only the shared fonts. Serif (`.heading-1`, `.heading-2`, `.heading-3`, `.display`) is for page titles and editorial moments; dense controls and tables use the sans default.
- Academic calculations (IP/IPK, prerequisite traversal, priority, workload) belong in Python. JavaScript handles presentation, interaction and browser storage only, unless the team approves otherwise (the DDP1 rubric is still unverified).
- Visible text is Indonesian. Every control needs a visible label or, for icon-only buttons, an `aria-label` (the `icon_button` macro requires one).
- Do not show numbers you cannot source. Label demo data as demo data.

## Components (macros)

Import from `components/ui.html`:

| Macro | Notes |
|---|---|
| `button(label, variant, type, icon_start, icon_end, size, pill, block, disabled, busy, attrs)` | Variants: `primary`, `secondary`, `ghost`, `danger`, `danger-solid`. One primary per area. `pill=True` only for public calls to action. |
| `link_button(label, href, …)` | A link styled as a button. For navigation only. |
| `icon_button(icon_name, label, bordered, pressed, attrs)` | `label` is required and becomes the accessible name. |
| `field(name, label, type, value, hint, error, required, placeholder, unit, id, attrs)` | Wires `for`/`id`, `aria-describedby` and `aria-invalid`. Optional fields say "(opsional)". |
| `select_field(name, label, options, selected, …)` | `options` is a list of `(value, text)` pairs. |
| `textarea_field(…)`, `checkbox(name, label, checked, value, type="checkbox"/"radio")` | |
| `tag(label, tone)` | Tones: `neutral`, `accent`, `info`, `success`, `warning`, `danger`. Text plus shape, never color alone. |
| `alert(title, body, tone, role)` | Use `role="alert"` only for urgent errors. Takes optional actions via `{% call %}`. |
| `stat(label, value, detail)` | Only for real, sourced values. |
| `empty_state(title, body)` | Say what is missing and offer one next step via `{% call %}`. |
| `page_header(title, eyebrow, lead, keyword)` | Module page title block. Actions via `{% call %}`. |
| `breadcrumbs([(label, href), …])` | The last item is the current page. |
| `dialog(id, title, drawer, description)` | Native `<dialog>`. Open with `data-dialog-open="<id>"`, close with `data-dialog-close`. Put actions in `<div class="dialog__footer">`, safe choice first. |
| `nav_link`, `theme_switch` | Used by the layout. |

CSS-only patterns (see the gallery for markup): `.surface` (`--raised`, `--focal`, `--interactive`, `--flush`), `.table-wrap` + `.table`, tabs (`[data-tabs]` with ARIA roles), `.progress`, `.legend` + `.legend__swatch[data-marker]`, `.bar-track` + `.bar`, `.skeleton` (only while really loading), `.spinner`, `.stack`, `.cluster`, `.grid` (`--grid-min`), `.split` (`--split-aside`).

JavaScript helpers, imported as ES modules from your own script:

```js
import { toast, openDialog, closeDialog, initUI } from "../js/ui.js";
toast("Nilai tersimpan.", { tone: "success" });   // text only, never HTML
initUI(sectionYouJustRendered);                    // enhance markup added after load
```

## Design tokens

Themes: `<html data-tema="malam">` (dark, default) or `data-tema="terang"` (light). Each theme has its own palette: dark is a deep-space ink with lavender light; light is a pearl and porcelain canvas with ink text. Every color below has a value in both themes.

| Group | Tokens |
|---|---|
| Backgrounds | `--color-canvas`, `--color-surface`, `--color-raised`, `--color-sunken`, `--color-overlay`, `--color-glass` |
| Text | `--color-text`, `--color-text-secondary`, `--color-text-muted`, `--color-text-inverse` |
| Borders | `--color-border-subtle`, `--color-border`, `--color-border-strong` (decorative); `--color-border-control`, `--color-border-control-hover` (inputs, buttons; at least 3:1) |
| Accent | `--color-accent`, `--color-accent-soft`, `--color-accent-line`, `--color-action`, `--color-action-hover`, `--color-on-action`, `--color-cyan`, `--color-focus` |
| Status | `--color-success`, `--color-warning`, `--color-danger`, `--color-info` |
| Charts | `--chart-1` … `--chart-6` (categorical), `--chart-seq-1` … `--chart-seq-5` (sequential), `--chart-grid`, `--chart-axis`, `--chart-capacity` |
| Type | `--font-display`, `--font-sans`, `--font-mono`; `--text-2xs` … `--text-display`; `--leading-*`, `--tracking-*` |
| Space and layout | `--space-1` (4px) … `--space-9` (96px), `--space-section`, `--gutter`, `--content-max`, `--prose-max`, `--sidebar-w` |
| Controls | `--control-h` (44px), `--control-h-sm` (36px, dense desktop only; 44px on touch), `--hit-min` |
| Shape and depth | `--radius-xs` … `--radius-xl`, `--radius-pill`, `--shadow-sm` … `--shadow-lg`, `--shadow-glow`, `--z-*` |
| Motion | `--duration-instant` … `--duration-reveal`, `--ease-out`, `--ease-in-out`. All durations drop to 1ms when the user asks for reduced motion. |

All text and status colors are at least 4.5:1 on every background in both themes, and `--color-border-control` is at least 3:1. Measured in the browser: input and button borders are 3.9:1 (dark) and 4.0:1 (light).

## Theme

| Stored value of `orbit-hub.tema` | Result |
|---|---|
| none, or anything unknown | `malam` (dark), the original default |
| `malam` | dark |
| `terang` | light |
| `sistem` | follows the operating system and switches live when it changes |

Values written by the original site (`malam`, `terang`) keep working. `theme-boot.js` runs in `<head>` before any stylesheet, so the first paint already uses the stored theme. Listen for `orbit:theme-change` on `window` if a chart must redraw.

## Personal storage

All personal data lives in one versioned LocalStorage document, read and written only through `static/js/storage.js`.

| Key | Contents |
|---|---|
| `orbit-hub.personal.v1` | Personal document, schema below. |
| `orbit-hub.personal.v1.backup` | Copy of the previous document, written automatically before every import or reset. |
| `orbit-hub.demo.v1` | Reserved for clearly labelled demo data. Demo data must never be written to the personal key. |
| `orbit-hub.tema`, `orbit-hub.tersimpan` | Original theme and bookmark keys, unchanged and not migrated. |

LocalStorage belongs to one browser on one device. It is not an account and it is not encrypted, and clearing site data deletes it. Never store passwords, tokens, official transcript files or other sensitive records in it.

### Schema version 1

```json
{
  "schema": "orbit-hub.personal",
  "version": 1,
  "created_at": "2026-12-03T05:00:00.000Z",
  "updated_at": "2026-12-03T05:00:00.000Z",
  "profile": {
    "display_name": null, "program": null, "cohort": null,
    "curriculum_version": null, "term": null, "timezone": "Asia/Jakarta"
  },
  "onboarding": { "status": "not_started", "step": null, "updated_at": null },
  "capacity": null,
  "grade": { "scale": null, "records": [], "scenarios": [] },
  "roadmap": { "curriculum": null, "course_statuses": {} },
  "planner": { "tasks": [], "reviews": [] }
}
```

| Field | Rule |
|---|---|
| `profile.*` | Text up to 120 characters, or `null` (unknown, not empty). `timezone` is an IANA name; display uses WIB. |
| `onboarding.status` | `not_started`, `in_progress`, `completed`, `skipped`. `step` is 0–20 or `null`. |
| `capacity` | `null` (not set: the module shows its default, labelled as a default) or hours for each of `mon`…`sun`, each a number from 0 to 24. |
| `grade.records`, `grade.scenarios`, `planner.tasks`, `planner.reviews` | Arrays (at most 2000 items) of objects. Each needs a unique `id` of 1–64 characters from `A–Z a–z 0–9 . _ : -`; use `createId("task")`. The module owner defines and validates the other fields. Field names are snake_case, as in `docs/ARCHITECTURE` of the spec pack, so the same JSON can be sent to Python. |
| `grade.scale`, `roadmap.curriculum` | `null` or an object defined by the module owner, including its source and version. |
| `roadmap.course_statuses` | Map from course id to one status (below). |
| Top level | Unknown keys are rejected. Timestamps are ISO 8601 in UTC. |

**Course status (one vocabulary for all modules):** `unknown`, `not_started`, `planned`, `in_progress`, `passed`.
A course without an entry is `unknown`. The PRD's "current" means `in_progress`. There is deliberately no `failed` value: retake handling needs a verified academic policy, and grade records keep their own status. Adding a value is a schema change (see below).

### API

```js
import { load, save, update, previewImport, applyImport, reset, downloadExport, subscribe, createId, COURSE_STATUSES } from "../js/storage.js";

const result = load();          // { ok: true, state, source: "stored" | "empty" } or { ok: false, error, raw }
if (!result.ok) { /* show error.message; offer export of result.raw or a confirmed reset */ }

update((draft) => {             // load, change a copy, validate, save
  draft.planner.tasks.push({ id: createId("task"), title: "Laporan praktikum" });
});                             // { ok: true, state } or { ok: false, error: { code, message, details? } }
```

- `save()` and `update()` never report success unless the browser accepted the write. Error codes include `storage_unavailable`, `storage_full`, `invalid` and `existing_data_unreadable`.
- If stored data is corrupt or comes from a newer version, `load()` returns it untouched as `raw`, and `save()` refuses to overwrite it. Only an explicit user choice (`save(state, { overwriteUnreadable: true })`, `reset()` or a "replace" import) can replace it, and a backup is kept.
- Import: `previewImport(text, currentState)` validates without writing (limit 512 KB) and returns counts plus a merge summary (`added`, `identical`, `conflicts`). Then `applyImport(incoming, { mode: "merge" | "replace" })`. Merge keeps every current record, adds new ids, and fills only empty profile and settings fields; conflicting ids keep the current version.
- `subscribe(listener)` fires on changes from this tab and other tabs.

### Changing the schema

Breaking changes bump the version: add a migration step to `MIGRATIONS` in `storage.js`, raise `SCHEMA_VERSION`, update this section and add tests. Never edit stored data in place without a migration.

## Accessibility and motion checklist for module pages

- Primary controls are at least 44×44 px. `--control-h-sm` is for dense desktop tables only and grows to 44px on touch screens.
- Keep the visible focus ring (`:focus-visible`); do not remove outlines.
- Status is text plus shape, not color alone. Charts need a caption or a table equivalent.
- Tables scroll inside `.table-wrap` (`role="region"`, `aria-labelledby`, `tabindex="0"`), never the whole page.
- Use `toast()` for confirmations, `alert(…, role="alert")` for errors that block work, and inline `field(error=…)` for validation.
- Content must be usable without JavaScript where practical; enhanced widgets start hidden with `.js-only` or via `hidden`.
- Animate only `transform` and `opacity`, use the duration tokens, and stop ambient loops when `prefers-reduced-motion: reduce` matches.
- Check 1440, 1280, 768, 390 and 360 px wide, both themes, and 200% zoom.

## Viewing the component gallery

The gallery has no route in `app.py` on purpose. To view it locally without changing tracked files, run:

```powershell
.\.venv\Scripts\python.exe -c "from flask import render_template; from app import create_app; a = create_app(); a.add_url_rule('/_fondasi', 'fondasi', lambda: render_template('components/showcase.html')); a.run(port=5001)"
```

Then open http://127.0.0.1:5001/_fondasi and switch themes from the header.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`tests/test_foundation.py` covers template blocks, asset paths, fonts and licences, the absence of external resources, macro accessibility output, theme load order and the course-status vocabulary. The original `tests/test_hub.py` is unchanged and must keep passing.

## Open items for module owners

| Item | Owner | Note |
|---|---|---|
| Planner priority (Stage 07) | Planner | The proposed formula averages only the factors that are known. A task with no deadline and only `difficulty = 5` or `personal_priority = 5` scores 100, which is "critical". A task without a deadline must not be shown as deadline-critical: cap such tasks below "high" or show them in a separate "needs a deadline" group, and add a test for it. |
| Time zone on Windows (Stage 07) | Planner | `zoneinfo.ZoneInfo("Asia/Jakarta")` fails on Windows without the `tzdata` package. Use the fixed offset `timezone(timedelta(hours=7), "WIB")` for current WIB deadlines and document it. Indonesia has no daylight saving time, so this is exact for WIB. |
| Grade record status | Grade | Define the grade-record status values (graded, pending, pass/fail, withdrawn, planned) in the Grade module; they are separate from course status. |
| Gallery route | Integration lead | Optional: register `/_fondasi` only when `app.debug` is on. |
| WOFF2 content type | Integration lead | Flask serves `.woff2` as `application/octet-stream` on this setup. Browsers accept it. Optional: `mimetypes.add_type("font/woff2", ".woff2")` in `app.py`. |
| DDP1 rubric | Team | Not yet verified. Until it is, keep academic computation in Python. |
