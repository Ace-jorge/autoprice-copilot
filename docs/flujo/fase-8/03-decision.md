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

---

# Addendum 1 — New root cause of #13 (decision on options A–F)

> Coordinator. Date: 2026-11-27. Written after reading `04-implementacion.md` (stopped at the gate, commit `b7f8365`). This addendum **replaces** decision 2 of the plan and instructions 7, 8, 12 and 15 above where they conflict. Everything else above still applies.

## A1. Verdict

**APPROVED WITH CHANGES: options A + B + C, with the adjustments below. D, E and F are rejected.**

Stopping was correct. The three formal conditions of branch 1 held, but the conclusion of branch 1 would have been false. The report shows the real cause, with a reproduction that isolates one variable at a time:

- the same query, the same index and the same image give different sources with and without `--env-file .env` (§3.5 vs. §3.6);
- `-e 'EMBEDDING_QUERY_PREFIX="query: "'` reproduces the phase 7 §6.2 sources exactly (§4).

The impact is real and touches a non-negotiable rule. In the container deployment documented in the README, an uncovered question passes `RAG_MIN_SCORE` (0.853 ≥ 0.85), so the agent cites a document instead of saying "no sé". This is no longer "document why they differ". It is a bug with a small, local fix, and phase 8 fixes it.

### What I verified myself

| Claim | Check | Result |
|---|---|---|
| The only quoted values in `.env.example` are the two prefixes | `grep '"' .env.example` | Lines 55–56 only. No inline comments in any value line |
| `Settings` reads no `.env` file itself | `config.py` lines 1–5 and `model_config` | No `env_file`. **Correction to §0 and §4 of the report:** on the host, the quotes are removed by `uv run --env-file`'s parser, not by pydantic-settings. pydantic-settings never sees the file. The conclusion stands; `docs/DATOS.md` and the explanation must say this correctly |
| The evaluation ran on the host | README line 252: `uv run --env-file .env python scripts/run_evals.py ...` | Correct prefix (quotes removed by uv). `docs/EVALS.md` is not affected |
| A validator in `config.py` follows the existing pattern | `config.py` already has `@model_validator(mode="after")` with an explanatory message | Yes. `config.py` imports nothing from the project, so the dependency rules are untouched |

### Why the defaults are the only safe format

No unquoted spelling of `query: ` works for both parsers. Docker's `--env-file` keeps the value literally, including quotes and the trailing space. uv's dotenv parser trims the unquoted trailing space and removes the quotes. A value ending in a space cannot be written the same way for both. So the robust fix is **not to set these variables at all** and let the code defaults apply. That is option B, and A and C protect it.

## A2. Decision on each option

| Option | Decision | Reason |
|---|---|---|
| **A.** `config.py` rejects a quoted prefix at startup | **Accepted, adjusted** | Fail fast, like the model-revision guard. Without it, the user's **current** `.env` (which keeps the quoted lines) silently degrades "I don't know" in Docker, with no error anywhere. Adjustment: reject when the value **starts with `"` or `'`**. That is simpler than "starts and ends with a matching quote", and no e5 prefix begins with a quote. It applies only to the two prefix fields: they are the only settings whose bad value fails *silently* (a quoted key or model id fails loudly at the provider). A generic validator over every field would be YAGNI |
| **B.** `.env.example` stops setting the prefixes | **Accepted** | Fixes the source of the problem for every new `.env`. The defaults in `config.py` are already correct and tested (`test_default_e5_prefixes_keep_their_trailing_space`) |
| **C.** Test that `.env.example` reads the same under Docker's and dotenv's rules | **Accepted, simplified** | Simulating two parsers (and importing `python-dotenv`, a transitive dependency, in a test) is more than needed. The condition under which both parsers agree is simple: every value line is `NAME=value`, and the value has no quote characters, no leading or trailing whitespace and no ` #`. Test that rule directly. It catches the same class of errors for any future variable, offline, in a few lines |
| **D.** Silently strip quotes | **Rejected** | Hides configuration errors, and two places would decide what a value means (the env-file parser and our code). Same reasoning as the report |
| **E.** Store the prefixes in the collection metadata and check them at startup | **Rejected** | It would catch this particular case (the index was built with the default `query: `, and the container ran with `"query: "`, so they would not match). But it checks **consistency, not correctness**: an index built and queried with the same wrong prefix passes. A rejects the wrong value itself, wherever it appears. E also changes `rag/`, `wiring.py` and the index format, and forces a rebuild. A gives better coverage at a fraction of the cost. *(Corrected after the first version of this addendum, which wrongly said E would not catch this bug.)* |
| **F.** Documentation only | **Rejected as the fix**, kept as a complement | Too weak alone: the user's `.env` would still break the container silently. One sentence in the README's Docker section is still added (instruction A4.7) |

