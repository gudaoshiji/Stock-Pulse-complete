from datetime import datetime, timezone
from io import BytesIO

from pypdf import PdfReader

from .adapter import CNINFOAdapter, SourceAdapter
from .cleaner import classify_announcement, clean_pdf_text
from .models import Announcement
from .store import AnnouncementStore


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IntelService:
    def __init__(self, store: AnnouncementStore, adapter: SourceAdapter | None = None):
        self.store = store
        self.adapter = adapter or CNINFOAdapter()

    @staticmethod
    def extract_pdf_text(data: bytes) -> tuple[str, str]:
        try:
            reader = PdfReader(BytesIO(data), strict=False)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            text = text.strip()
            if not text:
                return "", "empty_text"
            return text, "extracted"
        except Exception as exc:
            # Persist a bounded status, not exception contents that may include external data.
            return "", f"parse_error:{type(exc).__name__}"

    def fetch(self, query: str, limit: int = 10) -> dict:
        security = self.adapter.resolve_security(query)
        metadata = self.adapter.list_announcements(security, limit=limit)
        result = {"query": query, "stock_code": security.stock_code, "company_name": security.company_name,
                  "source": self.adapter.source, "total": len(metadata), "new": 0, "duplicate": 0, "failed": 0,
                  "items": []}
        for record in metadata:
            announcement_id = str(record.get("announcementId") or "").strip()
            title = str(record.get("announcementTitle") or "").strip()
            relative = str(record.get("adjunctUrl") or "").strip()
            if not announcement_id or not title or not relative:
                result["failed"] += 1
                result["items"].append({"announcement_id": announcement_id, "status": "invalid_metadata"})
                continue
            existing = self.store.get(self.adapter.source, announcement_id)
            retry_failed = existing is not None and existing["parse_status"] != "extracted"
            if existing is not None and not retry_failed:
                result["duplicate"] += 1
                result["items"].append({"announcement_id": announcement_id, "status": "duplicate"})
                continue
            parse_status = "download_error"
            raw_text = ""
            try:
                pdf_bytes = self.adapter.download_pdf(relative)
                raw_text, parse_status = self.extract_pdf_text(pdf_bytes)
            except Exception as exc:
                parse_status = f"download_error:{type(exc).__name__}"
            clean_text = clean_pdf_text(raw_text) if raw_text else ""
            item = Announcement(
                announcement_id=announcement_id,
                stock_code=security.stock_code,
                company_name=security.company_name,
                source=self.adapter.source,
                title=title,
                announcement_type=classify_announcement(title),
                raw_text=raw_text,
                clean_text=clean_text,
                source_url=self.adapter.article_url(relative),
                published_at=self.adapter.published_at(record.get("announcementTime")),
                fetched_at=utc_now(),
                parse_status=parse_status,
            )
            if retry_failed:
                self.store.update_retry(item)
                result["duplicate"] += 1
            elif self.store.insert(item):
                result["new"] += 1
            else:
                result["duplicate"] += 1
            if parse_status != "extracted":
                result["failed"] += 1
            result["items"].append({"announcement_id": announcement_id, "status": parse_status})
        return result
