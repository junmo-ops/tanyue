import tempfile
import unittest
from pathlib import Path

import forum_api


class UnreadPaginationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = str(Path(directory.name) / "threads.db")
        conn = forum_api.init_db(self.db)
        with conn:
            # All 60 tie on reply count. TID descending puts 110 in position 51.
            conn.executemany(
                "INSERT INTO threads (tid, title, view_count) VALUES (?, ?, ?)",
                [(str(i), f"Post {i}", i) for i in range(101, 161)],
            )
        conn.close()
        forum_api.ensure_feedback_schema(self.db)

    def page(self, **params):
        return forum_api.query_threads(self.db, "https://example.test", {
            "hide_seen": "1", "page_size": "50", **params,
        })

    def test_next_page_after_reading_one_post(self):
        first = self.page()
        self.assertEqual(len(first["items"]), 50)
        forum_api.save_seen(self.db, first["items"][0]["tid"], 1)
        second = self.page(page="2", after_tid=first["items"][-1]["tid"])
        self.assertEqual([item["tid"] for item in second["items"]],
                         [str(i) for i in range(110, 100, -1)])

    def test_unchanged_unread_list_matches_numbered_pagination(self):
        first = self.page()
        second = self.page(page="2", after_tid=first["items"][-1]["tid"])
        self.assertEqual(second["items"], self.page(page="2")["items"])
        self.assertEqual(second["total_pages"], 2)

    def test_reading_multiple_posts_including_the_boundary(self):
        first = self.page(sort="view_count", order="asc")
        for index in (0, 17, -1):
            forum_api.save_seen(self.db, first["items"][index]["tid"], 1)
        second = self.page(page="2", sort="view_count", order="asc",
                           after_tid=first["items"][-1]["tid"])
        self.assertEqual([item["tid"] for item in second["items"]],
                         [str(i) for i in range(151, 161)])

    def test_previous_reads_do_not_remove_the_last_page(self):
        first = self.page(page_size="20", sort="posted_at")
        for item in first["items"]:
            forum_api.save_seen(self.db, item["tid"], 1)
        second = self.page(page="2", page_size="20", sort="posted_at",
                           after_tid=first["items"][-1]["tid"])
        self.assertEqual((second["total"], second["total_pages"]), (40, 3))
        self.assertEqual(second["items"][0]["tid"], "140")
        third = self.page(page="3", page_size="20", sort="posted_at",
                          after_tid=second["items"][-1]["tid"])
        self.assertEqual([item["tid"] for item in third["items"]],
                         [str(i) for i in range(120, 100, -1)])
