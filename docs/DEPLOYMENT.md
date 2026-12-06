# Deployment guide

Stack: React/Vite PWA served by nginx → FastAPI (single worker) → PostgreSQL. Files (uploaded/generated PDFs, images) live on a volume, never in a public directory.

> **Status of this guide.** Every command here was written against the files in this repository. The Docker images and `docker-compose.yml` have **not been built or run** (the build environment had no Docker daemon); `docker compose config` validated the compose file's syntax only. The application itself was run and tested directly (uvicorn + PostgreSQL 16 + the built frontend). Do a staging deploy and run the smoke checklist at the end before pointing students at it.

## 1. Prerequisites

* A Linux host (or container platform) with Docker 24+ and the Compose plugin.
* A domain and a TLS terminator in front of the `web` service (Caddy, Traefik, a cloud load balancer or host nginx). **HTTPS is mandatory**: the refresh cookie is `Secure` in production, service workers and Paystack require it.
* An SMTP account (verification and password-reset e-mails are sent through it; without SMTP in production **no mail is sent**).
* A Paystack account (see §5).

## 2. Configure

```bash
cp .env.example .env
# edit .env: at minimum POSTGRES_PASSWORD, JWT_SECRET, FRONTEND_URL, API_PUBLIC_URL, SMTP_*, SETUP_TOKEN
openssl rand -hex 48        # use for JWT_SECRET
```

The API refuses to start with a missing/short `JWT_SECRET`, and logs a warning if production runs with `PAYSTACK_MODE=test`.

## 3. Start

```bash
docker compose up -d --build
docker compose ps                       # db, backend, web, backup should be healthy/running
docker compose logs -f backend
```

The backend container runs `alembic upgrade head` on every start, so migrations are applied automatically. To run them by hand:

```bash
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic current
```

### Load the catalogue (once)

```bash
docker compose exec backend python -m app.cli seed          # idempotent: rotations, 272 topics, drugs, interactions, questions, guidelines, feeds
docker compose exec backend python -m app.cli generate-pdfs # builds PDF notes for every topic that has content
```

### Create the first administrator (no default admin exists)

Option A, one-time token (set `SETUP_TOKEN` to 24+ random characters in `.env` and restart the backend):

```bash
curl -X POST https://app.example.com/api/auth/setup-first-admin \
  -H 'content-type: application/json' -H "X-Setup-Token: <SETUP_TOKEN>" \
  -d '{"email":"you@yourdomain.com","full_name":"Your Name","password":"<strong password>"}'
```

This only works while **no** admin exists. Afterwards remove `SETUP_TOKEN` from `.env` and restart.

Option B, interactive: `docker compose exec backend python -m app.cli create-admin you@yourdomain "Your Name"` (prompts for a password).

Further admins are created by **invitation** (Admin → Overview → Invite an administrator). Roles cannot be changed through the API.

## 4. TLS / reverse proxy

`web` listens on `WEB_PORT` (default 8080) over plain HTTP. Put your TLS terminator in front, forwarding `X-Forwarded-For` and `X-Forwarded-Proto`. Example Caddyfile:

```
app.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Keep `TRUST_PROXY=true` only when such a proxy is the sole path to the container (otherwise clients can spoof their IP and weaken the per-IP trial limit and rate limits).

## 5. Paystack

Configuration is split so test and live never mix:

| Variable | Notes |
|---|---|
| `PAYSTACK_MODE` | `test` or `live`. The secret key prefix must match (`sk_test_` / `sk_live_`); a mismatch is reported in Admin → Payments → "Paystack configuration" and by the config validator. |
| `PAYSTACK_SECRET_KEY` | Server-side only. Never sent to the browser, never logged. |
| `PAYSTACK_PUBLIC_KEY` | Informational (checkout is a server-initialised redirect). |
| `PAYSTACK_WEBHOOK_SECRET` | Optional. Paystack signs webhooks (HMAC-SHA512) with the secret key; leave empty unless you know otherwise. |

In the Paystack dashboard set:

* **Webhook URL:** `https://<API_PUBLIC_URL host>/api/paystack/webhook`
* **Callback URL:** `https://<API_PUBLIC_URL host>/api/payments/callback` (the API also sends it per transaction).

