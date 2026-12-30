import getpass
import sqlite3
from datetime import datetime

import psycopg
import bella
from werkzeug.security import generate_password_hash


def main() -> None:
    username = input("Username admin [admin]: ").strip() or "admin"
    password = getpass.getpass("Password baru (minimal 12 karakter): ")
    confirmation = getpass.getpass("Ulangi password baru: ")

    if len(password) < 12:
        raise SystemExit("Password harus minimal 12 karakter.")
    if password != confirmation:
        raise SystemExit("Konfirmasi password tidak cocok.")

    with bella.app.app_context():
        db = bella.get_db()
        try:
            result = db.execute(
                "UPDATE admin_users SET password_hash = ?, updated_at = ? WHERE username = ?",
                (
                    generate_password_hash(password),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    username,
                ),
            )
            if result.rowcount != 1:
                raise SystemExit(f"Username admin '{username}' tidak ditemukan.")
            db.commit()
        except (sqlite3.Error, psycopg.Error):
            db.rollback()
            raise

    print("Password admin berhasil diperbarui.")


if __name__ == "__main__":
    main()
