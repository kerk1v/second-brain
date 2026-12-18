# Local development stack

Phase 1 local stack: PostgreSQL 16 + pgvector, the Python API and the Next.js
web app.

```sh
cd infra/compose
docker compose up --build
```

- Web: http://localhost:3000 (sign in with any email; dev auth)
- API: http://localhost:8000 (OpenAPI at /docs)
- Postgres: localhost:5432, database `secondbrain`

The API container runs `alembic upgrade head` before starting uvicorn.

The credentials here are local development defaults and must never be used
in the test or production clusters.
