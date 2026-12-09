import os
import asyncio
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .adapter import CNINFOAdapter, SourceError
from .content_store import ContentStore
from .juflow_adapter import JuFlowPageAdapter
from .processing import normalize_code
from .service import IntelService


def build_store() -> ContentStore:
    path = Path(os.getenv("A_SHARE_INTEL_DB", str(Path(__file__).resolve().parents[2] / "data" / "a_share_intel.sqlite3")))
    return ContentStore(path)


router = APIRouter(prefix="/api/intel", tags=["A-share public information"])
service = IntelService(build_store())
fetch_lock = threading.Lock()


class FetchRequest(BaseModel):
    query: str = Field(default='', max_length=64)
    limit: int = Field(default=10, ge=1, le=10)
    source: Literal['cninfo', 'juflow'] = 'cninfo'
    url: str = Field(default='', max_length=2048)
    refresh: bool = False
    market: Literal['', 'CN_A', 'CN_NEEQ', 'HK'] = ''
    page: int = Field(default=1, ge=1, le=10_000)
    days: int = Field(default=180, ge=1, le=365)
    automatic: bool = False


class SecuritySearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)
    market: Literal['', 'CN_A', 'CN_NEEQ', 'HK'] = ''


@router.post('/securities/search')
def search_securities(request: SecuritySearchRequest):
    try:
        items=CNINFOAdapter().search_securities(request.query,request.market)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    except SourceError as exc:
        raise HTTPException(502,'证券检索暂不可用，请稍后重试') from exc
    return {'query':request.query,'source':'巨潮资讯网','items':items}


@router.post("/fetch")
def fetch(request: FetchRequest):
    if not fetch_lock.acquire(blocking=False):
        raise HTTPException(409, '已有采集任务运行中，请稍后重试')
    try:
        if request.source == 'cninfo':
            return service.fetch(request.query, request.limit, request.refresh, request.market,
                                 request.page, request.days, request.automatic)
        item = asyncio.run(JuFlowPageAdapter(request.url).fetch_content())
        inserted, doc_id = service.store.ingest(item)
        return {'source': item.source, 'query': request.query, 'total': 1, 'new': int(inserted),
                'duplicate': int(not inserted), 'failed': int(item.parse_status != 'extracted'),
                'fetched': 1, 'inserted': int(inserted), 'skipped': int(not inserted),
                'items': [{'document_id': doc_id, 'status': item.parse_status}]}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except SourceError as exc:
        raise HTTPException(502, str(exc)) from exc
    finally:
        fetch_lock.release()


@router.get("")
def query_announcements(
    query: str = Query("", max_length=64),
    source: str = Query("", max_length=32),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100_000),
    scope: Literal['', 'market', 'industry', 'stock'] = '',
    target: str = Query('', max_length=64),
    sort: Literal['time', 'time_asc', 'relevance'] = 'time',
    market: Literal['', 'CN_A', 'CN_NEEQ', 'HK'] = '',
    security_id: str = Query('', max_length=128),
    keywords: str = Query('', max_length=256),
):
    if target and not scope:
        raise HTTPException(422, 'target 需要同时提供 scope')
    if security_id and (not scope or not security_id.startswith(('CN_A:','CN_NEEQ:','HK:'))):
        raise HTTPException(422, 'security_id 需要与信息分类同时提供，且必须是完整市场证券标识')
    rows, total = service.store.query(query=query.strip(), source=source.strip(), limit=limit, offset=offset,
                                    scope=scope, target=target.strip(), sort=sort, market=market,
                                    security_id=security_id.strip(), keywords=keywords.strip())
    return {"total": total, "limit": limit, "offset": offset, "items": rows}
