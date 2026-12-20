# Contributing

Nexo should stay small and work without an AI agent. The runtime uses only the Python standard library, makes no network calls, and does not depend on any AI provider.

## Development setup

Requirements: Python 3.11 or newer, Git, macOS or Linux.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

## Checks

```sh
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m nexo privacy scan .
git diff --check
```

The Obsidian plugin's sources are in `obsidian-plugin/src/`. After changing them, rebuild the bundled copy in the vault template; the test suite fails if it is out of date:

```sh
python scripts/build_obsidian_plugin.py          # write the bundle
python scripts/build_obsidian_plugin.py --check  # verify it matches the sources
```

CI runs the same commands on Linux and macOS with Python 3.11, 3.12, and 3.13, then builds and installs the wheel.

## Guidelines

- Tests use temporary synthetic vaults and repositories; never point them at a real vault or repository.
- Bug fixes come with a regression test. Do not weaken existing tests to make a change pass.
- Do not commit personal notes, credentials, local machine paths, third-party Obsidian plugins or themes (Nexo Navigator, in `obsidian-plugin/`, is Nexo's own), or assets you do not have rights to.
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
