# Estado — Nexo

## Foco actual

Versión 0.1.0 lista para publicar en GitHub, pendiente de autorización del usuario. No publicada, sin remoto configurado.

## Hecho

- CLI `nexo` en Python 3.11+ solo con biblioteca estándar; plantilla de bóveda y skills como package data; ZIP de plantilla reproducible verificado por test.
- Bóveda: init, notas, índices recursivos, auditoría, context packs, updates con conflictos `.nexo-new`, `vault resolve`, rollback, migración de esquema 0 a 1 y recuperación automática.
- Transacciones (Wave 1): lock POSIX con timeout de 10 s, journal durable, before-images, staging, validación, rollback ante excepción o Ctrl-C, recuperación que conserva reemplazos concurrentes.
- Proyectos (Wave 3): perfiles con soporte de worktrees y repositorios bare, contexto con revisión resuelta, contratos fuera del checkout con reglas por segmentos, scope con cambios commiteados, staged, sin seguimiento, metadata y hooks de Git.
- Privacidad: scanner con archivos que Git publicaría, directorios ignorados escaneados completos, archivos sueltos, ZIP/tar anidados y UTF-16.
- Defectos corregidos de la auditoría: borrar una nota rompía la bóveda; inyección de opciones en `--base`; `allowed_paths` vacío permitía todo; `src/` coincidía con `src-evil.py`; scan de archivo o ruta inexistente devolvía `ok`; base sin registrar en archivos regenerados.
- Revisión independiente final: 11 hallazgos corregidos con regresiones (replace refs y symlinks commiteados en scope, flags de índice, `.gitignore` autoignorado, interrupción en `prepared`, restauración que no toca archivos no escritos, snapshot previo al plan de update, errores sin JSON, rollback podado, `schema_version`, contexto sin perfil).
- Producto (Wave 4): README, LICENSE MIT, SECURITY, CHANGELOG, CONTRIBUTING, CI (Linux y macOS, Python 3.11–3.13), referencia CLI y guías actualizadas.

## Verificación

- 2026-12-17, macOS, Python 3.13, desde un clon nuevo: 145 tests OK; cada uno de los 9 commits pasa su propia suite; `nexo privacy scan .` sin hallazgos; `git diff --check` contra el árbol vacío limpio; wheel y sdist construidos, instalados en un venv limpio y probados (init, note, index, audit, update, contract, scope); el sdist pasa la suite (1 skip: no incluye `downloads/`).
- No verificado: Linux, Python 3.11 y 3.12, y la CI (no hay remoto).

## Pendiente del usuario

- Confirmar licencia MIT, nombre `nexo-kit` y autoría (D-11); crear el repositorio remoto y publicar.
- Windows no soportado (D-6). Study, backup y scheduling diferidos (D-5).

## Última sesión

- 2026-12-17 · Takeover y preparación de release: Waves 3 y 4 completas, historia reorganizada en commits limpios.
