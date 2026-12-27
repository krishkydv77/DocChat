# DocChat: Multi-Tenant Document Chatbot (RAG)

DocChat lets several companies share one deployment and ask questions about their own documents. Answers are generated only from files the signed-in user is allowed to see, streamed token by token, with source filenames.

----  
## Problem Statement

A SaaS company wants to develop an AI-powered document chatbot for multiple enterprise clients using a **Multi-Tenant RAG (Retrieval-Augmented Generation) System**.

Each company will be able to upload its internal documents in PDF, DOCX, TXT, and CSV formats. Employees will interact with the AI chatbot to ask questions and retrieve relevant information from their company's documents.

### Example Use Cases

* **Company A:** HR policies, salary structures, employee guidelines, and leave policies.
* **Company B:** Technical documentation, API documentation, software manuals, and development guidelines.
* **Company C:** Financial reports, business documents, and company performance reports.


### Key Requirement

The system must ensure strict data isolation between different companies. For example, an employee from Company A must never be able to access or retrieve documents belonging to Company B or Company C.

The system should provide secure, accurate, and context-aware responses based only on the documents that the authenticated user is authorized to access.

---- 

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![MySQL](https://img.shields.io/badge/Database-MySQL%208.4-4479A1?logo=mysql&logoColor=white)
![BM25](https://img.shields.io/badge/Retrieval-BM25-6A5ACD)
![Groq](https://img.shields.io/badge/LLM-Groq-F55036)
![JWT](https://img.shields.io/badge/Auth-JWT-000000?logo=jsonwebtokens&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-HTML%20%7C%20CSS%20%7C%20JS-F7DF1E?logo=javascript&logoColor=black)
 
**Planned:**
![Vector DB planned](https://img.shields.io/badge/Vector%20DB-planned-lightgrey)
![Redis planned](https://img.shields.io/badge/Redis-planned-lightgrey?logo=redis&logoColor=white)
![OCR planned](https://img.shields.io/badge/OCR-planned-lightgrey)



## Features

- **Multi-tenancy:** every user, document and chunk belongs to one tenant, and retrieval is filtered in SQL.
- **Roles:** `admin`, `hr`, `employee`, `staff`, with per-file access grants.
- **Ingestion:** PDF, DOCX, TXT and CSV up to 5 MB, with SHA-256 duplicate detection per tenant.
- **Retrieval:** BM25 implemented in pure Python (top 4 chunks, no vector database).
- **Model routing:** a fast model by default, a larger one for comparison, analysis, summary and trend questions.
- **Streaming:** Server-Sent Events (SSE) format over a `POST` response.
- **Caching:** in-memory answer cache keyed by tenant, visible documents, corpus version and question.
- **Excerpt mode:** without `GROQ_API_KEY` the app returns the best matching chunk, so it runs with no LLM.

## System design

The editable diagram is in [`System_Design/DocChat_System_Design.drawio`](System_Design/DocChat_System_Design.drawio). The diagrams below follow it.

### 1. System overview

```mermaid
flowchart TD
    U["Admin / HR / Employee / Staff"] --> W["Web UI (static/)"]
    W -->|"HTTP + Bearer JWT"| A["FastAPI (app/main.py)"]
    A --> AU["auth.py: JWT, scrypt, visible_docs"]
    A --> M["Process memory: CACHE and HITS"]
    A -->|upload| I["ingest.py: extract, chunk, dedupe"]
    A -->|chat| R["rag.py: BM25 and model router"]
    AU --> DB[("MySQL")]
    A -->|SQL| DB
    I -->|chunks| DB
    I -->|original file| FS[("uploads/ or S3")]
    R -->|allowed chunks| DB
    R -->|stream| G["Groq API"]
```

### 2. Document ingestion (`POST /api/documents`, admin only)

```mermaid
flowchart TD
    A["Multipart file + everyone flag"] --> B{"Admin?"}
    B -->|No| X["401 / 403"]
    B -->|Yes| C{"Allowed type and max 5 MB?"}
    C -->|No| Y["400"]
    C -->|Yes| D{"SHA-256 already in tenant?"}
    D -->|Yes| Y
    D -->|No| E["Extract text"]
    E -->|"No text or unreadable"| Y
    E --> F["Chunk: 180 words, 30 overlap (CSV: 10 rows)"]
    F --> G["Store original: local or S3"]
    G --> H["Insert document, then chunks"]
    H --> J["corpus_version + 1"]
```

### 3. RAG query flow (`POST /api/chat`)

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as FastAPI
    participant DB as MySQL
    participant L as Groq
    B->>API: question (2 to 1000 chars) + JWT
    API->>DB: load user, tenant, role
    API->>API: rate limit (20 per minute per user)
    API->>DB: corpus_version and visible documents
    alt cache hit
        API-->>B: cached answer + sources
    else cache miss
        API->>DB: chunks filtered by tenant and document ids
        API->>API: BM25 ranking, top 4
        alt no matching chunk
            API-->>B: "not found" message
        else chunks found
            API->>L: system rules + CONTEXT + QUESTION
            L-->>API: token stream
            API-->>B: tokens, then sources
        end
        API->>API: save to cache
    end
```

If `GROQ_API_KEY` is empty, the Groq call is skipped and the top chunk is returned.

**BM25 scoring** (`k1 = 1.2`, `b = 0.75`):

```
score(q, d) = Σ ln(1 + (N − df + 0.5) / (df + 0.5)) · tf · 2.2 / (tf + 1.2 · (0.25 + 0.75 · |d| / avgdl))
```

Statistics are computed per request over the chunks visible to that user. Tokens are lowercased, filtered against an English and Hinglish stop-word list, and a trailing `s` is stripped from words longer than three characters. The filename is indexed with each chunk.

**LLM settings:** temperature `0.2`, max `900` completion tokens, `reasoning_effort="low"`, 30 s timeout. The system prompt tells the model to treat context as untrusted data, answer only from it and cite like `[1]`.

### 4. Authentication and access control

```mermaid
flowchart TD
    L["POST /api/login"] --> S["scrypt verify + compare_digest"]
    S --> T["JWT HS256, 1 hour: sub + token_version"]
    T --> C["Every request: signature, expiry, active user, token_version"]
    C --> R["tenant_id and role read from DB"]
    R --> V{"visible_docs()"}
    V -->|admin| V1["All tenant files"]
    V -->|others| V2["Shared with everyone, or granted"]
```

| Capability | admin | hr | employee / staff |
|---|:-:|:-:|:-:|
| Chat over visible files | ✅ | ✅ | ✅ |
| Change own password | ✅ | ✅ | ✅ |
| Upload, delete, share files | ✅ | ❌ | ❌ |
| Add users | hr, employee, staff | employee, staff | ❌ |
| Manage users (access, reset, block) | all in tenant | only those they added | ❌ |
| Grant file access | any tenant file | only files HR can see | ❌ |
| Recovery-key password reset | ✅ | ❌ | ❌ |

## Project structure

```
DocChat/
├── app/
│   ├── __init__.py
│   ├── main.py        # API routes, rate limit, cache, static mount
│   ├── auth.py        # Passwords, JWT, visibility rules
│   ├── db.py          # Schema and query helper
│   ├── ingest.py      # Extraction, chunking, storage
│   └── rag.py         # BM25 retrieval and LLM streaming
├── static/            # index.html, app.js, style.css
├── sample_docs/       # acme/, techno/, finserv/
├── tests/test_app.py
├── System_Design/DocChat_System_Design.drawio
├── src/docchat_v2/__init__.py
├── seed.py
├── reset_admin.py
├── make_samples.py
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── requirements.txt
├── .env.example
├── .python-version
└── .gitignore
```

## File reference

### Backend (`app/`)

| File | Responsibility | Key items |
|---|---|---|
| `__init__.py` | Marks `app` as a package (empty). | |
| `main.py` | Creates the schema at import, defines request models and all routes, mounts `static/` at `/`. | `limit()` sliding 60 s window; `admin` and `manager` dependencies; `team()` and `member()` scope user management; `CACHE` is cleared once it exceeds 500 entries. |
| `auth.py` | Authentication and authorization. Refuses to start if `JWT_SECRET` is under 32 characters. | `hash_pw` (scrypt `n=2^14, r=8, p=1`, random salt); `login`; `current_user`; `set_password` (revokes old tokens); `new_recovery`; `visible_docs`. |
| `db.py` | Loads `.env`, holds the schema, opens one PyMySQL connection per query with autocommit. | `query(sql, args)` returns `(rows, lastrowid)`; `init()` creates tables. |
| `ingest.py` | Turns an upload into stored chunks. | `split`; `extract` (PDF per page, DOCX paragraphs and tables, CSV rows as `column: value`, TXT); `store` and `remove` (local or S3); `ingest`. |
| `rag.py` | Retrieval and generation. | `tokens`; `retrieve(user, question, k=4)`; `answer()` generator with excerpt and error fallbacks. |

### Frontend (`static/`)

| File | Responsibility |
|---|---|
| `index.html` | Login form, admin recovery form, Admin/HR dashboard, document sidebar and chat panel. |
| `app.js` | API wrapper with Bearer token (kept in `sessionStorage`), auto logout on 401, stream reader, upload, user management and password change. |
| `style.css` | Layout and components; single column below 720 px. |

### Scripts

| File | Responsibility |
|---|---|
| `seed.py` | Creates three demo companies with `admin`, `hr` and `employee` users and ingests `sample_docs/`. Files with `_hr` in the name are granted to HR only. Prints admin recovery keys. `--reset` **drops all tables** first. |
| `reset_admin.py` | `python reset_admin.py <admin_login_id>` sets a new admin password and recovery key from the server. |
| `make_samples.py` | Regenerates the sample documents, including minimal PDFs without an extra library. |

### Sample data (`sample_docs/`)

| Tenant | File | Content |
|---|---|---|
| Acme HR | `leave_policy.docx` | Annual, sick and maternity leave rules |
| Acme HR | `employee_guidelines.txt` | Office hours, work from home, laptop rule |
| Acme HR | `salary_structure_hr.csv` | Salary grades (restricted) |
| Techno | `api_documentation.pdf` | API auth, rate limit, error code |
| Techno | `dev_guidelines.txt` | Pull request and deployment rules |
| FinServ | `annual_report.pdf` | FY2026 revenue, profit, dividend |
| FinServ | `quarterly_performance.csv` | Quarterly revenue and profit |

### Tests, design and configuration

| File | Responsibility |
|---|---|
| `tests/test_app.py` | 11 integration tests (see [Testing](#testing)). |
| `System_Design/DocChat_System_Design.drawio` | Six pages: overview, ingestion, query flow, auth, data model, target architecture. |
| `src/docchat_v2/__init__.py` | Placeholder `main()` for the `docchat-v2` script entry point. The web app lives in `app/`. |
| `docker-compose.yml` | MySQL 8.4 with a persistent volume. It does not run the API. |
| `pyproject.toml` | Project metadata and dependencies (`uv_build` backend). |
| `uv.lock` | Locked dependency versions for `uv`. |
| `requirements.txt` | Unpinned dependency list for `pip`. |
| `.env.example` | Environment variable template. |
| `.python-version` | Python `3.12`. |
| `.gitignore` | Ignores `.env`, `uploads/`, `__pycache__/`, `.venv/`. |

## Getting started

**Prerequisites:** Python 3.12+, Docker (or a local MySQL), and optionally a [Groq API key](https://console.groq.com).

```bash
git clone https://github.com/krishkydv77/DocChat.git
cd DocChat

docker compose up -d                 # MySQL (wait until it is ready)

python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt      # or: uv sync

cp .env.example .env                 # set JWT_SECRET and optionally GROQ_API_KEY
python seed.py
uvicorn app.main:app --reload        # or: uv run uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. Interactive API docs are at <http://127.0.0.1:8000/docs>.

Run all commands from the repository root, because `static/`, `uploads/` and `sample_docs/` are relative paths.

### Demo accounts

Password for all: `Pass@123` (**development only**).

| Company | Admin | HR | Employee |
|---|---|---|---|
| Acme HR | `admin@acme.com` | `hr@acme.com` | `employee@acme.com` |
| Techno | `admin@techno.com` | `hr@techno.com` | `employee@techno.com` |
| FinServ | `admin@finserv.com` | `hr@finserv.com` | `employee@finserv.com` |

Try `How many annual leave days?` as an Acme employee, or `What is ERR_4012?` as a Techno user.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `MYSQL_HOST` | `127.0.0.1` | Database host |
| `MYSQL_PORT` | `3306` | Database port |
| `MYSQL_USER` | `rag` | Database user |
| `MYSQL_PASSWORD` | `rag123` | Database password |
| `MYSQL_DB` | `ragdb` | Database name |
| `JWT_SECRET` | none, **required** | At least 32 characters. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GROQ_API_KEY` | empty | Empty means excerpt mode |
| `MODEL_FAST` | `openai/gpt-oss-20b` | Default model |
| `MODEL_SMART` | `openai/gpt-oss-120b` | Used for `compare`, `analy`, `summari`, `trend` |
| `STORAGE` | `local` | `local` or `s3` |
| `S3_BUCKET` | empty | Required for `s3`; also run `pip install boto3` and configure AWS credentials |

## API reference

All routes except login and forgot need `Authorization: Bearer <token>`.

| Method | Path | Access | Body | Purpose |
|---|---|---|---|---|
| POST | `/api/login` | public | `login_id`, `password` | Get token (10 failed attempts per minute) |
| POST | `/api/forgot` | admin recovery key | `login_id`, `recovery_key`, `new_password` | Reset password, returns a new key |
| POST | `/api/password` | any user | `old_password`, `new_password` | Change password |
| GET | `/api/me` | any user | | Current profile |
| GET | `/api/users` | admin, hr | | Managed users with their grants |
| POST | `/api/users` | admin, hr | `name`, `title`, `role` | Create user, returns ID and password once |
| POST | `/api/users/{id}/reset` | admin, hr | | New password |
| POST | `/api/users/{id}/toggle` | admin, hr | | Block or unblock |
| PUT | `/api/users/{id}/access` | admin, hr | `doc_ids` | Replace file grants |
| GET | `/api/documents` | any user | | Visible documents |
| POST | `/api/documents` | admin | multipart `file`, `everyone` | Upload |
| POST | `/api/documents/{id}/everyone` | admin | | Toggle sharing with everyone |
| DELETE | `/api/documents/{id}` | admin | | Delete document, chunks and file |
| POST | `/api/chat` | any user | `question` | Streamed answer (20 per minute) |

### Example

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/login \
  -H 'Content-Type: application/json' \
  -d '{"login_id":"admin@acme.com","password":"Pass@123"}' | python -c 'import sys,json;print(json.load(sys.stdin)["token"])')

curl -N -X POST localhost:8000/api/chat \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"How many annual leave days?"}'
```

Stream events:

```
data: {"token": "..."}
data: {"sources": ["leave_policy.docx"], "cached": false}
```

## Data model

```mermaid
erDiagram
    tenants ||--o{ users : has
    tenants ||--o{ documents : owns
    users ||--o{ grants : receives
    documents ||--o{ grants : shared_by
    documents ||--o{ chunks : split_into
    tenants {
        int id PK
        string name UK
        int corpus_version
    }
    users {
        int id PK
        int tenant_id FK
        string login_id UK
        string name
        string title
        string role
        string pw
        string recovery
        int token_version
        int active
        int created_by
    }
    documents {
        int id PK
        int tenant_id FK
        string filename
        int everyone
        string path
        string sha
    }
    grants {
        int user_id PK
        int doc_id PK
    }
    chunks {
        int id PK
        int tenant_id
        int doc_id FK
        string body
    }
```

`(tenant_id, sha)` is unique in `documents`. Deleting a document cascades to its chunks and grants.

## Security model

- Tenant and role are loaded from the database on each request, never trusted from the client.
- Chunk queries filter by `tenant_id` and visible document ids, so other tenants' text is never loaded for ranking.
- Password change, reset, block and unblock increment `token_version`, which revokes existing tokens.
- Passwords and recovery keys are stored as salted scrypt hashes. A recovery key works once.
- SQL values are passed as parameters, and the UI renders content with `textContent`.
- Stored filenames are random UUIDs.

## Testing

The tests use the real database and expect seeded demo data. They add users and change data, so never run them against production.

```bash
python seed.py --reset    # destructive: recreates all tables
python -m pytest -q
```

Coverage: authentication, search over all four formats, tenant isolation, role-based access, cache scoping, upload and cross-tenant delete, file type validation, HR user scope, grant and revoke, blocking, and admin recovery. Tests force excerpt mode, so no LLM call is made.

## Known limitations

| Area | Limitation | Suggested fix |
|---|---|---|
| Scaling | Cache and rate limits live in process memory, so they are not shared between workers. | Redis |
| Database | A new connection per query; chunks are inserted one by one. | Pooling, `executemany` |
| Consistency | Ingestion and grant updates are not transactional, so a failure can leave partial data. | Transactions |
| Retrieval | All visible chunks are loaded and scored per request. Keyword only, no semantic match. | Search index, hybrid retrieval |
| Language | The tokenizer keeps only `a-z`, `0-9` and `_`, so Devanagari text is not searchable. | Unicode-aware tokenizer |
| Cache | An LLM error that occurs after some tokens have streamed is cached with the partial answer. | Return an explicit error flag |
| Rate limit | The `/api/forgot` limit key is case-sensitive, so changing letter case gets a new quota. Login limits are per login ID only, so others can lock out an ID for a minute. | Lowercase the key; add IP limits |
| Documents | Scanned PDFs have no OCR. | OCR step |
| Transport | No TLS, and the token is in `sessionStorage`. | Reverse proxy with HTTPS, security headers |

## Roadmap

This is the **proposed** production design from the system design file. It is not implemented yet.

```mermaid
flowchart TD
    B["Browser"] -->|HTTPS| N["Nginx / ALB"]
    N --> API["Stateless FastAPI replicas"]
    API --> RE["Redis: cache and rate limit"]
    API --> DB[("MySQL: pool and backups")]
    API --> H["Hybrid retriever: BM25 + vector, RRF, rerank"]
    H --> V[("Qdrant")]
    H --> K[("OpenSearch")]
    API --> GW["LLM gateway: retry, fallback, budget"]
    GW --> LLM["Groq / backup LLM"]
    API -->|upload job| Q["Job queue"]
    Q --> W["Workers: parse, OCR, chunk, embed"]
    W --> S3[("S3")]
    W --> V
    W --> K
    API --> O["Observability and evaluation"]
```

## Author

[@krishkydv77](https://github.com/krishkydv77)
