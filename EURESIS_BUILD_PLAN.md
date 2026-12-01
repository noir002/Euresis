EURESIS — Build Plan for Claude Code

How to use: Put this file in the repo root. In Claude Code, say: "Read EURESIS_BUILD_PLAN.md fully. Then do Phase 0 and stop for my review." After that: "Continue with Phase N."

0. Instructions to Claude Code (read first)

You are building Euresis, a campus Lost & Found Management System for Lovely Professional University (project P09). The SRS report is already written. This plan follows it. Do not add technology that is not listed here.

Rules:

Work one phase at a time. At the end of each phase: run migrations, run tests, fix errors, git commit with a clear message, then give me a short summary and stop.
The UI already exists in this folder (a landing page). Do not redesign it. Every new page must match its look exactly (see Phase 0).
Keep business logic in services.py per app. Views stay thin.
Every Security/Admin view checks the role on the server. Hiding a link is not enough.
Never put secrets in code. Use .env.
If something in this plan is unclear or seems wrong, ask me before changing the plan.
Write short, readable code with docstrings. A student team must be able to explain it in a viva.

Stack (fixed — from the report):

Python 3.12, Django 5.x, PostgreSQL (SQLite fallback only for local quick runs)
Django templates (server-rendered) + the CSS/JS approach the existing landing page uses
Pillow (photo resize + EXIF/GPS removal)
cryptography → Fernet (encrypt hidden answers)
Django send_mail over SMTP (console backend in dev)
Chart.js (reports page only)
python-dotenv / django-environ, dj-database-url, whitenoise, gunicorn, psycopg
Not allowed: React/Next frontend, Celery, Redis, Docker, DRF/REST API, SSO, SMS, S3, AI/vision models.

Phase 0 — Read the existing UI and set up the project

0.1 Inspect the landing page
Find the existing UI files (e.g. index.html, *.css, *.js, assets/, or a framework folder).
Write docs/UI_GUIDE.md that records:
Colours (primary, secondary, background, text, success/warn/danger), fonts, font sizes.
Spacing, border radius, shadows, button styles, card styles, form input styles.
Navbar and footer structure; logo; icons used.
Whether it uses Tailwind (CDN or build), plain CSS, Bootstrap, etc. Reuse the same approach.
If the landing page is built with React/Vite/Next, do not keep React. Port its markup and styles into Django templates and static files, keeping the look identical.

0.2 Django project
euresis/            # project (settings, urls, wsgi)
accounts/           # users, roles, auth
catalog/            # categories, locations
items/              # items, photos, private details, public board
matching/           # match engine + suggestions
claims/             # claims + verification
custody/            # custody records, handover, disposal
notifications/      # in-app + email
reports/            # dashboard, analytics, CSV
core/               # base views, activity log, mixins, utils
templates/          # base.html + per-app folders
static/             # landing page assets moved here
Split settings: euresis/settings.py reading env vars (SECRET_KEY, DEBUG, ALLOWED_HOSTS, DATABASE_URL, FERNET_KEY, EMAIL_*, CSRF_TRUSTED_ORIGINS, SITE_URL).
TIME_ZONE = "Asia/Kolkata", USE_TZ = True.
MEDIA_ROOT / MEDIA_URL for photos; whitenoise for static.
Files: requirements.txt (pinned), .env.example, .gitignore (venv, .env, media, pycache, db.sqlite3), README.md skeleton.

0.3 Base templates from the landing page
Convert the landing page into templates/base.html with blocks: title, content, extra_css, extra_js.
Navbar links change by role (Guest / Student-Staff / Security / Administrator).
Shared partials: _messages.html (Django messages as toasts/alerts), _pagination.html, _status_badge.html, _item_card.html, _form_field.html (label, input, error text).
The landing page becomes the home page (/), with a link/section to the public board.

Done when: python manage.py runserver shows the landing page from Django, identical to the original. docs/UI_GUIDE.md exists. Commit.

