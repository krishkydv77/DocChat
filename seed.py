
import sys
from pathlib import Path
from app import db, auth, ingest

if "--reset" in sys.argv:
    for t in ("grants", "chunks", "documents", "users", "tenants"):
        db.query(f"DROP TABLE IF EXISTS {t}")
db.init()
for name, slug in [("Company A - Acme HR", "acme"), ("Company B - Techno", "techno"), ("Company C - FinServ", "finserv")]:
    if db.query("SELECT id FROM tenants WHERE name=%s", (name,))[0]:
        print("skip", name, "(pehle se hai)")
        continue
    tid = db.query("INSERT INTO tenants(name) VALUES(%s)", (name,))[1]
    ids = {}
    for role in ("admin", "hr", "employee"):
        ids[role] = db.query("INSERT INTO users(tenant_id,login_id,name,title,role,pw,created_by) VALUES(%s,%s,%s,%s,%s,%s,%s)",
            (tid, f"{role}@{slug}.com", f"{slug} {role}", "", role, auth.hash_pw("Pass@123"),
             ids.get("hr") if role == "employee" else ids.get("admin")))[1]
    for f in sorted(Path("sample_docs", slug).iterdir()):
        secret = "_hr" in f.stem
        doc = ingest.ingest(tid, f.name, not secret, f.read_bytes())["id"]
        if secret:
            db.query("INSERT INTO grants(user_id,doc_id) VALUES(%s,%s)", (ids["hr"], doc))
    print(f"{name}: admin@{slug}.com RECOVERY KEY = {auth.new_recovery(ids['admin'])}")
print("Done. Demo password: Pass@123")
