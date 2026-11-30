"""
NINE Tech Group Seminar - Registration & QR Check-In System

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000

Settings come from environment variables (see README.md):
    DATABASE_URL (optional) Postgres URL. Required on Vercel. If unset, uses local SQLite.
    MOCK_EMAIL   (default True)  print emails to the console + save to outbox/
    STAFF_PIN    (default admin123)
    SECRET_KEY   (set this to any long random string for real use)
    SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD / SMTP_FROM
"""
import os
import sqlite3
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from io import BytesIO

import qrcode
from flask import (Flask, abort, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from PIL import Image, ImageDraw, ImageFont

from content import EVENT, FAQS, PROGRAM_DESCRIPTION, PROGRAM_HIGHLIGHTS, ROSTER, SCHEDULE

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ON_VERCEL = bool(os.environ.get("VERCEL"))
# Postgres on Vercel (the Neon integration sets DATABASE_URL / POSTGRES_URL); SQLite locally.
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "seminar.db"))
OUTBOX_DIR = os.path.join(BASE_DIR, "outbox")   # mock emails are saved here as .eml files (local only)
FONT_DIR = os.path.join(BASE_DIR, "fonts")      # bundled so the ticket PNG looks the same everywhere
# Vercel servers run on UTC; show times in Philippine time (UTC+8) by default.
LOCAL_TZ = timezone(timedelta(hours=float(os.environ.get("TZ_OFFSET_HOURS", "8"))))

if ON_VERCEL and not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Connect a Postgres database (e.g. Neon) "
                       "in the Vercel dashboard: Storage -> Create Database.")

MOCK_EMAIL = os.environ.get("MOCK_EMAIL", "True").lower() in ("1", "true", "yes")
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")  # Gmail: use an App Password
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER)
STAFF_PIN = os.environ.get("STAFF_PIN", "admin123")

# Static files live in public/static so Vercel serves them from its CDN;
# Flask serves the same folder at /static when you run it locally.
app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")


@app.context_processor
def inject_globals():
    return dict(event=EVENT, is_staff=bool(session.get("staff")),
                attendee_name=session.get("attendee_name"),
                attendee_pass=session.get("attendee"))


# ---------------------------------------------------------------- database
# Small helper layer so the same queries run on SQLite (local) and Postgres (Vercel).
# Write SQL with "?" placeholders; they're converted to "%s" for Postgres.
if DATABASE_URL:
    import psycopg
    from psycopg.rows import dict_row
    IntegrityError = psycopg.IntegrityError
    PK = "SERIAL PRIMARY KEY"
else:
    IntegrityError = sqlite3.IntegrityError
    PK = "INTEGER PRIMARY KEY AUTOINCREMENT"


def _connect():
    if DATABASE_URL:
        return psycopg.connect(DATABASE_URL, autocommit=True, row_factory=dict_row,
                               connect_timeout=10)
    conn = sqlite3.connect(DB_PATH, isolation_level=None)  # autocommit, like Postgres above
    conn.row_factory = sqlite3.Row
    return conn


def get_db():
    if "db" not in g:
        g.db = _connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _sql(sql):
    return sql.replace("?", "%s") if DATABASE_URL else sql


def query(sql, params=(), one=False):
    """Run a SELECT; returns a list of dicts (or one dict / None with one=True)."""
    rows = [dict(r) for r in get_db().execute(_sql(sql), params).fetchall()]
    return (rows[0] if rows else None) if one else rows


def execute(sql, params=()):
    """Run INSERT/UPDATE; returns the number of rows changed."""
    return get_db().execute(_sql(sql), params).rowcount


def init_db():
    conn = _connect()
    try:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS participants (
                id              {PK},
                participant_id  TEXT UNIQUE NOT NULL,
                full_name       TEXT NOT NULL,
                email           TEXT UNIQUE NOT NULL,
                organization    TEXT,
                contact_number  TEXT,
                qr_path         TEXT,
                registered_at   TEXT NOT NULL,
                checked_in      INTEGER NOT NULL DEFAULT 0,
                checked_in_at   TEXT
            )
            """
        )
        # every scan attempt, so the dashboard can count duplicate scans
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS scan_log (
                id              {PK},
                participant_id  TEXT,
                status          TEXT NOT NULL,   -- success / already / invalid
                scanned_at      TEXT NOT NULL
            )
            """
        )
    finally:
        conn.close()


def find_participant(pid):
    return query("SELECT * FROM participants WHERE participant_id = ?",
                 (pid.strip().upper(),), one=True)


