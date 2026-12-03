# Euresis — Campus Lost & Found

A Django 5 + Tailwind (CDN) demo app for reporting, matching, claiming, and handing over lost/found
items on campus, with security custody tracking, OTP-verified handovers, and an admin reports page.

## Stack

- Python 3.12 (tested on 3.11+), Django 5
- PostgreSQL via `DATABASE_URL`, falling back to SQLite instantly if unset
- Django templates + Tailwind CSS (CDN) — no React, no REST API, no Docker
- Pillow for photo processing (EXIF/GPS stripping, resizing)
- `cryptography` (Fernet) for encrypting private verification answers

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

## Setup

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

Visit http://127.0.0.1:8000/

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

## Demo accounts (password: `Demo@1234`)

Login is by email, not username.

| Email               | Full name        | Role                     |
|---------------------|------------------|--------------------------|
| student1@lpu.in     | Student One      | Student/Staff            |
| student2@lpu.in     | Student Two      | Student/Staff            |
| staff1@lpu.in       | Staff One        | Student/Staff            |
| security@lpu.in     | Security Officer | Security                 |
| admin@lpu.in        | Admin User       | Administrator (superuser)|

## Running tests

```bash
python manage.py test
```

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

## Notes

- OTP handover codes and other transactional email are printed to the console (dev email backend).
- Private verification Q&A answers are Fernet-encrypted at rest and never exposed on the public
  board, in dashboards, or to anyone other than security staff during the claim flow.
- Role checks (Security / Administrator) are enforced server-side on every protected view, not just
  hidden in the UI.
- Item and handover photos are never linked by their raw `/media/...` path — every template goes
  through `items.views.serve_photo` / `custody.views.serve_handover_photo`, which re-checks the
  viewer's permission on every request. A photo stops being servable the moment its item is handed
  over or disposed, instead of staying reachable forever at whatever URL a page once rendered.
- In production (`DEBUG=False`), run `python manage.py check --deploy` before going live, and set a
  long random `SECRET_KEY` (see `.env.example`) — the production hardening settings (HSTS, secure
  cookies, SSL redirect, etc.) are already wired up in `euresis/settings.py` and only activate when
  `DEBUG=False`.
