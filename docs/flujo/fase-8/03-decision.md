# Phase 8 — Coordinator decision on the plan

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-8/01-plan.md`, `docs/flujo/fase-8/02-revision-antigravity.md`, issue #13, `docs/flujo/fase-7/04-implementacion.md` §6.1–6.2, `docs/flujo/fase-7/06-veredicto.md` instruction 3, `scripts/check_retrieval.py`, `api/app.py`, `tools/models.py`, `.gitattributes`, `.dockerignore`, `Dockerfile`, `tests/test_rag_documents.py`, `tests/test_rag_chroma_store.py`.

## 1. Verdict

**APPROVED WITH CHANGES.**

The plan investigates before it fixes anything. It separates the two possible sources of variation: the index, and the query the LLM writes. It also has an explicit stop-and-ask branch in case the hypothesis is wrong. It stays inside phase 8, does not touch `src/`, and respects every constraint: zero cost (only the local embedding model and the Gemini free tier), tests without internet, no new CI job and no secrets. The changes below make the check that phase 8 leaves behind clean to diff. They also close the gap between "the indexes are equal for fixed questions" and "the indexes are equal for the queries Gemini actually wrote".

### What I verified myself (read-only)

| Claim in the plan | Check | Result |
|---|---|---|
| 13 of 17 (provider, question) groups used a varying `search_docs` query | Throw-away script over `evals/results/gemini.jsonl` + `nvidia_nim.jsonl` | **13 of 17**: confirmed |
| The local index was built after the last content change of `data_docs/` | `git log -- data_docs/` vs. Chroma segment directories | Last content commit `92e2a76` at 21:48:19 on 2026-11-24. The live collection directory was created at 21:48:42. `e7ba040` (2026-11-26) changes only line endings in `data_docs/`: `git diff --ignore-cr-at-eol` between the two commits is empty. **Confirmed** |
| 167 tracked files are CRLF in the git index | `git ls-files --eol` | 167 `i/crlf`, 48 `i/lf`: confirmed |
| The phase 7 host sources equal the literal question's top-k | Phase 7 §6.1 vs. plan "Preliminary evidence" 1 | Same four ids in the same order. This suggests that in §6.1 Gemini searched with something close to the literal question, while in §6.2 it did not |
| Baseline on `main` | `uv run pytest` / `ruff check .` / `lint-imports` | 504 passed / all checks passed / 34 contracts kept, 0 broken |

## 2. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **R1.** Do not label `len(load_chunks(...))` as "fragments in index"; drop the count | **Accepted** (drop it) | The label would lie in exactly the case the line is meant to diagnose: a stale index. The top-k section already shows a stale index. Dropping it also keeps the script on the `Retriever` port. KISS |
| **R2.1** Header fields on separate lines (platform alone) | **Accepted** | The plan already says this (decision 3, second bullet), but its example does not do it. One line per kind of field makes the expected diffs obvious |
| **R2.2** Add `numpy` and `tokenizers`; catch `PackageNotFoundError` | **Accepted** | Both affect tokenization and vector math, and the plan checked them itself. `transformers` and `tokenizers` are transitive dependencies; for those, printing "not installed" costs two lines and keeps a diagnostic script from crashing |
| **R2.3** Show `top_k` in the header | **Accepted** | Two runs with different `RAG_TOP_K` give different top-k lists for a harmless reason, and the header must make that visible. `RAG_MIN_SCORE` is already printed |
| **R2.4** Document a line-ending-safe diff and UTF-8 capture on Windows | **Accepted** | Without it, comparing host and container output marks every line as different, which defeats the check |
| **R2** (proposal) One `search` per question, reused for the calibration table and the top-k section | **Accepted** | Same output, half the queries, one source of truth per question |
| **R3.1** Step 5: include `metadatas` and `collection.metadata`, align rows by `id`, use `docker create`/`cp`/`rm`, compare the fresh host index with both the image index and `data/chroma` | **Accepted** | Chroma does not promise row order, and `docker cp` works on containers, not on images. Comparing metadata checks the citations and the model guard too, not only the vectors |
| **R3.2** Step 6: no `session_id`, record `provider`, then run every captured query through both retrievers | **Accepted.** This is the most important comment | With 5 + 5 calls and a varying query, the two environments may never get the same query, so the plan's expected observation could fail by chance. Replaying the captured queries against both retrievers turns indirect evidence into direct evidence |
| **O1.** 4 decimals in the top-k section, 3 in the calibration table | **Accepted** | Near-ties (0.9129 vs. 0.9128) are exactly the subject of #13. The calibration table keeps 3 decimals, so `docs/DATOS.md` stays valid |
| **O2.** One phrase about the cross-environment check in the Chroma row of the "Tested live vs. with mocks" table | **Accepted, limited to one phrase per README** | The check is actually run live, so the honesty table should say so. Nothing else in that table changes |
| Q1: no new CI test | **Accepted** | See "Answers to the developer's questions" |
| Q2: no docs fingerprint | **Accepted** | Same |
| Q3: open both issues | **Accepted** | Same |
| Q4: drop the count line | **Accepted** | Same as R1 |

## 3. Answers to the developer's questions

1. **CI test (Chroma top-k equals an exact cosine ranking): no.** It would test Chroma's HNSW implementation, not our code. It would need carefully separated synthetic vectors to avoid being flaky, and it would not detect the actual cause (the LLM's query). The existing offline tests already cover the deterministic parts of building the index. The diffable `check_retrieval.py` output, together with the procedure in `docs/DATOS.md`, is the "check that would catch it again" that the spec asks for.
2. **Docs fingerprint in the index: leave it out.** The index was not stale, and I verified this myself (section 1). Adding it would change `rag/`, `wiring.py` and the startup behavior for a failure that did not happen. YAGNI.
3. **Issues: open both**, with the `enhancement` label, and link them under "Known issues" in the PR, without `Fixes`. Both are real findings outside this phase, and `CLAUDE.md` asks for exactly that.
4. **Fragment count: drop it** (R1).

## 4. Instructions for the developer

Branch `fase-8-rag-index-reproducibility` from `main`. Follow the plan, with these changes:

1. **`scripts/check_retrieval.py`, header.** Print each item on its own line, in this order:
   - `Platform: ...`
   - `Python: ...`
   - `Packages: chromadb X | numpy X | sentence-transformers X | tokenizers X | torch X | transformers X`. Read the versions with `importlib.metadata.version`. A missing package prints `not installed` (catch `PackageNotFoundError`, not `Exception`). Keep the package names in a named constant.
   - `Embedding model: <id>@<revision> | top_k: <N>`

   Do not print a fragment or chunk count (R1).
2. **`scripts/check_retrieval.py`, one search per question.** Call `retriever.search(question.text)` once per question and use the result for both the calibration table and the `## Top-k per question` section. In the top-k section, use one line per question, starting with the zero-padded question number, with `document_id:chunk_index score` and the score formatted as `.4f`. The calibration table and the best-threshold logic stay unchanged, with `.3f`. Small functions with names (`_print_environment`, `_print_top_k`), no magic strings.
3. **Investigation step 2 (fresh host index).** Build it into a scratch directory with `CHROMA_DIR`. Do not overwrite or delete `data/chroma` until all the comparisons are done.
4. **Investigation step 5 (stored data).** Get the image's index with `docker create` → `docker cp <container>:/app/data/chroma <scratch>` → `docker rm` (adjust the path to the `WORKDIR` in the `Dockerfile`). With a throw-away script, read `include=["embeddings", "documents", "metadatas"]` plus `collection.metadata` from each index, align the rows by `id`, and report for **fresh host vs. image** and **fresh host vs. `data/chroma`**:
   - same set of ids
   - same documents
   - same metadatas
   - same collection metadata (model id and revision)
   - the maximum absolute difference between the vectors

   Paste the script and its output in `04-implementacion.md`.
