# Nexo contributor instructions

Nexo is a provider-independent CLI and clean Obsidian vault template. Keep user vaults outside this repository. Never copy personal notes, credentials, private machine paths, or academic materials into product artifacts.

- Instalar: `python -m pip install -e .`
- Plugin de Obsidian: tras editar `obsidian-plugin/`, `python scripts/build_obsidian_plugin.py`; para cambios visuales, también `obsidian-plugin/tests/navigator.html` y `layout.html` (ver `CONTRIBUTING.md`).
- Entorno de desarrollo en un paso: `./install.sh --dev`.
- Verificar: `PYTHONPATH=src python -m unittest discover -s tests && PYTHONPATH=src python -m nexo privacy scan .`

## Before editing

- Read `docs/architecture.md`. If `.agents/local/` exists (maintainer notes, not versioned), read its `estado.md` and `decisiones.md` too.
- Follow `CONTRIBUTING.md`: synthetic temporary fixtures only, standard library only at runtime, Python 3.11+.
- Preserve unrelated changes. Do not commit, publish, or install globally unless asked.

## After editing

Report the actual results of the verification command. Update `docs/architecture.md` when a change alters the design, and `CHANGELOG.md` for user-visible changes.
