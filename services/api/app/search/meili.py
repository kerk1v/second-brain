from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.config import Settings

INDEX_UID = "documents"
SEARCH_KEY_NAME = "secondbrain-search"


class MeiliError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def filter_quote(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


class MeiliClient:
    """Thin Meilisearch client for the derived documents projection."""

    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None):
        self.url = (settings.meilisearch_url or "").rstrip("/")
        self.api_key = settings.meilisearch_api_key or ""
        self.static_search_key = settings.meilisearch_search_key
        self.timeout = settings.meilisearch_timeout_seconds
        self.transport = transport
        self._search_key: str | None = None
        self._index_ready = False
        self._lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.url and self.api_key)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        key: str | None,
        json_body: Any = None,
        allow_404: bool = False,
    ) -> dict[str, Any]:
        if not self.enabled:
            raise MeiliError("Meilisearch is not configured")
        headers = {"authorization": f"Bearer {key}", "content-type": "application/json"}
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, transport=self.transport
            ) as client:
                response = await client.request(
                    method, f"{self.url}{path}", headers=headers, json=json_body
                )
        except httpx.HTTPError as exc:
            raise MeiliError("Meilisearch is unreachable") from exc
        if response.status_code == 404 and allow_404:
            return {}
        if response.status_code >= 400:
            detail = "request failed"
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    message = payload.get("message") or payload.get("code")
                    if isinstance(message, str):
                        detail = message[:200]
            except Exception:  # noqa: BLE001
                pass
            raise MeiliError(
                f"Meilisearch request failed ({response.status_code}): {detail}",
                status_code=response.status_code,
            )
        if response.status_code == 204 or not response.content:
            return {}
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise MeiliError("Meilisearch returned an invalid response") from exc
        return payload if isinstance(payload, dict) else {"data": payload}

    async def ensure_search_key(self) -> str:
        if self.static_search_key:
            return self.static_search_key
        if self._search_key:
            return self._search_key
        async with self._lock:
            if self._search_key:
                return self._search_key
            listed = await self._request("GET", "/keys?limit=100", key=self.api_key)
            for item in listed.get("results", []):
                if (
                    isinstance(item, dict)
                    and item.get("name") == SEARCH_KEY_NAME
                    and item.get("actions") == ["search"]
                    and item.get("indexes") == [INDEX_UID]
                    and not item.get("revoked")
                    and isinstance(item.get("key"), str)
                ):
                    self._search_key = item["key"]
                    return self._search_key
            created = await self._request(
                "POST",
                "/keys",
                key=self.api_key,
                json_body={
                    "name": SEARCH_KEY_NAME,
                    "description": "Second Brain search-only key",
                    "actions": ["search"],
                    "indexes": [INDEX_UID],
                    "expiresAt": None,
                },
            )
            key = created.get("key")
            if not isinstance(key, str):
                raise MeiliError("Meilisearch did not return a search key")
            self._search_key = key
            return key

    async def ensure_index(self) -> None:
        if self._index_ready:
            return
        async with self._lock:
            if self._index_ready:
                return
            existing = await self._request(
                "GET", f"/indexes/{INDEX_UID}", key=self.api_key, allow_404=True
            )
            if not existing:
                try:
                    await self._request(
                        "POST",
                        "/indexes",
                        key=self.api_key,
                        json_body={"uid": INDEX_UID, "primaryKey": "id"},
                    )
                except MeiliError as exc:
                    if "already exists" not in exc.message.lower():
                        raise
            await self._request(
                "PATCH",
                f"/indexes/{INDEX_UID}/settings",
                key=self.api_key,
                json_body={
                    "filterableAttributes": [
                        "tenant_id",
                        "space_id",
                        "tags",
                        "has_attachment",
                        "updated_at_ts",
                        "created_at_ts",
                    ],
                    "searchableAttributes": ["title", "plaintext", "tags"],
                    "sortableAttributes": ["updated_at_ts"],
                },
            )
            self._index_ready = True

    async def project_document(self, payload: dict[str, Any]) -> None:
        await self.ensure_index()
        await self._request(
            "POST",
            f"/indexes/{INDEX_UID}/documents",
            key=self.api_key,
            json_body=[payload],
        )

    async def delete_document(self, document_id: str) -> None:
        await self._request(
            "DELETE",
            f"/indexes/{INDEX_UID}/documents/{document_id}",
            key=self.api_key,
            allow_404=True,
        )

    async def search(
        self,
        tenant_id: str,
        query: str,
        *,
        tag: str | None = None,
        space_id: str | None = None,
        updated_after: float | None = None,
        updated_before: float | None = None,
        has_attachment: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        await self.ensure_index()
        search_key = await self.ensure_search_key()
        parts = [f'tenant_id = "{filter_quote(tenant_id)}"']
        if tag:
            parts.append(f'tags = "{filter_quote(tag)}"')
        if space_id:
            parts.append(f'space_id = "{filter_quote(space_id)}"')
        if updated_after is not None:
            parts.append(f"updated_at_ts >= {float(updated_after)}")
        if updated_before is not None:
            parts.append(f"updated_at_ts < {float(updated_before)}")
        if has_attachment is not None:
            parts.append(f"has_attachment = {'true' if has_attachment else 'false'}")
        payload = await self._request(
            "POST",
            f"/indexes/{INDEX_UID}/search",
            key=search_key,
            json_body={
                "q": query,
                "filter": " AND ".join(parts),
                "limit": limit,
                "offset": offset,
                "showRankingScore": True,
                "attributesToCrop": ["plaintext"],
                "cropLength": 40,
            },
        )
        hits = payload.get("hits")
        if not isinstance(hits, list):
            raise MeiliError("Meilisearch returned invalid hits")
        items: list[dict[str, Any]] = []
        for position, hit in enumerate(hits):
            if not isinstance(hit, dict) or not hit.get("id"):
                continue
            formatted = hit.get("_formatted") if isinstance(hit.get("_formatted"), dict) else {}
            snippet = formatted.get("plaintext") or (hit.get("plaintext") or "")[:240]
            items.append(
                {
                    "id": str(hit["id"]),
                    "snippet": str(snippet),
                    "rank": float(hit.get("_rankingScore") or (1.0 / (position + 1))),
                }
            )
        total = payload.get("estimatedTotalHits")
        if total is None:
            total = payload.get("totalHits", len(items))
        return {"items": items, "total": int(total)}
