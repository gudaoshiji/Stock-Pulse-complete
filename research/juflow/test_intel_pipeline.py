"""Small invented fixtures test guards only; real-sample results come from intel_pipeline.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from intel_pipeline import (LeadStore, annotate, extract_images, hash_text, normalized_text,
                            pair_relations, parse_source_time, representatives)
from bs4 import BeautifulSoup


def fixture(doc_id, stock='fixture-a', title='回购', quality='usable_text', text='test text'):
    return {'document_id': doc_id, 'platform': 'test_fixture', 'title': title,
            'quality_status': quality, 'verification_status': 'pending_verification',
            'analysis_text': text, 'text_hash': hash_text(normalized_text(text)),
            'content_scope': 'public_article_body', 'published': {'value': None},
            'labels': [{'scope': 'stock', 'target': stock}, {'scope': 'market', 'target': 'CN_A'}],
            'event_types': ['buyback'], 'images': []}


def test_no_missing_year_or_day_only_midnight_invention():
    assert parse_source_time('3月23日')['value'] is None
    assert parse_source_time('2026-03-23', metadata=True)['precision'] == 'day'
    assert parse_source_time('2026-03-23', metadata=True)['value'] == '2026-03-23'
    assert parse_source_time('2026-13-99 09:18')['value'] is None


def test_share_class_is_not_market_impact():
    doc = {'title': '关于回购A股股份', 'analysis_text': '', 'quality_status': 'usable_text'}
    labels, _, _ = annotate(doc, {})
    assert not any(x['scope'] == 'market' for x in labels)


def test_different_issuers_not_same_event_from_common_market_and_buyback():
    a = fixture('a', 'first', text='one different body')
    b = fixture('b', 'second', text='another body')
    assert pair_relations([a, b]) == []


def test_exact_duplicates_preserve_both_and_select_known_earliest():
    a, b = fixture('a'), fixture('b')
    a['published']['value'] = '2026-12-06T10:00:00+08:00'
    b['published']['value'] = '2026-12-05T10:00:00+08:00'
    links = pair_relations([a, b])
    assert links[0]['kind'] == 'exact_text'
    group = representatives([a, b], links)[0]
    assert group['representative_id'] == 'b'
    assert set(group['member_ids']) == {'a', 'b'}
    assert group['earliest_known_document_id'] == 'b'


def test_media_prefers_lazy_reference_and_does_not_claim_download_or_ocr():
    html = BeautifulSoup('<img src="/placeholder.png" data-original="https://example.invalid/real.png" alt="fixture">', 'html.parser')
    image = extract_images(html, 'https://example.invalid/post')[0]
    assert image['url'] == 'https://example.invalid/real.png'
    assert image['acquisition_status'] == 'reference_only_not_downloaded'
    assert image['ocr_status'] == 'not_run'


def test_low_quality_not_compared_or_default_retrieved(tmp_path):
    item = fixture('bad', quality='low_quality')
    assert pair_relations([item, fixture('good')]) == []
    store = LeadStore(tmp_path / 'leads.sqlite3')
    store.save([item], [], [], [])
    assert store.query('stock') == []
    assert len(store.query('stock', include_low_quality=True)) == 1


def test_persistent_idempotency_and_safe_target_lookup(tmp_path):
    path = tmp_path / 'leads.sqlite3'
    item = fixture('item')
    store = LeadStore(path)
    assert store.save([item], [], [], [])['new_documents'] == 1
    assert store.save([item], [], [], [])['new_documents'] == 0
    assert len(LeadStore(path).query('stock', 'fixture-a')) == 1
    assert store.query('stock', "' OR 1=1 --") == []
