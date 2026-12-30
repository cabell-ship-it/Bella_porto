import os
import secrets
import sqlite3
import uuid
from datetime import datetime
from functools import wraps
from io import BytesIO
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
import psycopg
from vercel.blob import sync as vercel_blob
from waitress import serve
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "portfolio.db"
SECRET_KEY_PATH = BASE_DIR / ".secret_key"
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
IS_VERCEL = os.environ.get("VERCEL") == "1"
USE_BLOB_STORAGE = IS_VERCEL or bool(
    os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID")
)
STATIC_FOLDER = BASE_DIR / "public" / "static" if IS_VERCEL else BASE_DIR / "static"

if not IS_VERCEL:
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "webp", "gif"}
ALLOWED_CV_EXT = {"pdf", "doc", "docx"}

ICON_CHOICES = [
    ("star", "Bintang"),
    ("users", "Tim / Kolaboratif"),
    ("trending-up", "Grafik Naik"),
    ("laptop", "Laptop / Office"),
    ("palette", "Palet / Desain"),
    ("camera", "Kamera / Fotografi"),
    ("message", "Pesan / Komunikasi"),
    ("lightbulb", "Ide / Pemecahan Masalah"),
    ("heart", "Hati"),
    ("sparkles", "Kilau / Kreatif"),
    ("book", "Buku / Belajar"),
    ("award", "Penghargaan"),
    ("globe", "Global / Web"),
    ("pen", "Menulis / Konten"),
]


def load_or_create_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    if IS_VERCEL:
        raise RuntimeError("SECRET_KEY harus diatur sebagai environment variable Vercel.")
    if SECRET_KEY_PATH.exists():
        return SECRET_KEY_PATH.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    SECRET_KEY_PATH.write_text(key, encoding="utf-8")
    return key


app = Flask(__name__, static_folder=str(STATIC_FOLDER), static_url_path="/static")
app.config["SECRET_KEY"] = load_or_create_secret_key()
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024 if IS_VERCEL else 10 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_VERCEL or os.environ.get("COOKIE_SECURE") == "1"


# ---------------------------------------------------------------------------
# Database Helpers & Initialization
# ---------------------------------------------------------------------------
class HybridRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def postgres_row_factory(cursor):
    columns = [column.name for column in cursor.description]
    return lambda values: HybridRow(zip(columns, values))


class PostgresCursor:
    def __init__(self, connection):
        self.connection = connection
        self.cursor = connection.connection.cursor()

    def execute(self, query: str, parameters=()):
        self.cursor.execute(query.replace("?", "%s"), parameters)
        return self

    def executemany(self, query: str, parameters):
        self.cursor.executemany(query.replace("?", "%s"), parameters)
        return self

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()


