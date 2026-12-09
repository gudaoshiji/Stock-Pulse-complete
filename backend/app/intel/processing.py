"""Small source-aware transformations validated by research/method_validation.

Keep the older cleaner unchanged so prior experiments remain reproducible.
"""
import hashlib
import html
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

SHANGHAI = timezone(timedelta(hours=8))


_EXCHANGE_HINTS = {
    'SH': 'SSE', 'SSE': 'SSE', 'SZ': 'SZSE', 'SZSE': 'SZSE',
    'BJ': 'BSE', 'BSE': 'BSE', 'NEEQ': 'NEEQ', 'HK': 'HKEX', 'HKEX': 'HKEX',
}


def parse_security_query(value: str) -> tuple[str, str | None]:
    """Preserve a market-qualified symbol as (zero-padded source code, exchange hint)."""
    original = value.strip().upper()
    match = re.fullmatch(r'(?:(SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?(\d{1,7})(?:\.(SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?', original)
    if not match:
        return value.strip(), None
    prefix, code, suffix = match.groups()
    if prefix and suffix and _EXCHANGE_HINTS[prefix] != _EXCHANGE_HINTS[suffix]:
        raise ValueError('证券代码前后交易所标识不一致')
    hint = _EXCHANGE_HINTS.get(prefix or suffix)
    if hint == 'HKEX':
        if len(code)>5:
            raise ValueError('港股代码最多5位')
        code=code.zfill(5)
    return code, hint


def normalize_code(value: str) -> str:
    code, _ = parse_security_query(value)
    return code


def identify_security(stock_code: str, category: str = '', org_id: str = '', source: str = '') -> tuple[str, str, str]:
    """Return (market, exchange, security_id) from observed CNINFO fields and codes."""
    code = stock_code.strip()
    if category == '港股' or (re.fullmatch(r'\d{4,5}', code) and category != 'A股'):
        market, exchange = 'HK', 'HKEX'
    elif code.startswith('92'):
        market, exchange = 'CN_A', 'BSE'
    elif code.startswith(('43', '83', '87')) or (org_id.startswith('990') and code.startswith(('4', '8'))):
        market, exchange = 'CN_NEEQ', 'NEEQ'
    elif code.startswith(('60', '68')):
        market, exchange = 'CN_A', 'SSE'
    elif code.startswith(('00', '30')):
        market, exchange = 'CN_A', 'SZSE'
    elif org_id.lower().startswith('gshk'):
        market, exchange = 'HK', 'HKEX'
    elif code:
        market, exchange = 'CN_A', 'UNKNOWN'
    else:
        return '', '', ''
    return market, exchange, f'{market}:{exchange}:{code}'


