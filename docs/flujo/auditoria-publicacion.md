# Pre-publication audit of the git history

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-28. Read-only: no commit, rewrite, push or deletion was made.
> Scope: every commit reachable from every local and remote branch (`git rev-list --all`: **226 commits**, 2 local and 17 remote branches), all commit messages, every file version (`git log --all -p`, ~20 MB of patches), and every issue and pull request on GitHub (9 issues, 19 PRs: bodies, comments and reviews).
> This file is meant to be public too. For that reason, the personal email address is written here as `<personal Gmail address>` and the Windows user name as `<windows-user>`. The owner has the exact values in the terminal report.

## 1. Summary

| Area | Result | Severity |
|---|---|---|
| API keys and secrets in the history | **None found.** `.env` was never committed. `.env.example` only ever had empty values | — |
| Author email | `<personal Gmail address>` is the author and committer of **198 of 226 commits**. It becomes public with the repository | **Medium-low:** owner's decision (section 4) |
| Local paths / user name | `C:\Users\<windows-user>\proyectos\autoprice-copilot` appears in 7 `docs/flujo/` files across the history, and still in 3 files on `main` (phase 0) | **Low** |
| Phone numbers, real names, other personal emails | None | — |
| Large or binary files | None that should not be public. `data/` was never committed | — |
| Issues and PRs | Clean (no keys, paths or emails) | — |
| Other | No `LICENSE` file; 2 unmerged spec branches; a temporary file left outside the repo by this audit | Informational |

**Conclusion:** there is nothing to revoke. The repository can be made public. The only decision before publishing is the author email (section 4).

## 2. Secrets

**Method.** `gitleaks` is not installed, so I scanned with regular expressions in text mode (`grep -a`, because the history contains binary patches) over the patches of every commit of every branch.

| Pattern | Provider | Distinct matches |
|---|---|---|
| `AIza[0-9A-Za-z_-]{30,}` | Google / Gemini | 0 |
| `nvapi-[A-Za-z0-9_-]{20,}` | NVIDIA | 0 |
| `hf_[A-Za-z0-9]{25,}` | Hugging Face | 0 |
| `sk-ant-…`, `sk-(proj-)?…` (20+ characters) | Anthropic, OpenAI | 0 |
| `(AKIA\|ASIA)[0-9A-Z]{16}` | AWS | 0 |
| `gh[pousr]_…`, `github_pat_…` | GitHub | 0 |
| `xox[abp]-…` | Slack | 0 |
| `-----BEGIN … PRIVATE KEY` | Private keys | 0 |
| `eyJ….…` | JWT | 0 |
| Bearer headers with a literal value | Generic | 0 |
| `api_key` / `token` / `password` / `secret` = a quoted literal of 8+ characters | Generic | Only test values, see below |

**Generic matches (all fake test values, not keys):**

- `tests/test_evals_records.py`: `NVIDIA_SECRET = "nvapi-test-secret-value"`, `GOOGLE_SECRET = "AIza-test-secret-value"` and `openai_api_key="sk-test-secret"`. The test checks that keys never leak into the evaluation records. They are too short to be real keys (a Google key has 39 characters, an NVIDIA key about 70).
- `tests/test_providers.py` and `tests/conftest.py`: `api_key="fake…"` and `"…_API_KEY": "fake…"` in the provider tests.

**`.env`:** `git log --all -- .env` returns **no commit**. `.gitignore` ignores `.env` and `.env.*` (except `.env.example`) from the first commit. Every `*_API_KEY` variable that `.env.example` ever had was empty (`OPENAI_API_KEY=`, `ANTHROPIC_API_KEY=`, `AZURE_FOUNDRY_API_KEY=`, `GOOGLE_API_KEY=`, `NVIDIA_API_KEY=`).

**Evaluation records** (`evals/results/**/*.jsonl`, every run): the record fields are `answer`, `attempts`, `case_id`, `config`, `latency_seconds`, `question`, `recorded_at`, `repetition`, `setup_failed`, `source_ids`, `status` and `tool_calls`, and `config` holds no key. The key scan above covered every version of these files.

**CI** (`.github/workflows/ci.yml`): it uses no `secrets.*`. Its only variables are `UV_PYTHON` and `HF_HUB_OFFLINE`. The public Actions logs cannot contain a key.

## 3. Personal data