class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query: str, parameters=()):
        cursor = self.connection.cursor()
        cursor.execute(query.replace("?", "%s"), parameters)
        return cursor

    def executemany(self, query: str, parameters):
        cursor = self.connection.cursor()
        cursor.executemany(query.replace("?", "%s"), parameters)
        return cursor

    def cursor(self):
        return PostgresCursor(self)

    def executescript(self, script: str):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def open_db():
    if DATABASE_URL:
        return PostgresConnection(
            psycopg.connect(DATABASE_URL, row_factory=postgres_row_factory)
        )
    if IS_VERCEL:
        raise RuntimeError("DATABASE_URL harus diatur untuk deployment Vercel.")
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def get_db() -> Any:
    if "db" not in g:
        g.db = open_db()
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = open_db()
    cur = conn.cursor()

    schema = """
        CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS profile (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            brand_name TEXT NOT NULL,
            greeting TEXT NOT NULL,
            name TEXT NOT NULL,
            tagline TEXT NOT NULL,
            hero_bio TEXT NOT NULL,
            about_badge TEXT NOT NULL,
            about_title TEXT NOT NULL,
            about_bio TEXT NOT NULL,
            birth_place_date TEXT NOT NULL,
            university TEXT NOT NULL,
            email TEXT NOT NULL,
            quote TEXT NOT NULL,
            contact_subtitle TEXT NOT NULL,
            instagram_url TEXT DEFAULT '',
            whatsapp_url TEXT DEFAULT '',
            linkedin_url TEXT DEFAULT '',
            hero_image TEXT NOT NULL,
            cv_file TEXT DEFAULT '',
            footer_text TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS highlights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            icon TEXT NOT NULL DEFAULT 'star',
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            icon TEXT NOT NULL DEFAULT 'sparkles',
            level TEXT DEFAULT 'Mahir',
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS portfolios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            tools TEXT DEFAULT '',
            year TEXT DEFAULT '2025',
            image TEXT NOT NULL,
            project_url TEXT DEFAULT '',
            is_featured INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS educations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            institution TEXT NOT NULL,
            degree TEXT DEFAULT '',
            period TEXT NOT NULL,
            description TEXT DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_name TEXT NOT NULL,
            sender_email TEXT NOT NULL,
            body TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """
    if DATABASE_URL:
        postgres_schema = schema.replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"
        )
        conn.executescript(postgres_schema)
    else:
        cur.executescript(schema)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Seed admin user if empty, and replace the old publicly known default password.
    admin_users = cur.execute("SELECT id, username, password_hash FROM admin_users").fetchall()
    if not admin_users:
        initial_password = os.environ.get("ADMIN_INITIAL_PASSWORD")
        generated_password = not initial_password
        if generated_password and IS_VERCEL:
            raise RuntimeError("ADMIN_INITIAL_PASSWORD harus diatur untuk deployment Vercel.")
        if generated_password:
            initial_password = secrets.token_urlsafe(18)
        elif len(initial_password) < 12:
            raise RuntimeError("ADMIN_INITIAL_PASSWORD harus minimal 12 karakter.")
        cur.execute(
            "INSERT INTO admin_users (username, password_hash, updated_at) VALUES (?, ?, ?)",
            ("admin", generate_password_hash(initial_password), now),
        )
        if generated_password:
            app.logger.warning(
                "Kredensial awal admin: username=admin password=%s. "
                "Ganti password setelah login pertama.",
                initial_password,
            )
    else:
        for admin_user in admin_users:
            if check_password_hash(admin_user["password_hash"], "bella2025"):
                initial_password = os.environ.get("ADMIN_INITIAL_PASSWORD")
                generated_password = not initial_password
                if generated_password and IS_VERCEL:
                    raise RuntimeError(
                        "ADMIN_INITIAL_PASSWORD harus diatur untuk mengganti password admin bawaan."
                    )
                if generated_password:
                    initial_password = secrets.token_urlsafe(18)
                elif len(initial_password) < 12:
                    raise RuntimeError("ADMIN_INITIAL_PASSWORD harus minimal 12 karakter.")
                cur.execute(
                    "UPDATE admin_users SET password_hash = ?, updated_at = ? WHERE id = ?",
                    (generate_password_hash(initial_password), now, admin_user["id"]),
                )
                if generated_password:
                    app.logger.warning(
                        "Password admin bawaan telah diganti. Kredensial awal: "
                        "username=%s password=%s. Ganti password setelah login.",
                        admin_user["username"],
                        initial_password,
                    )
                else:
                    app.logger.warning(
                        "Password admin bawaan telah diganti memakai ADMIN_INITIAL_PASSWORD."
                    )

    # Seed profile if empty
    if cur.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO profile (
                id, brand_name, greeting, name, tagline, hero_bio,
                about_badge, about_title, about_bio,
                birth_place_date, university, email,
                quote, contact_subtitle,
                instagram_url, whatsapp_url, linkedin_url,
                hero_image, cv_file, footer_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "Cahaya Bella",
                "Halo, Saya",
                "Cahaya Bella",
                "Mahasiswa | Kreatif | Siap Berkembang",
                "Selamat datang di portofolio saya! Saya adalah pribadi yang penuh semangat, selalu belajar dan berusaha memberikan yang terbaik.",
                "Tentang Saya",
                "Siapa Saya?",
                "Saya adalah mahasiswa di Universitas Awal Bros Pekanbaru, Riau, yang memiliki ketertarikan di bidang pendidikan, teknologi, dan pengembangan diri. Saya senang berorganisasi, bekerja dalam tim, serta terus belajar hal baru.",
                "Bagan Siapi Api, 30 Desember 2007",
                "Universitas Awal Bros Pekanbaru, Riau",
                "cahayabella@email.com",
                "Terus belajar, berkembang, dan meraih masa depan yang lebih baik.",
                "Mari terhubung dan berdiskusi lebih lanjut!",
                "https://instagram.com/",
                "https://wa.me/6281234567890",
                "https://linkedin.com/",
                "img/bella_hero.png",
                "",
                "© 2025 Cahaya Bella. Semua hak dilindungi.",
            ),
        )

    # Seed highlights
    if cur.execute("SELECT COUNT(*) FROM highlights").fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO highlights (label, icon, sort_order) VALUES (?, ?, ?)",
            [
                ("Kreatif", "star", 1),
                ("Kolaboratif", "users", 2),
                ("Pantang Menyerah", "trending-up", 3),
            ],
        )

    # Seed skills
    if cur.execute("SELECT COUNT(*) FROM skills").fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO skills (name, icon, level, sort_order) VALUES (?, ?, ?, ?)",
            [
                ("Microsoft Office", "laptop", "Mahir", 1),
                ("Desain Grafis", "palette", "Menengah", 2),
                ("Fotografi", "camera", "Menengah", 3),
                ("Komunikasi", "message", "Mahir", 4),
                ("Kerja Tim", "users", "Mahir", 5),
                ("Pemecahan Masalah", "lightbulb", "Baik", 6),
            ],
        )

    # Seed portfolio items matching mockup
    if cur.execute("SELECT COUNT(*) FROM portfolios").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO portfolios
            (title, category, description, tools, year, image, project_url, is_featured, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "Desain Poster Edukasi",
                    "Desain Grafis",
                    "Rangkaian desain poster edukasi bertema pastel yang komunikatif dan ramah dibaca untuk kebutuhan kampanye kampus serta media sosial. Mengutamakan tipografi yang rapi, hierarki visual yang jelas, dan kombinasi warna yang lembut.",
                    "Canva, Figma, Tipografi",
                    "2025",
                    "img/portfolio_poster.jpg",
                    "",
                    1,
                    1,
                ),
                (
                    "Presentasi Kreatif",
                    "Presentasi",
                    "Template dan materi presentasi perkuliahan bertema 'Dream Big' dengan tata letak visual yang bersih, infografis sederhana, dan alur penyampaian yang menarik agar audiens lebih fokus memahami topik.",
                    "PowerPoint, Canva",
                    "2025",
                    "img/portfolio_presentasi.jpg",
                    "",
                    1,
                    2,
                ),
                (
                    "Fotografi Moment",
                    "Fotografi",
                    "Koleksi dokumentasi fotografi bertema keseharian, kegiatan organisasi kampus, dan flatlay estetis bernuansa hangat dan pastel. Memfokuskan pada pencahayaan alami dan komposisi yang bercerita.",
                    "Kamera Digital, Lightroom",
                    "2025",
                    "img/portfolio_fotografi.jpg",
                    "",
                    1,
                    3,
                ),
            ],
        )

    # Seed educations
    if cur.execute("SELECT COUNT(*) FROM educations").fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO educations (institution, degree, period, description, sort_order)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "Universitas Awal Bros Pekanbaru, Riau",
                "Mahasiswa Aktif",
                "2025 – Sekarang",
                "Aktif mengembangkan pengetahuan di bidang pendidikan, teknologi, serta kegiatan organisasi kemahasiswaan.",
                1,
            ),
        )

    # Seed sample welcome message so admin inbox immediately demonstrates UI
    if cur.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO messages (sender_name, sender_email, body, is_read, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "Dina Rahmawati",
                "dina.rahma@contoh.id",
                "Halo Cahaya Bella! Portofoliomu sangat menarik dan rapi. Apakah tertarik berkolaborasi untuk proyek desain poster acara seminar kampus bulan depan?",
                0,
                now,
            ),
        )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Security & Helper Utilities