Phase 1 — Accounts, roles, categories, locations

1.1 User model (accounts)
Custom user (set before first migration): AbstractUser + email (unique, login field), full_name, reg_no (registration/employee no.), phone, privacy_accepted_at.
Login with email + password.
Groups: Student/Staff (default on register), Security, Administrator. Create them in a data migration.
Helpers: user.is_security, user.is_admin_role; mixins/decorators SecurityRequiredMixin, AdminRequiredMixin → 403 page.

1.2 Pages
Register (with privacy notice checkbox), Login, Logout, Profile (edit name/phone), Change password, Password reset by email (Django built-in views styled to the UI).
Delete account: anonymise name/email/phone, keep claims/handovers for records, log it.
Custom 403.html, 404.html, 500.html in the same style.

1.3 Catalog (catalog)
Category(name, parent FK null, retention_days default 30, is_active); unique (name, parent).
Location(name, kind: BLOCK/HOSTEL/AREA/ROOM, parent FK null, is_active); unique (name, parent).
Managed in Django admin (style admin lightly or leave default). Block deleting if in use → deactivate instead.

Tests: register/login works; role mixins return 403 for wrong roles; duplicate category rejected.
Done when: a user can register, log in, see the role-based navbar. Commit.

Phase 2 — Item reporting and the public board (core)

2.1 Models (items)
Item:
item_code (auto: EUR-0001), kind LOST/FOUND, title (80), description (1000), colour, brand,
category FK, location FK, event_time, reporter FK, status, created_at, updated_at.
Status choices:
FOUND: REPORTED → IN_CUSTODY → CLAIM_PENDING → HANDED_OVER or → DISPOSAL_LIST → DISPOSED
LOST: OPEN → MATCHED → RESOLVED or CLOSED
ItemPhoto(item, image, created_at) — max 3 per item.
PrivateDetail(item, question_label, answer_encrypted):
Custom manager; never imported by public views.
Fernet encrypt/decrypt helper in core/crypto.py using FERNET_KEY.

2.2 Photo processing (items/services.py)
Validate: image only (open with Pillow, check format JPEG/PNG/WEBP), max 5 MB.
ImageOps.exif_transpose → resize to max 1280 px → save as JPEG without EXIF → store.
Unit test: upload an image with GPS EXIF → saved file has no EXIF.

2.3 Forms & pages
Report Lost and Report Found — one mobile-friendly page each, completable in < 60 s.
Fields: category (grouped dropdown), title, colour, brand, description, location (grouped dropdown), date/time (default now), photos (accept="image/*" capture="environment", multiple).
Found form extra: "Where is the item now?" (with me / handed to security desk) and a Hidden details section: 2–5 rows of question label + answer, min 2. Provide example hints ("Phone wallpaper", "Sticker on back", "Contents of wallet").
Success page with item code.
Item detail page:
Public view: safe fields only.
Owner view: full details + edit/close (only if no active claim).
Security view: everything including decrypted hidden answers.
My Reports list.

2.4 Public board
URL /board/ (and preview section on landing page).
Only FOUND items not HANDED_OVER/DISPOSED (and handed-over ones disappear after 1 day).
Separate queryset + template (items/public.py → public_board_queryset()), returning only: item_code, title, category, colour, parent-level location, date only, status, first photo, first 140 chars of description.
Search (icontains on title/description), filters (category, location, date range), pagination 20.

Tests (critical):

For every item status, the board page and item public page never contain any hidden answer, question label, finder name, email or phone.
Upload validation; EXIF removal; min 2 hidden details on found form. Done when: users can report lost/found with photos; board works with filters. Commit.

Phase 3 — Matching engine

3.1 Model (matching)
MatchSuggestion(lost_item, found_item, score, breakdown JSON, dismissed bool, created_at), unique (lost_item, found_item).

