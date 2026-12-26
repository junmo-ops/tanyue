import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forum_backend.db import init_db
from forum_backend.services.threads import query_threads
from forum_backend.storage.search import index_batch, install


class SearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / 'search.db')
        self.conn = init_db(self.db)
        self.addCleanup(self.conn.close)
        with self.conn:
            self.conn.executemany('INSERT INTO threads (tid,title,fid,reply_count) VALUES (?,?,?,?)', [
                ('1035', '学习 SQL 教程', '1', 3), ('1036', '教程 分享 SQL', '1', 5),
                ('2103', '分开 教学', '2', 1), ('2020', '教程：中文测试', '2', 2),
                ('1038', 'A"B🙂测试', '2', 3), ('9000', '2020 分享 100%', '2', 3)])
        try:
            install(self.conn)
        except sqlite3.OperationalError as exc:
            if 'no such module' in str(exc) or 'unrecognized option' in str(exc) or 'no such tokenizer' in str(exc):
                self.skipTest(str(exc))
            raise

    def flush(self):
        while index_batch(self.conn, 2):
            pass

    def query(self, q, **params):
        return query_threads(self.db, 'https://example.test/', {'q': q, **params})

    def test_equivalent_search_and_pagination(self):
        self.flush()
        for q in ['教', '教程', '中文测试', 'sql', '教 SQL', '教程，分享', '103', '2020',
                  '2020 分享', '🙂测试', 'A"B', '100%', '教_', '不存在', '测 测', 'Q', 'B🙂']:
            for options in [{}, {'page_size': '1', 'page': '2'}, {'fid': '2', 'order': 'asc'},
                            {'exclude_q': '分享', 'sort': 'rating'}, {'sort': 'interest_score'},
                            {'hide_seen': '1', 'after_tid': '1036'}]:
                with self.subTest(q=q, options=options):
                    with patch('forum_backend.services.threads.search_filter', return_value=None):
                        expected = self.query(q, **options)
                    self.assertEqual(self.query(q, **options), expected)

    def test_repeated_crawler_upserts_while_pending(self):
        for title in ['标题一', '标题二', '最新标题']:
            with self.conn:
                self.conn.execute('''INSERT INTO threads(tid,title) VALUES(?,?)
                    ON CONFLICT(tid) DO UPDATE SET title=excluded.title''', ('1035', title))
        self.flush()
        self.assertEqual(self.query('最新标题')['total'], 1)
        self.assertEqual(self.query('教程')['total'], 2)

    def test_incremental_updates_cache_and_feedback(self):
        self.assertTrue(index_batch(self.conn, 1))
        self.assertEqual(self.query('教程')['total'], 3)
        self.flush()
        self.assertEqual(self.query('教程')['total'], 3)
        with self.conn:
            self.conn.execute("UPDATE threads SET title='新标题' WHERE tid='1035'")
            self.conn.execute("DELETE FROM threads WHERE tid='1036'")
            self.conn.execute("INSERT INTO threads(tid,title) VALUES('9001','新标题')")
        for _ in range(2):
            self.assertEqual(self.query('教程')['total'], 1)
            self.assertEqual(self.query('新标题')['total'], 2)
            self.flush()
        self.assertEqual(self.query('新标题', hide_seen='1')['total'], 2)
        with self.conn:
            self.conn.execute("INSERT INTO thread_feedback(tid,feedback,seen) VALUES('1035','',1)")
        self.assertEqual(self.query('新标题', hide_seen='1')['total'], 1)
        with self.conn:
            self.conn.execute("UPDATE threads SET reply_count=100 WHERE tid='9001'")
        self.assertEqual(self.query('新标题')['items'][0]['tid'], '9001')
