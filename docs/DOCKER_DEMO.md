# M3 Docker demo – The Dispatchers

This adds a separate two-container demo to the existing single-container developer setup.
**Do not replace `app/`, `frontend/`, `Dockerfile`, or `compose.yaml` with the snapshot from Drive.**

## Requirements

- Docker Desktop with Docker Compose v2 (or Docker Engine + Compose v2)
- Run all commands from the repository root

## One-time setup

Generate a local demo-only authentication signing key. Never commit `release/demo.env`.

macOS / Linux / GitHub Codespaces:

```bash
printf 'AUTH_SECRET_KEY=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" > release/demo.env
```

Windows PowerShell:

```powershell
$secret = python -c "import secrets; print(secrets.token_urlsafe(32))"
"AUTH_SECRET_KEY=$secret" | Set-Content release/demo.env
```

The demo seeds are copied into the Docker image, then Docker initializes a **separate named volume** on the first run. Your repository's `data/users.json`, `data/orders.json`, `data/carts.json`, and `data/deliveries.json` are not mounted or overwritten.

## Load the images

```bash
docker load -i dispatchers-m3-images.tar
```

## Build and run

```bash
docker compose -f compose.yaml up -d --build --wait
```

- App: http://localhost:8080/
- API documentation: http://localhost:8080/docs
- Health check: http://localhost:8080/health

The Nginx frontend proxies API requests to the backend, so only port 8080 is published to the local host. To choose another port, set `DISPATCHERS_PORT=8081` in a repository-root `.env` file (not `release/demo.env`).

## Demo accounts

All accounts use the classroom-only password `DispatchersDemo123!`.

| Role | Email |
|---|---|
| Customer | `customer@example.com` |
| Restaurant owner | `manager@example.com` |
| Administrator | `admin@example.com` |

## Demonstrate the full workflow

From a fresh demo, run:

```bash
docker compose -f compose.yaml exec -T backend python release/smoke.py
```

The smoke test verifies the browser proxy, API health, authenticated order placement, restaurant ownership rules, delivery creation, driver assignment, dispatch, completion, and the revenue report. It **changes the demo-only volume data**; reset it before a live presentation if you want the original records.

## Stop / reset

```bash
docker compose -f compose.yaml down
```

To discard demo orders and restore the original seeded state:

```bash
docker compose -f compose.yaml down -v
docker compose -f compose.yaml up -d --build --wait
```

`down -v` deletes the named demo volume; don't use it on another Compose project containing important data.

## Verify the application separately

```bash
python -m pytest -v
docker compose -f compose.yaml ps
docker compose -f compose.yaml logs --tail=100 backend
```

The supplied Google Drive archive contains prebuilt Linux amd64 Docker images, but those are **not** included in this Git-friendly integration. Build Docker images from the latest GitHub source so the demo represents the team's current code. Do not commit the ~91 MB tar file.

After validation, add the configuration, tests/evidence, and this documentation through a reviewed PR. Do not include the demo environment key in Git.
