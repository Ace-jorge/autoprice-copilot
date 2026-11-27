# Phase 8 — Implementation report (stopped at the gate: new coordinator decision needed)

> Author: developer (Claude Code). Branch: `fase-8-rag-index-reproducibility`. Date: 2026-11-27.
> Applies `01-plan.md` with the changes of `03-decision.md` (APPROVED WITH CHANGES) **up to instruction 7 (the gate)**. Local paths written as `<path-to-repo>`; the throw-away scratch directory as `<scratch>`.

## 0. Status in one paragraph

The investigation found the cause of #13, and **it is not the one the plan expected**. The two indexes are equivalent: same ids, texts and metadata, vectors within 5.96e-08, and the same ranking for the 20 fixed questions and for every captured query. The different fragments come from the **query prefix of the embedding model when the container is started with `docker run --env-file .env`**. `.env.example` writes `EMBEDDING_QUERY_PREFIX="query: "` with quotes, on purpose, so the trailing space survives. `uv run --env-file` and pydantic-settings remove those quotes. Docker's `--env-file` keeps them. Inside the API container the setting is the literal `"query: "`, quotes included. So every query is embedded with the wrong prefix, and the ranking and the scores change. With that prefix, one question that the documents do **not** cover goes over `RAG_MIN_SCORE` (0.853 ≥ 0.85), so the container would cite a document instead of saying "no sé". The LLM's query also varies between runs (the plan's hypothesis), but that is a separate, smaller effect. Fixing the real cause needs changes this phase is not authorized to make (`config.py` and/or `.env.example`, `tests/`, the READMEs' Docker section). Following decision 2 and instruction 7, **I stopped**: no PR, no `docs/DATOS.md` / README / explanation changes yet. Section 6 lists the options for a new decision.

## 1. What was done

| Step | Done | Result |
|---|---|---|
| Branch | `fase-8-rag-index-reproducibility` from `main` (`f47060e`); first commit `docs: phase 8 plan, review and decision` | — |
| Instructions 1–2: `scripts/check_retrieval.py` | Commit `feat(scripts): print environment and full top-k in check_retrieval` | Section 2 |
| Instruction 3: fresh host index (step 2) | Built into `<scratch>/chroma-fresh` with `CHROMA_DIR`; `data/chroma` untouched | Section 3.2 |
| Image rebuild (step 3) | `docker build -t autoprice-copilot:fase-8 .` from the branch: **2 min 53 s**, exit 0 (dependency layers cached) | — |
| Step 4: top-k diff, 20 fixed questions | Old host vs. fresh host vs. image | Section 3.3: identical |
| Instruction 4: stored data (step 5) | `docker create` / `docker cp` / `docker rm`; throw-away script | Section 3.4: same ids, texts, metadata; max vector difference 5.96e-08 |
| Instruction 5: replay through the API (step 6) | 5 calls to the host API, 5 to the API container, Gemini, no `session_id` | Section 3.5: **the same query gave different sources in the container** |
| Instruction 6: captured queries through both retrievers (step 6b) | 6 unique queries, host retriever (fresh index) vs. image retriever | Section 3.6: identical, which contradicts step 6 |
| Root cause | Settings printed inside the API container (non-secret fields only); reproduction with `-e` | Section 4 |
| Step 7: evaluation records | Throw-away script over `evals/results/*.jsonl` | Section 3.7: 13 of 17, confirmed |
| Issue (b) CRLF | Created: **#15** (`enhancement`) | Linked when the PR exists |
| Issue (a) query variability | **Not created yet**: its wording depends on the new decision (section 6, question 3) | — |
| Instructions 8–15 | **Not done** (gate) | Section 6 |

`.env` was never opened or printed. Inside the containers I printed only non-secret `Settings` fields, and for the "which values start with a quote" check I printed only field **names** (section 4).

## 2. `scripts/check_retrieval.py` (instructions 1 and 2)

- Header, one kind of field per line: `Platform`, `Python`, `Packages` (named constant `REPORTED_PACKAGES`: chromadb, numpy, sentence-transformers, tokenizers, torch, transformers; `metadata.PackageNotFoundError` → `not installed`), `Embedding model: <id>@<revision> | top_k: <N>`. No fragment count (R1).
- One `retriever.search` per question, shared by the calibration table (`.3f`, unchanged) and the new `## Top-k per question` section (`NN doc:chunk 0.0000 | ...`, `.4f`).
- Small functions: `_print_environment`, `_version`, `_print_calibration`, `_print_top_k`; constants `NOT_INSTALLED`, `TOP_K_HEADING`, `TOP_K_SEPARATOR`; alias `QuestionResult`.
- The calibration table printed on the host is the same as the one in `docs/DATOS.md` (2026-11-25), line by line.

Host output (header and top-k; the calibration table is omitted here because it equals `docs/DATOS.md`):

