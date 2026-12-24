# Development and testing

Nexo uses only the Python standard library at runtime (Python 3.11+) and requires no Node.js or npm packages to build or test. macOS includes JavaScriptCore (`jsc`), which runs the JavaScript test suites; on Linux and Windows, `node` is used when available.

## Quick setup

```sh
./install.sh --dev
. .venv/bin/activate
```

```powershell
# Windows (PowerShell; if it does not let you run scripts, use CMD and .venv\Scripts\activate.bat)
.\install.cmd --dev
.venv\Scripts\Activate.ps1
```

`./install.sh --dev` (`.\install.cmd --dev` on Windows) creates `.venv`, installs Nexo in editable mode (`pip install -e .`), builds both Obsidian plugins, and runs the test suite, the privacy scan and the whitespace check. Rerunning it is safe. On Windows, use `py` instead of `python3`, `$env:PYTHONPATH = "src"` instead of `PYTHONPATH=src`, and a folder such as `"$HOME\nexo-demo"` instead of `/tmp/...`.

## Test suite

```sh
python3 scripts/run_tests.py                # split over your processor's cores; prints only failures
python3 scripts/run_tests.py test_degree    # one module
PYTHONPATH=src python3 -m unittest discover -s tests   # the same tests in one process, several times slower
```

On Windows: `py scripts\run_tests.py` (or `$env:PYTHONPATH = "src"; py -m unittest discover -s tests`).

One test installs Nexo for real (virtual environment and `pip`, in a temporary home) and needs the network, so it runs only with `NEXO_SLOW_TESTS=1`; CI runs it on Linux, macOS, and Windows.

Some tests create symbolic links. On Windows, turn on Developer Mode (Settings) or run them as administrator; Nexo itself does not need either.

The Python suite requires Git and runs exclusively against temporary synthetic vaults and repositories. It includes:

- CLI, vault transactions, updates, migrations, projects, contracts, privacy scanner, and installer tests (`tests/test_*.py`);
- `tests/test_obsidian_plugin.py` — checks the committed Nexo Navigator bundle, version sync, and runs `obsidian-plugin/tests/focus.test.js` via `jsc` or `node`;
- `tests/test_city.py` — checks the committed Nexo City bundle, manifest version, privacy rules, demo vault, snapshot/preview tools, and runs `city/tests/*.test.mjs` via `jsc` or `node`;
- `tests/test_work.py` — the project workspace on synthetic data (`tests/fixtures/work/`): task and artifact state machines, dependencies and plans, workflow templates, gates, loops and approvals, prompt composition, gaps, redaction and freshness, sessions, delegation through an injected router, captured and reported evidence, transactions, the local page's API and the CLI.
- `tests/test_calendar.py` — the study calendar on synthetic data (`src/nexo/data/demo/`): the scheduler's constraints and choices, conflicts, versions and adaptive revisions, the study log, validation, the local server, the CLI and `nexo calendar api`.
- `tests/test_pages.py` — the behaviour of the degree, calendar and project pages: their real scripts against the real API of a synthetic vault, in `jsc` or `node` with a small DOM (`tests/fixtures/pages/`). How they look is still checked by eye.
- `tests/test_records.py`, `tests/test_code_health.py` — shared record helpers, crash recovery with a killed process, evidence and code state; dead imports and copied functions.
- `tests/test_degree_rules.py`, `tests/test_scheduler_rules.py` — the pure rules alone, in a second: limits in tables, and the degree evaluation against a second, naive implementation on random histories.
- `tests/test_degree.py` — the degree roadmap on synthetic plans (`src/nexo/data/demo/`): plan validation, history, unlocks, migrations, the plan editor, batches, the local server and `nexo degree api`.

### Running JavaScript tests directly

With macOS JavaScriptCore:

```sh
JSC=/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc
$JSC -m obsidian-plugin/tests/focus.test.js
$JSC -m city/tests/adapter.test.mjs
$JSC -m city/tests/i18n.test.mjs
```

Or with Node.js (`node <file>`).

## Plugin builds and committed bundles

Because `nexo-kit` has no build step at install time, the built Obsidian plugin bundles are committed under `src/nexo/data/vault-template/.obsidian/plugins/`. Tests fail if a committed bundle drifts from its sources.

| Plugin | Sources | Build script | Output in vault template |
|---|---|---|---|
| Nexo Navigator | `obsidian-plugin/` | `python3 scripts/build_obsidian_plugin.py` | `.obsidian/plugins/nexo-navigator/` |
| Nexo City | `city/` | `python3 scripts/build_city_plugin.py` | `.obsidian/plugins/nexo-city/`, and `towers.js` of the projects page |

