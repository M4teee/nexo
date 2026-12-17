# Nexo contributor instructions

Nexo is a provider-independent CLI and clean Obsidian vault template. Keep user vaults outside this repository. Never copy personal notes, credentials, private machine paths, or academic materials into product artifacts.

- Instalar: `python -m pip install -e .`
- Verificar: `PYTHONPATH=src python -m unittest discover -s tests && PYTHONPATH=src python -m nexo privacy scan .`

## Before editing

- Read `docs/architecture.md`, `docs/decisiones.md` (design decisions), and `docs/estado.md` (current state).
- Follow `CONTRIBUTING.md`: synthetic temporary fixtures only, standard library only at runtime, Python 3.11+.
- Preserve unrelated changes. Do not commit, publish, or install globally unless asked.

## After editing

Report the actual results of the verification command. Update `docs/estado.md` only when implementation or verification status changes, and record design decisions in `docs/decisiones.md`.
