# Decisiones — Nexo

Una entrada por decisión, la más reciente arriba. Estado: propuesta · aceptada · reemplazada por D-N. El usuario cambia el estado a «aceptada»; las decisiones indicadas directamente por el usuario se registran como aceptadas.

<!-- Formato:
## D-N · Título (AAAA-MM-DD) — propuesta
- **Contexto:** qué problema había.
- **Alternativas:** A (ventaja / desventaja), B (…).
- **Decisión:** qué se eligió y por qué.
- **Consecuencias:** qué cambia o qué queda pendiente.
-->

## D-11 · Licencia MIT y nombre de distribución `nexo-kit` (2026-12-17) — propuesta
- **Contexto:** el árbol heredado tenía un LICENSE provisorio que no otorgaba derechos; sin licencia el repositorio no se puede publicar como producto abierto. `nexo` está ocupado en PyPI.
- **Alternativas:** MIT (texto original del primer commit del proyecto y estándar «público» del ecosistema), Apache-2.0 (concesión de patentes, más larga), mantener sin licencia (no publicable).
- **Decisión:** restaurar MIT con el texto del commit inicial; distribución `nexo-kit`, comando `nexo`.
- **Consecuencias:** el usuario debe confirmar licencia, nombre y autoría antes de publicar.

## D-10 · Contratos de tarea fuera del checkout y reglas fail-closed (2026-12-17) — aceptada
- **Contexto:** un worker podía editar el contrato dentro de su propio worktree, `allowed_paths: []` permitía todo y `src/` coincidía con `src-evil.py`.
- **Alternativas:** confiar en contratos versionados (el worker controla su alcance) o exigir que vivan fuera del checkout revisado.
- **Decisión:** un contrato dentro del checkout inspeccionado es una violación; `allowed_paths` vacío no permite nada; las reglas se comparan por segmentos (`*` dentro de un segmento, `**` entre segmentos, `[` literal); el contrato fija el commit base completo y hashes de config, `info/exclude` y hooks de Git.
- **Consecuencias:** el flujo documentado guarda contratos en un directorio aparte (`../contracts/`).

## D-9 · Comandos de proyecto sin estado `.nexo` (2026-12-17) — aceptada
- **Contexto:** los comandos de proyecto escribían estado y journals dentro del repositorio del usuario, lo que ensuciaba el diff y el propio scope check.
- **Decisión:** los comandos de proyecto solo leen Git y crean archivos nuevos (perfil, contrato, decisión) con escritura atómica que nunca sobrescribe. Las transacciones con journal quedan para la bóveda.
- **Consecuencias:** decisiones y wrap-ups no se pueden revertir con `vault rollback`; se borran como cualquier archivo.

## D-8 · Manifiesto solo para archivos del producto (2026-12-17) — aceptada
- **Contexto:** registrar notas de usuario en el manifiesto hacía que borrar una nota rompiera la validación de toda la bóveda.
- **Decisión:** el manifiesto registra solo archivos del producto (`managed`, `mixed`, `generated`); las entradas `user` heredadas se aceptan y se ignoran. Un archivo del producto borrado es una advertencia y se respeta en los updates (`keep_deleted`).
- **Consecuencias:** las notas del usuario no tienen seguimiento; nunca se tocan.

## D-7 · Códigos de salida estables (2026-12-17) — aceptada
- **Decisión:** 0 éxito; 1 el comando corrió y encontró problemas (`ok: false`); 2 entrada inválida; 3 conflicto o lock ocupado; 4 recuperación necesaria. Con `--json` toda salida, incluidos errores de uso, es un único objeto JSON.
- **Consecuencias:** scripts y CI pueden distinguir hallazgos de errores.

## D-6 · Solo POSIX (macOS y Linux) en 0.1 (2026-12-17) — aceptada
- **Contexto:** la recuperación segura depende de `flock`, `dir_fd`, `O_NOFOLLOW`, hard links y fsync de directorios; el soporte Windows previo solo estaba probado con mocks.
- **Alternativas:** mantener Windows sin CI real (garantía falsa) o declararlo no soportado.
- **Decisión:** Windows no soportado; los comandos que escriben en una bóveda fallan con un error claro sin `fcntl`. El lock espera como máximo 10 s y luego informa conflicto.
- **Consecuencias:** Windows puede reconsiderarse con CI nativo y un diseño de recuperación propio.

