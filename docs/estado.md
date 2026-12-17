# Estado — Nexo

## Foco actual

Versión 0.1.0 lista para publicar en GitHub. Sin remoto configurado; la publicación espera la decisión del autor.

## Hecho

- CLI completa para bóvedas (init, notas, índices, auditoría, contexto, updates con `.nexo-new`, resolve, rollback, migración, recuperación) y para proyectos (perfiles, contexto, contratos, scope, decisiones, wrap-ups).
- Escrituras transaccionales con lock, journal, before-images y recuperación tras interrupción.
- Scanner de privacidad, skills para agentes, ZIP reproducible de la plantilla (se genera en cada release).
- Documentación de usuario y de mantenimiento, CI para Linux y macOS con Python 3.11–3.13.

## Verificación

- 2026-12-17, macOS, Python 3.13: suite completa OK, scan de privacidad limpio, wheel y sdist instalados en un entorno limpio con prueba de humo de la CLI.
- Sin verificar: Linux, Python 3.11 y 3.12 y la CI, que corre recién con el primer push.

## Pendiente

- Confirmar licencia MIT, nombre de distribución `nexo-kit` y autoría (D-11).
- Fuera de alcance de 0.1: Windows (D-6); estudio, backups y programación de tareas (D-5).