Both scripts accept `--check` (exits 1 if the committed copy is stale). `build_obsidian_plugin.py` also accepts `--zip <path>` to package a standalone manual-install archive.

```sh
python3 scripts/build_obsidian_plugin.py --check
python3 scripts/build_city_plugin.py --check
```

## Browser previews and visual tests

Serve the repository root over HTTP:

```sh
python3 -m http.server 8000
```

Then open:

| Page | Purpose |
|---|---|
| `http://localhost:8000/obsidian-plugin/tests/navigator.html` | Automated behavior tests for Nexo Navigator against a simulated Obsidian API |
| `http://localhost:8000/obsidian-plugin/tests/layout.html` | Responsive layout, light/dark contrast, hover stability, and CSS-leakage checks |
| `http://localhost:8000/obsidian-plugin/tests/preview.html` | Visual preview of Nexo Navigator (`?theme=light`, `?layout=widths`) |
| `http://localhost:8000/obsidian-plugin/tests/snippet.html` | Side-by-side dark and light visual check of `.obsidian/snippets/nexo.css` |
| `http://localhost:8000/city/index.html` | Standalone WebGL preview of Nexo City (loads `city/demo/snapshot.json` or `?data=<url>`) |

## Checks by hand on Windows

Windows stays [experimental](platforms.md) until someone does these. If you have such a computer, the result is a welcome contribution: open an issue with what happened in each step.

On a Windows 11 computer with Obsidian, with a user without administrator rights and, better, with a space or an accent in their name:

1. `.\install.cmd --check`, then the installation, in PowerShell 5.1; the plan and the report can be read, and `nexo` works in a new terminal after the step for `PATH`.
2. Obsidian opens the vault; Nexo Navigator, the degree plan, the study calendar and Nexo City open and save.
3. With a note open in Obsidian and the vault inside OneDrive, change the calendar and undo it.
4. Claude Code and Codex see the linked skills in a new session.
5. An update (`git pull`, `.\install.cmd`), `--uninstall` and `--restore`.
6. The same installation with the Python of the Microsoft Store.

## Synthetic demo vault

Never use personal vaults, real paths, or private notes in tests, screenshots, or previews. Generate a deterministic synthetic vault instead:

```sh
python3 city/tools/demo_vault.py /tmp/nexo-demo --size medium
python3 city/tools/preview.py /tmp/nexo-demo
```

To view it in `city/index.html`:

```sh
mkdir -p city/demo
python3 city/tools/snapshot.py /tmp/nexo-demo --out city/demo/snapshot.json
```

`city/demo/` is git-ignored; `tests/test_city.py` fails if any JSON snapshot is left tracked inside `city/`.

For the degree graph, build a synthetic vault with a plan and a realistic history and open it in the browser (the page has no automated visual test):

```sh
PYTHONPATH=src python3 scripts/degree_demo.py /tmp/degree-demo --open
PYTHONPATH=src python3 scripts/calendar_demo.py /tmp/calendar-demo --open   # the study calendar, same idea
PYTHONPATH=src python3 scripts/work_demo.py /tmp/work-demo --open           # the project workspace, a run at its review stage
```

## Privacy scan and diff hygiene

Run before committing or opening a pull request:

```sh
PYTHONPATH=src python3 -m nexo privacy scan .
git diff --check "$(git hash-object -t tree /dev/null)"   # every tracked file, as CI does
```

```powershell
# Windows (PowerShell)
$env:PYTHONPATH = "src"; py -m nexo privacy scan .
git diff --check 4b825dc642cb6eb9a060e54bf8d69288fbee4904   # the empty tree: every tracked file, as CI does
```

The repository includes a `.gitattributes` that keeps LF line endings across platforms.

## Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on every push to `main` and every pull request:

1. **Test matrix** (`ubuntu-latest`, `macos-latest`, and `windows-latest`, Python 3.11 to 3.15; Windows with 3.11, 3.13 and 3.15): full unit test suite, `nexo privacy scan .`, and the whitespace check.
2. **Install job** (`ubuntu-latest`, `macos-latest`, and `windows-latest`): a real `./install.sh` (or `.\install.cmd`) run in a temporary home, with its virtual environment, `pip` and launcher. On Windows also `install.cmd` from PowerShell and from CMD.
3. **Package job** (`ubuntu-latest`, Python 3.11): builds sdist and wheel (`python -m build`), verifies `tests/` is not inside the wheel, installs the wheel into a fresh venv and runs the sdist test suite against it, runs CLI smoke tests (`doctor`, `init`, `vault audit`, `template archive`, `template extract`), and runs `nexo privacy scan dist`.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for contribution guidelines and release steps.