## A3. Answers to the questions in §6 of the report

1. **Options:** A + B + C, as adjusted in A2. Permission is granted for exactly the files listed in A5.
2. **The user's `.env`:** yes, it is acceptable and it is the intended behavior. With A, `docker run --env-file .env` fails at startup with a clear message until the user deletes the two lines. The developer never opens or edits `.env`. The developer asks the user, in the terminal, to delete `EMBEDDING_QUERY_PREFIX` and `EMBEDDING_DOCUMENT_PREFIX` from their `.env`, and the PR says the same under "How to upgrade".
3. **Issue (a), query variability:** open it, framed as an independent `enhancement`: "the `search_docs` query written by the LLM varies between runs, so cited fragments vary". Use the host evidence of §3.5 (5 different queries for one question) and the evals count (13 of 17). Do not present it as the cause of #13.
4. **`docs/DATOS.md` procedure:** yes. Document two comparison modes: **index** (container without `--env-file`) and **deployment** (container with `--env-file .env`, which is the README's command). Say which question each mode answers.
5. **Re-running the evaluation:** not needed. The evaluation ran on the host with the correct prefix (verified above).

## A4. Instructions for the developer (replace 7, 8, 12 and 15 above; the rest still applies)

1. **A: validator in `src/autoprice_copilot/config.py`.** Add one `field_validator` for `embedding_query_prefix` and `embedding_document_prefix` that raises `ValueError` when the value starts with `"` or `'`. The message names the variable, shows the received value with `repr`, says that `docker run --env-file` passes quotes literally, and says to remove the quotes **or delete the line** (the default includes the required trailing space). Use a named constant for the quote characters. Update the comment above the two fields to explain *why* they should not be set from `.env`.
2. **A: tests in `tests/test_config.py`** (arrange-act-assert, names that describe the behavior):
   - a quoted query prefix (`'"query: "'`) is rejected, and the message mentions `--env-file`;
   - a quoted document prefix (single quotes, `"'passage: '"`) is rejected;
   - an unquoted custom prefix (`"consulta: "`) is accepted and keeps its trailing space.
3. **B: `.env.example`.** Remove the two prefix lines and the "Quoted on purpose" comment. In their place, add a short comment: the e5 prefixes use the code defaults; do not set them in `.env`, because the trailing space cannot be written in a way that both `uv run --env-file` and `docker run --env-file` read the same.
4. **C: test of `.env.example` in `tests/test_config.py`.** Read `.env.example` from the repository root. For each line that is not empty and not a comment, assert that it matches `NAME=value` and that the value contains no `"` or `'`, does not start or end with whitespace, and does not contain ` #`. On failure, name the variable. **Write this test before B** and confirm that it fails on the current `.env.example` (paste the failure in the report). This is the "test that would catch it again" that the spec asks for.
5. **`scripts/check_retrieval.py`.** Extend the `Embedding model:` header line with the two prefixes, printed with `repr`, for example: `Embedding model: <id>@<revision> | query prefix: 'query: ' | document prefix: 'passage: ' | top_k: 4`. They are not secrets. With this line, any future change in the effective prefix shows up in the diff at a glance. With A in place, a quoted prefix makes the script fail at startup instead, which is also a clear signal.
6. **`docs/DATOS.md`, "Reproducibility of the index".** Include:
   - the true cause (quoted prefix kept literally by `docker run --env-file`; removed on the host by `uv run --env-file`, not by pydantic-settings);
   - the evidence: §3.3, §3.4 (max vector difference 5.96e-08, so "same ids, texts and metadata; same ranking", never "bit-identical" between host and image), §3.5, §3.6 and §4, including the impact on "I don't know";
   - the fix (A + B + C);
   - the two comparison modes (index and deployment);
   - the diff procedure of instruction 9 above;
   - one sentence noting that the variability of the LLM's query is a separate effect, tracked in issue (a).
7. **READMEs (`README.md` and `README.es.md`, kept in sync).**
   - In "Known issues and limitations": remove #13; add #15 (CRLF) and issue (a).
   - In the Docker section, add one sentence: `docker run --env-file` passes values literally, so `.env` values must not be quoted, and the e5 prefixes must not be set at all.
   - In the configuration section (line ~130, next to the existing `DEFAULT_PROVIDER` note), add one sentence: a `.env` copied before phase 8 must delete the two `EMBEDDING_*_PREFIX` lines.
   - Add the O2 phrase in the Chroma row.
   - Nothing else.
8. **Verification after the fix.** Paste the outputs in `04-implementacion.md`, in a new section "After addendum 1"; sections 0–8 stay as the historical record.
   - (a) Rebuild the image from the branch.
   - (b) `docker run --rm -e 'EMBEDDING_QUERY_PREFIX="query: "' <image> python scripts/check_retrieval.py` now fails at startup with the new message (paste it).
   - (c) Index-mode and deployment-mode diffs of `check_retrieval.py` against the host. Until the user has edited their `.env`, run deployment mode with a scratch env file **without keys** (for example, only `RAG_TOP_K=4`); the script needs no keys.
   - (d) After the user confirms that their `.env` no longer has the prefix lines: repeat the 5 + 5 replay of instruction 5 (Gemini, no `session_id`), and show that every query that occurs in both environments gets the same sources. If no query occurs in both, run the union of captured queries through the **API container's** settings (`--env-file .env`) and the host, as in step 6b.
   - (e) The calibration table inside the container (deployment mode) is equal to the one in `docs/DATOS.md`: question 14 is back below 0.85.
9. **Issue (a)** with `gh issue create --label enhancement`, framed as in A3.3. Link it from the PR under "Known issues", together with #15. Neither uses `Fixes`.
10. **`docs/explicaciones/fase-8.md`** (plain Spanish). It tells the real story: the first hypothesis, why the investigation design (one variable at a time) refuted it, the quote bug, why it was silent, and why "fail fast" (A) is better than "fix it silently" (D). It includes "Arquitectura y principios en esta fase": configuration over code, fail fast, KISS in C.
11. **Scope check before the PR.** `git diff --stat main...HEAD` touches only the files in A5. Paste it, and state explicitly that `src/autoprice_copilot/rag/`, `wiring.py`, `tools/`, `agent/`, the `Dockerfile`, `.gitattributes`, `data_docs/`, `evals/` and `docs/EVALS.md` did not change.
12. **Checks:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` pass (the contract count stays at 34). Paste their summaries.
13. **PR** to `main` from the same branch. The body includes the true cause in one paragraph, a "How to upgrade" note (delete the two lines from `.env`), "Known issues" (#15 and issue (a)) and `Fixes #13`.

## A5. Files authorized in this phase (complete list)

`src/autoprice_copilot/config.py` (the validator and the comment only) · `tests/test_config.py` · `.env.example` · `scripts/check_retrieval.py` · `docs/DATOS.md` · `README.md` · `README.es.md` · `docs/explicaciones/fase-8.md` · `docs/flujo/fase-8/*`.

## A6. Does Antigravity have to review the new scope?

**No separate plan review. Yes in the normal code review (`05-revision-codigo-antigravity.md`), with an explicit mandate to review this addendum.**

Reasons:

- The new scope is small and fully specified here: one validator following an existing pattern, four tests, two lines removed from a template, one header line, and documentation.
- It adds no module, port, dependency or contract, and it does not touch `rag/`, `wiring.py` or the agent.
- The evidence that justifies it is already written down and can be reproduced (§3–§4 of the report).
- A second plan round would cost a full review cycle without reducing any risk that the code review cannot catch. Any disagreement goes through the normal 05 → 06 loop.

What Antigravity must check in step 05, in addition to the usual review:

- (1) the investigation evidence in `04-implementacion.md` §3–§4 (does the reproduction really isolate the prefix?);
- (2) that A rejects only what it should and that its message is actionable;
- (3) that C would have failed on the old `.env.example`;
- (4) that the READMEs' upgrade note is correct for users who already have a `.env`;
- (5) that no file outside A5 changed.

## A7. Out of scope (updated)

- Options D (silently strip quotes), E (prefixes in the collection metadata) and a generic quote validator over every setting.
- A `docker compose` file, or any change to the `Dockerfile` or to how the image is built.
- Any change to `rag/`, `wiring.py`, `tools/`, `agent/`, `search_docs`, `QUERY_DESCRIPTION`, the system prompt, `RAG_MIN_SCORE` or `RAG_TOP_K`.
- Making the `search_docs` query deterministic (issue (a)).
- Renormalizing line endings (#15).
- Re-running `scripts/run_evals.py` or editing `docs/EVALS.md`.
- Editing the user's `.env` (only the user does it), `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
- Issues #6 (phase 9) and #7 (phase 10).
