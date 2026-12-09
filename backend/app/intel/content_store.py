"""SQLite storage for source-observed public information, with market-aware identity."""
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import IntelContent
from .processing import (classify, clean_content, content_hash, identify_security,
                         normalize_code, parse_security_query, quality_report, quality_status)


class ContentStore:
    SCHEMA_VERSION = 3

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        legacy = self._requires_migration()
        if legacy:
            self._backup_before_migration()
        self._create_or_migrate()
        self._import_legacy()

    def _has_table(self, name):
        with sqlite3.connect(self.path) as conn:
            return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None

    def _columns(self, table):
        with sqlite3.connect(self.path) as conn:
            return {row[1] for row in conn.execute(f'PRAGMA table_info({table})')}

    def _requires_migration(self):
        if not self.path.exists():
            return False
        version=None
        if self._has_table('intel_schema_version'):
            with sqlite3.connect(self.path) as conn:
                version=conn.execute('SELECT MAX(version) FROM intel_schema_version').fetchone()[0]
            if version is not None and version>=self.SCHEMA_VERSION:
                return False
        if not self._has_table('intel_documents'):
            return self._has_table('announcements')
        if version is not None and version<self.SCHEMA_VERSION:
            return True
        if not {'market','exchange','security_id'} <= self._columns('intel_documents'):
            return True
        for table in ('intel_source_items','intel_observations'):
            if self._has_table(table) and 'security_id' not in self._columns(table):
                return True
        return False

    def _backup_before_migration(self):
        backup = self.path.with_name(self.path.name + '.pre-market-migration.bak')
        if backup.exists():
            return
        with sqlite3.connect(self.path) as source, sqlite3.connect(backup) as target:
            source.backup(target)
            if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                backup.unlink(missing_ok=True)
                raise sqlite3.DatabaseError('迁移前SQLite备份完整性检查失败')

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

    @staticmethod
    def _create_documents(conn):
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_documents (
            id INTEGER PRIMARY KEY, content_hash TEXT NOT NULL UNIQUE,
            stock_code TEXT NOT NULL, company_name TEXT NOT NULL, title TEXT NOT NULL,
            source TEXT NOT NULL, raw_content TEXT NOT NULL, clean_content TEXT NOT NULL,
            url TEXT NOT NULL, published_at TEXT, fetched_at TEXT NOT NULL,
            parse_status TEXT NOT NULL, payload TEXT NOT NULL,
            market TEXT NOT NULL DEFAULT '', exchange TEXT NOT NULL DEFAULT '',
            security_id TEXT NOT NULL DEFAULT '')''')

    @staticmethod
    def _create_market_tables(conn):
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_source_items (
            source TEXT NOT NULL, source_item_id TEXT NOT NULL, security_id TEXT NOT NULL,
            document_id INTEGER NOT NULL REFERENCES intel_documents(id), metadata_hash TEXT NOT NULL,
            PRIMARY KEY(source,security_id,source_item_id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_observations (
            source TEXT NOT NULL, source_item_id TEXT NOT NULL, security_id TEXT NOT NULL,
            document_id INTEGER NOT NULL REFERENCES intel_documents(id), raw_hash TEXT NOT NULL,
            raw_content TEXT NOT NULL, url TEXT NOT NULL, published_raw TEXT NOT NULL, fetched_at TEXT NOT NULL,
            PRIMARY KEY(source,security_id,source_item_id,document_id,raw_hash))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_labels (
            document_id INTEGER NOT NULL REFERENCES intel_documents(id),
            scope TEXT NOT NULL, target TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(document_id,scope,target))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_security_aliases (
            security_id TEXT NOT NULL, market TEXT NOT NULL, exchange TEXT NOT NULL,
            alias TEXT NOT NULL, normalized_code TEXT NOT NULL,
            alias_market TEXT NOT NULL DEFAULT '', alias_exchange TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(security_id,alias))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS intel_source_checks (
            source TEXT NOT NULL, security_id TEXT NOT NULL, page INTEGER NOT NULL,
            days INTEGER NOT NULL, checked_at TEXT NOT NULL, source_total INTEGER,
            has_more INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(source,security_id,page,days))''')
        check_columns={r[1] for r in conn.execute('PRAGMA table_info(intel_source_checks)')}
        if 'source_total' not in check_columns:
            conn.execute('ALTER TABLE intel_source_checks ADD COLUMN source_total INTEGER')
        if 'has_more' not in check_columns:
            conn.execute('ALTER TABLE intel_source_checks ADD COLUMN has_more INTEGER NOT NULL DEFAULT 0')
        conn.execute('CREATE INDEX IF NOT EXISTS intel_stock_time ON intel_documents(stock_code,published_at)')
        conn.execute('CREATE INDEX IF NOT EXISTS intel_market_time ON intel_documents(market,exchange,published_at)')
        conn.execute('CREATE INDEX IF NOT EXISTS intel_alias_code ON intel_security_aliases(normalized_code,exchange)')
        conn.execute('CREATE INDEX IF NOT EXISTS intel_label_target ON intel_labels(scope,target)')

    def _create_or_migrate(self):
        with self.connect() as conn:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='intel_documents'").fetchone()
            if not exists:
                self._create_documents(conn)
                self._create_market_tables(conn)
                conn.execute('CREATE TABLE IF NOT EXISTS intel_schema_version(version INTEGER NOT NULL)')
                conn.execute('INSERT INTO intel_schema_version VALUES (?)', (self.SCHEMA_VERSION,))
                return

            version_table=self._has_sql_table(conn,'intel_schema_version')
            previous_version=conn.execute('SELECT MAX(version) FROM intel_schema_version').fetchone()[0] if version_table else 0

            columns = {row[1] for row in conn.execute('PRAGMA table_info(intel_documents)')}
            needs_document_upgrade=not {'market','exchange','security_id'}<=columns
            if 'market' not in columns:
                conn.execute("ALTER TABLE intel_documents ADD COLUMN market TEXT NOT NULL DEFAULT ''")
            if 'exchange' not in columns:
                conn.execute("ALTER TABLE intel_documents ADD COLUMN exchange TEXT NOT NULL DEFAULT ''")
            if 'security_id' not in columns:
                conn.execute("ALTER TABLE intel_documents ADD COLUMN security_id TEXT NOT NULL DEFAULT ''")
            if needs_document_upgrade:
                self._upgrade_documents(conn)
            source_old=self._has_sql_table(conn,'intel_source_items') and 'security_id' not in {r[1] for r in conn.execute('PRAGMA table_info(intel_source_items)')}
            observations_old=self._has_sql_table(conn,'intel_observations') and 'security_id' not in {r[1] for r in conn.execute('PRAGMA table_info(intel_observations)')}
            self._rebuild_source_items(conn)
            self._rebuild_observations(conn)
            if needs_document_upgrade or source_old or observations_old:
                self._migrate_label_targets(conn)
            self._create_market_tables(conn)
            self._backfill_security_aliases(conn)
            if not previous_version or previous_version<3:
                self._reclassify_existing_quality(conn)
            conn.execute('CREATE TABLE IF NOT EXISTS intel_schema_version(version INTEGER NOT NULL)')
            conn.execute('DELETE FROM intel_schema_version')
            conn.execute('INSERT INTO intel_schema_version VALUES (?)', (self.SCHEMA_VERSION,))

    @staticmethod
    def _reclassify_existing_quality(conn):
        """Backfill quality findings without discarding the source PDF extraction."""
        rows=conn.execute("SELECT * FROM intel_documents WHERE parse_status='extracted'").fetchall()
        for row in rows:
            report=quality_report(row['raw_content'])
            if report['status']!='low_quality':
                continue
            payload=json.loads(row['payload'])
            labels=[label for label in payload.get('labels',[])
                    if label.get('evidence',{}).get('field')!='clean_content']
            payload['parse_status']='low_quality'
            payload['clean_content']=''
            payload['labels']=labels
            payload['quality_report']=report
            fingerprint=content_hash(row['stock_code'],row['title'],row['raw_content'],row['security_id'],row['source'])
            exists=conn.execute('SELECT id FROM intel_documents WHERE content_hash=? AND id<>?',(fingerprint,row['id'])).fetchone()
            if exists:
                fingerprint=hashlib.sha256(f'{fingerprint}:quality-backfill:{row["id"]}'.encode()).hexdigest()
            conn.execute('''UPDATE intel_documents SET content_hash=?,clean_content='',parse_status=?,payload=?
                WHERE id=?''',(fingerprint,'low_quality',json.dumps(payload,ensure_ascii=False),row['id']))
            conn.execute('DELETE FROM intel_labels WHERE document_id=?',(row['id'],))
            for label in labels:
                conn.execute('INSERT OR IGNORE INTO intel_labels VALUES (?,?,?,?)',
                    (row['id'],label['scope'],label['target'],json.dumps(label,ensure_ascii=False)))

    @staticmethod
    def _has_sql_table(conn, name):
        return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None

    @staticmethod
    def _backfill_security_aliases(conn):
        columns={r[1] for r in conn.execute('PRAGMA table_info(intel_security_aliases)')}
        if 'alias_market' not in columns:
            conn.execute("ALTER TABLE intel_security_aliases ADD COLUMN alias_market TEXT NOT NULL DEFAULT ''")
        if 'alias_exchange' not in columns:
            conn.execute("ALTER TABLE intel_security_aliases ADD COLUMN alias_exchange TEXT NOT NULL DEFAULT ''")
        for row in conn.execute('SELECT stock_code,market,exchange,security_id,payload FROM intel_documents WHERE security_id<>""').fetchall():
            payload=json.loads(row['payload'])
            aliases=set(payload.get('security_aliases') or [])
            alias_exchanges=payload.get('security_alias_exchanges') or {}
            if row['stock_code']:
                aliases.add(row['stock_code'])
            for alias in aliases:
                normalized=normalize_code(alias)
                if normalized:
                    alias_exchange=alias_exchanges.get(normalized,alias_exchanges.get(alias,row['exchange']))
                    alias_market='HK' if alias_exchange=='HKEX' else 'CN_NEEQ' if alias_exchange=='NEEQ' else 'CN_A'
                    conn.execute('''INSERT INTO intel_security_aliases
                        (security_id,market,exchange,alias,normalized_code,alias_market,alias_exchange) VALUES (?,?,?,?,?,?,?)
                        ON CONFLICT(security_id,alias) DO UPDATE SET normalized_code=excluded.normalized_code,
                        alias_market=excluded.alias_market,alias_exchange=excluded.alias_exchange''',
                        (row['security_id'],row['market'],row['exchange'],alias,normalized,alias_market,alias_exchange))

    def source_check_details(self, source, security_id, page, days, max_age_seconds, now=None):
        now = now or datetime.now(timezone.utc)
        with self.connect() as conn:
            row=conn.execute('''SELECT checked_at,source_total,has_more FROM intel_source_checks
                WHERE source=? AND security_id=? AND page=? AND days=?''',
                (source,security_id,page,days)).fetchone()
        if not row:
            return False
        try:
            checked=datetime.fromisoformat(row['checked_at'].replace('Z','+00:00'))
            if checked.tzinfo is None:
                checked=checked.replace(tzinfo=timezone.utc)
            age=(now-checked.astimezone(timezone.utc)).total_seconds()
            return dict(row) if 0 <= age < max_age_seconds else None
        except (ValueError,TypeError):
            return None

    def source_check_recent(self, source, security_id, page, days, max_age_seconds, now=None):
        return self.source_check_details(source,security_id,page,days,max_age_seconds,now) is not None

    def mark_source_check(self, source, security_id, page, days, source_total=None, has_more=False, checked_at=None):
        checked_at=checked_at or datetime.now(timezone.utc).isoformat()
        with self.connect() as conn:
            conn.execute('''INSERT INTO intel_source_checks
                (source,security_id,page,days,checked_at,source_total,has_more)
                VALUES (?,?,?,?,?,?,?) ON CONFLICT(source,security_id,page,days)
                DO UPDATE SET checked_at=excluded.checked_at,source_total=excluded.source_total,
                has_more=excluded.has_more''',
                (source,security_id,page,days,checked_at,source_total,int(bool(has_more))))

    @staticmethod
    def _upgrade_documents(conn):
        rows = conn.execute('SELECT * FROM intel_documents ORDER BY id').fetchall()
        # Move hashes out of the existing UNIQUE namespace before assigning market-aware digests.
        conn.execute("UPDATE intel_documents SET content_hash='__market_migration__'||id")
        for row in rows:
            payload = json.loads(row['payload'])
            code = row['stock_code']
            market = row['market'] or payload.get('market', '')
            exchange = row['exchange'] or payload.get('exchange', '')
            security_id = row['security_id'] or payload.get('security_id', '')
            if not security_id and code:
                market, exchange, security_id = identify_security(code, '港股' if len(code) <= 5 else 'A股', '', row['source'])
            if not code:
                market, exchange, security_id = '', '', ''
            payload.update(market=market, exchange=exchange, security_id=security_id)
            aliases = payload.get('security_aliases') or ([code] if code else [])
            payload['security_aliases'] = aliases
            identity = row['clean_content'] if row['parse_status'] == 'extracted' else row['raw_content']
            if not identity.strip():
                payload_item = payload.get('source_item_id') or str(row['id'])
                identity = f"{row['source']}:{payload_item}:{row['parse_status']}"
            digest = content_hash(code, row['title'], identity, security_id, row['source'])
            conn.execute('''UPDATE intel_documents SET content_hash=?,market=?,exchange=?,security_id=?,payload=? WHERE id=?''',
                         (digest, market, exchange, security_id, json.dumps(payload, ensure_ascii=False), row['id']))

    @staticmethod
    def _rebuild_source_items(conn):
        if not ContentStore._has_sql_table(conn,'intel_source_items'):
            return
        columns = {row[1] for row in conn.execute('PRAGMA table_info(intel_source_items)')}
        if 'security_id' in columns:
            return
        conn.execute('ALTER TABLE intel_source_items RENAME TO intel_source_items_v1')
        conn.execute('''CREATE TABLE intel_source_items (
            source TEXT NOT NULL, source_item_id TEXT NOT NULL, security_id TEXT NOT NULL,
            document_id INTEGER NOT NULL REFERENCES intel_documents(id), metadata_hash TEXT NOT NULL,
            PRIMARY KEY(source,security_id,source_item_id))''')
        conn.execute('''INSERT INTO intel_source_items(source,source_item_id,security_id,document_id,metadata_hash)
            SELECT s.source,s.source_item_id,d.security_id,s.document_id,s.metadata_hash
            FROM intel_source_items_v1 s JOIN intel_documents d ON d.id=s.document_id''')
        conn.execute('DROP TABLE intel_source_items_v1')

    @staticmethod
    def _rebuild_observations(conn):
        if not ContentStore._has_sql_table(conn,'intel_observations'):
            return
        columns = {row[1] for row in conn.execute('PRAGMA table_info(intel_observations)')}
        if 'security_id' in columns:
            return
        conn.execute('ALTER TABLE intel_observations RENAME TO intel_observations_v1')
        conn.execute('''CREATE TABLE intel_observations (
            source TEXT NOT NULL, source_item_id TEXT NOT NULL, security_id TEXT NOT NULL,
            document_id INTEGER NOT NULL REFERENCES intel_documents(id), raw_hash TEXT NOT NULL,
            raw_content TEXT NOT NULL, url TEXT NOT NULL, published_raw TEXT NOT NULL, fetched_at TEXT NOT NULL,
            PRIMARY KEY(source,security_id,source_item_id,document_id,raw_hash))''')
        conn.execute('''INSERT INTO intel_observations(source,source_item_id,security_id,document_id,raw_hash,raw_content,url,published_raw,fetched_at)
            SELECT o.source,o.source_item_id,d.security_id,o.document_id,o.raw_hash,o.raw_content,o.url,o.published_raw,o.fetched_at
            FROM intel_observations_v1 o JOIN intel_documents d ON d.id=o.document_id''')
        conn.execute('DROP TABLE intel_observations_v1')

    @staticmethod
    def _migrate_label_targets(conn):
        rows=conn.execute('''SELECT l.document_id,l.scope,l.target,l.payload,d.security_id,d.stock_code,d.market,d.exchange
            FROM intel_labels l JOIN intel_documents d ON d.id=l.document_id WHERE l.scope='stock' ''').fetchall()
        for row in rows:
            if not row['security_id'] or row['target']==row['security_id']:
                continue
            payload=json.loads(row['payload'])
            payload['target']=row['security_id']
            payload.setdefault('evidence',{}).update({'market':row['market'],'exchange':row['exchange'],'security_id':row['security_id']})
            conn.execute('UPDATE intel_labels SET target=?,payload=? WHERE document_id=? AND scope=? AND target=?',
                         (row['security_id'],json.dumps(payload,ensure_ascii=False),row['document_id'],row['scope'],row['target']))

    def _import_legacy(self):
        with self.connect() as conn:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='announcements'").fetchone()
            rows = conn.execute('SELECT * FROM announcements').fetchall() if exists else []
        for row in rows:
            if self.get(row['source'], row['announcement_id']):
                continue
            status = quality_status(row['raw_text']) if row['parse_status'] == 'extracted' else row['parse_status']
            cleaned, actions = clean_content(row['raw_text'], 'pdf') if status == 'extracted' else ('', [])
            market,exchange,security_id=identify_security(row['stock_code'],'A股') if row['stock_code'] else ('','','')
            self.ingest(IntelContent(source_item_id=row['announcement_id'], stock_code=row['stock_code'],
                company_name=row['company_name'], source=row['source'], title=row['title'],
                raw_content=row['raw_text'], clean_content=cleaned, url=row['source_url'],
                published_at=row['published_at'] or None, fetched_at=row['fetched_at'],
                parse_status=status, announcement_type=row['announcement_type'], cleaning_actions=actions,
                market=market,exchange=exchange,security_id=security_id,
                labels=classify(row['title'], cleaned, row['stock_code'], row['company_name'],security_id=security_id,market=market,exchange=exchange)))

    @staticmethod
    def decode(row):
        item = json.loads(row['payload'])
        item.update(id=row['id'], content_hash=row['content_hash'], market=row['market'],
                    exchange=row['exchange'],security_id=row['security_id'])
        if item.get('parse_status')=='low_quality':
            item['raw_content_available']=bool(item.get('raw_content'))
            item['raw_content']=''
        item.update(announcement_id=item['source_item_id'], raw_text=item['raw_content'],
                    clean_text=item['clean_content'], source_url=item['url'])
        return item

    def get(self, source, source_item_id, security_id=''):
        with self.connect() as conn:
            sql='''SELECT d.*,s.metadata_hash AS current_metadata_hash FROM intel_documents d
                JOIN intel_source_items s ON d.id=s.document_id WHERE s.source=? AND s.source_item_id=?'''
            args=[source,source_item_id]
            if security_id:
                sql+=' AND s.security_id=?';args.append(security_id)
            row = conn.execute(sql+' ORDER BY d.id LIMIT 1',args).fetchone()
            if not row:
                return None
            result = self.decode(row)
            result['metadata_hash'] = row['current_metadata_hash']
            return result

    def ingest(self, item: IntelContent) -> tuple[bool, int]:
        item.stock_code = normalize_code(item.stock_code)
        if item.stock_code and not item.security_id:
            item.market,item.exchange,item.security_id=identify_security(item.stock_code,'港股' if len(item.stock_code)<=5 else 'A股', '',item.source)
        for label in item.labels:
            if label.get('scope')=='stock' and item.security_id:
                label['target']=item.security_id
                label.setdefault('evidence',{}).update({'market':item.market,'exchange':item.exchange,'security_id':item.security_id})
        identity = item.clean_content if item.parse_status == 'extracted' else item.raw_content
        if not identity.strip():
            identity = f'{item.source}:{item.source_item_id}:{item.parse_status}'
        fingerprint = content_hash(item.stock_code, item.title, identity, item.security_id, item.source)
        payload = json.dumps(asdict(item), ensure_ascii=False)
        raw_hash = hashlib.sha256(item.raw_content.encode()).hexdigest()
        with self.connect() as conn:
            cur = conn.execute('''INSERT INTO intel_documents
                (content_hash,stock_code,company_name,title,source,raw_content,clean_content,url,
                 published_at,fetched_at,parse_status,payload,market,exchange,security_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(content_hash) DO NOTHING''',
                (fingerprint,item.stock_code,item.company_name,item.title,item.source,item.raw_content,item.clean_content,
                 item.url,item.published_at,item.fetched_at,item.parse_status,payload,item.market,item.exchange,item.security_id))
            inserted = cur.rowcount == 1
            doc_id = conn.execute('SELECT id FROM intel_documents WHERE content_hash=?', (fingerprint,)).fetchone()[0]
            conn.execute('''INSERT INTO intel_source_items(source,source_item_id,security_id,document_id,metadata_hash)
                VALUES (?,?,?,?,?) ON CONFLICT(source,security_id,source_item_id) DO UPDATE SET
                document_id=excluded.document_id,metadata_hash=excluded.metadata_hash''',
                (item.source,item.source_item_id,item.security_id,doc_id,item.metadata_hash))
            conn.execute('''INSERT OR IGNORE INTO intel_observations
                (source,source_item_id,security_id,document_id,raw_hash,raw_content,url,published_raw,fetched_at)
                VALUES (?,?,?,?,?,?,?,?,?)''',
                (item.source,item.source_item_id,item.security_id,doc_id,raw_hash,item.raw_content,item.url,item.published_raw,item.fetched_at))
            alias_exchanges=item.security_alias_exchanges or {}
            for alias in set(item.security_aliases or []) | ({item.stock_code} if item.stock_code else set()):
                code=normalize_code(alias)
                if not code:
                    continue
                _,hint=parse_security_query(alias)
                alias_exchange=hint or alias_exchanges.get(code,alias_exchanges.get(alias,item.exchange))
                alias_market='HK' if alias_exchange=='HKEX' else 'CN_NEEQ' if alias_exchange=='NEEQ' else 'CN_A'
                conn.execute('''INSERT INTO intel_security_aliases
                    (security_id,market,exchange,alias,normalized_code,alias_market,alias_exchange) VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(security_id,alias) DO UPDATE SET normalized_code=excluded.normalized_code,
                    alias_market=excluded.alias_market,alias_exchange=excluded.alias_exchange''',
                    (item.security_id,item.market,item.exchange,alias,code,alias_market,alias_exchange))
            for label in item.labels:
                conn.execute('INSERT OR IGNORE INTO intel_labels VALUES (?,?,?,?)',
                    (doc_id,label['scope'],label['target'],json.dumps(label,ensure_ascii=False)))
            return inserted, doc_id

    @staticmethod
    def _score_relevance(item, terms, security_id='', now=None):
        now=now or datetime.now(timezone.utc)
        clean_terms=[]
        for term in terms:
            value=str(term).strip().casefold()
            if value and value not in clean_terms:
                clean_terms.append(value)
        title=(item.get('title') or '').casefold()
        body=(item.get('clean_content') or '').casefold()
        title_hits=[term for term in clean_terms if term in title]
        body_hits=[term for term in clean_terms if term in body]
        security_match=bool(security_id and item.get('security_id')==security_id)
        security_points=5 if security_match else 0
        title_points=min(10,5*len(title_hits))
        body_points=min(6,2*len(body_hits))
        freshness_points=0.0
        age_hours=None
        time_basis='unknown'
        published=item.get('published_at')
        precision=item.get('time_precision') or 'unknown'
        if published:
            try:
                stamp=datetime.fromisoformat(str(published).replace('Z','+00:00'))
                if precision=='day' or len(str(published))==10:
                    age_hours=max(0.0,(now.date()-stamp.date()).days*24.0)
                    time_basis='published_day'
                else:
                    if stamp.tzinfo is None:
                        stamp=stamp.replace(tzinfo=timezone.utc)
                    age_hours=max(0.0,(now-stamp.astimezone(timezone.utc)).total_seconds()/3600)
                    time_basis='published_'+precision
                freshness_points=round(3*max(0.0,1.0-age_hours/24.0),2)
            except (ValueError,TypeError,OverflowError):
                time_basis='invalid_published_time'
        breakdown={
            'security_match':{'points':security_points,'matched':security_match,'security_id':security_id or None},
            'title_keywords':{'points':title_points,'matched_terms':title_hits,'weight_per_term':5,'cap':10},
            'body_keywords':{'points':body_points,'matched_terms':body_hits,'weight_per_term':2,'cap':6},
            'freshness':{'points':freshness_points,'age_hours':round(age_hours,2) if age_hours is not None else None,
                         'max_points':3,'window_hours':24,'basis':time_basis},
            'popularity':{'points':0,'status':'not_available'},
        }
        item['relevance_score']=round(security_points+title_points+body_points+freshness_points,2)
        item['freshness_score']=freshness_points
        item['relevance_breakdown']=breakdown
        return item

    def query(self, query='', source='', limit=20, offset=0, scope='', target='', sort='time', market='', security_id='', keywords=''):
        clauses,args=[],[]
        normalized,hint=parse_security_query(query)
        if normalized:
            escaped=normalized.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            clauses.append('''(d.stock_code=? OR EXISTS (SELECT 1 FROM intel_security_aliases a
                WHERE a.security_id=d.security_id AND a.normalized_code=?) OR
                d.company_name LIKE ? ESCAPE '\\' OR d.title LIKE ? ESCAPE '\\' OR d.clean_content LIKE ? ESCAPE '\\')''')
            args.extend([normalized,normalized,*[f'%{escaped}%']*3])
        if hint:
            clauses.append('''(d.exchange=? OR EXISTS (SELECT 1 FROM intel_security_aliases ah
                WHERE ah.security_id=d.security_id AND ah.normalized_code=? AND ah.alias_exchange=?))''')
            args.extend([hint,normalized,hint])
        if market:
            clauses.append('d.market=?');args.append(market)
        if security_id:
            clauses.append('d.security_id=?');args.append(security_id)
            clauses.append("EXISTS (SELECT 1 FROM intel_labels sl WHERE sl.document_id=d.id AND sl.scope='stock' AND sl.target=d.security_id)")
        if source=='cninfo':source='巨潮资讯网'
        if source=='juflow':
            clauses.append("EXISTS (SELECT 1 FROM intel_observations o WHERE o.document_id=d.id AND o.source IN ('有知有行','淘股吧'))")
        elif source and source!='all':
            clauses.append('EXISTS (SELECT 1 FROM intel_observations o WHERE o.document_id=d.id AND o.source=?)');args.append(source)
        if scope:
            condition='l.document_id=d.id AND l.scope=?';args.append(scope)
            if target:
                target_code,target_hint=parse_security_query(target)
                if scope=='stock' and target_code:
                    clauses.append('EXISTS (SELECT 1 FROM intel_labels l WHERE '+condition+
                                   ' AND (l.target=d.security_id OR EXISTS (SELECT 1 FROM intel_security_aliases a WHERE a.security_id=d.security_id AND a.normalized_code=?)))')
                    args.append(target_code)
                    if target_hint:
                        clauses.append('d.exchange=?');args.append(target_hint)
                else:
                    condition+=' AND l.target=?';args.append(target)
                    clauses.append('EXISTS (SELECT 1 FROM intel_labels l WHERE '+condition+')')
            else:
                clauses.append('EXISTS (SELECT 1 FROM intel_labels l WHERE '+condition+')')
        where=' WHERE '+' AND '.join(clauses) if clauses else ''
        order='ASC' if sort=='time_asc' else 'DESC'
        with self.connect() as conn:
            total=conn.execute('SELECT COUNT(*) FROM intel_documents d'+where,args).fetchone()[0]
            sql='SELECT d.* FROM intel_documents d'+where+f' ORDER BY (d.published_at IS NULL),julianday(d.published_at) {order},d.id {order}'
            if sort!='relevance':
                rows=conn.execute(sql+' LIMIT ? OFFSET ?',[*args,limit,offset]).fetchall()
            else:
                rows=conn.execute(sql,args).fetchall()
            items=[]
            for row in rows:
                item=self.decode(row)
                item['provenance']=[dict(r) for r in conn.execute('''SELECT source,source_item_id,security_id,url,published_raw,fetched_at
                    FROM intel_observations WHERE document_id=? ORDER BY fetched_at''',(row['id'],))]
                item['labels']=[json.loads(r[0]) for r in conn.execute('SELECT payload FROM intel_labels WHERE document_id=?',(row['id'],))]
                item['security_aliases']=[r[0] for r in conn.execute('SELECT alias FROM intel_security_aliases WHERE security_id=? ORDER BY alias',(row['security_id'],))]
                terms=[*re.split(r'[|,，、\s]+',query),*re.split(r'[|,，、\s]+',keywords)]
                items.append(self._score_relevance(item,terms,security_id))
            if sort=='relevance':
                items.sort(key=lambda item:(item['relevance_score'],item.get('published_at') or '',item['id']),reverse=True)
                items=items[offset:offset+limit]
            return items,total