3.2 Score (matching/services.py)
score = 0.40*category + 0.25*text + 0.20*location + 0.15*time
category: same = 1.0, same parent = 0.5, else 0  (+0.1 if colour or brand matches; cap 1.0)
text:     difflib.SequenceMatcher ratio on normalised "title + description"
          blended 50/50 with keyword overlap (Jaccard on words, stopwords removed)
location: same = 1.0, same parent = 0.5, else 0
time:     found before lost → 0; within 2 days after → 1.0; linear down to 0 at 30 days
Keep weights and threshold (0.5) as constants in settings.py (MATCH_WEIGHTS, MATCH_THRESHOLD).
run_matching_for(item): compare with open opposite-kind items; upsert suggestions ≥ threshold; set LOST item to MATCHED if any; notify the lost-report owner (Phase 6 hook — call a function that exists now and does nothing yet, or create the notification model early).
Called right after item save (inside the create view, after photos are stored).
Management command python manage.py rematch → recompute for all open items.

3.3 Pages
"Matches" page for a lost item: top 5 suggestions as cards with score % and "This could be mine → Claim" button; "Not mine" button (dismiss).
Security "Match review" list (all suggestions ≥ threshold).

3.4 Accuracy check
matching/fixtures/eval_pairs.json: 20 matching pairs + 20 noise items.
Test: suggestions exist for ≥ 70% of matching pairs. Done when: creating a found item that matches a lost item shows it on the owner's Matches page. Commit.

Phase 4 — Claims and verification

4.1 Models (claims)
Claim(found_item, claimant, lost_item null, note, status, attempts, score, decided_by null, decided_at null, reject_reason, created_at)
Status: SUBMITTED → PASSED / FAILED → APPROVED / REJECTED → COMPLETED, plus WITHDRAWN, LOCKED.
One active claim per (found_item, claimant).
VerificationAnswer(claim, private_detail, is_correct, answered_at) — do not store the raw answer text.

4.2 Rules (claims/services.py)
Can claim only if found item is REPORTED / IN_CUSTODY / CLAIM_PENDING; finder cannot claim own item.
On claim: item → CLAIM_PENDING; notify finder.
Verification page shows question labels only, random order.
Normalise answers (lowercase, strip, collapse spaces, remove punctuation) → difflib ratio ≥ 0.8 = correct.
Pass = at least 2 correct and ≥ 60% correct. Max 3 attempts → LOCKED, notify Security.
If the item has < 2 hidden details → claim marked "verify in person".
Claimant can withdraw before decision.

4.3 Security review
/security/claims/: claims grouped by item, ordered by score; shows which questions were correct.
Approve → transaction.atomic() + select_for_update() on the item; approve one, auto-reject the others with reason "Another claim was approved"; log; notify all.
Reject with reason.

Tests: finder can't claim; pass/fail rules; 3-attempt lock; approving one rejects others; non-Security gets 403; concurrent approval only succeeds once (TransactionTestCase).
Done when: a student can claim and answer questions; Security can approve. Commit.

Phase 5 — Custody, handover, disposal

5.1 Models (custody)
CustodyRecord(item, from_holder, to_holder, shelf_location, note, actor, created_at) — no edit/delete anywhere (admin read-only).
Handover(claim 1:1, officer, otp_hash, otp_expiry, otp_attempts, id_checked, proof_photo, completed_at).
DisposalRecord(item 1:1, method DONATE/DESTROY/TRANSFER, recorded_by, approved_by null, note, disposed_at).

5.2 Security desk (/security/)
Intake: log a handed-in found item (search by item code or create a found report on behalf of a finder), shelf location → CustodyRecord, item → IN_CUSTODY. Security can add/edit hidden details here.
Custody inventory: items in custody, filter by shelf/category, ageing badge (days left).
Item custody history timeline on the item's Security view.

