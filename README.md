# django-semantic-search

Ask questions about your documents in plain language. Upload PDFs, text or Markdown, and the app
finds the passage that answers the question, even when it's phrased in completely different words
than the document. A labelled evaluation shows how much better it does than the keyword search and
word-vector prototype it replaced.

Built with Django 6 (async views), PostgreSQL with pgvector, and a small open-source sentence
embedding model that runs on the CPU. No external AI API, no GPU.

| Question | Top result | How it matched |
|---|---|---|
| can i stop paying while i'm away for the summer | Membership Tiers and Billing | by meaning: the page talks about putting a membership "on hold" |
| Form IR-7 | Incident and Injury Reporting | by an exact code |
| where do oily rags go | Woodshop and Dust Collection | by meaning |
| chocolate cake recipe | *nothing* | the documents don't cover it, so it says so |

## Quick start

```bash
docker compose up --build
```

Then open http://localhost:8000. The first start builds the image (the embedding model is baked in),
creates the database, and indexes a demo handbook for Tidewater Makerspace, a fictional community
workshop. Try the example questions on the page, or upload your own file.

## How it works

```mermaid
flowchart LR
    subgraph Ingest
        A[PDF / TXT / MD] --> B[Extract text per page]
        B --> C[Split into ~120-word chunks<br/>sentence boundaries, 30-word overlap]
        C --> D[Embed with bge-small-en-v1.5<br/>384 dimensions]
        D --> E[(Postgres<br/>pgvector HNSW index<br/>+ full-text GIN index)]
    end
    subgraph Search
        Q[Question] --> S1[Embed question]
        S1 --> V[Nearest chunks by cosine similarity]
        Q --> K[Full-text match on the question's words]
        V --> F[Reciprocal rank fusion]
        K --> F
        F --> G{Confident?}
        G -- yes --> R[Best passage per document, highlighted]
        G -- no --> N[No results]
    end
    E --- V
    E --- K
```

- **Ingest** (`search/extract.py`, `search/chunking.py`, `search/ingest.py`): pypdf pulls the text
  from each page, chunks follow sentence boundaries and never cross pages, and the document title is
  embedded with each chunk so a short passage still carries its context. Duplicate uploads are
  caught by SHA-256.
- **Storage** (`search/models.py`): each chunk keeps its embedding in a `VectorField` with an HNSW
  index, and a generated `tsvector` column with a GIN index for keyword search, so both kinds of
  search run inside Postgres.
- **Search** (`search/retrieval.py`): semantic and keyword candidates are merged with reciprocal
  rank fusion. The search answers only if the best semantic match or a strong keyword match clears
  its cut-off; otherwise it says nothing in the documents answers the question. Snippets are
  HTML-escaped before matches are highlighted.
- **Web** (`search/views.py`): an async view runs the CPU-bound query embedding in a thread, so the
  event loop stays free. A search takes about 20 ms on a laptop CPU once the model is loaded.

## Evaluation

40 hand-labelled questions over the 12-chapter demo handbook: paraphrases, exact codes, ordinary
questions, and questions the handbook doesn't answer. Full write-up in
[eval/RESULTS.md](eval/RESULTS.md).

| Method | Hit@1 | Hit@3 | MRR@10 | Unanswerable: returned nothing |
|---|---|---|---|---|
| spaCy word vectors (original prototype) | 38% | 56% | 0.54 | 0% |
| Keyword: Postgres full-text | 59% | 74% | 0.67 | 17% |
| Semantic: bge-small + pgvector | 79% | 94% | 0.87 | 17% |
| **Hybrid (default)** | **85%** | **97%** | **0.91** | 17% |

```bash
python manage.py evaluate --baseline --show-misses
```

## Local development

Needs Python 3.13 and PostgreSQL 16+ with the [pgvector](https://github.com/pgvector/pgvector)
extension (or run just the database with `docker compose up db`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # then set DJANGO_SECRET_KEY and DATABASE_URL
python manage.py migrate
python manage.py load_demo_corpus
python manage.py runserver
```

Index files from the command line with `python manage.py ingest path/to/file.pdf --title "Title"`.

### Tests and checks

```bash
pytest                       # 42 tests, against Postgres, with a deterministic stand-in embedder
ruff check . && ruff format --check .
pip-audit -r requirements.txt
```

The tests use a hashing embedder instead of the real model, so they run in about a second and need
no download. CI runs all of the above on every push.

## Configuration

All settings come from the environment (or `.env`). See `.env.example`.

| Variable | Default | What it does |
|---|---|---|
| `DJANGO_SECRET_KEY` | required | Django's signing key |
| `DATABASE_URL` | required | Postgres connection, e.g. `postgres://user:pass@host:5432/db` |
| `DJANGO_DEBUG` | `false` | Debug pages |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Host names the app answers to |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Any 384-dimension fastembed model |
| `EMBEDDING_BACKEND` | `fastembed` | `hashing` for an offline stand-in |
| `SEARCH_MIN_SIMILARITY` | `0.58` | Cosine similarity the best match needs before the search answers |
| `SEARCH_MIN_KEYWORD_RANK` | `0.05` | Full-text rank that counts as a strong keyword match |
| `UPLOADS_ENABLED` | `true` | Turn the upload form off for a read-only demo |
| `UPLOAD_MAX_MB` | `10` | Largest upload |

## Design decisions

- **Postgres for everything.** pgvector keeps vectors next to the text and metadata, so there is
  one database to run and back up, and filters and joins work as usual. At this scale a separate
  vector database would add moving parts without adding speed.
- **A small local model.** bge-small-en-v1.5 is 65 MB, runs on the CPU through ONNX Runtime
  (fastembed, no PyTorch), and is strong for its size on retrieval benchmarks.
- **Hybrid over pure semantic.** Embeddings blur exact tokens like form numbers and product names;
  full-text search catches them. Fusing by rank avoids comparing a cosine similarity with a text
  rank on one scale.
- **Saying "nothing found".** Returning the least-bad passage for every question looks confident
  and is often wrong. The cut-offs and their trade-off are measured in the evaluation.
- **Measured, then decided.** A cross-encoder reranker and bge's query instruction prefix were
  both tried and left out, because neither improved the evaluation.

## Limitations and next steps

- Scanned PDFs need OCR first; the app rejects files with no extractable text.
- The evaluation set is small and the cut-offs were tuned on it. A held-out set and a larger,
  messier corpus would make the numbers more trustworthy.
- Results are one passage per document. Answer generation on top of the retrieved passages (RAG)
  would be a natural next step.
- Uploads are open to anyone who can reach the page. Add authentication before deploying it
  anywhere public.

## License

MIT