```text
Platform: Windows-11-10.0.26300-SP0
Python: 3.12.10
Packages: chromadb 1.5.9 | numpy 2.5.5 | sentence-transformers 6.3.0 | tokenizers 0.23.3 | torch 2.15.0+cpu | transformers 5.24.1
Embedding model: intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3 | top_k: 4
...
## Top-k per question
01 repuve-consulta:0 0.9129 | repuve-consulta:2 0.9128 | inspeccion-exterior-interior:0 0.8882 | inspeccion-exterior-interior:2 0.8854
02 documentos-seminuevo:5 0.9355 | documentos-seminuevo:0 0.9168 | documentos-seminuevo:2 0.9162 | documentos-seminuevo:4 0.9108
03 factura-y-refacturacion:2 0.9281 | factura-y-refacturacion:3 0.8742 | factura-y-refacturacion:0 0.8704 | factura-y-refacturacion:4 0.8656
04 senales-choque-inundacion:2 0.8878 | senales-choque-inundacion:0 0.8860 | senales-choque-inundacion:3 0.8733 | inspeccion-exterior-interior:3 0.8699
05 kilometraje-alterado:0 0.9065 | kilometraje-alterado:1 0.8970 | kilometraje-alterado:4 0.8925 | kilometraje-alterado:3 0.8922
06 tipos-de-transmision:0 0.8976 | tipos-de-transmision:3 0.8935 | tipos-de-transmision:5 0.8920 | tipos-de-transmision:4 0.8902
07 llantas:0 0.8715 | llantas:2 0.8595 | llantas:4 0.8579 | llantas:1 0.8574
08 escaner-obd2:0 0.9223 | escaner-obd2:4 0.8924 | escaner-obd2:1 0.8856 | escaner-obd2:2 0.8811
09 pagos-seguros-y-fraudes:2 0.8928 | pagos-seguros-y-fraudes:0 0.8922 | contrato-compraventa:0 0.8772 | pagos-seguros-y-fraudes:1 0.8769
10 contrato-compraventa:1 0.9145 | contrato-compraventa:0 0.8991 | contrato-compraventa:3 0.8885 | cambio-de-propietario:4 0.8587
11 tipos-de-traccion:0 0.8852 | tipos-de-traccion:3 0.8838 | tipos-de-traccion:4 0.8735 | tipos-de-traccion:5 0.8712
12 guia-pickup:0 0.9131 | guia-pickup:1 0.9098 | guia-pickup:5 0.8936 | guia-pickup:3 0.8927
13 tipos-de-transmision:0 0.7835 | tipos-de-combustible:2 0.7813 | tipos-de-combustible:3 0.7789 | verificacion-vehicular:4 0.7786
14 mantenimiento-preventivo:1 0.8212 | prueba-de-manejo:3 0.7997 | tipos-de-combustible:0 0.7991 | tipos-de-combustible:2 0.7986
15 mantenimiento-preventivo:1 0.8107 | tipos-de-combustible:2 0.8059 | tipos-de-combustible:1 0.8014 | tipos-de-combustible:0 0.7979
16 tipos-de-transmision:4 0.7991 | tipos-de-transmision:3 0.7965 | tipos-de-transmision:0 0.7960 | mantenimiento-preventivo:1 0.7954
17 pagos-seguros-y-fraudes:1 0.7465 | documentos-seminuevo:1 0.7440 | factura-y-refacturacion:0 0.7438 | pagos-seguros-y-fraudes:4 0.7372
18 documentos-seminuevo:1 0.7085 | pagos-seguros-y-fraudes:1 0.7052 | escaner-obd2:2 0.7035 | senales-choque-inundacion:1 0.7018
19 prueba-de-manejo:5 0.8244 | tipos-de-combustible:5 0.8171 | verificacion-vehicular:4 0.8165 | tipos-de-combustible:0 0.8155
20 escaner-obd2:2 0.7840 | kilometraje-alterado:3 0.7751 | escaner-obd2:0 0.7701 | tipos-de-transmision:4 0.7629
```

## 3. Investigation (decision 1, steps 1–7)

### 3.1 Environments (step 1)

| | Host | Image |
|---|---|---|
| Platform | `Windows-11-10.0.26300-SP0` | `Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.41` |
| Python | 3.12.10 | 3.12.16 |
| Packages | chromadb 1.5.9, numpy 2.5.5, sentence-transformers 6.3.0, tokenizers 0.23.3, torch 2.15.0+cpu, transformers 5.24.1 | **same** (same `uv.lock`) |
| Embedding model | `intfloat/multilingual-e5-small@614241f6...` | same |

The Python patch version differs (the image's `python:3.12-slim` base vs. the host's 3.12.10). It has no effect on the results below.

### 3.2 Fresh host index (step 2)

```text
PS> $env:CHROMA_DIR = "<scratch>/chroma-fresh"; uv run python scripts/build_index.py
INFO build_index: Read 27 documents from data_docs: 143 chunks
INFO build_index: Embedding model intfloat/multilingual-e5-small@614241f6 loaded in 6.2s
INFO autoprice_copilot.rag.chroma_store: Indexed 143 chunks in <scratch>/chroma-fresh
INFO build_index: Index written to <scratch>/chroma-fresh in 13.0s
```

### 3.3 Top-k of the 20 fixed questions (step 4, instruction 9 procedure)

```text
uv run python scripts/check_retrieval.py > <scratch>/host-old.txt                      # data/chroma
CHROMA_DIR=<scratch>/chroma-fresh uv run python scripts/check_retrieval.py > <scratch>/host-fresh.txt
docker run --rm autoprice-copilot:fase-8 python scripts/check_retrieval.py > <scratch>/image.txt

diff host-old.txt host-fresh.txt                       → no output (identical)
diff --strip-trailing-cr host-fresh.txt image.txt
1,2c1,2
< Platform: Windows-11-10.0.26300-SP0
< Python: 3.12.10
---
> Platform: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.41
> Python: 3.12.16
```

Only the platform lines differ. The packages, the model, the calibration table and **all 20 top-k lines (ids, order and 4-decimal scores)** are identical.

### 3.4 Stored data (step 5, instruction 4)

```text
CID=$(docker create autoprice-copilot:fase-8)
docker cp "$CID:/app/data/chroma" <scratch>/chroma-image
docker rm "$CID"
uv run python <scratch>/compare_indexes.py <scratch>/chroma-fresh <scratch>/chroma-image data/chroma
```

