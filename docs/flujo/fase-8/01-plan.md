# Phase 8 — Plan: reproducibility of the RAG index between the host and the Docker image (issue #13)

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md` (phase 8 row), issue #13, `docs/flujo/fase-7/04-implementacion.md` §6.1–6.2, `docs/flujo/fase-7/06-veredicto.md` instruction 3, `docs/flujo/fase-3/*`, `docs/DATOS.md` ("RAG documents"), the code of `rag/`, `tools/docs.py`, `tools/models.py`, `wiring.py`, `config.py`, `scripts/build_index.py`, `scripts/check_retrieval.py`, `Dockerfile`, `.gitattributes`, `.dockerignore`, `tests/test_rag_documents.py`, `evals/results/*.jsonl`, and the open GitHub issues (`gh issue list --state open`: #13, #7, #6).
> Local paths written as `<path-to-repo>`.

## Objective

Close issue #13: find out **why** the same REPUVE question returned different fragments from the index built inside the Docker image and from the local index, document the cause, and leave a check that tells a real index divergence apart from other causes next time.

| Deliverable | Technology from the job opening | What it is |
|---|---|---|
| Root-cause investigation, with evidence | RAG, Vector DB, Docker | Retriever-level comparison of both indexes (no LLM in between), library versions, stored vectors, and a replay of the question through the agent |
| `scripts/check_retrieval.py` prints the full top-k | RAG | A diffable output to compare any two indexes (host vs. image, old vs. rebuilt) |
| `docs/DATOS.md` "Reproducibility" subsection | RAG, LLM evaluation | The cause, the evidence and the procedure to compare indexes |
| READMEs updated, `docs/explicaciones/fase-8.md` | — | #13 leaves "Known issues"; plain-Spanish explanation |

This is a maintenance phase: no new feature, no change to `src/` is expected (see decision 2 for what happens if the investigation says otherwise).

## Inherited items and open issues

| Issue | What this plan does |
|---|---|
| **#13** Chroma index in the Docker image returns different fragments than the local index (`bug`) | **The topic of this phase.** Investigated (decision 1), cause documented in `docs/DATOS.md`, check added in `scripts/check_retrieval.py`, READMEs updated. The PR uses `Fixes #13`. |
| **#6** `search_similar_listings` matches CX-5 with CX-30 2.5 (`bug`) | Not included: phase 9. Stays in the READMEs' known issues. |
| **#7** MCP server startup close to the 30 s timeout (`enhancement`) | Not included: phase 10. Stays in the READMEs' known issues. |

## Preliminary evidence (gathered while writing this plan, read-only)

I ran a few read-only checks to make the plan concrete. They are repeated formally, with the outputs pasted, in `04-implementacion.md`.

1. **Both indexes give the same results for the same query.** The existing local index (`data/chroma`, built on Windows on 2026-11-24 21:48, right after the last content change of `data_docs/`) and the index inside the phase 7 image (`autoprice-copilot:latest`, built 2026-11-26 23:43 on Linux) return **the same four fragments with the same scores to 4 decimals** for the issue's question and three rewordings of it:

   ```text
   ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?   (host = image)
     repuve-consulta:0 0.9129 | repuve-consulta:2 0.9128 | inspeccion-exterior-interior:0 0.8882 | inspeccion-exterior-interior:2 0.8854
   REPUVE                                                          (host = image)
     repuve-consulta:0 0.8812 | repuve-consulta:4 0.8464 | repuve-consulta:1 0.8175 | prueba-de-manejo:4 0.8081
   qué revisar en el REPUVE                                        (host = image)
     repuve-consulta:0 0.9064 | repuve-consulta:4 0.8932 | repuve-consulta:2 0.8788 | guia-sedan-compacto:3 0.8756
   ```

   The host result matches the issue's "local index" list exactly. So neither the platform (Windows vs. Linux CPU numerics) nor a stale local index explains the difference.

2. **The query that reaches the index is not the user's question.** `search_docs` takes a `query` that the LLM writes: `QUERY_DESCRIPTION = "The user's question rewritten as a short search query, in Spanish."` (`tools/models.py`). The issue compared the `sources` of two **agent** answers (phase 7 §6.1 and §6.2), not two retriever calls, and the `query` argument of those two `search_docs` calls was not recorded.

3. **That query changes between runs, even at temperature 0.** In the phase 4 evaluation records (`evals/results/gemini.jsonl`, `nvidia_nim.jsonl`, 3 repetitions per question), **13 of the 17** (provider, question) groups that called `search_docs` used a different `query` in at least one repetition. Example, Gemini, `mixta-rio-precio-y-papeles`: `"documentos obligatorios compraventa auto usado Mexico factura REPUVE tenencias"`, `"papeles documentos compraventa auto usado Mexico factura REPUVE"`, `"papeles compraventa vehiculo factura tenencias REPUVE Mexico"`.

4. **Other candidate causes already ruled out by the code:**
   - Line endings: `data_docs/*.md` are CRLF in the git index since commit `e7ba040` and the Docker build copies the Windows working tree, but `Path.read_text` reads in universal-newline mode and `tests/test_rag_documents.py::test_windows_line_endings_are_read_the_same` already covers the chunker.
   - Document order: `load_chunks` sorts the files by name; chunk ids are `document_id:chunk_index` (stable).
   - Model: id and revision are pinned in `config.py` and checked against the collection metadata at startup (`_check_model`).
   - Library versions: both environments install from the same `uv.lock` (host: torch `2.15.0+cpu`, sentence-transformers `6.3.0`, transformers `5.24.1`, tokenizers `0.23.3`, chromadb `1.5.9`, numpy `2.5.5`; the image's versions are printed and compared in the implementation).

**Working hypothesis:** the two indexes are equivalent; the different fragments came from two different `query` strings written by Gemini for the same question. Decision 1 confirms or refutes it.

## Files

### Modified

| File | What it is for |
|---|---|
| `scripts/check_retrieval.py` | Besides the current calibration table, print an environment header (Python, platform, torch, sentence-transformers, transformers, chromadb, embedding model id and revision, number of fragments in the index) and a **"Top-k per question"** section: every fragment returned (`document_id:chunk_index score`), in a stable plain-text format meant for `diff` (decision 3) |
| `docs/DATOS.md` | New subsection "Reproducibility of the index" in "RAG documents": cause of #13, evidence, how to compare two indexes, and the rule "compare retrieval with a fixed query, not through the agent" |
| `README.md`, `README.es.md` | Remove #13 from "Known issues"; the `check_retrieval.py` line in the setup says it also compares indexes |

### Created

| File | What it is for |
|---|---|
| `docs/explicaciones/fase-8.md` | Plain-Spanish explanation (what happened, how it was investigated, why it is not a bug in the index, how to defend it in an interview), with "Arquitectura y principios en esta fase" |
| `docs/flujo/fase-8/04-implementacion.md` | Implementation report with all the investigation outputs (in `/fase-implementa`) |

### Not modified (on purpose)

`src/autoprice_copilot/` (all of it, including `rag/`, `tools/` and the system prompt), `config.py` defaults (`RAG_MIN_SCORE`, `RAG_TOP_K`), `Dockerfile`, `.gitattributes`, `data_docs/`, `tests/` (decision 4), `evals/`, `docs/EVALS.md`, `.github/workflows/`, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`.

## Technical decisions

### 1. Investigate at the retriever level first, then replay through the agent

Each step isolates one layer. Outputs, commands and the throw-away scripts are pasted in `04-implementacion.md`.

1. **Environments.** Print the library versions and platform on the host and in the image (the new header of `check_retrieval.py`). Expected: same versions from `uv.lock`, different platform.
2. **Fresh host index.** Rebuild the host index into a separate directory (`CHROMA_DIR=<scratch>/chroma-fresh uv run python scripts/build_index.py`), so the existing `data/chroma` stays available for the comparison. This rules out a stale local index formally.
3. **Image.** Rebuild the image from the phase branch (`docker build -t autoprice-copilot .`), which also checks that the `Dockerfile` still builds, and run the new script inside it: `docker run --rm autoprice-copilot python scripts/check_retrieval.py`.
4. **Compare the three top-k outputs** (old host index, fresh host index, image) with `diff`. Expected: identical ids and order; scores equal to the printed 3 decimals.
5. **Compare the stored vectors** directly: copy the image's `data/chroma` out (`docker cp`), read both collections with a throw-away script in the scratch directory (`collection.get(include=["embeddings", "documents"])`), and report: same ids, same texts, and the maximum absolute difference between the vectors. This shows *how* equal they are, beyond the top-k.
6. **Replay through the agent.** Ask the issue's question 5 times to the API on the host (`uvicorn --factory`) and 5 times to the API container, with Gemini (the default, as in phase 7), pausing between calls (15 RPM). Record from each `POST /chat` response the `search_docs` `query` argument (`tool_calls[].arguments`) and the `sources`. Expected: the `query` varies between calls, and calls with the same `query` get the same sources in both environments.
7. **Evaluation records.** Reproduce, with a short throw-away script, the count of `search_docs` queries that vary between repetitions in `evals/results/*.jsonl` (preliminary: 13 of 17), and paste it.

Discarded:
- **Comparing through the agent only** (what phase 7 did): it mixes two sources of variation, the LLM's query and the index, and cannot tell them apart.
- **Comparing raw vectors only:** proves the indexes are equal but does not explain the different sources that were observed.

### 2. The fix depends on the result; the expected one is documentation, not code

- **If the hypothesis is confirmed** (same vectors and top-k in every environment; the `query` varies): the indexes are already reproducible, so **no code in `src/` changes**. The cause is documented in `docs/DATOS.md` ("Reproducibility of the index"), the READMEs drop #13 from "Known issues", and the PR uses `Fixes #13`. This is the spec's "document why they differ" branch: the indexes do not differ, the queries do.
- **If the investigation finds a real difference between the indexes** (different texts, ids, versions, or vectors that change the top-k), I **stop** and write it under "Risks and open questions" in `04-implementacion.md`, with the evidence and the options (for example pinning a thread count, or changing the HNSW parameters), for a new coordinator decision. This plan does not authorize changes to `rag/`, `wiring.py`, `config.py` or the `Dockerfile` without that decision.

Discarded:
- **Making the agent pass the user's literal question to `search_docs`, or making the query deterministic** (a new system-prompt rule, a cached query, or searching with both the question and the rewrite): it changes the agent's behavior and the evaluated tool contract, and follow-up questions ("¿y eso dónde lo consulto?") need the LLM's rewrite with the conversation context. It is a design change with its own evaluation, not a fix of #13. I will record it as an `enhancement` issue (decision 5).
- **Recalibrating `RAG_MIN_SCORE`:** the threshold was calibrated on an index that turned out to be equal to the image's; nothing to recalibrate.

### 3. The check: `check_retrieval.py` prints the full top-k and its environment

The spec asks for "a test or check that would catch it again". What must be caught is "two indexes rank fragments differently for the same query". The script already builds the real retriever and runs 20 fixed questions; it only prints the **best** fragment, which is not enough to see differences in the lower-ranked ones (exactly where #13 was observed). It gains:

```text
Environment: Python 3.12.x | Linux-... | torch 2.15.0+cpu | sentence-transformers 6.3.0 | transformers 5.24.1 | chromadb 1.5.9
Embedding model: intfloat/multilingual-e5-small@614241f6 | fragments in index: 143

## Top-k per question
01 repuve-consulta:0 0.913 | repuve-consulta:2 0.913 | inspeccion-exterior-interior:0 0.888 | inspeccion-exterior-interior:2 0.885
02 ...
```

- One line per question, numbered, so `diff host.txt image.txt` points at the exact question that changed. The procedure goes in `docs/DATOS.md`.
- The header lines that differ by design (platform) are on their own lines, so the reader sees them in the diff and ignores them.
- The fragment count needs `ChromaRetriever` to expose it, which would change `rag/`. Instead the script prints `len(load_chunks(settings.docs_dir, settings.rag_chunk_max_chars))`, the number of fragments the documents produce **now**; if a stale index were the cause, the top-k section would show it. If the reviewer prefers, the count line is dropped (KISS).
- Versions come from `importlib.metadata.version(...)`, read in the script (scripts may import anything; nothing in `src/` changes).
- The existing calibration table, best-threshold logic and the 20 questions stay as they are, so `docs/DATOS.md`'s calibration section stays valid.

Discarded:
- **A committed "golden" top-k file and a `--compare` mode that fails on differences:** more code, and every legitimate document change would invalidate the file. A manual `diff` between the two environments being compared is enough for a check that is run rarely (YAGNI).
- **A CI test with the real embedding model:** breaks constraint 4 (tests run without internet; the model is ~470 MB).
- **A Docker build in CI to compare indexes:** rejected in phase 7 (decision 5) for time and network; nothing new changes that.
- **A content fingerprint of `data_docs/` stored in the collection metadata and checked at startup** (like the model revision): it would catch a stale index automatically, but the evidence says the index was not stale, and it changes `rag/` and `wiring.py` and the startup behavior. YAGNI; question 2.

### 4. No new automated test

- The parts of the index that can be tested offline are already tested: line endings (`test_windows_line_endings_are_read_the_same`), file order (`test_load_chunks_reads_files_in_name_order`), stable chunk ids (`test_chunk_ids_are_stable_and_text_to_embed_carries_title_and_section`), the repository documents (`test_repository_documents_are_valid_and_carry_the_own_work_note`) and the model-revision guard (`tests/test_rag_chroma_store.py`).
- The cause (the LLM's query varies) cannot be tested offline in a meaningful way: a fake model returns whatever query the test gives it.
- `scripts/` are not unit-tested in this project, and the new output is formatting only.
- If the coordinator still wants a CI test, the candidate is **"Chroma's top-k equals an exact cosine search"**: build an index of more than 100 fragments with deterministic fake embeddings (Chroma keeps the first 100 in a brute-force buffer, so more are needed to reach the approximate HNSW search) and compare with a NumPy brute-force ranking. It guards the only approximate component of the index against a future Chromadb upgrade. Question 1.

### 5. Issues found outside the phase

Recorded with `gh issue create` during the implementation and linked from the PR under "Known issues" (no `Fixes`):

1. **`enhancement`: the `search_docs` query written by the LLM varies between runs, so the cited fragments vary.** With the evidence of decision 1 (steps 6 and 7) and the options of decision 2 "Discarded", for a future decision.
2. **`enhancement`: 167 tracked files are stored with CRLF line endings since commit `e7ba040`.** Python reads them the same (universal newlines) and `.gitattributes` already forces LF for `Dockerfile` and `.dockerignore`, so nothing breaks today; but a mixed index makes diffs noisy and is easy to fix with `* text=auto eol=lf` + `git add --renormalize .`. It touches almost every file in the repo, so it is not done here. Question 3.

### 6. Branch, commits and PR

Branch `fase-8-rag-index-reproducibility` from `main`. Conventional Commits, small: `docs: phase 8 plan, review and decision` → `feat(scripts): print environment and full top-k in check_retrieval` → `docs(data): document the reproducibility of the rag index` → `docs(readme): remove #13 from known issues` → `docs: phase 8 implementation report and explanation`. One PR to `main` with `Fixes #13` (only if decision 2's first branch applies).

### Rules of "Architecture and design principles" that this plan touches

- **KISS / YAGNI:** the cause is documented and a diffable check is added, instead of a golden-file comparator, a docs fingerprint in the index or a new CI job (decision 3).
- **Separation of concerns, made visible:** the investigation works because the `Retriever` port can be called directly with a fixed query, without the agent. The difference was in the agent layer (the LLM's query), not in `rag/`.
- **Clean code in `scripts/`:** the new output goes in small functions (`_print_environment`, `_print_top_k`), named constants for the list of packages, no magic strings. No rule is broken.

## Test plan

- **No new automated tests** (decision 4), unless the coordinator answers question 1 with "yes": then `tests/test_rag_chroma_store.py::test_search_matches_an_exact_cosine_ranking_beyond_the_brute_force_buffer`, with deterministic fake embeddings, no model and no internet (constraint 4).
- **Existing tests unchanged:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` pass; the report says explicitly that no test was modified.
- **Manual / live checks** (decision 1, outputs pasted in `04-implementacion.md`, no keys, paths as `<path-to-repo>`):
  - `check_retrieval.py` on the old host index, on a fresh host index and inside the rebuilt image; `diff` of the three outputs.
  - Vector comparison between the host index and the image's index (throw-away script, pasted).
  - 5 + 5 replays of the REPUVE question through `POST /chat` (host and container, Gemini), with the `search_docs` `query` and `sources` of each.
  - Count of varying `search_docs` queries in `evals/results/*.jsonl`.
- **What is mocked:** nothing new. The live checks use the real embedding model and the real Gemini free tier (zero cost), as the spec allows outside CI.

## Risks and open questions

### Risks

1. **The hypothesis could be wrong.** If step 4 or 5 of decision 1 shows a real difference, decision 2 says I stop and ask; the phase then needs a second decision.
2. **The replay may not reproduce the exact phase 7 sources.** The `query` Gemini wrote in phase 7 was not recorded, so the original two lists cannot be reproduced call by call. The evidence is indirect but strong: equal indexes for any fixed query, plus a varying query in the replay and in the evaluation records. The report says this honestly.
3. **Gemini free tier (15 RPM).** Ten calls with pauses; if a 429 appears, the fallback (NVIDIA NIM) answers and the call is reported as such and repeated.
4. **Image rebuild time.** Several minutes and ~4 GB; Docker Desktop is available locally (used in phase 7).
5. **Scores at 3 decimals can differ in the last digit** between machines because of float rounding near a .xxx5 boundary, without any change in the ranking. The `docs/DATOS.md` procedure says to look at the ids and their order first.

### Questions for the coordinator

1. **CI test:** is the existing offline coverage plus the new diffable check enough as "a test or check that would catch it again", or should I add the "Chroma top-k equals exact cosine ranking" test of decision 4? My proposal: no new test.
2. **Docs fingerprint in the index** (decision 3, last "Discarded"): leave it out? My proposal: leave it out; the index was not stale.
3. **Issues of decision 5:** open both (`search_docs` query variability and CRLF line endings), only the first, or none? My proposal: both, linked under "Known issues".
4. **Fragment count line** in the new header (decision 3): keep it (computed from `load_chunks`, not from the index), or drop it? My proposal: keep it.

## Out of scope

- Any change to `src/` (retriever, chunking, embeddings, `search_docs`, the system prompt, `QUERY_DESCRIPTION`), to `RAG_MIN_SCORE` / `RAG_TOP_K`, or to the `Dockerfile`, unless a new decision follows decision 2's second branch.
- Making the `search_docs` query deterministic or using the user's literal question (recorded as an issue, decision 5).
- Normalizing the repository's line endings (recorded as an issue, decision 5).
- A Docker build in CI, a golden-file comparator, a docs fingerprint in the index.
- Re-running `scripts/run_evals.py` or changing `docs/EVALS.md` (nothing evaluated changes).
- Issues #6 (phase 9) and #7 (phase 10).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