5. **Investigation step 6 (replay through the API).** 5 calls on the host and 5 to the container with the issue's question, **without `session_id`**, pausing between calls. For each call record `provider`, **every** `search_docs` call of the turn (a turn may call it more than once) with its `query`, and the `sources`. A call answered by something other than `gemini` is reported as such and repeated. Pass the keys to the container with `--env-file .env`; never print them.
6. **Investigation step 6b (new, the key piece of evidence).** Take the deduplicated set of all `query` strings captured in step 5 and run each one, as a fixed query, through the host retriever (fresh index) and the image's retriever (`docker run --rm -i <image> python -` with a throw-away script, or equivalent). Compare the top-k ids, order and scores. Also say whether any captured query reproduces the phase 7 §6.2 list (`repuve-consulta`, `tipos-de-combustible`, `inspeccion-exterior-interior`, `prueba-de-manejo`). It is not required to find one; report what happened either way.
7. **Gate between the two branches of decision 2, made explicit:**
   - Branch 1 (document; no code in `src/`; `Fixes #13`) applies only if **all** of these hold:
     - identical ids, documents, metadatas and collection metadata in step 4
     - identical top-k ids and order for the 20 fixed questions (instruction 9 diff) and for every captured query (step 6b)
   - The size of the vector difference is **reported, not a gate**.
   - Any difference in ids, order, texts or metadata → branch 2. Stop, write the evidence and the options under "Risks and open questions" in `04-implementacion.md`, and wait for a new coordinator decision. Do not change `rag/`, `wiring.py`, `config.py` or the `Dockerfile` on your own.
