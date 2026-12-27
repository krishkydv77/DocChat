import os, time, hashlib, hmac, secrets, jwt
from fastapi import Header, HTTPException
from .db import query

SECRET = os.getenv("JWT_SECRET", "")
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET kam se kam 32 characters ka rakho (.env)")

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    return f"{salt}${h}"

def login(login_id, pw):
    rows, _ = query("SELECT * FROM users WHERE login_id=%s AND active=1", (login_id,))
    if not rows or not check(pw, rows[0]["pw"]):
        raise HTTPException(401, "ID ya password galat hai")
    u = rows[0]
    return jwt.encode({"sub": str(u["id"]), "v": u["token_version"], "exp": int(time.time()) + 3600}, SECRET, "HS256")

def check(secret, stored):
    return bool(stored) and hmac.compare_digest(hash_pw(secret, stored.split("$")[0]), stored)

def set_password(user_id, pw):
    """Password badalte hi purane saare tokens band."""
    query("UPDATE users SET pw=%s, token_version=token_version+1 WHERE id=%s", (hash_pw(pw), user_id))

def new_recovery(user_id):
    key = secrets.token_hex(12)
    query("UPDATE users SET recovery=%s WHERE id=%s", (hash_pw(key), user_id))
    return key

def current_user(authorization: str = Header("")):
    """Tenant aur role har request par DB se aate hain, client se kabhi nahi."""
    try:
        data = jwt.decode(authorization.removeprefix("Bearer "), SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Login required")
    rows, _ = query("""SELECT u.id,u.login_id,u.name,u.role,u.tenant_id,u.token_version,t.name tenant
        FROM users u JOIN tenants t ON t.id=u.tenant_id WHERE u.id=%s AND u.active=1""", (data["sub"],))
    if not rows or rows[0]["token_version"] != data.get("v"):
        raise HTTPException(401, "Session khatam, dobara login karein")
    return rows[0]

def visible_docs(user):
    """Admin: company ki sab files. Baaki: everyone wali ya jinka grant mila ho."""
    sql, args = "SELECT id,filename,everyone FROM documents d WHERE tenant_id=%s", [user["tenant_id"]]
    if user["role"] != "admin":
        sql += " AND (everyone=1 OR EXISTS(SELECT 1 FROM grants g WHERE g.doc_id=d.id AND g.user_id=%s))"
        args.append(user["id"])
    return query(sql + " ORDER BY filename", args)[0]