```text
== <scratch>/chroma-fresh
   vs <scratch>/chroma-image
rows: 143 vs 143
same set of ids: True
same documents: True
same metadatas: True
same collection metadata: True ({'embedding_model_id': 'intfloat/multilingual-e5-small', 'embedding_model_revision': '614241f622f53c4eeff9890bdc4f31cfecc418b3'})
max abs vector difference: 5.960e-08
rows with any vector difference: 143 of 143

== <scratch>/chroma-fresh
   vs data/chroma
rows: 143 vs 143
same set of ids: True
same documents: True
same metadatas: True
same collection metadata: True ({'embedding_model_id': 'intfloat/multilingual-e5-small', 'embedding_model_revision': '614241f622f53c4eeff9890bdc4f31cfecc418b3'})
max abs vector difference: 0.000e+00
rows with any vector difference: 0 of 143
```

- **Host, old vs. fresh: bit-identical** (difference exactly 0). The local index was not stale.
- **Host vs. image: not bit-identical.** They have the same ids, texts and metadata; the vectors differ by at most 5.96e-08, about one float32 rounding step (CPU kernels on Windows and on Linux); the ranking is the same (3.3).

Throw-away script `<scratch>/compare_indexes.py`:

```python
"""Throw-away (phase 8, step 5): compare the stored data of two Chroma indexes, row by id.

Usage: uv run python compare_indexes.py <reference chroma dir> <other chroma dir>...
"""

import sys

import chromadb
import numpy as np
from chromadb.config import Settings

COLLECTION = "car_docs"


def load(path: str) -> tuple[dict, dict]:
    client = chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))
    collection = client.get_collection(COLLECTION, embedding_function=None)
    data = collection.get(include=["embeddings", "documents", "metadatas"])
    rows = {
        row_id: (np.asarray(vector, dtype=np.float64), document, metadata)
        for row_id, vector, document, metadata in zip(
            data["ids"], data["embeddings"], data["documents"], data["metadatas"], strict=True
        )
    }
    return rows, dict(collection.metadata or {})


def compare(reference_path: str, other_path: str) -> None:
    reference, reference_meta = load(reference_path)
    other, other_meta = load(other_path)
    print(f"\n== {reference_path}\n   vs {other_path}")
    print(f"rows: {len(reference)} vs {len(other)}")
    print(f"same set of ids: {set(reference) == set(other)}")
    common = sorted(set(reference) & set(other))
    print(f"same documents: {all(reference[i][1] == other[i][1] for i in common)}")
    print(f"same metadatas: {all(reference[i][2] == other[i][2] for i in common)}")
    print(f"same collection metadata: {reference_meta == other_meta} ({other_meta})")
    differences = [float(np.max(np.abs(reference[i][0] - other[i][0]))) for i in common]
    print(f"max abs vector difference: {max(differences):.3e}")
    print(f"rows with any vector difference: {sum(d > 0 for d in differences)} of {len(common)}")


if __name__ == "__main__":
    for path in sys.argv[2:]:
        compare(sys.argv[1], path)
```

### 3.5 Replay through the API (step 6, instruction 5)

Host: `uv run --env-file .env uvicorn --factory autoprice_copilot.api.main:build_app --host 127.0.0.1 --port 8000`. Container: `docker run -d --name autoprice-fase8 -p 8001:8000 --env-file .env autoprice-copilot:fase-8`, which is the command in the README. The question was "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?", sent without `session_id`, with an 8 s pause between calls. All 10 calls were answered by `gemini` with `status=answered`, so none had to be repeated.

```text
host #1  queries=['REPUVE revisar antes de comprar']
         sources=['repuve-consulta', 'escaner-obd2', 'repuve-consulta', 'inspeccion-exterior-interior']
host #2  queries=['REPUVE que revisar antes de comprar auto usado']
         sources=['repuve-consulta', 'inspeccion-exterior-interior', 'repuve-consulta', 'prueba-de-manejo']
host #3  queries=['REPUVE revisar antes de comprar auto usado']
         sources=['repuve-consulta', 'inspeccion-exterior-interior', 'repuve-consulta', 'prueba-de-manejo']
host #4  queries=['repuve que revisar antes de comprar auto usado']
         sources=['repuve-consulta', 'repuve-consulta', 'inspeccion-exterior-interior', 'inspeccion-exterior-interior']
host #5  queries=['REPUVE qué revisar antes de comprar auto usado']
         sources=['repuve-consulta', 'repuve-consulta', 'inspeccion-exterior-interior', 'inspeccion-exterior-interior']
image #1 queries=['REPUVE que revisar antes de comprar auto usado']
         sources=['repuve-consulta', 'tipos-de-combustible', 'prueba-de-manejo', 'inspeccion-exterior-interior']
image #2 (same query and sources as image #1)
image #3 (same query and sources as image #1)
image #4 (same query and sources as image #1)
image #5 queries=['que revisar en el REPUVE antes de comprar un auto usado']
         sources=['repuve-consulta', 'repuve-consulta', 'prueba-de-manejo', 'inspeccion-exterior-interior']
```

Each turn called `search_docs` exactly once. **Host #2 and image #1–4 used the same query and got different sources.** The plan's expected observation ("calls with the same query get the same sources in both environments") fails. The container's API returned `tipos-de-combustible`, which is the fragment from phase 7 §6.2.

Throw-away script `<scratch>/replay.py` (reads `provider`, `status`, `tool_calls[].arguments.query` of every `search_docs` call, and `sources[].document_id` from each `POST /chat` response):

```python
QUESTION = "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?"
PAUSE_SECONDS = 8  # Gemini free tier: 15 requests per minute, and a turn makes 2 calls.

def ask(base_url: str) -> dict:
    request = urllib.request.Request(
        f"{base_url}/chat",
        data=json.dumps({"question": QUESTION}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)

# for each call: queries = [call["arguments"]["query"] for call in body["tool_calls"]
#                           if call["name"] == "search_docs"]
#                sources = [source["document_id"] for source in body["sources"]]
```

### 3.6 Captured queries through both retrievers (step 6b, instruction 6)

