# Obsidian plugin: Nexo Navigator

**Nexo Navigator** (`nexo-navigator`) is Nexo's Obsidian plugin: a vault navigator for the left sidebar, drawn with the components of Nexo's interface, with a **focus mode** that narrows the tree to one folder, such as a course, an area or a project, and switches between recent focuses in one click. It also opens your [degree plan](degree.md) as an interactive graph in an Obsidian tab (*Nexo: Degree plan*), where you view and edit it.

The navigator works in any Obsidian vault, not only in vaults managed by Nexo. It reads the vault through Obsidian's public plugin API and never creates, moves or deletes files; the degree plan, the study calendar and the projects tab write only through the `nexo` command (see [The degree plan](#the-degree-plan)).

**Commands.** Every Nexo command in the command palette starts with **Nexo:** and names what it opens or does, from Nexo Navigator and [Nexo City](city.md) alike: *Nexo: Navigator*, *Nexo: Degree plan*, *Nexo: Study calendar*, *Nexo: Projects*, *Nexo: City*, *Nexo: Choose focus…*, and so on. The interface is in English, or in Spanish when Obsidian is set to Spanish.

![Nexo Navigator in dark mode: the whole vault on the left, a focus on one course on the right](assets/navigator/navigator-dark.png)

## Contents

[What it looks like](#what-it-looks-like) · [Install](#install) · [Using the navigator](#using-the-navigator) · [Focus mode](#focus-mode) · [The degree plan](#the-degree-plan) · [The study calendar](#the-study-calendar) · [Projects](#projects) · [Settings](#settings) · [Update, back up, uninstall](#update-back-up-uninstall) · [Compatibility and limitations](#compatibility-and-limitations) · [Design notes](#design-notes) · [Development](#development)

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

Nexo Navigator is installed together with the CLI and the Nexo CSS snippet by the canonical installer (`./install.sh`; see the [installation standard](install/standard.md)):

| Your situation | How |
|---|---|
| New Nexo vault | `./install.sh --vault ~/Documents/Nexo` (see [Fresh install](install/fresh-install.md)) |
| Existing Obsidian vault | `./install.sh --vault ~/Documents/MyVault --adopt` (see [Existing vault](install/existing-vault.md)) |
| Already-adopted Nexo vault (plugins & snippet via CLI) | `nexo obsidian install ~/Documents/MyVault` |
| Manual install (no terminal, or Navigator only on Windows) | The ZIP, [manual installation](#manual-installation-zip) |

### With the installer (macOS, Linux)

Requirements: Obsidian 1.4 or newer on a desktop computer, and Python 3.11 or newer. No Node.js and no npm packages are needed.

```sh
git clone https://github.com/M4teee/nexo.git
cd nexo
./install.sh --check --vault ~/Documents/MyVault --adopt
./install.sh --vault ~/Documents/MyVault --adopt
```

When you pass a new or empty path (without `--adopt`), `./install.sh` creates a standard Nexo vault that already includes Nexo Navigator and `nexo.css`, both on, and Nexo City, off unless you chose the `city` package. On an existing vault with `--adopt`, it:

1. checks prerequisites and validates the vault path (refusing symlinks and invalid `community-plugins.json`);
2. backs up any previous plugin folders, `community-plugins.json`, and `appearance.json` outside the vault (see [backups](#update-back-up-uninstall));
3. installs `nexo-navigator`, `nexo-city`, and `snippets/nexo.css` into `<vault>/.obsidian/`, preserving each plugin's `data.json` and your other plugins and themes;
4. enables them in `community-plugins.json` and `appearance.json` **only while Obsidian is closed** (a running Obsidian rewrites those files from memory; if Obsidian is open, enabling is reported as a manual action);
5. verifies the installed files against the packaged build and prints a full report.

Running `./install.sh` again is safe and idempotent. For all flags (`--no-enable`, `--no-update`, `--no-cli`, `--restore`, `--list-backups`, `--uninstall`) see [the installation standard](install/standard.md) and [Upgrade and recovery](install/upgrade-and-recovery.md).

**Standard Nexo vaults.** In a vault created by `nexo init`, both plugins and the snippet are managed template files updated by `nexo vault update` (run automatically by `./install.sh`).

**Windows.** The `./install.sh` installer does not support Windows (see [Platforms](platforms.md)). To use Nexo Navigator on Windows, use the [manual ZIP installation](#manual-installation-zip) below.

### With the Nexo CLI (adopted vaults)

Close Obsidian, then run:

```sh
nexo obsidian install ~/Documents/MyVault
```

This installs the packaged plugins (`nexo-navigator` and `nexo-city`) and the `nexo.css` snippet in one journaled transaction, keeping your other plugins and settings intact. Pass `--no-enable` to leave Obsidian's settings files untouched. Details: [CLI reference](reference/cli.md#nexo-obsidian-install).

### Manual installation (ZIP)

1. Get `Nexo-Obsidian-Extension.zip`, or build it from a checkout: `python3 scripts/build_obsidian_plugin.py --zip Nexo-Obsidian-Extension.zip`. It contains one folder, `nexo-navigator/`, with `main.js`, `manifest.json` and `styles.css`.
2. In Obsidian, open *Settings › Community plugins* and turn off restricted mode if it is on. Click the folder icon next to *Installed plugins* to open the plugins folder (`<vault>/.obsidian/plugins/`).
3. Extract the ZIP there, so that you get `.obsidian/plugins/nexo-navigator/main.js`. If a `nexo-navigator` folder already exists, copy it somewhere first: extracting replaces its files.
4. Back in *Community plugins*, click the reload icon and enable **Nexo Navigator**.

## Using the navigator

| Action | How |
|---|---|
| Open it | It is a tab of the left sidebar (the compass icon), next to Obsidian's file explorer. With *Open at startup* on, it is the visible tab every time Obsidian starts, unless that sidebar is collapsed; the native explorer stays one click away. Command: *Nexo: Navigator* |
| Open a note | Click. ⌘-click (Ctrl-click) or middle-click: new tab. File types Obsidian cannot open go to the system's default app |
| Folder notes | Clicking a folder's name opens its folder note (by default `Home.md`, else `README.md`) and expands the folder; that note is not listed separately. The chevron only expands or collapses |
| Home note | Click the Nexo mark to open the vault's home note (`Home.md` or `README.md` at the root) |
| Context menu | Nexo's actions (focus, new tab, and *Show in Nexo City* when [Nexo City](city.md) is enabled — opens the note's building via `obsidian://nexo-city`) plus the usual ones from Obsidian and other plugins (bookmark, rename, delete…) |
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

## The degree plan

*Nexo: Degree plan* (command palette, or the graduation cap in the ribbon) opens the [degree graph](degree.md) in an Obsidian tab: the same page as `nexo degree open` — graph with entry courses first, list, roadmap, history, recording results and the plan editor — in Nexo City's visual language, following Obsidian's language and light or dark theme. It needs the `degree` package set up in the vault; without it, the tab explains what is missing.

The plugin holds no academic logic and does not write the degree files itself: for every read and change it runs `nexo degree api` (the installed command line, found in `~/.local/bin` or the `PATH`, or the path in *Nexo command*), one at a time, so every change goes through the same validation and journaled writes as the command line, and the page it shows is the one of the installed Nexo. When something changes the degree folder while the tab is open (your agent recorded a result), the tab reloads it.

## The study calendar

*Nexo: Study calendar* (command palette, or the calendar icon in the ribbon) opens the [study calendar](calendar.md) in an Obsidian tab: the same page as `nexo calendar open` — month, week and agenda views, filters, the session panel, drag-and-drop rescheduling, the plan preview and the version history. It needs the `calendar` package set up in the vault; without it, the tab explains what is missing. Like the degree plan, it runs `nexo calendar api` for every read and change and reloads when the calendar folder changes on disk.

## Projects

*Nexo: Projects* (command palette, or the Kanban icon in the ribbon) opens the [project workspace](work.md) in an Obsidian tab: the same page as `nexo work open` — with its Overview, Tasks, Specs and Execution tabs. It needs the `work` package set up in the vault; without it, the tab explains what is missing. It runs `nexo work api` for every read and change and reloads when the workspace folder changes on disk. After an update of Nexo, the three pages renew themselves when you come back to their tab.

## Settings

| Setting | Default | Effect |
|---|---|---|
| Folder notes | `Home, README` | Names of the note that represents a folder, in priority order. Empty: folders have no note |
| Density | Comfortable | Row height of the navigator and of the restyled explorer |
| Open at startup | On | Make the navigator the visible tab of its sidebar when Obsidian starts, without taking the keyboard from the note |
| Reveal the active note | Off | When a note inside the scope opens, expand its folders and mark it |
| Restyle the native file explorer | On | The CSS restyle described above |
| Nexo command | empty | Path of the `nexo` command for the degree plan, the study calendar and the projects tab. Empty: found by itself (`~/.local/bin`, then the `PATH`) |

## Update, back up, uninstall

**Update.** Pull the repository and run `./install.sh` again: it replaces only the files that changed, after a backup. In a Nexo vault, `nexo vault update` (standard layout) or `nexo obsidian install` (adopted) does the same from the installed package. Obsidian loads plugins at startup: reload it afterwards (Command palette › *Reload app without saving*).

**Backups.** Before replacing or removing an installation, the installer copies the plugin folders (`nexo-navigator`, `nexo-city`, settings included), `snippets/nexo.css`, `community-plugins.json` and `appearance.json` to a folder outside the vault, so backups never end up in your notes, your sync or your Git history:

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

Restoring puts back the backed-up plugin folders, snippet and settings files; reload Obsidian afterwards. To recover by hand, copy the backup's `nexo-navigator/` and `nexo-city/` folders into `<vault>/.obsidian/plugins/` and `nexo.css` into `<vault>/.obsidian/snippets/`.

**Uninstall.** Quit Obsidian (or disable the plugin first), then run `./install.sh --uninstall`. It backs up both plugin folders and the snippet, removes them and takes them off `community-plugins.json` and `appearance.json`. Or disable and delete it in *Settings › Community plugins*. Uninstalling leaves your notes untouched; it removes the plugin's own settings (focus, recent focuses), which stay in the backup.

## Compatibility and limitations

- **Desktop only** (`isDesktopOnly`): macOS, Windows and Linux with Obsidian 1.4 or newer. It is not offered on Obsidian mobile.
- **The degree plan, the study calendar and the projects tab run a local command**: `nexo degree api`, `nexo calendar api` or `nexo work api`, nothing else (a test checks the bundle). It needs Nexo installed on the same machine; the other features do not.
- **Themes.** Colors are fixed to Nexo's palette in light and dark mode rather than taken from the theme; fonts come from the theme. Third-party themes that restyle the file explorer heavily may combine oddly with the explorer restyle: turn that setting off. Styles are scoped to the navigator and the file explorer and are checked not to leak onto other buttons, trees or suggestions.
- The navigator does not create, rename or delete by itself: those actions come from Obsidian's standard context menu, as in any plugin view. If one is missing, use the native explorer.
- Its order is fixed: folders first, then natural alphabetical order. The native explorer's sort options do not apply.
- The focus applies to the navigator, not to Obsidian's native explorer.
- Dragging a note carries a link as text: dropping it on a folder does not move the file.
- All rows of the open folders are drawn. In the layout test, one open folder with 1,500 notes renders in about 30 ms (WebKit, a recent Mac); tens of thousands of expanded rows will be noticeably slower.
- What was verified: the plugin's behavior and layout are tested against a simulated Obsidian API in a browser engine (WebKit), at many widths and in both modes, with Obsidian's real base button rules. Rendering inside a running Obsidian was not part of the automated tests; the degree plan tab and the *Nexo:* command names were checked by hand in Obsidian 1.15.

## Design notes

Obsidian's file explorer has no public API to filter its tree, and it draws only the rows on screen. Hiding its rows with CSS or by editing its DOM would break scrolling and depend on internals that change between versions. Focus mode therefore lives in the plugin's own view, built only on public API (`ItemView`, vault events, `Menu`, `FuzzySuggestModal`); the native explorer gets only the optional CSS restyle and the *Focus in Nexo* menu entry (the public `file-menu` event).

Obsidian styles every `<button>` (inline-flex, filled, shadowed). The navigator resets that with Obsidian's own selector plus one class, and each component then sets its look with the same specificity later in the file, so themes that restyle plain buttons do not leak in.

Command names: Obsidian prefixes a plugin's commands with the plugin's name (*Nexo Navigator: …*). Both Nexo plugins rename the command object `addCommand` returns to *Nexo: …*; the id keeps the plugin's prefix, so hotkeys are unaffected, and if Obsidian ever ignored the rename the commands would still work under the plugin's name.

Two calls are not public API and degrade safely: the check for the [Nexo City](city.md) plugin (`nexo-city`, which unlocks *Show in Nexo City* via `obsidian://nexo-city?vault=…&file=…`; if unavailable, the entry is simply not offered) and opening unsupported file types with the system's default app (desktop only).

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
