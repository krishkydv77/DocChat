import csv, hashlib, io, os, uuid
from pathlib import Path
from docx import Document
from pypdf import PdfReader
from .db import query

TYPES = {".pdf", ".docx", ".txt", ".csv"}
MAX_BYTES = 5 * 1024 * 1024

def split(text, size=180, overlap=30):
    w = text.split()
    return [" ".join(w[i:i + size]) for i in range(0, len(w), size - overlap)]

def extract(ext, data):
    """File se chunks ki list."""
    if ext == ".pdf":
        return [c for p in PdfReader(io.BytesIO(data)).pages for c in split(p.extract_text() or "")]
    if ext == ".docx":
        d = Document(io.BytesIO(data))
        lines = [p.text for p in d.paragraphs]
        lines += [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]
        return split("\n".join(lines))
    text = data.decode("utf-8-sig", errors="replace")
    if ext == ".csv":   # har chunk mein column names saath
        rows = ["; ".join(f"{k}: {v}" for k, v in r.items()) for r in csv.DictReader(io.StringIO(text))]
        return ["\n".join(rows[i:i + 10]) for i in range(0, len(rows), 10)]
    return split(text)

def store(tenant_id, ext, data):
    key = f"tenant_{tenant_id}/{uuid.uuid4().hex}{ext}"
    if os.getenv("STORAGE", "local") == "s3":   # optional: pip install boto3
        import boto3
        boto3.client("s3").put_object(Bucket=os.environ["S3_BUCKET"], Key=key, Body=data)
        return f"s3://{os.environ['S3_BUCKET']}/{key}"
    p = Path("uploads") / key
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return str(p)

def remove(path):
    if path.startswith("s3://"):
        import boto3
        bucket, key = path[5:].split("/", 1)
        boto3.client("s3").delete_object(Bucket=bucket, Key=key)
    else:
        Path(path).unlink(missing_ok=True)

def ingest(tenant_id, filename, everyone, data):
    ext = Path(filename).suffix.lower()
    if ext not in TYPES or len(data) > MAX_BYTES:
        raise ValueError("Sirf PDF/DOCX/TXT/CSV (max 5 MB)")
    sha = hashlib.sha256(data).hexdigest()
    if query("SELECT id FROM documents WHERE tenant_id=%s AND sha=%s", (tenant_id, sha))[0]:
        raise ValueError("Ye file pehle se uploaded hai")
    try:
        chunks = [c for c in extract(ext, data) if c.strip()]
    except Exception:
        raise ValueError("File padh nahi paye (corrupt?)")
    if not chunks:
        raise ValueError("File mein text nahi mila (scanned PDF supported nahi)")
    _, doc = query("INSERT INTO documents(tenant_id,filename,everyone,path,sha) VALUES(%s,%s,%s,%s,%s)",
                   (tenant_id, Path(filename).name, int(everyone), store(tenant_id, ext, data), sha))
    for c in chunks:
        query("INSERT INTO chunks(tenant_id,doc_id,body) VALUES(%s,%s,%s)", (tenant_id, doc, c))
    query("UPDATE tenants SET corpus_version=corpus_version+1 WHERE id=%s", (tenant_id,))
    return {"id": doc, "chunks": len(chunks)}