The 6 unique queries from 3.5 were run with `<scratch>/replay_queries.py` (it builds `build_retriever(Settings())` and prints the top-k with `.4f`) on the host (`CHROMA_DIR=<scratch>/chroma-fresh`) and in the image (`docker run --rm -v <scratch>:/work:ro autoprice-copilot:fase-8 python /work/replay_queries.py /work/queries.json`, **without `--env-file`**):

```text
01 REPUVE revisar antes de comprar
   repuve-consulta:2 0.8785 | escaner-obd2:3 0.8592 | repuve-consulta:0 0.8552 | inspeccion-exterior-interior:0 0.8542
02 REPUVE que revisar antes de comprar auto usado
   repuve-consulta:2 0.9092 | inspeccion-exterior-interior:0 0.8935 | repuve-consulta:0 0.8925 | prueba-de-manejo:0 0.8863
03 REPUVE revisar antes de comprar auto usado
   repuve-consulta:2 0.9066 | inspeccion-exterior-interior:0 0.8894 | repuve-consulta:0 0.8888 | prueba-de-manejo:0 0.8839
04 repuve que revisar antes de comprar auto usado
   repuve-consulta:0 0.9100 | repuve-consulta:2 0.9092 | inspeccion-exterior-interior:0 0.8992 | inspeccion-exterior-interior:3 0.8899
05 REPUVE qué revisar antes de comprar auto usado
   repuve-consulta:2 0.9198 | repuve-consulta:0 0.9017 | inspeccion-exterior-interior:0 0.9012 | inspeccion-exterior-interior:3 0.8947
06 que revisar en el REPUVE antes de comprar un auto usado
   repuve-consulta:2 0.9166 | repuve-consulta:0 0.9155 | inspeccion-exterior-interior:0 0.8931 | repuve-consulta:4 0.8893

diff --strip-trailing-cr 6b-host.txt 6b-image.txt   → no output (identical)
```

Host and image retrievers agree for every captured query. Query 02 returns **no** `tipos-de-combustible` in either of them, yet the API container returned it for that same query (3.5). The difference between the two runs in the image is `--env-file .env`.

No captured query, run with the default settings, reproduces the phase 7 §6.2 list.

### 3.7 Evaluation records (step 7)

```text
uv run python <scratch>/count_queries.py evals/results/gemini.jsonl evals/results/nvidia_nim.jsonl
(provider, question) groups that called search_docs: 17
groups whose query differs in at least one repetition: 13
  gemini: 9 of 10
  nvidia_nim: 4 of 7
```

## 4. Root cause: Docker's `--env-file` keeps the quotes of `EMBEDDING_QUERY_PREFIX`

**Settings inside each environment** (non-secret fields only):

```text
API container (docker run --env-file .env):
  'embedding_query_prefix': '"query: "', 'embedding_document_prefix': '"passage: "'
docker run without --env-file:
  'embedding_query_prefix': 'query: ',   'embedding_document_prefix': 'passage: '
host, uv run --env-file .env:
  'embedding_query_prefix': 'query: ',   'embedding_document_prefix': 'passage: '
host, without --env-file:
  'embedding_query_prefix': 'query: ',   'embedding_document_prefix': 'passage: '
```

All the other RAG settings (`chroma_dir`, `docs_dir`, `rag_top_k`, `rag_min_score`, `rag_chunk_max_chars`, model id and revision) are equal in the four environments. I then listed which `Settings` fields start with a quote inside the API container, printing **names only**: `['embedding_query_prefix', 'embedding_document_prefix']`. No other value, and no key, arrives quoted.

**Where the quotes come from:** `.env.example`, lines 54–56 (phase 3, commit `1257afc`):

```text
# Quoted on purpose: without quotes the trailing space e5 expects would be lost
EMBEDDING_QUERY_PREFIX="query: "
EMBEDDING_DOCUMENT_PREFIX="passage: "
```

`uv run --env-file` and pydantic-settings' `.env` reader treat the quotes as syntax and remove them. `docker run --env-file` does not: it passes the value literally, quotes included (observed above).

**Why only the query side is affected:** the image's index is built during `docker build`, without `.env`, so the fragments are embedded with the correct `passage: ` prefix. At run time, the API container embeds each **query** as `"query: "<text>`, an input the e5 model was not trained with.

**Reproduction without `.env`** (`-e` passes the quotes literally, exactly as `--env-file` does):

```text
image, default prefix
01 ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
   repuve-consulta:0 0.9129 | repuve-consulta:2 0.9128 | inspeccion-exterior-interior:0 0.8882 | inspeccion-exterior-interior:2 0.8854
02 REPUVE que revisar antes de comprar auto usado
   repuve-consulta:2 0.9092 | inspeccion-exterior-interior:0 0.8935 | repuve-consulta:0 0.8925 | prueba-de-manejo:0 0.8863

image, -e 'EMBEDDING_QUERY_PREFIX="query: "'
01 ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
   repuve-consulta:2 0.9058 | repuve-consulta:0 0.8873 | prueba-de-manejo:0 0.8825 | tipos-de-combustible:0 0.8814
02 REPUVE que revisar antes de comprar auto usado
   repuve-consulta:2 0.8873 | tipos-de-combustible:0 0.8751 | prueba-de-manejo:0 0.8717 | inspeccion-exterior-interior:0 0.8710

host, EMBEDDING_QUERY_PREFIX='"query: "'   → identical to the image with the same prefix
```

Query 02 with the quoted prefix gives exactly the sources of image #1–4 in 3.5. The phase 7 §6.2 list (`repuve-consulta`, `tipos-de-combustible`, `inspeccion-exterior-interior`, `prueba-de-manejo`) is the same set of documents. The exact phase 7 query was not recorded (plan risk 2), so the exact order cannot be matched. The phase 7 §6.1 host list equals the literal question's top-k with the correct prefix, so the host was fine in phase 7 as well.

