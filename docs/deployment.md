# Deployment guide

This guide covers running SkillMatch AI outside a laptop. The default Docker Compose stack is a good starting point; production deployments need a few explicit decisions around the model cache, TLS, rate limiting, and the single-process analysis store.

## Sizing

Two backend images are available through the `INSTALL_ML` build argument:

- `INSTALL_ML=true` (default): installs the CPU torch stack and `sentence-transformers`. On first start the backend downloads the multilingual MiniLM model into a named volume. The model cache is about 470 MB, so plan several GB of disk for the full image plus cache and enough RAM to hold the model while serving.
- `INSTALL_ML=false`: builds the small model-free image. The backend runs on the deterministic lexical backend and every result is returned with `is_degraded: true` and flagged in the UI.

For production, keep the transformer image on one machine with a persistent volume for the cache. If you want a small edge deployment and can accept degraded results, use `INSTALL_ML=false`.

## Model cache

The backend writes the Hugging Face cache to `/home/appuser/.cache/huggingface`. The Compose stack already mounts a named volume there:

```yaml
volumes:
  - model-cache:/home/appuser/.cache/huggingface
```

Keep that volume across rebuilds and restarts. Otherwise every new container pays the download cost again.

To pre-download the model before going live, run the repository helper:

```bash
cd backend
python scripts/download_models.py
```

With `ENABLE_TRANSFORMER_EMBEDDINGS=false`, the script reports that there is nothing to download and the engine uses the lexical backend.

## Production environment

Start from `backend/.env.example` and change at least these values:

```bash
APP_ENV=production
LOG_LEVEL=INFO
LOG_JSON=true

# Explicit frontend origin only. Wildcard CORS is rejected at startup.
CORS_ORIGINS=https://skillmatch.example.com

# Your real hostnames, not "*".
TRUSTED_HOSTS=skillmatch.example.com

ENABLE_TRANSFORMER_EMBEDDINGS=true
MODEL_NAME=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
MODEL_CACHE_DIR=/home/appuser/.cache/huggingface

REDACT_PII_IN_REPORTS=true
```

The application refuses to start with `CORS_ORIGINS=*`. Keep `REDACT_PII_IN_REPORTS=true` unless you have a specific reason and have audited the report surface.

## Health and readiness

The backend exposes two different endpoints:

- `GET /api/v1/health` is a liveness probe. It answers as soon as the process is alive, even while the model is still downloading.
- `GET /api/v1/readiness` reports what the engine would do right now: `status` is `ready` or `degraded`, and the payload includes `embedding_backend`, `model_name`, `model_loaded`, `taxonomy_skills`, and `active_analyses`.

Gate traffic on `/api/v1/readiness`, not `/health`. A deployment that restarts the container because the model is still warming up would make first startup worse; a deployment that routes traffic before the model is ready would silently serve degraded results. Readiness reports both cases honestly.

The frontend container exposes `/healthz` for its own liveness check.

## Reverse proxy and TLS

The backend runs with `--proxy-headers`, so it expects a trusted reverse proxy in front that sets `X-Forwarded-Proto` and `X-Forwarded-For`. The bundled frontend nginx already proxies `/api/` to the backend and forwards those headers.

Terminate TLS at an edge proxy. A minimal nginx example in front of the frontend container:

```nginx
server {
    listen 443 ssl http2;
    server_name skillmatch.example.com;

    ssl_certificate     /etc/ssl/skillmatch.example.com.crt;
    ssl_certificate_key /etc/ssl/skillmatch.example.com.key;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;

        proxy_connect_timeout 10s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}
```

The edge proxy should overwrite incoming `X-Forwarded-*` headers, not append to values supplied by the client. The examples use `$remote_addr` deliberately for `X-Forwarded-For`; if you chain trusted proxies, overwrite the header at the edge from the client-facing address instead of using `$proxy_add_x_forwarded_for`, which can preserve a client-supplied value.

## Rate limiting

The application ships without rate limiting by design. Put a rate limiter and a request-size limit in front of `POST /api/v1/analyses`, because file parsing and model inference are the expensive paths.

Example nginx rule on the edge or frontend proxy:

```nginx
limit_req_zone $binary_remote_addr zone=analyses:10m rate=5r/m;

location = /api/v1/analyses {
    limit_req zone=analyses burst=5 nodelay;
    client_max_body_size 12m;
    proxy_pass http://backend:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Adjust the rate to your expected load. The point is that a single anonymous request cannot consume unbounded parser or inference time.

## Single-worker constraint

The analysis store is in-memory and per-process. The backend already runs with `--workers 1`, so a single container is correct. Do not run multiple backend workers or put two backend instances behind a round-robin load balancer until the repository layer is moved to a shared store; otherwise a client can create an analysis on one instance and receive `ANALYSIS_NOT_FOUND` from another.

If you need horizontal scaling, wait for a shared repository layer (for example Redis) rather than duplicating the in-memory store.

## Read-only root filesystem

The shipped backend runs as a non-root user and keeps the model cache on a volume. For a hardened deployment, also make the container root filesystem read-only and provide writable paths only where the app writes:

```yaml
backend:
  read_only: true
  tmpfs:
    - /tmp
  volumes:
    - model-cache:/home/appuser/.cache/huggingface
```

The frontend nginx container also runs as its own non-root user.

## Worked example: small VPS with Compose

1. Clone the repository on the VPS.
2. Set `INSTALL_ML=true` (or `false` for a degraded, smaller deployment).
3. Set `CORS_ORIGINS`, `TRUSTED_HOSTS`, and `LOG_JSON` for the real host.
4. Run `docker compose up --build -d`.
5. Put a TLS-terminating reverse proxy in front of port `8080`.
6. Add a rate limit and body-size limit for `/api/v1/analyses`.
7. Check `GET /api/v1/readiness` through the proxy before sending traffic.

Platform notes:

- Fly.io: use a single machine and a persistent volume mounted at `/home/appuser/.cache/huggingface`; set `TRUSTED_HOSTS` to the app hostname. Fly handles TLS termination.
- Railway: use one service instance and a persistent disk at the model cache path; set the healthcheck path to `/api/v1/readiness` and the platform hostname in `TRUSTED_HOSTS`.
- Render: use one web service, mount a disk at `/home/appuser/.cache/huggingface`, set the health check to `/api/v1/readiness`, and configure TLS on the platform.

On every platform, keep `CORS_ORIGINS` explicit and keep the model cache persistent.
