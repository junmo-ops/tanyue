from contextlib import closing
import re

from .common import connect_db, official_thread_url


def record_visit(database_path, body):
    tid = str(body.get('tid', ''))
    title = body.get('title')
    if not re.fullmatch(r'[0-9]{1,20}', tid) or not isinstance(title, str) or not title.strip():
        raise ValueError('无效的帖子')
    with closing(connect_db(database_path)) as conn, conn:
        conn.execute('INSERT OR REPLACE INTO browsing_history(tid, title) VALUES (?, ?)',
                     (tid, title[:1024]))
    return {'tid': tid}


def read_history(database_path, base_url, page):
    if not 1 <= page <= 100000000:
        raise ValueError('无效的页码')
    with closing(connect_db(database_path)) as conn:
        rows = conn.execute('SELECT tid, title, visited_at FROM browsing_history '
                            'ORDER BY id DESC LIMIT 31 OFFSET ?', ((page - 1) * 30,)).fetchall()
    return {'items': [dict(row, url=official_thread_url(base_url, row['tid'])) for row in rows[:30]],
            'has_more': len(rows) > 30}