def next_pass_id():
    """NTG-2026-001, NTG-2026-002, ... based on the highest number used so far."""
    prefix = EVENT["pass_prefix"]
    rows = query("SELECT participant_id FROM participants WHERE participant_id LIKE ?",
                 (prefix + "%",))
    ids = [r["participant_id"][len(prefix):] for r in rows]
    nums = [int(n) for n in ids if n.isdigit()]
    return f"{prefix}{(max(nums) + 1 if nums else 1):03d}"


def now_iso():
    return datetime.now(LOCAL_TZ).replace(tzinfo=None).isoformat(timespec="seconds")


# ---------------------------------------------------------------- QR + ticket image
def qr_png(pid):
    """QR code PNG bytes for a Pass ID. Made in memory (Vercel can't save files)."""
    buf = BytesIO()
    qrcode.make(pid, border=2).save(buf, "PNG")
    return buf.getvalue()


def _font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    names = [os.path.join(FONT_DIR, name), name]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def ticket_png(p):
    """Draw the full ticket (like the on-screen pass) and return PNG bytes."""
    W, H = 1100, 460
    navy, blue, grey, line = "#0b192c", "#1d4ed8", "#5b6b80", "#d6e0ee"
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, W, 64], fill=navy)
    d.text((36, 20), f"ADMIT ONE • {EVENT['name'].upper()}", font=_font(20, True), fill="white")
    right = f"{EVENT['venue'].upper()} • {EVENT['gate'].upper()}"
    d.text((W - 36 - d.textlength(right, font=_font(20, True)), 20), right, font=_font(20, True), fill="white")

    d.text((36, 96), "OFFICIAL DELEGATE PASS", font=_font(16, True), fill=blue)
    d.text((36, 122), EVENT["name"], font=_font(34, True), fill=navy)
    d.text((36, 168), f"{EVENT['date_short']} • {EVENT['time']} • {EVENT['gate']}",
           font=_font(18), fill=grey)

    d.rounded_rectangle([36, 210, 740, 420], radius=14, fill="#f3f8fd", outline=line)
    rows = [("Attendee", p["full_name"]), ("Organization", p["organization"] or "-"),
            ("Email", p["email"]), ("Contact", p["contact_number"] or "-")]
    for i, (k, v) in enumerate(rows):
        y = 232 + i * 46
        d.text((60, y), k, font=_font(18), fill=grey)
        f = _font(18, True)
        d.text((716 - d.textlength(v, font=f), y), v, font=f, fill=navy)

    for y in range(64, H, 14):  # dashed tear line
        d.line([(784, y), (784, y + 7)], fill=line, width=2)

    qr = Image.open(BytesIO(qr_png(p["participant_id"]))).convert("RGB").resize((240, 240), Image.NEAREST)
    img.paste(qr, (824, 110))
    pid_font = _font(22, True)
    d.text((944 - d.textlength(p["participant_id"], font=pid_font) / 2, 370),
           p["participant_id"], font=pid_font, fill=navy)

    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- email
def send_ticket_email(p):
    """Send the confirmation email with the QR code. Returns (sent: bool, note: str)."""
    pid, name, email = p["participant_id"], p["full_name"], p["email"]
    msg = EmailMessage()
    msg["Subject"] = f"Registration confirmed – {EVENT['name']} ({pid})"
    msg["From"] = SMTP_FROM or "noreply@example.com"
    msg["To"] = email
    msg.set_content(
        f"Hi {name},\n\n"
        f"You have successfully registered for the {EVENT['name']}.\n\n"
        f"Pass ID: {pid}\n"
        f"Date: {EVENT['date']}\nTime: {EVENT['time']}\n"
        f"Venue: {EVENT['venue']} • {EVENT['gate']}\n\n"
        f"Your QR pass is attached. Show it at {EVENT['gate']} to check in.\n"
    )
    msg.add_alternative(
        f"""<div style="font-family:Arial,sans-serif;color:#0b192c;max-width:520px">
  <p>Hi {name},</p>
  <p>You have <b>successfully registered</b> for the <b>{EVENT['name']}</b>.</p>
  <table style="font-size:14px;margin:12px 0">
    <tr><td style="color:#5b6b80;padding-right:16px">Pass ID</td><td><b>{pid}</b></td></tr>
    <tr><td style="color:#5b6b80">Date</td><td>{EVENT['date']}</td></tr>
    <tr><td style="color:#5b6b80">Time</td><td>{EVENT['time']}</td></tr>
    <tr><td style="color:#5b6b80">Venue</td><td>{EVENT['venue']} &bull; {EVENT['gate']}</td></tr>
  </table>
  <p><img src="cid:qrpass" alt="Your QR pass" width="220" height="220"></p>
  <p>Show this QR code at {EVENT['gate']} to check in. Your full ticket is attached as a PNG.</p>
</div>""",
        subtype="html",
    )
    msg.get_payload()[1].add_related(qr_png(pid), maintype="image", subtype="png", cid="<qrpass>")
    msg.add_attachment(ticket_png(p), maintype="image", subtype="png", filename=f"{pid}-ticket.png")

    if MOCK_EMAIL:
        print(f"\n[MOCK EMAIL] to={email} | subject={msg['Subject']}\n")
        if ON_VERCEL:  # can't save files there; check the Vercel logs instead
            return False, f"Mock email mode: the email to {email} was not sent (MOCK_EMAIL is on)."
        os.makedirs(OUTBOX_DIR, exist_ok=True)
        eml = os.path.join(OUTBOX_DIR, f"{pid}-{datetime.now():%Y%m%d-%H%M%S-%f}.eml")
        with open(eml, "wb") as f:
            f.write(bytes(msg))
        return False, f"Mock email mode: the email to {email} was saved in the outbox folder."

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        return True, (f"A copy has been sent to {email}. Don\u2019t see it in a few minutes? "
                      "Check your Spam or Promotions folder and mark it \u201cNot spam\u201d.")
    except Exception as exc:  # keep the registration even if email fails
        app.logger.error("Email failed: %s", exc)
        return False, f"Your pass is ready, but the email could not be sent ({exc})."