| Search | Where | Result |
|---|---|---|
| Local paths (`C:\Users\…`, `C:/Users/…`, `/c/Users/…`, `/home/…`, `/Users/…`, `AppData\…`) | Every file version + commit messages | Only `C:\Users\<windows-user>\proyectos\autoprice-copilot` (and its shortened form `C:\Users\<windows-user>\...`), in `docs/flujo/` files, see below. The other matches are the generic text `C:\Users\` inside the checks written by the agents |
| The Windows user name | Same | Only in the same `docs/flujo/` files, plus the author email (section 4) |
| Emails | Same + commit headers | `<personal Gmail address>` (commit headers only, never inside a file), `156741167+Ace-jorge@users.noreply.github.com`, `noreply@github.com`, `noreply@anthropic.com` (the `Co-Authored-By` trailers). The other matches are Python decorators (`@pytest.fixture`, ...) |
| Phone numbers | Same | None |
| Real names | Same | None. The only person-like name is the GitHub user `Ace-jorge`. The "Author:" lines in `docs/flujo/` name agents ("developer (Claude Code)", "coordinador"), not people |
| Host names, IPs | Same | Only `0.0.0.0` and `127.0.0.1` (server bindings) and the WSL kernel version `6.6.87.2` inside a platform string. No machine name |
| Temp paths | Same | Only `/tmp/hf_datasets` in the `Dockerfile` (a generic container path) |

**Files with the local path:**

| File | In the history | Still on `main` |
|---|---|---|
| `docs/flujo/fase-0/04-implementacion.md` | Yes: full paths in the "how to run" steps and in pasted `pytest` output, later replaced by `<ruta-al-repo>` | Yes: line 177 quotes the path while discussing its removal. Lines 171 and 173 contain the user name inside `git grep` commands |
| `docs/flujo/fase-0/05-revision-codigo-antigravity.md` | Yes | Yes, line 36 |
| `docs/flujo/fase-0/06-veredicto.md` | Yes | Yes, lines 43 and 69 |
| `docs/flujo/fase-3/05-revision-codigo-antigravity.md`, `fase-4/05-…`, `fase-4/06-veredicto.md`, `fase-5/05-…` | Generic `C:\Users\` patterns only, inside the checks | Same |

**Severity: low.** It reveals the Windows user name and the folder layout of one computer, nothing that gives access to it. The user name is also close to the local part of the author email, which becomes public anyway (section 4). Editing the 3 files on `main` would hide it from casual reading, but the history would keep it, so that edit is cosmetic. Only a history rewrite removes it. That is not recommended (section 4), and it is not done here.

## 4. Author email

```text
git log --all --format="%an <%ae>" | sort | uniq -c
    198 Ace-jorge <personal Gmail address>
     28 Ace-jorge <156741167+Ace-jorge@users.noreply.github.com>
```

The committers are the same plus `GitHub <noreply@github.com>` (17 merges made on github.com). The 28 noreply commits were made through GitHub's web interface. Every commit made locally uses the personal Gmail address, because that is the value of the local git configuration.

**Once the repository is public, anyone can read this address** (`git log`, or the `.patch` view of any commit on GitHub). The only way to remove it from the 198 existing commits is to rewrite the history. I advise against it:

- `CLAUDE.md` forbids rewriting history and force-pushing.
- Every commit hash would change, and `docs/flujo/`, `docs/EVALS.md` and `evals/results/run-*/README.md` cite commit hashes (`0439786`, `757eab1`, ...).
- The links from the 19 PRs to their commits would break.

**Recommendation:** accept the address in the past commits. For new commits:

1. Set `git config user.email 156741167+Ace-jorge@users.noreply.github.com` in this repository (or with `--global`).
2. On GitHub, Settings → Emails, turn on "Keep my email addresses private" and "Block command line pushes that expose my email".

## 5. Large or binary files

The largest blobs ever committed:

| Size | File |
|---|---|
| 0.3–1.25 MB (10 versions) | `uv.lock` (expected) |
| 331 KB | `docs/assets/demo.gif` (the README demo) |
| ~160 KB each | `evals/results/**/nvidia_nim.jsonl` (evaluation records) |

- Packed repository: **1.75 MiB**. `git count-objects` also reports 9 local `tmp_obj_*` leftovers (4.5 KiB) in `.git/objects`. They are never pushed.
- **`data/` was never committed** (no path under `data/` in any commit): no parquet files, no trained model, no Chroma index.
- The only data files are `tests/fixtures/kagglex_cohort4_sample.csv` (30 rows) and `kagglex_cohort4_quality_sample.csv` (21 rows). They are car listings from `vumichien/kagglex-cohort4` (`apache-2.0`, documented in `docs/DATOS.md`) and contain no personal data.
- `demo.gif`: the frame I inspected shows only the Streamlit app, with no browser bar, tabs or desktop. I only saw the first frame, so the owner should watch the GIF once before publishing.

## 6. Issues and pull requests

All 9 issues and 19 PRs (every state), with bodies, comments and reviews, were scanned with the patterns of sections 2 and 3: **0 matches** (no key, no local path, no user name, no personal email).

## 7. Other findings (informational)

1. **There is no `LICENSE` file.** A public repository without a license is "all rights reserved": others can read it but not reuse it. For a portfolio this is a valid choice, but it should be a decision, not an accident. The dataset in the fixtures is `apache-2.0`, which allows redistribution with attribution; `docs/DATOS.md` already gives it.
2. **Two remote spec branches were never merged:** `origin/chore-spec-phase-11` (`958f86b`) and `origin/chore-spec-phases-10-13` (`0dc893d`). They only change `docs/PROYECTO.md` (earlier phase orderings), and they contain nothing sensitive (both were included in the scan). They will be public. The owner decides whether to keep them; `CLAUDE.md` only allows deleting a branch after its PR is merged.
3. **Stray file from this audit:** one of my commands wrote a copy of the history patches (20 MB, `histpatch.txt`) in the user's `AppData\Local` folder, outside the repository and outside the scratch directory. It contains only the git history, which is the material audited here, and no secrets. My role does not allow deleting files, so the owner should delete it.

## 8. What the owner must do

| # | Action | Required? |
|---|---|---|
| 1 | Nothing to revoke: no real key was ever committed | — |
| 2 | Decide on the author email (section 4). Recommended: accept it in the past commits and switch to the noreply address for new ones | **Before publishing** |
| 3 | Watch `docs/assets/demo.gif` once, to check that no frame shows anything personal | Before publishing |
| 4 | Delete the stray `histpatch.txt` (section 7.3) | Recommended |
| 5 | Decide on a `LICENSE` (section 7.1) | Optional |
| 6 | Decide whether to keep the two unmerged spec branches (section 7.2) | Optional |
| 7 | The local path in the 3 phase-0 files on `main`: leave it, or remove it from `main` through a PR (cosmetic, because the history keeps it) | Optional |
| 8 | Install `gitleaks` and add it to CI, as a second opinion and a guard for the future | Optional |
