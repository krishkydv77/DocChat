import json, time, secrets
from collections import defaultdict
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import db, auth, ingest, rag

db.init()
app = FastAPI(title="Multi-Tenant RAG")
CACHE, HITS = {}, defaultdict(list)

class Login(BaseModel):
    login_id: str
    password: str

class Forgot(BaseModel):
    login_id: str
    recovery_key: str
    new_password: str = Field(min_length=8, max_length=100)

class Change(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=100)

class NewUser(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    title: str = Field("", max_length=100)
    role: str

class Access(BaseModel):
    doc_ids: list[int]

class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=1000)

def limit(key, per_min, count=True):
    now = time.time()
    HITS[key] = [t for t in HITS[key] if now - t < 60]
    if len(HITS[key]) >= per_min:
        raise HTTPException(429, "Bahut requests, 1 minute baad try karein")
    if count:
        HITS[key].append(now)

def admin(user=Depends(auth.current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Sirf admin")
    return user

def manager(user=Depends(auth.current_user)):
    if user["role"] not in ("admin", "hr"):
        raise HTTPException(403, "Sirf admin ya HR")
    return user

@app.post("/api/login")
def login(b: Login):
    key = "login:" + b.login_id.lower()
    limit(key, 10, count=False)          # sirf galat attempts gine jate hain
    try:
        return {"token": auth.login(b.login_id, b.password)}
    except HTTPException:
        limit(key, 10)
        raise

@app.post("/api/forgot")
def forgot(b: Forgot):
    """Sirf admin: recovery key se naya password. Key ek hi baar chalti hai."""
    limit("forgot:" + b.login_id, 5)
    rows, _ = db.query("SELECT id,recovery FROM users WHERE login_id=%s AND role='admin' AND active=1", (b.login_id,))
    if not rows or not auth.check(b.recovery_key, rows[0]["recovery"]):
        raise HTTPException(400, "Admin ID ya recovery key galat hai")
    auth.set_password(rows[0]["id"], b.new_password)
    return {"recovery_key": auth.new_recovery(rows[0]["id"])}

@app.post("/api/password")
def change_password(b: Change, u=Depends(auth.current_user)):
    limit(f"pw:{u['id']}", 5)
    stored = db.query("SELECT pw FROM users WHERE id=%s", (u["id"],))[0][0]["pw"]
    if not auth.check(b.old_password, stored):
        raise HTTPException(400, "Purana password galat hai")
    auth.set_password(u["id"], b.new_password)
    return {"ok": True}

@app.get("/api/me")
def me(u=Depends(auth.current_user)):
    return u

def team(u):
    """Admin: company ke sab users. HR: sirf jinko usne add kiya."""
    sql = "SELECT id,login_id,name,title,role,active,created_by FROM users WHERE tenant_id=%s AND id<>%s"
    args = [u["tenant_id"], u["id"]]
    if u["role"] == "hr":
        sql += " AND created_by=%s AND role IN ('employee','staff')"
        args.append(u["id"])
    return db.query(sql + " ORDER BY name", args)[0]

def member(u, user_id):
    for m in team(u):
        if m["id"] == user_id:
            return m
    raise HTTPException(404, "User nahi mila")

@app.get("/api/users")
def users(u=Depends(manager)):
    grants = db.query("""SELECT g.user_id,g.doc_id FROM grants g JOIN users x ON x.id=g.user_id
                         WHERE x.tenant_id=%s""", (u["tenant_id"],))[0]
    mine = {d["id"] for d in auth.visible_docs(u)}
    return [{**m, "doc_ids": [g["doc_id"] for g in grants if g["user_id"] == m["id"] and g["doc_id"] in mine]}
            for m in team(u)]

@app.post("/api/users")
def add_user(b: NewUser, u=Depends(manager)):
    roles = ("hr", "employee", "staff") if u["role"] == "admin" else ("employee", "staff")
    if b.role not in roles:
        raise HTTPException(403, "Aap ye role add nahi kar sakte")
    login_id = f"T{u['tenant_id']}-{secrets.token_hex(3).upper()}"
    password = secrets.token_urlsafe(9)
    db.query("INSERT INTO users(tenant_id,login_id,name,title,role,pw,created_by) VALUES(%s,%s,%s,%s,%s,%s,%s)",
             (u["tenant_id"], login_id, b.name, b.title, b.role, auth.hash_pw(password), u["id"]))
    return {"login_id": login_id, "password": password}

@app.post("/api/users/{user_id}/reset")
def reset(user_id: int, u=Depends(manager)):
    m = member(u, user_id)
    password = secrets.token_urlsafe(9)
    auth.set_password(user_id, password)
    return {"login_id": m["login_id"], "password": password}

@app.post("/api/users/{user_id}/toggle")
def toggle(user_id: int, u=Depends(manager)):
    member(u, user_id)
    db.query("UPDATE users SET active=1-active, token_version=token_version+1 WHERE id=%s", (user_id,))
    return {"ok": True}

@app.put("/api/users/{user_id}/access")
def access(user_id: int, b: Access, u=Depends(manager)):
    member(u, user_id)
    mine = {d["id"] for d in auth.visible_docs(u)}   # HR sirf wahi de sakti hai jo khud dekh sakti hai
    if not set(b.doc_ids) <= mine:
        raise HTTPException(403, "In files ka access aap nahi de sakte")
    for d in mine:
        db.query("DELETE FROM grants WHERE user_id=%s AND doc_id=%s", (user_id, d))
    for d in set(b.doc_ids):
        db.query("INSERT INTO grants(user_id,doc_id) VALUES(%s,%s)", (user_id, d))
    return {"ok": True}

@app.get("/api/documents")
def documents(u=Depends(auth.current_user)):
    return auth.visible_docs(u)

@app.post("/api/documents")
def upload(file: UploadFile = File(...), everyone: bool = Form(False), u=Depends(admin)):
    try:
        return ingest.ingest(u["tenant_id"], file.filename, everyone, file.file.read(ingest.MAX_BYTES + 1))
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.post("/api/documents/{doc_id}/everyone")
def everyone_toggle(doc_id: int, u=Depends(admin)):
    db.query("UPDATE documents SET everyone=1-everyone WHERE id=%s AND tenant_id=%s", (doc_id, u["tenant_id"]))
    return {"ok": True}

@app.delete("/api/documents/{doc_id}")
def delete(doc_id: int, u=Depends(admin)):
    rows, _ = db.query("SELECT path FROM documents WHERE id=%s AND tenant_id=%s", (doc_id, u["tenant_id"]))
    if not rows:
        raise HTTPException(404, "Document nahi mila")
    db.query("DELETE FROM documents WHERE id=%s AND tenant_id=%s", (doc_id, u["tenant_id"]))
    ingest.remove(rows[0]["path"])
    db.query("UPDATE tenants SET corpus_version=corpus_version+1 WHERE id=%s", (u["tenant_id"],))
    return {"deleted": doc_id}

@app.post("/api/chat")
def chat(b: Ask, u=Depends(auth.current_user)):
    limit(f"chat:{u['id']}", 20)
    version = db.query("SELECT corpus_version v FROM tenants WHERE id=%s", (u["tenant_id"],))[0][0]["v"]
    key = (u["tenant_id"], tuple(d["id"] for d in auth.visible_docs(u)), version, " ".join(b.question.lower().split()))

    def stream():
        event = lambda d: f"data: {json.dumps(d)}\n\n"
        if key in CACHE:
            text, sources = CACHE[key]
            yield event({"token": text})
            yield event({"sources": sources, "cached": True})
            return
        hits = rag.retrieve(u, b.question)
        sources = list(dict.fromkeys(h["filename"] for h in hits))
        text = ""
        for piece in rag.answer(b.question, hits):
            text += piece
            yield event({"token": piece})
        if not text.startswith("LLM service"):
            if len(CACHE) > 500:
                CACHE.clear()
            CACHE[key] = (text, sources)
        yield event({"sources": sources, "cached": False})

    return StreamingResponse(stream(), media_type="text/event-stream")

app.mount("/", StaticFiles(directory="static", html=True))