How a payment is trusted: the server initialises the transaction (unique reference, `7990` pesewas, `GHS`); on the callback **and** on the webhook it re-verifies with Paystack (`/transaction/verify`) and checks reference, amount, currency, status, customer e-mail and user id before granting 30 days, exactly once. A webhook body alone is never trusted. A background job (and Admin → Payments → *Re-verify pending*) reconciles payments whose callback/webhook never arrived.

### Go-live procedure (do **not** skip)

1. Complete Paystack business verification and obtain live keys.
2. Staging first: `PAYSTACK_MODE=test` with test keys. Pay with a Paystack test card, confirm: success page, receipt PDF, access unlocked, the webhook arrives (Admin → Payments shows `success`), a replayed webhook does nothing.
3. Switch production: `PAYSTACK_MODE=live`, `PAYSTACK_SECRET_KEY=sk_live_…`, restart the backend. Admin → Payments shows "Live payments verified: false" until you have personally completed and checked one real GH₵79.90 transaction end to end. **Treat live payments as unproven until then.**
4. Never put test keys in a production `.env`, and never put live keys in any shared/dev environment.

## 6. Backups and restore

The `backup` service writes to the `backups` volume every `BACKUP_INTERVAL_HOURS` (default 24): `db-<timestamp>.dump` (`pg_dump -Fc`) and `files-<timestamp>.tar.gz` (uploaded/generated files); copies older than `BACKUP_KEEP_DAYS` are pruned. **Copy this volume off the host** (object storage, another server): a backup on the same disk is not a backup.

```bash
docker compose exec backup ls -l /backups
docker run --rm -v <project>_backups:/b -v "$PWD":/out alpine cp /b/db-<ts>.dump /b/files-<ts>.tar.gz /out/
./scripts/restore.sh db-<ts>.dump files-<ts>.tar.gz    # stop backend/web first; asks you to type RESTORE
```

Test a restore on a scratch host before you need it.

## 7. Health, logs, monitoring

* `GET /api/health` → `{"status":"ok","database":"ok","paystack_mode":"test|live"}` (used by the container healthchecks). Wire it to your uptime monitor.
* Logs: `docker compose logs backend` (structured to stdout). Payment events, admin actions and security events are also in the database audit log (Admin → Audit log).
* Error monitoring: set `SENTRY_DSN` (optional; `send_default_pii=false`). Not exercised in testing against a real Sentry project.

## 8. Scaling and known limits

* **Run one backend replica.** The rate limiter is in-memory and the news/payment-reconcile background thread runs in-process. Several replicas would each keep their own counters (weaker limits) and duplicate background work. Moving the limiter to Redis and the jobs to a worker is the path to horizontal scaling; it has not been done.
* Uploaded files are stored on a local volume; use a single host or a shared volume.
* Offline "licensing" (7 days / access end) is enforced in the client. It deters casual sharing but cannot stop a determined device owner.

## 9. Upgrading

```bash
git pull
docker compose up -d --build        # runs migrations on start
```

Take a backup first: confirm a recent `db-*.dump` exists (`docker compose exec backup ls -l /backups`) and has been copied off the host.

## 10. Smoke checklist after every deploy

1. `curl https://app.example.com/api/health` is ok.
2. Register a new account with a real mailbox → verification mail arrives → link works → "5-day free trial has started".
3. Open a rotation → a complete topic (e.g. Hypertension) → download the PDF → open it.
4. Subscription page → Pay (test mode on staging) → confirmation page shows **Payment confirmed** only after the server verified it → receipt downloads.
5. Admin login → Overview, Payments (Paystack configuration has no problems), Topics.
6. Turn the phone/laptop offline after "Save for offline": the saved topic still opens; unsaved ones do not.
7. Confirm `/api/docs` and `/api/openapi.json` return 404 in production.
