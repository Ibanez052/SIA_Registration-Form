# NINE Tech Group Seminar – Registration & QR Check-In

Flask + SQLite web app for seminar registration, QR passes, and on-site check-in.

## Run

```bash
python -m venv venv
# Windows: venv\Scripts\activate    macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. The terminal prints the staff PIN (default `admin123`).

## Pages

| Page | Who | What it does |
|---|---|---|
| `/` | Everyone | Welcome page: Sign in as Attendee, Sign in as Staff (PIN prompt), Register here |
| `/register` | Everyone | Registration form; generates the Pass ID (`NTG-2026-001`, `-002`, …) and the QR code |
| `/pass/<id>` | That attendee | QR pass shown right after registering: Save Ticket (PNG), Resend to Email |
| `/attendee` | Attendees | Find My Pass: enter Pass ID + email to open your own pass |
| `/program` | Everyone | Program description, schedule, event details |
| `/support` | Everyone | Contact cards and searchable FAQs |
| `/staff` | Staff | Dashboard: registered / checked in / pending / duplicate scans, recent check-ins |
| `/scanner` | Staff | Webcam QR scanner + manual / USB-scanner box |
| `/directory` | Staff | Searchable list of all participants and their check-in status |

Attendees can only see their own pass. Staff pages need the PIN. QR images are generated
on request and only shown to the pass owner or staff, so nobody can open someone else's QR by guessing a URL.

## Editing content

Event details, the welcome-page roster, the program description, the schedule and the FAQ
answers all live in **`content.py`**, so you can change them without touching HTML.

Layout is in `templates/` (all pages extend `base.html`); styles are in `public/static/styles.css`.

## Email

By default `MOCK_EMAIL=True`: emails aren't sent. Each one is printed in the terminal and saved
as an `.eml` file in the `outbox/` folder. Double-click it to open it in Outlook/Mail and see
exactly what the attendee would get (QR code in the body, full ticket PNG attached).

To send real email through Gmail, create an App Password (Google Account → Security →
2-Step Verification → App passwords), then:

```powershell
# Windows PowerShell
$env:MOCK_EMAIL="False"; $env:SMTP_USER="yourgroup@gmail.com"; $env:SMTP_PASSWORD="your app password"
python app.py
```

```bash
# macOS/Linux
MOCK_EMAIL=False SMTP_USER=yourgroup@gmail.com SMTP_PASSWORD="your app password" python app.py
```

Other settings: `STAFF_PIN` (default `admin123`), `SECRET_KEY` (set any long random string
before a real event), `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `DATABASE_URL`, `DB_PATH`, `PORT`, `TZ_OFFSET_HOURS`.

## API

| Method | Endpoint | Body |
|---|---|---|
| POST | `/api/register` | `full_name, email, organization, contact_number` |
| POST | `/api/attendee/login` | `participant_id, email` |
| POST | `/api/pass/<id>/resend` | – (attendee or staff session) |
| POST | `/api/staff/login` | `pin` |
| POST | `/api/checkin` | `participant_id` (staff) → `status`: `success` / `already` / `invalid` |
| GET | `/api/participants` | – (staff) |

## Deploy to Vercel

On your laptop the app uses SQLite (`seminar.db`). Vercel can't keep files, so there it
uses a Postgres database instead. The code switches automatically when `DATABASE_URL` is set.

1. Push this project to GitHub (the `venv/` folder and `seminar.db` are ignored).
2. On vercel.com: **Add New → Project → Import** your repo. Leave the build settings as they are.
3. In the project: **Storage → Create Database → Neon (Postgres)** and connect it to the project.
   This adds `DATABASE_URL` for you.
4. **Settings → Environment Variables**, add:
   `MOCK_EMAIL=False`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `STAFF_PIN`, `SECRET_KEY`
5. **Deployments → Redeploy** so the new variables are used.

Tables are created automatically on the first request. To see errors, open the project's **Logs** tab.

Notes:
- Static files are in `public/static/` so Vercel serves them from its CDN.
- QR codes and ticket PNGs are generated in memory; nothing is written to disk on Vercel.
- Times are shown in Philippine time (UTC+8). Change with `TZ_OFFSET_HOURS`.
- `fonts/` holds the DejaVu fonts used to draw the ticket PNG (license included).

## Reset

Locally: delete `seminar.db` and the `outbox/` folder.
On Vercel: in the Neon dashboard's SQL editor, run `DROP TABLE participants, scan_log;`
(they're recreated on the next visit).
