import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .adapter import SourceError
from .service import IntelService
from .store import AnnouncementStore


def build_store() -> AnnouncementStore:
    path = Path(os.getenv("A_SHARE_INTEL_DB", str(Path(__file__).resolve().parents[2] / "data" / "a_share_intel.sqlite3")))
    return AnnouncementStore(path)


router = APIRouter(prefix="/api/intel", tags=["A-share public information"])
service = IntelService(build_store())


class FetchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=10, ge=1, le=10)


@router.post("/fetch")
def fetch(request: FetchRequest):
    try:
        return service.fetch(request.query, request.limit)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except SourceError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("")
def query_announcements(
    query: str = Query("", max_length=64),
    source: str = Query("", max_length=32),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100_000),
):
    rows, total = service.store.query(query=query.strip(), source=source.strip(), limit=limit, offset=offset)
    return {"total": total, "limit": limit, "offset": offset, "items": rows}
