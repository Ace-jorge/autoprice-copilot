# Phase 11 — Technical review of the plan

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-11/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `src/autoprice_copilot/tools/listings.py`, `src/autoprice_copilot/tools/models.py`, `src/autoprice_copilot/config.py`, `tests/test_tools_listings.py`, `evals/preguntas.yaml`, `evals/results/*.jsonl` (run 4), `evals/results/run-3/README.md`, `docs/EVALS.md`, `README.md`, `README.es.md`, and `docs/flujo/fase-9/01-plan.md` / `docs/flujo/fase-10/03-decision.md`.

Overall, the plan is concise, well-evidenced, and tightly scoped to Phase 11 (`docs/PROYECTO.md`, line 223). Confining the code change to `src/autoprice_copilot/tools/listings.py` preserves every hexagonal dependency rule and all 34 `import-linter` contracts, keeps the single tool implementation DRY across the agent, MCP server, and API, and avoids touching `data/`, `pricing/`, `config.py`, `wiring.py`, `tools/models.py`, or the system prompt. Strategy D (glued pairs + coverage) is well justified over strategies A, B, and C, balancing KISS/YAGNI with precision so `#6`-style false matches do not return. Zero-cost constraints, offline tests, and the run-5 evaluation protocol (deterministic replay first, criteria written before running, stop if `DEFAULT_PROVIDER` flips) are all in place.

An independent read-only check against `data/listings` (`53,628` listings, `1,882` distinct make/model pairs) and run 4's `evals/results/*.jsonl` confirmed the core claims: `1,922` realistic requests with `12` gains and `0` losses, `0` cross-model collisions (no glued pair matches another model's first token within the same make), `24` `search_similar_listings` calls in run 4 with `0` changed, no makes containing digits, `Volkswagen ID.4 Pro S` as the only `letter.digit` model, and a ~26 ms overhead on a peak-year (`2018`, `21,471` listings in the ±2-year window) `Ford F-150` call (~53 ms → ~79 ms).

There are **no blocking issues**, **three recommended improvements**, **two optional notes**, and recommendations on the three open questions for the coordinator.

---

## Blocking

None. The plan complies with `docs/PROYECTO.md` (constraints, data schema, ports-and-adapters dependency rules, and Phase 11 scope) and introduces no design error, security risk, or broken path.

---

## Recommended

### R1. Open the out-of-scope issue for make-prefixed models (`"Mazda3"` requested as `model="3"`) unconditionally

- **Where:** `docs/flujo/fase-11/01-plan.md` (Risk 4, line 208; Question 1, line 213) and `CLAUDE.md` (Rules for everyone, line 40).
- **What is wrong:** Question 1 proposes opening an `enhancement` issue for `"Mazda3"` / `"Mazda6"` not matching `make="Mazda", model="3"` (or `"6"`) *only if* the single live Gemini check emits `model="3"`, and otherwise only mentioning it in `docs/explicaciones/fase-11.md`.
- **Why it matters:** `CLAUDE.md` requires recording every bug or improvement found outside the scope of the phase as a GitHub issue and linking it from the PR under "Known issues". This limitation is already a verified, deterministic miss in `search_similar_listings` regardless of what one non-deterministic Gemini turn sends (`gemini-3.5-flash-lite` ignores `temperature=0`, and the tool is also called by NVIDIA NIM, MCP clients, and the API — notably, `tests/test_tools_listings.py` line 121 itself models a Mazda 3 as `make="Mazda", model="3"`, and `MODEL_DESCRIPTION` in `src/autoprice_copilot/tools/models.py` line 50 gives only make-free examples like `Camry, Civic, F-150`). Deciding whether to track an out-of-scope finding based on a single live LLM sample leaves issue tracking up to chance.
- **Proposal:** Keep the fix itself out of Phase 11 (matching `docs/PROYECTO.md`), but adopt Question 1's alternative: open the `enhancement` issue unconditionally during implementation, paste the live-check result as evidence in the issue, and link it under "Known issues" in the PR (without `Fixes`). Only add it to the READMEs' "Known issues" if it reproduces in the live check or as a short note alongside `#7` and `#16`.

### R2. Add regression test cases for partial coverage, `ID.4` ↔ `ID4`, and accents combined with a separator variant

- **Where:** `docs/flujo/fase-11/01-plan.md` (Decision 1, line 123; Decision 3, lines 137–148; Question 3, line 215).
- **What is wrong:**
  1. **Partial coverage guard:** Every positive case in Tests 1–2 has all requested tokens covered, while the negative cases in Tests 3, 4, and 6 use single-token requests (`"CX5"`, `"RS4"`, `"S3"`, `"M5"`, `"A4"`) or 2-token requests where the glued pair itself is absent (`"CX 5"`, `"CX 3"`). No test covers a multi-token request where a glued pair *is* covered but another requested word is not in the listing.
  2. **`ID.4` ↔ `ID4` behavior:** Decision 1 (line 123) and Question 3 (line 215) explicitly justify gluing across a dot (`"ID4"` matching `"ID.4 Pro S"`), yet Decision 3 has no test covering it in either direction.
  3. **Accent + separator variant composition:** `docs/PROYECTO.md` (Phase 11, line 223) requires preserving the phase 4 accent fix. Keeping `test_accents_do_not_change_the_match` untouched checks accents alone, but no case tests an accented token together with a glued letter/digit pair.
