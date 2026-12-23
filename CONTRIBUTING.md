# Contributing

Nexo should stay small and work without an AI agent. The runtime uses only the Python standard library, makes no network calls, and does not depend on any AI provider.

## Development setup

Requirements: Python 3.11 or newer, Git, and macOS, Linux, or Windows 11 (experimental; see [Platforms](docs/platforms.md)). No Node.js or npm packages are needed. The repository includes a `.gitattributes` file that keeps LF line endings.

```sh
./install.sh --dev        # creates .venv, installs Nexo in editable mode, builds both plugins and runs every check below
. .venv/bin/activate
```

```powershell
# Windows (PowerShell; if it does not let you run scripts, use CMD and .venv\Scripts\activate.bat)
.\install.cmd --dev
.venv\Scripts\Activate.ps1
```

The same by hand on macOS/Linux: `python -m venv .venv && . .venv/bin/activate && python -m pip install -e .`. On Windows (PowerShell): `py -m venv .venv; .venv\Scripts\Activate.ps1; python -m pip install -e .`. Rerunning `./install.sh --dev` (`.\install.cmd --dev` on Windows) is safe.

## Checks

```sh
python3 scripts/run_tests.py                              # the whole suite, in parallel
PYTHONPATH=src python -m nexo privacy scan .
PYTHONPATH=src python -m nexo project docs check --strict
git diff --check "$(git hash-object -t tree /dev/null)"   # every tracked file, as CI does
```

```powershell
# Windows (PowerShell)
py scripts\run_tests.py
$env:PYTHONPATH = "src"; py -m nexo privacy scan .
py -m nexo project docs check --strict
git diff --check 4b825dc642cb6eb9a060e54bf8d69288fbee4904   # the empty tree: every tracked file, as CI does
```

On Windows, use `py` instead of `python3`, `$env:PYTHONPATH = "src"` instead of `PYTHONPATH=src`, `.\install.cmd` instead of `./install.sh`, and a folder such as `"$HOME\nexo-demo"` instead of `/tmp/...`.

### Obsidian plugins and CSS snippet

Both plugins are built from source into the vault template using only the Python standard library; the test suite fails if either committed bundle is out of date ([Development and testing](docs/development.md)):

