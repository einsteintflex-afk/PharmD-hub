# PharmD Clinical Hub

Subscription-based clinical pharmacy education and exam platform for PharmD students and graduates (Ghana first).

* **Access model:** 5-day full-access free trial (once per person, starts at e-mail verification) → GH₵79.90 for 30 days via Paystack, student-initiated renewal. Seven access states, enforced by the backend on every premium endpoint.
* **Content:** 7 rotations / 272 catalogued topics in a 28-section format with tables, algorithms, pearls, practice questions and generated PDF notes; PASCO and GPPQE exam centres; 18 clinical calculators; drug library and interaction checker; guideline library (links); news from real RSS/Atom feeds; global search; admin CMS with versioning and audit log.
* **Platform:** React + TypeScript + Vite + Tailwind PWA (installable, offline reading of downloaded notes), FastAPI, PostgreSQL, SQLAlchemy, Alembic, ReportLab, Docker.

## Honest status

Read [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) before relying on this. In short: backend, frontend and browser end-to-end tests pass (195 / 92 / 28), but **Paystack, SMTP and the news feeds have not been exercised against the real services, the Docker images have not been built, and only 9 of the 272 topics have authored content** (the rest say "in preparation"; nothing is fabricated). Seeded drug interactions are flagged "pending pharmacist review". Live payments must be treated as unproven until you complete and verify a real transaction.

## Repository layout

```
backend/    FastAPI app (app/), Alembic migrations, pytest suite (tests/)
frontend/   React PWA (src/), vitest tests, Playwright e2e script (e2e/run.cjs)
shared/     calculator_vectors.json: hand-computed cases used by BOTH the Python and TypeScript test suites
docs/       DEPLOYMENT.md, TEST_REPORT.md
scripts/    backup loop and restore script used by docker-compose
docker-compose.yml, .env.example
```

## Local development

```bash
# 1. PostgreSQL (example)
createuser pharmd -P && createdb -O pharmd pharmd_dev        # password "pharmd" matches the default DATABASE_URL

# 2. Backend
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export APP_ENV=development JWT_SECRET=$(openssl rand -hex 32)
alembic upgrade head && python -m app.cli seed
uvicorn app.main:app --reload --port 8000        # API docs at /api/docs (development only)
# development mail is written to the `outbox` table: GET /api/admin/outbox (admin) shows verification links

# 3. Frontend
cd frontend && npm ci && npm run dev              # http://localhost:5173, proxies /api to :8000
```

Create a development admin: `python -m app.cli create-admin you@example.com "Your Name"`.

## Tests

```bash
cd backend  && APP_ENV=test python -m pytest --cov=app        # needs PostgreSQL; TEST_DATABASE_URL overrides the default
cd frontend && npx vitest run && npx tsc --noEmit && npm run build
# end-to-end: start uvicorn (rate limit off, high trial cap) and `npx vite preview`, then:
BASE=http://127.0.0.1:4173 node e2e/run.cjs
```

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) (compose stack, migrations, first admin, TLS, Paystack go-live procedure, backups/restore, monitoring, limits).

## Environment variables

All variables, with defaults and comments, are in [`.env.example`](.env.example): `POSTGRES_*`, `APP_ENV`, `JWT_SECRET`, `FRONTEND_URL`, `API_PUBLIC_URL`, `CORS_ORIGINS`, `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS`, `REFRESH_REUSE_GRACE_SECONDS`, `MAX_UPLOAD_MB`, `TRIAL_MAX_PER_IP_PER_DAY`, `RATE_LIMIT_ENABLED`, `TRUST_PROXY`, `SETUP_TOKEN`, `NEWS_REFRESH_MINUTES`, `SENTRY_DSN`, `PAYSTACK_MODE`, `PAYSTACK_SECRET_KEY`, `PAYSTACK_PUBLIC_KEY`, `PAYSTACK_BASE_URL`, `PAYSTACK_WEBHOOK_SECRET`, `SMTP_HOST/PORT/USER/PASSWORD/FROM`, `WEB_PORT`, `BACKUP_KEEP_DAYS`, `BACKUP_INTERVAL_HOURS`.

## Content policy

* Notes and questions are original. Past PASCO/GPPQE papers must be imported by an administrator who holds the right to distribute them (Admin → Questions: tick "past paper", give year and source).
* Guidelines are link-only by default; hosting a PDF requires the admin to confirm they hold the licence.
* News is shown only if it came from a configured feed (or was entered with its real source and date). Nothing is generated.
* All patient cases are fictional. The platform is educational and not a substitute for clinical judgement or current national guidelines.
