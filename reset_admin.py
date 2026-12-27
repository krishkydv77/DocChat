
import sys, secrets
from app import db, auth

rows = db.query("SELECT id FROM users WHERE login_id=%s AND role='admin'", (sys.argv[1],))[0]
if not rows:
    sys.exit("Admin nahi mila")
password = secrets.token_urlsafe(9)
auth.set_password(rows[0]["id"], password)
print("Naya password:", password)
print("Nayi recovery key:", auth.new_recovery(rows[0]["id"]))