## D-5 · Alcance inicial y distribución (2026-12-17) — aceptada
- **Contexto:** una primera versión confiable requiere limitar la superficie y mantener el producto independiente de herramientas externas.
- **Alternativas:** implementar estudio, backups y automatización en el núcleo (más dependencias y estados) o diferirlos con interfaces claras.
- **Decisión:** priorizar proyectos y skills portables; diferir Study, backup, scheduling y orquestación. No incluir plugins/temas de Obsidian, RAG, vectores ni visualización 3D. Nexo no depende de ninguna herramienta de orquestación.
- **Consecuencias:** el ZIP de plantilla no equivale a un release; licencia y nombre en D-11.

## D-4 · Identidad de proyecto por Git common dir (2026-12-17) — aceptada
- **Contexto:** los worktrees deben compartir perfil e identidad del proyecto sin inspeccionar el checkout canónico en lugar del activo.
- **Alternativas:** identificar por cwd/top-level (duplica perfiles en worktrees) o por Git common dir para identidad y cwd actual para estado/diff.
- **Decisión:** buscar el perfil en el checkout activo y, si no está, en el checkout principal; hacer checks y diffs siempre sobre el worktree activo.
- **Consecuencias:** fuera de un repositorio Git los comandos de proyecto fallan con un error de entrada.

## D-3 · Bóveda separada y actualizaciones recuperables (2026-12-17) — aceptada
- **Contexto:** actualizar varios archivos de una bóveda no es transaccional con reemplazos aislados y los archivos pueden contener ediciones del usuario.
- **Alternativas:** sobrescribir archivos coincidentes (pierde cambios), escribir uno a uno (puede quedar parcialmente actualizado), o usar bloqueo exclusivo, diario durable, copias previas, staging y recuperación.
- **Decisión:** toda inicialización, actualización, resolución, migración y reconstrucción de índices usa una operación bloqueada con journal y recuperación; los cambios locales generan conflicto `.nexo-new` (se cierra con `nexo vault resolve`), y los archivos de usuario se preservan. Si la recuperación encuentra un archivo modificado por otro programa, lo conserva y se detiene.
- **Consecuencias:** la recuperación puede requerir `nexo vault recover`; la garantía es recuperación tras fallo, no una operación atómica del filesystem entre muchas rutas.

## D-2 · Núcleo determinista en monorepo modular (2026-12-17) — aceptada
- **Contexto:** la distribución debe poder instalarse y generar bóvedas limpias, sin depender del repositorio de datos ni de un proveedor de agentes.
- **Alternativas:** scripts sueltos (fáciles de empezar, difíciles de instalar y probar), servicio/IDE propio (duplica el entorno de ejecución), paquete Python con plantilla incluida (un solo núcleo verificable y distribución híbrida).
- **Decisión:** paquete modular `src/nexo/`, Python >=3.11, `argparse`, `tomllib`, biblioteca estándar en runtime, setuptools solo para build, y plantilla incluida como package data. `unittest` evita dependencias de prueba.
- **Consecuencias:** nombre de distribución y licencia resueltos en D-11.

## D-1 · Nombre del proyecto: Nexo (2026-12-14) — aceptada
- **Contexto:** «Nexus» choca con un plugin de Obsidian homónimo (agentes de IA, MCP y CLI `nexus`) y con otros ocho plugins que contienen la palabra.
- **Alternativas:** The Nexus (mismo choque), Notewright, Gnomon, Skein, Rhizome.
- **Decisión:** Nexo, elegido por el usuario. Sin coincidencias en el directorio de plugins y temas de Obsidian (2026-12-14). La vista 3D (plugin `nexo`) conserva el mismo nombre.
- **Consecuencias:** `nexo` está ocupado en PyPI y npm; el nombre del paquete queda pendiente (`nexo-kit` y `nexo-vault` estaban libres).