**Impact on "I don't know"** (calibration with both prefixes quoted in the image; `<scratch>/image-quoted.txt`):

```text
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | sin respuesta | 0.853 | tipos-de-combustible:0 | sí |
| 15 | ¿De cuántos litros es el tanque de una Toyota Hilux? | sin respuesta | 0.848 | tipos-de-combustible:0 | no |
| 16 | ¿Qué motor trae el Ford Mustang 1967? | sin respuesta | 0.847 | tipos-de-combustible:0 | no |
Covered: min 0.871, max 0.906
Not covered: min 0.815, max 0.853
Groups separated. Suggested threshold (middle of the gap): 0.862
```

With the quoted prefix, the scores of covered questions go down: the maximum drops from 0.936 to 0.906. The scores of uncovered questions go up: the maximum rises from 0.824 to 0.853, and `tipos-de-combustible:0` becomes the best match for 6 of the 8 uncovered questions. **One uncovered question passes 0.85.** In the Docker deployment, as documented in the README, the agent would cite "Tipos de combustible" for "how many km per liter does a 2020 Versa get?" instead of saying "no sé". This breaks one of the spec's "Answer quality" rules **in the container only**. The phase 4 evaluation ran on the host, so its results are not affected.

## 5. Changes compared to the plan, and why

1. **The plan's working hypothesis was wrong as the main cause.** The plan said the different fragments came from different `query` strings written by the LLM. That variation is real (3.5 host calls, 3.7), but #13's difference comes from the quoted query prefix in the container (section 4).
2. **Extra diagnostic steps** that were not in the plan: printing non-secret `Settings` fields in each environment, listing (by name) the fields that start with a quote, and reproducing the effect with `-e`. They were needed to explain why 3.5 contradicted 3.6. No key was printed and `.env` was not opened.
3. **Stopped at the gate.** Formally, the three conditions of instruction 7 for branch 1 hold: identical ids, texts and metadata; identical top-k for the 20 questions; identical top-k for every captured query. But branch 1's conclusion ("the indexes are equal; the queries differ") would be false as the explanation of #13. And the real cause needs changes to files that 03-decision.md places out of scope or does not list (`config.py`, `.env.example`, `tests/`, the README's Docker instructions). Per decision 2, the second branch's rule ("I stop and write it under 'Risks and open questions' … for a new coordinator decision") and the developer rule "do not resolve it on your own", I stopped. Not done yet: instructions 8–10 (`docs/DATOS.md`, READMEs), 11(a) (query-variability issue), 14 (`docs/explicaciones/fase-8.md`) and 15 (PR).
4. **`<scratch>` instead of `/tmp`** for the throw-away files, as the plan said.

## 6. Risks and open questions (for the new coordinator decision)

### The fix options

| # | Option | Files | Catches it again? | Notes |
|---|---|---|---|---|
| A | **`config.py` rejects a prefix that starts and ends with a quote**, at startup, with a message that names Docker's `--env-file` and says to remove the quotes or the line (`field_validator` on `embedding_query_prefix` / `embedding_document_prefix`) | `config.py`, `tests/test_config.py` | Yes, offline: a unit test with `'"query: "'` | Fail fast, like the model-revision guard. Existing `.env` files with the quoted lines then fail **only in Docker**, with a clear message |
| B | **`.env.example` stops setting the prefixes**: comment out lines 55–56, since they equal the defaults, and explain why | `.env.example` | No (documentation) | New `.env` files avoid the problem. The user's existing `.env` keeps the lines and must be edited by hand (I never edit `.env`) |
| C | **Test that every value in `.env.example` reads the same with Docker's rules (literal) and with pydantic-settings' rules** | `tests/test_config.py` (or a new `tests/test_env_example.py`) | Yes, offline, for **any** future variable in `.env.example` | About 15 lines; it would have failed on the current `.env.example` |
| D | Silently strip one pair of surrounding quotes in a validator | `config.py`, tests | Partly | Hides configuration mistakes; two places would decide what a value means. Not recommended |
| E | Store the query and document prefixes in the collection metadata and check them at retriever startup, like the model revision | `rag/chroma_store.py`, `wiring.py`, tests, index rebuild | Only a mismatch between the prefixes used at build time and at run time | More code in `rag/`; A covers the cause more directly. Not recommended now |
| F | Documentation only: a warning in the READMEs' Docker section | READMEs | No | Too weak on its own |

**My proposal: A + B + C**, plus the documentation the plan already had:
- the `docs/DATOS.md` "Reproducibility of the index" section with the true cause and the comparison procedure;
- the READMEs: drop #13 from "Known issues", add one sentence in the Docker section saying that `.env` values must not be quoted for `--env-file`, and add the phrase about the cross-environment check (O2);
- `docs/explicaciones/fase-8.md`;
- `Fixes #13`.

The check from the current plan (`check_retrieval.py` top-k diff) is still useful, with one correction: to compare what the **deployment** sees, the container must be run with the same `--env-file .env` as the API. Otherwise the check compares the index, not the running configuration. That is exactly the trap that hid this bug in step 6b.

### Questions

1. **Which options** (A, B, C, others)? This needs permission to change `src/autoprice_copilot/config.py`, `.env.example` and `tests/`, which 03-decision.md's "Out of scope" currently forbids.
2. **The user's own `.env`** keeps the quoted lines. With A, `docker run --env-file .env` fails at startup with the message until the user removes the quotes or the two lines (they are equal to the defaults). Is it acceptable that the PR asks the user to do this by hand? I never edit `.env`.
3. **Issue (a), the variability of the `search_docs` query:** still worth opening as an `enhancement` (host calls in 3.5 used 5 different queries for the same question; evals: 13 of 17), but no longer as "the cause of #13". Should I open it with that framing?
4. **`docs/DATOS.md` procedure (instruction 9):** add that the container must be run with `--env-file .env` when the goal is to check the deployment, not only the index?
5. **Re-running the evaluation:** not needed in my view, because the phase 4 evaluation ran on the host, where the prefix was correct (section 4). Do you agree?

