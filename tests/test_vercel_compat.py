import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bella
from werkzeug.datastructures import FileStorage


class FakeCursor:
    def __init__(self):
        self.query = None
        self.parameters = None

    def execute(self, query, parameters=()):
        self.query = query
        self.parameters = parameters
        return self

    def executemany(self, query, parameters):
        self.query = query
        self.parameters = parameters
        return self

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self):
        self.last_cursor = None

    def cursor(self):
        self.last_cursor = FakeCursor()
        return self.last_cursor

    def commit(self):
        pass

    def close(self):
        pass


class VercelCompatibilityTests(unittest.TestCase):
    def test_postgres_connection_translates_sqlite_placeholders(self):
        raw_connection = FakeConnection()
        connection = bella.PostgresConnection(raw_connection)

        connection.execute("SELECT * FROM profile WHERE id = ?", (1,))

        self.assertEqual(raw_connection.last_cursor.query, "SELECT * FROM profile WHERE id = %s")
        self.assertEqual(raw_connection.last_cursor.parameters, (1,))

    def test_hybrid_row_supports_column_names_and_numeric_indexes(self):
        row = bella.HybridRow((("id", 7), ("name", "Bella")))

        self.assertEqual(row["name"], "Bella")
        self.assertEqual(row[0], 7)

    def test_asset_url_supports_blob_urls_and_local_static_files(self):
        blob_url = "https://example.public.blob.vercel-storage.com/uploads/image.png"

        with bella.app.test_request_context():
            self.assertEqual(bella.asset_url(blob_url), blob_url)
            self.assertEqual(
                bella.asset_url("img/bella_hero.png"),
                "/static/img/bella_hero.png",
            )

    def test_upload_uses_blob_storage_when_configured(self):
        upload = FileStorage(
            stream=io.BytesIO(b"image-bytes"),
            filename="hero.png",
            content_type="image/png",
        )
        blob_url = "https://example.public.blob.vercel-storage.com/uploads/hero.png"

        with (
            patch.object(bella, "USE_BLOB_STORAGE", True),
            patch.object(bella.vercel_blob, "put_blob", return_value=SimpleNamespace(url=blob_url)) as put_blob,
        ):
            result = bella.save_uploaded_file(upload, bella.ALLOWED_IMAGE_EXT, prefix="hero")

        self.assertEqual(result, blob_url)
        self.assertEqual(put_blob.call_args.args[1], b"image-bytes")
        self.assertEqual(put_blob.call_args.kwargs["access"], "public")

    def test_remove_old_upload_accepts_empty_value(self):
        bella.remove_old_upload("")


if __name__ == "__main__":
    unittest.main()
