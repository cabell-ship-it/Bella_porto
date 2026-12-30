import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash

DB = Path(__file__).parent / "portfolio.db"
username = "admin"
new_password = "bella123"

conn = sqlite3.connect(DB)
cur = conn.cursor()
cur.execute("SELECT username FROM admin_users")
print("User yang ada:", cur.fetchall())
cur.execute("UPDATE admin_users SET password_hash=? WHERE username=?", (generate_password_hash(new_password), username))
conn.commit()
print(f"Password untuk {username} udah diganti!")
conn.close()