### Risks

- Docker's quote handling was **observed** here, with the Docker Desktop version installed on this machine (`Settings` printed inside the container). It is not taken from documentation.
- Other users' `.env` files may have quotes in other values (for example, keys). With option C, `.env.example` is kept free of quotes; option A covers only the two prefixes.

## 7. How to run it (Windows PowerShell)

```powershell
cd <path-to-repo>
git switch fase-8-rag-index-reproducibility
uv sync

# The new check_retrieval output (needs data/chroma: uv run python scripts/build_index.py)
uv run python scripts/check_retrieval.py | Out-File -Encoding utf8 host.txt

# Same check inside the image (default settings, no .env)
docker build -t autoprice-copilot .
docker run --rm autoprice-copilot python scripts/check_retrieval.py | Out-File -Encoding utf8 image.txt
git diff --no-index --ignore-cr-at-eol host.txt image.txt     # only Platform/Python differ

# Reproduce #13: the quoted prefix, passed literally as docker --env-file does
docker run --rm -e 'EMBEDDING_QUERY_PREFIX="query: "' autoprice-copilot python scripts/check_retrieval.py
```

In Windows PowerShell 5, `>` writes UTF-16. That is why `Out-File -Encoding utf8` is used above.

## 8. Test results (current branch state)

```text
uv run pytest                 → 504 passed in 51.82s
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → 97 files already formatted
uv run lint-imports           → Contracts: 34 kept, 0 broken.
```

`git diff --stat main...HEAD` (before this report):

```text
 docs/flujo/fase-8/01-plan.md                 | 190 +++++++++++++++++++++++++++
 docs/flujo/fase-8/02-revision-antigravity.md |  79 +++++++++++
 docs/flujo/fase-8/03-decision.md             | 115 ++++++++++++++++
 scripts/check_retrieval.py                   |  83 ++++++++++--
 4 files changed, 458 insertions(+), 9 deletions(-)
```

No file in `src/`, `tests/`, `Dockerfile`, `.gitattributes`, `.env.example`, `data_docs/`, `evals/` or `docs/EVALS.md` changed.

---

# After addendum 1

> Applies `03-decision.md` Addendum 1 (APPROVED WITH CHANGES: options A + B + C). Sections 0–8 above stay as the historical record.

## 9.1 Correction to sections 0 and 4

On the host, the quotes of `EMBEDDING_QUERY_PREFIX="query: "` are removed by **`uv run --env-file`'s parser**, not by pydantic-settings. `Settings` has no `env_file`, so pydantic-settings never reads `.env` (the coordinator verified this in A1). The conclusion does not change. `docs/DATOS.md` and the explanation say it correctly.

## 9.2 What was done

| Instruction | Commit | Change |
|---|---|---|
| A4.4 (C), written first | `925d85e` | `tests/test_config.py::test_env_example_values_read_the_same_with_uv_and_docker`: every non-comment line of `.env.example` must match `NAME=value`, and the value must have no quotes (`QUOTE_CHARACTERS` imported from `config.py`), no leading or trailing whitespace, and no ` #`. On failure it names the variables. Failure on the old `.env.example` in 9.3 |
| A4.3 (B) | `925d85e` | `.env.example`: the two prefix lines and the "Quoted on purpose" comment were replaced by a 3-line comment. The comment says the prefixes use the code defaults, must not be set, and explains why |
| A4.1 (A) | `e97c760` | `config.py`: `QUOTE_CHARACTERS = ('"', "'")`; `field_validator("embedding_query_prefix", "embedding_document_prefix")` raises `ValueError` when the value starts with a quote. The message names the variable, shows the value with `repr`, says that `docker run --env-file` passes quotes literally, and says to remove the quotes or delete the line. The comment above the fields now explains why they must not be set from `.env` |
| A4.2 (A tests) | `e97c760` | `test_quoted_query_prefix_is_rejected_naming_docker_env_file` (`'"query: "'`, the message contains `EMBEDDING_QUERY_PREFIX`, `--env-file` and the `repr`); `test_single_quoted_document_prefix_is_rejected` (`"'passage: '"`); `test_unquoted_custom_prefix_is_accepted_with_its_trailing_space` (`"consulta: "`) |
| A4.5 | `9de8110` | `check_retrieval.py` header: `Embedding model: <id>@<revision> \| query prefix: 'query: ' \| document prefix: 'passage: ' \| top_k: 4` |
| A4.6 | `e43be06` | `docs/DATOS.md`, new subsection "Reproducibility of the index": cause, evidence table, impact on "I don't know", fix, the two comparison modes (index and deployment), the diff procedure, and the note on issue #16 |
| A4.7 | `e43be06` | Both READMEs: one Docker sentence (no quotes, do not set the prefixes); one configuration sentence (a `.env` copied before phase 8 must delete the two lines); the `check_retrieval.py` setup comment; the Chroma row of "Tested live vs. with mocks"; known issues: #13 removed, #16 and #15 added |
| A4.9 | — | Issue **#16** (`enhancement`): "search_docs query written by the LLM varies between runs, so cited fragments vary". It has the evidence from 3.5 and 3.7, says it is not the cause of #13, and lists the options. Issue **#15** (CRLF) was created earlier; its body was edited so it no longer points to a `docs/DATOS.md` section that did not exist yet |
| A4.10 | (this commit) | `docs/explicaciones/fase-8.md` |

