import pathlib
import tempfile
import unittest

from forum_backend.db import init_db
from forum_backend.services.history import read_history, record_visit


class HistoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(pathlib.Path(directory.name) / "history.db")
        init_db(self.path).close()

    def page(self, number=1):
        return read_history(self.path, "https://forum.test", number)

    def test_revisit_moves_to_front_and_pagination_has_no_duplicates(self):
        for tid in range(1, 32):
            record_visit(self.path, {"tid": str(tid), "title": str(tid)})
        record_visit(self.path, {"tid": "1", "title": "更新"})
        first, second = self.page(), self.page(2)
        self.assertTrue(first["has_more"])
        self.assertFalse(second["has_more"])
        self.assertEqual(len(first["items"]), 30)
        self.assertEqual(first["items"][0]["title"], "更新")
        self.assertEqual([int(item["tid"]) for item in first["items"] + second["items"]],
                         [1, *range(31, 1, -1)])

    def test_invalid_requests_leave_history_empty(self):
        for body in ({"tid": "x", "title": "test"}, {"tid": "1", "title": " "}):
            with self.assertRaises(ValueError):
                record_visit(self.path, body)
        with self.assertRaises(ValueError):
            self.page(0)
        self.assertEqual(self.page(), {"items": [], "has_more": False})

    def test_upgrade_from_v5_preserves_seen_state(self):
        db = init_db(self.path)
        with db:
            db.execute("DROP TABLE browsing_history")
            db.execute("DELETE FROM schema_migrations WHERE version = 6")
            db.execute("INSERT INTO thread_feedback(tid, seen, feedback) VALUES ('12', 1, 'like')")
        db.close()
        db = init_db(self.path)
        self.addCleanup(db.close)
        record_visit(self.path, {"tid": "12", "title": "历史"})
        self.assertEqual(self.page()["items"][0]["tid"], "12")
        self.assertEqual(db.execute("SELECT seen FROM thread_feedback WHERE tid='12'").fetchone()[0], 1)
