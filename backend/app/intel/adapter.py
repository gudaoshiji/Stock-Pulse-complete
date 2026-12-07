import json
import re
import threading
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from typing import Protocol

from .models import Security
from .processing import normalize_code


class SourceError(RuntimeError):
    pass


class SourceAdapter(Protocol):
    source: str

    def resolve_security(self, query: str) -> Security: ...
    def list_announcements(self, security: Security, limit: int = 10) -> list[dict]: ...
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

    def resolve_security(self, query: str) -> Security:
        query = normalize_code(query)
        if not query or len(query) > 64 or not re.fullmatch(r"[\w\u4e00-\u9fff.\- ]+", query, re.UNICODE):
            raise ValueError("请输入有效的股票代码或公司名称")
        try:
            rows = json.loads(self._request(self.search_url, {"keyWord": query, "maxNum": "10"}).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SourceError("CNINFO 证券检索响应格式无效") from exc
        if not isinstance(rows, list):
            raise SourceError("CNINFO 证券检索响应结构无效")
        candidates = [r for r in rows if isinstance(r, dict) and r.get("category") == "A股" and re.fullmatch(r"\d{6}", str(r.get("code", "")))]
        if query.isdigit():
            candidates = [r for r in candidates if r.get("code") == query]
        else:
            exact = [r for r in candidates if str(r.get("zwjc", "")).casefold() == query.casefold()]
            candidates = exact or candidates
        if not candidates:
            raise LookupError("未找到匹配的 A 股证券")
        if len(candidates) > 1:
            raise ValueError('存在多个匹配证券，请输入完整公司简称或六位股票代码')
        row = candidates[0]
        code, org_id = str(row.get("code", "")), str(row.get("orgId", ""))
        if not org_id or not re.fullmatch(r"[A-Za-z0-9]+", org_id):
            raise SourceError("证券检索结果缺少有效组织标识")
        if code.startswith(('60', '68')):
            column = 'sse'
        elif code.startswith(('00', '30')):
            column = 'szse'
        else:
            raise ValueError('当前仅验证沪深 A 股，暂不支持该证券市场')
        return Security(stock_code=code, company_name=str(row.get("zwjc") or query), org_id=org_id, column=column)

    def list_announcements(self, security: Security, limit: int = 10) -> list[dict]:
        limit = max(1, min(int(limit), 10))
        form = {
            "stock": f"{security.stock_code},{security.org_id}",
            "tabName": "fulltext",
            "pageSize": str(limit),
            "pageNum": "1",
            "column": security.column,
            "category": "",
            "seDate": "",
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
            return []
        if not isinstance(records, list):
            raise SourceError("CNINFO 公告响应缺少 announcements 列表")
        return records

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