5.3 Handover (only for APPROVED claims)
"Send OTP": 6-digit code (secrets), store hash (make_password), expiry 10 min, email it to the claimant; resend allowed after 60 s.
Complete form: OTP + "ID card checked" tick + proof photo (EXIF stripped). Max 3 wrong OTPs → must resend.
On success (one transaction): handover saved, claim COMPLETED, item HANDED_OVER, linked lost item RESOLVED, final CustodyRecord, activity log, notifications.
Printable receipt page (@media print styles): item code, title, claimant name + reg no, officer, time, proof photo.

5.4 Ageing & disposal
Management command python manage.py age_items (date-based, safe to run any time):
7 days before expiry (category retention_days from custody date) → warn finder + matched owners (once).
At expiry and no open claim → item DISPOSAL_LIST.
/security/disposal/: list; Security records method; Administrator approves → DISPOSED + DisposalRecord.
Document in README how to schedule it (cron on Linux / Task Scheduler on Windows / hosting cron job). Also add an Admin "Run ageing now" button.

Tests: handover blocked unless APPROVED; non-Security 403; wrong/expired OTP; proof photo required; ageing moves items correctly and skips items with open claims.
Done when: full flow works end to end: report → match → claim → verify → approve → OTP handover → receipt. Commit.

Phase 6 — Notifications and activity log

Notification(user, message, link, is_read, created_at); helper notify(user, message, link, email=True).
Email templates (plain text + simple HTML) for: possible match, new claim on your found item, claim approved/rejected, handover OTP, item returned, item will be disposed soon.
Never include hidden details or OTPs in in-app notifications (OTP only in email).
Navbar bell with unread count; notifications page; mark all read.
If email fails → log error, keep in-app notification, don't crash.
ActivityLog(actor, action, target_type, target_id, details, created_at); helper log_action(...). Log: claim decisions, handovers, custody changes, disposals, role changes, account deletion. Never log passwords, OTPs or answers. Admin read-only.

Done when: each workflow step creates the right notification + email (console in dev). Commit.

Phase 7 — Dashboards and reports

Student dashboard: my lost reports (with match count), my found reports, my claims with status, recent notifications, quick buttons "Report Lost" / "Report Found".
Security dashboard: items in custody, pending claims, locked claims, handovers today, items near disposal.
Reports (/reports/, Administrator; Security sees a reduced version):
Return rate = handed over ÷ found reported (date range).
Average and median days to return.
Items by category; loss hotspots by location; reports per day/week.
Verification failure rate.
Chart.js bar/line charts styled to match the UI; CSV export for each table.

Done when: numbers on the reports page match the seed data. Commit.

Phase 8 — Seed data, polish, security hardening

8.1 python manage.py seed_demo
LPU categories with retention days: Electronics (Phone 90, Laptop 90, Earbuds 60, Charger 30), Documents (ID Card 7, Wallet 30), Keys 30, Bags 30, Bottles 15, Books 30, Clothing 30, Others 30.
LPU locations: Block 32, 34, 36, 38 (with a few rooms), Library, Uni Mall, Boys Hostel 1–3, Girls Hostel 1–2, Sports Complex, Main Gate, Parking.
Users (password Demo@1234): student1@lpu.in, student2@lpu.in, staff1@lpu.in, security@lpu.in (Security), admin@lpu.in (Administrator + superuser).
10 lost + 10 found items with photos (generate simple placeholder images with Pillow), hidden details, 5 clear matching pairs, 2 claims in progress, 1 completed handover, 1 item near disposal.
Command is idempotent (--reset flag to wipe demo data).

8.2 UX polish
Every form: inline errors, preserved input, helpful placeholders.
Empty states on every list ("No items yet — report one").
Mobile check at 360 px for all pages; large tap targets; visible focus outline; labels on all inputs; alt text on images.
Confirm dialogs (simple HTML/JS) before reject, dispose, delete account.

