# DocChat: Multi-Tenant Document Chatbot (RAG)
Har company apne documents upload karti hai; employees sirf apni company ke, apne role ke allowed documents se jawab paate hain.

## Features
- PDF, DOCX, TXT, CSV upload; per-user file access
- Admin / HR dashboards, user add, password reset, block
- Admin forgot password (one-time recovery key)
- Company isolation, JWT, scrypt hashing
- BM25 retrieval, Groq streaming, scoped cache, rate limiting
- Local storage (default), S3 optional; light HTML/CSS UI, no Node

## Roles (har company ke andar alag)
| Kaam | Admin | HR | Employee / Staff |
|---|---|---|---|
| HR add | yes | no | no |
| Employee / staff add | yes | yes | no |
| Kisko manage | sab users | sirf apne add kiye | koi nahi |
| File upload / delete | yes | no | no |
| File access dena | koi bhi file | jo file khud dekh sake | no |
| Files dekhna | sab | shared + granted | shared + granted |

"Sab employees" wali file HR/admin kisi ek user se hide nahi kar sakte; pehle admin "Restrict" kare.

## Stack
FastAPI, MySQL 8, Groq (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`), PyPDF, python-docx.

## Architecture
```
Browser -> FastAPI -> JWT -> user/tenant (MySQL)
                  -> cache -> BM25 over tenant+role chunks (MySQL) -> Groq -> SSE
Upload  -> validate -> parse -> chunk -> local/S3 + MySQL
```

## Quick start
```
docker compose up -d
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # Windows: copy .env.example .env
python seed.py --reset                              # purana data delete
uvicorn app.main:app --port 8000
```
Open http://localhost:8000. Details: `run.txt`.

## Demo accounts (password `Pass@123`, sirf local)
`admin@`, `hr@`, `employee@` + `acme.com`, `techno.com`, `finserv.com`

## API
| Path | Kaun |
|---|---|
| POST /api/login, /api/forgot | public (rate limited) |
| POST /api/password, /api/chat; GET /api/me, /api/documents | logged in |
| GET, POST /api/users; POST /api/users/{id}/reset, /toggle; PUT /api/users/{id}/access | admin, HR (scoped) |
| POST, DELETE /api/documents; POST /api/documents/{id}/everyone | admin |

## Security
- `tenant_id` sirf server side DB se; client bhej hi nahi sakta.
- MySQL mein Row-Level Security nahi hoti, isliye har query mein tenant filter code mein hai. Nayi query likhte waqt ye zaroor lagayein aur tests chalayein.
- Context ko untrusted data mana jata hai (prompt injection).
- Secrets `.env` mein; use commit na karein.

## Limitations (production se pehle)
- BM25 keyword search hai: synonyms aur Hindi sawaal (English docs par) miss ho sakte hain. Next step: embeddings + Qdrant.
- BM25 har query par tenant ke saare chunks load karta hai: chhote data ke liye theek.
- Cache aur rate limit memory mein: ek hi server process. Scale ke liye Redis.
- Ingestion synchronous hai; scanned PDF (OCR) nahi.
- HTTPS, SSO, DB connection pool, audit logs baaki hain.
- CSV par total/average jaise calculation reliable nahi.

## Optional S3
`pip install boto3`, AWS credentials set karein, `.env` mein `STORAGE=s3`, `S3_BUCKET=name`. (Test nahi kiya gaya.)