# ---------------------------------------------------------------------------
def get_csrf_token() -> str:
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(24)
    return session["_csrf_token"]


def verify_csrf():
    token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not token or token != session.get("_csrf_token"):
        abort(400, description="Token keamanan tidak valid. Silakan muat ulang halaman.")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            flash("Silakan masuk terlebih dahulu untuk mengakses halaman admin.", "warning")
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)

    return wrapper


def allowed_file(filename: str, allowed_set: set) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_set


def save_uploaded_file(file_storage, allowed_set: set, prefix: str = "file") -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename, allowed_set):
        return None
    ext = secure_filename(file_storage.filename).rsplit(".", 1)[1].lower()
    new_name = f"{prefix}_{uuid.uuid4().hex[:12]}.{ext}"
    if USE_BLOB_STORAGE:
        uploaded = vercel_blob.put_blob(
            f"uploads/{new_name}",
            file_storage.stream.read(),
            access="public",
            content_type=file_storage.mimetype or "application/octet-stream",
        )
        return uploaded.url
    dest = UPLOAD_FOLDER / new_name
    file_storage.save(str(dest))
    return f"uploads/{new_name}"


def remove_old_upload(relative_path: str):
    """Safely remove previously uploaded file inside static/uploads."""
    if not relative_path:
        return
    if relative_path.startswith("https://") and USE_BLOB_STORAGE:
        vercel_blob.delete_blob(relative_path)
        return
    if not relative_path.startswith("uploads/"):
        return
    target = (BASE_DIR / "static" / relative_path).resolve()
    try:
        target.relative_to(UPLOAD_FOLDER.resolve())
    except ValueError:
        return
    if target.exists() and target.is_file():
        target.unlink()