def quality_report(text: str) -> dict:
    """Detect damaged PDF text while allowing Chinese, Traditional Chinese, Latin and English."""
    if not text.strip():
        return {'status':'empty_text','reasons':['empty_text'],'metrics':{'characters':len(text)}}
    letters=0
    unusual_scripts={}
    han_chars=0
    repeated_han_pairs=0
    previous=''
    unassigned_codepoints=0
    private_use_codepoints=0
    format_controls=0
    invalid_controls=0
    replacements=text.count('\ufffd')
    for char in text:
        category=unicodedata.category(char)
        name=unicodedata.name(char,'')
        if category.startswith('L'):
            letters+=1
            is_han='CJK UNIFIED IDEOGRAPH' in name or 'CJK COMPATIBILITY IDEOGRAPH' in name
            if is_han:
                han_chars+=1
                if char==previous:
                    repeated_han_pairs+=1
                previous=char
            else:
                previous=''
            if category in ('Lu','Ll','Lt','Lo','Nl') and not is_han:
                script=name.split(' ',1)[0] if name else 'UNKNOWN'
                if script not in ('LATIN','HIRAGANA','KATAKANA','HANGUL','BOPOMOFO'):
                    unusual_scripts[script]=unusual_scripts.get(script,0)+1
        else:
            previous=''
            if category in ('Cn','Cs'):
                unassigned_codepoints+=1
            elif category=='Co':
                private_use_codepoints+=1
            elif category=='Cf' and char not in '\u200c\u200d':
                format_controls+=1
            if category=='Cc' and char not in '\n\r\t\f':
                invalid_controls+=1

    char_count=max(1,len(text))
    unusual_count=sum(unusual_scripts.values())
    unusual_ratio=unusual_count/max(1,letters)
    reasons=[]
    if invalid_controls/char_count>.01:
        reasons.append('control_characters')
    if replacements/char_count>.001 or replacements>=5:
        reasons.append('replacement_characters')
    # PDF encoding maps often leak dozens of Unicode gaps/private-use glyphs even when
    # the rest of a long extraction is intact. Keep this absolute-count check bounded
    # by a small ratio so one isolated unusual codepoint remains readable.
    if unassigned_codepoints>=20 and unassigned_codepoints/char_count>=.0005:
        reasons.append('unassigned_codepoints')
    if private_use_codepoints>=20 and private_use_codepoints/char_count>=.005:
        reasons.append('excessive_private_use_glyphs')
    if format_controls>=5 and format_controls/char_count>=.001:
        reasons.append('format_control_characters')
    # Mixed PDF font encodings can map glyphs into many unrelated scripts. A legitimate
    # Traditional Chinese/English document normally uses Han and Latin, not 4+ extra scripts.
    if len(unusual_scripts)>=4 and unusual_count>=30 and unusual_ratio>=.002:
        reasons.append('mixed_unrelated_scripts')
    if han_chars>=100 and repeated_han_pairs>=10 and repeated_han_pairs/han_chars>=.02:
        reasons.append('repeated_han_glyphs')
    status='low_quality' if reasons else 'extracted'
    return {'status':status,'reasons':reasons,'metrics':{
        'characters':len(text),'letters':letters,'han_characters':han_chars,
        'unusual_script_groups':len(unusual_scripts),'unusual_script_letters':unusual_count,
        'unusual_script_ratio':round(unusual_ratio,6),
        'unassigned_codepoints':unassigned_codepoints,
        'private_use_codepoints':private_use_codepoints,
        'format_controls':format_controls,
        'suspicious_codepoints':unassigned_codepoints+private_use_codepoints+format_controls,
        'suspicious_codepoint_ratio':round((unassigned_codepoints+private_use_codepoints+format_controls)/char_count,6),
        'invalid_controls':invalid_controls,'replacement_characters':replacements,
        'repeated_han_pairs':repeated_han_pairs,
        'repeated_han_ratio':round(repeated_han_pairs/max(1,han_chars),6),
    }}


def quality_status(text: str) -> str:
    return quality_report(text)['status']


def clean_content(raw: str, kind: str) -> tuple[str, list[dict]]:
    actions = []
    text = raw
    if kind == 'html':
        soup = BeautifulSoup(raw, 'html.parser')
        for node in soup.select('script,style,noscript'):
            actions.append({'action': 'remove_noncontent', 'tag': node.name})
            node.decompose()
        for anchor in soup.select('a[href]'):
            path = urlsplit(anchor['href']).path
            if (path.startswith('/blog/') or path == '/user/blog/atname') and anchor.get_text(strip=True).startswith('@'):
                actions.append({'action': 'separate_social_mention', 'text': anchor.get_text(strip=True)})
                anchor.replace_with(' ')
        # Preserve inline amounts/units, create breaks only at block boundaries.
        for br in soup.select('br'):
            br.replace_with('\n')
        for block in soup.select('p,div,li,tr,h1,h2,h3,h4,blockquote'):
            block.append('\n')
        text = soup.get_text()
    text = html.unescape(text).replace('\ufeff', '').replace('\r\n', '\n').replace('\r', '\n')
    lines = [re.sub(r'[ \t\u00a0\u3000]+', ' ', line).strip() for line in text.split('\n')]
    lines = [line for line in lines if line]
    if kind == 'pdf' and len(lines) > 1 and lines[0] == '1' and lines[1].startswith(('证券代码', '证券简称')):
        actions.append({'action': 'remove_initial_page_marker', 'text': lines.pop(0)})
    output = []
    for line in lines:
        # Only entire attribution/navigation lines, never disclaimers or risk paragraphs.
        if re.fullmatch(r'[（(]文章来源[：:][^\n）)]{1,50}[）)]', line) or line in ('点击查看原文', '展开全文', '收起全文'):
            actions.append({'action': 'remove_fixed_noise_line', 'text': line})
        else:
            output.append(line)
    return '\n'.join(output), actions


