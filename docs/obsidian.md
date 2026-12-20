# Obsidian plugin: Nexo Navigator

Nexo ships one Obsidian plugin, **Nexo Navigator** (`nexo-navigator`): a vault navigator for the left sidebar with a **focus mode** that narrows the tree to one folder, such as a course, an area or a project. It is part of the vault template, so `nexo init` installs and enables it; `nexo obsidian install` adds it to a vault you adopted.

The plugin reads the vault through Obsidian's public plugin API and never creates, moves or deletes files. Its interface follows Obsidian's language: English, or Spanish when Obsidian is set to Spanish.

## What it looks like

The navigator uses Nexo's visual language (the one of these docs' diagrams and of [Nexo City](city.md)) with the colors of your Obsidian theme, in light or dark mode:

- a quiet header, `NEXO / VAULT` or `NEXO / FOCUS`, with three icon buttons: choose a focus, reveal the active note, collapse all;
- first-level folders as monospace section labels, with their number prefix shown apart and dimmed (`10 INBOX`);
- folders and notes in the interface font, with thin indentation guides and a small chevron;
- a vertical mark on the active note, and a tag with the extension of attachments (`PDF`);
- no shadows, gradients or large radii; transitions are short and disabled with the system's *reduce motion* setting.

An optional setting (on by default) also **restyles Obsidian's own file explorer** with the same language: section labels, quieter states and compact buttons. It is CSS only, built on Obsidian's public CSS variables and long-standing explorer classes; it hides or reorders nothing.

## Using the navigator

| Action | How |
|---|---|
| Open it | It appears as a tab of the left sidebar the first time the plugin runs; afterwards Obsidian remembers where it is. Command: *Nexo Navigator: Open the navigator* |
| Open a note | Click. ⌘-click (Ctrl-click) or middle-click: new tab. File types Obsidian cannot open go to the system's default app |
| Folder notes | Clicking a folder's name opens its folder note (by default `Home.md`, else `README.md`) and expands the folder; that note is not listed separately. The chevron only expands or collapses |
| Context menu | Nexo's actions (focus, new tab) plus the usual ones from Obsidian and other plugins (bookmark, rename, delete…) |
| Links | Drag a note into another note to insert a link |
| Keyboard | ↑ ↓ Home End move; → expands or enters; ← collapses or goes up; Enter opens (⌘-Enter: new tab); Space toggles; typing jumps to a name; Shift-F10 opens the context menu |

## Focus mode

Focus mode **filters** the navigator: only the contents of the chosen folder are shown. It is not folding; everything outside the folder is gone from the tree until you leave.

**Enter a focus**

- *Focus this folder* in the navigator's context menu, or *Focus in Nexo* in the context menu of any folder in Obsidian's file explorer;
- *Focus its folder* on a note's context menu;
- the ⌖ button, or the command *Choose focus…*: a fuzzy folder picker with recent focuses first;
- the command *Focus the folder of the active note*.

When you enter a focus, its first-level subfolders expand if there are six or fewer, so a course with `theory`, `practice` and `exams` opens ready to use.

**See where you are.** A card under the header shows the focused folder and its path from the vault. Clicking the name opens the folder note. Each path segment widens the focus to that folder; on deep paths the middle segments collapse into `…`, which opens a menu with them.

**Switch or leave.** Pick another folder in the picker without leaving first. Leave with the ✕ on the card, the vault segment of the path, the command *Leave focus*, or *Toggle focus*, which also returns to the last focus. Folders you had open stay open.

**When folders change.** If the focused folder, or one of its parents, is renamed or moved in Obsidian, the focus follows it, together with the recent focuses and the open folders. If it disappears (deleted, or moved outside Obsidian), the card says *UNAVAILABLE* and the navigator offers *Choose another focus* and *Back to the vault*. The focus is kept, so it comes back by itself if the folder does (an undo, a Git checkout, a sync).

**Persistence.** The focus and the recent focuses are stored in the plugin's `data.json`, so they survive restarts. Open folders are part of the view's state, which Obsidian saves in `workspace.json`; clicking around does not change files you may keep under version control.

## Settings

