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

## Comandos del proyecto

- Instalar dependencias: `uv sync`
- Pruebas: `uv run pytest`
- Lint: `uv run ruff check .` y `uv run ruff format --check .`

## Reglas para todos

- Nunca leas, muestres ni copies el contenido de `.env`. Las llaves se leen solo desde variables de entorno en el código.
- Nunca hagas `git push --force`, ni borres ramas o el historial.
- Una fase a la vez. No se adelanta trabajo de fases futuras.
- Las explicaciones para el usuario van en español sencillo: está aprendiendo AI engineering y tiene que poder defender el proyecto en una entrevista.
