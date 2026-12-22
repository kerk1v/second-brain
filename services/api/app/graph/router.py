from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.models import document_links, documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/graph", tags=["graph"])

LOCAL_NODE_CAP = 150
WORKSPACE_NODE_CAP = 300
LINK_TYPES = ("wiki", "mention")


class GraphNode(BaseModel):
    id: str
    title: str
    kind: Literal["document", "ghost"]
    degree: int
    updated_at: str | None = None


class GraphEdge(BaseModel):
    source: str
    target: str
    link_type: str


class GraphResponse(BaseModel):
    scope: Literal["local", "workspace"]
    depth: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool
    total_nodes: int


def _ghost_id(title: str) -> str:
    return "ghost:" + " ".join(title.split()).lower()


async def _live_docs(
    conn: AsyncConnection, tenant_id: uuid.UUID, ids: set[uuid.UUID]
) -> dict[uuid.UUID, dict]:
    if not ids:
        return {}
    rows = (
        (
            await conn.execute(
                select(
                    documents.c.id,
                    documents.c.title,
                    documents.c.updated_at,
                ).where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                    documents.c.id.in_(ids),
                )
            )
        )
        .mappings()
        .all()
    )
    return {row["id"]: dict(row) for row in rows}


async def _local_graph(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    depth: int,
    cap: int,
) -> GraphResponse:
    root = await _live_docs(conn, tenant_id, {document_id})
    if document_id not in root:
        raise ProblemException(404, "document-not-found", "Document not found")
    included: dict[uuid.UUID, dict] = dict(root)
    frontier: set[uuid.UUID] = {document_id}
    truncated = False
    link_rows: dict[tuple[uuid.UUID, uuid.UUID, str], str] = {}
    ghost_links: dict[tuple[uuid.UUID, str], str] = {}
    ghosts: dict[str, str] = {}

    for _level in range(depth):
        if not frontier:
            break
        rows = (
            (
                await conn.execute(
                    select(
                        document_links.c.source_document_id,
                        document_links.c.target_document_id,
                        document_links.c.target_title,
                        document_links.c.link_type,
                    ).where(
                        document_links.c.tenant_id == tenant_id,
                        document_links.c.link_type.in_(LINK_TYPES),
                        (
                            document_links.c.source_document_id.in_(frontier)
                            | document_links.c.target_document_id.in_(frontier)
                        ),
                    )
                )
            )
            .mappings()
            .all()
        )
        candidate_ids: set[uuid.UUID] = set()
        for row in rows:
            if row["target_document_id"] is not None:
                candidate_ids.add(row["target_document_id"])
            candidate_ids.add(row["source_document_id"])
        candidate_ids -= set(included)
        live_candidates = await _live_docs(conn, tenant_id, candidate_ids)
        new_frontier: set[uuid.UUID] = set()
        for row in rows:
            source_id = row["source_document_id"]
            target_id = row["target_document_id"]
            link_type = row["link_type"]
            if target_id is None:
                if source_id in included:
                    title = " ".join((row["target_title"] or "").split())
                    if not title:
                        continue
                    ghost_key = _ghost_id(title)
                    if ghost_key not in ghosts:
                        if len(included) + len(ghosts) >= cap:
                            truncated = True
                            continue
                        ghosts[ghost_key] = title
                    ghost_links[(source_id, ghost_key)] = link_type
                continue
            if source_id not in included and source_id not in live_candidates:
                continue
            if target_id not in included and target_id not in live_candidates:
                continue
            # At least one endpoint must already be included.
            if source_id not in included and target_id not in included:
                continue
            for missing_id in (source_id, target_id):
                if missing_id not in included and missing_id in live_candidates:
                    if len(included) + len(ghosts) >= cap:
                        truncated = True
                        continue
                    included[missing_id] = live_candidates[missing_id]
                    new_frontier.add(missing_id)
            if source_id in included and target_id in included:
                link_rows[(source_id, target_id, link_type)] = link_type
        frontier = new_frontier

    degrees: dict[str, int] = {str(doc_id): 0 for doc_id in included}
    for ghost_id in ghosts:
        degrees[ghost_id] = 0
    edges: list[GraphEdge] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for (source_id, target_id, link_type) in link_rows:
        edge = (str(source_id), str(target_id), link_type)
        if edge in seen_edges:
            continue
        seen_edges.add(edge)
        edges.append(GraphEdge(source=edge[0], target=edge[1], link_type=link_type))
        degrees[edge[0]] = degrees.get(edge[0], 0) + 1
        degrees[edge[1]] = degrees.get(edge[1], 0) + 1
    for (source_id, ghost_key), link_type in ghost_links.items():
        edge = (str(source_id), ghost_key, link_type)
        if edge in seen_edges:
            continue
        seen_edges.add(edge)
        edges.append(GraphEdge(source=edge[0], target=edge[1], link_type=link_type))
        degrees[edge[0]] = degrees.get(edge[0], 0) + 1
        degrees[edge[1]] = degrees.get(edge[1], 0) + 1
    nodes = [
        GraphNode(
            id=str(doc_id),
            title=row["title"],
            kind="document",
            degree=degrees.get(str(doc_id), 0),
            updated_at=row["updated_at"].isoformat() if row.get("updated_at") else None,
        )
        for doc_id, row in included.items()
    ]
    nodes.extend(
        GraphNode(
            id=ghost_key,
            title=title,
            kind="ghost",
            degree=degrees.get(ghost_key, 0),
        )
        for ghost_key, title in ghosts.items()
    )
    return GraphResponse(
        scope="local",
        depth=depth,
        nodes=nodes,
        edges=edges,
        truncated=truncated,
        total_nodes=len(nodes),
    )