| Setting | Default | Effect |
|---|---|---|
| Folder notes | `Home, README` | Names of the note that represents a folder, in priority order. Empty: folders have no note |
| Density | Comfortable | Row height of the navigator and of the restyled explorer |
| Reveal the active note | Off | When a note inside the scope opens, expand its folders and mark it |
| Restyle the native file explorer | On | The CSS restyle described above |

## Installing

**New vaults.** `nexo init` writes the plugin to `.obsidian/plugins/nexo-navigator/` and lists it in `.obsidian/community-plugins.json`. When you open the vault, Obsidian asks whether you trust its author; choose *Trust author and enable plugins*. The plugin files are managed template files: `nexo vault update` keeps them current, and a file you edited is kept with a `.nexo-new` copy beside it, as with any managed file.

**Adopted vaults.** Close Obsidian (it can rewrite `community-plugins.json` while it runs), then:

```console
$ nexo obsidian install Mine
{
  "enabled": true,
  "path": "/…/Mine/.obsidian/plugins/nexo-navigator",
  "plugin": "nexo-navigator",
  "status": "installed",
  "transaction": "5f3c5b6bc6524bdc82d22964d7767207",
  "version": "0.1.0",
  "written": [
    ".obsidian/community-plugins.json",
    ".obsidian/plugins/nexo-navigator/main.js",
    ".obsidian/plugins/nexo-navigator/manifest.json",
    ".obsidian/plugins/nexo-navigator/styles.css"
  ]
}
```

It writes the three plugin files and adds the plugin to `community-plugins.json`, keeping the plugins already listed, in one transaction. `--no-enable` leaves `community-plugins.json` alone, so you can enable the plugin in *Settings › Community plugins*. Run it again after upgrading Nexo to update the plugin; when nothing changed it reports `up_to_date`. The plugin's `data.json` and every other file are never touched, and the vault's manifest stays empty: the plugin files belong to you like the rest of an adopted vault. Details: [CLI reference](reference/cli.md#nexo-obsidian-install).

Obsidian loads plugins at startup: restart it, or toggle the plugin, after an update.

## Design notes

Obsidian's file explorer has no public API to filter its tree, and it draws only the rows on screen. Hiding its rows with CSS or by editing its DOM would break scrolling and depend on internals that change between versions. Focus mode therefore lives in the plugin's own view, built only on public API (`ItemView`, vault events, `Menu`, `FuzzySuggestModal`); the native explorer gets only the optional CSS restyle and the *Focus in Nexo* menu entry (the public `file-menu` event).

Two calls are not public API and degrade safely: the check for the Nexo City plugin (the *Show in Nexo City* entry is simply not offered) and opening unsupported file types with the system's default app (desktop only).

## Limitations

- Desktop only (`isDesktopOnly`).
- The navigator does not create, rename or delete by itself: those actions come from Obsidian's standard context menu, as in any plugin view. If one is missing, use the native explorer.
- Its order is fixed: folders first, then natural alphabetical order. The native explorer's sort options do not apply.
- The focus applies to the navigator, not to Obsidian's native explorer.
- Dragging a note carries a link as text: dropping it on a folder does not move the file.
- All rows of the open folders are drawn; with thousands of rows expanded at once, drawing is slower.

## Development

The source is in [`obsidian-plugin/`](../obsidian-plugin/): ES modules in `src/` (`focus.js` is the pure logic, `navigator.js` the view, `main.js` the entry point, `i18n.js` the strings), plus `styles.css` and `manifest.json`, whose version follows Nexo's. `scripts/build_obsidian_plugin.py` bundles them into the vault template without Node or any dependency; the build is deterministic, and a test fails when the committed build does not match the sources.

```sh
python3 scripts/build_obsidian_plugin.py            # rebuild after editing obsidian-plugin/
python3 scripts/build_obsidian_plugin.py --check    # exit 1 if the template copy is stale
/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc -m obsidian-plugin/tests/focus.test.js
```

The last command runs the logic tests on macOS without Node; the Python suite runs it too when JavaScriptCore is available. `obsidian-plugin/tests/navigator.html` loads the built plugin against a simulated Obsidian API in a browser: serve the repository root (`python3 -m http.server`) and open that page.
