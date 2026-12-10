import json
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from typing import Protocol

from .models import Security
from .processing import identify_security, parse_security_query


# CNINFO indexes company names in simplified Chinese. Normalize common traditional
# name characters before querying and comparing; this is a character fold, not a
# symbol/company allowlist, so candidates still come only from the source response.
_TRADITIONAL_TO_SIMPLIFIED = str.maketrans({
    '礦':'矿','業':'业','國':'国','際':'际','證':'证','銀':'银','產':'产','發':'发',
    '會':'会','電':'电','長':'长','開':'开','東':'东','亞':'亚','團':'团','體':'体','傳':'传',
    '資':'资','訊':'讯','順':'顺','聯':'联','廣':'广','華':'华','強':'强','風':'风',
    '騰':'腾','計':'计','買':'买','賣':'卖','續':'续','萬':'万','與':'与','寶':'宝',
    '鋼':'钢','農':'农','務':'务','動':'动','區':'区','參':'参','雙':'双',
    '變':'变','號':'号','歷':'历','廠':'厂','應':'应','庫':'库','廢':'废','錄':'录',
    '當':'当','處':'处','來':'来','後':'后','幣':'币','貿':'贸','經':'经','濟':'济',
    '車':'车','辦':'办','擴':'扩','點':'点','機':'机','網':'网','營':'营','銷':'销',
    '記':'记','險':'险','價':'价','優':'优','選':'选','擇':'择','類':'类','別':'别',
})


def _canonical_company_name(value: str) -> str:
    return value.translate(_TRADITIONAL_TO_SIMPLIFIED).casefold()


def _filter_security_candidates(query: str, rows: list[dict]) -> list[dict]:
    if query.isdigit():
        codes={query}
        # Short HK tickers are conventionally written without their leading zero;
        # six-digit mainland codes may also be abbreviated. Preserve both matches
        # so the UI can ask the user to disambiguate cross-market codes.
        if len(query)<=4:
            codes.update((query.zfill(5),query.zfill(6)))
        return [row for row in rows if row['code'] in codes]
    canonical=_canonical_company_name(query)
    exact_orgs={row['orgId'] for row in rows
                if _canonical_company_name(str(row.get('zwjc') or ''))==canonical}
    if exact_orgs:
        # Keep all A/H lines for the exact issuer returned by CNINFO, even if its
        # H-share display name adds a suffix such as “股份”.
        return [row for row in rows if row['orgId'] in exact_orgs]
    return rows


class SourceError(RuntimeError):
    pass


class AnnouncementPage(list):
    """List-compatible page that also carries source pagination metadata."""

    def __init__(self, rows, source_total=None):
        super().__init__(rows)
        self.source_total = source_total
        self.has_more = source_total is not None and source_total > len(rows)


class SourceAdapter(Protocol):
    source: str

    def resolve_security(self, query: str, market: str = '') -> Security: ...
    def list_announcements(self, security: Security, limit: int = 10, page: int = 1, days: int = 180) -> list[dict]: ...
    def download_pdf(self, relative_url: str) -> bytes: ...
    def published_at(self, epoch_ms: int | str | None) -> str: ...
    def article_url(self, relative_url: str) -> str: ...


