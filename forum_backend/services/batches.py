import hashlib
import re
import secrets

from .common import _first


def random_batch(conn, params, sql, values, size):
    """Continue a random order without offsets, server sessions or growing ID lists.

    The query supplies batch_key(identity) AS batch_position and a WHERE clause.
    Removing earlier rows (e.g. after reading) cannot shift the next boundary.
    """
    cursor = _first(params, "batch_cursor")
    if not isinstance(cursor, str) or (cursor and not re.fullmatch("[0-9a-f]{64}", cursor)):
        raise ValueError("invalid batch_cursor")
    seed = bytes.fromhex(cursor[:32]) if cursor else secrets.token_bytes(16)
    prefix = hashlib.blake2b(key=seed, digest_size=16)

    def batch_key(identity):
        digest = prefix.copy()
        digest.update(identity.encode())
        return digest.hexdigest()

    conn.create_function("batch_key", 1, batch_key, deterministic=True)
    if cursor:
        sql += " AND batch_position > ?"
        values = [*values, cursor[32:]]
    rows = conn.execute(sql + " ORDER BY batch_position LIMIT ?", [*values, size + 1]).fetchall()
    items = [dict(row) for row in rows[:size]]
    next_cursor = seed.hex() + items[-1]["batch_position"] if len(rows) > size else None
    for item in items:
        del item["batch_position"]
    return items, next_cursor
