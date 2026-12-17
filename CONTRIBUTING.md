# Contributing

Nexo aims to stay small, local-first, and useful without an AI agent. Core behavior is deterministic and uses only the Python standard library. Integrations must stay optional and must not make the core depend on a provider, a vault path, or a network service.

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

CI runs the same commands on Linux and macOS with Python 3.11, 3.12, and 3.13, then builds and installs the wheel.

## Guidelines

- Tests use temporary synthetic vaults and repositories (`tempfile`); never point tests at a real vault or repository.
- Every bug fix comes with a regression test. Do not weaken or skip existing tests to make a change pass.
- Do not commit personal notes, real credentials, local machine paths, academic material, third-party Obsidian plugins or themes, or assets you do not have rights to.
- Vault writes go through `nexo.transaction` (multi-file changes) or `atomic_write_new` (new files); never overwrite user files.
- If you change the vault template in `src/nexo/data/vault-template/`, rebuild the ZIP with `PYTHONPATH=src python -m nexo template archive downloads/nexo-vault-template.zip --force`; a test checks that it matches.
- New runtime dependencies need a recorded decision in `docs/decisiones.md`.
- Update `CHANGELOG.md` and the affected documentation in the same change.

## Releasing

1. Update `version` in `pyproject.toml` and `__version__` in `src/nexo/__init__.py`, and date the `CHANGELOG.md` entry.
2. Run the checks above and confirm CI is green.
3. Build and inspect the artifacts in a clean environment:

   ```sh
   python -m venv /tmp/nexo-release && /tmp/nexo-release/bin/python -m pip install build
   /tmp/nexo-release/bin/python -m build
   python -m nexo privacy scan dist
   ```

4. Tag the release (`git tag -a v0.1.0 -m "Nexo 0.1.0"`), push the tag, and create a GitHub release with the wheel, sdist, and `downloads/nexo-vault-template.zip`.
