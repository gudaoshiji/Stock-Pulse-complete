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
        rows=self._search_securities(normalized)
        if normalized.isdigit():
            rows=[row for row in rows if row['code']==normalized]
        else:
            exact=[row for row in rows if str(row.get('zwjc','')).casefold()==normalized.casefold()]
            rows=exact or rows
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
        candidates=self._search_securities(query)
        if query.isdigit():
            candidates = [r for r in candidates if r.get("code") == query]
        else:
            exact = [r for r in candidates if str(r.get("zwjc", "")).casefold() == query.casefold()]
            candidates = exact or candidates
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
