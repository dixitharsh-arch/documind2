# 📄 DocuMind 2.0

**Ask your documents anything. Get answers you can check.**

![DocuMind chat: a cited answer, then the same question served from the cache](docs/demo.png)

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-cache-DC382D?logo=redis&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-vectors-DC244C)
![OpenAI](https://img.shields.io/badge/OpenAI-answers-412991?logo=openai&logoColor=white)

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
```

Every answer in the chat carries a tag: **🧠 New answer** or a green
**⚡ Cache hit**, and the sidebar counts how many answers in the current chat came
from the cache. A hit skips the search and the model call that writes the answer.
(These timings are one run on my laptop, not a benchmark.)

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
    Protect
      Safe semantic cache
      User accounts
      Login rate limits
      Upload checks
    Measure
      Retrieval hit rate
      RAGAS answer quality
```

## Features

- PDF, DOCX, TXT and CSV files, several at once
- Table-aware PDF parsing
- Hybrid retrieval (vector search and BM25) with cross-encoder reranking
- Follow-up questions, rewritten into standalone questions
- Exact and semantic answer caching in Redis, with a visible cache-hit tag on every answer
- Answers cite the file and page
- Choice of language model: OpenAI (default) or Groq
- REST API (FastAPI) with user accounts, where each user only sees their own documents
- Rate limits on login and sign-up to slow down password guessing
- Documents are saved on disk, so they survive a server restart
- Streamlit chat with its own login screen, built as a client of the API
- Measured retrieval accuracy and answer quality (RAGAS), with the weak spots written down

## Architecture

The Streamlit chat is a client of the FastAPI server, so everything it does, the
API can do. Embeddings and reranking run locally; only the answer step (and the
follow-up rewrite) calls a hosted model.

```mermaid
flowchart TB
    ST["Streamlit chat, with login screen"]
    subgraph SERVER["FastAPI server"]
        API["API endpoints"]
        AUTH["Accounts and login, SQLite"]
        subgraph CORE["Pipeline"]
            ING["Ingestion"]
            RET["Retrieval and reranking"]
            GEN["Answer generation"]
        end
    end
    subgraph STORE["Storage"]
        QD[("Qdrant vectors, in memory")]
        BM[("BM25 index, in memory")]
        RD[("Redis cache")]
        DK[("Saved documents on disk")]
    end
    LLM["OpenAI or Groq"]
    ST --> API
    API --> AUTH
    API --> ING
    API --> RET
    API --> RD
    API --> DK
    ING --> QD
    ING --> BM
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
        S-->>A: Passages with file and page
        A->>M: Context and question
        M-->>A: Cited answer
        A->>R: Store answer
    end
    A-->>C: Answer, sources and cache status
    C-->>U: Answer with a cache tag
```

The model is told to answer only from the passages, to cite the file and page,
to treat the passages as reference text and not as instructions, and to reply
"I could not find the answer in the document." when the context does not contain
the answer.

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
    F --> G["Add neighbouring chunks on the same page"]
    G --> H["Context sent to the model"]
```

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
retrieval only, not answer quality. Answer quality is measured separately below.

## Answer quality (RAGAS)

Retrieval accuracy only says whether the right page was found. To measure the
answers themselves I ran [RAGAS](https://docs.ragas.io) on 18 questions about one
28-page document, using the same OpenAI model as the judge.

| Metric | Score | What it asks |
|---|---|---|
| Faithfulness | 0.95 | Is every claim in the answer supported by the passages sent to the model? |
| Context precision | 0.76 | Are the useful passages ranked first, without unrelated ones? |
| Context recall | 0.93 | Do the retrieved passages contain what a correct answer needs? |

```mermaid
xychart-beta
    title "RAGAS scores, average of 18 questions"
    x-axis ["Faithfulness", "Context precision", "Context recall"]
    y-axis "score" 0 --> 1
    bar [0.95, 0.76, 0.93]
```

What the weak cases showed:

- **A list that crosses a page break loses its end.** Asked for the levels of
  trademark distinctiveness, the answer stopped at "descriptive" because the last
  item ("generic") is at the top of the next page, and neighbour expansion only
  reads the same page. Recall on that question was 0.33.
- **A table page can be missed.** For the patent examination deadline, the page
  with the full table was not retrieved. The answer was still correct because
  another page repeats the 31-month figure, but it left out the 48-month exception.
- **Precision is the weakest score.** The pipeline sends about six chunks (three
  winners plus their neighbours), and some of them are unrelated.
- **The judge is a language model and is noisy.** Two answers that matched their
  reference word for word still lost some faithfulness points.

<details>
<summary>Scores for every question</summary>

| # | Question | Faithfulness | Precision | Recall |
|---|---|---|---|---|
| 1 | What does Section 3(d) say? | 1.00 | 1.00 | 1.00 |
| 2 | How can inventors stop others copying their work? | 1.00 | 1.00 | 1.00 |
| 3 | What are the main categories of intellectual property? | 0.89 | 0.64 | 1.00 |
| 4 | How long does copyright last in India? | 0.75 | 0.45 | 1.00 |
| 5 | How long does a trademark registration last? | 1.00 | 0.75 | 1.00 |
| 6 | What three conditions must a trade secret meet? | 1.00 | 1.00 | 1.00 |
| 7 | Does India have a separate law for trade secrets? | 1.00 | 0.72 | 1.00 |
| 8 | What is the PCT and does it give a world patent? | 1.00 | 0.70 | 1.00 |
| 9 | What are the main purposes of the PCT? | 1.00 | 0.77 | 1.00 |
| 10 | Exclusive versus non-exclusive patent licence | 0.83 | 0.50 | 1.00 |
| 11 | Levels of trademark distinctiveness | 1.00 | 0.50 | 0.33 |
| 12 | Publishing a paper before filing a patent | 1.00 | 1.00 | 1.00 |
| 13 | Industrial property versus copyright registration | 0.67 | 0.70 | 1.00 |
| 14 | Trade secret versus patent for a formula | 1.00 | 0.93 | 1.00 |
| 15 | Deadline for the request for examination | 1.00 | 0.83 | 0.33 |
| 16 | Deadline for the complete specification | 1.00 | 0.95 | 1.00 |
| 17 | Why an Indian designer cannot use the Hague System | 1.00 | 0.75 | 1.00 |
| 18 | Term of a Hague design registration | 1.00 | 0.50 | 1.00 |

</details>

Caveats: 18 questions on one document, the same model wrote and judged the answers
(which tends to flatter it), and most reference answers were drafted with an AI
assistant from the PDF text. Treat the numbers as a first check, not a benchmark.
The scores are in `experiments/ragas_scores.json`, and the whole evaluation can be
re-run with `python -m experiments.collect_answers` and
`python -m experiments.score_answers`. The scoring step calls the OpenAI model
many times, so it costs money.

## Caching

A cached answer is reused only if it is safe. The cache lives in the API, and its
key includes the user, the user's documents, the model and the prompt, so
changing any of them never returns an old answer, and one user never receives an
answer cached for another.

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

## When things go wrong

| Situation | What happens |
|---|---|
| Redis is down | The app keeps working and skips the cache |
| The document has no answer | The model replies "I could not find the answer in the document." |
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
| SQLite for users | Zero setup for a project of this size, and easy to swap later |
| In-memory rate limiter | No extra service needed at this scale, with the trade-offs listed under Limitations |
| Evaluation in two stages (collect, then score) | Collecting answers is cheap and scoring is not, so I can inspect answers before paying for the judge |

## How it was built

```mermaid
timeline
    title How DocuMind grew
    Foundations : Loaders and chunking : Local embeddings
    Search : Dense and BM25 : Reranking : Neighbour chunks
    Speed : Redis semantic cache : Safe-match checks
    Product : Streamlit chat : FastAPI : User accounts : Saved documents : Chat on the API
    Hardening : Login and sign-up rate limits
    Quality : RAGAS answer evaluation : Weak spots written down
```

## Tech stack

Python, Streamlit, FastAPI, SQLite, Qdrant (in memory), rank-bm25,
sentence-transformers (`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`), Redis,
OpenAI or Groq for answers, RAGAS for evaluation.

## Project structure

```text
app/
  auth/         password hashing, login tokens, user accounts, rate limiter
  ingestion/    loaders, cleaning, chunking, pipeline
  embeddings/   local embedding model
  retrieval/    dense search, BM25, reranker
  generation/   prompts, answer and rewrite, model provider switch
  caching/      semantic cache rules and Redis cache
  services/     per-user document library, saved to disk
  main.py       FastAPI app
frontend/
  api_client.py       small client for the API, used by the chat
  streamlit_app.py    Streamlit chat with login screen
experiments/
  evaluate.py, questions.csv                   retrieval evaluation
  ragas_questions.csv                          questions with reference answers
  collect_answers.py, score_answers.py         RAGAS answer-quality evaluation
  ragas_scores.json                            the saved scores
tests/          automated tests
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

Open the chat, create an account, upload a document and ask a question.

Passages from your documents are sent to the language model provider to write
answers, so do not use private files with a hosted model.

**Cost:** the OpenAI dashboard showed $0.05 in total (39 requests) after
development, testing and a 3-question trial of the evaluation. The full
18-question evaluation was run after that and cost a little more. Embeddings and
reranking run locally and cost nothing.

### Settings in `.env`

| Setting | Purpose |
|---|---|
| `OPENAI_API_KEY` | Key for OpenAI (default provider). Default model `gpt-6.1-terra`, override with `LLM_MODEL`. |
| `LLM_PROVIDER=groq` and `GROQ_API_KEY` | Use Groq instead (free tier, rate limited). The RAGAS scoring script needs OpenAI. |
| `DOCUMIND_API_URL` | Optional. Where the chat finds the API, default `http://127.0.0.1:8000`. |
| `DOCUMIND_DATA` | Optional. Folder for saved documents, default `data`. |
| `JWT_SECRET` | Long random text that signs login tokens. Create one with `python -c "import secrets; print(secrets.token_hex(32))"`. |

Never commit `.env`. It is listed in `.gitignore`, as is `data/`, which holds
the user database and the saved documents.

**Privacy:** the text of uploaded documents is stored in `data/users/` on disk,
unencrypted. If you delete `data/users.db`, also delete `data/users/`, or a new
account could be given an old user's id and see that user's documents.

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
| `POST /ask` | yes | Ask a question, get an answer with page citations and whether the cache served it (`source`) |

A locked login or a blocked sign-up returns `429` with a `Retry-After` header
giving the seconds to wait.

## What I learned

- **Similarity alone is unsafe for caching.** Opposite questions scored higher
  than a true paraphrase, so the cache needs a guard.
- **Flattened tables caused wrong answers.** Extracting cells separately fixed
  the cases I tested.
- **A table can be split from its heading.** Also reading the neighbouring chunks
  on the same page fixed it.
- **A list can be split across a page break.** Neighbour expansion stays on one
  page, so the end of a list on the next page can be lost. RAGAS found this, and
  my retrieval test did not.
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
- **Read the low scores, not just the average.** Of the four weakest answers, two
  showed real pipeline flaws and two looked like noise from the judge model.

## Tests

```bash
python -m pytest tests -v
```

56 tests at the time of writing. They use fake models, so they cost nothing and
need no API key.

## Limitations

- A cache hit still waits for the follow-up rewrite check, so it is faster than a
  new answer but not instant.
- Lists that cross a page break can lose their last items, because neighbour
  expansion stays on one page.
- Retrieval sends some unrelated passages along with the useful ones (context
  precision 0.76).
- Accounts have no email verification or password reset.
- Rate limits are kept in memory and reset when the API restarts. Behind a proxy
  all users would share one address, so a real deployment needs the client
  address from a header. The lockout also means someone can lock another person's
  login for 15 minutes by guessing wrong passwords on purpose.
- Tokens last 8 hours and cannot be revoked early. Do not expose the API to the
  internet as it is.
- The cache hit counter in the chat counts one chat session, not all time.
- Saved document text on disk is not encrypted.
- Search indexes are held in memory and rebuilt after a restart, so the first
  question after a restart is slower.
- Scanned PDFs are not supported (no OCR).
- Answer quality is measured on only 18 questions from one document, with the same
  model writing and judging the answers (see Answer quality). Treat the numbers as
  a first check, not a benchmark.
- Not containerised or deployed yet.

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
- [ ] Neighbour expansion across page breaks
- [ ] Docker and deployment