# ---------------------------------------------------------------- access helpers
def staff_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if not session.get("staff"):
            if request.path.startswith("/api/"):
                return jsonify(ok=False, status="invalid",
                               message="Staff session expired. Sign in again."), 401
            return redirect(url_for("welcome", staff=1))
        return view(*a, **kw)
    return wrapper


def can_view_pass(pid):
    return session.get("staff") or session.get("attendee") == pid.upper()


def sign_in_attendee(p):
    session["attendee"] = p["participant_id"]
    session["attendee_name"] = p["full_name"]


# ---------------------------------------------------------------- public pages
@app.route("/")
def welcome():
    return render_template("index.html", roster=ROSTER, open_staff=request.args.get("staff"))


@app.route("/program")
def program():
    return render_template("program.html", description=PROGRAM_DESCRIPTION,
                           highlights=PROGRAM_HIGHLIGHTS, schedule=SCHEDULE)


@app.route("/support")
def support():
    faqs = [(q, a.format(**EVENT)) for q, a in FAQS]
    return render_template("support.html", faqs=faqs)


@app.route("/register")
def register():
    return render_template("registration.html", next_id=next_pass_id())


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("welcome"))


# ---------------------------------------------------------------- attendee
@app.route("/attendee")
def attendee():
    """Find My Pass: sign in with Pass ID + email, then the pass is shown."""
    p = find_participant(session["attendee"]) if session.get("attendee") else None
    return render_template("find_pass.html", p=p)


@app.route("/pass/<pid>")
def pass_page(pid):
    if not can_view_pass(pid):
        return redirect(url_for("attendee"))
    p = find_participant(pid) or abort(404)
    note = session.pop("email_note", None)
    return render_template("pass.html", p=p, just_registered=bool(note), email_note=note)


@app.route("/pass/<pid>/qr.png")
def pass_qr(pid):
    if not can_view_pass(pid) or not find_participant(pid):
        abort(404)
    return send_file(BytesIO(qr_png(pid.upper())), mimetype="image/png")


