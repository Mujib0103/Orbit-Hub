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
| `templates/components/scene.html` | Orbital scene macro (`horizon` hero, `sphere` entry art). Stage 03. |
| `templates/beranda.html` | Landing narrative plus the original catalog (`#fitur`). Stage 03. |
| `templates/personal/mulai.html` | Personal entry and onboarding. Built, **not routed** (see "Entry and onboarding"). |
| `static/css/tokens.css` | Every color, font, spacing, radius, shadow and motion value, for both themes. |
| `static/css/base.css` | Fonts, reset, typography classes, focus style, accessibility helpers. |
| `static/css/layout.css` | Containers, `stack`, `cluster`, `grid`, `split`, page header, site header and footer. |
| `static/css/components.css` | Component styles. |
| `static/css/scene.css` | Scene layers, both theme palettes, the shared pause control. |
| `static/css/landing.css`, `static/css/entry.css` | Landing sections; entry split layout and onboarding steps. |
| `static/js/theme-boot.js` | Sets the theme before the first paint. |
| `static/js/theme.js` | Theme controls and cross-tab sync. |
| `static/js/ui.js` | Menu, dialogs, tabs and `toast()`. |
| `static/js/storage.js` | Personal storage contract, version 1. |
| `static/js/orbit.js` | Entry module loaded on every page. |
| `static/js/cosmos.js` | Scene engine: `mountScene(el)`. |
| `static/js/landing.js`, `static/js/onboarding.js` | Landing behaviour; onboarding flow (storage via `storage.js` only). |
| `static/galaksi.css`, `static/galaksi.js` | The original catalog pages (beranda, pengantar, 404), now on the shared tokens. |
| `static/assets/fonts/` | Self-hosted OFL fonts, licences and checksums. |
| `tests/test_foundation.py` | Contract tests for all of the above. |
| `tests/test_landing.py` | Stage 03 contracts: links, labels, catalog, motion safety, entry page. |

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
- Any ambient motion longer than 5 s needs a visible pause control (WCAG 2.2.2); reuse `.scene-toggle`.

## Orbital scene (Stage 03)

```jinja
{% from "components/scene.html" import scene %}
{{ scene("horizon", id="langit-utama", seed=7) }}   {# planet horizon at the bottom of a hero #}
{{ scene("sphere", id="langit-masuk", seed=11) }}   {# whole planet with orbits, entry art #}
```

Load `css/scene.css` in `{% block gaya %}` and mount it from a page module:

```js
import { mountScene } from "../cosmos.js";
const scene = mountScene(el, { onState, quiet: ".selector-of-copy" });
scene.toggle(); scene.pause(); scene.resume(); scene.destroy();
```

- The markup alone is a complete static picture (CSS sky and stars, SVG orbits, CSS/SVG planet). JavaScript upgrades it; if canvas fails or JavaScript is off, the static picture stays.
- Layers: CSS sky → three canvas star layers (seeded, drawn once per layout, moved only by `transform`) → SVG orbits → per-pixel shaded planet (rendered once per layout in ~8 ms slices) → satellites with trails on one canvas. The scene is `aria-hidden` and ignores the pointer.
- One `requestAnimationFrame` loop. It runs only while the scene is on screen, the tab is visible, the user has not paused it and `prefers-reduced-motion` is not `reduce`. Otherwise one static frame. `pagehide` stops it. If the first ~2 s average more than 24 ms a frame, it drops to a 30 fps "lite" mode.
- State for CSS and QA: `data-live`, `data-planet="ready"`, `data-motion="running|paused|idle|reduced|static"`.
- `quiet` names an element (the hero copy) behind which satellites fade to 10%, so nothing moves across text.
- Orbits are SVG `<ellipse data-orbit data-period data-phase data-tone data-depth>`; periods stay in the 18–45 s ambient range.
- Every page with a scene shows a pause control (`[data-scene-toggle]`, hidden until there is motion to pause).
- Light theme is its own art direction ("astronomical atlas": pearl paper, ink-violet stars and cross markers, faint chart arcs, porcelain planet), not an inverted night sky.

## Landing (Stage 03)

Sections in order: hero, `#orbit`, `#nilai`, `#roadmap`, `#planner`, `#fitur` (catalog), `#faq`, closing call to action. The `#ruang` section (personal space + status board) is hidden on purpose with a Jinja comment and must not be rendered or linked; the footer "Ruang pribadi" link goes to the Dasbor. Rules the tests enforce:

- The catalog markup, ids and empty texts are unchanged (`tests/test_hub.py` and `static/galaksi.js` rely on them). Only `_kartu.html` may say "Buka fitur"; other module links say "Buka modul" or "Lihat pengantar".
- Every link goes to an anchor on the page or a route that exists. Nothing links to `/mulai` until that route is registered.
- Numbers in the Grade, Roadmap and Planner illustrations are labelled as examples ("Ilustrasi", "Data sintetis · bukan kurikulum resmi", "bukan penilaian kesehatan mental").
- Planned or unverified integrations (SSO UI, SLCM, community reviews) are never shown as available anywhere on the page.
- Sections fade in on scroll only after `landing.js` adds `reveal-ready` to `<html>`. Without JavaScript, and with reduced motion, everything is visible.

## Entry and onboarding

`templates/personal/mulai.html` is finished and tested, but it is **not routed**, because `app.py` belongs to the routing owner. Route contract for the integration lead:

```python
# app.py, inside create_app()
@app.get("/mulai")
def mulai():
    return render_template("personal/mulai.html")
```

- No template context is needed. Endpoint name is free; the template links only to `beranda`.
- After registering it, add a link where the team wants one (for example a header item "Ruang pribadi" or the hero's secondary action), and switch the "Ruang pribadi dan onboarding" row in `#ruang` from "Disiapkan" to "Tersedia".
- `tests/test_landing.py::test_semua_tautan_menuju_tujuan_nyata` asserts that the landing does not link to `/mulai`. Update that assertion when the route lands.

Behaviour (`static/js/onboarding.js`):

| Situation | What happens |
|---|---|
| First visit | Step 1 shows. Nothing is written until the user presses Lanjut, Lewati or finishes. |
| Lanjut / Kembali | Valid fields are saved as a draft: `onboarding = {status: "in_progress", step, updated_at}`. |
| Reload mid-way | Resumes at the saved step with the saved answers. |
| Finish | `status: "completed"`, `step: null`. The page then opens on a summary, never on step 1 again. |
| Lewati dulu | `status: "skipped"`; valid answers on the current step are kept. |
| Ubah jawaban | Edits a completed/skipped onboarding; saved only on "Simpan perubahan", "Batal" discards. |
| Unreadable stored data | Warning alert; the wizard is hidden and nothing is written. |
| Storage unavailable or full | Error alert (`role="alert"`); the step does not advance; nothing is claimed saved. |

Fields written: `profile.display_name`, `profile.program`, `profile.cohort` (4-digit year), `profile.term` (semester number as a string, `"1"`–`"14"`), `capacity` (only when the user changes it: `null` or the same hours for Monday–Friday and for Saturday–Sunday). `profile.curriculum_version` is never written: there is no official curriculum dataset. There is no account, email, password or SSO field.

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

`tests/test_landing.py` covers the Stage 03 landing and entry contracts listed above.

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
| `/mulai` route | Integration lead | Register the entry route (contract above), then link to it and update the status board row and the landing test assertion. |
| Response compression | Integration lead | The Flask dev server sends CSS/JS/HTML uncompressed (landing ≈ 349 KB). With gzip the same page is ≈ 180 KB (measured in Stage 03 QA). Enable compression on whatever serves the demo. |
