# DocuMind 2.0

Ask questions about your documents and get answers with file and page citations.

## Features

- PDF, DOCX, TXT and CSV files, several at once
- Table-aware PDF parsing
- Hybrid retrieval (vector search and BM25) with cross-encoder reranking
- Follow-up questions
- Exact and semantic answer caching in Redis
- Answers cite the file and page

## How it works

```mermaid
flowchart LR
    A[Documents] --> B[Parse and chunk] --> C[(Qdrant and BM25)]
    Q[Question] --> R[Rewrite follow-up] --> H{Cached?}
    H -- yes --> Z[Answer]
    H -- no --> S[Retrieve] --> T[Rerank] --> L[LLM] --> Z
    C --> S
```

## Tech stack

Python, Streamlit, Qdrant (in memory), rank-bm25, sentence-transformers
(`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`), Redis, Groq (`openai/gpt-oss-20b`).

## Run it (macOS)

```bash
brew install redis && brew services start redis
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then add your Groq key
python -m streamlit run frontend/streamlit_app.py
```

Passages from your documents are sent to Groq to write answers.

## Retrieval results

18 hand-written questions on one 28-page document.

| Method | hit@1 | hit@3 | MRR@3 |
|---|---|---|---|
| Dense | 0.72 | 0.94 | 0.81 |
| BM25 | 0.56 | 0.78 | 0.64 |
| Hybrid | 0.44 | 0.89 | 0.65 |
| Hybrid + reranking | 0.89 | 1.00 | 0.94 |

This is a small test set, and it measures retrieval only, not answer quality.

## What I learned

- **Similarity alone is unsafe for caching.** Opposite questions ("advantages" and
  "disadvantages") scored 0.937, higher than a true paraphrase at 0.915.
- **Flattened tables caused wrong answers.** Extracting cells separately fixed
  the cases I tested.

## Tests

```bash
python -m pytest tests
```

## Limitations and next steps

The search index is rebuilt on each upload. No login, OCR, API or deployment yet.
Next: RAGAS evaluation, FastAPI and Docker.