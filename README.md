# DocuMind 2.0

Ask questions about your documents and get answers with file and page citations.

## Features

- PDF, DOCX, TXT and CSV files, several at once
- Table-aware PDF parsing
- Hybrid retrieval (vector search and BM25) with cross-encoder reranking
- Follow-up questions, rewritten into standalone questions
- Exact and semantic answer caching in Redis
- Answers cite the file and page
- Choice of language model: OpenAI (default) or Groq
- REST API (FastAPI) alongside the Streamlit chat UI

## Architecture

Two interfaces share one pipeline. Embeddings and reranking run locally; only
the answer step (and the follow-up rewrite) calls a hosted model.

```mermaid
flowchart TB
    subgraph UI["Interfaces"]
        ST["Streamlit chat"]
        API["FastAPI /docs"]
    end
    subgraph CORE["Pipeline"]
        ING["Ingestion"]
        RET["Retrieval and reranking"]
        GEN["Answer generation"]
    end
    subgraph STORE["Storage"]
        QD[("Qdrant vectors, in memory")]
        BM[("BM25 index, in memory")]
        RD[("Redis cache")]
    end
    LLM["OpenAI or Groq"]
    ST --> ING
    API --> ING
    ING --> QD
    ING --> BM
    ST --> RD
    ST --> RET
    API --> RET
    RET --> QD
    RET --> BM
    RET --> GEN
    GEN --> LLM
```

## How a document is ingested

Each file type has its own loader. PDF tables are read cell by cell, so a row
becomes `Column: value; Column: value` and keeps its meaning. A plain text dump
of a table mixes the columns together, which caused wrong answers earlier.

```mermaid
flowchart LR
    F["File: PDF, DOCX, TXT, CSV"] --> L["Load by type"]
    L --> T["Tables to Column: value rows"]
    T --> C["Clean text"]
    C --> K["Split into chunks"]
    K --> E["Embed locally"]
    E --> V[("Qdrant")]
    K --> B[("BM25")]
```

## How a question is answered

```mermaid
sequenceDiagram
    actor U as User
    participant A as App
    participant R as Redis cache
    participant S as Search
    participant M as Language model
    U->>A: Question
    A->>M: Is it a follow-up? Rewrite if so
    M-->>A: Standalone question
    A->>R: Look up
    alt Safe match found
        R-->>A: Stored answer
    else No safe match
        A->>S: Dense and BM25, rerank, add neighbours
        S-->>A: Passages with file and page
        A->>M: Context and question
        M-->>A: Cited answer
        A->>R: Store answer
    end
    A-->>U: Answer and sources
```

The model is told to answer only from the passages, to cite the file and page,
and to reply "I could not find the answer in the document." when the context
does not contain the answer.

## Retrieval: why four steps

1. **Dense search** finds passages with a similar meaning, even with different words.
2. **BM25** finds passages that share exact keywords, such as names and numbers.
3. **Reranking** reads the question and each candidate together and orders them
   far more accurately than either search alone.
4. **Neighbour expansion** also takes the chunks just before and after each winner
   on the same page, so a table is not separated from its heading.

```mermaid
flowchart LR
    subgraph PAGE["One page, split into chunks"]
        C1["Chunk 1: heading"]
        C2["Chunk 2: table"]
        C3["Chunk 3: notes"]
    end
    HIT["Reranker picks chunk 2"] --> C2
    C1 -. added as neighbour .-> OUT["Context sent to the model"]
    C2 --> OUT
    C3 -. added as neighbour .-> OUT
```

### Results

18 hand-written questions on one 28-page document.

| Method | hit@1 | hit@3 | MRR@3 |
|---|---|---|---|
| Dense | 0.72 | 0.94 | 0.81 |
| BM25 | 0.56 | 0.78 | 0.64 |
| Hybrid | 0.44 | 0.89 | 0.65 |
| Hybrid + reranking | 0.89 | 1.00 | 0.94 |

```mermaid
xychart-beta
    title "hit@1 by retrieval method (18 questions)"
    x-axis ["BM25", "Hybrid", "Dense", "Reranked"]
    y-axis "hit@1" 0 --> 1
    bar [0.56, 0.44, 0.72, 0.89]
```

