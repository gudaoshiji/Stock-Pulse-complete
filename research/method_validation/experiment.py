"""Small offline method comparisons on 13 existing real records, not a system integration.

Controlled text views are explicitly separate from collected records. No gold
human labels, classifier accuracy estimates, network requests or model calls.
"""
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'research' / 'juflow'))
import intel_pipeline as prior
import study
from bs4 import BeautifulSoup
from backend.app.intel.cleaner import clean_pdf_text

OUT = Path(__file__).resolve().parent / 'private'
VERSION = 'method-validation-1'
CUES = ['不构成', '仅供参考', '盈亏自负', '风险', '不超过', '不低于', '不含', '可能', '尚需']
# Preserve numeric/units and date strings; isolated counts in social handles are not financial tokens.
NUMBER_UNIT = re.compile(r'\d[\d,]*(?:\.\d+)?[ \t\n]*(?:万亿元|亿元|万元|元/股|元|万股|股|%|％|年|月|日)')


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric_units(text):
    return Counter(re.sub(r'\s+', '', token).replace('％', '%') for token in NUMBER_UNIT.findall(text))


def basic(text):
    return '\n'.join(re.sub(r'[ \t\u00a0]+', ' ', line).strip()
                     for line in text.replace('\r\n', '\n').splitlines() if line.strip())


def source_clean(row):
    log = []
    if study.quality(row['raw_text'])['flags']:
        return row['raw_text'], [{'action': 'quarantine_keep_raw', 'basis': 'preclean_character_quality'}]
    if row['platform'] in ('taoguba', 'youzhiyouxing'):
        soup = BeautifulSoup(row['raw_html'], 'lxml')
        for element in soup.select('script,style,noscript'):
            log.append({'action': 'drop_noncontent_tag', 'tag': element.name})
            element.decompose()
        for anchor in soup.select('a[href]'):
            from urllib.parse import urljoin, urlsplit
            path = urlsplit(urljoin(row['source_url'], anchor['href'])).path
            if (path.startswith('/blog/') or path == '/user/blog/atname') and anchor.get_text(strip=True).startswith('@'):
                log.append({'action': 'separate_social_mention', 'text': anchor.get_text(strip=True), 'href': anchor['href']})
                anchor.replace_with(' ')
        from app.services.text_utils import split_article_text
        text, _ = split_article_text(str(soup), None)
        return text, log
    text = basic(row['raw_text'])
    lines = text.splitlines()
    # Only an obvious initial page marker directly before issuer/security header.
    # Internal standalone numbers are retained without PDF page-coordinate evidence.
    if row['platform'] == 'cninfo' and len(lines) > 1 and lines[0] == '1' and lines[1].startswith(('证券代码', '证券简称')):
        log.append({'action': 'drop_initial_page_marker', 'line': '1', 'basis': 'first_line_before_security_header'})
        lines = lines[1:]
    return '\n'.join(lines), log


def retention(raw, cleaned):
    return {'chars': len(cleaned),
            'missing_numeric_unit_tokens': dict(numeric_units(raw) - numeric_units(cleaned)),
            'added_numeric_unit_tokens': dict(numeric_units(cleaned) - numeric_units(raw)),
            'cue_counts': {cue: {'before': raw.count(cue), 'after': cleaned.count(cue)} for cue in CUES},
            'lost_cues': {cue: raw.count(cue) - cleaned.count(cue) for cue in CUES if raw.count(cue) > cleaned.count(cue)},
            'control_metrics': study.quality(cleaned)}


def dedup_decision(a, b, issuer_a=None, issuer_b=None):
    score = prior.similarity(a, b)
    if a == b:
        return {'decision': 'exact_duplicate', 'similarity': score, 'action': 'retain_one_content_all_observations'}
    if prior.normalized_text(a) == prior.normalized_text(b):
        return {'decision': 'format_duplicate', 'similarity': score, 'action': 'retain_raw_and_group'}
    if issuer_a and issuer_b and issuer_a != issuer_b:
        return {'decision': 'different_issuer_not_same_event', 'similarity': score, 'action': 'keep_separate'}
    changed = numeric_units(a) != numeric_units(b) or any(a.count(cue) != b.count(cue) for cue in CUES)
    if changed:
        return {'decision': 'content_change_needs_review', 'similarity': score, 'action': 'keep_both_no_auto_merge',
                'removed_tokens': dict(numeric_units(a) - numeric_units(b)),
                'added_tokens': dict(numeric_units(b) - numeric_units(a))}
    if score >= .65:
        return {'decision': 'near_duplicate_candidate', 'similarity': score, 'action': 'keep_both_pending_review'}
    return {'decision': 'distinct_or_unresolved', 'similarity': score, 'action': 'keep_both'}


