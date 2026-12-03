# Euresis — Campus Lost & Found

A Django 5 + Tailwind (CDN) campus lost & found system: report a lost or found item, get matched
automatically, claim with hidden-detail verification, and hand over in person with an OTP and a
proof photo — all with a Security desk, an audit trail, and an admin reports dashboard.

**Live demo:** _add your deployed URL here after Phase 9.3 (see "Deployment" below)._

## Features

- **Email-based accounts** with three roles — Student/Staff, Security, Administrator — enforced
  server-side on every protected view, not just hidden in the nav.
- **Report lost or found items** with photos (EXIF/GPS automatically stripped), a category and
  location picker, and — for a found item — hidden verification questions only the real owner could
  answer.
- **Automatic matching**: a weighted scoring engine (category, text similarity, location, recency)
  suggests likely lost/found pairs and notifies the lost report's owner.
- **Claim verification**: a claimant answers the hidden questions (3 attempts before the claim
  locks and Security is alerted), or — if there aren't enough questions to verify automatically —
  the claim goes straight to an in-person Security check.
- **Security desk**: an intake queue, a custody inventory with retention-deadline badges, claim
  review (approve/reject, with one claim's approval automatically rejecting the others on that
  item), OTP-verified handover with a required proof photo, and a two-step disposal process
  (Security records a method, an Administrator approves it).
- **Notifications & activity log**: every workflow event sends an in-app notification plus a
  matching email (console-only in dev); every claim decision, handover, custody change, and
  disposal is recorded in a read-only audit trail.
- **Dashboards & reports**: a student dashboard (reports, live match counts, claims, recent
  notifications), a Security dashboard (at-a-glance operational counts), and an Administrator
  reports page (return rate, days-to-return, verification failure rate, category/location charts,
  CSV export) with a reduced view for Security.
- **Automated ageing**: a daily job closes stale lost reports, warns owners as a found item nears
  its retention deadline, and moves unclaimed items to a disposal list — all idempotent and safe to
  run on a schedule or trigger on demand.

## Screenshots

_Add screenshots of the public board, the report form, Security's claims review, and the admin
reports page here before sharing this README externally._

## Tech stack

- Python 3.12 (tested on 3.11+), Django 5
- PostgreSQL via `DATABASE_URL`, falling back to SQLite instantly if unset
- Django templates + Tailwind CSS (CDN) — no React, no REST API, no Docker
- Pillow for photo processing (EXIF/GPS stripping, resizing)
- `cryptography` (Fernet) for encrypting private verification answers
- Chart.js (CDN) for the reports page
- Gunicorn + WhiteNoise for production serving

## Landing page

`/` serves the marketing landing page (`templates/home.html`), built from a Stitch design export and
wired to the real backend: the "Recently Recovered Belongings" mosaic and campus hub chip counts are
live queries against the `Item`/`Location` models, and every CTA (Report, Browse Found, Claim, profile
icon) points at the real Django views (login-gated where appropriate). The actual app pages live at
`/board/` (public found-items board), `/report/lost/`, `/report/found/`, `/dashboard/`, `/security/...`,
and `/reports/`. The landing page's own images live in `static/images/` (downloaded from the design
export) and its design system (Tailwind config, fonts) is self-contained in that one template — it does
not share `templates/base.html` with the rest of the app, by design, since it's a distinct marketing
shell. Note: the landing export spells the brand "Eurasis"; the Django project/app names and the rest
of the UI still say "Euresis" — reconcile this if you want one consistent spelling everywhere.

## Local setup

```bash
python -m venv venv
source venv/bin/activate   # venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env
```

Generate a Fernet key and put it in `.env` as `FERNET_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Leave `DATABASE_URL` empty in `.env` to use SQLite instantly, or set it to a Postgres URL, e.g.
`postgres://user:password@localhost:5432/euresis`.

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Visit http://127.0.0.1:8000/. See `docs/DEMO_SCRIPT.md` for a guided 8-step walkthrough of the full
report → match → claim → verify → approve → handover → receipt flow using the seed accounts below.

## Demo accounts (password: `Demo@1234`)

Login is by email, not username.

| Email               | Full name        | Role                     |
|---------------------|------------------|--------------------------|
| student1@lpu.in     | Student One      | Student/Staff            |
| student2@lpu.in     | Student Two      | Student/Staff            |
| staff1@lpu.in       | Staff One        | Student/Staff            |
| security@lpu.in     | Security Officer | Security                 |
| admin@lpu.in        | Admin User       | Administrator (superuser)|

## Management commands

- `python manage.py seed_demo` — creates demo categories, locations, users, and 10 lost + 10 found
  items (5 of which are clear matches, with generated placeholder photos, 2 claims mid-review,
  1 completed handover, and 1 item nearing its retention deadline). Idempotent — pass `--reset` to
  wipe the demo data (the five demo users, and the categories/locations they created) and reseed
  from scratch.
- `python manage.py rematch` — recomputes match suggestions between all open lost/found items.
- `python manage.py age_items` — date-based maintenance, safe to run any time:
  - closes LOST reports that have sat OPEN/MATCHED for 60+ days;
  - warns a found item's reporter (and any matched lost-report owners) once, 7 days before its
    category's retention period runs out;
  - moves a found item to the disposal list once its retention period has expired **and it has no
    open claim** (an active claim always takes priority over disposal).

  An Administrator can also trigger it on demand from the "Run ageing now" button on `/reports/`.

