# Hosted containment

Keep the agent API, memory service, PostgreSQL, and Qdrant **off or on a
private, access-controlled network**. Do not expose these services through
public ingress. Only the marketing site is public. This code does not change
repository visibility, existing hosting, ingress, or credentials.

## Agent API

- A single trusted operator can run the API on loopback with
  `uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1`. Inject a
  unique high-entropy server-only `API_KEY` (for example, a URL-safe token).
  With no valid key configured, all agent routes return 401.
- The operator supplies `Authorization: Bearer <token>` on **every** request,
  including task and session operations, SSE, feedback, and approvals. Query
  strings do not authenticate. Never put any credential in a URL, logs, or
  browser configuration. Leave API docs/OpenAPI unexposed.
- A shared token is not user identity or session ownership. The operator can
  see transcripts and approve file edits; use a dedicated workspace and
  account. A separate session ID does not make this safe for multiple users.
- Model-requested shell commands (including the CLI) are disabled before
  approval and execution. This is not a general sandbox; file tools and their
  fixed search and Git helpers still work. Do not re-enable command execution
  without review of a separate local capability and its approval boundary.

## Memory service and local databases

- Leave the service stopped unless needed by the trusted operator. For local
  development, inject a disposable `POSTGRES_PASSWORD` using a local secret
  source, then use `docker compose -f infrastructure/docker-compose.yml`.
  PostgreSQL (`127.0.0.1:5433`) and Qdrant (`127.0.0.1:6333` and
  `127.0.0.1:6334`) only publish to loopback. This Compose configuration is
  not a hosted deployment template.
- In `services/memory-service`, inject a `DATABASE_URL` using the
  `postgresql+psycopg` driver and its own injected password. Supply a separate,
  independently generated `MEMORY_SERVICE_API_KEY` as a server-only bearer
  credential. The agent's `API_KEY` is not a fallback. When intentionally
  running the memory service, bind it to loopback, e.g.
  `uvicorn app.main:app --host 127.0.0.1 --port 8001`.
- The service cannot start without a valid DSN; without a valid service
  credential, all private requests return 401. Only `/` and `/health` return
  generic process liveness, not database or vector status. Schema and
  collection setup are no longer HTTP operations. Prepare any required schema
  and collection out of band under separate operator authorization before
  enabling storage. A caller-supplied `user_id` is not authorized identity:
  require identity-based memory access before any multi-user sharing.

## Browser restoration and rollback

`/new` and `/sessions/<id>` are not routes on the marketing site. Do not restore
the composer, sidebar, or streaming UI without an approved authenticated
server-side relay that binds the authenticated identity to each task, session,
stream, approval, and memory operation. Keep credentials on the server; never
use public build-time variables or query strings for secrets. Keep these
surfaces private/off on rollback too; do not restore prior public routes,
shell execution, HTTP setup, or non-loopback port bindings.