- **hit@1** is the share of questions where the right page is the top result.
- **hit@3** is the share where it is in the top three.
- **MRR@3** rewards placing the right page higher.

Combining the two searches alone lowered hit@1, because the merged list was not
well ordered. The reranker fixed this. This is a small test set and measures
retrieval only, not answer quality.

## Caching

A cached answer is reused only if it is safe. The cache key includes the
documents, the model and the prompt, so changing any of them never returns an
old answer.

```mermaid
flowchart TD
    Q["Standalone question"] --> X{"Exact match<br/>in Redis?"}
    X -- yes --> HIT1["Reuse answer"]
    X -- no --> Y{"Similarity of 0.95<br/>or more?"}
    Y -- no --> MISS["Compute new answer"]
    Y -- yes --> G{"Numbers and negation<br/>agree?"}
    G -- yes --> HIT2["Reuse answer"]
    G -- no --> MISS
    MISS --> STORE["Store with a one hour expiry"]
```

If Redis is down, the app keeps working and simply skips the cache.

## Tech stack

Python, Streamlit, FastAPI, Qdrant (in memory), rank-bm25, sentence-transformers
(`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`), Redis, OpenAI or Groq for answers.

## Project structure

```text
app/
  ingestion/    loaders, cleaning, chunking, pipeline
  embeddings/   local embedding model
  retrieval/    dense search, BM25, reranker
  generation/   prompts, answer and rewrite, model provider switch
  caching/      semantic cache rules and Redis cache
  services/     document library used by the API
  main.py       FastAPI app
frontend/       Streamlit chat UI
experiments/    retrieval evaluation and questions
tests/          automated tests
```

## Run it (macOS)

```bash
brew install redis && brew services start redis
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then add your own API key
python -m streamlit run frontend/streamlit_app.py
```

Passages from your documents are sent to the language model provider to write
answers, so do not use private files with a hosted model.

### Choosing the language model

Set these in `.env`:

| Provider | Settings | Notes |
|---|---|---|
| OpenAI (default) | `OPENAI_API_KEY=...` | Paid. Default model `gpt-6.1-terra`, override with `LLM_MODEL`. |
| Groq | `LLM_PROVIDER=groq` and `GROQ_API_KEY=...` | Free tier, rate limited. |

Never commit `.env`. It is listed in `.gitignore`.

## API

```bash
python -m uvicorn app.main:app --reload
```

Interactive docs are at http://127.0.0.1:8000/docs.

| Endpoint | What it does |
|---|---|
| `GET /health` | Status and number of loaded documents |
| `POST /documents` | Upload a PDF, DOCX, TXT or CSV (max 20 MB) |
| `GET /documents` | List loaded documents |
| `DELETE /documents/{id}` | Remove a document |
| `POST /ask` | Ask a question, get an answer with page citations |

Uploads are checked for file type and size, and any folder part of the file name
is dropped.

## What I learned

- **Similarity alone is unsafe for caching.** Opposite questions ("advantages" and
  "disadvantages") scored 0.937, higher than a true paraphrase at 0.915, so the
  cache threshold is 0.95 and a check compares numbers and negation.
- **Flattened tables caused wrong answers.** Extracting cells separately fixed
  the cases I tested.
- **A table can be split from its heading.** Also reading the neighbouring chunks
  on the same page fixed it.
- **Rewriting every question broke the cache.** The rewriter now leaves complete
  questions unchanged and rewrites only follow-ups.
- **Merging two searches is not enough.** Hybrid search lowered hit@1 until a
  reranker ordered the results.

## Tests

```bash
python -m pytest tests -v
```

The tests use fake models, so they cost nothing and need no API key.

## Limitations and next steps

- The search index is held in memory and is lost on restart.
- The API shares one document set between all callers. There is no login yet.
- Scanned PDFs are not supported (no OCR).
- Answer quality is not measured yet. Retrieval is measured on 18 questions from
  one document, so treat the numbers as a first check, not a benchmark.
- Not containerised or deployed yet.

Next: answer-quality evaluation (RAGAS), per-user login, persistent storage,
Docker.