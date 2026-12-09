from datetime import datetime, timezone
from io import BytesIO
import hashlib
import json

from pypdf import PdfReader

from .adapter import CNINFOAdapter, SourceAdapter
from .cleaner import classify_announcement
from .models import IntelContent
from .processing import clean_content, classify, identify_security, normalize_code, normalize_time, quality_report, quality_status
from .content_store import ContentStore
from .store import AnnouncementStore


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IntelService:
    def __init__(self, store: AnnouncementStore, adapter: SourceAdapter | None = None):
        self.store = store if isinstance(store, ContentStore) else ContentStore(store.path)
        self.adapter = adapter or CNINFOAdapter()

    @staticmethod
    def extract_pdf_text(data: bytes) -> tuple[str, str]:
        try:
            reader = PdfReader(BytesIO(data), strict=False)
            if len(reader.pages) > 300:
                return '', 'resource_limit:pdf_pages'
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            text = text.strip()
            if not text:
                return "", "empty_text"
            return text, quality_status(text)
        except Exception as exc:
            # Persist a bounded status, not exception contents that may include external data.
            return "", f"parse_error:{type(exc).__name__}"

    def fetch(self, query: str, limit: int = 10, refresh: bool = False, market: str = '',
              page: int = 1, days: int = 180, automatic: bool = False,
              check_interval_seconds: int = 300) -> dict:
        security = self.adapter.resolve_security(query, market) if market else self.adapter.resolve_security(query)
        identity=identify_security(security.stock_code,'港股' if security.exchange=='HKEX' else 'A股',security.org_id,self.adapter.source)
        market_value=security.market or identity[0]
        exchange_value=security.exchange or identity[1]
        security_id=security.security_id or identity[2]
        aliases=set(security.aliases or (security.stock_code,))
        limit=max(1,min(int(limit),10));page=max(1,min(int(page),10_000));days=max(1,min(int(days),365))
        cached_check=self.store.source_check_details(
            self.adapter.source,security_id,page,days,check_interval_seconds) if automatic else None
        if cached_check and cached_check.get('source_total') is not None:
            return {"query":query,"stock_code":security.stock_code,"company_name":security.company_name,
                    "source":self.adapter.source,"market":market_value,"exchange":exchange_value,
                    "security_id":security_id,"security_aliases":sorted(aliases),"total":0,"new":0,
                    "duplicate":0,"failed":0,"fetched":0,"inserted":0,"skipped":0,"items":[],
                    "page":page,"days":days,"source_total":cached_check.get('source_total'),
                    "has_more":bool(cached_check.get('has_more')),
                    "cache_hit":True,"checked_recently":True}
        metadata = self.adapter.list_announcements(security, limit=limit, page=page, days=days)
        source_total=getattr(metadata,'source_total',None)
        has_more=getattr(metadata,'has_more',None)
        if has_more is None:
            has_more=len(metadata)==limit
        self.store.mark_source_check(self.adapter.source,security_id,page,days,source_total,has_more)
        result = {"query": query, "stock_code": security.stock_code, "company_name": security.company_name,
                  "source": self.adapter.source, "market": market_value, "exchange": exchange_value,
                  "security_id": security_id, "security_aliases": sorted(aliases),
                  "total": len(metadata), "source_total":source_total,"has_more":bool(has_more),
                  "page":page,"days":days,"cache_hit":False,"checked_recently":False,
                  "new": 0, "duplicate": 0, "failed": 0,
                  "items": []}
        for record in metadata:
            if not isinstance(record, dict):
                result['failed'] += 1
                result['items'].append({'status': 'invalid_metadata'})
                continue
            announcement_id = str(record.get("announcementId") or "").strip()
            title = clean_content(str(record.get("announcementTitle") or ''), 'html')[0]
            relative = str(record.get("adjunctUrl") or "").strip()
            source_code=str(record.get('secCode') or security.stock_code)
            if not announcement_id or not title or not relative or source_code not in aliases:
                result["failed"] += 1
                result["items"].append({"announcement_id": announcement_id, "status": "invalid_metadata"})
                continue
            existing = self.store.get(self.adapter.source, announcement_id, security_id)
            stable_meta = {key: record.get(key) for key in ('announcementId', 'announcementTitle', 'announcementTime', 'adjunctUrl', 'adjunctSize', 'adjunctType', 'secCode')}
            meta_hash = hashlib.sha256(json.dumps(stable_meta, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if existing and not refresh and existing['metadata_hash'] == meta_hash and existing['parse_status'] in ('extracted', 'low_quality', 'empty_text'):
                result["duplicate"] += 1
                if existing['parse_status'] != 'extracted':
                    result['failed'] += 1
                result["items"].append({"announcement_id": announcement_id, "status": "duplicate", 'parse_status': existing['parse_status'], 'cache_hit': True})
                continue
            parse_status = "download_error"
            raw_text = ""
            try:
                pdf_bytes = self.adapter.download_pdf(relative)
                raw_text, parse_status = self.extract_pdf_text(pdf_bytes)
            except Exception as exc:
                parse_status = f"download_error:{type(exc).__name__}"
            clean_text, actions = clean_content(raw_text, 'pdf') if parse_status == 'extracted' else ('', [])
            quality_details=quality_report(raw_text)
            if quality_details['status']=='low_quality':
                parse_status='low_quality'
                clean_text=''
                actions=[]
            published_raw = str(record['announcementTime']) if record.get('announcementTime') is not None else ''
            published_at, precision, zone = normalize_time(record.get('announcementTime'), epoch_ms=True)
            item = IntelContent(
                source_item_id=announcement_id,
                stock_code=security.stock_code,
                company_name=security.company_name,
                source=self.adapter.source,
                title=title,
                announcement_type=classify_announcement(title),
                raw_content=raw_text,
                clean_content=clean_text,
                url=self.adapter.article_url(relative),
                published_at=published_at,
                published_raw=published_raw, time_precision=precision, time_zone=zone,
                fetched_at=utc_now(),
                parse_status=parse_status,
                cleaning_actions=actions, metadata_hash=meta_hash,
                labels=classify(title, clean_text if parse_status == 'extracted' else '', security.stock_code, security.company_name,
                                security_id=security_id,market=market_value,exchange=exchange_value),
                market=market_value, exchange=exchange_value, security_id=security_id,
                security_aliases=sorted(aliases),
                security_alias_exchanges=dict(security.alias_exchanges or {}),
                quality_report=quality_details,
            )
            inserted, doc_id = self.store.ingest(item)
            if inserted:
                result["new"] += 1
            else:
                result["duplicate"] += 1
            if parse_status != "extracted":
                result["failed"] += 1
            result["items"].append({"announcement_id": announcement_id, 'document_id': doc_id, "status": parse_status, 'cache_hit': False})
        result.update(fetched=result['total'], inserted=result['new'], skipped=result['duplicate'])
        return result