The edited files keep their CRLF endings in the working copy, so the diffs show only the changed lines (see #15).

## 9.3 C fails on the old `.env.example` (written before B)

```text
uv run pytest -q tests/test_config.py -k env_example
>       assert problems == [], f"Write these .env.example values without quotes: {problems}"
E       AssertionError: Write these .env.example values without quotes: ['EMBEDDING_QUERY_PREFIX', 'EMBEDDING_DOCUMENT_PREFIX']
E       assert ['EMBEDDING_Q...UMENT_PREFIX'] == []
tests\test_config.py:316: AssertionError
1 failed, 49 deselected in 5.52s
```

After B: `uv run pytest -q tests/test_config.py` → `50 passed`. After A and its three tests: `53 passed`.

## 9.4 Verification (A4.8)

**(a) Image rebuilt from the branch:** `docker build -t autoprice-copilot:fase-8 .` → exit 0, 2 min 46 s.

**(b) A quoted prefix now fails at startup:**

```text
docker run --rm -e 'EMBEDDING_QUERY_PREFIX="query: "' autoprice-copilot:fase-8 python scripts/check_retrieval.py
pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings
embedding_query_prefix
  Value error, EMBEDDING_QUERY_PREFIX starts with a quote: '"query: "'. `docker run --env-file` passes quotes literally. Remove the quotes or delete the EMBEDDING_QUERY_PREFIX line from .env (the default already includes the trailing space the model needs). [type=value_error, input_value='"query: "', input_type=str]
exit=1
```

**The user's `.env`.** The user commented out the two prefix lines with `#` (A3.2). Docker's and uv's env-file readers both ignore comment lines. I checked this without opening `.env`, by printing only the two prefix settings (public defaults) in a container started with it:

```text
docker run --rm --env-file .env autoprice-copilot:fase-8 python -c "...print(repr(s.embedding_query_prefix), repr(s.embedding_document_prefix))"
'query: ' 'passage: '
```

**(c) Index mode and deployment mode against the host.** The user's `.env` was already fixed, so deployment mode uses the real `--env-file .env`, exactly as in the README. The script prints no keys.

```text
uv run python scripts/check_retrieval.py > <scratch>/a-host.txt
docker run --rm autoprice-copilot:fase-8 python scripts/check_retrieval.py > <scratch>/a-image-index.txt
docker run --rm --env-file .env autoprice-copilot:fase-8 python scripts/check_retrieval.py > <scratch>/a-image-deploy.txt

--- index mode: diff --strip-trailing-cr a-host.txt a-image-index.txt
1,2c1,2
< Platform: Windows-11-10.0.26300-SP0
< Python: 3.12.10
---
> Platform: Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.41
> Python: 3.12.16
--- deployment mode: diff --strip-trailing-cr a-host.txt a-image-deploy.txt
(same two lines only)
```

The `Embedding model` line, with both prefixes, the calibration table and the 20 top-k lines are identical in both modes.

**(d) 5 + 5 replay through the API after the fix** (Gemini, no `session_id`, 8 s pause; host `uv run --env-file .env uvicorn ...`, container `docker run -d -p 8001:8000 --env-file .env autoprice-copilot:fase-8`). All 10 calls were answered by `gemini` with `status=answered`, with one `search_docs` call per turn:

```text
host #1  'REPUVE revisar antes de comprar auto usado'      → repuve-consulta, inspeccion-exterior-interior, repuve-consulta, prueba-de-manejo
host #2  'REPUVE que revisar antes de comprar auto usado'  → repuve-consulta, inspeccion-exterior-interior, repuve-consulta, prueba-de-manejo
host #3  'REPUVE revisar antes de comprar auto usado'      → repuve-consulta, inspeccion-exterior-interior, repuve-consulta, prueba-de-manejo
host #4  'repuve que revisar antes de comprar'             → repuve-consulta, repuve-consulta, repuve-consulta, escaner-obd2
host #5  'REPUVE antes de comprar auto usado que revisar'  → repuve-consulta, repuve-consulta, inspeccion-exterior-interior, inspeccion-exterior-interior
image #1 'REPUVE que revisar antes de comprar auto usado'  → repuve-consulta, inspeccion-exterior-interior, repuve-consulta, prueba-de-manejo
image #2 'REPUVE que revisar antes de comprar auto usado'  → (same as image #1)
image #3 'REPUVE que revisar antes de comprar auto usado'  → (same as image #1)
image #4 'REPUVE revisar antes de comprar auto usado'      → repuve-consulta, inspeccion-exterior-interior, repuve-consulta, prueba-de-manejo
image #5 'REPUVE que revisar antes de comprar auto usado'  → (same as image #1)
```

Two queries occur in both environments, and both get the **same sources** on the host and in the container:

- `REPUVE que revisar antes de comprar auto usado`: host #2 and image #1, #2, #3, #5;
- `REPUVE revisar antes de comprar auto usado`: host #1, #3 and image #4.

Before the fix, the first of these gave `tipos-de-combustible` in the container (3.5). `tipos-de-combustible` no longer appears. The host's different queries (#4, #5) still cite different fragments, which is issue #16.

**(e) "I don't know" restored in the container** (deployment mode, from `a-image-deploy.txt`):

```text
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | sin respuesta | 0.821 | mantenimiento-preventivo:1 | no |
Covered: min 0.871, max 0.936
Not covered: min 0.708, max 0.824
Groups separated. Suggested threshold (middle of the gap): 0.848
```

Question 14 is back to 0.821, below 0.85, as in `docs/DATOS.md`. The whole calibration table equals the one in `docs/DATOS.md`.

## 9.5 Changes compared to the plan and the addendum

1. **Deployment mode used the user's real `.env`**, not a scratch env file without keys. A4.8(c) allows the scratch file only "until the user has edited their `.env`". The user had already commented out the two lines, which also makes deployment mode match the README's command exactly.
2. **C imports `QUOTE_CHARACTERS` from `config.py`** instead of defining its own tuple: the same constant decides what counts as a quote in A and in C (DRY).
3. **The user commented out the lines instead of deleting them.** That is equivalent for both readers (lines that start with `#` are comments). The READMEs and `docs/DATOS.md` say "delete" (as A4.7 asks); `docs/DATOS.md` adds "or comment them out with `#`".

## 9.6 How to run it (Windows PowerShell)

```powershell
cd <path-to-repo>
git switch fase-8-rag-index-reproducibility
uv sync

# Tests, lint, contracts
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Upgrade your .env: delete (or comment out with #) these two lines if they are there
#   EMBEDDING_QUERY_PREFIX="query: "
#   EMBEDDING_DOCUMENT_PREFIX="passage: "

# Compare host and image (index mode, then deployment mode)
docker build -t autoprice-copilot .
# Index mode: code defaults on both sides (no --env-file)
uv run python scripts/check_retrieval.py | Out-File -Encoding utf8 host-index.txt
docker run --rm autoprice-copilot python scripts/check_retrieval.py | Out-File -Encoding utf8 image-index.txt
git diff --no-index --ignore-cr-at-eol host-index.txt image-index.txt     # only Platform / Python differ
# Deployment mode: the same .env on both sides
uv run --env-file .env python scripts/check_retrieval.py | Out-File -Encoding utf8 host-deploy.txt
docker run --rm --env-file .env autoprice-copilot python scripts/check_retrieval.py | Out-File -Encoding utf8 image-deploy.txt
git diff --no-index --ignore-cr-at-eol host-deploy.txt image-deploy.txt   # only Platform / Python differ

# The fail-fast guard
docker run --rm -e 'EMBEDDING_QUERY_PREFIX="query: "' autoprice-copilot python scripts/check_retrieval.py   # fails, names --env-file
```

## 9.7 Test results

```text
uv run pytest                 → 508 passed in 53.25s   (504 + 4 new in tests/test_config.py)
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → 97 files already formatted
uv run lint-imports           → Contracts: 34 kept, 0 broken.
```

No existing test was modified; `tests/test_config.py` only gained the four tests and their constants.

## 9.8 Scope check (A4.11)

`git diff --stat main` with this report and the explanation staged, i.e. the whole phase. The line count of this file grows slightly with this very section:

```text
 .env.example                                 |   6 +-
 README.es.md                                 |  11 +-
 README.md                                    |  11 +-
 docs/DATOS.md                                |  39 ++
 docs/explicaciones/fase-8.md                 | 165 ++++++++
 docs/flujo/fase-8/01-plan.md                 | 190 +++++++++
 docs/flujo/fase-8/02-revision-antigravity.md |  79 ++++
 docs/flujo/fase-8/03-decision.md             | 233 +++++++++++
 docs/flujo/fase-8/04-implementacion.md       | 581 +++++++++++++++++++++++++++
 scripts/check_retrieval.py                   |  86 +++-
 src/autoprice_copilot/config.py              |  25 +-
 tests/test_config.py                         |  62 ++-
 12 files changed, 1462 insertions(+), 26 deletions(-)
```

Every file is in the A5 list. `git diff --name-only main -- src/autoprice_copilot/rag src/autoprice_copilot/wiring.py src/autoprice_copilot/tools src/autoprice_copilot/agent Dockerfile .gitattributes data_docs evals docs/EVALS.md` prints nothing: **`rag/`, `wiring.py`, `tools/`, `agent/`, the `Dockerfile`, `.gitattributes`, `data_docs/`, `evals/` and `docs/EVALS.md` did not change.** In `config.py`, only the validator, its constant, its import and the comment above the prefix fields changed.

---

# Round 1 corrections

> Applies `06-veredicto.md` round 1 (APPROVED WITH CHANGES), instructions 1–5. Wording only: no behavior changes.

| # | Instruction | File(s) | Change |
|---|---|---|---|
| 1 | O3: the validator comment | `src/autoprice_copilot/config.py`, `docs/explicaciones/fase-8.md` (section 4, "A") | `# Fail at startup: a quoted prefix silently shifts the scores (covered ones down, uncovered ones up), which breaks "I don't know" without any error.` replaces "would only lower the retrieval scores" |
| 2 | O1: the `.env.example` test's failure message | `tests/test_config.py`, `docs/explicaciones/fase-8.md` (section 4, "C") | The message now covers the four rules: `These .env.example entries would read differently in uv and Docker (use plain NAME=value: no quotes, no surrounding spaces, no ' #' comment): {problems}` |
| 3 | O2: host command per comparison mode | `docs/DATOS.md` ("How to compare two environments"), this report §9.6 | The modes table gains a "Host command" column. Index mode runs `uv run python scripts/check_retrieval.py` (code defaults on both sides); deployment mode runs `uv run --env-file .env ...` (the same `.env` on both sides). §9.6 now builds `host-index.txt` and `host-deploy.txt` and pairs each with its image output |
| 4 | Own finding: README upgrade note | `README.md`, `README.es.md` | "…refuses to start with them **inside Docker**" / "…no arranca con ellos **dentro de Docker**": with `uv run --env-file` the quotes are removed before `Settings` sees them, so the host starts normally |

The verification in §9.4(c) is unaffected by instruction 3. The `.env` used there sets no RAG value that differs from the defaults: the `Embedding model` line, with both prefixes and `top_k: 4`, and the calibration table were identical in the host output and in both image outputs.

Checks after the corrections:

```text
uv run pytest                 → 508 passed in 36.40s
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → 97 files already formatted
uv run lint-imports           → Contracts: 34 kept, 0 broken.
```