def dedup_cases(rows, leads):
    byid = {row['sample_id']: row for row in rows}
    title_row = byid['eastmoney_202612063948526067']
    archived = []
    for name in ['eastmoney_news_name.json', 'eastmoney_news_code.json']:
        envelope = study.read_json(ROOT / 'research/a_share_intel/samples' / name)
        record = next(x for x in json.loads(envelope['raw_response_body'])['data']['list']
                      if str(x['code']) == title_row['sample_id'].split('_', 1)[1])
        archived.append(record['title'] + '\n' + record['summary'])
    base = byid['cninfo_1225704396']['raw_text']
    first_at = base.index('截至2026年11月30日')
    next_at = base.index('截至本公告披露日', first_at)
    end = base.index('二、回购公司股份的合法合规性说明', next_at)
    snapshot_a, snapshot_b = base[first_at:next_at].strip(), base[next_at:end].strip()
    # These are actual different source paragraphs, not independent fetched posts.
    cases = [
        ('D1', 'two_actual_archived_responses', archived[0], archived[1], None, None,
         'exact_duplicate', 'Same source article and body in two independently saved real query responses.'),
        ('D2', 'controlled_whitespace_variant', base, base.replace('\n', '  \n\n'), '300750', '300750',
         'format_duplicate', 'Controlled formatting only; not an additional collected article.'),
        ('D3', 'two_views_of_one_actual_paragraph', snapshot_a, snapshot_a + '\n本段摘自公告原文。', '300750', '300750',
         'near_duplicate_candidate', 'Appended editorial wrapper is synthetic and explicitly identified; source facts unchanged.'),
        ('D4', 'two_actual_source_paragraphs', snapshot_a, snapshot_b, '300750', '300750',
         'content_change_needs_review', 'Month-end versus disclosure-date quantities/amounts differ within the same real PDF; retain both.'),
        ('D5', 'actual_excerpt_plus_actual_new_paragraph', snapshot_a, snapshot_a + '\n' + snapshot_b, '300750', '300750',
         'content_change_needs_review', 'Controlled excerpt coverage expansion using only genuine source paragraphs, not a newly fetched news update.'),
        ('D6', 'two_distinct_real_announcements', byid['cninfo_1225704152']['raw_text'], base, '000858', '300750',
         'different_issuer_not_same_event', 'Similar buyback templates, different issuers, numbers and actions.'),
    ]
    outputs = []
    for cid, kind, a, b, ia, ib, expectation, basis in cases:
        baseline = 'merge' if prior.similarity(a, b) >= .65 else 'separate'
        decision = dedup_decision(a, b, ia, ib)
        outputs.append({'case_id': cid, 'input_kind': kind, 'expectation_type': 'experiment_construction_or_assistant_evidence_review_not_human_gold',
                        'expected_behavior': expectation, 'basis': basis, 'left': a, 'right': b,
                        'source_ids': ['cninfo_1225704396'] if cid in ('D2', 'D3', 'D4', 'D5') else
                                      ['cninfo_1225704152', 'cninfo_1225704396'] if cid == 'D6' else [title_row['sample_id']],
                        'naive_similarity_threshold_065': baseline,
                        'guarded_method': decision, 'matches_case_expectation': decision['decision'] == expectation})
    allpairs = [{'left': a['document_id'], 'right': b['document_id'],
                 **dedup_decision(a['analysis_text'], b['analysis_text'], a.get('declared_stock'), b.get('declared_stock'))}
                for a, b in combinations(leads, 2) if a['quality_status'] != 'low_quality' and b['quality_status'] != 'low_quality']
    return outputs, allpairs