class CNINFOAdapter:
    """Small, throttled adapter for CNINFO's public security and announcement endpoints."""

    source = "巨潮资讯网"
    search_url = "https://www.cninfo.com.cn/new/information/topSearch/query"
    announcements_url = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
    pdf_base = "https://static.cninfo.com.cn/"
    timeout = 20
    _minimum_interval = 1.0
    _lock = threading.Lock()
    _last_request = 0.0
    _headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Referer": "https://www.cninfo.com.cn/",
        "X-Requested-With": "XMLHttpRequest",
    }

    @classmethod
    def _throttle(cls) -> None:
        with cls._lock:
            wait = cls._minimum_interval - (time.monotonic() - cls._last_request)
            if wait > 0:
                time.sleep(wait)
            cls._last_request = time.monotonic()

    @classmethod
    def _request(cls, url: str, form: dict[str, str]) -> bytes:
        cls._throttle()
        body = urlencode(form).encode("utf-8")
        headers = {**cls._headers, "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        req = Request(url, data=body, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=cls.timeout) as response:
                if response.status != 200:
                    raise SourceError(f"CNINFO 返回 HTTP {response.status}")
                body = response.read(4 * 1024 * 1024 + 1)
                if len(body) > 4 * 1024 * 1024:
                    raise SourceError('CNINFO 响应超过大小限制')
                return body
        except HTTPError as exc:
            raise SourceError(f"CNINFO 返回 HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise SourceError(f"CNINFO 网络请求失败：{type(exc).__name__}") from exc

    def _search_securities(self, query: str) -> list[dict]:
        try:
            rows = json.loads(self._request(self.search_url, {"keyWord": query, "maxNum": "10"}).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SourceError("CNINFO 证券检索响应格式无效") from exc
        if not isinstance(rows, list):
            raise SourceError("CNINFO 证券检索响应结构无效")
        candidates=[]
        for row in rows:
            if not isinstance(row, dict):
                continue
            category=str(row.get('category') or '')
            code=str(row.get('code') or '')
            org_id=str(row.get('orgId') or '')
            if category not in ('A股','港股') or not re.fullmatch(r'\d{4,6}',code):
                continue
            if not org_id or not re.fullmatch(r'[A-Za-z0-9]+',org_id):
                continue
            market,exchange,security_id=identify_security(code,category,org_id,self.source)
            if exchange=='UNKNOWN':
                continue
            column={'SSE':'sse','SZSE':'szse','BSE':'sse','NEEQ':'sse','HKEX':'hke'}[exchange]
            candidates.append({**row,'code':code,'orgId':org_id,'market':market,'exchange':exchange,
                               'security_id':security_id,'column':column})
        return candidates

    def search_securities(self, query: str, market: str = '') -> list[dict]:
        """Return source-backed security candidates for interactive search, without collecting documents."""
        original=query.strip()
        if not original or len(original)>64 or not re.fullmatch(r"[\w\u4e00-\u9fff.\- ]+",original,re.UNICODE):
            return []
        normalized,hint=parse_security_query(original)
        hint=market.upper() or hint
        source_query=normalized if normalized.isdigit() else _canonical_company_name(normalized)
        rows=_filter_security_candidates(normalized,self._search_securities(source_query))
        if hint:
            rows=[row for row in rows if self._market_matches(row,hint)]
        return [{
            'stock_code':row['code'],'company_name':str(row.get('zwjc') or ''),
            'market':row['market'],'exchange':row['exchange'],'security_id':row['security_id'],
            'symbol':row['code'],'name':str(row.get('zwjc') or ''),
        } for row in rows[:10]]

    @staticmethod
    def _market_matches(row: dict, market: str | None) -> bool:
        if not market:
            return True
        value=market.upper()
        aliases={'SSE':'SSE','SZSE':'SZSE','BSE':'BSE','NEEQ':'NEEQ','HK':'HKEX','HKEX':'HKEX',
                 'CN_A':'CN_A','CN_NEEQ':'CN_NEEQ'}
        wanted=aliases.get(value,value)
        return row['exchange']==wanted or row['market']==wanted

    def resolve_security(self, query: str, market: str = '') -> Security:
        original=query.strip()
        code, hint=parse_security_query(original)
        if market:
            explicit=market.upper()
            if hint and not self._market_matches({'exchange':hint,'market':'HK' if hint=='HKEX' else 'CN_NEEQ' if hint=='NEEQ' else 'CN_A'},explicit):
                raise ValueError('查询代码的市场标识与所选市场不一致')
            hint=explicit
        query=code
        if not query or len(query) > 64 or not re.fullmatch(r"[\w\u4e00-\u9fff.\- ]+", query, re.UNICODE):
            raise ValueError("请输入有效的股票代码或公司名称")
        source_query=query if query.isdigit() else _canonical_company_name(query)
        candidates=_filter_security_candidates(query,self._search_securities(source_query))
        if hint:
            candidates=[r for r in candidates if self._market_matches(r,hint)]
        if not candidates:
            raise LookupError("未找到匹配的已支持市场证券")
        if len(candidates) > 1:
            org_ids={r['orgId'] for r in candidates}
            if len(org_ids)==1:
                # CNINFO returns the old NEEQ code and current BSE code under one orgId.
                bse=[r for r in candidates if r['exchange']=='BSE']
                legacy=[r for r in candidates if r['exchange']=='NEEQ']
                if len(bse)==1 and legacy:
                    candidates=bse
            if len(candidates)>1:
                choices=', '.join(f"{r['exchange']}:{r['code']}" for r in candidates[:10])
                raise ValueError(f'存在多个匹配证券，请使用交易所前后缀或代码：{choices}')
        row=candidates[0]
        aliases={row['code'],original}
        alias_exchanges={row['code']:row['exchange']}
        siblings=self._search_securities(str(row.get('zwjc') or query)) if row['exchange'] in ('BSE','NEEQ') else []
        related=[r for r in siblings if r['orgId']==row['orgId']]
        bse=[r for r in related if r['exchange']=='BSE']
        alias_exchanges.update({r['code']:r['exchange'] for r in related})
        if row['exchange']=='NEEQ' and len(bse)==1:
            # Announcement metadata confirmed CNINFO reports the active code as secCode.
            aliases.add(row['code'])
            row=bse[0]
        aliases.update(r['code'] for r in related)
        alias_exchanges[row['code']]=row['exchange']
        return Security(stock_code=row['code'],company_name=str(row.get('zwjc') or query),org_id=row['orgId'],
                        column=row['column'],market=row['market'],exchange=row['exchange'],security_id=row['security_id'],
                        aliases=tuple(sorted(aliases)),query_alias=original,alias_exchanges=alias_exchanges)

    def list_announcements(self, security: Security, limit: int = 10, page: int = 1, days: int = 180) -> list[dict]:
        limit = max(1, min(int(limit), 10))
        page = max(1, min(int(page), 10_000))
        days = max(1, min(int(days), 365))
        today = date.today()
        start_date = (today - timedelta(days=days)).isoformat()
        end_date = today.isoformat()
        form = {
            "stock": f"{security.stock_code},{security.org_id}",
            "tabName": "fulltext",
            "pageSize": str(limit),
            "pageNum": str(page),
            "column": security.column,
            "category": "",
            "seDate": f"{start_date}~{end_date}",
            "isHLtitle": "false",
            "sortName": "time",
            "sortType": "desc",
        }
        try:
            payload = json.loads(self._request(self.announcements_url, form).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SourceError("CNINFO 公告响应格式无效") from exc
        records = payload.get("announcements") if isinstance(payload, dict) else None
        if records is None and isinstance(payload, dict) and payload.get('totalAnnouncement') == 0:
            return AnnouncementPage([], source_total=0)
        if not isinstance(records, list):
            raise SourceError("CNINFO 公告响应缺少 announcements 列表")
        total = payload.get('totalAnnouncement')
        try:
            total = int(total) if total is not None else None
        except (TypeError, ValueError):
            total = None
        return AnnouncementPage(records, source_total=total)

    def download_pdf(self, relative_url: str) -> bytes:
        if not isinstance(relative_url, str) or not relative_url.startswith("finalpage/") or ".." in relative_url:
            raise SourceError("公告附件路径无效")
        url = urljoin(self.pdf_base, relative_url)
        self._throttle()
        req = Request(url, headers={"User-Agent": self._headers["User-Agent"], "Referer": self._headers["Referer"]})
        try:
            with urlopen(req, timeout=self.timeout) as response:
                if response.status != 200:
                    raise SourceError(f"公告 PDF 返回 HTTP {response.status}")
                data = response.read(20 * 1024 * 1024 + 1)
                if len(data) > 20 * 1024 * 1024:
                    raise SourceError("公告 PDF 超过 20 MiB 限制")
                if not data.startswith(b"%PDF-"):
                    raise SourceError("公告附件不是有效 PDF")
                return data
        except HTTPError as exc:
            raise SourceError(f"公告 PDF 返回 HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise SourceError(f"公告 PDF 下载失败：{type(exc).__name__}") from exc

    @staticmethod
    def published_at(epoch_ms: int | str | None) -> str:
        try:
            dt = datetime.fromtimestamp(int(epoch_ms) / 1000, tz=timezone.utc)
            return dt.isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            return ""

    @staticmethod
    def article_url(relative_url: str) -> str:
        return urljoin(CNINFOAdapter.pdf_base, relative_url)
