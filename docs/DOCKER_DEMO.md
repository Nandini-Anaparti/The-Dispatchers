# M3 Docker demo – The Dispatchers

This adds a separate two-container demo to the existing single-container developer setup.
**Do not replace `app/`, `frontend/`, `Dockerfile`, or `compose.yaml` with the snapshot from Drive.**

## Requirements

- Docker Desktop with Docker Compose v2.24 or later (or Docker Engine + Compose)
- Run commands in the directory containing `compose.yaml`

## One-time setup

The generated ZIP includes a fresh signing key for the classroom demo. When running from a source checkout, generate your own demo-only key and keep `release/demo.env` out of Git.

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
docker compose up -d --no-build --pull never --wait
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

The smoke test verifies the browser proxy, staff and report pages, API health, authenticated order placement, restaurant ownership rules, delivery creation, driver assignment, dispatch, completion, and all three reports. It changes the demo-only volume data. Reset the demo before a live presentation if you want the original records.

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

## Build a submission ZIP

Run `python release/package.py` from the source checkout to build the two images and create `dist/Dispatchers-M3-Docker.zip`. Use `--source-only` to create a separate ZIP that builds the images on the recipient's machine. Both ZIPs include these instructions as `START-HERE.md`.