- **Why it matters:** A partial-coverage case guards `_matches` against an accidental `any(...)` or early-return bug when one glued pair succeeds; an `ID.4` ↔ `ID4` test locks in the explicit decision of Question 3; and one combined accent + variant case confirms NFKD normalization and gluing compose cleanly.
- **Proposal:** Add these cases to `tests/test_tools_listings.py` without modifying any existing test:
  - Partial coverage: `"Mazda 3 Turbo"` does not match `"Mazda3 i Touring"`, and `"CX-5 Turbo"` does not match `"CX5 Touring"`.
  - Dot separator (if Question 3 is approved): `"ID4"` matches `"ID.4 Pro S"`, and `"ID.4"` matches `"ID4 Pro S"`.
  - Accent + variant: `"Coupé 335i"` matches `"Coupe 335 i"`.

### R3. Correct two dataset counts before carrying them into `04-implementacion.md` and `docs/explicaciones/fase-11.md`

- **Where:** `docs/flujo/fase-11/01-plan.md` (Investigation 2, line 58; Risk 4, line 208).
- **What is wrong:** Checking directly against `data/listings` (`53,628` listings, `1,882` distinct make/model pairs):
  1. Line 58 states `"C-Class C300" now also finds "C-Class C 300 ..." (3 models)`. Strategy D actually gains **5** distinct models for `"C-Class C300"` (`C-Class C 300`, `C-Class C 300 4MATIC`, `C-Class C 300 4MATIC Luxury`, `C-Class C 300 4MATIC Sport`, and `C-Class C 300 Luxury`), not 3.
  2. Line 208 states `(286 listings: "Mazda3", "Mazda6", "MazdaSpeed3")`. Those three sum to **275** listings (`122 + 140 + 13`); the remaining **11** of the 286 are `MazdaSpeed Miata MX-5 Base`, where the make prefix is followed by letters (`Speed`), not a digit.
- **Why it matters:** Discrepancies between the plan, the formal script outputs in `04-implementacion.md`, and the Spanish explanation undermine traceability and interview readiness (`docs/PROYECTO.md`, constraint 6).
- **Proposal:** Report the exact script outputs (**5** gained models for `"C-Class C300"`; **275** listings for `"Mazda3"` / `"Mazda6"` / `"MazdaSpeed3"`, or state all four including the 11 `"MazdaSpeed Miata MX-5 Base"` rows if citing 286) in `04-implementacion.md`, the new issue (R1), and `docs/explicaciones/fase-11.md`.

---

## Optional

### O1. State the pairwise (2-token) gluing boundary in `docs/explicaciones/fase-11.md`

- **Where:** `docs/flujo/fase-11/01-plan.md` (Decision 1, lines 106–115; Investigation 2, line 60).
- **What could be improved:** Strategy D glues adjacent pairs (2 tokens), not 3-token chains. In `data/listings` there are 23 distinct 3-part tokens (e.g., `xDrive35i`, `M40i`, `C4S`, `P100D`, `R1S`, `GT350R`). A 2-part split (`"X5 xDrive 35i"`, `"X3 M 40i"`) matches its joined form, while a 3-part split (`"X5 xDrive 35 i"` against `"X5 xDrive35i"`, or `"911 Carrera C 4 S"` against `"911 Carrera C4S"`) does not.
- **Why it helps:** Pairwise gluing is the right KISS tradeoff (3-part splits are rare and arbitrary-length gluing complicates `_matches` for minimal value). One sentence in `docs/explicaciones/fase-11.md` prepares the owner if an interviewer asks how the rule behaves when two spaces split a single token.

### O2. Avoid string concatenation in `_glues` and note possible LLM normalization in the CX5 live check

- **Where:** `docs/flujo/fase-11/01-plan.md` (Decision 1, line 114; Test plan, line 198).
- **What could be improved:**
  1. Writing `"." not in left and "." not in right` instead of `"." not in left + right` in `_glues` avoids allocating a temporary string on every non-gluing token pair across the listing scan while keeping the one-liner equally readable.
  2. In the first live check (`"¿Cuánto cuestan las Mazda CX5 2019 que se anuncian?"`), Gemini may normalize `"CX5"` to `"CX-5"` on its own before calling `search_similar_listings`.
- **Why it helps:** Noting explicitly in `04-implementacion.md` that the unit tests and dataset check verify `"CX5"` inside the tool while the live check observes what the LLM sends avoids any ambiguity if Gemini self-normalizes the argument.

---

## Recommendations on the coordinator's open questions

1. **Question 1 (Make-prefixed models like `"Mazda3"` requested as `model="3"`):** **Recommend the alternative — open the `enhancement` issue unconditionally and do not fix it in Phase 11** (see R1).
2. **Question 2 (Re-run evaluation as run 5 even though replay shows 0 changes):** **Recommend YES.** Issue `#20` asks for it, it is zero-cost on the free tiers, it keeps the phase 9–10 evaluation record consistent, and criterion (a) cleanly separates deterministic tool behavior from live LLM variability.
3. **Question 3 (Gluing across any separator, so `"ID4"` finds `"ID.4"`):** **Recommend YES, with a regression test (see R2).** `Volkswagen ID.4 Pro S` is the only `letter.digit` model in the dataset, matching `"ID4"` with `"ID.4"` is consistent with phase 9 (`"ID 4"` / `"ID-4"`), and inspecting raw separator characters would add complexity for no measured gain (KISS).
