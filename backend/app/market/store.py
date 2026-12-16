"""SQLite cache shared between requests, isolated from disclosure writes."""
import os
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
import sqlite3
from threading import Lock

import httpx

from ..intel.processing import SHANGHAI
from .source import download

_schema_lock = Lock()
_locks = [Lock() for _ in range(64)]
SCHEMA = """
CREATE TABLE IF NOT EXISTS tx_daily_raw(
 security_id TEXT, date TEXT, open REAL, close REAL, high REAL, low REAL,
 volume INTEGER, amount REAL, turnover REAL, PRIMARY KEY(security_id,date));
CREATE TABLE IF NOT EXISTS tx_checks(
 security_id TEXT PRIMARY KEY, name TEXT, fetched_at TEXT, last_day TEXT);
"""


class Unavailable(Exception):
    pass


def history(symbol, identity, refresh=False):
    path = Path(os.getenv("MARKET_DB", Path(__file__).resolve().parents[2]/"data"/"market.sqlite3"))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _locks[hash(identity) % len(_locks)], closing(sqlite3.connect(path, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            with _schema_lock:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript(SCHEMA)
            return _read_or_update(db, symbol, identity, refresh)
    except (sqlite3.Error, OSError) as exc:
        raise Unavailable("行情数据库暂时不可用，请稍后重试") from exc


def _read_or_update(db, symbol, identity, refresh):
    meta = db.execute("SELECT * FROM tx_checks WHERE security_id=?", (identity,)).fetchone()
    now = datetime.now(SHANGHAI)
    through = now.date() if now.hour >= 16 else now.date()-timedelta(days=1)
    status = "cache"
    stamp = datetime.fromisoformat(meta["fetched_at"]) if meta else None
    if refresh or not stamp or not 0 <= (now-stamp).total_seconds() < 900 or stamp.hour < 16 <= now.hour:
        last = date.fromisoformat(meta["last_day"]) if meta else None
        count = min(640, max(10, (now.date()-last).days+7)) if last else 640
        try:
            name, rows = download(symbol, count, through)
            if last and (rows[0]["date"] > last.isoformat() or rows[-1]["date"] < last.isoformat()):
                raise ValueError("source window does not overlap")
        except (httpx.HTTPError, LookupError, ValueError, TypeError, OverflowError) as exc:
            if not meta:
                raise Unavailable("未取得有效日线，请核对股票代码或稍后重试") from exc
            status = "stale"
        else:
            with db:
                db.executemany("""INSERT OR REPLACE INTO tx_daily_raw VALUES
                    (:security_id,:date,:open,:close,:high,:low,:volume,:amount,:turnover)""",
                    [dict(r, security_id=identity) for r in rows])
                db.execute("INSERT OR REPLACE INTO tx_checks VALUES (?,?,?,?)",
                           (identity, name, now.isoformat(timespec="seconds"), rows[-1]["date"]))
            status = "network"
    meta = db.execute("SELECT * FROM tx_checks WHERE security_id=?", (identity,)).fetchone()
    bars = [dict(r) for r in db.execute("""SELECT date,open,close,high,low,volume,amount,turnover
              FROM tx_daily_raw WHERE security_id=? AND date<=? ORDER BY date""",
              (identity, through.isoformat()))]
    if not bars:
        raise Unavailable("暂无已收盘日线")
    return dict(meta), status, bars
