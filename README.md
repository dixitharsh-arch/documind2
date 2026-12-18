# 📄 DocuMind 2.0

**Ask your documents anything. Get answers you can check.**

![DocuMind chat: a cited answer, then the same question served from the cache](docs/demo.png)

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-cache-DC382D?logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-accounts-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-vectors-DC244C)
![OpenAI](https://img.shields.io/badge/OpenAI-answers-412991?logo=openai&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-pipeline-1C3C3C)
![LangSmith](https://img.shields.io/badge/LangSmith-tracing-1C3C3C)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)

DocuMind reads your PDF, DOCX, TXT and CSV files and answers questions about them.
Every answer cites the **file and page** it came from, and the source passages are
one click away, so you never have to trust the model blindly.

## Why this exists

A language model on its own makes things up. DocuMind makes it answer **only from
your documents**, shows where each claim came from, and says
*"I could not find the answer in the document."* when the document does not
contain the answer.

## See it work

```text
You:      what is plagiarism ?
DocuMind: Plagiarism is presenting another person's words, ideas, or work as
          your own without proper credit. (sample.pdf, page 7)
          Sources (4 passages searched)
          🧠 New answer · 8.0s · searched: what is plagiarism ?

You:      what is plagiarism ?
DocuMind: (same answer)
          ⚡ Cache hit (exact match) · 2.51s · searched: what is plagiarism ?

You:      What is the capital of France?
DocuMind: I could not find the answer in the document.
          🚫 No relevant passage found · answer step skipped · 2.2s
```

Every answer in the chat carries a tag: **🧠 New answer**, a green
**⚡ Cache hit**, or **🚫 No relevant passage found**, and the sidebar counts how
many answers in the current chat came from the cache. A hit skips the search and the
model call that writes the answer. (These timings are single runs on my laptop, not
a benchmark.)

A reworded question is reused only when it is very similar (0.95 or more). In my
test, "define plagiarism" fell below that, so it got a fresh answer. The cache
prefers a new answer over a wrong one.

## What it can do

```mermaid
mindmap
  root((DocuMind))
    Ingest
      PDF with tables
      DOCX
      TXT
      CSV
    Find
      Dense search
      BM25 keywords
      Cross-encoder rerank
      Neighbour chunks
    Answer
      Follow-up rewrite
      Cited answers
      OpenAI or Groq
      LangGraph pipeline
      Relevance gate
    Protect
      Safe semantic cache
      User accounts in PostgreSQL
      Login rate limits
      Upload checks
    Measure
      Retrieval hit rate
      RAGAS answer quality
      LangSmith traces
    Run
      Docker Compose
```

## Features

- PDF, DOCX, TXT and CSV files, several at once
- Table-aware PDF parsing
- Hybrid retrieval (vector search and BM25) with cross-encoder reranking
- Follow-up questions, rewritten into standalone questions
- The question flow is a LangGraph graph, with a relevance gate that refuses questions the documents cannot answer, without calling the answering model
- Exact and semantic answer caching in Redis, with a visible cache-hit tag on every answer
- Answers cite the file and page
- Choice of language model: OpenAI (default) or Groq
- REST API (FastAPI) with user accounts, where each user only sees their own documents
- Accounts stored in PostgreSQL (or SQLite for a zero-setup local run)
- Rate limits on login and sign-up to slow down password guessing
- Documents are saved on disk, so they survive a server restart
- Streamlit chat with its own login screen, built as a client of the API
- Measured retrieval accuracy and answer quality (RAGAS), with a measured before and after for one fix
- Optional LangSmith tracing, off by default, to see where the time goes
- One-command start with Docker Compose (API, chat, Redis and PostgreSQL)

## Architecture

The Streamlit chat is a client of the FastAPI server, so everything it does, the
API can do. Embeddings and reranking run locally; only the answer step (and the
follow-up rewrite) calls a hosted model.

```mermaid
flowchart TB
    ST["Streamlit chat, with login screen"]
    subgraph SERVER["FastAPI server"]
        API["API endpoints"]
        AUTH["Accounts and login"]
        subgraph CORE["Pipeline (LangGraph)"]
            ING["Ingestion"]
            RET["Retrieval and reranking"]
            GATE["Relevance gate"]
            GEN["Answer generation"]
        end
    end
    subgraph STORE["Storage"]
        PG[("PostgreSQL accounts, or SQLite locally")]
        QD[("Qdrant vectors, in memory")]
        BM[("BM25 index, in memory")]
        RD[("Redis cache")]
        DK[("Saved documents on disk")]
    end
    LLM["OpenAI or Groq"]
    LS["LangSmith traces, optional"]
    ST --> API
    API --> AUTH
    AUTH --> PG
    API --> ING
    API --> RET
    API --> RD
    API --> DK
    ING --> QD
    ING --> BM
    RET --> QD
    RET --> BM
    RET --> GATE
    GATE --> GEN
    GEN --> LLM
    API -.-> LS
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
    participant C as Chat UI
    participant A as API
    participant R as Redis cache
    participant S as Search
    participant M as Language model
    U->>C: Question
    C->>A: Ask, with the login token
    A->>M: Is it a follow-up? Rewrite if so
    M-->>A: Standalone question
    A->>R: Look up
    alt Safe match found
        R-->>A: Stored answer
    else No safe match
        A->>S: Dense and BM25, rerank, add neighbours
        S-->>A: Passages with file and page, and the best score
        alt Best score is high enough
            A->>M: Context and question
            M-->>A: Cited answer
            A->>R: Store answer
        else Best score is too low
            Note over A: Reply "I could not find the answer", no model call
        end
    end
    A-->>C: Answer, sources and cache status
    C-->>U: Answer with a cache tag
```

The model is told to answer only from the passages, to cite the file and page,
to treat the passages as reference text and not as instructions, and to reply
"I could not find the answer in the document." when the context does not contain
the answer.

## The pipeline as a LangGraph graph

The steps above run as a [LangGraph](https://langchain-ai.github.io/langgraph/)
graph (`app/pipeline.py`). It has one real branch: the relevance gate.

```mermaid
flowchart TD
    S(["start"]) --> RW["rewrite"]
    RW --> LK["lookup in the cache"]
    LK -- hit --> E(["end"])
    LK -- miss --> RT["retrieve and rerank"]
    RT --> G{"best score at least -4.0?"}
    G -- relevant --> AN["answer"]
    G -- weak --> RF["refuse: I could not find the answer"]
    AN --> ST["store in the cache"]
    ST --> E
    RF --> E
```

**Why a gate and not a retry loop.** My first idea was to retry with a rewritten
query when retrieval looked weak. But retrieval already put the right page in the top
three for all 18 questions (hit@3 = 1.00), so a retry would have nothing to fix.
What the pipeline did lack was a way to refuse a question the document cannot
answer without paying for a model call.

**Choosing the threshold from a measurement**, not a guess
(`experiments/score_gap.py`, free to run because everything is local). I compared the
reranker's best score for 18 questions that are in the document with 10 that are not
(checked against the document text):

| Questions | Lowest best-score | Highest best-score |
|---|---|---|
| 18 in the document | -1.88 | 7.95 |
| 10 not in the document | -11.19 | -5.29 |

The groups do not overlap, with a gap of 3.4 points. The gate threshold is **-4.0**,
inside that gap: it keeps all 18 real questions and blocks all 10 unrelated ones. Set
`RELEVANCE_THRESHOLD` to change it, or `-1000` to turn the gate off.

In one live run on my laptop, two off-topic questions came back in 2.2 s and 2.4 s
with no answering call, against 5.1 to 6.4 s for new answers. The rest of that time is
the local search and, for follow-ups, the small rewrite check.

**What this does not show.** It is 28 questions about one document. The unrelated
questions are clearly unrelated (France, cake, cricket). I did not test questions that
are related to the topic but not in the document (for example, patent law in another
country), which would score higher and are not blocked by the gate. The threshold is
specific to this reranker model. A refused question still lists the passages that
were searched, so the user can see what was found.

## Retrieval: the funnel

Casting a wide net and then judging carefully works better than trusting one search.

```mermaid
flowchart TD
    A["Your question"] --> B["Dense search: top 10"]
    A --> C["BM25 keyword search: top 10"]
    B --> D["Merge and remove duplicates: up to 20 candidates"]
    C --> D
    D --> E["Cross-encoder reranker scores each candidate"]
    E --> F["Keep the best 3"]
    F --> G["Add neighbouring chunks on the same page,<br/>plus the start of the next page if a winner ends its page"]
    G --> H["Context sent to the model"]
```

1. **Dense search** finds passages with a similar meaning, even with different words.
2. **BM25** finds passages that share exact keywords, such as names and numbers.
3. **Reranking** reads the question and each candidate together and orders them
   far more accurately than either search alone.
4. **Neighbour expansion** also takes the chunks just before and after each winner
   on the same page, so a table is not separated from its heading. If a winner is
   the last chunk on its page, the first chunk of the next page comes too, because
   a list may continue there.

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
retrieval only, not answer quality. Answer quality is measured separately below.

## Answer quality (RAGAS)

Retrieval accuracy only says whether the right page was found. To measure the
answers themselves I ran [RAGAS](https://docs.ragas.io) on 18 questions about one
28-page document, using the same OpenAI model as the judge.

| Metric | What it asks |
|---|---|
| Faithfulness | Is every claim in the answer supported by the passages sent to the model? |
| Context precision | Are the useful passages ranked first, without unrelated ones? |
| Context recall | Do the retrieved passages contain what a correct answer needs? |

The first run found a flaw (below). I fixed it and measured again. Because the
judge is itself a language model, I scored the new answers **twice** to see how
much the scores move by chance.

| Metric | Before the fix | After, pass 1 | After, pass 2 |
|---|---|---|---|
| Faithfulness | 0.952 | 0.883 | 0.924 |
| Context precision | 0.761 | 0.748 | 0.745 |
| Context recall | 0.926 | 0.963 | 0.958 |

```mermaid
xychart-beta
    title "RAGAS scores after the fix (average of two passes)"
    x-axis ["Faithfulness", "Context precision", "Context recall"]
    y-axis "score" 0 --> 1
    bar [0.90, 0.75, 0.96]
```

These scores were measured before the relevance gate was added. The gate only changes
what happens when the best score is below -4.0, and none of the 18 questions was
below it, so I expect the same scores, but I did not re-run the evaluation.

### The flaw RAGAS found, and the fix

Asked for the levels of trademark distinctiveness, the answer stopped at
"descriptive". The last item ("generic") sits at the top of the next page, and
neighbour expansion only read the same page, so recall on that question was 0.33.
Now, when a winning chunk is the last one on its page, the first chunk of the next
page is added too. After the fix the answer lists all five levels and cites both
pages, and recall on that question is 1.0.

### What the numbers say

- **Recall improved by about 0.035**, and almost all of it is that one question.
  Scoring the same answers twice moved recall by less than 0.01, so this change is
  real.
- **Precision dropped by about 0.015.** This is the expected cost: a winner at the
  end of a page now brings one extra chunk. Two passes agree within 0.003, so this
  is real too.
- **Faithfulness is too noisy to compare.** Scoring identical answers twice moved
  the average by 0.04 and single questions by up to 0.4 (one answer scored 0.6 and
  then 1.0). I can't say whether the fix changed faithfulness.
- **One answer scored 0.5 on both passes even though it matches the document word
  for word.** The judge has its own quirks, so I read low-scoring answers instead of
  trusting the numbers.

### Still weak

- **A table page can be missed.** For the patent examination deadline the page with
  the full table was not retrieved. The answer was still correct because another
  page repeats the 31-month figure, but it left out the 48-month exception. Recall
  on that question is about 0.3.
- **Precision is the weakest score (about 0.75).** The pipeline sends several
  chunks (winners plus neighbours), and some of them are unrelated.

<details>
<summary>Scores for every question (after the fix, pass 2)</summary>

| # | Question | Faithfulness | Precision | Recall |
|---|---|---|---|---|
| 1 | What does Section 3(d) say? | 1.00 | 1.00 | 1.00 |
| 2 | How can inventors stop others copying their work? | 1.00 | 1.00 | 1.00 |
| 3 | What are the main categories of intellectual property? | 1.00 | 0.64 | 1.00 |
| 4 | How long does copyright last in India? | 1.00 | 0.42 | 1.00 |
| 5 | How long does a trademark registration last? | 0.67 | 0.70 | 1.00 |
| 6 | What three conditions must a trade secret meet? | 1.00 | 0.89 | 1.00 |
| 7 | Does India have a separate law for trade secrets? | 0.50 | 0.76 | 1.00 |
| 8 | What is the PCT and does it give a world patent? | 1.00 | 0.70 | 1.00 |
| 9 | What are the main purposes of the PCT? | 1.00 | 0.77 | 1.00 |
| 10 | Exclusive versus non-exclusive patent licence | 1.00 | 0.50 | 1.00 |
| 11 | Levels of trademark distinctiveness | 1.00 | 0.58 | 1.00 |
| 12 | Publishing a paper before filing a patent | 1.00 | 0.95 | 1.00 |
| 13 | Industrial property versus copyright registration | 0.80 | 0.70 | 1.00 |
| 14 | Trade secret versus patent for a formula | 1.00 | 0.87 | 1.00 |
| 15 | Deadline for the request for examination | 1.00 | 0.83 | 0.25 |
| 16 | Deadline for the complete specification | 0.67 | 0.85 | 1.00 |
| 17 | Why an Indian designer cannot use the Hague System | 1.00 | 0.75 | 1.00 |
| 18 | Term of a Hague design registration | 1.00 | 0.50 | 1.00 |

</details>

Caveats: 18 questions on one document, the same model wrote and judged the answers
(which tends to flatter it), the model writes slightly different answers on every
run, and most reference answers were drafted with an AI assistant from the PDF
text. Treat the numbers as a first check, not a benchmark. The scores are in
`experiments/`: `ragas_scores_before.json`, `ragas_scores_after_run1.json` and
`ragas_scores.json` (the second pass). The evaluation can be re-run with
`python -m experiments.collect_answers` and `python -m experiments.score_answers`.
The scoring step calls the OpenAI model many times, so it costs money.

## Caching

A cached answer is reused only if it is safe. The cache lives in the API, and its
key includes the user, the user's documents, the model and the prompt, so
changing any of them never returns an old answer, and one user never receives an
answer cached for another. A refusal from the relevance gate is not cached, because
it costs almost nothing to redo.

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

A cache hit still pays for the small model call that decides whether a follow-up
question needs rewriting, which is why a hit took 2.5 seconds, not a fraction of
one.

Why the extra checks: "advantages of X" and "disadvantages of X" scored 0.937
similar, higher than a true paraphrase at 0.915. Similarity alone would have
returned the wrong answer, so the threshold is 0.95 and a guard compares numbers
and negation.

## Tracing with LangSmith (optional)

Every question can be recorded as a trace in [LangSmith](https://smith.langchain.com),
so I can see where the time goes: the follow-up rewrite, the search, the answer and
the model call.

![A LangSmith trace of one question](docs/langsmith-trace.png)

In my run, a new answer took 5.9 s. The same question asked again took 2.8 s, and
its trace has no `retrieve` or `answer` step because the cache served it.

Each question is one `ask` trace with the steps `rewrite`, `retrieve`, `answer`
and the model call `llm`. (The screenshot was taken before the LangGraph pipeline
was added.)

Tracing is **off by default**. To turn it on, add these lines to `.env`:

```text
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-key-here
LANGSMITH_PROJECT=documind
```

- Only the question, the passages sent to the model and the answer are recorded.
  The search index, the model client and the full chunk list are never sent: the
  graph keeps them out of its state, and a test checks it.
- The tests force tracing off, so running them never sends anything.
- If the `langsmith` package is missing, the app still works.

**Privacy:** with tracing on, the question, the retrieved passages and the answer
are sent to LangSmith, a third party, in addition to the model provider. Leave
tracing off for private documents.

## Accounts and security

```mermaid
stateDiagram-v2
    [*] --> Anonymous
    Anonymous --> LoggedIn: register or login
    Anonymous --> Anonymous: wrong password gives 401
    Anonymous --> Locked: five wrong passwords
    Locked --> Anonymous: after 15 minutes
    LoggedIn --> LoggedIn: upload, list, delete, ask
    LoggedIn --> Anonymous: token expires after 8 hours
```

Every upload passes a series of checks before anything is indexed:

```mermaid
flowchart LR
    U["Upload"] --> A{"Logged in?"}
    A -- no --> R1["401"]
    A -- yes --> B{"Allowed type?"}
    B -- no --> R2["415"]
    B -- yes --> C{"Under 20 MB?"}
    C -- no --> R3["413"]
    C -- yes --> D{"Text found?"}
    D -- no --> R4["422"]
    D -- yes --> E["Indexed in your own library"]
```

- Passwords are stored as salted scrypt hashes, never in plain text.
- **Rate limiting:** after 5 wrong passwords, that account's login returns
  `429 Too many attempts` with a `Retry-After` header for 15 minutes, even if the
  right password is then entered. Unknown emails count too, so the response never
  reveals which accounts exist. One IP address can create at most 10 accounts per
  hour. A successful login resets the count.
- Uploaded documents are saved per user in `data/users/<user id>/`, in files named
  by content hash, so a file name from a user never becomes part of a disk path.
- Each user has their own documents and search index. One user cannot list, ask
  about or delete another user's documents (covered by tests).
- A wrong email and a wrong password give the same error.
- Any folder part of an uploaded file name is dropped.

## Accounts in PostgreSQL

User accounts live in PostgreSQL when `DATABASE_URL` is set, which Docker Compose
does for you. Without it, the app falls back to a local SQLite file, so local
development and the normal tests need no database.

- Docker Compose runs `postgres:16-alpine` with its own volume (`documind-db`) and
  a health check. The API starts only after the database is healthy.
- The database password is generated once and kept only in `.env`
  (`POSTGRES_PASSWORD`).
- The 4 PostgreSQL tests run only when `TEST_DATABASE_URL` is set. They use a
  throwaway schema that is dropped afterwards, so they never touch real accounts.
  Without a database they are skipped.
- Accounts survive an API restart (checked by restarting the container and logging
  in again).

**Warning:** uploaded documents are stored in a separate volume (`documind-data`),
in folders named by user number. If you ever reset the accounts database, also
clear that folder, or a new account could inherit an old user's documents.

## When things go wrong

| Situation | What happens |
|---|---|
| Redis is down | The app keeps working and skips the cache |
| PostgreSQL is down | Sign-up and login fail with an error. Logged-in users can keep asking until their token expires |
| The document has no answer | The model replies "I could not find the answer in the document." |
| No passage matches the question at all | The relevance gate replies the same way without calling the answering model, and the chat shows 🚫 |
| The language model call fails | The API returns a clear 502 error, the chat shows the message |
| Too many wrong passwords | The API returns 429 with the wait time, the chat shows the message |
| A scanned PDF with no text | A clear message that OCR is not built yet |
| Unsupported or oversized file | Rejected with 415 or 413 |
| Two copies of the same file | Indexed once |
| The server restarts | Documents load from disk, the search index is rebuilt on the first question |
| A saved document file is damaged | That file is skipped, everyone else's documents still load |

## Design decisions

| Decision | Why |
|---|---|
| Local embeddings and reranker | No per-search cost, and only the answer step needs a paid model |
| Hybrid search plus a reranker | Neither search alone was good enough on my test questions |
| Cache in the API, scoped by user, documents, model and prompt | An answer is never reused for the wrong file, user or old prompt, and every client benefits |
| Chat is a thin client of the API | One backend to test and secure, and a different front end can be added later |
| Similarity threshold 0.95 with a guard | Opposite questions can look similar to an embedding model |
| `SAME` protocol in the rewriter | Rewriting every question broke the cache |
| Provider switch in one small file | OpenAI and Groq share the same call shape, so changing provider is one setting |
| Save chunks as JSON, rebuild the index on demand | Simple and safe to restart, and several uploads in a row build the index only once |
| SQLite by default, PostgreSQL when `DATABASE_URL` is set | Local runs and tests need no database, while Docker gets a real server that several processes can share |
| In-memory rate limiter | No extra service needed at this scale, with the trade-offs listed under Limitations |
| Evaluation in two stages (collect, then score) | Collecting answers is cheap and scoring is not, so I can inspect answers before paying for the judge |
| Add only the first chunk of the next page | Fixes lists that cross a page break while adding little unrelated text |
| LangGraph with a relevance gate, not a retry loop | Retrieval was already finding the right page (hit@3 = 1.00), so a retry had nothing to fix, while a gate saves a model call on questions the document cannot answer |
| Gate threshold taken from a measurement and adjustable | -4.0 sits in a 3.4-point gap between real and unrelated questions, and `RELEVANCE_THRESHOLD` changes it without code |
| Services stay out of the graph state | Tracing records only plain text and numbers, never the search index or the model client |
| Tracing off by default, recording only chosen inputs | Nothing leaves the machine unless asked |
| One Docker image for the API and the chat | The same tested code runs in both, and the image is built once |
| Docker ports bound to `127.0.0.1`, keys passed at start-up | Nothing is reachable from other computers, and the keys never end up inside the image |

## How it was built

```mermaid
timeline
    title How DocuMind grew
    Foundations : Loaders and chunking : Local embeddings
    Search : Dense and BM25 : Reranking : Neighbour chunks
    Speed : Redis semantic cache : Safe-match checks
    Product : Streamlit chat : FastAPI : User accounts : Saved documents : Chat on the API
    Hardening : Login and sign-up rate limits
    Quality : RAGAS answer evaluation : Page-break fix, measured before and after
    Packaging : Docker Compose : Redis host from the environment
    Operations : LangSmith tracing : PostgreSQL for accounts
    Pipeline : LangGraph graph : Relevance gate, threshold from a measurement
```

## Tech stack

Python, Streamlit, FastAPI, LangGraph, PostgreSQL (SQLite for local runs), Qdrant
(in memory), rank-bm25, sentence-transformers (`all-MiniLM-L6-v2`,
`ms-marco-MiniLM-L-6-v2`), Redis, OpenAI or Groq for answers, RAGAS for evaluation,
LangSmith for optional tracing, Docker Compose.

## Project structure

```text
app/
  auth/         password hashing, login tokens, user accounts (PostgreSQL or SQLite), rate limiter
  ingestion/    loaders, cleaning, chunking, pipeline
  embeddings/   local embedding model
  retrieval/    dense search, BM25, reranker
  generation/   prompts, answer and rewrite, model provider switch
  caching/      semantic cache rules and Redis cache
  services/     per-user document library, saved to disk
  pipeline.py   the LangGraph graph: rewrite, cache, retrieve, gate, answer
  tracing.py    optional LangSmith tracing, off by default
  main.py       FastAPI app
frontend/
  api_client.py       small client for the API, used by the chat
  streamlit_app.py    Streamlit chat with login screen
experiments/
  evaluate.py, questions.csv                   retrieval evaluation
  ragas_questions.csv                          questions with reference answers
  collect_answers.py, score_answers.py         RAGAS answer-quality evaluation
  score_gap.py                                 reranker scores for real versus unrelated questions
  ragas_scores*.json                           saved scores, before and after the fix
tests/          automated tests
Dockerfile, docker-compose.yml, .dockerignore  container setup
```

## Run it (macOS)

```bash
brew install redis && brew services start redis
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then add your own keys
```

Start the API in one terminal and the chat in another:

```bash
# terminal 1
python -m uvicorn app.main:app --reload

# terminal 2
python -m streamlit run frontend/streamlit_app.py
```

Open the chat, create an account, upload a document and ask a question. This
local run keeps accounts in a SQLite file, so no database setup is needed.

Passages from your documents are sent to the language model provider to write
answers, so do not use private files with a hosted model.

### Run it with Docker

Docker starts the API, the chat, Redis and PostgreSQL together, so there is nothing
else to install.

```bash
cp .env.example .env    # then add your own keys
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" >> .env
docker compose up -d --build
```

Open http://localhost:8501, create an account and upload a document. Stop it with
`docker compose down`. Accounts (PostgreSQL volume) and documents (data volume) are
kept in Docker volumes, so they survive a restart; `docker compose down -v` deletes
both.

- The ports are bound to `127.0.0.1`, so nothing is reachable from other computers.
- Your `.env` is passed to the containers when they start and is never copied into
  the image.
- The Docker version starts with its own empty database, separate from the `data/`
  folder on your machine.
- The image is large (about 4 GB compressed, 11.8 GB on disk). The default PyTorch
  build includes GPU libraries that this app cannot use, and a CPU-only build would
  be much smaller. I have not done that yet.

**Cost:** the OpenAI dashboard showed $0.71 in total at the end of the evaluation
work: development, testing and all the evaluation runs (answers collected three
times and scored four times, including two 3-question trials). Most of that was the
evaluation, because scoring calls the model many times per question. Later testing
added a few cents. Embeddings and reranking run locally and cost nothing.

### Settings in `.env`

| Setting | Purpose |
|---|---|
| `OPENAI_API_KEY` | Key for OpenAI (default provider). Default model `gpt-6.1-terra`, override with `LLM_MODEL`. |
| `LLM_PROVIDER=groq` and `GROQ_API_KEY` | Use Groq instead (free tier, rate limited). The RAGAS scoring script needs OpenAI. |
| `DOCUMIND_API_URL` | Optional. Where the chat finds the API, default `http://127.0.0.1:8000`. Docker sets it to `http://api:8000`. |
| `DOCUMIND_DATA` | Optional. Folder for saved documents, default `data`. |
| `DATABASE_URL` | Optional. PostgreSQL URL for accounts. If unset, accounts use SQLite at `DOCUMIND_DB` (default `data/users.db`). Docker sets it for you. |
| `POSTGRES_PASSWORD` | Docker only. The database password, kept in `.env`. Create one with `openssl rand -hex 16`. |
| `TEST_DATABASE_URL` | Optional. Turns on the 4 PostgreSQL tests. Use a throwaway database or the Docker one, because the tests only create and drop their own schema. |
| `RELEVANCE_THRESHOLD` | Optional. The relevance gate's cut-off for the reranker's best score, default `-4.0`. Use `-1000` to switch the gate off. |
| `REDIS_HOST` | Optional. Where Redis runs, default `localhost`. Docker sets it to `redis`. |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Optional. Turn on LangSmith tracing (off by default). See the privacy note under Tracing. |
| `JWT_SECRET` | Long random text that signs login tokens. Create one with `python -c "import secrets; print(secrets.token_hex(32))"`. |

Never commit `.env`. It is listed in `.gitignore`, as is `data/`, which holds
the saved documents and, in a local run, the SQLite user database.

**Privacy:** the text of uploaded documents is stored in `data/users/` on disk (the
`documind-data` volume in Docker), unencrypted. If you reset the accounts database
(delete `data/users.db`, or remove the PostgreSQL volume), also delete the saved
documents, or a new account could be given an old user's id and see that user's
documents.

## API

```bash
python -m uvicorn app.main:app --reload
```

Interactive docs are at http://127.0.0.1:8000/docs. Register or log in, copy the
`access_token`, click **Authorize** and paste it. The document and question
endpoints need this login.

| Endpoint | Login needed | What it does |
|---|---|---|
| `GET /health` | no | Status |
| `POST /auth/register` | no | Create an account, returns a token (10 per IP address per hour) |
| `POST /auth/login` | no | Log in, returns a token (locked for 15 minutes after 5 wrong passwords) |
| `POST /documents` | yes | Upload a PDF, DOCX, TXT or CSV (max 20 MB) |
| `GET /documents` | yes | List your documents |
| `DELETE /documents/{id}` | yes | Remove one of your documents |
| `POST /ask` | yes | Ask a question, get an answer with page citations and where it came from (`source`: `new answer`, `exact`, `semantic 0.96` or `no match`) |

A locked login or a blocked sign-up returns `429` with a `Retry-After` header
giving the seconds to wait.

## What I learned

- **Similarity alone is unsafe for caching.** Opposite questions scored higher
  than a true paraphrase, so the cache needs a guard.
- **Flattened tables caused wrong answers.** Extracting cells separately fixed
  the cases I tested.
- **A table can be split from its heading.** Also reading the neighbouring chunks
  on the same page fixed it.
- **A list can be split across a page break.** My retrieval test did not notice,
  but RAGAS did. I fixed it and measured the result: recall went up, precision went
  down a little.
- **Rewriting every question broke the cache.** The rewriter now leaves complete
  questions unchanged and rewrites only follow-ups.
- **Merging two searches is not enough.** Hybrid search lowered hit@1 until a
  reranker ordered the results.
- **A fake model must behave like the real one.** My first fake rewriter answered
  every call with the same text, which hid a working cache until I made it reply
  `SAME` like the real one.
- **Tests with fake models are worth it.** They cost nothing, run in seconds, and
  guard against serious mistakes such as one user seeing another's documents.
- **Security features need tests for the unhappy paths.** The rate limiter has
  tests for locking, resetting after a good login, and one account's lock never
  affecting another.
- **A test file must start with `test_`.** My limiter tests were silently skipped
  for a while because the file was named wrongly, and the test count gave it away.
  The same count later exposed the opposite mistake: a duplicate copy of a test file
  inflated it.
- **A judge model is noisy, so measure the noise.** Scoring the same answers twice
  moved faithfulness by 0.04 on average. I only trust differences bigger than the
  noise, and I read the low-scoring answers instead of trusting the numbers.
- **Evaluation costs add up.** Scoring cost about $0.2 per full pass, so I set a
  spending limit first and trial new scripts on three questions.
- **A safety net can hide a bug.** The cache is built to never break the app, so
  when it could not reach Redis inside Docker (the host was hard-coded to
  `localhost`) it quietly did nothing. I only noticed because a repeated question
  was not a cache hit. The host now comes from `REDIS_HOST`, and a test covers it.
- **Tracing should record only what you choose.** The first idea would have sent
  the whole search index and model client along with each question. Each traced
  step now lists the inputs to keep, and a test checks that nothing else is sent.
- **Tests that need a service should skip cleanly.** The PostgreSQL tests run only
  when a database is available and use a throwaway schema, so a normal test run
  stays free and can never touch real accounts.
- **Measure before adding a feature.** I planned a retry loop for weak retrieval,
  but retrieval already found the right page every time, so it would have fixed
  nothing. Measuring the reranker's scores showed something that did help: a gate
  that refuses unanswerable questions.
- **Pick a threshold from the data and keep it adjustable.** The gate's cut-off sits
  in a measured gap, and an environment setting turns it off or moves it.

## Tests

```bash
python -m pytest tests -v
```

82 tests at the time of writing (78 without a database; the 4 PostgreSQL tests are
skipped unless `TEST_DATABASE_URL` is set). They use fake models, so they cost
nothing and need no API key. The tests switch the relevance gate off so they never
depend on real reranker scores. The gate's own tests set the threshold explicitly.

## Limitations

- A cache hit still waits for the follow-up rewrite check, so it is faster than a
  new answer but not instant.
- The relevance gate was calibrated on one document, 18 real questions and 10
  clearly unrelated ones, with one reranker model. Questions that are related to the
  topic but not in the document score higher and are not blocked. A different
  document or model may need a different `RELEVANCE_THRESHOLD`, and a threshold set
  too high would wrongly refuse real questions.
- The page-break fix adds only the first chunk of the next page, so a list that
  runs over several chunks on the next page could still lose its end.
- A table page can still be missed by retrieval, and retrieval sends some
  unrelated passages along with the useful ones (context precision about 0.75).
- Accounts have no email verification or password reset.
- The accounts table has no migration tool. Changing its columns later would need
  manual work.
- Documents are saved on disk, not in the database, so resetting accounts means
  clearing two places (see Privacy).
- Rate limits are kept in memory and reset when the API restarts. Behind a proxy
  all users would share one address, so a real deployment needs the client
  address from a header. The lockout also means someone can lock another person's
  login for 15 minutes by guessing wrong passwords on purpose.
- Tokens last 8 hours and cannot be revoked early. Do not expose the API to the
  internet as it is.
- With tracing on, document passages go to a third party (LangSmith).
- The cache hit counter in the chat counts one chat session, not all time.
- Saved document text on disk is not encrypted.
- Search indexes are held in memory and rebuilt after a restart, so the first
  question after a restart is slower.
- Scanned PDFs are not supported (no OCR).
- Answer quality is measured on only 18 questions from one document, with the same
  model writing and judging the answers, and faithfulness scores are noisy (see
  Answer quality). The RAGAS numbers pre-date the relevance gate. Treat them as a
  first check, not a benchmark.
- Not deployed yet. The Docker image is large because it includes GPU libraries
  the app never uses.

## Roadmap

- [x] Multi-format ingestion with table-aware PDF parsing
- [x] Hybrid retrieval, reranking and neighbour expansion
- [x] Query rewriting for follow-ups
- [x] Safe semantic caching in Redis
- [x] Streamlit chat with cited sources
- [x] FastAPI backend with user accounts and per-user documents
- [x] OpenAI and Groq provider switch
- [x] Chat UI connected to the API, with login
- [x] Persistent document storage
- [x] Login and sign-up rate limiting
- [x] Answer-quality evaluation (RAGAS)
- [x] Neighbour expansion across page breaks, measured before and after
- [x] Docker
- [x] LangSmith tracing
- [x] PostgreSQL for accounts
- [x] LangGraph pipeline with a measured relevance gate
- [ ] Smaller Docker image (CPU-only PyTorch)
- [ ] Deployment