import mimetypes
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env.local")

from werkzeug.security import generate_password_hash


TABLES = (
    "admin_users",
    "profile",
    "highlights",
    "skills",
    "portfolios",
    "educations",
    "messages",
)
SERIAL_TABLES = ("admin_users", "highlights", "skills", "portfolios", "educations", "messages")


def upload_asset(path: str, bella) -> str:
    if not path.startswith("uploads/"):
        return path
    if not bella.USE_BLOB_STORAGE:
        raise RuntimeError("Blob storage harus dikonfigurasi untuk memindahkan unggahan.")

    source = (bella.BASE_DIR / "static" / path).resolve()
    try:
        source.relative_to(bella.UPLOAD_FOLDER.resolve())
    except ValueError as exc:
        raise RuntimeError(f"Path unggahan tidak valid: {path}") from exc
    if not source.is_file():
        raise FileNotFoundError(f"File unggahan tidak ditemukan: {source}")

    content_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
    uploaded = bella.vercel_blob.put_blob(
        f"uploads/{source.name}",
        source.read_bytes(),
        access="public",
        content_type=content_type,
        add_random_suffix=True,
    )
    return uploaded.url


def main() -> None:
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    admin_password = os.environ.get("ADMIN_INITIAL_PASSWORD", "")
    if not database_url:
        raise SystemExit("Atur DATABASE_URL ke Neon sebelum menjalankan migrasi.")
    if len(admin_password) < 12:
        raise SystemExit("Atur ADMIN_INITIAL_PASSWORD minimal 12 karakter.")
    import bella

    if not bella.DB_PATH.is_file():
        raise SystemExit(f"Database SQLite tidak ditemukan: {bella.DB_PATH}")

    confirmation = input(
        "Migrasi akan mengganti seluruh data di PostgreSQL dengan data SQLite. "
        "Ketik MIGRATE untuk melanjutkan: "
    )
    if confirmation != "MIGRATE":
        raise SystemExit("Migrasi dibatalkan.")

    with sqlite3.connect(str(bella.DB_PATH)) as source, bella.app.app_context():
        source.row_factory = sqlite3.Row
        destination = bella.get_db()
        assets = {}
        records = {}

        for table in TABLES:
            records[table] = source.execute(f"SELECT * FROM {table}").fetchall()

        for row in records["profile"]:
            for field in ("hero_image", "cv_file"):
                value = row[field]
                if value:
                    assets[("profile", row["id"], field)] = upload_asset(value, bella)
        for row in records["portfolios"]:
            assets[("portfolios", row["id"], "image")] = upload_asset(row["image"], bella)

        for table in TABLES:
            destination.execute(f"DELETE FROM {table}")
        for table in TABLES:
            rows = records[table]
            if not rows:
                continue
            columns = rows[0].keys()
            placeholders = ", ".join("?" for _ in columns)
            column_sql = ", ".join(columns)
            insert_sql = f"INSERT INTO {table} ({column_sql}) VALUES ({placeholders})"
            values = []
            for row in rows:
                record = [row[column] for column in columns]
                for field in ("hero_image", "cv_file", "image"):
                    key = (table, row["id"], field)
                    if key in assets:
                        record[tuple(columns).index(field)] = assets[key]
                if table == "admin_users":
                    record[tuple(columns).index("password_hash")] = generate_password_hash(
                        admin_password
                    )
                values.append(tuple(record))
            destination.executemany(insert_sql, values)

        for table in SERIAL_TABLES:
            destination.execute(
                f"""
                SELECT setval(
                    pg_get_serial_sequence(?, 'id'),
                    COALESCE(MAX(id), 1),
                    COUNT(*) > 0
                )
                FROM {table}
                """,
                (table,),
            )
        destination.commit()

    print("Migrasi selesai. Gunakan ADMIN_INITIAL_PASSWORD sebagai password admin baru.")


if __name__ == "__main__":
    main()