def normalize_time(raw, epoch_ms=False) -> tuple[str | None, str, str | None]:
    if raw is None or raw == '':
        return None, 'unknown', None
    try:
        if epoch_ms:
            return datetime.fromtimestamp(int(raw) / 1000, timezone.utc).isoformat(), 'millisecond', 'UTC_epoch'
        value = str(raw).strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            datetime.strptime(value, '%Y-%m-%d')
            return value, 'day', None
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?', value):
            return None, 'unknown', None
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        tz = 'source_offset'
        if stamp.tzinfo is None:
            stamp, tz = stamp.replace(tzinfo=SHANGHAI), 'Asia/Shanghai_assumed_for_CN_site'
        clock = re.search(r'[ T](\d{2}:\d{2})(:\d{2})?', value)
        precision = 'second' if clock[2] else 'minute'
        return stamp.isoformat(), precision, tz
    except (ValueError, TypeError, OverflowError, OSError):
        return None, 'unknown', None


def content_hash(stock_code: str, title: str, text: str, security_id: str = '', source: str = '') -> str:
    # Body is part of identity; no fetched_at, no lossy number/punctuation normalization.
    data = [security_id or normalize_code(stock_code), source if not stock_code else '',
            re.sub(r'\s+', ' ', title).strip(), re.sub(r'\s+', ' ', text).strip()]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def classify(title: str, text: str, stock_code='', company_name='', raw_html='', security_id='', market='', exchange='') -> list[dict]:
    """Reuse fb965b3's small mention rules; labels describe candidates, not impact."""
    labels = []
    if stock_code:
        labels.append({'scope': 'stock', 'target': security_id or normalize_code(stock_code), 'status': 'source_declared',
                       'basis': 'source_security_metadata', 'evidence': {'field': 'stock_code', 'text': stock_code,
                       'market': market, 'exchange': exchange, 'security_id': security_id}})
    rules = {'market': {'CN_A': ['大盘', 'A股市场', '上证指数', '沪深300', '市场情绪', '市场5000']},
             'industry': {'agriculture_livestock': ['猪价', '生猪', '养殖'],
                          'artificial_intelligence': ['人工智能', 'MiniMax'], 'semiconductors': ['半导体', '芯片'],
                          'liquor': ['白酒'], 'battery': ['动力电池', '锂电池']}}
    for scope, targets in rules.items():
        for target, words in targets.items():
            for field, value in [('title', title), ('clean_content', text)]:
                hit = next((word for word in words if word in value), None)
                if hit:
                    pos = value.index(hit)
                    labels.append({'scope': scope, 'target': target, 'status': 'candidate_association',
                                   'basis': 'dictionary_mention', 'evidence': {'field': field, 'start': pos, 'end': pos+len(hit), 'text': hit}})
                    break
    if raw_html:
        soup = BeautifulSoup(raw_html, 'html.parser')
        seen = set()
        for link in soup.select('a[href]'):
            url = urlsplit(link['href'])
            name = parse_qs(url.query).get('stockName', [''])[0]
            if url.hostname == 'www.tgb.cn' and url.path == '/new/stockbar/barRedirect' and name and name not in seen:
                seen.add(name)
                labels.append({'scope': 'stock', 'target': 'name:'+name, 'status': 'needs_entity_verification',
                               'basis': 'source_link_unresolved', 'evidence': {'field': 'raw_content_anchor', 'text': name, 'url': link['href']}})
    return labels