8.3 Security hardening (production settings when DEBUG=False)
SECURE_SSL_REDIRECT, SESSION_COOKIE_SECURE, CSRF_COOKIE_SECURE, SECURE_HSTS_SECONDS, X_FRAME_OPTIONS='DENY', SECURE_CONTENT_TYPE_NOSNIFF.
Run python manage.py check --deploy and fix warnings.
Object-level checks: users only see/edit their own items and claims.
Media: serve photos through Django only for items the viewer may see (public variant for board); never list media directory.

Done when: check --deploy is clean and the full demo works on a fresh database with migrate && seed_demo. Commit.

Phase 9 — Tests, docs, deployment

9.1 Tests (Django TestCase / pytest-django — keep them readable)

Must exist and pass:

Public board/detail never leaks private data — every status.
EXIF/GPS removed from saved photos.
Matching formula unit tests + ≥ 70% recall on eval fixture.
Verification pass/fail, 3 attempts, lock.
Finder cannot claim own item.
Approving one claim rejects others; concurrent approval safe.
Handover requires APPROVED + Security role + valid OTP + proof photo.
Ageing/disposal transitions.
Role access: every /security/ and /reports/ URL → 403 for students, 302 to login for guests.

9.2 Docs
README.md: features, screenshots placeholder, tech stack, local setup (venv → install → .env → migrate → seed_demo → runserver), generating FERNET_KEY, running tests, scheduling age_items and rematch, deployment steps, demo accounts, live link.
docs/PUBLIC_PRIVATE_FIELDS.md (copy of report Appendix A.2).
docs/DEMO_SCRIPT.md: 8-step walkthrough using seed accounts.

9.3 Deployment (Render or Railway, free tier)
build.sh: pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate.
Start: gunicorn euresis.wsgi.
Managed PostgreSQL via DATABASE_URL; SMTP via env; DEBUG=False.
Media: persistent disk on the host (document the limitation on free tiers).
Add the live URL to the GitHub repo About section and README (the report says the deployed link is on the repo page).

Done when: all tests pass, app is live, README has the link. Final commit + tag v1.0.

Appendix — Quick reference

URL map

/	Landing page (existing UI) + board preview	Public
/board/, /items/<code>/	Public board, public item detail	Public
/accounts/register/ login/ logout/ profile/ password/…	Auth	Public / user
/dashboard/	Role-based dashboard	Logged in
/items/report/lost/, /items/report/found/	Report forms	Logged in
/items/mine/, /items/<code>/edit/, /items/<code>/close/	Own reports	Owner
/items/<code>/matches/	Match suggestions	Owner, Security
/items/<code>/claim/	Submit claim	Logged in (not finder)
/claims/mine/, /claims/<id>/verify/, /claims/<id>/withdraw/	Claim flow	Claimant
/notifications/	Notifications	Logged in
/security/	Security dashboard	Security
/security/intake/, /security/custody/	Intake, inventory	Security
/security/claims/, /security/claims/<id>/decide/	Claim review	Security
/security/handover/<claim_id>/, /security/handover/<id>/receipt/	Handover, receipt	Security
/security/matches/	Match review	Security
/security/disposal/	Disposal list	Security, Admin
/reports/, /reports/export/<name>.csv	Analytics	Administrator
/admin/	Django admin	Administrator

Role matrix

Action	Student/Staff	Security	Administrator
Report lost/found	✓	✓	—
Claim + answer questions	✓	—	—
Intake / custody	—	✓	—
Approve/reject claim	—	✓	—
Handover	—	✓	—
Record disposal	—	✓	—
Approve disposal	—	—	✓
Categories, locations, users, roles	—	—	✓
Reports	—	Reduced	✓

Acceptance criteria (from report)

Report submitted in < 60 s on mobile.
Match suggestions for ≥ 70% of test pairs.
Private details never on any public page (tested for every status).
Claim must pass verification before handover.
Handover recorded with custody history and proof photo.
Unclaimed items move to disposal after the configured days.
