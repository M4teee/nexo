# Obsidian plugin: Nexo Navigator

**Nexo Navigator** (`nexo-navigator`) is Nexo's Obsidian plugin: a vault navigator for the left sidebar, drawn with the components of Nexo's interface, with a **focus mode** that narrows the tree to one folder, such as a course, an area or a project, and switches between recent focuses in one click.

It works in any Obsidian vault, not only in vaults managed by Nexo. It reads the vault through Obsidian's public plugin API and never creates, moves or deletes files. The interface is in English, or in Spanish when Obsidian is set to Spanish.

![Nexo Navigator in dark mode: the whole vault on the left, a focus on one course on the right](assets/navigator/navigator-dark.png)

## Contents

[What it looks like](#what-it-looks-like) · [Install](#install) · [Using the navigator](#using-the-navigator) · [Focus mode](#focus-mode) · [Settings](#settings) · [Update, back up, uninstall](#update-back-up-uninstall) · [Compatibility and limitations](#compatibility-and-limitations) · [Design notes](#design-notes) · [Development](#development)

## What it looks like

The navigator reuses the components of the [Nexo City](city.md) interface rather than imitating them: the same palette, the same controls, adapted to a sidebar.

| Part | Nexo City component it comes from |
|---|---|
| Header | The top bar: the Nexo mark and wordmark, the underlined `VAULT · FOCUS` tabs, and a boxed group of square tool buttons (choose a focus, reveal the active note, collapse) |
| Focus card | The unit card: registration corners, a status chip with a green dot (`FOCUS`) or a red one (`UNAVAILABLE`), depth ticks, a square close button, and the white primary / outlined secondary action buttons (*Change*, *Up*) |
| Quick switch | The segmented scale control: your recent focuses, the current one pressed |
| Tree | Numbered, letter-spaced section labels with a hairline (`[20] COURSES ———`); the active note is a dark pressed row with registration corners; attachments carry a type chip (`PDF`) |
| Status line | The square marker and the letter-spaced metadata: scope and its size (`FOCUS · 7 NOTES · 3 FOLDERS · 2 FILES`) |

Labels use IBM Plex Mono and the wordmark Inter Tight when they are installed, and Obsidian's monospace and interface fonts otherwise (the screenshots show the fallbacks). Note names stay in Obsidian's interface font, for reading. In dark mode the colors are Nexo City's exactly; light mode mirrors them (paper surfaces, ink marks). Transitions are short and turn off with the system's *reduce motion* setting.

![The same views in light mode](assets/navigator/navigator-light.png)

An optional setting (on by default) also **restyles Obsidian's own file explorer**: numbered section labels for top-level folders, an outlined active note with registration corners, and the button bar as a boxed tool group. It is CSS only, on Obsidian's public CSS variables and long-standing explorer classes; it hides, moves or reorders nothing.

### At every sidebar width

The layout follows the width of the panel, not of the window (CSS container queries), so dragging the sidebar edge adapts it continuously:

![The focus view at 180, 250 and 360 pixels](assets/navigator/navigator-widths.png)

| Panel width | Layout |
|---|---|
| Wider than 400 px | One header row; the focus card puts its actions to the right of the name |
| Up to 300 px (a usual sidebar) | The tabs move to a second header row and share it, as the city's top bar does on small screens |
| Up to 220 px | Actions keep their icons and drop their labels; two recent focuses in the quick switch; type chips hidden below 200 px |
| Up to 180 px | The mark stands for the wordmark |

At any width nothing scrolls sideways or overlaps: names end in an ellipsis (hover shows the full name), breadcrumbs and the quick switch wrap to a second line instead of being cut, and indentation is capped to a share of the width so names deep in a hierarchy stay readable.

## Install

| Your situation | How |
|---|---|
| Any Obsidian vault, from a clone or download of this repository | `./install.sh` (below) |
| A new vault created with `nexo init` | Nothing to do: the plugin is part of the template |
| A vault you put under Nexo with `nexo vault adopt` | `./install.sh`, or `nexo obsidian install <vault>` |
| No terminal | The ZIP, [manual installation](#manual-installation-zip) |

### With the installer (macOS, Linux)

Requirements: Obsidian 1.4 or newer on a desktop computer, and Python 3.8 or newer, which macOS includes once the command line tools are installed (`xcode-select --install`). No Node.js and no npm packages: the plugin is built with Python's standard library.

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh
```

The installer:

1. checks for Python and builds the plugin from `obsidian-plugin/`;
2. finds your vault in Obsidian's own list of vaults. With one vault it asks you to confirm it, with several it asks which one, and it never guesses. `--vault PATH` chooses directly; `--yes` skips the question;
3. checks everything before writing anything: that the folder is an Obsidian vault, that `community-plugins.json` is valid, that nothing on the way is a symbolic link;
4. backs up an existing installation outside the vault (see [backups](#update-back-up-uninstall));
5. writes `main.js`, `manifest.json` and `styles.css` to `<vault>/.obsidian/plugins/nexo-navigator/`, keeping the plugin's settings (`data.json`);
6. enables the plugin in `community-plugins.json`, keeping your other plugins, but only while Obsidian is closed: a running Obsidian rewrites that file from memory. If Obsidian is open, it tells you to enable the plugin in *Settings › Community plugins*;
7. verifies the installed files against the build (SHA-256) and says what to do next.

Running it again with nothing to change writes nothing. A real run on a synthetic vault (the backup holds the previous `community-plugins.json`; undoing a first install is an uninstall):

```console
$ ./install.sh --vault "/…/Demo vault"
Nexo Navigator installer
  built        version 0.1.0 from obsidian-plugin/ (3 files)
  vault        /…/Demo vault
  destination  /…/Demo vault/.obsidian/plugins/nexo-navigator
  backup       /…/obsidian-plugin-backups/Demo-vault-b23d0c61/20261220-171900-647350
  installed    main.js, manifest.json, styles.css
  enabled      added nexo-navigator to community-plugins.json
  verified     3 files match the build (SHA-256), manifest version 0.1.0

Next: open the vault in Obsidian. If it asks about restricted mode, choose to trust the vault's plugins; if Obsidian was already open, reload it (Command palette › “Reload app without saving”).
Undo: ./install.sh --vault "/…/Demo vault" --uninstall
```

**Windows.** Install Python from python.org, then run `py scripts\install.py` from the repository folder; it takes the same options. The installer reads Obsidian's vault list from `%APPDATA%\obsidian` and checks whether Obsidian is running with `tasklist`. It has been tested on macOS; its Windows and Linux branches (vault list and process detection, including Flatpak and Snap installs on Linux) have not been run on those systems yet.

**Standard Nexo vaults.** In a vault created by `nexo init` the plugin is a template file kept current by `nexo vault update`; the installer refuses to write there and says so, so that Nexo's records stay consistent.

### With the Nexo CLI (adopted vaults)

Close Obsidian, then:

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

It uses the plugin bundled with the installed Nexo package, writes in one transaction, and reports `up_to_date` when nothing changed. `--no-enable` leaves `community-plugins.json` alone. Details: [CLI reference](reference/cli.md#nexo-obsidian-install).

### Manual installation (ZIP)

1. Get `Nexo-Obsidian-Extension.zip`, or build it from a checkout: `python3 scripts/build_obsidian_plugin.py --zip Nexo-Obsidian-Extension.zip`. It contains one folder, `nexo-navigator/`, with `main.js`, `manifest.json` and `styles.css`.
2. In Obsidian, open *Settings › Community plugins* and turn off restricted mode if it is on. Click the folder icon next to *Installed plugins* to open the plugins folder (`<vault>/.obsidian/plugins/`).
3. Extract the ZIP there, so that you get `.obsidian/plugins/nexo-navigator/main.js`. If a `nexo-navigator` folder already exists, copy it somewhere first: extracting replaces its files.
4. Back in *Community plugins*, click the reload icon and enable **Nexo Navigator**.

## Using the navigator

| Action | How |
|---|---|
| Open it | It is a tab of the left sidebar (the compass icon), next to Obsidian's file explorer. With *Open at startup* on, it is the visible tab every time Obsidian starts, unless that sidebar is collapsed; the native explorer stays one click away. Command: *Nexo Navigator: Open the navigator* |
| Open a note | Click. ⌘-click (Ctrl-click) or middle-click: new tab. File types Obsidian cannot open go to the system's default app |
| Folder notes | Clicking a folder's name opens its folder note (by default `Home.md`, else `README.md`) and expands the folder; that note is not listed separately. The chevron only expands or collapses |
| Home note | Click the Nexo mark to open the vault's home note (`Home.md` or `README.md` at the root) |
| Context menu | Nexo's actions (focus, new tab) plus the usual ones from Obsidian and other plugins (bookmark, rename, delete…) |
| Links | Drag a note into another note to insert a link |
| Keyboard | ↑ ↓ Home End move; → expands or enters; ← collapses or goes up; Enter opens (⌘-Enter: new tab); Space toggles; typing jumps to a name; Shift-F10 opens the context menu |
| Collapse | The ⌄⌃ tool collapses the folders of the current scope; folders open outside a focus stay as they were |

## Focus mode

Focus mode **filters** the navigator: only the contents of the chosen folder are shown. It is not folding: everything outside the folder is gone from the tree until you leave. It changes no file in the vault.

**Enter a focus**

- *Focus this folder* in the navigator's context menu, or *Focus in Nexo* in the context menu of any folder in Obsidian's file explorer;
- *Focus its folder* on a note's context menu;
- the `FOCUS` tab: it returns to your last focus, or opens the picker if there is none;
- the ⌖ tool, the card's *Change* button, or the command *Choose focus…*: a fuzzy folder picker with recent focuses first;
- the command *Focus the folder of the active note*.

When you enter a focus, its first-level subfolders expand if there are six or fewer, so a course with `Theory`, `Practice` and `Exams` opens ready to use.

**See where you are.** The `FOCUS` tab is underlined, the tree gets a vertical rule on its left, and the focus card shows the folder, its depth and its path from the vault. Clicking the name opens the folder note. Each path segment widens the focus to that folder; on deep paths the middle segments collapse into `…`, which opens a menu with them. The status line counts what the focus contains.

**Switch.** One click on a recent focus in the quick switch, or *Change* for any folder; there is no need to leave first. *Up* widens the focus to the parent folder.

**Leave.** The `VAULT` tab, the ✕ on the card, the vault segment of the path, clicking the current focus in the quick switch, or the commands *Leave focus* and *Toggle focus* (which also returns to the last focus). The complete tree comes back with the folders you had open.

**When folders change.** If the focused folder, or one of its parents, is renamed or moved in Obsidian, the focus follows it, together with the recent focuses and the open folders. If it disappears (deleted, or moved outside Obsidian), the card turns dashed with a red `UNAVAILABLE` chip and the navigator offers *Choose another focus* and *Back to the vault*. The focus is kept, so it comes back by itself if the folder does (an undo, a Git checkout, a sync).

**Persistence.** The focus and the recent focuses are stored in the plugin's `data.json`, so they survive restarts; a change made just before the plugin is disabled is saved too. Open folders are part of the view's state, which Obsidian saves in `workspace.json`, so clicking around does not change files you may keep under version control.

## Settings

| Setting | Default | Effect |
|---|---|---|
| Folder notes | `Home, README` | Names of the note that represents a folder, in priority order. Empty: folders have no note |
| Density | Comfortable | Row height of the navigator and of the restyled explorer |
| Open at startup | On | Make the navigator the visible tab of its sidebar when Obsidian starts, without taking the keyboard from the note |
| Reveal the active note | Off | When a note inside the scope opens, expand its folders and mark it |
| Restyle the native file explorer | On | The CSS restyle described above |

## Update, back up, uninstall

**Update.** Pull the repository and run `./install.sh` again: it replaces only the files that changed, after a backup. In a Nexo vault, `nexo vault update` (standard layout) or `nexo obsidian install` (adopted) does the same from the installed package. Obsidian loads plugins at startup: reload it afterwards (Command palette › *Reload app without saving*).

**Backups.** Before replacing or removing an installation, the installer copies the whole plugin folder (settings included) and `community-plugins.json` to a folder outside the vault, so backups never end up in your notes, your sync or your Git history:

| System | Backup folder |
|---|---|
| macOS | `~/Library/Application Support/Nexo/obsidian-plugin-backups/<vault>-<id>/<timestamp>/` |
| Linux | `$XDG_DATA_HOME/nexo/obsidian-plugin-backups/…` (`~/.local/share/nexo/…`) |
| Windows | `%LOCALAPPDATA%\Nexo\obsidian-plugin-backups\…` |

```sh
./install.sh --list-backups               # what is there, newest first, with the reason and the plugin version
./install.sh --restore                    # put back the latest backup (the current files are backed up first)
./install.sh --restore 20261220-171356-495344
```

Restoring replaces the plugin folder only; reload Obsidian afterwards. To recover by hand, copy the backup's `nexo-navigator/` folder into `<vault>/.obsidian/plugins/`.

**Uninstall.** Quit Obsidian (or disable the plugin first), then run `./install.sh --uninstall`. It backs up the plugin folder, removes it and takes the plugin off `community-plugins.json`. Or disable and delete it in *Settings › Community plugins*. Uninstalling leaves your notes untouched; it removes the plugin's own settings (focus, recent focuses), which stay in the backup.

## Compatibility and limitations

- **Desktop only** (`isDesktopOnly`): macOS, Windows and Linux with Obsidian 1.4 or newer. It is not offered on Obsidian mobile.
- **Themes.** Colors are fixed to Nexo's palette in light and dark mode rather than taken from the theme; fonts come from the theme. Third-party themes that restyle the file explorer heavily may combine oddly with the explorer restyle: turn that setting off. Styles are scoped to the navigator and the file explorer and are checked not to leak onto other buttons, trees or suggestions.
- The navigator does not create, rename or delete by itself: those actions come from Obsidian's standard context menu, as in any plugin view. If one is missing, use the native explorer.
- Its order is fixed: folders first, then natural alphabetical order. The native explorer's sort options do not apply.
- The focus applies to the navigator, not to Obsidian's native explorer.
- Dragging a note carries a link as text: dropping it on a folder does not move the file.
- All rows of the open folders are drawn. In the layout test, one open folder with 1,500 notes renders in about 30 ms (WebKit, a recent Mac); tens of thousands of expanded rows will be noticeably slower.
- What was verified: the plugin's behavior and layout are tested against a simulated Obsidian API in a browser engine (WebKit), at many widths and in both modes, with Obsidian's real base button rules. Rendering inside a running Obsidian was not part of the automated tests.

## Design notes

Obsidian's file explorer has no public API to filter its tree, and it draws only the rows on screen. Hiding its rows with CSS or by editing its DOM would break scrolling and depend on internals that change between versions. Focus mode therefore lives in the plugin's own view, built only on public API (`ItemView`, vault events, `Menu`, `FuzzySuggestModal`); the native explorer gets only the optional CSS restyle and the *Focus in Nexo* menu entry (the public `file-menu` event).

Obsidian styles every `<button>` (inline-flex, filled, shadowed). The navigator resets that with Obsidian's own selector plus one class, and each component then sets its look with the same specificity later in the file, so themes that restyle plain buttons do not leak in.

Two calls are not public API and degrade safely: the check for the Nexo City plugin (the *Show in Nexo City* entry is simply not offered) and opening unsupported file types with the system's default app (desktop only).

## Development

The source is in [`obsidian-plugin/`](../obsidian-plugin/): ES modules in `src/` (`focus.js` is the pure logic, `navigator.js` the view, `main.js` the entry point, `i18n.js` the strings), plus `styles.css` and `manifest.json`, whose version follows Nexo's. `scripts/build_obsidian_plugin.py` bundles them into the vault template with the standard library only; the build is deterministic, and a test fails when the committed build does not match the sources.

```sh
./install.sh --dev                                       # .venv, editable install, build, test suite
python3 scripts/build_obsidian_plugin.py                 # rebuild after editing obsidian-plugin/
python3 scripts/build_obsidian_plugin.py --check         # exit 1 if the template copy is stale
python3 scripts/build_obsidian_plugin.py --zip out.zip   # the ZIP for manual installation
./install.sh --vault /path/to/a/test/vault               # try it in Obsidian
```

| Test | Runs |
|---|---|
| `tests/test_obsidian_plugin.py`, `tests/test_install_script.py` | With the Python suite: build, template, `nexo obsidian install`, the installer (backups, restore, refusals, idempotence) and the ZIP |
| `obsidian-plugin/tests/focus.test.js` | Pure logic. The Python suite runs it with JavaScriptCore (macOS) or Node.js; by hand: `node obsidian-plugin/tests/focus.test.js` |
| `obsidian-plugin/tests/navigator.html` | The built plugin against a simulated Obsidian API: tree, focus, persistence, renames, deletions, keyboard, menus, vault safety |
| `obsidian-plugin/tests/layout.html` | Layout at 150–440 px and a 120–640 px resize sweep, in light and dark: overflow, overlaps, control sizes, contrast, CSS leakage, render time with 1,500 rows |
| `obsidian-plugin/tests/preview.html` | Not a test: the demo views used for the screenshots (`?theme=light`, `?layout=widths`) |

The browser pages need the repository root served over HTTP (`python3 -m http.server`), then open `http://localhost:8000/obsidian-plugin/tests/<page>.html`.
