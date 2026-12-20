import sqlite3
from contextlib import contextmanager

from . import config as C

SCHEMA = """
CREATE TABLE IF NOT EXISTS passes(id TEXT PRIMARY KEY, bus TEXT, line TEXT, trips INT, ts TEXT, night INT, source TEXT);
CREATE TABLE IF NOT EXISTS issues(id INTEGER PRIMARY KEY, type TEXT, lat REAL, lon REAL, heading REAL,
  status TEXT, clean INT DEFAULT 0, first_seen TEXT, last_seen TEXT, trips INT, reported_at TEXT);
CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, issue_id INT REFERENCES issues(id), pass_id TEXT,
  ts TEXT, lat REAL, lon REAL, severity REAL, confidence REAL, vibration REAL, source TEXT, photo TEXT, trace TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, issue_id INT, ts TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""


@contextmanager
def connect():
    """Tek işlem: hata olursa yarım kayıt kalmaz."""
    con = sqlite3.connect(C.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def reset(con):
    for t in ("passes", "issues", "observations", "events", "meta"):
        con.execute(f"DELETE FROM {t}")


def get_meta(con, key, default=""):
    row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(con, key, value):
    con.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
