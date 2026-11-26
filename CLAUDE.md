# AutoPrice Copilot

An AI assistant for used cars (function calling, RAG, a LangGraph agent, MCP and several LLM providers). It is a portfolio project aimed at AI Engineer job openings.

- **Full specification:** `docs/PROYECTO.md`. Read it before any task. Only the user edits it.
- **Your role** depends on how the session was opened: `claude --agent desarrollador` (developer) or `claude --agent coordinador` (coordinator). Follow your agent's instructions.

## Workflow between agents (through files)

Everything lives in `docs/flujo/fase-N/`:

| File | Written by | Command or workflow |
|---|---|---|
| `01-plan.md` | Developer (Claude Code) | `/fase-plan N` |
| `02-revision-antigravity.md` | Reviewer (Antigravity) | `/revisa-plan` |
| `03-decision.md` | Coordinator (Claude Code) | `/coord-plan N` |
| `04-implementacion.md` | Developer | `/fase-implementa N` |
| `05-revision-codigo-antigravity.md` | Reviewer | `/revisa-codigo` |
| `06-veredicto.md` | Coordinator | `/coord-codigo N` |

If `06-veredicto.md` asks for changes, the developer runs `/fase-corrige N` and steps 05 and 06 are repeated.

**One PR per phase:** `/fase-implementa` pushes the branch `fase-N-<topic>` and opens a PR to `main`. Corrections are pushed to that same PR. `/fase-corrige` merges the PR (merge commit) only when the coordinator approved it and CI is green. Nothing reaches `main` without a PR.

## Project commands

- Install dependencies: `uv sync`
- Tests: `uv run pytest`
- Lint: `uv run ruff check .` and `uv run ruff format --check .`
- Architecture rules: `uv run lint-imports` (as soon as the `import-linter` contracts exist)

The architecture, the dependency rules and the principles (KISS, DRY, YAGNI, SOLID, clean code) are in `docs/PROYECTO.md`, section "Architecture and design principles". They are mandatory for everyone.

## Rules for everyone

- Never read, show or copy the contents of `.env`. Keys are read only from environment variables in the code.
- Never run `git push --force` or rewrite history. A branch is deleted only after its PR is merged (`gh pr merge --delete-branch`).
- In documents, PRs and commits use `<path-to-repo>`, never local paths from the user's computer.
- One phase at a time. Do not do work for future phases ahead of time.
- If you find a bug or an improvement that is **outside the scope of the phase**, record it as a GitHub issue (`gh issue create`, with the `bug` or `enhancement` label) and link it from the PR under "Known issues". Only the PR that fixes it uses `Fixes #N`. What does belong to the phase is fixed in the same PR, without an issue.

## Language

- **English:** code, comments, commits, PRs, `README.md`, `docs/PROYECTO.md`, `docs/DATOS.md`, `docs/EVALS.md`, `docs/flujo/` for new phases, and the agent instructions (`.claude/`, `.agents/`).
- **Spanish:** `docs/explicaciones/` (written in plain Spanish: the user is learning AI engineering and must be able to defend the project in an interview), `README.es.md`, the RAG documents in `data_docs/` (the product is for the Mexican market), and everything said to the user in the terminal or chat (including mentor mode).
- The files of phases 0 to 5 in `docs/flujo/` were written in Spanish and are kept as they are. When reading them, use this glossary: APROBADO = APPROVED, APROBADO CON CAMBIOS = APPROVED WITH CHANGES, CAMBIOS REQUERIDOS = CHANGES REQUESTED, RECHAZADO = REJECTED, Bloqueantes = Blocking, Recomendados = Recommended, Opcionales = Optional, Fuera de alcance = Out of scope, Riesgos y dudas = Risks and open questions, Arquitectura y principios de diseño = Architecture and design principles.
- The file names in `docs/flujo/` and the command names stay in Spanish; they are identifiers.
