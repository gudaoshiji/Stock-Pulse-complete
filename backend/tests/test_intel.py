import sqlite3
from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.app.intel.cleaner import classify_announcement, clean_pdf_text
from backend.app.intel.models import Announcement
from backend.app.intel.service import IntelService
from backend.app.intel.store import AnnouncementStore
from backend.app.main import app


client = TestClient(app)


def announcement(id="1", raw="公司公告\n第 1 页 共 2 页\n免责声明：本文仅供参考"):
    return Announcement(id, "600519", "贵州茅台", "巨潮资讯网", "2025年年度报告", "定期报告", raw,
                        clean_pdf_text(raw), "https://static.cninfo.com.cn/x.pdf", "2025-01-01T00:00:00+00:00",
                        "2025-01-02T00:00:00+00:00", "extracted")


def test_cleaner_and_classification():
    assert clean_pdf_text("ＡＢＣ\r\n\x00第 1 页 共 3 页\r\n1\r\n免责声明：本文仅供参考") == "ABC"
    assert classify_announcement("2025年年度报告") == "定期报告"
    assert classify_announcement("关于回购公司股份的公告") == "股东与股份"


def test_sqlite_insert_query_persistence_and_idempotency(tmp_path):
    db = tmp_path / "intel.sqlite3"
    store = AnnouncementStore(db)
    assert store.insert(announcement()) is True
    assert store.insert(announcement()) is False
    rows, total = store.query("600519", limit=5)
    assert total == 1 and rows[0]["raw_text"].startswith("公司公告")
    assert rows[0]["clean_text"] == "公司公告"
    reopened, total = AnnouncementStore(db).query("贵州茅台")
    assert total == 1 and reopened[0]["announcement_id"] == "1"


def test_fetch_metrics_duplicate_and_explicit_parse_failure(tmp_path):
    class FakeAdapter:
        source = "巨潮资讯网"
        def resolve_security(self, query):
            from backend.app.intel.models import Security
            return Security("600519", "贵州茅台", "gssh0600519", "sse")
        def list_announcements(self, security, limit=10, page=1, days=180):
            return [{"announcementId": "1", "announcementTitle": "年度报告", "adjunctUrl": "finalpage/a.pdf", "announcementTime": 1000},
                    {"announcementId": "2", "announcementTitle": "无正文", "adjunctUrl": "finalpage/b.pdf", "announcementTime": 2000}]
        def download_pdf(self, path):
            if path.endswith("b.pdf"):
                raise RuntimeError("test network failure")
            return b"%PDF-invalid"
        def article_url(self, path):
            return "https://static.cninfo.com.cn/" + path
        def published_at(self, epoch):
            return "1970-01-01T00:00:01+00:00"

    service = IntelService(AnnouncementStore(tmp_path / "db.sqlite3"), FakeAdapter())
    first = service.fetch("600519", 2)
    assert (first["total"], first["new"], first["duplicate"], first["failed"]) == (2, 2, 0, 2)
    rows, _ = service.store.query("600519")
    assert all(not row["raw_text"] and row["parse_status"].startswith("parse_error") or row["parse_status"].startswith("download_error") for row in rows)
    second = service.fetch("600519", 2)
    assert (second["total"], second["new"], second["duplicate"], second["failed"]) == (2, 0, 2, 2)


def test_pdf_text_extract_and_failure():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buf = BytesIO()
    writer.write(buf)
    text, status = IntelService.extract_pdf_text(buf.getvalue())
    assert text == "" and status == "empty_text"
    assert IntelService.extract_pdf_text(b"bad pdf")[1].startswith("parse_error")


def test_intel_routes_validation():
    assert client.get("/api/intel", params={"query": "invalid-stock"}).status_code == 200
    assert client.get("/api/intel", params={"limit": 101}).status_code == 422
    assert client.post("/api/intel/fetch", json={"query": "", "limit": 1}).status_code == 422

