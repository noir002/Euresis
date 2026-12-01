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

- `python manage.py seed_demo` — creates demo categories, locations, users, and 6 lost + 6 found
  items (4 of which are clear matches).
- `python manage.py rematch` — recomputes match suggestions between all open lost/found items.
- `python manage.py age_items` — closes stale lost reports (60+ days old) and reports found items
  now eligible for disposal review.

## Demo accounts (password: `demo1234`)

Login is by email, not username.

| Email               | Full name        | Role                     |
|---------------------|------------------|--------------------------|
| student1@lpu.in     | Student One      | Student/Staff            |
| student2@lpu.in     | Student Two      | Student/Staff            |
| security@lpu.in     | Security Officer | Security                 |
| admin@lpu.in        | Admin User       | Administrator (superuser)|

## Running tests

```bash
python manage.py test
```

## Notes

- OTP handover codes and other transactional email are printed to the console (dev email backend).
- Private verification Q&A answers are Fernet-encrypted at rest and never exposed on the public
  board, in dashboards, or to anyone other than security staff during the claim flow.
- Role checks (Security / Administrator) are enforced server-side on every protected view, not just
  hidden in the UI.
