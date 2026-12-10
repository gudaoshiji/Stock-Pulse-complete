"""Bounded JuFlow research; real content and pinned upstream files stay in private/.

Default is offline analysis of captured responses. --collect performs only the
two single-page requests in the local, manually reviewed collection_plan.json.
No cookies, login, RSSHub bypass, follow-up links, or automatic retries.
"""
import argparse
import asyncio
import dataclasses
import hashlib
import importlib.util
import json
import re
import sqlite3
import sys
import types
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = Path(__file__).resolve().parent / 'private'
sys.path.insert(0, str(ROOT / '.run' / 'juflow-research-deps'))
sys.path.insert(0, str(ROOT))
import httpx
from bs4 import BeautifulSoup


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(name, value):
    (PRIVATE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def load_upstream():
    manifest = read_json(PRIVATE / 'upstream_manifest.json')
    for path, expected in manifest['files'].items():
        if digest((PRIVATE / 'upstream' / path).read_bytes()) != expected:
            raise ValueError('Pinned upstream source hash mismatch: ' + path)
    app_root = PRIVATE / 'upstream' / 'backend' / 'app'
    for package, path in [('app', app_root), ('app.adapters', app_root / 'adapters'), ('app.services', app_root / 'services')]:
        mod = types.ModuleType(package)
        mod.__path__ = [str(path)]
        sys.modules[package] = mod
    modules = ['adapters.base', 'adapters.scraper_base', 'adapters.taoguba_adapter',
               'adapters.youzhiyouxing_adapter', 'services.text_utils']
    for suffix in modules:
        name = 'app.' + suffix
        spec = importlib.util.spec_from_file_location(name, app_root.joinpath(*suffix.split('.')).with_suffix('.py'))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return manifest


async def collect():
    from app.adapters.base import SourceInfo
    from app.adapters.scraper_base import ScraperSelectors
    from app.adapters.taoguba_adapter import TaogubaScraperAdapter
    from app.adapters.youzhiyouxing_adapter import YouzhiyouxingScraperAdapter
    plan = read_json(PRIVATE / 'collection_plan.json')
    if len(plan) > 2:
        raise ValueError('Research budget is two pages, no pagination')
    results = []
    real_client = httpx.AsyncClient
    for item in plan:
        url = item['url']
        parts = urlsplit(url)
        allowed = ((parts.hostname == 'www.tgb.cn' and parts.path.startswith('/a/')) or
                   (parts.hostname == 'youzhiyouxing.cn' and parts.path.startswith('/n/materials/')))
        if parts.scheme != 'https' or not allowed or parts.query:
            raise ValueError('Unapproved research URL')
        policy = read_json(PRIVATE / item['policy_file']) if item['policy_file'].endswith('.json') else None
        policy_text = policy['raw_text'] if policy else (PRIVATE / item['policy_file']).read_text(encoding='utf-8')
        robots = RobotFileParser()
        robots.parse(policy_text.splitlines())
        if not robots.can_fetch('*', url):
            raise ValueError('Robots rule does not permit this path')
        await asyncio.sleep(2)
        captures = []

        async def record(response):
            # Adapter does not follow redirects. At most one response for each page.
            body = await response.aread()
            if len(body) > 2 * 1024 * 1024:
                raise ValueError('Response exceeds research storage limit')
            stem = item['id']
            (PRIVATE / (stem + '.body')).write_bytes(body)
            meta = {'url': str(response.request.url), 'http_status': response.status_code,
                    'captured_at': datetime.now(timezone.utc).isoformat(),
                    'content_type': response.headers.get('content-type'),
                    'location': response.headers.get('location'), 'sha256': digest(body),
                    'byte_count': len(body), 'body_file': stem + '.body'}
            write_json(stem + '.json', meta)
            captures.append(meta)

        class RecordedClient(real_client):
            def __init__(self, *args, **kwargs):
                kwargs['event_hooks'] = {'response': [record]}
                kwargs['follow_redirects'] = False
                super().__init__(*args, **kwargs)

        sys.modules['app.adapters.scraper_base'].httpx.AsyncClient = RecordedClient
        adapter = TaogubaScraperAdapter() if item['platform'] == 'taoguba' else YouzhiyouxingScraperAdapter()
        adapter.profile_url_template = url
        adapter.selectors = ScraperSelectors(**item['selectors'])
        source = SourceInfo(platform=adapter.platform, platform_uid=item['id'], display_name=item['id'], home_url=url)
        try:
            rows = await adapter.fetch(source)
            results.append({'id': item['id'], 'mode': 'research_config_original_fetch',
                            'adapter': type(adapter).__name__, 'returned_count': len(rows),
                            'rows': [dataclasses.asdict(row) for row in rows[:2]], 'captures': captures})
        except Exception as exc:
            results.append({'id': item['id'], 'error_type': type(exc).__name__, 'captures': captures})
        finally:
            sys.modules['app.adapters.scraper_base'].httpx.AsyncClient = real_client
    write_json('configured_adapter_trials.json', results)
    print('LIVE', [(x['id'], x.get('returned_count'), x.get('error_type')) for x in results])
    if len(results) != 2 or any(x.get('error_type') or x.get('returned_count') != 1 or
                               len(x.get('captures', [])) != 1 or x['captures'][0]['http_status'] != 200
                               for x in results):
        raise RuntimeError('Live collection failed; do not treat an older cached response as this run success')


def quality(text):
    n = max(len(text), 1)
    controls = sum(unicodedata.category(ch) == 'Cc' and ch not in '\n\r\t' for ch in text)
    return {'chars': len(text), 'controls': controls, 'control_ratio': round(controls / n, 4),
            'cjk_ratio': round(sum('\u3400' <= ch <= '\u9fff' for ch in text) / n, 4),
            'replacement_chars': text.count('\ufffd'),
            'flags': ([] if text.strip() else ['empty_text']) + (['abnormal_controls'] if controls / n > .01 else [])}


def analyze():
    from app.services.text_utils import split_article_text
    samples = []
    for item in read_json(PRIVATE / 'collection_plan.json'):
        meta = read_json(PRIVATE / (item['id'] + '.json'))
        if meta['http_status'] != 200:
            continue
        raw_bytes = (PRIVATE / (item['id'] + '.body')).read_bytes()
        if digest(raw_bytes) != meta['sha256']:
            raise ValueError('Captured page hash mismatch')
        soup = BeautifulSoup(raw_bytes, 'lxml')
        body = soup.select_one(item['body_selector'])
        heading = soup.select_one(item['title_selector'])
        if body is None or heading is None:
            raise ValueError('Source selector no longer matches')
        fragment = str(body)
        plain, _ = split_article_text(fragment, None)
        # Research comparison only; do not alter production PDF cleaner or raw text.
        conservative = BeautifulSoup(fragment, 'lxml')
        for node in conservative.select('script,style,noscript'):
            node.decompose()
        text = conservative.get_text('\n', strip=True)
        text = '\n'.join(re.sub(r'[\t \u00a0]+', ' ', line).strip() for line in text.splitlines() if line.strip())
        time_node = soup.select_one(item['time_selector']) if item.get('time_selector') else None
        time_text = time_node.get_text(' ', strip=True) if time_node else ''
        samples.append({'sample_id': item['id'], 'platform': item['platform'], 'content_scope': 'public_article_body',
                        'originator_role': item['originator_role'], 'source_url': item['url'],
                        'capture': meta, 'title': heading.get_text(' ', strip=True),
                        'source_time_text': time_text, 'published_at': None, 'published_at_status': 'not_normalized',
                        'raw_html': fragment, 'raw_text': body.get_text('\n', strip=True),
                        'juflow_clean_text': plain, 'conservative_comparison_text': text,
                        'quality': quality(plain), 'parser': 'pinned JuFlow text_utils.split_article_text',
                        'notes': ['research-only selectors; not a built-in stock search', 'no classification of sentiment or stock price direction']})
    # Existing samples are reused locally, not downloaded or re-cleaned.
    db = ROOT / 'research/a_share_intel/samples/live_validation_final.sqlite3'
    db_hash = digest(db.read_bytes())
    with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        for row in conn.execute('SELECT * FROM announcements ORDER BY announcement_id'):
            row = dict(row)
            samples.append({'sample_id': 'cninfo_' + row['announcement_id'], 'platform': 'cninfo',
                            'content_scope': 'pdf_extracted_text', 'originator_role': 'listed_company',
                            'source_url': row['source_url'], 'title': row['title'], 'published_at': row['published_at'],
                            'stock_code': row['stock_code'], 'raw_text': row['raw_text'],
                            'existing_clean_text': row['clean_text'], 'production_parse_status': row['parse_status'],
                            'quality': quality(row['raw_text']), 'reused_from': str(db.relative_to(ROOT))})
    if digest(db.read_bytes()) != db_hash:
        raise ValueError('Original SQLite file changed during analysis')
    news_file = ROOT / 'research/a_share_intel/samples/eastmoney_news_name.json'
    captured = read_json(news_file)
    for row in json.loads(captured['raw_response_body'])['data']['list']:
        if row.get('mediaName') not in ['澎湃新闻', '财联社']:
            continue
        samples.append({'sample_id': 'eastmoney_' + str(row['code']), 'platform': 'eastmoney_news',
                        'content_scope': 'summary_only', 'source_url': row['uniqueUrl'], 'title': row['title'],
                        'publisher_label_from_response': row['mediaName'], 'source_time_text': row.get('showTime'),
                        'raw_text': row.get('summary', ''), 'quality': quality(row.get('summary', '')),
                        'reused_from': str(news_file.relative_to(ROOT)),
                        'notes': ['Existing whole-site stream; stock filtering failed; publisher is a response label, not independently authenticated']})
    (PRIVATE / 'dataset.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in samples), encoding='utf-8')
    summary = {'total': len(samples), 'by_platform': dict(Counter(x['platform'] for x in samples)),
               'by_scope': dict(Counter(x['content_scope'] for x in samples)),
               'quality_flags': {x['sample_id']: x['quality']['flags'] for x in samples if x['quality']['flags']},
               'original_pdf_db_sha256': db_hash, 'original_pdf_db_unchanged': True,
               'no_dataset_rows_are_synthetic': True,
               'distinct_new_body_documents': 2, 'not_a_representative_dataset': True}
    write_json('dataset_summary.json', summary)
    print('DATASET', json.dumps(summary, ensure_ascii=False))
    for sample in samples[:2]:
        print('TEXT', sample['platform'], sample['quality'], 'html', len(sample['raw_html']), 'time', sample['source_time_text'][:100])


def evaluate():
    from backend.app.intel.cleaner import clean_pdf_text
    rows = [json.loads(line) for line in (PRIVATE / 'dataset.jsonl').read_text(encoding='utf-8').splitlines()]
    def numeric_tokens(text):
        return [re.sub(r'\s+', '', value) for value in re.findall(
            r'[0-9]+(?:[.,][0-9]+)*(?:\s*(?:亿元|万元|元/股|万股|元|股|%|％|年|月|日|倍))?', text)]
    results = []
    for row in rows[:2]:
        raw, cleaned = row['raw_text'], row['juflow_clean_text']
        html = BeautifulSoup(row['raw_html'], 'lxml')
        pdf_cleaned = clean_pdf_text(cleaned)
        cues = ['不构成', '仅供参考', '盈亏自负', '风险', '计划', '可能']
        result = {'sample_id': row['sample_id'], 'raw_text_chars': len(raw), 'html_chars': len(row['raw_html']),
                  'juflow_clean_chars': len(cleaned), 'current_pdf_cleaner_chars': len(pdf_cleaned),
                  'html_tags': {tag: len(html.select(tag)) for tag in ['p', 'br', 'img', 'a', 'table']},
                  'user_profile_links': len(html.select('a[href*=blog]')),
                  'numeric_tokens_raw': len(numeric_tokens(raw)), 'numeric_tokens_juflow': len(numeric_tokens(cleaned)),
                  'numeric_token_multiset_lost': dict(Counter(numeric_tokens(raw)) - Counter(numeric_tokens(cleaned))),
                  'numeric_token_sequence_equal': numeric_tokens(raw) == numeric_tokens(cleaned),
                  'cue_counts': {cue: {'raw': raw.count(cue), 'juflow': cleaned.count(cue),
                                      'current_pdf_cleaner': pdf_cleaned.count(cue)} for cue in cues},
                  'limits': ['No image OCR', 'Numeric equality does not certify facts or units/meaning',
                             'No stock association or date-year inference has been validated']}
        results.append(result)
    # Offline replay only: real bytes from the new public profile; no fabricated HTTP content.
    from app.adapters.taoguba_adapter import TaogubaScraperAdapter
    profile = BeautifulSoup((PRIVATE / 'taoguba_profile.body').read_bytes(), 'lxml')
    adapter = TaogubaScraperAdapter()
    report = {'comparison_results': results,
              'taoguba_original_selector_matches_on_real_new_domain_page': len(profile.select(adapter.selectors.item)),
              'bad_pdf_preserved': next(row['quality'] for row in rows if row['sample_id'] == 'cninfo_1225704517'),
              'classification': 'not_run; raw sample/quality research only',
              'not_a_statistical_accuracy_estimate': True}
    write_json('quality_evaluation.json', report)
    print('EVALUATION', [(row['sample_id'], row['numeric_token_sequence_equal'], row['user_profile_links']) for row in results])
    # Private comparison excerpts can contain third-party text: never publish this file.
    excerpts = ['# Private, local-only raw/clean comparisons', 'Do not commit or redistribute.']
    for row in rows[:2]:
        excerpts += ['\n## ' + row['sample_id'], row['source_url'], '\nRaw HTML (first 600 chars):',
                     '```html\n' + row['raw_html'][:600] + '\n```', '\nPlain text from pinned JuFlow (first 500 chars):',
                     '```text\n' + row['juflow_clean_text'][:500] + '\n```']
    bad = next(row for row in rows if row['sample_id'] == 'cninfo_1225704517')
    excerpts += ['\n## Preserved bad PDF', json.dumps(bad['quality'], ensure_ascii=False),
                 '\nRaw extracted text escaped (first 160 chars):', '```\n' + ascii(bad['raw_text'][:160]) + '\n```']
    (PRIVATE / 'comparisons.md').write_text('\n'.join(excerpts), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--collect', action='store_true', help='Perform two policy-reviewed HTTP page fetches, no automatic retries')
    args = parser.parse_args()
    load_upstream()
    if args.collect:
        asyncio.run(collect())
    analyze()
    evaluate()
