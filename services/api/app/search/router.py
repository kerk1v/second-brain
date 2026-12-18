from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import text

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/search", tags=["search"])


class SearchResult(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    created_at: datetime
    updated_at: datetime
    space_id: uuid.UUID | None = None
    inbox: bool = True
    snippet: str
    rank: float


class SearchResponse(BaseModel):
    items: list[SearchResult]
    total: int


@router.get("", response_model=SearchResponse)
async def search_documents(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    q: Annotated[str, Query(min_length=1, max_length=500)],
    tag: Annotated[str | None, Query(max_length=60)] = None,
    space_id: Annotated[uuid.UUID | None, Query()] = None,
    updated_after: Annotated[datetime | None, Query()] = None,
    updated_before: Annotated[datetime | None, Query()] = None,
    has_attachment: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> SearchResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")

    filters = [
        "d.tenant_id = :tid",
        "d.deleted_at IS NULL",
        "(d.search_vector @@ websearch_to_tsquery('simple', :q) "
        "OR d.title ILIKE :like OR d.plaintext ILIKE :like)",
    ]
    params: dict[str, Any] = {
        "tid": tenant_id,
        "q": q,
        "like": f"%{q}%",
        "limit": limit,
        "offset": offset,
    }
    if tag:
        filters.append(
            "EXISTS (SELECT 1 FROM document_tags dt JOIN tags t "
            "ON t.tenant_id = dt.tenant_id AND t.id = dt.tag_id "
            "WHERE dt.tenant_id = d.tenant_id AND dt.document_id = d.id "
            "AND lower(t.name) = lower(:tag))"
        )
        params["tag"] = tag.strip()
    if space_id is not None:
        filters.append("d.space_id = :space_id")
        params["space_id"] = space_id
    if updated_after is not None:
        filters.append("d.updated_at >= :updated_after")
        params["updated_after"] = updated_after.astimezone(UTC)
    if updated_before is not None:
        filters.append("d.updated_at < :updated_before")
        params["updated_before"] = updated_before.astimezone(UTC)
    if has_attachment is True:
        filters.append(
            "EXISTS (SELECT 1 FROM attachments a WHERE a.tenant_id = d.tenant_id "
            "AND a.document_id = d.id AND a.deleted_at IS NULL)"
        )
    elif has_attachment is False:
        filters.append(
            "NOT EXISTS (SELECT 1 FROM attachments a WHERE a.tenant_id = d.tenant_id "
            "AND a.document_id = d.id AND a.deleted_at IS NULL)"
        )

    where_sql = " AND ".join(filters)
    base_sql = f"""
      FROM documents d
      WHERE {where_sql}
    """
    count_sql = text(f"SELECT count(*) {base_sql}")
    rows_sql = text(
        f"""
        SELECT d.id, d.title, d.version, d.created_at, d.updated_at,
               d.space_id, d.inbox,
               ts_rank_cd(d.search_vector, websearch_to_tsquery('simple', :q)) AS rank,
               ts_headline(
                 'simple', d.plaintext, websearch_to_tsquery('simple', :q),
                 'MaxFragments=2, MaxWords=30, MinWords=5, StartSel=**, StopSel=**'
               ) AS snippet
        {base_sql}
        ORDER BY rank DESC, d.updated_at DESC, d.id DESC
        LIMIT :limit OFFSET :offset
        """
    )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        total = int((await conn.execute(count_sql, params)).scalar_one())
        rows = (await conn.execute(rows_sql, params)).mappings().all()
    items = [
        SearchResult.model_validate(
            {
                **dict(row),
                "rank": float(row["rank"] or 0.0),
                "snippet": row["snippet"] or "",
            }
        )
        for row in rows
    ]
    return SearchResponse(items=items, total=total)
