import pathlib
import tempfile
import unittest

from forum_backend.db import init_db
from forum_backend.services.feedback import save_seen
from forum_backend.services.threads import query_threads


class RandomBatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(pathlib.Path(directory.name) / "mock.db")
        conn = init_db(self.path)
        self.addCleanup(conn.close)
        self.conn = conn
        # Opposite reply/view ranks qualify both halves of each day's pool.
        for day, count in enumerate((12, 50, 60, 1101), 1):
            conn.executemany(
                """INSERT INTO threads (tid, title, fid, posted_at, reply_count, view_count)
                   VALUES (?, '模拟主题', ?, ?, ?, ?)""",
                [(f"{count}-{i}", str(count), f"2026-01-{day:02d}",
                  i, count - i) for i in range(count)],
            )
        conn.commit()

    def query(self, count, **params):
        return query_threads(self.path, "https://example.test", {
            "recommend": "1", "fid": str(count), "recommend_top_percent": "50", **params,
        })

    def test_tail_retry_and_seen(self):
        first = self.query(60, hide_seen="1")
        self.assertEqual(first["total"], 50)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM thread_feedback").fetchone()[0], 0)
        cursor = first["next_cursor"]
        self.assertEqual(len(cursor), 64)
        tail = self.query(60, batch_cursor=cursor, hide_seen="1")
        save_seen(self.path, first["items"][0]["tid"], True)
        self.assertEqual(self.query(60, batch_cursor=[cursor], hide_seen="1"), tail)
        self.assertIsNone(tail["next_cursor"])
        self.assertEqual(tail["total"], 10)
        self.assertEqual(len({item["tid"] for item in first["items"] + tail["items"]}), 60)

    def test_small_and_exact_batches(self):
        for count in (12, 50):
            batch = self.query(count)
            self.assertEqual(len(batch["items"]), count)
            self.assertIsNone(batch["next_cursor"])
        self.assertNotIn("next_cursor", self.query(12, recommend="0"))

    def test_large_pool(self):
        cursor = ""
        tids = []
        for _ in range(23):
            batch = self.query(1101, batch_cursor=cursor)
            tids.extend(item["tid"] for item in batch["items"])
            cursor = batch["next_cursor"]
            if cursor is None:
                break
            self.assertEqual(len(cursor), 64)
        self.assertIsNone(cursor)
        self.assertEqual(len(tids), 1101)
        self.assertEqual(len(set(tids)), 1101)

    def test_reject_invalid_cursor(self):
        for value in ("a", "x" * 64, "0" * 100000):
            with self.assertRaisesRegex(ValueError, "batch_cursor"):
                self.query(12, batch_cursor=value)
