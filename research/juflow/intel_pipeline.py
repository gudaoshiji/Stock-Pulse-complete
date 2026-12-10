"""Offline, evidence-bearing financial leads prototype. No HTTP and no Agent calls.

Reuses pinned JuFlow parsing and immutable captured samples. Results are private.
Labels mean textual association, never proven market impact or truth judgments.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from itertools import combinations
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent))
import study
from bs4 import BeautifulSoup

VERSION = 'leads-research-1'
PRIVATE = study.PRIVATE
SHANGHAI = timezone(timedelta(hours=8))
TARGET_RULES = {
    'market': {'CN_A': ['大盘', 'A股市场', '上证指数', '沪深300', '市场情绪', '市场5000']},
    'industry': {'agriculture_livestock': ['猪价', '生猪', '养殖'],
                 'artificial_intelligence': ['人工智能', 'MiniMax'],
                 'semiconductors': ['半导体', '芯片'],
                 'liquor': ['白酒'], 'battery': ['动力电池', '锂电池']},
}
EVENT_TERMS = {'buyback': ['回购'], 'dividend': ['利润分配', '分红'],
               'earnings_meeting': ['业绩说明会'], 'investment': ['投资基金备案', '基金完成私募'],
               'regulatory': ['行政处罚', '监管问询'], 'operating': ['产能', '订单']}
INTENT_TERMS = {'promotion_cue': ['关注我', '金粉', '打赏'],
                'personal_view_cue': ['个人思路', '复盘', '我认为'],
                'limitation_cue': ['不构成', '仅供参考', '盈亏自负', '模拟操作'],
                'uncertainty_cue': ['可能', '计划', '尚需', '预计']}


def hash_text(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def normalized_text(text):
    # Do not remove punctuation/numbers, transform units, or discard risk paragraphs.
    return re.sub(r'\s+', ' ', text).strip()


def grams(text):
    value = re.sub(r'\s+', '', text.casefold())
    return {value[i:i+2] for i in range(len(value)-1)}


def similarity(a, b):
    aa, bb = grams(a), grams(b)
    return len(aa & bb) / len(aa | bb) if aa and bb else 0.0


def parse_source_time(raw, metadata=False):
    """Keep day-only dates day-only; never fill a missing year or clock."""
    full = re.search(r'(?<!\d)(20\d{2}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2})?)', raw or '')
    if full:
        try:
            value = datetime.fromisoformat(full[1] + 'T' + full[2]).replace(tzinfo=SHANGHAI)
            return {'value': value.isoformat(), 'precision': 'second' if len(full[2]) == 8 else 'minute',
                    'timezone_basis': 'source_site_CN_assumption', 'raw': full[0]}
        except ValueError:
            pass
    if metadata and re.fullmatch(r'20\d{2}-\d{2}-\d{2}', raw or ''):
        try:
            datetime.strptime(raw, '%Y-%m-%d')
            return {'value': raw, 'precision': 'day', 'timezone_basis': 'not_supplied', 'raw': raw}
        except ValueError:
            pass
    return {'value': None, 'precision': 'unknown', 'timezone_basis': 'unknown', 'raw': raw or ''}


def evidence(text, term, field):
    start = text.find(term)
    return {'field': field, 'start': start, 'end': start + len(term), 'text': term}


def annotate(doc, stock_names):
    labels, cues = [], []
    fields = [('title', doc['title'])]
    if doc['quality_status'] == 'usable_text':
        fields.append(('analysis_text', doc['analysis_text']))
    for scope, targets in TARGET_RULES.items():
        for target, terms in targets.items():
            match = next(((field, text, word) for field, text in fields for word in terms if word in text), None)
            if match:
                field, text, word = match
                labels.append({'scope': scope, 'target': target, 'basis': 'dictionary_mention',
                               'status': 'candidate_association', 'evidence': evidence(text, word, field)})
    for code, name in stock_names.items():
        match = next(((field, text, word) for field, text in fields for word in [name, code] if word in text), None)
        if doc.get('declared_stock') == code:
            labels.append({'scope': 'stock', 'target': code, 'basis': 'source_security_metadata',
                           'status': 'source_declared', 'evidence': {'field': 'declared_stock', 'text': code}})
        elif match:
            field, text, word = match
            labels.append({'scope': 'stock', 'target': code, 'basis': 'issuer_dictionary_mention',
                           'status': 'candidate_association', 'evidence': evidence(text, word, field)})
    # New codes with explicit market prefix/suffix can be retained without claiming issuer identity.
    for field, text in fields:
        for match in re.finditer(r'(?i)(?:\b(?:SH|SZ|BJ)(\d{6})\b|\b(\d{6})\.(?:SH|SZ|BJ)\b)', text):
            code = match[1] or match[2]
            if not any(label['scope'] == 'stock' and label['target'] == code for label in labels):
                labels.append({'scope': 'stock', 'target': code, 'basis': 'explicit_ticker_unresolved',
                               'status': 'needs_entity_verification', 'evidence': evidence(text, match[0], field)})
    for category, terms in INTENT_TERMS.items():
        for field, text in fields:
            for term in terms:
                if term in text:
                    cues.append({'cue': category, 'evidence': evidence(text, term, field)})
    # Event phrases in title only to avoid turning quoted past events into new events.
    events = [event for event, terms in EVENT_TERMS.items() if any(term in doc['title'] for term in terms)]
    return labels, cues, events


def extract_images(body, url):
    images = []
    for order, image in enumerate(body.select('img')):
        attrs = {key: image.get(key) for key in ['src', 'data-original', 'data-src', 'alt', 'width', 'height']}
        original = attrs['data-original'] or attrs['data-src'] or attrs['src'] or ''
        resolved = urljoin(url, original) if original else None
        if resolved and urlsplit(resolved).scheme not in ('http', 'https'):
            resolved = None
        images.append({'position': order, 'url': resolved, 'raw_attributes': attrs,
                       'acquisition_status': 'reference_only_not_downloaded', 'rights_status': 'not_confirmed',
                       'ocr_status': 'not_run', 'image_claims': [], 'completeness': 'visual_content_unverified'})
    return images


def build_document(row, stock_names, pdf_rows):
    raw_text = row['raw_text']
    text = row.get('juflow_clean_text', raw_text)
    published = {'value': None, 'precision': 'unknown', 'raw': row.get('source_time_text', '')}
    publisher = {'name': None, 'identity_status': 'not_verified'}
    images, excluded, stock_links = [], [], []
    fetched_at = row.get('capture', {}).get('captured_at')
    modified = None
    if row['platform'] in ('taoguba', 'youzhiyouxing'):
        meta = study.read_json(PRIVATE / (row['sample_id'] + '.json'))
        data = (PRIVATE / meta['body_file']).read_bytes()
        if study.digest(data) != meta['sha256']:
            raise ValueError('Response hash changed')
        fetched_at = meta['captured_at']
        soup = BeautifulSoup(data, 'lxml')
        body = soup.select_one('#first' if row['platform'] == 'taoguba' else '#zx-material-marker-root')
        images = extract_images(body, row['source_url'])
        for anchor in body.select('a[href]'):
            linked = urlsplit(urljoin(row['source_url'], anchor['href']))
            name = parse_qs(linked.query).get('stockName', [''])[0]
            if linked.hostname == 'www.tgb.cn' and linked.path == '/new/stockbar/barRedirect' and name:
                stock_links.append({'name': name, 'surface': anchor.get_text(strip=True), 'href': anchor['href']})
        working = BeautifulSoup(str(body), 'lxml')
        # Separate large @mention lists from semantic analysis, retaining raw HTML and a change record.
        for anchor in working.select('a[href]'):
            path = urlsplit(urljoin(row['source_url'], anchor.get('href', ''))).path
            if (path.startswith('/blog/') or path == '/user/blog/atname') and anchor.get_text(strip=True).startswith('@'):
                excluded.append({'reason': 'social_mention', 'text': anchor.get_text(strip=True), 'href': anchor['href']})
                anchor.replace_with(' ')
        from app.services.text_utils import split_article_text
        text, _ = split_article_text(str(working), None)
        if row['platform'] == 'taoguba':
            author = soup.select_one('.article-data a[href^="/blog/"]')
            publisher = {'name': author.get_text(strip=True) if author else None,
                         'profile_url': urljoin(row['source_url'], author['href']) if author else None,
                         'identity_status': 'page_attribution_not_identity_verified'}
            published = parse_source_time(soup.select_one('.article-data').get_text(' ', strip=True))
        else:
            author = soup.select_one('meta[property="article:author"]')
            publisher = {'name': author.get('content') if author else None,
                         'column_label': soup.select_one('.content-container > div:first-child').get_text(' ', strip=True).split()[0],
                         'identity_status': 'page_metadata_attribution'}
            date = soup.select_one('meta[property="article:published_time"]')
            published = parse_source_time(date.get('content', '') if date else '', metadata=True)
            date = soup.select_one('meta[property="article:modified_time"]')
            modified = parse_source_time(date.get('content', '') if date else '', metadata=True)
            published['basis'] = 'article:published_time; visible year omitted'
    elif row['platform'] == 'cninfo':
        saved = pdf_rows[row['sample_id']]
        publisher = {'name': saved['company_name'], 'identity_status': 'source_security_metadata'}
        published = {'value': saved['published_at'], 'precision': 'source_epoch_millisecond',
                     'raw': saved['published_at'], 'basis': 'CNINFO announcementTime converted by existing adapter'}
        fetched_at = saved['fetched_at']
    else:
        publisher = {'name': row.get('publisher_label_from_response'), 'identity_status': 'aggregator_label_only'}
        published = parse_source_time(row.get('source_time_text', ''))
        fetched_at = study.read_json(study.ROOT / row['reused_from'])['captured_at_utc']
    quality_status = 'low_quality' if study.quality(raw_text)['flags'] else 'usable_text'
    doc = {'document_id': row['sample_id'], 'source_item_id': row['sample_id'], 'platform': row['platform'],
           'originator_role': row.get('originator_role', 'media_label_not_verified'), 'publisher': publisher,
           'source_url': row['source_url'], 'title': row['title'], 'raw_text': raw_text,
           'raw_html': row.get('raw_html'), 'analysis_text': text, 'published': published, 'modified': modified,
           'first_fetched_at': fetched_at, 'declared_stock': row.get('stock_code'),
           'content_scope': row['content_scope'], 'quality_status': quality_status,
           'quality_metrics': study.quality(raw_text), 'images': images, 'excluded_from_analysis': excluded,
           'verification_status': 'formal_disclosure_only' if row['platform'] == 'cninfo' else 'pending_verification',
           'credibility': {'attribution_basis': publisher['identity_status'], 'independent_confirmation': 'not_performed',
                           'truth_label': 'not_assigned'},
           'rights': {'storage': 'local_research_only', 'redistribution': 'not_authorized',
                      'image_download': 'not_permitted_without_review'},
           'processing_version': VERSION,
           'raw_hash': hash_text(raw_text), 'text_hash': hash_text(normalized_text(text))}
    doc['labels'], doc['intent_cues'], doc['event_types'] = annotate(doc, stock_names)
    for link in stock_links:
        if not any(x['scope'] == 'stock' and x['target'] == 'name:' + link['name'] for x in doc['labels']):
            doc['labels'].append({'scope': 'stock', 'target': 'name:' + link['name'],
                                  'basis': 'source_stock_link_unresolved', 'status': 'needs_entity_verification',
                                  'evidence': {'field': 'raw_html_anchor', 'text': link['surface'], 'href': link['href']}})
    doc['relevance'] = {'status': 'candidate' if doc['labels'] else 'unresolved',
                        'basis': 'source_declared_or_dictionary_only', 'market_impact': 'not_established'}
    return doc


def time_instant(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value)
        return result.astimezone(timezone.utc) if result.tzinfo else None
    except ValueError:
        return None


def pair_relations(documents):
    relations = []
    for a, b in combinations(documents, 2):
        if 'low_quality' in (a['quality_status'], b['quality_status']):
            continue
        kind, score = None, 0
        if a['text_hash'] == b['text_hash'] and a['analysis_text'].strip():
            kind, score = 'exact_text', 1.0
        else:
            score = similarity(a['title'] + '\n' + a['analysis_text'], b['title'] + '\n' + b['analysis_text'])
            shared_targets = {(x['scope'], x['target']) for x in a['labels']} & {(x['scope'], x['target']) for x in b['labels']}
            shared_events = set(a['event_types']) & set(b['event_types'])
            if score >= .65:
                kind = 'lexical_near_duplicate_candidate'
            elif shared_targets and shared_events:
                stocks_a = {x['target'] for x in a['labels'] if x['scope'] == 'stock'}
                stocks_b = {x['target'] for x in b['labels'] if x['scope'] == 'stock'}
                if stocks_a and stocks_b and not stocks_a & stocks_b:
                    continue
                # Never auto-merge merely because two documents mention an issuer/event type.
                kind = 'same_event_candidate'
        if kind:
            relations.append({'left': a['document_id'], 'right': b['document_id'], 'kind': kind,
                              'similarity': round(score, 4),
                              'status': 'confirmed_text_equality' if kind == 'exact_text' else 'pending_review',
                              'method': 'whitespace_hash' if kind == 'exact_text' else 'character_bigram_jaccard',
                              'is_semantic_model': False})
    return relations


def representatives(documents, relations):
    groups = {doc['document_id']: doc['document_id'] for doc in documents}
    def root(key):
        while groups[key] != key:
            key = groups[key]
        return key
    for link in relations:
        if link['kind'] == 'exact_text':
            groups[root(link['right'])] = root(link['left'])
    members = defaultdict(list)
    for doc in documents:
        members[root(doc['document_id'])].append(doc)
    chosen = []
    for cluster in members.values():
        def rank(doc):
            instant = time_instant(doc['published']['value'])
            return (doc['quality_status'] != 'usable_text', doc['content_scope'] == 'summary_only',
                    -len(doc['analysis_text']), instant is None,
                    instant.isoformat() if instant else '', doc['document_id'])
        selected = min(cluster, key=rank)
        known_times = [(time_instant(doc['published']['value']), doc['document_id']) for doc in cluster]
        known_times = [(value, doc_id) for value, doc_id in known_times if value is not None]
        chosen.append({'representative_id': selected['document_id'],
                       'member_ids': [doc['document_id'] for doc in cluster],
                       'policy': 'usable_then_complete_then_longest_then_earliest_known',
                       'earliest_known_document_id': min(known_times)[1] if known_times else None,
                       'earliest_publication_caveat': 'unknown/day_only times not ordered as instants',
                       'all_sources_retained': True})
    return chosen


def enrich_temporal(documents):
    for doc in documents:
        captured = time_instant(doc['first_fetched_at'])
        published = time_instant(doc['published']['value'])
        doc['timeliness'] = {'as_of': doc['first_fetched_at'], 'hours_at_capture': None,
                             'status': 'unknown_precision', 'early_signal': 'not_established'}
        if published and captured:
            hours = (captured - published).total_seconds() / 3600
            doc['timeliness'].update(hours_at_capture=round(hours, 2),
                                     status='future_timestamp_conflict' if hours < 0 else 'measurable_at_capture')
        targets = {(x['scope'], x['target']) for x in doc['labels']}
        earlier = []
        for other in documents:
            other_time = time_instant(other['published']['value'])
            if published and other_time and other_time < published and other['quality_status'] == 'usable_text':
                if targets & {(x['scope'], x['target']) for x in other['labels']}:
                    earlier.append(other)
        unit = grams(doc['title'] + doc['analysis_text'])
        baseline = set().union(*(grams(x['title'] + x['analysis_text']) for x in earlier)) if earlier else set()
        doc['novelty'] = {'method': 'earlier_same_target_character_bigram_difference',
                          'baseline_documents': [x['document_id'] for x in earlier],
                          'status': 'low_quality_excluded' if doc['quality_status'] != 'usable_text' else
                                    ('computed_on_local_history' if earlier else 'no_comparable_history'),
                          'new_bigram_ratio': round(len(unit - baseline) / len(unit), 4)
                          if unit and earlier and doc['quality_status'] == 'usable_text' else None,
                          'is_factual_information_gain': False}


class LeadStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS documents (document_id TEXT PRIMARY KEY, platform TEXT NOT NULL,
                    title TEXT NOT NULL, quality_status TEXT NOT NULL, verification_status TEXT NOT NULL,
                    payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS labels (document_id TEXT NOT NULL REFERENCES documents(document_id),
                    scope TEXT NOT NULL, target TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(document_id,scope,target));
                CREATE INDEX IF NOT EXISTS label_lookup ON labels(scope,target);
                CREATE TABLE IF NOT EXISTS observations (observation_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(document_id), captured_at TEXT, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS media (document_id TEXT NOT NULL REFERENCES documents(document_id),
                    position INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(document_id,position));
                CREATE TABLE IF NOT EXISTS relations (left_id TEXT, right_id TEXT, kind TEXT, payload TEXT,
                    PRIMARY KEY(left_id,right_id,kind));
                CREATE TABLE IF NOT EXISTS groups (representative_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def save(self, documents, observations, relations, groups):
        inserted, duplicates = 0, 0
        with self.connect() as conn:
            for doc in documents:
                payload = json.dumps(doc, ensure_ascii=False)
                exists = conn.execute('SELECT 1 FROM documents WHERE document_id=?', (doc['document_id'],)).fetchone()
                duplicates += bool(exists)
                inserted += not bool(exists)
                conn.execute('INSERT INTO documents VALUES (?,?,?,?,?,?) ON CONFLICT(document_id) DO UPDATE SET payload=excluded.payload,quality_status=excluded.quality_status,platform=excluded.platform,title=excluded.title,verification_status=excluded.verification_status',
                             (doc['document_id'], doc['platform'], doc['title'], doc['quality_status'], doc['verification_status'], payload))
                conn.execute('DELETE FROM labels WHERE document_id=?', (doc['document_id'],))
                conn.execute('DELETE FROM media WHERE document_id=?', (doc['document_id'],))
                for label in doc['labels']:
                    conn.execute('INSERT INTO labels VALUES (?,?,?,?)', (doc['document_id'], label['scope'], label['target'], json.dumps(label, ensure_ascii=False)))
                for image in doc['images']:
                    conn.execute('INSERT INTO media VALUES (?,?,?)', (doc['document_id'], image['position'], json.dumps(image, ensure_ascii=False)))
            for obs in observations:
                conn.execute('INSERT OR IGNORE INTO observations VALUES (?,?,?,?)',
                             (obs['observation_id'], obs['document_id'], obs['captured_at'], json.dumps(obs, ensure_ascii=False)))
            # This table is a replaceable local snapshot; do not touch production announcement storage.
            conn.execute('DELETE FROM relations')
            conn.execute('DELETE FROM groups')
            for link in relations:
                conn.execute('INSERT INTO relations VALUES (?,?,?,?)', (link['left'], link['right'], link['kind'], json.dumps(link)))
            for group in groups:
                conn.execute('INSERT INTO groups VALUES (?,?)', (group['representative_id'], json.dumps(group)))
        return {'new_documents': inserted, 'existing_documents': duplicates}

    def query(self, scope, target=None, include_low_quality=False):
        if scope not in ('market', 'industry', 'stock'):
            raise ValueError('Unsupported analysis scope')
        sql = 'SELECT DISTINCT d.payload FROM documents d JOIN labels l ON d.document_id=l.document_id WHERE l.scope=?'
        args = [scope]
        if target:
            sql += ' AND l.target=?'
            args.append(target)
        if not include_low_quality:
            sql += " AND d.quality_status='usable_text'"
        sql += ' ORDER BY d.document_id'
        with self.connect() as conn:
            return [json.loads(row[0]) for row in conn.execute(sql, args)]


def run():
    study.load_upstream()  # Uses pinned hash-checked JuFlow HTML converter; no network.
    samples = [json.loads(line) for line in (PRIVATE / 'dataset.jsonl').read_text(encoding='utf-8').splitlines()]
    protected = [study.ROOT / 'research/a_share_intel/samples/live_validation_final.sqlite3', PRIVATE / 'dataset.jsonl']
    protected += [PRIVATE / name for name in ['tgb_sample.body', 'yzyx_sample.body']]
    before = {str(path): study.digest(path.read_bytes()) for path in protected}
    db = protected[0]
    with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        pdf_rows = {'cninfo_' + r['announcement_id']: dict(r) for r in conn.execute('SELECT * FROM announcements')}
    stock_names = {r['stock_code']: r['company_name'] for r in pdf_rows.values()}
    documents = [build_document(row, stock_names, pdf_rows) for row in samples]
    observations = [{'observation_id': doc['document_id'] + ':base', 'document_id': doc['document_id'],
                     'captured_at': doc['first_fetched_at'], 'basis': 'existing_immutable_sample',
                     'source_url': doc['source_url']} for doc in documents]
    # True duplicate observations: the same two articles in four already captured live API responses.
    news_ids = {doc['document_id'] for doc in documents if doc['platform'] == 'eastmoney_news'}
    for name in ['eastmoney_news_name.json', 'eastmoney_news_code.json', 'eastmoney_news_ningde.json', 'eastmoney_news_300750.json']:
        envelope = study.read_json(study.ROOT / 'research/a_share_intel/samples' / name)
        for row in json.loads(envelope['raw_response_body'])['data']['list']:
            doc_id = 'eastmoney_' + str(row['code'])
            if doc_id in news_ids:
                observations.append({'observation_id': name + ':' + doc_id, 'document_id': doc_id,
                                     'captured_at': envelope['captured_at_utc'], 'basis': 'actual_archived_response',
                                     'source_url': row['uniqueUrl'], 'query_response': name})
    enrich_temporal(documents)
    links = pair_relations(documents)
    groups = representatives(documents, links)
    store = LeadStore(PRIVATE / 'financial_leads.sqlite3')
    persisted = store.save(documents, observations, links, groups)
    # Repeatable acceptance using real documents in a fresh private temporary database.
    # Never delete or reset the existing research/production database for a test.
    with tempfile.TemporaryDirectory(prefix='lead_acceptance_', dir=PRIVATE) as folder:
        acceptance = LeadStore(Path(folder) / 'acceptance.sqlite3')
        first = acceptance.save(documents, observations, links, groups)
        second = acceptance.save(documents, observations, links, groups)
    archived_news = [obs for obs in observations if obs['basis'] == 'actual_archived_response']
    result = {'version': VERSION, 'documents': len(documents), 'observations': len(observations),
              'source_item_duplicate_observations': len(archived_news) - len({obs['document_id'] for obs in archived_news}),
              'first_save': first, 'second_save': second,
              'existing_research_store_save': persisted,
              'quality_counts': dict(Counter(doc['quality_status'] for doc in documents)),
              'label_documents': {scope: len(store.query(scope)) for scope in ['market', 'industry', 'stock']},
              'all_quality_label_documents': {scope: len(store.query(scope, include_low_quality=True)) for scope in ['market', 'industry', 'stock']},
              'multi_scope_documents': sum(len({x['scope'] for x in doc['labels']}) > 1 for doc in documents),
              'images': sum(len(doc['images']) for doc in documents),
              'relation_counts': dict(Counter(link['kind'] for link in links)),
              'novelty_computable_documents': sum(doc['novelty']['status'] == 'computed_on_local_history' for doc in documents),
              'protected_inputs_unchanged': before == {str(path): study.digest(path.read_bytes()) for path in protected},
              'new_network_requests': 0, 'image_downloads': 0, 'truth_decisions': 0, 'semantic_model_runs': 0,
              'limits': ['small convenience sample', 'not proof of lead time or price impact',
                         'dictionary labels only', 'no cross-source event truth confirmation']}
    study.write_json('financial_leads_result.json', result)
    study.write_json('financial_leads_relations.json', links)
    (PRIVATE / 'financial_leads.jsonl').write_text(''.join(json.dumps(doc, ensure_ascii=False) + '\n' for doc in documents), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    assert result['protected_inputs_unchanged']
    assert second['new_documents'] == 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', choices=['market', 'industry', 'stock'])
    parser.add_argument('--target')
    args = parser.parse_args()
    if args.scope:
        print(json.dumps(LeadStore(PRIVATE / 'financial_leads.sqlite3').query(args.scope, args.target), ensure_ascii=False, indent=2))
    else:
        run()
