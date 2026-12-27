import os, pymysql
from dotenv import load_dotenv
load_dotenv()

SCHEMA = [
 """CREATE TABLE IF NOT EXISTS tenants(id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) UNIQUE, corpus_version INT DEFAULT 1)""",
 """CREATE TABLE IF NOT EXISTS users(id INT AUTO_INCREMENT PRIMARY KEY, tenant_id INT NOT NULL,
    login_id VARCHAR(190) UNIQUE, name VARCHAR(100), title VARCHAR(100), role VARCHAR(20),
    pw VARCHAR(200), recovery VARCHAR(200), token_version INT DEFAULT 0, active TINYINT DEFAULT 1,
    created_by INT NULL, FOREIGN KEY(tenant_id) REFERENCES tenants(id))""",
 """CREATE TABLE IF NOT EXISTS documents(id INT AUTO_INCREMENT PRIMARY KEY, tenant_id INT NOT NULL,
    filename VARCHAR(255), everyone TINYINT DEFAULT 0, path VARCHAR(500), sha CHAR(64),
    UNIQUE(tenant_id, sha), FOREIGN KEY(tenant_id) REFERENCES tenants(id))""",
 """CREATE TABLE IF NOT EXISTS grants(user_id INT, doc_id INT, PRIMARY KEY(user_id, doc_id),
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(doc_id) REFERENCES documents(id) ON DELETE CASCADE)""",
 """CREATE TABLE IF NOT EXISTS chunks(id INT AUTO_INCREMENT PRIMARY KEY, tenant_id INT NOT NULL,
    doc_id INT NOT NULL, body MEDIUMTEXT, INDEX(tenant_id),
    FOREIGN KEY(doc_id) REFERENCES documents(id) ON DELETE CASCADE)""",
]

def query(sql, args=()):
    """Ek query, ek connection. Returns (rows, lastrowid)."""
    con = pymysql.connect(host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", 3306)), user=os.getenv("MYSQL_USER", "rag"),
        password=os.getenv("MYSQL_PASSWORD", "rag123"), database=os.getenv("MYSQL_DB", "ragdb"),
        charset="utf8mb4", autocommit=True, cursorclass=pymysql.cursors.DictCursor)
    try:
        with con.cursor() as c:
            c.execute(sql, args)
            return c.fetchall(), c.lastrowid
    finally:
        con.close()

def init():
    for s in SCHEMA:
        query(s)