REVIEW = {
    'yzyx_sample': ('投资文化背景，不是具体早期事件', '无市场/行业/个股候选合理；金融教育不应强行归入个股。'),
    'tgb_sample': ('市场复盘/个人交易观点候选，非已核实事实', '市场+个股多标签有文本依据，但10个名称候选含“好兄弟”误匹配；代码未核实。'),
    'cninfo_1225652625': ('发行人沟通安排，可核实披露', '600519来自证券元数据；业绩说明会不是业绩预告或市场方向信号。'),
    'cninfo_1225692801': ('分红安排，可核实披露', '600519主体关联成立；对白酒行业影响须单独论证，当前未自动扩展。'),
    'cninfo_1225692814': ('公司治理/多议案，可核实披露', '600519主体关联成立；不能从董事会决议直接推导大盘影响。'),
    'cninfo_1225704151': ('审计人员调整，可核实披露', '000858主体关联成立；标题未含审计风险结论，不能臆测风险发生。'),
    'cninfo_1225704152': ('回购进展，可核实披露', '000858主体关联成立；“A股”是股份类别，不是大盘标签。'),
    'cninfo_1225704377': ('基金备案进展，可核实披露', '300750主体关联成立；基金备案不等于新增投资收益。'),
    'cninfo_1225704396': ('回购进展，可核实披露', '300750主体关联成立；月末与披露日两组数值必须保留。'),
    'cninfo_1225704517': ('元数据可关联；正文损坏，不作语义分析', '300750仅来源元数据关联成立，默认正文检索隔离正确。'),
    'cninfo_1225708652': ('投资计划等董事会议案，可核实披露', '000858主体关联成立；存在多议案，标题单标签不足以概括影响。'),
    'eastmoney_202612063948525543': ('AI公司访谈摘要，待核实', 'MiniMax→AI行业为词典候选，不能自动关联A股供应链、行业方向或推断业绩。'),
    'eastmoney_202612063948526067': ('养殖行业报道摘要，待核实', '猪价/养殖→行业有文本依据；不能把个体养殖户说法当行业全面反转。'),
}


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    prior.study.load_upstream()
    # Freeze the baseline algorithm files, permitting only checkout newline conversion.
    baseline_files = ['research/juflow/intel_pipeline.py', 'research/juflow/study.py', 'backend/app/intel/cleaner.py']
    for path in baseline_files:
        reference = subprocess.check_output(['git', 'show', 'fb965b3:' + path], cwd=ROOT).replace(b'\r\n', b'\n')
        if (ROOT / path).read_bytes().replace(b'\r\n', b'\n') != reference:
            raise RuntimeError('Baseline file differs from fb965b3: ' + path)
    rowfile = prior.PRIVATE / 'dataset.jsonl'
    leadfile = prior.PRIVATE / 'financial_leads.jsonl'
    protected = [rowfile, leadfile, prior.PRIVATE / 'tgb_sample.body', prior.PRIVATE / 'yzyx_sample.body',
                 ROOT / 'research/a_share_intel/samples/live_validation_final.sqlite3']
    before = {str(path.relative_to(ROOT)): digest(path) for path in protected}
    rows = [json.loads(line) for line in rowfile.read_text(encoding='utf-8').splitlines()]
    leads = [json.loads(line) for line in leadfile.read_text(encoding='utf-8').splitlines()]
    assert len(rows) == len(leads) == 13
    byid = {lead['document_id']: lead for lead in leads}
    results = []
    for row in rows:
        sid, lead = row['sample_id'], byid[row['sample_id']]
        simple = basic(row['raw_text'])
        source_text, log = source_clean(row)
        stress = clean_pdf_text(row.get('juflow_clean_text', row['raw_text']))
        source = {'platform': row['platform'], 'publisher': lead['publisher'], 'url': row['source_url'],
                  'scope': row['content_scope'], 'published': lead['published'], 'modified': lead.get('modified'),
                  'hours_at_capture': lead['timeliness'].get('hours_at_capture'), 'captured_at': lead['first_fetched_at'],
                  'image_refs': len(lead['images']), 'images_downloaded': 0,
                  'content_readability': lead['quality_status'], 'verification': lead['verification_status'],
                  'relevance_assistant_review': REVIEW[sid][0]}
        comparisons = {'basic_whitespace': retention(row['raw_text'], simple),
                       'source_specific': retention(row['raw_text'], source_text),
                       'existing_pdf_cleaner_cross_source_stress': retention(row.get('juflow_clean_text', row['raw_text']), stress)}
        # Explain count alerts using saved transformation evidence, without declaring a human verdict.
        alerts = {}
        for cue, lost in comparisons['source_specific']['lost_cues'].items():
            removed = [item['text'] for item in log if item['action'] == 'separate_social_mention' and cue in item['text']]
            alerts[cue] = {'lost_count': lost, 'excluded_mention_evidence': removed,
                           'interpretation': 'count_change_in_metadata_not_necessarily_lost_claim',
                           'reviewer': 'assistant_evidence_review_not_human_annotation'}
        results.append({'sample_id': sid, 'title': row['title'], 'source': source,
                        'baseline_labels': lead['labels'], 'classification_review': {
                            'reviewer': 'assistant_code_and_text_evidence_review', 'human_annotation': False,
                            'judgment': REVIEW[sid][1], 'scope': 'association_reasonableness_not_price_impact'},
                        'raw_text': row['raw_text'], 'basic_text': simple, 'source_specific_text': source_text,
                        'stress_text': stress, 'transformation_log': log, 'comparison': comparisons,
                        'feature_alert_context': alerts})
    cases, allpairs = dedup_cases(rows, leads)
    summary = {'baseline': 'fb965b3', 'experiment_version': VERSION, 'real_sample_count': len(results),
               'new_network_requests': 0, 'new_collected_records': 0,
               'source_quality': dict(Counter(x['source']['content_readability'] for x in results)),
               'source_specific_raw_feature_alerts': [x['sample_id'] for x in results if x['comparison']['source_specific']['lost_cues']
                                              or x['comparison']['source_specific']['missing_numeric_unit_tokens']],
               'stress_risk_loss_cases': [x['sample_id'] for x in results if x['comparison']['existing_pdf_cleaner_cross_source_stress']['lost_cues']],
               'dedup_case_count': len(cases), 'case_expectations_met': sum(x['matches_case_expectation'] for x in cases),
               'real_distinct_readable_pairs': len(allpairs),
               'naive_065_merges_in_real_pairs': sum(x['similarity'] >= .65 for x in allpairs),
               'human_gold_labels': 0, 'model_calls': 0, 'accuracy_precision_recall_f1': 'not_computed_no_human_gold',
               'protected_inputs_unchanged': before == {str(path.relative_to(ROOT)): digest(path) for path in protected}}
    write('per_sample.json', results)
    write('dedup_cases.json', cases)
    write('real_pairs.json', allpairs)
    write('summary.json', summary)
    write('input_manifest.json', before)
    lines = ['# 逐条证据（本地私有）', 'AI助理依据代码与文本判读，不是人工金标准。不要公开原文或图片链接。']
    for result in results:
        lines += ['\n## ' + result['sample_id'], result['title'], result['source']['url'],
                  '\n来源/时间：\n```json\n' + json.dumps(result['source'], ensure_ascii=False, indent=2) + '\n```',
                  '\n分类证据：\n```json\n' + json.dumps(result['baseline_labels'], ensure_ascii=False, indent=2) + '\n```',
                  result['classification_review']['judgment'],
                  '\n清洗指标：\n```json\n' + json.dumps(result['comparison'], ensure_ascii=False, indent=2) + '\n```',
                  '\n原文前500字符：\n```text\n' + result['raw_text'][:500] + '\n```',
                  '\n分来源处理前500字符：\n```text\n' + result['source_specific_text'][:500] + '\n```']
    (OUT / 'PER_SAMPLE_RESULTS.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print('DEDUP', [(x['case_id'], round(x['guarded_method']['similarity'], 4), x['guarded_method']['decision'], x['matches_case_expectation']) for x in cases])
    assert summary['protected_inputs_unchanged']
    assert set(byid) == set(REVIEW), 'Every real record needs an explicit assistant review note'
    assert all(case['matches_case_expectation'] for case in cases), 'Case mismatch; do not report expectations as observed success'
    assert not any(x['comparison']['source_specific']['missing_numeric_unit_tokens'] for x in results)
    assert next(x for x in results if x['sample_id'] == 'cninfo_1225704517')['transformation_log'][0]['action'] == 'quarantine_keep_raw'


if __name__ == '__main__':
    run()