- **Nexo Navigator** (`obsidian-plugin/`, [guide](docs/development.md#browser-previews-and-visual-tests)):
  ```sh
  python3 scripts/build_obsidian_plugin.py          # write the bundle
  python3 scripts/build_obsidian_plugin.py --check  # verify it matches the sources
  ```
- **Nexo City** (`city/`, [guide](docs/city.md#development)):
  ```sh
  python3 scripts/build_city_plugin.py              # write the bundle
  python3 scripts/build_city_plugin.py --check      # verify it matches the sources
  ```
- **CLI reference**: the synopsis in `docs/reference/cli.md` comes from the parser; after changing a command run `python3 scripts/build_cli_reference.py`. A test fails when it is stale.
- **Nexo CSS snippet**: `src/nexo/data/vault-template/.obsidian/snippets/nexo.css`.

The Python suite runs `tests/test_obsidian_plugin.py` and `tests/test_city.py`, which also execute the JavaScript tests (`obsidian-plugin/tests/focus.test.js`, `city/tests/adapter.test.mjs`, `city/tests/i18n.test.mjs`) with JavaScriptCore (macOS) or Node.js. To test against a synthetic vault without touching personal notes, generate one with `python3 city/tools/demo_vault.py /tmp/nexo-demo --size medium` and inspect it with `python3 city/tools/preview.py /tmp/nexo-demo` or `./install.sh --vault /tmp/nexo-demo --adopt`.

For changes to skills, follow [Contributing a skill](docs/skills.md#contributing-a-skill): the tests check the skills as a set, and `python3 scripts/eval_skill_triggers.py` measures with a model whether requests reach the right one.

For changes to the views or styles, also check the browser pages by serving the repository root with `python3 -m http.server`: `obsidian-plugin/tests/navigator.html` (behavior), `obsidian-plugin/tests/layout.html` (widths, light/dark, overflow, contrast, CSS leakage), `obsidian-plugin/tests/preview.html`, `obsidian-plugin/tests/snippet.html` (`nexo.css`), and `city/index.html` (standalone City preview against a snapshot of a synthetic demo vault). Regenerate the screenshots in `docs/assets/navigator/` when the Navigator interface changes ([assets README](docs/assets/README.md#navigator-screenshots)). For the degree graph (`src/nexo/data/degree-app/`), check it on the synthetic demo (`PYTHONPATH=src python3 scripts/degree_demo.py /tmp/degree-demo --open`) in dark and light themes and at a narrow width, and regenerate `docs/assets/degree/graph.png` when its interface changes ([assets README](docs/assets/README.md#degree-screenshot)). The project workspace (`src/nexo/data/work-app/`) works the same way with `scripts/work_demo.py` and `docs/assets/work/` ([assets README](docs/assets/README.md#project-workspace-screenshots)).

CI runs the same checks on Linux, macOS, and Windows (`windows-latest`) with Python 3.11 to 3.15 (Windows: 3.11, 3.13 and 3.15), runs the real installation job on all three, then builds the package and runs the tests of the source distribution against the installed wheel. The source distribution is for building and testing: it leaves out `docs/` and `AGENTS.md`, so install Nexo from a clone.

## Guidelines

- Tests use temporary synthetic vaults and repositories; never point them at a real vault or repository.
- Bug fixes come with a regression test. Do not weaken existing tests to make a change pass.
- Do not commit personal notes, credentials, local machine paths, third-party Obsidian plugins or themes (Nexo Navigator in `obsidian-plugin/` and Nexo City in `city/` are Nexo's own), or assets you do not have rights to.
- Vault writes go through `nexo.transaction` (multi-file changes) or `atomic_write_new` (new files); never overwrite user files.
- Explain design changes, including any new runtime dependency, in the pull request and in `docs/architecture.md`.
- Update `CHANGELOG.md` and the affected documentation in the same change.
- One maintainer reviews everything, so small changes go in faster. Fixes, tests, documentation, translations of the pages and support for the degree plans of more universities are welcome without asking. Open an issue first for a new command, package or data format ([what stays out](docs/roadmap.md#deliberately-outside-the-core)).

## Adding a package

A package is an entry in [`src/nexo/data/catalog.toml`](src/nexo/data/catalog.toml) with its skills ([contributing a skill](docs/skills.md#contributing-a-skill)) and a section in [Packages](docs/packages.md). The installer, `nexo packages` and the agents read the catalog, so nothing else changes.

A package that keeps data in a folder of the vault, like `calendar`, also needs:

1. an `init` command that previews without `--yes`, creates the folder in one transaction and records it under a key of `.nexo/config.toml`, and every other write through `nexo.transaction` with an operation name of its own;
2. a row in `FOLDER_FEATURES` (`scripts/install.py`) and the installer's `--<feature>-folder` option;
3. the operation in `updates.UNDOABLE`, if its changes can be undone;
4. its commands in `cli_parsers.py` and `cli.py`, with `--json`, and the regenerated reference; its folder and key in [Configuration](docs/reference/configuration.md) and in the [setup protocol](docs/install/protocol.md);
5. a synthetic example in `nexo demo`, if it has something to show.

## Documentation

- The documentation index is [docs/README.md](docs/README.md). Write in clear English, use relative links and image paths, and use neutral example paths such as `/data/Notes`; never a real home directory.
- Everything in the repository is written for people who use Nexo or contribute to it. Plans, status, investigations and notes for yourself go in your [private notebook](docs/project-documentation.md), not here. A new Markdown file outside `docs/` and `src/nexo/data/` has to be listed in `.nexo-project.toml`; CI fails if it is not.
- Describe only what the code does. Label optional, limited and companion features as such. [docs/roadmap.md](docs/roadmap.md) has only what users can count on; propose changes in an issue.
- Command examples must come from a real run on synthetic data. Shorten machine-specific paths to `/…/`.
- Do not write Nexo's current version in the documentation or its images: it goes stale with each release. Write `X.Y.Z` in example outputs; the changelog and the GitHub releases carry the number.
- Images live in `docs/assets/`; their sources, the brand tokens and the regeneration steps are in [docs/assets/README.md](docs/assets/README.md). Diagrams are generated from `docs/assets/src/diagrams.py`: update it when a workflow changes. Screenshots must be real captures, checked at full size for private data before committing.

## Releasing

1. Check `version` in `pyproject.toml`, `__version__` in `src/nexo/__init__.py` and both plugin manifests, and date the `CHANGELOG.md` entry. The first change after a release starts the next version in all of them, so that a version never names two different programs.
2. Run the checks above and confirm CI is green.
3. Build and inspect the artifacts in a clean environment:

   ```sh
   python -m venv /tmp/nexo-release && /tmp/nexo-release/bin/python -m pip install build twine
   /tmp/nexo-release/bin/python -m build
   /tmp/nexo-release/bin/python -m twine check dist/*
   PYTHONPATH=src python -m nexo template archive dist/nexo-vault-template.zip
   PYTHONPATH=src python -m nexo privacy scan dist
   ```

4. Tag the release (`git tag -a vX.Y.Z -m "Nexo X.Y.Z"`), push the tag, and create a GitHub release with the three files in `dist/`. Never move or reuse a tag that was pushed.
5. PyPI (only once the repository and the tag are public). The README uses relative image paths, which work on GitHub but not on PyPI. Build the PyPI artifacts from a temporary export of the tag with absolute links (replace `OWNER` with the GitHub account that hosts the public repository), then upload them with `twine upload`:

   ```sh
   rm -rf /tmp/nexo-pypi && mkdir /tmp/nexo-pypi
   git archive --prefix=nexo/ vX.Y.Z | tar -x -C /tmp/nexo-pypi
   cd /tmp/nexo-pypi/nexo
   python3 scripts/absolute_readme_links.py OWNER nexo vX.Y.Z
   /tmp/nexo-release/bin/python -m build && /tmp/nexo-release/bin/python -m twine check dist/*
   ```
