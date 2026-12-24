# Obsidian plugin: Nexo Navigator

**Nexo Navigator** (`nexo-navigator`) is Nexo's Obsidian plugin: a vault navigator for the left sidebar, drawn with the components of Nexo's interface, with a **focus mode** that narrows the tree to one folder, such as a course, an area or a project, and switches between recent focuses in one click. It also opens your [degree plan](degree.md) as an interactive graph in an Obsidian tab (*Nexo: Degree plan*), where you view and edit it.

The navigator works in any Obsidian vault, not only in vaults managed by Nexo. It reads the vault through Obsidian's public plugin API and never creates, moves or deletes files; the degree plan, the study calendar and the projects tab write only through the `nexo` command ([how](#the-degree-plan-the-calendar-and-your-projects)).

**Commands.** Every Nexo command in the command palette starts with **Nexo:** and names what it opens or does, from Nexo Navigator and [Nexo City](city.md) alike: *Nexo: Navigator*, *Nexo: Degree plan*, *Nexo: Study calendar*, *Nexo: Projects*, *Nexo: Study timer*, *Nexo: City*, *Nexo: Choose focus…*, and so on. The interface is in English, or in Spanish when Obsidian is set to Spanish.

![Nexo Navigator in dark mode: the whole vault on the left, a focus on one course on the right](assets/navigator/navigator-dark.png)

## What it looks like

The navigator uses the palette and the controls of [Nexo City](city.md), adapted to a sidebar: a header with the `VAULT · FOCUS` tabs, a card with the current focus, your recent focuses, the tree, and a status line that counts what is shown. The palette is Nexo's in dark and light mode; note names stay in Obsidian's interface font. Transitions turn off with the system's *reduce motion* setting.

![The same views in light mode](assets/navigator/navigator-light.png)

An optional setting (on by default) also **restyles Obsidian's own file explorer**: numbered section labels for top-level folders, an outlined active note with registration corners, and the button bar as a boxed tool group. It is CSS only, on Obsidian's public CSS variables and long-standing explorer classes; it hides, moves or reorders nothing.

The layout follows the width of the panel, so you can drag the sidebar to any size: labels shrink to icons, long names end in an ellipsis (hover shows them whole), and nothing scrolls sideways.

![The focus view at 180, 250 and 360 pixels](assets/navigator/navigator-widths.png)

## Install

The [installer](installation.md) adds the navigator with the rest of Nexo. In a vault that Nexo already manages:

```sh
nexo obsidian install ~/Documents/MyVault      # with Obsidian closed; --no-enable leaves its settings alone
```

### Manual installation (ZIP)

Without using the installer:

1. Get `Nexo-Obsidian-Extension.zip`, or build it from a checkout: `python3 scripts/build_obsidian_plugin.py --zip Nexo-Obsidian-Extension.zip` (`py` on Windows). It contains one folder, `nexo-navigator/`, with `main.js`, `manifest.json` and `styles.css`.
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

## The degree plan, the calendar and your projects

Three commands open Nexo's pages in Obsidian tabs. Each needs its package set up in the vault; without it, the tab says what is missing.

| Command | Page | Same as |
|---|---|---|
| *Nexo: Degree plan* | the [degree graph](degree.md): list, roadmap, history, recording results and the plan editor | `nexo degree open` |
| *Nexo: Study calendar* | the [study calendar](calendar.md): month, week and agenda, sessions, time studied, plan preview and versions | `nexo calendar open` |
| *Nexo: Projects* | the [project workspace](work.md) and the notebook of each project, whose notes open in Obsidian with a button | `nexo work open` |

The tabs hold no rules of their own: for every read and change they run the installed `nexo` command, so everything goes through the same validation as the command line. They reload when your agent changes the files, and renew themselves after an update of Nexo.

**One rail.** The rail on the left of every page, and of Nexo City, starts with the parts of Nexo that this vault has: the city, the degree plan, the calendar, the projects and the study timer. Press one to go there: a tab that is already open is shown, and otherwise it opens in the same tab. Below the line are the tools of the page itself.

## The study timer

*Nexo: Study timer* opens a small card in the right sidebar: it counts pomodoros for a session, a subject or a project, and records them in the [study calendar](calendar.md#the-study-timer), which plans what is left. *Nexo: Start or pause the study timer* can have a hotkey. It needs the `calendar` package; without it the timer counts, and keeps what it counted until the calendar is set up.

## Settings

| Setting | Default | Effect |
|---|---|---|
| Folder notes | `Home, README` | Names of the note that represents a folder, in priority order. Empty: folders have no note |
| Density | Comfortable | Row height of the navigator and of the restyled explorer |
| Open at startup | On | Make the navigator the visible tab of its sidebar when Obsidian starts, without taking the keyboard from the note |
| Reveal the active note | Off | When a note inside the scope opens, expand its folders and mark it |
| Restyle the native file explorer | On | The CSS restyle described above |
| Nexo command | empty | Path of the `nexo` command for the degree plan, the study calendar and the projects tab. Empty: found by itself (`~/.local/bin`, then the `PATH`; `%USERPROFILE%\.local\bin\nexo.exe` on Windows) |

## Update, back up, uninstall

Ask your agent to update Nexo, or pull the repository and run `./install.sh` (`.\install.cmd` on Windows) again; then reload Obsidian. The installer backs up the plugins, their settings and Obsidian's settings files outside the vault before changing them. [Upgrade and recovery](install/upgrade-and-recovery.md#plugin-backups-restore-and-uninstall) explains how to restore a backup or uninstall. Uninstalling leaves your notes untouched.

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

## Development

The source is in [`obsidian-plugin/`](../obsidian-plugin/). [Development](development.md) covers the build, the tests and the browser pages, and [Architecture](architecture.md#obsidian-plugin) the design.
