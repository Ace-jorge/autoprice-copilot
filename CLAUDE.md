# AutoPrice Copilot

An AI assistant for used cars (function calling, RAG, a LangGraph agent, MCP and several LLM providers). It is a portfolio project aimed at AI Engineer job openings.

- **Full specification:** `docs/PROYECTO.md`. Read it before any task. Only the user edits it, except for the "Phases" table, which the coordinator may change through the scope-change process in "Maintenance track"; the user approves it by merging the PR.
- **Your role** depends on how the session was opened: `claude --agent desarrollador` (developer) or `claude --agent coordinador` (coordinator). Follow your agent's instructions.

## Workflow between agents (through files)

There are two tracks of work, and the same commands serve both. A command's argument is the **work item**: a phase number (`/fase-plan 12`) or a maintenance issue (`/fase-plan issue-21`).

- **Phases**: product features and scope changes. Each one has a row in the "Phases" table of `docs/PROYECTO.md`. Folder `docs/flujo/fase-N/`, branch `fase-N-<topic>`.
- **Maintenance**: open issues and dependency updates that fix or update what already exists, defined once in "Maintenance track" of `docs/PROYECTO.md`, so they never need a new row there. Folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, PR with `Fixes #N`.

| File | Written by | Command or workflow |
|---|---|---|
| `00-triage.md` (issues only) | Coordinator | `/coord-triage N` |
| `01-plan.md` | Developer (Claude Code) | `/fase-plan <item>` |
| `02-revision-antigravity.md` | Reviewer (Antigravity) | `/revisa-plan <item>` (for issues, only if the triage requires it) |
| `03-decision.md` | Coordinator (Claude Code) | `/coord-plan <item>` |
| `04-implementacion.md` | Developer | `/fase-implementa <item>` |
| `05-revision-codigo-antigravity.md` | Reviewer | `/revisa-codigo <item>` |
| `06-veredicto.md` | Coordinator | `/coord-codigo <item>` |

If `06-veredicto.md` asks for changes, the developer runs `/fase-corrige <item>` and steps 05 and 06 are repeated.

**Dependency bot PRs** (Dependabot, Renovate or similar): the coordinator reviews them with `/coord-deps <PR>` and posts its verdict as a PR comment; the developer applies it with `/fase-corrige deps-<PR>`. Major updates and anything that needs code changes become an issue.

**Scope changes:** an issue that needs a phase goes `/coord-triage` → `/revisa-triage issue-N` (Antigravity) → `/coord-fase issue-N` (coordinator edits only the "Phases" table) → `/spec-pr issue-N` (developer opens the PR) → the user merges it. Then the new phase follows the normal flow.

**One PR per work item:** `/fase-implementa` pushes the branch and opens a PR to `main`. Corrections are pushed to that same PR. `/fase-corrige` merges the PR (merge commit) only when the coordinator approved it and CI is green. Nothing reaches `main` without a PR.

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
- One work item at a time. Do not do work for future phases ahead of time.
- If you find a bug or an improvement that is **outside the scope of the phase**, record it as a GitHub issue (`gh issue create`, with the `bug` or `enhancement` label) and link it from the PR under "Known issues". The coordinator triages it later with `/coord-triage`. Only the PR that fixes it uses `Fixes #N`. What does belong to the phase is fixed in the same PR, without an issue.

## Language

- **English:** code, comments, commits, PRs, `README.md`, `docs/PROYECTO.md`, `docs/DATOS.md`, `docs/EVALS.md`, `docs/flujo/` for new phases, and the agent instructions (`.claude/`, `.agents/`).
- **Spanish:** `docs/explicaciones/` (written in plain Spanish: the user is learning AI engineering and must be able to defend the project in an interview), `README.es.md`, the RAG documents in `data_docs/` (the product is for the Mexican market), and everything said to the user in the terminal or chat (including mentor mode).
- The files of phases 0 to 5 in `docs/flujo/` were written in Spanish and are kept as they are. When reading them, use this glossary: APROBADO = APPROVED, APROBADO CON CAMBIOS = APPROVED WITH CHANGES, CAMBIOS REQUERIDOS = CHANGES REQUESTED, RECHAZADO = REJECTED, Bloqueantes = Blocking, Recomendados = Recommended, Opcionales = Optional, Fuera de alcance = Out of scope, Riesgos y dudas = Risks and open questions, Arquitectura y principios de diseño = Architecture and design principles.
- The file names in `docs/flujo/` and the command names stay in Spanish; they are identifiers.
