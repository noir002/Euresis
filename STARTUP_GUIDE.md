# Euresis — Startup Guide

Follow these steps in order to get Euresis running on your own machine. Each step assumes the
previous one finished without errors.

## 0. Prerequisites

- Python 3.11 or newer installed (`python3 --version` to check).
- Git (only needed if you don't already have this folder).

## 1. Get the code

If you already have this project folder, skip to step 2.

```bash
git clone https://github.com/noir002/Euresis.git
cd Euresis
```

## 2. Create and activate a virtual environment

```bash
python -m venv venv
```

Activate it:

- **macOS / Linux**
  ```bash
  source venv/bin/activate
  ```
- **Windows (cmd/PowerShell)**
  ```bash
  venv\Scripts\activate
  ```

Your terminal prompt should now show `(venv)` at the start of the line. Keep this environment
active for every command in the steps below.

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

## 4. Create your `.env` file

```bash
cp .env.example .env
```

(On Windows: `copy .env.example .env`)

This file holds your local configuration. You don't need to edit most of it — the defaults
already work for local development. Two values need filling in, done in the next two steps.

## 5. Generate a `SECRET_KEY`

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Copy the output and paste it as the value of `SECRET_KEY=` in `.env`, replacing
`change-me-to-a-random-secret`.

## 6. Generate a `FERNET_KEY`

This key encrypts the hidden verification answers on found-item reports — the app won't start
without it.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the output and paste it as the value of `FERNET_KEY=` in `.env` (it starts out empty).

## 7. Choose a database (optional)

By default, `DATABASE_URL` is left empty in `.env`, which makes the app use SQLite automatically —
no setup needed, and this is the easiest way to run it locally. **Skip this step unless you
specifically want PostgreSQL.**

To use PostgreSQL instead, set in `.env`:

```
DATABASE_URL=postgres://user:password@localhost:5432/euresis
```

## 8. Run database migrations

```bash
python manage.py migrate
```

This creates all the database tables.

## 9. Load demo data

```bash
python manage.py seed_demo
```

This creates demo categories, locations, and five demo accounts (all pre-built scenarios: matched
lost/found pairs, claims awaiting review, a completed handover, and an item nearing disposal). See
`docs/DEMO_SCRIPT.md` for a guided walkthrough once the app is running.

## 10. Start the development server

```bash
python manage.py runserver
```

## 11. Open the app

Visit **http://127.0.0.1:8000/** in your browser.

## 12. Log in with a demo account

All demo accounts use the password `Demo@1234`:

| Email               | Role                      |
|---------------------|---------------------------|
| student1@lpu.in     | Student/Staff             |
| student2@lpu.in     | Student/Staff             |
| staff1@lpu.in       | Student/Staff             |
| security@lpu.in     | Security                  |
| admin@lpu.in        | Administrator (superuser) |

---

## Optional: run the test suite

```bash
python manage.py test
```

## Optional: reset the demo data

If you've been clicking around and want a clean slate again:

```bash
python manage.py seed_demo --reset
```

## Troubleshooting

- **`ModuleNotFoundError` on startup** — your virtual environment isn't activated, or step 3 didn't
  finish. Re-run step 2's activation command, then step 3.
- **A page about `FERNET_KEY` or a decryption error** — step 6 wasn't done, or the key was pasted
  somewhere other than `FERNET_KEY=` in `.env`.
- **Emails (OTP codes, notifications) don't seem to arrive** — that's expected locally. They print
  to the terminal running `python manage.py runserver` instead of sending for real (the dev email
  backend). Look there for the OTP code during a handover.
- **Starting over from scratch** — delete `db.sqlite3` and the `media/` folder's contents, then
  repeat from step 8.

For deployment instead of local development, see the "Deployment" section in `README.md`.
