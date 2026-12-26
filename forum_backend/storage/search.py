"""Optional, resumable FTS5 index. The threads table remains authoritative."""
from array import array
from collections import OrderedDict
from contextlib import closing
import logging
import sqlite3
import threading

from .connection import connect_db


def supported(conn):
    # contentless_delete was added in SQLite 3.43.
    return sqlite3.sqlite_version_info >= (3, 43, 0) and conn.execute(
        "SELECT 1 FROM pragma_module_list WHERE name='fts5'"
    ).fetchone() is not None


def install(conn):
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='search_state'").fetchone():
        return
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("""CREATE VIRTUAL TABLE thread_search USING fts5(
            terms, tokenize='trigram', detail=none, content='', contentless_delete=1)""")
        conn.execute('CREATE TABLE search_state (identity BLOB, revision INTEGER, ready INTEGER)')
        conn.execute('INSERT INTO search_state VALUES(randomblob(16), 0, 0)')
        conn.execute('CREATE TABLE search_pending (id INTEGER PRIMARY KEY)')
        conn.execute('INSERT INTO search_pending SELECT rowid FROM threads')
        # Plain SQL triggers also work for the CLI and independent crawler processes.
        for table in ('threads', 'thread_feedback'):
            for event in ('INSERT', 'UPDATE', 'DELETE'):
                conn.execute(f"""CREATE TRIGGER search_{table}_{event} AFTER {event} ON {table}
                    BEGIN UPDATE search_state SET revision=revision+1; END""")
        # An outer UPSERT can override INSERT OR IGNORE in a trigger. Give the
        # queue its own conflict target so repeated edits coalesce reliably.
        for event, ref in [('INSERT', 'NEW'), ('DELETE', 'OLD')]:
            conn.execute(f"""CREATE TRIGGER search_queue_{event} AFTER {event} ON threads
                BEGIN INSERT INTO search_pending VALUES({ref}.rowid) ON CONFLICT(id) DO NOTHING; END""")
        conn.execute("""CREATE TRIGGER search_queue_change AFTER UPDATE ON threads
            WHEN OLD.title IS NOT NEW.title OR OLD.tid IS NOT NEW.tid OR OLD.rowid != NEW.rowid
            BEGIN
                INSERT INTO search_pending VALUES(OLD.rowid) ON CONFLICT(id) DO NOTHING;
                INSERT INTO search_pending VALUES(NEW.rowid) ON CONFLICT(id) DO NOTHING;
            END""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_unranked_threads
            ON thread_recommendation_candidates(tid)
            WHERE day_count<=0 OR reply_rank<=0 OR view_rank<=0""")


def index_batch(conn, size=3000):
    """Apply one bounded batch atomically, including deletions and changes during backfill."""
    if not conn.execute('SELECT 1 FROM search_pending LIMIT 1').fetchone():
        if not conn.execute('SELECT ready FROM search_state').fetchone()[0]:
            with conn:
                conn.execute('UPDATE search_state SET ready=1')
        return False
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        rows = conn.execute("""SELECT p.id,t.title,t.tid FROM search_pending p
            LEFT JOIN threads t ON t.rowid=p.id ORDER BY p.id LIMIT ?""", (size,)).fetchall()
        if not rows:
            return False
        last = rows[-1][0]
        conn.execute("""DELETE FROM thread_search WHERE rowid IN
            (SELECT id FROM search_pending WHERE id<=?)""", (last,))
        # Spacing turns each adjacent pair into a trigram (e.g. "搜 索").
        # Padding also makes the first and last single characters searchable.
        conn.executemany('INSERT INTO thread_search(rowid,terms) VALUES(?,?)', (
            (rid, ' ' + ' '.join(title) + '  ' + ' '.join(tid) + ' ')
            for rid, title, tid in rows if title is not None
        ))
        conn.execute('DELETE FROM search_pending WHERE id<=?', (last,))
    return True


def maintain(sites, stop):
    """Index in the background without delaying service startup or crawl scheduling."""
    disabled = set()
    while not stop.is_set():
        with sites.lock:
            paths = [site.database_path for site in sites.runtimes.values()]
        active = False
        for path in paths:
            if stop.is_set() or path in disabled:
                continue
            try:
                with closing(connect_db(path)) as conn:
                    conn.execute('PRAGMA busy_timeout=1500')
                    if not supported(conn):
                        disabled.add(path)
                        continue
                    install(conn)
                    active |= index_batch(conn)
            except sqlite3.Error as exc:
                if getattr(exc, 'sqlite_errorcode', None) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    disabled.add(path)
                    logging.warning('搜索索引维护暂停，保留普通查询：%s', exc)
        stop.wait(0.02 if active else 3)


def match_expression(keywords):
    # Parameter binding alone does not escape FTS operators. Quote each literal
    # trigram separately; LIKE still verifies order, case, and wildcard semantics.
    grams = {}
    for word in keywords:
        if any(ch in word for ch in ('%', '_', '\0')):
            continue
        spaced = ' '.join(word) if len(word) > 1 else ' ' + word + ' '
        for i in range(0, len(spaced) - 2, 2):
            grams[spaced[i:i+3]] = None
            if len(grams) >= 24:
                break
        if len(grams) >= 24:
            break
    return ' AND '.join('"' + gram.replace('"', '""') + '"' for gram in grams)


def search_filter(conn, keywords):
    expression = match_expression(keywords)
    if not expression or not supported(conn) or not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name='search_state'"
    ).fetchone():
        return None
    version = conn.execute('SELECT identity,revision FROM search_state WHERE ready=1').fetchone()
    if not version:
        return None
    # Recheck changed rows even if the background worker has not run yet.
    return tuple(version), """t.rowid IN (
        SELECT rowid FROM thread_search WHERE thread_search MATCH ?
        UNION ALL SELECT id FROM search_pending)""", expression


# Keep only sorted IDs. Fetch the current page's display fields from SQLite.
_pages = OrderedDict()
_lock = threading.Lock()


def search_page(conn, version, where, values, ordering, offset, size):
    """For very broad searches, keep the native sort index and cache just the count."""
    key = (version, where, tuple(values), ordering)
    with _lock:
        cached = _pages.get(key)
        if cached is not None:
            _pages.move_to_end(key)
    if cached is None:
        condition, expression = version[1:]
        # For a common single character, sorting hundreds of thousands of matches
        # costs more than counting once and walking an already ordered index.
        broad = (len(expression) == 5 and ordering.startswith(('reply_count ', 'view_count '))
                 and conn.execute('SELECT 1 FROM thread_search WHERE thread_search MATCH ? LIMIT 1 OFFSET 80000',
                                  (expression,)).fetchone() is not None)
        source = f'FROM threads t LEFT JOIN thread_feedback tf USING (tid) {where}'
        if broad:
            cached = conn.execute('SELECT COUNT(*) ' + source, values).fetchone()[0]
        else:
            rows = conn.execute(f'SELECT t.rowid {source} AND {condition} ORDER BY {ordering}', [*values, expression])
            cached = array('q', (row[0] for row in rows))
        with _lock:
            _pages[key] = cached
            while len(_pages) > 32 or sum(len(v) for v in _pages.values() if isinstance(v, array)) > 2_000_000:
                _pages.popitem(last=False)
    if isinstance(cached, int):
        return cached, None
    return len(cached), list(cached[offset:offset + size])
