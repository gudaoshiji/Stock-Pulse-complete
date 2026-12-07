"""Course-sized SQLite storage, separate from the historical announcements table."""
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from .models import IntelContent
from .processing import content_hash, normalize_code, quality_status, clean_content, classify


class ContentStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS intel_documents (
                    id INTEGER PRIMARY KEY, content_hash TEXT NOT NULL UNIQUE,
                    stock_code TEXT NOT NULL, company_name TEXT NOT NULL, title TEXT NOT NULL,
                    source TEXT NOT NULL, raw_content TEXT NOT NULL, clean_content TEXT NOT NULL,
                    url TEXT NOT NULL, published_at TEXT, fetched_at TEXT NOT NULL,
                    parse_status TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS intel_source_items (
                    source TEXT NOT NULL, source_item_id TEXT NOT NULL,
                    document_id INTEGER NOT NULL REFERENCES intel_documents(id),
                    metadata_hash TEXT NOT NULL, PRIMARY KEY(source,source_item_id));
                CREATE TABLE IF NOT EXISTS intel_observations (
                    source TEXT NOT NULL, source_item_id TEXT NOT NULL,
                    document_id INTEGER NOT NULL REFERENCES intel_documents(id),
                    raw_hash TEXT NOT NULL, raw_content TEXT NOT NULL, url TEXT NOT NULL,
                    published_raw TEXT NOT NULL, fetched_at TEXT NOT NULL,
                    PRIMARY KEY(source,source_item_id,document_id,raw_hash));
                CREATE TABLE IF NOT EXISTS intel_labels (
                    document_id INTEGER NOT NULL REFERENCES intel_documents(id),
                    scope TEXT NOT NULL, target TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(document_id,scope,target));
                CREATE INDEX IF NOT EXISTS intel_stock_time ON intel_documents(stock_code,published_at);
                CREATE INDEX IF NOT EXISTS intel_label_target ON intel_labels(scope,target);
            ''')
        self._import_legacy()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=10000')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _import_legacy(self):
        # Preserve original table/rows. Import only absent source IDs, never overwrite revisions.
        with self.connect() as conn:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='announcements'").fetchone()
            rows = conn.execute('SELECT * FROM announcements').fetchall() if exists else []
        for row in rows:
            if self.get(row['source'], row['announcement_id']):
                continue
            status = quality_status(row['raw_text']) if row['parse_status'] == 'extracted' else row['parse_status']
            cleaned, actions = clean_content(row['raw_text'], 'pdf') if status == 'extracted' else ('', [])
            self.ingest(IntelContent(source_item_id=row['announcement_id'], stock_code=row['stock_code'],
                company_name=row['company_name'], source=row['source'], title=row['title'],
                raw_content=row['raw_text'], clean_content=cleaned, url=row['source_url'],
                published_at=row['published_at'] or None, fetched_at=row['fetched_at'],
                parse_status=status, announcement_type=row['announcement_type'], cleaning_actions=actions,
                labels=classify(row['title'], cleaned, row['stock_code'], row['company_name'])))

    @staticmethod
    def decode(row):
        item = json.loads(row['payload'])
        item.update(id=row['id'], content_hash=row['content_hash'])
        # Preserve the prior response keys while exposing the classroom raw/clean names.
        item.update(announcement_id=item['source_item_id'], raw_text=item['raw_content'],
                    clean_text=item['clean_content'], source_url=item['url'])
        return item

    def get(self, source, source_item_id):
        with self.connect() as conn:
            row = conn.execute('''SELECT d.*,s.metadata_hash AS current_metadata_hash FROM intel_documents d
                JOIN intel_source_items s ON d.id=s.document_id WHERE s.source=? AND s.source_item_id=?''',
                (source, source_item_id)).fetchone()
            if not row:
                return None
            result = self.decode(row)
            result['metadata_hash'] = row['current_metadata_hash']
            return result

    def ingest(self, item: IntelContent) -> tuple[bool, int]:
        item.stock_code = normalize_code(item.stock_code)
        # Failed empty bodies must not collapse unrelated metadata-only announcements.
        identity = item.clean_content if item.parse_status == 'extracted' else item.raw_content
        if not identity.strip():
            identity = f'{item.source}:{item.source_item_id}:{item.parse_status}'
        fingerprint = content_hash(item.stock_code, item.title, identity)
        payload = json.dumps(asdict(item), ensure_ascii=False)
        import hashlib
        raw_hash = hashlib.sha256(item.raw_content.encode()).hexdigest()
        with self.connect() as conn:
            cur = conn.execute('''INSERT INTO intel_documents
                (content_hash,stock_code,company_name,title,source,raw_content,clean_content,url,
                 published_at,fetched_at,parse_status,payload) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                 ON CONFLICT(content_hash) DO NOTHING''',
                (fingerprint, item.stock_code, item.company_name, item.title, item.source,
                 item.raw_content, item.clean_content, item.url, item.published_at, item.fetched_at,
                 item.parse_status, payload))
            inserted = cur.rowcount == 1
            doc_id = conn.execute('SELECT id FROM intel_documents WHERE content_hash=?', (fingerprint,)).fetchone()[0]
            conn.execute('''INSERT INTO intel_source_items VALUES (?,?,?,?)
                ON CONFLICT(source,source_item_id) DO UPDATE SET document_id=excluded.document_id,metadata_hash=excluded.metadata_hash''',
                (item.source, item.source_item_id, doc_id, item.metadata_hash))
            conn.execute('INSERT OR IGNORE INTO intel_observations VALUES (?,?,?,?,?,?,?,?)',
                (item.source, item.source_item_id, doc_id, raw_hash, item.raw_content, item.url, item.published_raw, item.fetched_at))
            for label in item.labels:
                conn.execute('INSERT OR IGNORE INTO intel_labels VALUES (?,?,?,?)',
                    (doc_id, label['scope'], label['target'], json.dumps(label, ensure_ascii=False)))
            return inserted, doc_id

    def query(self, query='', source='', limit=20, offset=0, scope='', target='', sort='time'):
        clauses, args = [], []
        query = normalize_code(query)
        if query:
            escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            clauses.append("(d.stock_code=? OR d.company_name LIKE ? ESCAPE '\\' OR d.title LIKE ? ESCAPE '\\' OR d.clean_content LIKE ? ESCAPE '\\')")
            args += [query, *[f'%{escaped}%'] * 3]
        if source == 'cninfo':
            source = '巨潮资讯网'
        if source == 'juflow':
            clauses.append("EXISTS (SELECT 1 FROM intel_observations o WHERE o.document_id=d.id AND o.source IN ('有知有行','淘股吧'))")
        elif source and source != 'all':
            clauses.append('EXISTS (SELECT 1 FROM intel_observations o WHERE o.document_id=d.id AND o.source=?)')
            args.append(source)
        if scope:
            condition = 'l.document_id=d.id AND l.scope=?'
            args.append(scope)
            if target:
                condition += ' AND l.target=?'
                args.append(target)
            clauses.append('EXISTS (SELECT 1 FROM intel_labels l WHERE '+condition+')')
        where = ' WHERE '+' AND '.join(clauses) if clauses else ''
        order = 'ASC' if sort == 'time_asc' else 'DESC'
        with self.connect() as conn:
            total = conn.execute('SELECT COUNT(*) FROM intel_documents d'+where, args).fetchone()[0]
            rows = conn.execute('SELECT d.* FROM intel_documents d'+where+
                                f' ORDER BY (d.published_at IS NULL),julianday(d.published_at) {order},d.id {order} LIMIT ? OFFSET ?',
                                [*args, limit, offset]).fetchall()
            items = []
            for row in rows:
                item = self.decode(row)
                item['provenance'] = [dict(r) for r in conn.execute('''SELECT source,source_item_id,url,published_raw,fetched_at
                    FROM intel_observations WHERE document_id=? ORDER BY fetched_at''', (row['id'],))]
                item['labels'] = [json.loads(r[0]) for r in conn.execute('SELECT payload FROM intel_labels WHERE document_id=?', (row['id'],))]
                items.append(item)
            return items, total
