import sqlite3
from pathlib import Path

from .models import Announcement


class AnnouncementStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS announcements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    announcement_id TEXT NOT NULL,
                    stock_code TEXT NOT NULL,
                    company_name TEXT NOT NULL,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    announcement_type TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    clean_text TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    parse_status TEXT NOT NULL,
                    UNIQUE(source, announcement_id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_announcements_stock_time ON announcements(stock_code, published_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_announcements_title ON announcements(title)")

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def contains(self, source: str, announcement_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute("SELECT 1 FROM announcements WHERE source=? AND announcement_id=?", (source, announcement_id)).fetchone() is not None

    def get(self, source: str, announcement_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM announcements WHERE source=? AND announcement_id=?", (source, announcement_id)).fetchone()
            return dict(row) if row else None

    def insert(self, item: Announcement) -> bool:
        with self._connect() as conn:
            cur = conn.execute("""
                INSERT OR IGNORE INTO announcements (
                    announcement_id,stock_code,company_name,source,title,announcement_type,
                    raw_text,clean_text,source_url,published_at,fetched_at,parse_status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, tuple(item.to_dict().values()))
            return cur.rowcount == 1

    def update_retry(self, item: Announcement) -> None:
        values = item.to_dict()
        with self._connect() as conn:
            conn.execute("""
                UPDATE announcements SET stock_code=?,company_name=?,title=?,announcement_type=?,raw_text=?,
                    clean_text=?,source_url=?,published_at=?,fetched_at=?,parse_status=?
                WHERE source=? AND announcement_id=?
            """, (values["stock_code"], values["company_name"], values["title"], values["announcement_type"],
                  values["raw_text"], values["clean_text"], values["source_url"], values["published_at"],
                  values["fetched_at"], values["parse_status"], values["source"], values["announcement_id"]))

    def query(self, query: str = "", source: str = "", limit: int = 20, offset: int = 0) -> tuple[list[dict], int]:
        clauses, args = [], []
        if query:
            clauses.append("(stock_code=? OR company_name LIKE ? OR title LIKE ? OR clean_text LIKE ?)")
            args.extend((query, f"%{query}%", f"%{query}%", f"%{query}%"))
        if source:
            clauses.append("source=?")
            args.append(source)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM announcements{where}", args).fetchone()[0]
            rows = conn.execute(
                f"SELECT announcement_id,stock_code,company_name,source,title,announcement_type,raw_text,clean_text,source_url,published_at,fetched_at,parse_status FROM announcements{where} ORDER BY published_at DESC,id DESC LIMIT ? OFFSET ?",
                [*args, limit, offset],
            ).fetchall()
            return [dict(row) for row in rows], total