def asset_url(path: str) -> str:
    if path.startswith("https://"):
        return path
    return url_for("static", filename=path)


@app.context_processor
def inject_globals():
    unread_count = 0
    brand_name = "Cahaya Bella"
    try:
        db = get_db()
        row = db.execute("SELECT COUNT(*) AS cnt FROM messages WHERE is_read = 0").fetchone()
        unread_count = row["cnt"] if row else 0
        prow = db.execute("SELECT brand_name FROM profile WHERE id = 1").fetchone()
        if prow:
            brand_name = prow["brand_name"]
    except (sqlite3.Error, psycopg.Error):
        pass
    return {
        "csrf_token": get_csrf_token,
        "asset_url": asset_url,
        "unread_messages_count": unread_count,
        "site_brand": brand_name,
        "icon_choices": ICON_CHOICES,
    }


def fetch_portfolio_bundle():
    db = get_db()
    profile = db.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    highlights = db.execute("SELECT * FROM highlights ORDER BY sort_order ASC, id ASC").fetchall()
    skills = db.execute("SELECT * FROM skills ORDER BY sort_order ASC, id ASC").fetchall()
    portfolios = db.execute("SELECT * FROM portfolios ORDER BY sort_order ASC, id ASC").fetchall()
    educations = db.execute("SELECT * FROM educations ORDER BY sort_order ASC, id ASC").fetchall()
    return profile, highlights, skills, portfolios, educations


# ---------------------------------------------------------------------------
# Public Routes
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    profile, highlights, skills, portfolios, educations = fetch_portfolio_bundle()
    return render_template(
        "index.html",
        profile=profile,
        highlights=highlights,
        skills=skills,
        portfolios=portfolios,
        educations=educations,
    )


@app.route("/cv")
def cv_preview():
    profile, highlights, skills, portfolios, educations = fetch_portfolio_bundle()
    return render_template(
        "cv.html",
        profile=profile,
        highlights=highlights,
        skills=skills,
        portfolios=portfolios,
        educations=educations,
    )


@app.route("/cv/download")
def download_cv():
    db = get_db()
    profile = db.execute("SELECT cv_file FROM profile WHERE id = 1").fetchone()
    if profile and profile["cv_file"]:
        rel = profile["cv_file"]
        if rel.startswith("https://") and USE_BLOB_STORAGE:
            blob = vercel_blob.get_blob(rel, access="public")
            return send_file(
                BytesIO(blob.body),
                as_attachment=True,
                download_name=f"CV_Cahaya_Bella{Path(rel.split('?', 1)[0]).suffix or '.pdf'}",
                mimetype=blob.metadata.content_type or "application/octet-stream",
            )
        full_path = (BASE_DIR / "static" / rel).resolve()
        try:
            full_path.relative_to(UPLOAD_FOLDER.resolve())
            if full_path.exists():
                return send_from_directory(
                    str(full_path.parent),
                    full_path.name,
                    as_attachment=True,
                    download_name=f"CV_Cahaya_Bella{full_path.suffix}",
                )
        except ValueError:
            pass
    # Graceful fallback: open a beautifully formatted printable CV page
    return redirect(url_for("cv_preview"))


