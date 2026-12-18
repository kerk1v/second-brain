from __future__ import annotations


async def test_healthz(client) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-Id"]


async def test_readyz(client) -> None:
    response = await client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


async def test_not_found_uses_problem_details(client) -> None:
    response = await client.get("/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"] == "urn:secondbrain:problem:not-found"
    assert body["status"] == 404
    assert body["title"]
    assert body["detail"]
    assert body["request_id"] == response.headers["X-Request-Id"]
    assert body["request_id"]


async def test_validation_error_is_problem_details(client) -> None:
    response = await client.post("/v1/dev/session", json={"email": "a"})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"] == "urn:secondbrain:problem:validation-error"
    assert body["status"] == 422
    assert body["errors"]
    assert body["request_id"] == response.headers["X-Request-Id"]


async def test_missing_auth_token_is_401_problem(client) -> None:
    response = await client.get("/v1/me")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["www-authenticate"] == "Bearer"
    body = response.json()
    assert body["type"] == "urn:secondbrain:problem:unauthorized"
    assert body["status"] == 401


async def test_invalid_token_is_401_problem(client) -> None:
    response = await client.get("/v1/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert response.json()["type"] == "urn:secondbrain:problem:unauthorized"
