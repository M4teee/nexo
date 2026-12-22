# Contributing

Nexo should stay small and work without an AI agent. The runtime uses only the Python standard library, makes no network calls, and does not depend on any AI provider.

## Development setup

Requirements: Python 3.11 or newer, Git, macOS or Linux. No Node.js or npm packages are needed.

```sh
./install.sh --dev        # creates .venv, installs Nexo in editable mode, builds both plugins, runs the tests and the privacy scan
. .venv/bin/activate
```

The same by hand: `python -m venv .venv && . .venv/bin/activate && python -m pip install -e .`. Rerunning `./install.sh --dev` is safe.

## Checks

```sh
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m nexo privacy scan .
git diff --check "$(git hash-object -t tree /dev/null)"   # every tracked file, as CI does
```

### Obsidian plugins and CSS snippet

Both plugins are built from source into the vault template using only the Python standard library; the test suite fails if either committed bundle is out of date ([Development and testing](docs/development.md)):

- **Nexo Navigator** (`obsidian-plugin/`, [guide](docs/obsidian.md#development)):
  ```sh
  python3 scripts/build_obsidian_plugin.py          # write the bundle
  python3 scripts/build_obsidian_plugin.py --check  # verify it matches the sources
  ```
- **Nexo City** (`city/`, [guide](docs/city.md#development)):
  ```sh
  python3 scripts/build_city_plugin.py              # write the bundle
  python3 scripts/build_city_plugin.py --check      # verify it matches the sources
  ```
- **Nexo CSS snippet**: `src/nexo/data/vault-template/.obsidian/snippets/nexo.css`.

The Python suite runs `tests/test_obsidian_plugin.py` and `tests/test_city.py`, which also execute the JavaScript tests (`obsidian-plugin/tests/focus.test.js`, `city/tests/adapter.test.mjs`, `city/tests/i18n.test.mjs`) with JavaScriptCore (macOS) or Node.js. To test against a synthetic vault without touching personal notes, generate one with `python3 city/tools/demo_vault.py /tmp/nexo-demo --size medium` and inspect it with `python3 city/tools/preview.py /tmp/nexo-demo` or `./install.sh --vault /tmp/nexo-demo --adopt`.

For changes to skills, follow [Contributing a skill](docs/skills.md#contributing-a-skill): the tests check the skills as a set, and `python3 scripts/eval_skill_triggers.py` measures with a model whether requests reach the right one.

For changes to the views or styles, also check the browser pages by serving the repository root with `python3 -m http.server`: `obsidian-plugin/tests/navigator.html` (behavior), `obsidian-plugin/tests/layout.html` (widths, light/dark, overflow, contrast, CSS leakage), `obsidian-plugin/tests/preview.html`, `obsidian-plugin/tests/snippet.html` (`nexo.css`), and `city/index.html` (standalone City preview against a snapshot of a synthetic demo vault). Regenerate the screenshots in `docs/assets/navigator/` when the Navigator interface changes ([assets README](docs/assets/README.md#navigator-screenshots)). For the degree graph (`src/nexo/data/degree-app/`), check it on the synthetic demo (`PYTHONPATH=src python3 scripts/degree_demo.py /tmp/degree-demo --open`) in dark and light themes and at a narrow width, and regenerate `docs/assets/degree/graph.png` when its interface changes ([assets README](docs/assets/README.md#degree-screenshot)). The project workspace (`src/nexo/data/work-app/`) works the same way with `scripts/work_demo.py` and `docs/assets/work/` ([assets README](docs/assets/README.md#project-workspace-screenshots)).

CI runs the same commands on Linux and macOS with Python 3.11, 3.12, and 3.13, then builds and installs the wheel.

## Guidelines

- Tests use temporary synthetic vaults and repositories; never point them at a real vault or repository.
- Bug fixes come with a regression test. Do not weaken existing tests to make a change pass.
- Do not commit personal notes, credentials, local machine paths, third-party Obsidian plugins or themes (Nexo Navigator in `obsidian-plugin/` and Nexo City in `city/` are Nexo's own), or assets you do not have rights to.
- Vault writes go through `nexo.transaction` (multi-file changes) or `atomic_write_new` (new files); never overwrite user files.
- Explain design changes, including any new runtime dependency, in the pull request and in `docs/architecture.md`.
- Update `CHANGELOG.md` and the affected documentation in the same change.

## Documentation

- The documentation index is [docs/README.md](docs/README.md). Write in clear English, use relative links and image paths, and use neutral example paths such as `/data/Notes`; never a real home directory.
- Describe only what the code does. Label optional, limited and companion features as such, and keep proposals in [docs/roadmap.md](docs/roadmap.md).
- Command examples must come from a real run on synthetic data. Shorten machine-specific paths to `/…/`.
- Images live in `docs/assets/`; their sources, the brand tokens and the regeneration steps are in [docs/assets/README.md](docs/assets/README.md). Diagrams are generated from `docs/assets/src/diagrams.py`: update it when a workflow changes. Screenshots must be real captures, checked at full size for private data before committing.

## Releasing

1. Update `version` in `pyproject.toml` and `__version__` in `src/nexo/__init__.py`, and date the `CHANGELOG.md` entry.
2. Run the checks above and confirm CI is green.
3. Build and inspect the artifacts in a clean environment:

   ```sh
   python -m venv /tmp/nexo-release && /tmp/nexo-release/bin/python -m pip install build twine
   /tmp/nexo-release/bin/python -m build
   /tmp/nexo-release/bin/python -m twine check dist/*
   PYTHONPATH=src python -m nexo template archive dist/nexo-vault-template.zip
   PYTHONPATH=src python -m nexo privacy scan dist
   ```

4. Tag the release (`git tag -a v0.1.0 -m "Nexo 0.1.0"`), push the tag, and create a GitHub release with the three files in `dist/`.
5. PyPI (only once the repository and the tag are public). The README uses relative image paths, which work on GitHub but not on PyPI. Build the PyPI artifacts from a temporary export of the tag with absolute links (replace `OWNER` with the GitHub account that hosts the public repository), then upload them with `twine upload`:

   ```sh
   rm -rf /tmp/nexo-pypi && mkdir /tmp/nexo-pypi
   git archive --prefix=nexo/ v0.1.0 | tar -x -C /tmp/nexo-pypi
   cd /tmp/nexo-pypi/nexo
   python3 scripts/absolute_readme_links.py OWNER nexo v0.1.0
   /tmp/nexo-release/bin/python -m build && /tmp/nexo-release/bin/python -m twine check dist/*
   ```