8. **Wording of the conclusion.** In `docs/DATOS.md`, the READMEs and the PR, describe the indexes as "bit-identical" only if the maximum vector difference is exactly 0. Otherwise, write "the same ids, texts and metadata; vectors differ by at most X; same ranking". Say honestly that the exact phase 7 query was not recorded (plan risk 2), and mention the phase 7 §6.1 observation from section 1.
9. **`docs/DATOS.md`, "Reproducibility of the index".** Include:
   - the cause and the evidence
   - the rule "compare retrieval with a fixed query, not through the agent"
   - the procedure: on the host, from Git Bash or PowerShell 7, `uv run python scripts/check_retrieval.py > host.txt`; in the container, `docker run --rm <image> python scripts/check_retrieval.py > image.txt`; then `diff --strip-trailing-cr host.txt image.txt` (or `git diff --no-index --ignore-cr-at-eol`). Add the note that Windows PowerShell 5 `>` writes UTF-16
   - "look at the ids and their order first; the last decimal of a score can differ"
10. **READMEs (`README.md` and `README.es.md`, kept in sync).**
    - Remove #13 from "Known issues" and add the two new issues.
    - The `check_retrieval.py` setup line says that it also compares two indexes.
    - Add one phrase to the Chroma row of the "Tested live vs. with mocks" table (O2).
    - Nothing else.
11. **Issues.** With `gh issue create --label enhancement`:
    - (a) the `search_docs` query varies between runs, with the evidence from steps 5–6b and the evals count, and the options from the plan's decision 2 "Discarded"
    - (b) 167 CRLF files in the git index, with the proposed `* text=auto eol=lf` + `git add --renormalize .`

    Neither one is implemented. Link both from the PR under "Known issues".
12. **Scope check before opening the PR.** `git diff --stat main...HEAD` touches only:
    - `scripts/check_retrieval.py`
    - `docs/DATOS.md`
    - `README.md`, `README.es.md`
    - `docs/explicaciones/fase-8.md`
    - `docs/flujo/fase-8/*`

    Paste the output in `04-implementacion.md`. Say explicitly that no file in `src/`, `tests/`, `Dockerfile`, `.gitattributes`, `data_docs/`, `evals/` or `docs/EVALS.md` changed.
13. **Checks.** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` pass. Paste their summaries.
14. **Report and explanation.**
    - In `04-implementacion.md`: every command and output from steps 1–7 of decision 1 (including 6b), with paths written as `<path-to-repo>` / `<scratch>`.
    - `docs/explicaciones/fase-8.md` in plain Spanish, with the section "Arquitectura y principios en esta fase". It must explain why comparing through the agent mixes two sources of variation.
15. **PR.** One PR to `main`. Its body states the conclusion in one paragraph. Use `Fixes #13` only under branch 1.

## 5. Out of scope

- Any change to `src/`: the retriever, chunking, embeddings, `search_docs`, `QUERY_DESCRIPTION`, the system prompt, `RAG_MIN_SCORE` or `RAG_TOP_K`. Also no change to the `Dockerfile`, `.gitattributes` or `data_docs/`. This holds unless a new decision follows branch 2.
- Making the `search_docs` query deterministic, or searching with the user's literal question (issue (a), future decision).
- Renormalizing line endings in the repository (issue (b)).
- A CI test of Chroma against an exact ranking, a golden top-k file or `--compare` mode, a docs fingerprint in the index, or a Docker build in CI.
- Re-running `scripts/run_evals.py` or editing `docs/EVALS.md`.
- Issues #6 (phase 9) and #7 (phase 10).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
