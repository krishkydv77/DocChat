import json, os
os.environ["GROQ_API_KEY"] = ""          # tests bina internet ke
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)

def head(email, pw="Pass@123"):
    r = c.post("/api/login", json={"login_id": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}

def ask(email, q):
    r = c.post("/api/chat", json={"question": q}, headers=head(email))
    ev = [json.loads(x[6:]) for x in r.text.split("\n\n") if x]
    return "".join(e.get("token", "") for e in ev), ev[-1]

def names(email):
    return {d["filename"] for d in c.get("/api/documents", headers=head(email)).json()}

def test_auth():
    assert c.get("/api/documents").status_code == 401
    assert c.post("/api/login", json={"login_id": "admin@acme.com", "password": "x"}).status_code == 401

def test_every_format_is_searchable():
    for user, q, expect in [("admin@acme.com", "annual leave days", "24 days"),
                            ("admin@acme.com", "Manager salary", "1800000"),
                            ("admin@techno.com", "what is ERR_4012", "expired"),
                            ("admin@techno.com", "pull request approvals", "2 approvals"),
                            ("admin@finserv.com", "total revenue", "480"),
                            ("admin@finserv.com", "Q4 profit_crore", "19")]:
        assert expect in ask(user, q)[0], q

def test_tenant_isolation():
    for user, q in [("admin@techno.com", "Manager salary"), ("admin@finserv.com", "ERR_4012"),
                    ("admin@acme.com", "dividend per share")]:
        text, last = ask(user, q)
        assert "nahi mili" in text and last["sources"] == [], (user, q, text)
    assert not names("admin@acme.com") & names("admin@techno.com")

def test_role_access():
    assert "salary_structure_hr.csv" not in names("employee@acme.com")
    assert "1800000" not in ask("employee@acme.com", "Manager salary")[0]

def test_cache_is_scoped():
    ask("admin@acme.com", "maternity leave weeks")
    assert ask("admin@acme.com", "maternity leave weeks")[1]["cached"]
    assert not ask("employee@acme.com", "maternity leave weeks")[1]["cached"]

def test_upload_delete_and_cross_tenant_delete():
    a, b = head("admin@acme.com"), head("admin@techno.com")
    f = {"file": ("zz.txt", b"The parking code is zebra42.")}
    r = c.post("/api/documents", files=f, data={"everyone": "true"}, headers=a)
    assert r.status_code == 200, r.text
    doc = r.json()["id"]
    assert "zebra42" in ask("employee@acme.com", "parking code")[0]
    assert c.delete(f"/api/documents/{doc}", headers=b).status_code == 404
    assert c.delete(f"/api/documents/{doc}", headers=a).status_code == 200
    assert "zebra42" not in ask("employee@acme.com", "parking code")[0]

def test_employee_cannot_upload_and_bad_type():
    f = {"file": ("x.txt", b"hello")}
    assert c.post("/api/documents", files=f, headers=head("employee@acme.com")).status_code == 403
    f = {"file": ("x.exe", b"hello")}
    assert c.post("/api/documents", files=f, headers=head("admin@acme.com")).status_code == 400

def add(by, role):
    r = c.post("/api/users", json={"name": "Ravi", "title": "ML Engineer", "role": role}, headers=head(by))
    return r.status_code, r.json()

def find(by, login_id):
    return next((u for u in c.get("/api/users", headers=head(by)).json() if u["login_id"] == login_id), None)

def test_user_roles_and_scope():
    assert add("employee@acme.com", "employee")[0] == 403
    assert add("hr@acme.com", "hr")[0] == 403 and add("hr@acme.com", "admin")[0] == 403
    code, mine = add("hr@acme.com", "employee")
    assert code == 200
    head(mine["login_id"], mine["password"])
    by_admin = add("admin@acme.com", "hr")[1]
    assert find("admin@acme.com", mine["login_id"]) and find("hr@acme.com", mine["login_id"])
    assert not find("hr@acme.com", by_admin["login_id"])
    assert not find(by_admin["login_id"] and "admin@techno.com", mine["login_id"])

def test_file_access_grant_revoke_and_block():
    _, new = add("hr@acme.com", "staff")
    uid = find("hr@acme.com", new["login_id"])["id"]
    h = head(new["login_id"], new["password"])
    salary = next(d["id"] for d in c.get("/api/documents", headers=head("admin@acme.com")).json() if "salary" in d["filename"])
    def sees():
        return any(d["id"] == salary for d in c.get("/api/documents", headers=h).json())
    def put(by, ids):
        return c.put(f"/api/users/{uid}/access", json={"doc_ids": ids}, headers=head(by)).status_code
    assert not sees()
    assert put("admin@techno.com", [salary]) == 404
    assert put("hr@acme.com", [salary]) == 200 and sees()
    assert put("hr@acme.com", []) == 200 and not sees()
    assert c.post(f"/api/users/{uid}/toggle", headers=head("hr@acme.com")).status_code == 200
    assert c.get("/api/me", headers=h).status_code == 401

def test_hr_cannot_grant_what_she_cannot_see():
    foreign = c.get("/api/documents", headers=head("admin@techno.com")).json()[0]["id"]
    uid = find("hr@acme.com", "employee@acme.com")["id"]
    r = c.put(f"/api/users/{uid}/access", json={"doc_ids": [foreign]}, headers=head("hr@acme.com"))
    assert r.status_code == 403

def test_admin_forgot_password():
    from app import auth, db
    uid = db.query("SELECT id FROM users WHERE login_id='admin@finserv.com'")[0][0]["id"]
    key, old = auth.new_recovery(uid), head("admin@finserv.com")
    body = {"login_id": "admin@finserv.com", "recovery_key": key, "new_password": "NewPass@123"}
    assert c.post("/api/forgot", json=body).status_code == 200
    assert c.post("/api/forgot", json=body).status_code == 400
    assert c.get("/api/me", headers=old).status_code == 401
    head("admin@finserv.com", "NewPass@123")
    auth.set_password(uid, "Pass@123")
