# Document Indexing Service

A multi-tenant document indexing and search service that allows users to upload, store, delete, and search through documents using natural language. Built as a fully local, dockerized MVP.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Services](#services)
- [How It Works](#how-it-works)
- [Local Setup](#local-setup)
- [Accessing Portals](#accessing-portals)
- [Observability Dashboards](#observability-dashboards)
- [End-to-End Tests](#end-to-end-tests)
- [User Guide](#user-guide)
- [Admin Guide](#admin-guide)
- [Local Environment Constraints](#local-environment-constraints)
- [Future Goals](#future-goals)

---

## Architecture Overview

```mermaid
graph TB
    subgraph Client
        UI[UI Service<br/>React + nginx<br/>:3000]
    end

    subgraph Application Services
        AUTH[Auth Service<br/>FastAPI :8001]
        DOC[Document Service<br/>FastAPI :8002]
        SEARCH[Search Service<br/>FastAPI :8003]
        WORKER[Indexing Worker<br/>Python consumer]
    end

    subgraph Backing Services
        PG[(PostgreSQL<br/>users · tenants<br/>metadata · audit<br/>encryption keys)]
        MINIO[(MinIO<br/>encrypted blobs<br/>:9000)]
        REDIS[(Redis<br/>job queue<br/>:6379)]
        OS[(OpenSearch<br/>BM25 + kNN vectors<br/>:9200)]
    end

    subgraph Observability
        PROM[Prometheus<br/>:9090]
        GRAFANA[Grafana<br/>:3001]
        LOKI[Loki<br/>:3100]
        PROMTAIL[Promtail]
    end

    UI -->|JWT| AUTH
    UI -->|JWT| DOC
    UI -->|JWT| SEARCH

    AUTH --> PG
    DOC --> PG
    DOC --> MINIO
    DOC -->|push job| REDIS
    DOC -->|delete chunks| OS
    SEARCH --> PG
    SEARCH -->|BM25 + kNN| OS

    REDIS -->|consume job| WORKER
    WORKER --> PG
    WORKER --> MINIO
    WORKER -->|index chunks| OS

    PROM -->|scrape /metrics| AUTH
    PROM -->|scrape /metrics| DOC
    PROM -->|scrape /metrics| SEARCH
    GRAFANA --> PROM
    GRAFANA --> LOKI
    PROMTAIL -->|push logs| LOKI
    PROMTAIL -.->|docker socket| AUTH
    PROMTAIL -.->|docker socket| DOC
    PROMTAIL -.->|docker socket| SEARCH
    PROMTAIL -.->|docker socket| WORKER
```

---

## Services

| Service | Technology | Responsibility |
|---|---|---|
| `ui-service` | React + nginx | Email-based dev login, upload/delete docs, natural language search UI |
| `auth-service` | Python FastAPI | Dev email login, JWT issuance, tenant/user management, RBAC, per-tenant key generation |
| `document-service` | Python FastAPI | Upload, download, delete documents; Fernet encryption; MinIO storage; audit logging; supports `.txt`, `.pdf`, `.docx` up to 10MB |
| `indexing-worker` | Python (worker) | Consumes Redis jobs, extracts text (txt/pdf/docx), generates embeddings, indexes chunks into OpenSearch |
| `search-service` | Python FastAPI | Hybrid search (BM25 + kNN via OpenSearch), Reciprocal Rank Fusion, <1s server-side SLA |
| `postgresql` | PostgreSQL 15 | Users, tenants, document metadata, audit logs, encryption keys |
| `minio` | MinIO | Encrypted document blob storage (S3-compatible) |
| `opensearch` | OpenSearch 2.13 | BM25 keyword search + kNN vector search in a single index per tenant |
| `redis` | Redis | Async job queue between document-service and indexing-worker |
| `prometheus` | Prometheus | Scrapes `/metrics` from all FastAPI services |
| `grafana` | Grafana | Pre-provisioned dashboard: request rate, error rate, p50/p95 latency, logs |
| `loki` | Grafana Loki | Centralized log aggregation |
| `promtail` | Grafana Promtail | Tails Docker container logs and ships to Loki |

---

## How It Works

### Authentication & Tenant Isolation

1. User logs in with any email via `POST /auth/login`. No password or OAuth required — designed for local dev.
2. On first login, a tenant is auto-provisioned (named after the email domain), a unique Fernet encryption key is generated, and the user is created with `owner` role.
3. The auth-service returns a JWT containing `user_id`, `tenant_id`, `email`, and `role`. Every request to every service validates this JWT. Tenant context is derived from the token — no user can cross tenant boundaries.

### Document Upload & Encryption

1. User uploads a `.txt`, `.pdf`, or `.docx` file (max 10MB) via the UI.
2. `document-service` validates file type and size, then fetches the tenant's Fernet key from PostgreSQL.
3. The file content is encrypted with that key before being stored in MinIO. The encryption is per-tenant — no two tenants share a key.
4. Document metadata (filename, size, tenant, uploader, timestamps) is stored in PostgreSQL.
5. A job is pushed to Redis: `{ tenant_id, document_id, minio_path }`.
6. An audit log entry is written to PostgreSQL.

### Indexing Pipeline

1. `indexing-worker` picks up the Redis job.
2. Fetches and decrypts the document from MinIO using the tenant's key.
3. Extracts raw text based on file type:
   - `.txt` — plain UTF-8 decode
   - `.pdf` — `pdfminer.six` text extraction
   - `.docx` — `python-docx` paragraph and table extraction
4. Generates a vector embedding using `sentence-transformers` (`all-MiniLM-L6-v2`) — runs fully locally, no external API calls.
5. Indexes each chunk into OpenSearch as a single document containing both the raw text (`chunk_text`, for BM25) and the embedding vector (`embedding`, for kNN). One OpenSearch index per tenant: `documents_{tenant_id}`.
6. Document becomes searchable within ~5–10 seconds of upload.

### Hybrid Search

Every search query goes through two parallel legs and results are merged:

**Semantic Search (OpenSearch kNN)**
- Query is embedded into a vector using the same `sentence-transformers` model.
- OpenSearch performs HNSW approximate nearest-neighbor search against the `embedding` field within the tenant's index.
- Results with cosine similarity < `0.4` (OpenSearch score < `1.4`) are filtered out.
- Catches conceptually similar content even without exact word matches.
- Example: query `"contract termination"` matches a doc containing `"end of agreement"`.

**Keyword Search (OpenSearch BM25)**
- Query is run as an OpenSearch `match` query against the `chunk_text` field using the English analyzer.
- Results are ranked by BM25 — accounts for term frequency and inverse document frequency.
- Catches exact and partial word matches that semantic search may rank lower.
- Example: query `"GDPR Article 17"` returns exact matches reliably.

**Result Fusion (RRF)**
- Both legs run in parallel against the same OpenSearch index and return independent ranked lists.
- Reciprocal Rank Fusion (RRF) merges both lists using rank position only — score scales don't matter.
- Chunks from the same document are deduplicated; the document's highest-ranked chunk is kept.
- Documents that rank well in both legs are boosted to the top.
- Target: <1 second server-side processing time.

### Role-Based Access Control

| Role | Permissions |
|---|---|
| `owner` | Upload, download, delete, search, manage users |
| `reader` | Download, search only |

### Audit Logging

Every write action (upload, delete, permission change) is logged to a PostgreSQL `audit_logs` table with `user_id`, `tenant_id`, `action`, `resource_id`, and `timestamp`.

---

## Local Setup

### Prerequisites

- Docker Desktop (or Docker Engine + Docker Compose)

### Running Locally

```bash
# Clone the repo
git clone <repo-url>
cd doc-indexing-service

# Copy and fill in environment variables
cp .env.example .env
# Only required: set JWT_SECRET to any long random string

# Start all services
docker compose up --build

# Services will be available at:
# UI:                  http://localhost:13000
# Auth Service:        http://localhost:18001
# Document Service:    http://localhost:18002
# Search Service:      http://localhost:18003
# MinIO Console:       http://localhost:9001
# OpenSearch REST API: http://localhost:9200
# Grafana:             http://localhost:3002
# Prometheus:          http://localhost:9091
```

> **Note:** First build takes 5–15 minutes — PyTorch and the `all-MiniLM-L6-v2` model are downloaded and baked into the Docker image. Subsequent builds are fast.

### Signing In

No Google account needed. Open `http://localhost:13000` and enter any email (e.g. `test@example.com`). Click **Sign In** — the first login auto-creates your account and tenant. Subsequent logins with the same email return the same account.

### Environment Variables

| Variable | Description |
|---|---|
| `JWT_SECRET` | Secret key for signing JWTs (required) |
| `POSTGRES_URL` | PostgreSQL connection string |
| `MINIO_ENDPOINT` | MinIO host (default: `minio:9000`) |
| `MINIO_ACCESS_KEY` | MinIO access key |
| `MINIO_SECRET_KEY` | MinIO secret key |
| `REDIS_URL` | Redis connection string |
| `OPENSEARCH_URL` | OpenSearch host (default: `http://opensearch:9200`) |

---

## Accessing Portals

Once all containers are running (`docker compose up -d`), the following portals are available:

| Portal | URL | Credentials | Purpose |
|---|---|---|---|
| **User App** | `http://localhost:13000` | Any email (no password) | Upload, search, delete documents |
| **Auth API Docs** | `http://localhost:18001/docs` | — | Swagger UI for auth endpoints |
| **Document API Docs** | `http://localhost:18002/docs` | — | Swagger UI for document endpoints |
| **Search API Docs** | `http://localhost:18003/docs` | — | Swagger UI for search endpoints |
| **MinIO Console** | `http://localhost:9001` | `minioadmin` / `minioadmin` | Browse encrypted file storage |
| **OpenSearch API** | `http://localhost:9200` | — | Query indices, inspect mappings, check cluster health |
| **Grafana** | `http://localhost:3002` | `admin` / `admin` | Pre-built service dashboard (metrics + logs) |
| **Prometheus** | `http://localhost:9091` | — | Raw metrics explorer and scrape targets |

---

## Observability Dashboards

The stack ships with a fully pre-configured observability layer. No manual setup is needed — everything is provisioned automatically on first `docker compose up`.

### Grafana — `http://localhost:3002`

**Login:** `admin` / `admin` (or the value of `GRAFANA_PASSWORD` in your `.env`)

A pre-built dashboard named **"Doc Indexing Service"** is available under `Dashboards → Doc Indexing Service`. It shows:

| Panel | What it shows |
|---|---|
| HTTP Request Rate (req/s) | Requests per second per service (auth, document, search) |
| HTTP Error Rate (5xx/s) | Server error rate per service |
| Request Latency p95 (ms) | 95th percentile response time per service |
| Request Latency p50 (ms) | Median response time per service |
| Service Logs | Live structured logs from all services, streamed from Loki |

> Metrics refresh every 10 seconds. The dashboard uses Prometheus for metrics and Loki for logs — both are auto-provisioned as datasources.

### Prometheus — `http://localhost:9091`

Raw metrics explorer. Useful for ad-hoc queries.

- Go to **Status → Targets** to verify all three services are being scraped (`auth-service:8001`, `document-service:8002`, `search-service:8003`)
- Each FastAPI service exposes metrics at `/metrics` (e.g. `http://localhost:18001/metrics`)
- Key metrics: `http_requests_total`, `http_request_duration_seconds_bucket`, `http_request_duration_seconds_count`

### Structured Logs

All services emit structured JSON logs to stdout. Promtail collects them automatically from the Docker socket and ships them to Loki.

Each log line is tagged with the container's `service` label, so Grafana's logs panel can filter by service. Example log entry:

```json
{"asctime": "2024-01-15 10:23:45,123", "levelname": "INFO", "name": "app.routes.documents", "message": "Document uploaded", "service": "document-service"}
```

---

## End-to-End Tests

The `tests/e2e/` directory contains a full end-to-end test suite that runs against the live Docker Compose stack. Tests exercise every major requirement through real HTTP calls — no mocking.

### What Is Covered

| File | Area | Tests |
|---|---|---|
| `test_auth.py` | Auth Service | Dev login (new user creates owner+tenant+key, idempotency, email normalisation, input validation), `GET /auth/me`, JWT enforcement across all services |
| `test_documents.py` | Document Service | Upload `.txt` / `.pdf` / `.docx`, unsupported-type rejection, 10 MB size limit (boundary value), same-filename overwrite, list (sorted by date), get by ID, delete |
| `test_search.py` | Search Service | Input validation, empty-result handling, `took_ms` field, `limit` parameter, keyword search, semantic search, result field schema |
| `test_multitenancy.py` | Tenant isolation | Cross-tenant document list/get/delete isolation, search index isolation, user-list and role-update isolation |
| `test_rbac.py` | Role-Based Access | Owner: all operations; Reader: upload/search allowed, delete/role-update denied (403); role value validation; tenant user listing |

Tests that depend on the async indexing worker (and therefore poll for up to 45 seconds) are marked `@pytest.mark.slow`.

### Setup

```bash
# 1. Start the full stack first
docker-compose up -d

# 2. Install test dependencies (Python 3.11+)
pip install -r tests/e2e/requirements.txt
```

### Running the Tests

**In Docker (recommended — no local Python setup needed):**

```bash
# Run all tests inside Docker
docker compose --profile test run --rm test-runner

# Skip slow tests (no indexing-worker wait)
docker compose --profile test run --rm test-runner pytest -v -m "not slow"

# Run a specific file
docker compose --profile test run --rm test-runner pytest -v test_auth.py
```

**Locally against a running stack:**

```bash
cd tests/e2e
pip install -r requirements.txt

# Run all tests
pytest -v

# Skip slow tests
pytest -v -m "not slow"

# Run a specific file
pytest -v test_auth.py
pytest -v test_documents.py
pytest -v test_rbac.py
pytest -v test_multitenancy.py
pytest -v test_search.py
```

### Test Design Notes

- **No shared state between tests.** Every test that mutates data uses a fixture that logs in with a randomly generated email, creating a fresh isolated tenant automatically.
- **Unique emails prevent cross-run pollution.** Emails contain a UUID fragment (e.g. `test-a3f9b2c1d0@e2etest.com`), so repeated test runs never collide.
- **Slow tests poll, not sleep.** `wait_for_search_results()` retries the search endpoint every 3 seconds (up to 45 s) rather than a fixed sleep, so they pass as fast as the indexing worker completes.
- **External dependencies required.** Tests run against the live stack (internal Docker hostnames when run via `docker compose --profile test run`, or localhost ports 18001/18002/18003 when run locally). If a service is down, the relevant tests will fail with a connection error rather than silently pass.

---

## User Guide

### Signing In

1. Open `http://localhost:13000`
2. Enter any email address (e.g. `alice@example.com`) and click **Sign In**
3. First login auto-creates your account and a private tenant — no password needed
4. Subsequent logins with the same email return the same account and all your documents

### Uploading a Document

1. In the left panel, click the file area and select a `.txt`, `.pdf`, or `.docx` file (max 10MB)
2. Click **Upload**
3. Wait ~5–10 seconds for the document to be indexed and become searchable
4. The document will appear in the **Documents** list below

### Searching Documents

1. In the right panel, type a natural language query (e.g. `"what are the payment terms?"`)
2. Click **Search**
3. Results show matched text snippets with a source badge:
   - `semantic` — matched by meaning (vector similarity ≥ 0.4)
   - `keyword` — matched by exact/partial words
   - `both` — matched by both (highest confidence)
4. The time taken is shown below the search bar

### Deleting a Document

- Only users with the `owner` role can delete documents
- Click the **Delete** button next to any document in the list
- Deletion is permanent — the file is removed from storage and the index immediately

### Roles

| Role | Can upload | Can search | Can delete | Can manage users |
|---|---|---|---|---|
| `owner` | ✅ | ✅ | ✅ | ✅ |
| `reader` | ✅ | ✅ | ❌ | ❌ |

> The first user to sign in with a given email domain becomes the `owner` of that tenant. Additional users can be added and assigned roles via the API.

### Inviting Another User to Your Tenant

User management is currently API-only. Use the Swagger UI at `http://localhost:18001/docs`:

1. Sign in first to get a JWT token
2. Call `GET /auth/login` with the new user's email to create their account
3. Call `PUT /users/{user_id}/role` with `{ "role": "reader" }` to assign their role

---

## Admin Guide

### Checking Service Health

```bash
# All containers
docker compose ps

# Logs for a specific service
docker logs doc-indexing-service-auth-service-1 -f
docker logs doc-indexing-service-document-service-1 -f
docker logs doc-indexing-service-search-service-1 -f
docker logs doc-indexing-service-indexing-worker-1 -f
```

### MinIO File Storage (`http://localhost:9001`)

- Login: `minioadmin` / `minioadmin`
- All uploaded documents are stored in the `documents` bucket
- Files are stored at path: `{tenant_id}/{document_id}/{filename}`
- Files are **Fernet-encrypted** — downloading directly gives ciphertext, not readable content
- Decryption only happens through the `document-service`

### OpenSearch (`http://localhost:9200`)

No login required (security disabled for local dev). Each tenant has a dedicated index named `documents_{tenant_id}` (hyphens replaced with underscores).

Useful API calls:
```bash
# Check cluster health
curl http://localhost:9200/_cluster/health?pretty

# List all tenant indices
curl http://localhost:9200/_cat/indices/documents_*?v

# View index mapping for a tenant
curl http://localhost:9200/documents_<tenant_id>/_mapping?pretty

# Count indexed chunks for a tenant
curl http://localhost:9200/documents_<tenant_id>/_count?pretty

# Run a test BM25 search
curl -X GET "http://localhost:9200/documents_<tenant_id>/_search?pretty" \
  -H "Content-Type: application/json" \
  -d '{"query": {"match": {"chunk_text": "your query here"}}, "size": 3}'
```

### PostgreSQL (Direct Access)

```bash
docker exec -it doc-indexing-service-postgresql-1 psql -U docuser -d docindex
```

Useful queries:
```sql
-- List all tenants
SELECT * FROM tenants;

-- List all users
SELECT u.email, u.role, t.name AS tenant FROM users u JOIN tenants t ON u.tenant_id = t.id;

-- List all documents
SELECT filename, size_bytes, created_at FROM documents ORDER BY created_at DESC;

-- View audit logs
SELECT action, resource_type, resource_id, created_at FROM audit_logs ORDER BY created_at DESC LIMIT 20;
```

### Restarting Services

```bash
# Restart all
docker compose restart

# Restart a specific service
docker compose restart auth-service
docker compose restart indexing-worker

# Full rebuild (after code changes)
docker compose up -d --build
```

### Stopping Everything

```bash
# Stop containers (preserves data volumes)
docker compose down

# Stop and wipe all data (destructive)
docker compose down -v
```

---

## Local Environment Constraints

These are known limitations that exist specifically because this is a local Docker Compose deployment, not a production cloud system.

### Performance
- **Embeddings are CPU-bound.** `sentence-transformers` runs on CPU in Docker. On large documents or high concurrency, indexing may be slow. No GPU acceleration is configured.
- **Single-instance services.** Every service runs as a single container. There is no horizontal scaling, load balancing, or failover.
- **In-memory Redis.** Redis is not persisted to disk by default. If Redis restarts, pending indexing jobs are lost — documents must be re-uploaded to trigger re-indexing.
- **OpenSearch is single-node.** No replication or sharding. Configured with 512MB heap — large document sets or high concurrency may require increasing `OPENSEARCH_JAVA_OPTS`.

### Storage
- **No true object storage durability.** MinIO is running locally in a single container. Data is persisted via Docker volume but has no redundancy.
- **PostgreSQL has no replication.** Single-node Postgres. No read replicas, no WAL archiving, no point-in-time recovery.

### Security
- **Encryption keys are stored in the same database as the data.** In production this is a significant risk — keys and ciphertext should never coexist in the same store. Locally this is acceptable for MVP purposes.
- **TLS is not configured.** All inter-service communication is over plain HTTP inside the Docker network. No HTTPS for the UI or APIs locally.
- **No OAuth in dev mode.** Authentication uses a simple email-based login with no password. Suitable for local testing only — not for production.

### Scalability
- **No message queue persistence or dead-letter queues.** Failed indexing jobs are not retried automatically.
- **No rate limiting.** APIs are unprotected against request flooding.
- **1GB per-tenant storage limit is not enforced at the infrastructure level** — it is enforced at the application level in `document-service`.

### Observability
- **No distributed tracing.** No Jaeger, Zipkin, or OpenTelemetry configured. Logs and metrics are available but there are no trace IDs linking a request across services.
- **Promtail requires Docker socket access.** The `promtail` container mounts `/var/run/docker.sock`. On some Docker Desktop configurations this may require granting socket access permissions.

---

## Future Goals

These are the architectural improvements that would be made when moving off local constraints to a production cloud environment.

### Infrastructure & Deployment
- **Kubernetes (K8s)** for orchestration — horizontal pod autoscaling per service based on CPU/memory/queue depth.
- **Helm charts** for reproducible, versioned deployments across environments (staging, prod).
- **Managed cloud services** to replace local containers:
  - PostgreSQL → AWS RDS / Cloud SQL (with read replicas, automated backups, PITR)
  - MinIO → AWS S3 / GCS (with versioning, cross-region replication, lifecycle policies)
  - Redis → AWS ElastiCache / Upstash (with persistence and cluster mode)
  - OpenSearch → Amazon OpenSearch Service (multi-AZ, dedicated master nodes, UltraWarm storage)

### Search & Indexing
- **GPU-accelerated embedding generation** (NVIDIA CUDA) to bring indexing latency from seconds to milliseconds.
- **Larger, more capable embedding models** (e.g., `bge-large`, `text-embedding-3-large`) for higher-quality semantic search, once GPU budget allows.
- ~~**Hybrid search (BM25 + kNN)**~~ ✅ Shipped — OpenSearch handles both BM25 keyword search and kNN semantic search in a single index per tenant, merged with Reciprocal Rank Fusion.
- **Re-ranking layer** — add a cross-encoder re-ranker (e.g., `ms-marco-MiniLM`) as a final pass after RRF to further improve result quality. OpenSearch also supports native Learning to Rank (LTR).
- **OpenSearch hybrid search pipeline** — replace the Python RRF implementation with OpenSearch's native hybrid query + normalization processor for lower latency.
- **Chunking strategy improvements** — sliding window chunking with overlap instead of fixed-size chunks for better retrieval on long documents.
- **Incremental indexing** — diff-based re-indexing on document update instead of full re-index.

### Security
- **Dedicated Key Management Service (KMS)** — per-tenant encryption keys managed by AWS KMS / GCP KMS / HashiCorp Vault. Keys never stored alongside encrypted data.
- **Bring Your Own Key (BYOK)** — allow enterprise tenants to supply and rotate their own encryption keys.
- **TLS everywhere** — mutual TLS between internal services; HTTPS termination at the ingress/load balancer.
- **Secrets management** — all credentials via Vault or AWS Secrets Manager, not environment variables.
- **SOC2 / GDPR compliance** — data residency controls, right-to-erasure enforcement, audit log immutability (write-once storage).

### Scalability & Reliability
- **Persistent, durable message queue** — migrate from Redis to Kafka or AWS SQS with dead-letter queues, at-least-once delivery guarantees, and automatic retries for the indexing pipeline.
- **Rate limiting & quotas** — per-tenant API rate limits enforced at the gateway layer.
- **CDN for UI** — serve the React app via CloudFront / Fastly for global latency reduction.
- **Storage quota enforcement at infrastructure level** — S3 bucket policies or quotas rather than application-level checks.

### Observability
- ~~**Centralized logging**~~ ✅ Shipped — structured JSON logs via `python-json-logger`, collected by Promtail, streamed to Loki, visible in Grafana.
- ~~**Metrics & dashboards**~~ ✅ Shipped — Prometheus scraping `/metrics` from all FastAPI services; pre-built Grafana dashboard with request rate, error rate, p50/p95 latency, and live logs.
- **Alerting** — PagerDuty / Alertmanager alerts for SLA breaches (e.g. p95 latency > 1s, error rate > 1%).
- **Distributed tracing** — OpenTelemetry instrumentation across all services, exported to Jaeger or Tempo.
- **SLO tracking** — explicit p50/p95/p99 search latency SLOs with error budget tracking.

### Product Features
- ~~**PDF and Word document support**~~ ✅ Shipped — `.pdf` via `pdfminer.six`, `.docx` via `python-docx`.
- **Document preview** — render document content inline in the UI.
- **Search filters** — filter by upload date, file type, uploader, tags.
- **Document tagging and metadata** — user-defined tags for organization and filtered search.
- **Webhooks** — notify external systems when documents are uploaded, indexed, or deleted.
- **Bulk upload** — multi-file upload with batch indexing.
- **Admin dashboard** — tenant-level usage stats, storage consumption, audit log viewer.