### Scheduling `age_items` and `rematch`

Both commands are idempotent and safe to run repeatedly, so a simple periodic schedule is enough —
no task queue needed.

**Linux/macOS (cron)** — edit the crontab for the user that owns the venv (`crontab -e`) and run
`age_items` daily and `rematch` every 15 minutes:

```cron
0 2 * * * cd /path/to/euresis && venv/bin/python manage.py age_items >> /path/to/euresis/logs/age_items.log 2>&1
*/15 * * * * cd /path/to/euresis && venv/bin/python manage.py rematch >> /path/to/euresis/logs/rematch.log 2>&1
```

**Windows (Task Scheduler)** — create a Basic Task for each command: Action = "Start a program",
Program = `C:\path\to\euresis\venv\Scripts\python.exe`, Arguments = `manage.py age_items`,
Start in = `C:\path\to\euresis`. Set the trigger to Daily (age_items) or Daily repeating every 15
minutes (rematch).

**On a hosting platform** (Render, Railway, etc.) — use that platform's own cron/scheduled-job
feature to run `python manage.py age_items` and `python manage.py rematch` on the same schedule
against the deployed app's environment.

## Running tests

```bash
python manage.py test
```

76 tests cover: public board/detail privacy for every item status, EXIF/GPS stripping, the matching
formula plus a ≥70% recall check against `matching/fixtures/eval_pairs.json`, claim verification
(pass/fail/lock), a finder being blocked from claiming their own item, concurrent claim approval
safety, the full OTP handover flow, ageing/disposal transitions, and role access on every
`/security/` and `/reports/` URL (302 for a guest, 403 for a logged-in student).

## Deployment (Render or Railway, free tier)

1. Push this repo to GitHub.
2. Create a new Web Service from the repo. Build command: `./build.sh` (runs
   `pip install -r requirements.txt`, `collectstatic`, and `migrate` — see `build.sh`). Start
   command: `gunicorn euresis.wsgi`.
3. Add a managed PostgreSQL database and set its connection string as the `DATABASE_URL` env var.
4. Set the rest of the environment variables from `.env.example`: a long random `SECRET_KEY`
   (`python -c "import secrets; print(secrets.token_urlsafe(50))"`), `DEBUG=False`,
   `ALLOWED_HOSTS` (your service's domain — required once `DEBUG=False`), `SITE_URL` (used in
   absolute links inside emails), `FERNET_KEY`, and real SMTP credentials
   (`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` plus `EMAIL_HOST`/`EMAIL_PORT`/
   `EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD`/`EMAIL_USE_TLS`) so handover OTPs actually get delivered.
5. **Media storage**: uploaded photos are written to local disk (`MEDIA_ROOT`), which most free
   tiers wipe on every redeploy. Attach a persistent disk to the service and point `MEDIA_ROOT` at
   it, or swap in an object-storage backend (S3-compatible) for production use — either way, don't
   rely on the filesystem surviving a redeploy on a free plan.
6. Run `python manage.py check --deploy` against the production settings before going live, and
   create an admin account with `python manage.py createsuperuser` (or run `seed_demo` for a demo
   deployment).
7. Add the live URL to this README (top of file) and to the GitHub repo's "About" section.

## Notifications and activity log

Every notable event (a possible match, a claim update, a handover OTP, an item returned, a
retention warning) goes through `notifications.services.notify()`, which both creates an in-app
`Notification` and emails a matching plain-text + HTML message (`notifications/templates/
notifications/email/`). A failed email is logged and swallowed — it never crashes the request
that triggered it, and the in-app notification is kept either way. The navbar bell shows the
current user's unread count (`notifications.context_processors.unread_count`); `/notifications/`
lists the full history with a "mark all read" action. OTP codes are **never** put in an in-app
notification — `send_otp_email()` sends them by email only, bypassing `notify()` entirely.

Every claim decision, handover, custody change, disposal, and account deletion is also recorded
in the read-only `ActivityLog` (`core.services.log_action()`), visible to Administrators in
`/admin/`. Passwords, OTPs, and verification answers are never written to either log.

## Security & privacy notes

- OTP handover codes and other transactional email are printed to the console (dev email backend).
- Private verification Q&A answers are Fernet-encrypted at rest and never exposed on the public
  board, in dashboards, or to anyone other than security staff during the claim flow — see
  `docs/PUBLIC_PRIVATE_FIELDS.md` for the full public/private field breakdown.
- Role checks (Security / Administrator) are enforced server-side on every protected view, not just
  hidden in the UI — including redirecting an anonymous guest to login (302) rather than a bare 403,
  on every `/security/` and `/reports/` URL.
- Item and handover photos are never linked by their raw `/media/...` path — every template goes
  through `items.views.serve_photo` / `custody.views.serve_handover_photo`, which re-checks the
  viewer's permission on every request. A photo stops being servable the moment its item is handed
  over or disposed, instead of staying reachable forever at whatever URL a page once rendered.
- In production (`DEBUG=False`), run `python manage.py check --deploy` before going live, and set a
  long random `SECRET_KEY` (see `.env.example`) — the production hardening settings (HSTS, secure
  cookies, SSL redirect, etc.) are already wired up in `euresis/settings.py` and only activate when
  `DEBUG=False`.