@app.route("/pass/<pid>/ticket.png")
def pass_ticket(pid):
    p = find_participant(pid) if can_view_pass(pid) else None
    if not p:
        abort(404)
    return send_file(BytesIO(ticket_png(p)), mimetype="image/png", as_attachment=True,
                     download_name=f"{p['participant_id']}-ticket.png")


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or request.form
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    organization = (data.get("organization") or "").strip()
    contact = (data.get("contact_number") or data.get("phone") or "").strip()

    if not (full_name and email and organization and contact):
        return jsonify(ok=False, message="Please fill in all required fields."), 400
    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify(ok=False, message="Please enter a valid email address."), 400

    if query("SELECT 1 AS found FROM participants WHERE email = ?", (email,), one=True):
        return jsonify(ok=False, message="This email is already registered. "
                       "Use “Sign in as Attendee” to open your pass."), 409

    for _ in range(5):  # retry if two people register at the same moment
        pid = next_pass_id()
        try:
            execute(
                """INSERT INTO participants (participant_id, full_name, email, organization,
                   contact_number, qr_path, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (pid, full_name, email, organization, contact, "", now_iso()),
            )
            break
        except IntegrityError:
            # same Pass ID taken a moment ago, or the same email submitted twice
            if query("SELECT 1 AS found FROM participants WHERE email = ?", (email,), one=True):
                return jsonify(ok=False, message="This email is already registered."), 409
            continue
    else:
        return jsonify(ok=False, message="Please try again."), 500

    p = find_participant(pid)
    sent, note = send_ticket_email(p)
    sign_in_attendee(p)
    session["email_note"] = note
    return jsonify(ok=True, participant_id=pid, email_sent=sent, email_note=note,
                   pass_url=url_for("pass_page", pid=pid)), 201


@app.route("/api/attendee/login", methods=["POST"])
def api_attendee_login():
    data = request.get_json(silent=True) or request.form
    pid = (data.get("participant_id") or "").strip().upper()
    email = (data.get("email") or "").strip().lower()
    p = find_participant(pid) if pid else None
    if not p or p["email"] != email:
        return jsonify(ok=False, message="No pass matches that Pass ID and email."), 401
    sign_in_attendee(p)
    return jsonify(ok=True)


@app.route("/api/pass/<pid>/resend", methods=["POST"])
def api_resend(pid):
    p = find_participant(pid) if can_view_pass(pid) else None
    if not p:
        return jsonify(ok=False, message="Sign in to resend your pass."), 401
    sent, note = send_ticket_email(p)
    return jsonify(ok=True, email_sent=sent, message=note)


# ---------------------------------------------------------------- staff
@app.route("/api/staff/login", methods=["POST"])
def api_staff_login():
    data = request.get_json(silent=True) or request.form
    if (data.get("pin") or "") != STAFF_PIN:
        return jsonify(ok=False, message="Incorrect staff PIN."), 401
    session["staff"] = True
    return jsonify(ok=True, redirect=url_for("staff_dashboard"))


def stats():
    def count(sql):
        return int(query(sql, one=True)["n"])
    total = count("SELECT COUNT(*) AS n FROM participants")
    checked = count("SELECT COUNT(*) AS n FROM participants WHERE checked_in = 1")
    dupes = count("SELECT COUNT(*) AS n FROM scan_log WHERE status = 'already'")
    return dict(registered=total, checked_in=checked, pending=total - checked, duplicates=dupes)


@app.route("/staff")
@staff_required
def staff_dashboard():
    recent = query(
        "SELECT participant_id, full_name, checked_in_at FROM participants "
        "WHERE checked_in = 1 ORDER BY checked_in_at DESC LIMIT 8"
    )
    return render_template("staff.html", s=stats(), recent=recent)


@app.route("/scanner")
@staff_required
def scanner():
    return render_template("scanner.html")


@app.route("/directory")
@staff_required
def directory():
    rows = query("SELECT * FROM participants ORDER BY participant_id")
    return render_template("directory.html", rows=rows, s=stats())


@app.route("/attendees")
def attendees_old():
    return redirect(url_for("directory"))


@app.route("/api/checkin", methods=["POST"])
@staff_required
def api_checkin():
    data = request.get_json(silent=True) or request.form
    pid = (data.get("participant_id") or "").strip().upper()
    if not pid:
        return jsonify(status="invalid", message="No ID provided."), 400

    row = find_participant(pid)

    def log(status):
        execute("INSERT INTO scan_log (participant_id, status, scanned_at) VALUES (?, ?, ?)",
                (pid, status, now_iso()))

    if row is None:
        log("invalid")
        return jsonify(status="invalid", message=f"Invalid: {pid} is not a registered pass."), 404

    now = now_iso()
    # WHERE checked_in = 0 stops two scanners checking in the same pass twice
    changed = execute("UPDATE participants SET checked_in = 1, checked_in_at = ? "
                      "WHERE participant_id = ? AND checked_in = 0", (now, pid))
    if changed == 0:
        row = find_participant(pid)
        log("already")
        at = (row["checked_in_at"] or "").replace("T", " ")
        return jsonify(status="already", name=row["full_name"], checked_in_at=row["checked_in_at"],
                       message=f"Already Checked In: {row['full_name']} (at {at})"), 200

    log("success")
    return jsonify(status="success", name=row["full_name"], organization=row["organization"],
                   checked_in_at=now, message=f"Success: {row['full_name']} Checked In"), 200


@app.route("/api/participants")
@staff_required
def api_participants():
    rows = query(
        "SELECT participant_id, full_name, email, organization, contact_number, "
        "registered_at, checked_in, checked_in_at FROM participants ORDER BY participant_id"
    )
    return jsonify(rows)


init_db()

if __name__ == "__main__":
    print(f"MOCK_EMAIL = {MOCK_EMAIL}   |   Staff PIN = {STAFF_PIN}")
    app.run(debug=True, host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
    