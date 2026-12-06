# Test report

Environment: Linux container, Python 3.13, Node 22, PostgreSQL 16 (real database, not SQLite), Chromium via Playwright. Network access to Paystack and the news feeds was **not** available, so those integrations were exercised against mocks (see "Not tested").

## Summary

| Suite | Command | Result |
|---|---|---|
| Backend (pytest, real PostgreSQL, schema built by Alembic) | `cd backend && APP_ENV=test python -m pytest --cov=app` | **195 passed**, 91 % line coverage |
| Frontend unit/component (vitest + Testing Library, jsdom) | `cd frontend && npx vitest run` | **92 passed** (5 files) |
| End-to-end (Playwright/Chromium against uvicorn + PostgreSQL + the built frontend served by `vite preview`) | `BASE=http://127.0.0.1:4173 node e2e/run.cjs` | **28 / 28 steps passed**, 0 uncaught JS errors |
| Type check / production build | `npx tsc --noEmit && npm run build` | clean; PWA precache generated (29 entries) |
| Python dependency audit | `pip-audit -r requirements.txt` | no known vulnerabilities |
| Python static security scan | `bandit -r app -ll` | no medium/high findings |
| npm audit, production dependencies | `npm audit --omit=dev` | 0 vulnerabilities (after upgrading `react-router-dom` to 7.18.x) |
| npm audit, dev toolchain | `npm audit` | 10 advisories remain in **dev-only** packages (vite 5 dev server, vitest, esbuild, glob/minimatch via workbox-build). They affect the local dev server/test runner and the build toolchain, not the shipped bundle. Upgrading needs a major bump (vite 8 + plugin-react 6 + vitest 5) which failed to resolve peer dependencies here; not done. |

## What the backend tests cover

Auth (registration, enumeration-safe responses, verification, login, refresh rotation, refresh-reuse detection and the 10 s benign-race grace, logout, password reset, change password, admin bootstrap/invitation, bcrypt storage); subscription state machine for all 7 states including boundaries and renewal stacking; trial rules (once per account, normalised e-mail aliases, device and per-IP limits, exact timestamps); Paystack (HMAC-SHA512 signature accept/reject, server-side re-verification, wrong amount/currency/user/status, duplicate webhooks and callbacks, late success after abandonment, reconciliation, ledger, receipts); access enforcement (402 on every premium endpoint, support/billing/history still open); content, PDF generation (valid PDF, sections, tables, algorithms), file access control and magic-byte upload validation, path-traversal guard; exams (server timer and grace, shuffling, hidden answers, grading, analytics); the 18 calculators against hand-computed vectors; reference data; admin RBAC, audit logging, versioning, JSON import validation; security headers, rate limits, sanitisation.

## What the end-to-end run covers (real browser, real backend)

Unauthenticated redirect; wrong-password error; weak-password validation; enumeration-safe registration; unverified account gets no access; e-mail verification link starts the 5-day trial; dashboard trial banner and countdown; 7 rotations; complete topic renders its sections, an SVG algorithm and tables; PDF download is a real `%PDF-` file; bookmark/complete persist across reload; outline-only topics say they are in preparation; CrCl calculator matches the hand value (53.7 mL/min) and rejects implausible input; interaction checker returns *major* for warfarin + ibuprofen with the disclaimer; timed exam start → answer → submit → scored review; checkout with Paystack unconfigured shows an error (never a success); `/payment/confirm?status=success` with a fake reference does **not** show success; saving a topic for offline use and reading it with the network switched off (app shell served by the service worker, session restored from the identity snapshot); a not-downloaded premium page is not served offline; trial expiry set in the database → paywall, while subscription, support and news stay open; expired user is refused the PDF by the API (402); sign-out; mobile (iPhone 13 emulation) has no horizontal overflow on 13 key pages and shows the bottom nav; admin overview and payments pages; a student gets 403 from the admin API. Screenshots are in `frontend/e2e/shots/`.

The e2e run uses `RATE_LIMIT_ENABLED=false` and `TRIAL_MAX_PER_IP_PER_DAY=1000` so that repeated runs from one machine are not throttled (the limits themselves are covered by backend tests; the per-IP trial limit did correctly block a fourth registration during development).

## Defects found by testing and fixed

* Refresh-token rotation signed users out when two requests presented the same cookie within moments (two tabs, or a reload during an in-flight refresh): reuse detection revoked the whole session family. Added a configurable grace window (`REFRESH_REUSE_GRACE_SECONDS`, default 10 s); replays after it still revoke the family. Tests added both ways.
* A user who started the app while offline was bounced to the login page, so downloaded notes were unreachable. The app now keeps a minimal identity snapshot (no tokens) and enters offline mode when the network, not the session, is the reason refresh failed.
* Queued offline changes survived sign-out and could have synced into the next account on a shared device. Sign-out now clears the queue as well as downloaded material.
* Earlier backend fixes: severity column too narrow; abandoned-payment handling; PDF filename sanitising; sync insert race; calculator argument handling; several wrong expected values in my own tests.

## Not tested / limits (read before launch)

* **Paystack was never contacted.** All Paystack behaviour is tested against an injected fake client that mimics the documented responses. Real sandbox and live transactions, the real webhook signature header from Paystack and mobile-money flows are unverified. The admin page deliberately reports "Live payments verified: false".
* **News feeds were never fetched** (no outbound access). Parsing is tested with sample RSS/Atom documents (including an XXE attempt); the three configured feeds (WHO, FDA ×2) are unconfirmed. The news list is empty until feeds are fetched. Guideline source URLs were entered from knowledge and not fetched.
* **E-mail**: SMTP delivery was not tested. In dev/test mail goes to an outbox table; in production without SMTP configured no mail is sent.
* **Docker**: images were not built or run (no daemon). Only `docker compose config` (syntax) was validated. nginx configuration was not run through `nginx -t`.
* **Browsers/devices**: Chromium only (desktop and iPhone-13 emulation). No real iOS Safari, Android, Firefox or Edge run; PWA install prompts, add-to-home-screen and iOS storage eviction were not verified on devices.
* **Accessibility** was designed for (labels, roles, focus targets ≥ 44 px, `aria-*`) but not audited with a screen reader or axe.
* **Load/performance** and multi-replica behaviour untested (single replica only; see DEPLOYMENT.md).
* **Content**: only 9 of 272 catalogued topics have authored bodies; the rest display "in preparation" rather than invented text. The 34 seeded drug–drug interactions are `verified=false` pending pharmacist review. The 72 seeded exam questions are original practice items, not past papers. No clinical content has had independent clinical review.
* **Offline licensing** is client-side and bypassable by the device owner.
