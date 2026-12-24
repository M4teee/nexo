# Nexo City

<p align="center">
  <img src="assets/city/city-demo-vault.jpg" alt="Nexo City: 3D city generated from the synthetic medium demo vault (city/tools/demo_vault.py)" width="100%">
</p>

**Nexo City** (`nexo-city`) is an Obsidian plugin shipped as part of Nexo that renders your vault as an interactive 3D city inside an Obsidian tab. Every island, tower, building, viaduct, and vehicle is generated directly from your vault's real folders, notes, links, and agent skills.

- **Optional:** it is the `city` package. Vaults made by the installer carry its files turned off until you choose it (*"add Nexo City"*, or `./install.sh --vault PATH --packages city`, `.\install.cmd` on Windows); `nexo obsidian install` adds it to adopted vaults.
- **Read-only:** never creates, edits, moves, or deletes notes.
- **Bilingual interface:** English by default, Spanish when Obsidian's language starts with `es`.
- **License:** MIT; bundles `three.js` r160 (MIT, see [`city/vendor/LICENSE-three.txt`](../city/vendor/LICENSE-three.txt)).

## Contents

[How your city is generated](#how-your-city-is-generated) · [Vault-to-city mapping](#vault-to-city-mapping) · [Customizing the city](#customizing-the-city) · [Commands, settings, and links](#commands-settings-and-links) · [Previewing outside Obsidian](#previewing-outside-obsidian) · [Privacy](#privacy) · [Performance and limits](#performance-and-limits) · [Development](#development) · [Gallery](#gallery)

## How your city is generated

Nexo City runs one deterministic pipeline from a vault snapshot to the 3D scene:

1. **Snapshot:** inside Obsidian, the plugin reads the file list, file sizes, frontmatter properties, and Obsidian's resolved links (`metadataCache.resolvedLinks`). Outside Obsidian, `city/tools/snapshot.py` builds the same read-only snapshot from disk.
2. **Adapter (`city/src/adapter.js`):** applies the active profile (`city/src/profile.js` plus any JSON overrides in plugin settings) to turn top-level folders, subfolders, notes, links, and `SKILL.md` files into a logical model.
3. **Layout and architecture (`layout.js`, `architecture.js`, `traffic.js`):** computes island footprints, index rings, avenues, viaducts, building silhouettes, and skill vehicle routes.
4. **Render (`render.js`):** draws the scene in WebGL using instanced meshes.

**Live refresh without reshuffling.** The plugin listens to vault `create`, `delete`, `rename`, and `metadataCache.resolved` events (debounced 750 ms) and rebuilds only when the vault's structural signature changes — ordinary edits to a note's text move nothing unless they change links, status, or size band.

**Memory of places.** Island positions, tower angles, and building lots are stored in the plugin's own `data.json` (`<vault>/.obsidian/plugins/nexo-city/data.json`), never in notes. Adding or removing a file leaves every other building where it stood. Renaming or moving a file in Obsidian moves its remembered slot with it; files moved while Obsidian was closed are matched by filename on open when unambiguous.

## Vault-to-city mapping

| In your vault | In the city |
|---|---|
| Top-level folder | An **island**; `Home.md`, `README.md`, `Index.md`, `index.md`, or `<Folder>.md` becomes its index tower |
| Standard Nexo template folders | `30-Knowledge` (areas), `20-Projects` (projects), `25-Courses` (courses), `40-References`, `10-Inbox`, `50-Resources`, `90-Archive`, plus root files (`Home`) |
| Any other top-level folder | With subfolders → **focus island** (one tower per subfolder); flat folder → **support island** |
| Subfolder (or top-level note in note-child islands) | A **tower** on a podium connected by an avenue to the island's index ring |
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | Control antenna on the island or tower |
| `ESTADO.md`, `STATE.md`, `STATUS.md` | Status screen on the island podium |
| Workshop folder (`00-System`, `99-System`, `System`, `_system`, `99-sistema`, `00-sistema`, or configured) | **Workshop island**, with one component tower per subfolder (`Templates`, `Indexes`, `Skills`, `Agents`, `Extension`, plus root `documents`) |
| `<workshop>/Skills/<name>/SKILL.md` (or configured `workshop.skills`) | An aerial **vehicle** flying between the skills hangar and the islands it works on |
| `.md` notes, sources (`.pdf`, `.pptx`, `.docx`, `.epub`, …), data (`.json`, `.base`, `.canvas`, `.csv`) | **Buildings**; height grows with file size; hidden files/folders (starting with `.`) and images are ignored |
| Frontmatter `type` / `tipo` | Building silhouette (`concept`, `tool`, `research`, `lecture`/`study`, `note`, `reference`/`source`, `document`/`doc`, `template`) |
| Frontmatter `status` / `estado` | Lighting: `active`/`in-progress` lit; `paused`/`on-hold`, `done`/`finished`/`completed`, `archived`, `inactive` dimmed |
| Explicit `[[links]]` between notes of two islands | **Viaducts** (between focus islands) or **tube connections** (to support islands); index notes are excluded from viaduct counts |
| Links of a selected note | Highlighted arcs to outgoing and incoming notes plus a street path to its tower |

Darker buildings without a light crown are ambient fill: they give urban scale and are not selectable.

## Customizing the city

Any vault — standard or adopted — can customize how folders, towers, skills, and tools are mapped in *Settings › Nexo City › Custom profile (JSON)*. Overrides are stored only in the plugin's `data.json` and merged onto the default profile (`mergeProfile` in [`city/src/profile.js`](../city/src/profile.js)). Invalid JSON is ignored and reported in the settings tab.

Supported top-level keys:

| Key | Purpose |
|---|---|
| `seed` | Integer seed for deterministic geometry and ambient fill |
| `islands` | Map of `"<top-level folder>"` → `{ name, kind, style, emblem, children, depth, childType, description, state, resource, hidden, layout }` |
| `workshop` | `{ folder, skills, name }` — override the system folder, skills folder, or workshop island title |
| `skills` | Map of `"<skill-name>"` → `["<island-id>", "<island-id>:<resource>"]` — explicit routes for skill vehicles |
| `tools` | Optional informational cards in the bottom *Tools* tab: `[{ id, name, state, skills, details, instructions }]` |

Field values for `islands`:
- `kind`: `"focus"` or `"support"`
- `children`: `"folders"`, `"notes"`, `"both"`, or `"none"`
- `depth`: integer `1`–`4` (folder depth at which towers are created)
- `style`: `"mercado"`, `"corporativo"`, `"industrial"`, `"archivo"`, `"puerto"`, `"apagado"`, `"infraestructura"`
- `emblem`: `"indice"`, `"gemelas"`, `"megagrua"`, `"fabrica"`, `"archivo-central"`
- `state`: `"active"`, `"paused"`, `"done"`, `"inactive"`, `"archived"`
- `layout`: `{ bearing, gap, elevation, rug, center }`

### Example 1: Rename an island, set depth 2 for courses, and hide a folder

```json
{
  "islands": {
    "30-Knowledge": {
      "name": "Library"
    },
    "School": {
      "name": "School",
      "kind": "focus",
      "children": "folders",
      "depth": 2,
      "childType": "course",
      "style": "corporativo",
      "emblem": "gemelas"
    },
    "Scratch": {
      "hidden": true
    }
  }
}
```

With `depth: 2`, folders like `School/Active/Signals` and `School/Past/Compilers` each become their own tower labeled as a *course*.

### Example 2: Custom workshop and skills folders with explicit vehicle routes

```json
{
  "workshop": {
    "folder": "System",
    "skills": "System/Skills",
    "name": "Workshop"
  },
  "skills": {
    "capture": ["inbox", "knowledge", "references"],
    "review": ["projects", "knowledge:concepto"]
  }
}
```

Skills not listed in `skills` still fly automatically to any island whose name appears in their `SKILL.md` description.

### Example 3: Optional tools strip in the bottom panel

```json
{
  "tools": [
    {
      "id": "AGENT-A",
      "name": "Local coding agent",
      "state": "ok",
      "skills": 3,
      "details": "capture, research, review",
      "instructions": "AGENTS.md"
    }
  ]
}
```

After saving a custom profile, run **Nexo: Refresh the city from the vault** to apply it.

## Commands, settings, and links

**Ribbon & commands**

| Action | Command |
|---|---|
| Open the city tab | Ribbon building icon, or *Nexo: City* |
| Re-read the vault and rebuild if changed | *Nexo: Refresh the city from the vault* |
| Clear remembered places and lay out from scratch | *Nexo: Rebuild the city from scratch (forgets remembered places)* |
| Highlight the active note's building | *Nexo: Show the current note in the city* |

**Plugin settings** (*Settings › Nexo City*): *Follow the active note* (default on), *Rebuild from scratch*, and *Custom profile (JSON)*. Inside the city view itself, the *Settings* panel controls graphics quality (*High* / *Power saver*), label density, ambient traffic visibility, camera motion (*Smooth* / *Instant*), and whether opening a document uses a new tab or the current tab.

**Obsidian URI & Navigator integration.** Nexo City registers the `obsidian://nexo-city` protocol handler:
- `obsidian://nexo-city` opens the city tab.
- `obsidian://nexo-city?file=<vault-relative-path>` opens the city and highlights that file's building.

When both plugins are enabled, [Nexo Navigator](obsidian.md)'s note context menu offers **Show in Nexo City**, which invokes `obsidian://nexo-city?vault=…&file=…`.

## Previewing outside Obsidian

### Command-line summary (`city/tools/preview.py`)

Runs the real City engine (adapter, layout, architecture, traffic — everything except WebGL) without Obsidian, using macOS JavaScriptCore (`jsc`) or `node`:

```sh
python3 city/tools/preview.py ~/Documents/Nexo
python3 city/tools/preview.py ~/Documents/Nexo --profile custom-profile.json --json
```

`preview.py` is strictly read-only: temporary files are written to a system temporary directory and deleted when it exits. The installer runs this check automatically during stage 8 (on Windows, it needs `node`; without it, stage 8 is `skipped`, not an error). On Windows, use `py` instead of `python3` and `"$HOME\Documents\Nexo"` instead of `~/Documents/Nexo`.

### Standalone browser view (`city/index.html`)

For development or inspecting a synthetic demo vault in a browser (on Windows, use `py` and a folder such as `"$HOME\nexo-demo"` instead of `/tmp/nexo-demo`):

```sh
python3 city/tools/demo_vault.py /tmp/nexo-demo --size medium
mkdir -p city/demo
python3 city/tools/snapshot.py /tmp/nexo-demo --out city/demo/snapshot.json
python3 -m http.server 8000
```

Then open `http://localhost:8000/city/index.html` (or pass `?data=<url>`). `city/demo/` is git-ignored; never commit a snapshot of a real vault.

## Privacy

- No data leaves your machine or vault. Nexo City makes no network calls.
- Nothing is ever written to your Markdown notes or folders. Only `<vault>/.obsidian/plugins/nexo-city/data.json` (settings and place memory) and local `diagnostics.json` (timing/counts) are written inside the plugin directory.
- Snapshots produced by `city/tools/snapshot.py` include note filenames, paths, and simple frontmatter keys — keep them out of public repositories.

## Performance and limits

- **Desktop only** (`isDesktopOnly: true`, Obsidian 1.4+). Not available on Obsidian mobile.
- **Requires WebGL.** If WebGL cannot start, the view shows an error message instead of crashing Obsidian.
- **Large vaults:** buildings, pillars, and vehicles are drawn with instanced meshes and no real-time shadows or post-processing. On very large vaults or slower GPUs, switch *Graphics quality* to **Power saver**, hide *Ambient traffic*, or reduce *Labels* to *Islands and towers only* in the in-view *Settings* panel.
- **Snapshot parser limit:** `city/tools/snapshot.py` counts notes larger than 2 MB without parsing their frontmatter or wiki links.

## Development

Sources live in [`city/`](../city/):

- `city/src/` — pure ES modules (`adapter.js`, `profile.js`, `model.js`, `layout.js`, `architecture.js`, `traffic.js`, `camera.js`, `render.js`, `interaction.js`, `template.js`, `i18n.js`, `city.js`, `util.js`, `page.js`) and `styles.css`. Names are in English; the values and saved keys that vaults, profiles and `data.json` already use (`mercado`, `concepto`, `lotes`…) keep their Spanish form
- `city/plugin/` — Obsidian entry point (`main.js`) and view wrapper CSS (`view.css`)
- `city/tools/` — `demo_vault.py`, `snapshot.py`, `preview.py`
- `city/tests/` — `adapter.test.mjs`, `i18n.test.mjs`
- `city/vendor/` — `three.module.min.js` (r160, MIT)

After editing anything in `city/`, rebuild the committed vault-template bundle with the standard library only (no Node.js required):

```sh
python3 scripts/build_city_plugin.py          # writes src/nexo/data/vault-template/.obsidian/plugins/nexo-city/
python3 scripts/build_city_plugin.py --check  # exit 1 if out of date
PYTHONPATH=src python3 -m unittest tests/test_city.py
```

(On Windows PowerShell: use `py` and `$env:PYTHONPATH = "src"; py -m unittest tests/test_city.py`.)

See [Development](development.md) for the full test and check workflow.

## Gallery

The lead image at the top of this page is a WebGL render of the synthetic medium demo vault generated by `city/tools/demo_vault.py --size medium`.

The images below are captures of synthetic demo vaults (invented notes with placeholder text, no personal data), illustrating close-up architectural views, viaducts, and the in-Obsidian interface:

| | |
|---|---|
| ![Skyline across several islands](assets/city/city-skyline.jpg) | ![Knowledge island with its index tower at the center](assets/city/city-knowledge.jpg) |
| **Skyline.** Islands seen at street level, with index towers and podium towers. | **Knowledge.** Synthesized-notes island built around its index tower, which carries its name. |
| ![Workshop island in the foreground and note islands behind](assets/city/city-vault-workshop.jpg) | ![Workshop island up close](assets/city/city-workshop.jpg) |
| **Workshop and vault.** The system island in front of the note islands. | **Workshop.** The island representing the vault's system folders and skills hangar. |
| ![Top view of all islands and their viaducts](assets/city/city-map.jpg) | ![Plugin interface in an Obsidian tab](assets/city/city-interface.jpg) |
| **Map.** Overview of islands and explicit-link viaducts between them. | **Interface.** An earlier version, in Spanish, inside an Obsidian tab; today it is in English and follows the design at the top of this page. |

All renders were captured directly from the WebGL canvas on synthetic vaults and only resized and compressed (see [`assets/README.md`](assets/README.md)).
