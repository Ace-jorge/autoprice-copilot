# AutoPrice Copilot

Asistente de IA sobre autos seminuevos (function calling, RAG, agente LangGraph, MCP y varios proveedores de LLM). Es un proyecto de portafolio para vacantes de AI Engineer.

- **Especificación completa:** `docs/PROYECTO.md`. Léela antes de cualquier tarea. Solo el usuario la modifica.
- **Tu rol** depende de cómo se abrió la sesión: `claude --agent desarrollador` o `claude --agent coordinador`. Sigue las instrucciones de tu agente.

## Flujo entre agentes (por archivos)

Todo vive en `docs/flujo/fase-N/`:

| Archivo | Lo escribe | Comando o workflow |
|---|---|---|
| `01-plan.md` | Desarrollador (Claude Code) | `/fase-plan N` |
| `02-revision-antigravity.md` | Revisor (Antigravity) | `/revisa-plan` |
| `03-decision.md` | Coordinador (Claude Code) | `/coord-plan N` |
| `04-implementacion.md` | Desarrollador | `/fase-implementa N` |
| `05-revision-codigo-antigravity.md` | Revisor | `/revisa-codigo` |
| `06-veredicto.md` | Coordinador | `/coord-codigo N` |

Si `06-veredicto.md` pide cambios, el desarrollador corre `/fase-corrige N` y se repiten los pasos 05 y 06.

**Un PR por fase:** `/fase-implementa` sube la rama `fase-N-<tema>` y abre un PR hacia `main`. Las correcciones se suben a ese mismo PR. `/fase-corrige` mergea el PR (merge commit) solo cuando el coordinador lo aprobó y el CI está en verde. Nada entra a `main` sin PR.

## Comandos del proyecto

- Instalar dependencias: `uv sync`
- Pruebas: `uv run pytest`
- Lint: `uv run ruff check .` y `uv run ruff format --check .`
- Reglas de arquitectura: `uv run lint-imports` (en cuanto existan los contratos de `import-linter`)

La arquitectura, las reglas de dependencia y los principios (KISS, DRY, YAGNI, SOLID, clean code) están en `docs/PROYECTO.md`, sección "Arquitectura y principios de diseño". Son obligatorios para todos.

## Reglas para todos

- Nunca leas, muestres ni copies el contenido de `.env`. Las llaves se leen solo desde variables de entorno en el código.
- Nunca hagas `git push --force` ni reescribas el historial. Solo se borra una rama cuando su PR ya está mergeado (`gh pr merge --delete-branch`).
- En documentos, PRs y commits usa `<ruta-al-repo>`, nunca rutas locales de la computadora del usuario.
- Una fase a la vez. No se adelanta trabajo de fases futuras.
- Si se encuentra un bug o una mejora que queda **fuera del alcance de la fase**, se registra como issue de GitHub (`gh issue create`, con la etiqueta `bug` o `enhancement`) y se enlaza desde el PR en "Known issues". Solo el PR que lo arregle usa `Fixes #N`. Lo que sí es de la fase se corrige en el mismo PR, sin issue.
- Las explicaciones para el usuario van en español sencillo: está aprendiendo AI engineering y tiene que poder defender el proyecto en una entrevista.