@app.route("/contact", methods=["POST"])
def contact():
    verify_csrf()
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json

    if request.is_json:
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip()
        body = (data.get("message") or "").strip()
    else:
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        body = (request.form.get("message") or "").strip()

    if not name or not email or not body:
        msg = "Mohon lengkapi nama, email, dan pesan Anda."
        if is_ajax:
            return jsonify({"ok": False, "message": msg}), 400
        flash(msg, "error")
        return redirect(url_for("home") + "#kontak")

    if "@" not in email or len(email) > 120:
        msg = "Mohon masukkan alamat email yang valid."
        if is_ajax:
            return jsonify({"ok": False, "message": msg}), 400
        flash(msg, "error")
        return redirect(url_for("home") + "#kontak")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db = get_db()
    db.execute(
        "INSERT INTO messages (sender_name, sender_email, body, is_read, created_at) VALUES (?, ?, ?, 0, ?)",
        (name[:100], email[:120], body[:2000], now),
    )
    db.commit()

    success_msg = "Terima kasih! Pesan Anda berhasil dikirim. 🌸"
    if is_ajax:
        return jsonify({"ok": True, "message": success_msg})
    flash(success_msg, "success")
    return redirect(url_for("home") + "#kontak")


# ---------------------------------------------------------------------------
# Admin Auth Routes
# ---------------------------------------------------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_id"):
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        verify_csrf()
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        db = get_db()
        user = db.execute("SELECT * FROM admin_users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["admin_id"] = user["id"]
            session["admin_username"] = user["username"]
            flash("Selamat datang kembali di Panel Admin! 🌸", "success")
            return redirect(url_for("admin_dashboard"))
        flash("Username atau password salah. Silakan coba lagi.", "error")

    return render_template("admin/login.html")


@app.route("/admin/logout", methods=["POST"])
@login_required
def admin_logout():
    verify_csrf()
    session.clear()
    flash("Anda telah keluar dari panel admin.", "info")
    return redirect(url_for("admin_login"))


# ---------------------------------------------------------------------------
# Admin Dashboard & CRUD Routes
# ---------------------------------------------------------------------------
@app.route("/admin")
@login_required
def admin_dashboard():
    db = get_db()
    stats = {
        "portfolios": db.execute("SELECT COUNT(*) FROM portfolios").fetchone()[0],
        "skills": db.execute("SELECT COUNT(*) FROM skills").fetchone()[0],
        "educations": db.execute("SELECT COUNT(*) FROM educations").fetchone()[0],
        "unread_messages": db.execute("SELECT COUNT(*) FROM messages WHERE is_read = 0").fetchone()[0],
        "total_messages": db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
    }
    recent_messages = db.execute(
        "SELECT * FROM messages ORDER BY is_read ASC, id DESC LIMIT 4"
    ).fetchall()
    recent_portfolios = db.execute(
        "SELECT * FROM portfolios ORDER BY sort_order ASC, id DESC LIMIT 4"
    ).fetchall()
    profile = db.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    return render_template(
        "admin/dashboard.html",
        active_page="dashboard",
        stats=stats,
        recent_messages=recent_messages,
        recent_portfolios=recent_portfolios,
        profile=profile,
    )


@app.route("/admin/profile", methods=["GET", "POST"])
@login_required
def admin_profile():
    db = get_db()
    profile = db.execute("SELECT * FROM profile WHERE id = 1").fetchone()

    if request.method == "POST":
        verify_csrf()
        fields = [
            "brand_name",
            "greeting",
            "name",
            "tagline",
            "hero_bio",
            "about_badge",
            "about_title",
            "about_bio",
            "birth_place_date",
            "university",
            "email",
            "quote",
            "contact_subtitle",
            "instagram_url",
            "whatsapp_url",
            "linkedin_url",
            "footer_text",
        ]
        values = {f: (request.form.get(f) or "").strip() for f in fields}

        hero_image = profile["hero_image"]
        if "hero_image" in request.files and request.files["hero_image"].filename:
            uploaded = save_uploaded_file(request.files["hero_image"], ALLOWED_IMAGE_EXT, prefix="hero")
            if uploaded:
                remove_old_upload(hero_image)
                hero_image = uploaded
            else:
                flash("Format foto hero tidak didukung (gunakan PNG, JPG, JPEG, atau WebP).", "error")
                return redirect(url_for("admin_profile"))

        cv_file = profile["cv_file"]
        if request.form.get("remove_cv") == "1" and cv_file:
            remove_old_upload(cv_file)
            cv_file = ""
        elif "cv_file" in request.files and request.files["cv_file"].filename:
            uploaded_cv = save_uploaded_file(request.files["cv_file"], ALLOWED_CV_EXT, prefix="cv")
            if uploaded_cv:
                remove_old_upload(cv_file)
                cv_file = uploaded_cv
            else:
                flash("Format CV harus berupa PDF, DOC, atau DOCX.", "error")
                return redirect(url_for("admin_profile"))

        db.execute(
            """
            UPDATE profile SET
                brand_name = ?, greeting = ?, name = ?, tagline = ?, hero_bio = ?,
                about_badge = ?, about_title = ?, about_bio = ?,
                birth_place_date = ?, university = ?, email = ?,
                quote = ?, contact_subtitle = ?,
                instagram_url = ?, whatsapp_url = ?, linkedin_url = ?,
                hero_image = ?, cv_file = ?, footer_text = ?
            WHERE id = 1
            """,
            (
                values["brand_name"] or profile["brand_name"],
                values["greeting"] or profile["greeting"],
                values["name"] or profile["name"],
                values["tagline"],
                values["hero_bio"],
                values["about_badge"] or "Tentang Saya",
                values["about_title"] or "Siapa Saya?",
                values["about_bio"],
                values["birth_place_date"],
                values["university"],
                values["email"],
                values["quote"],
                values["contact_subtitle"],
                values["instagram_url"],
                values["whatsapp_url"],
                values["linkedin_url"],
                hero_image,
                cv_file,
                values["footer_text"] or profile["footer_text"],
            ),
        )

        # Update 3 highlights cards
        h_ids = request.form.getlist("highlight_id")
        h_labels = request.form.getlist("highlight_label")
        h_icons = request.form.getlist("highlight_icon")
        for idx, (hid, hlabel, hicon) in enumerate(zip(h_ids, h_labels, h_icons), start=1):
            clean_label = hlabel.strip()
            if clean_label and hid.isdigit():
                db.execute(
                    "UPDATE highlights SET label = ?, icon = ?, sort_order = ? WHERE id = ?",
                    (clean_label, hicon.strip() or "star", idx, int(hid)),
                )

        db.commit()
        flash("Profil & konten beranda berhasil diperbarui! ✨", "success")
        return redirect(url_for("admin_profile"))

    highlights = db.execute("SELECT * FROM highlights ORDER BY sort_order ASC, id ASC").fetchall()
    return render_template(
        "admin/profile.html",
        active_page="profile",
        profile=profile,
        highlights=highlights,
    )


@app.route("/admin/portfolios")
@login_required
def admin_portfolios():
    db = get_db()
    items = db.execute("SELECT * FROM portfolios ORDER BY sort_order ASC, id DESC").fetchall()
    return render_template("admin/portfolios.html", active_page="portfolios", items=items)


@app.route("/admin/portfolios/save", methods=["POST"])
@login_required
def admin_portfolio_save():
    verify_csrf()
    db = get_db()
    item_id = request.form.get("id", "").strip()
    title = (request.form.get("title") or "").strip()
    category = (request.form.get("category") or "").strip()
    description = (request.form.get("description") or "").strip()
    tools = (request.form.get("tools") or "").strip()
    year = (request.form.get("year") or "2025").strip()
    project_url = (request.form.get("project_url") or "").strip()
    sort_order = int(request.form.get("sort_order") or 0)
    is_featured = 1 if request.form.get("is_featured") == "1" else 0

    if not title or not category:
        flash("Judul karya dan kategori wajib diisi.", "error")
        return redirect(url_for("admin_portfolios"))

    uploaded_img = None
    if "image" in request.files and request.files["image"].filename:
        uploaded_img = save_uploaded_file(request.files["image"], ALLOWED_IMAGE_EXT, prefix="karya")
        if not uploaded_img:
            flash("Format gambar tidak didukung (gunakan PNG, JPG, JPEG, WebP, atau GIF).", "error")
            return redirect(url_for("admin_portfolios"))

    if item_id.isdigit():
        existing = db.execute("SELECT * FROM portfolios WHERE id = ?", (int(item_id),)).fetchone()
        if not existing:
            abort(404)
        final_image = existing["image"]
        if uploaded_img:
            remove_old_upload(existing["image"])
            final_image = uploaded_img
        db.execute(
            """
            UPDATE portfolios
            SET title=?, category=?, description=?, tools=?, year=?, image=?, project_url=?, is_featured=?, sort_order=?
            WHERE id=?
            """,
            (title, category, description, tools, year, final_image, project_url, is_featured, sort_order, int(item_id)),
        )
        flash(f"Karya '{title}' berhasil diperbarui.", "success")
    else:
        final_image = uploaded_img or "img/portfolio_poster.jpg"
        db.execute(
            """
            INSERT INTO portfolios (title, category, description, tools, year, image, project_url, is_featured, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (title, category, description, tools, year, final_image, project_url, is_featured, sort_order),
        )
        flash(f"Karya baru '{title}' berhasil ditambahkan! 🌸", "success")

    db.commit()
    return redirect(url_for("admin_portfolios"))


@app.route("/admin/portfolios/delete/<int:item_id>", methods=["POST"])
@login_required
def admin_portfolio_delete(item_id: int):
    verify_csrf()
    db = get_db()
    existing = db.execute("SELECT * FROM portfolios WHERE id = ?", (item_id,)).fetchone()
    if existing:
        remove_old_upload(existing["image"])
        db.execute("DELETE FROM portfolios WHERE id = ?", (item_id,))
        db.commit()
        flash("Karya portofolio berhasil dihapus.", "info")
    return redirect(url_for("admin_portfolios"))


@app.route("/admin/skills")
@login_required
def admin_skills():
    db = get_db()
    skills = db.execute("SELECT * FROM skills ORDER BY sort_order ASC, id ASC").fetchall()
    return render_template("admin/skills.html", active_page="skills", skills=skills)


@app.route("/admin/skills/save", methods=["POST"])
@login_required
def admin_skill_save():
    verify_csrf()
    db = get_db()
    skill_id = request.form.get("id", "").strip()
    name = (request.form.get("name") or "").strip()
    icon = (request.form.get("icon") or "sparkles").strip()
    level = (request.form.get("level") or "Baik").strip()
    sort_order = int(request.form.get("sort_order") or 0)

    if not name:
        flash("Nama keahlian wajib diisi.", "error")
        return redirect(url_for("admin_skills"))

    if skill_id.isdigit():
        db.execute(
            "UPDATE skills SET name=?, icon=?, level=?, sort_order=? WHERE id=?",
            (name, icon, level, sort_order, int(skill_id)),
        )
        flash(f"Keahlian '{name}' berhasil diperbarui.", "success")
    else:
        db.execute(
            "INSERT INTO skills (name, icon, level, sort_order) VALUES (?, ?, ?, ?)",
            (name, icon, level, sort_order),
        )
        flash(f"Keahlian '{name}' berhasil ditambahkan! ✨", "success")

    db.commit()
    return redirect(url_for("admin_skills"))


@app.route("/admin/skills/delete/<int:skill_id>", methods=["POST"])
@login_required
def admin_skill_delete(skill_id: int):
    verify_csrf()
    db = get_db()
    db.execute("DELETE FROM skills WHERE id = ?", (skill_id,))
    db.commit()
    flash("Keahlian berhasil dihapus.", "info")
    return redirect(url_for("admin_skills"))


@app.route("/admin/education")
@login_required
def admin_education():
    db = get_db()
    educations = db.execute("SELECT * FROM educations ORDER BY sort_order ASC, id ASC").fetchall()
    return render_template("admin/education.html", active_page="education", educations=educations)


@app.route("/admin/education/save", methods=["POST"])
@login_required
def admin_education_save():
    verify_csrf()
    db = get_db()
    edu_id = request.form.get("id", "").strip()
    institution = (request.form.get("institution") or "").strip()
    degree = (request.form.get("degree") or "").strip()
    period = (request.form.get("period") or "").strip()
    description = (request.form.get("description") or "").strip()
    sort_order = int(request.form.get("sort_order") or 0)

    if not institution or not period:
        flash("Nama institusi dan periode wajib diisi.", "error")
        return redirect(url_for("admin_education"))

    if edu_id.isdigit():
        db.execute(
            "UPDATE educations SET institution=?, degree=?, period=?, description=?, sort_order=? WHERE id=?",
            (institution, degree, period, description, sort_order, int(edu_id)),
        )
        flash("Riwayat pendidikan berhasil diperbarui.", "success")
    else:
        db.execute(
            "INSERT INTO educations (institution, degree, period, description, sort_order) VALUES (?, ?, ?, ?, ?)",
            (institution, degree, period, description, sort_order),
        )
        flash("Riwayat pendidikan berhasil ditambahkan! 🎓", "success")

    db.commit()
    return redirect(url_for("admin_education"))


@app.route("/admin/education/delete/<int:edu_id>", methods=["POST"])
@login_required
def admin_education_delete(edu_id: int):
    verify_csrf()
    db = get_db()
    db.execute("DELETE FROM educations WHERE id = ?", (edu_id,))
    db.commit()
    flash("Riwayat pendidikan berhasil dihapus.", "info")
    return redirect(url_for("admin_education"))


@app.route("/admin/messages")
@login_required
def admin_messages():
    db = get_db()
    messages = db.execute("SELECT * FROM messages ORDER BY is_read ASC, id DESC").fetchall()
    return render_template("admin/messages.html", active_page="messages", messages=messages)


@app.route("/admin/messages/read/<int:msg_id>", methods=["POST"])
@login_required
def admin_message_toggle_read(msg_id: int):
    verify_csrf()
    db = get_db()
    row = db.execute("SELECT is_read FROM messages WHERE id = ?", (msg_id,)).fetchone()
    if row:
        new_state = 0 if row["is_read"] else 1
        db.execute("UPDATE messages SET is_read = ? WHERE id = ?", (new_state, msg_id))
        db.commit()
    return redirect(url_for("admin_messages"))


@app.route("/admin/messages/read-all", methods=["POST"])
@login_required
def admin_messages_read_all():
    verify_csrf()
    db = get_db()
    db.execute("UPDATE messages SET is_read = 1")
    db.commit()
    flash("Semua pesan ditandai sudah dibaca.", "success")
    return redirect(url_for("admin_messages"))


@app.route("/admin/messages/delete/<int:msg_id>", methods=["POST"])
@login_required
def admin_message_delete(msg_id: int):
    verify_csrf()
    db = get_db()
    db.execute("DELETE FROM messages WHERE id = ?", (msg_id,))
    db.commit()
    flash("Pesan berhasil dihapus.", "info")
    return redirect(url_for("admin_messages"))


@app.route("/admin/settings", methods=["GET", "POST"])
@login_required
def admin_settings():
    db = get_db()
    user = db.execute("SELECT * FROM admin_users WHERE id = ?", (session["admin_id"],)).fetchone()

    if request.method == "POST":
        verify_csrf()
        new_username = (request.form.get("username") or "").strip()
        current_pw = request.form.get("current_password") or ""
        new_pw = request.form.get("new_password") or ""
        confirm_pw = request.form.get("confirm_password") or ""

        if not check_password_hash(user["password_hash"], current_pw):
            flash("Password saat ini tidak sesuai.", "error")
            return redirect(url_for("admin_settings"))

        if not new_username:
            flash("Username tidak boleh kosong.", "error")
            return redirect(url_for("admin_settings"))

        if new_pw:
            if len(new_pw) < 6:
                flash("Password baru minimal 6 karakter.", "error")
                return redirect(url_for("admin_settings"))
            if new_pw != confirm_pw:
                flash("Konfirmasi password baru tidak cocok.", "error")
                return redirect(url_for("admin_settings"))
            pw_hash = generate_password_hash(new_pw)
        else:
            pw_hash = user["password_hash"]

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            db.execute(
                "UPDATE admin_users SET username = ?, password_hash = ?, updated_at = ? WHERE id = ?",
                (new_username, pw_hash, now, user["id"]),
            )
            db.commit()
            session["admin_username"] = new_username
            flash("Pengaturan akun admin berhasil diperbarui! 🔐", "success")
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            flash("Username tersebut sudah digunakan.", "error")
        return redirect(url_for("admin_settings"))

    return render_template("admin/settings.html", active_page="settings", user=user)


# Ensure DB is initialized whether run via `python bella.py` or WSGI
init_db()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app.logger.info("Menjalankan website pada http://%s:%s", host, port)
    serve(app, host=host, port=port)