async def _workspace_graph(
    conn: AsyncConnection, tenant_id: uuid.UUID, cap: int
) -> GraphResponse:
    total = int(
        (
            await conn.execute(
                select(func.count())
                .select_from(documents)
                .where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                    documents.c.archived_at.is_(None),
                )
            )
        ).scalar_one()
    )
    rows = (
        (
            await conn.execute(
                select(
                    documents.c.id, documents.c.title, documents.c.updated_at
                )
                .where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                    documents.c.archived_at.is_(None),
                )
                .order_by(documents.c.updated_at.desc(), documents.c.id.desc())
                .limit(cap)
            )
        )
        .mappings()
        .all()
    )
    included = {row["id"]: dict(row) for row in rows}
    ids = set(included)
    edges: list[GraphEdge] = []
    degrees: dict[str, int] = {str(doc_id): 0 for doc_id in included}
    if ids:
        link_rows = (
            (
                await conn.execute(
                    select(
                        document_links.c.source_document_id,
                        document_links.c.target_document_id,
                        document_links.c.link_type,
                    )
                    .where(
                        document_links.c.tenant_id == tenant_id,
                        document_links.c.link_type.in_(LINK_TYPES),
                        document_links.c.target_document_id.is_not(None),
                        document_links.c.source_document_id.in_(ids),
                        document_links.c.target_document_id.in_(ids),
                    )
                    .distinct()
                )
            )
            .mappings()
            .all()
        )
        seen: set[tuple[str, str, str]] = set()
        for row in link_rows:
            edge = (
                str(row["source_document_id"]),
                str(row["target_document_id"]),
                row["link_type"],
            )
            if edge in seen:
                continue
            seen.add(edge)
            edges.append(GraphEdge(source=edge[0], target=edge[1], link_type=edge[2]))
            degrees[edge[0]] = degrees.get(edge[0], 0) + 1
            degrees[edge[1]] = degrees.get(edge[1], 0) + 1
    nodes = [
        GraphNode(
            id=str(doc_id),
            title=row["title"],
            kind="document",
            degree=degrees.get(str(doc_id), 0),
            updated_at=row["updated_at"].isoformat() if row.get("updated_at") else None,
        )
        for doc_id, row in included.items()
    ]
    return GraphResponse(
        scope="workspace",
        depth=0,
        nodes=nodes,
        edges=edges,
        truncated=total > len(nodes),
        total_nodes=total,
    )


@router.get("", response_model=GraphResponse)
async def get_graph(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    scope: Annotated[Literal["local", "workspace"], Query()] = "local",
    document_id: Annotated[uuid.UUID | None, Query()] = None,
    depth: Annotated[int, Query(ge=1, le=2)] = 1,
    limit: Annotated[int | None, Query(ge=1, le=WORKSPACE_NODE_CAP)] = None,
) -> GraphResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if scope == "workspace":
            cap = min(limit or WORKSPACE_NODE_CAP, WORKSPACE_NODE_CAP)
            return await _workspace_graph(conn, tenant_id, cap)
        if document_id is None:
            raise ProblemException(
                422,
                "validation-error",
                "document_id is required for the local graph",
            )
        cap = min(limit or LOCAL_NODE_CAP, LOCAL_NODE_CAP)
        return await _local_graph(conn, tenant_id, document_id, depth, cap)
