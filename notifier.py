"""
My Planner — email notifier.

Reads your reminders (reminders.json, written by app.py) and the
holiday list (holidays.json), then emails you via Gmail using OAuth
(no password stored anywhere). Meant to be run on a schedule by
Windows Task Scheduler so it works even when the calendar app itself
isn't open — see README.md for how to register that.

First-time setup:
    python notifier.py --configure      (choose recipient + notify mode)
    python notifier.py --send-now       (test it immediately)

Normal scheduled runs:
    python notifier.py
"""
import base64
import json
import os
import sys
from datetime import datetime, timedelta
from email.mime.text import MIMEText

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Only needs permission to send mail. It shares token.json with the app's
# "Email alerts to Gmail" switch, so you only approve this once per PC.
SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.expanduser("~"), ".sl_holiday_calendar")
os.makedirs(DATA_DIR, exist_ok=True)

CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
TOKEN_FILE = os.path.join(DATA_DIR, "token.json")
CREDENTIALS_FILE = os.path.join(BASE_DIR, "credentials.json")
REMINDERS_FILE = os.path.join(DATA_DIR, "reminders.json")
PLANS_FILE = os.path.join(DATA_DIR, "plans.json")
HOLIDAYS_FILE = os.path.join(BASE_DIR, "holidays.json")
LOG_FILE = os.path.join(DATA_DIR, "notifier.log")

TZ = ZoneInfo("Asia/Colombo") if ZoneInfo else None

DEFAULT_CONFIG = {
    "recipient_email": "",
    "notify_mode": "daily",   # "daily" | "on_day" | "both"
    "digest_time": "08:00",   # informational — actually set in Task Scheduler
    "lookahead_days": 7,
}


def log(msg: str):
    stamp = datetime.now().isoformat(timespec="seconds")
    line = f"[{stamp}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        return dict(DEFAULT_CONFIG)
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    merged = dict(DEFAULT_CONFIG)
    merged.update(cfg)
    return merged


def save_config(cfg: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def configure():
    cfg = load_config()
    print("=== My Planner — notifier setup ===")
    email = input(f"Gmail address to send FROM and TO [{cfg['recipient_email'] or 'required'}]: ").strip()
    if email:
        cfg["recipient_email"] = email
    if not cfg["recipient_email"]:
        print("A Gmail address is required.")
        sys.exit(1)

    print("\nWhen should it email you?")
    print("  1) Daily digest — once a day, today's + upcoming week's items")
    print("  2) On the day — only when something actually falls today")
    print("  3) Both — today's items highlighted, plus the week ahead")
    choice = input("Choose 1/2/3 [current: "
                    f"{ {'daily':1,'on_day':2,'both':3}.get(cfg['notify_mode'],1) }]: ").strip()
    mode_map = {"1": "daily", "2": "on_day", "3": "both"}
    if choice in mode_map:
        cfg["notify_mode"] = mode_map[choice]

    time_str = input(f"What time should the daily check run? (HH:MM, 24h) [{cfg['digest_time']}]: ").strip()
    if time_str:
        cfg["digest_time"] = time_str

    save_config(cfg)
    print(f"\nSaved to {CONFIG_FILE}")
    print("Note: digest_time is just a record of your preference — the actual")
    print("run time is whatever you set in Windows Task Scheduler (see README.md).")


def get_gmail_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        # load with whatever scopes the saved token has (it may come from the app's sign-in)
        creds = Credentials.from_authorized_user_file(TOKEN_FILE)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                log("ERROR: credentials.json not found next to notifier.py. "
                    "See README.md for how to get this from Google Cloud Console.")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def send_email(to_addr: str, subject: str, body: str):
    service = get_gmail_service()
    message = MIMEText(body)
    message["to"] = to_addr
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    try:
        service.users().messages().send(userId="me", body={"raw": raw}).execute()
        log(f"Email sent to {to_addr}: {subject}")
    except HttpError as e:
        log(f"ERROR sending email: {e}")
        raise


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def today_str() -> str:
    now = datetime.now(TZ) if TZ else datetime.now()
    return now.strftime("%Y-%m-%d")


def build_digest(cfg: dict) -> str | None:
    """Returns the email body, or None if there's nothing worth sending
    (only possible in 'on_day' mode with an empty day)."""
    reminders = load_json(REMINDERS_FILE, {})
    plans = load_json(PLANS_FILE, [])
    plans_by_id = {p.get("id"): p.get("name", "Plan") for p in plans if isinstance(p, dict)}
    holidays_by_year = load_json(HOLIDAYS_FILE, {})
    holidays_flat = {}
    for year_list in holidays_by_year.values():
        for date, name, htype in year_list:
            holidays_flat[date] = (name, htype)

    now = datetime.now(TZ) if TZ else datetime.now()
    today = now.date()
    today_s = today.strftime("%Y-%m-%d")
    lookahead = int(cfg.get("lookahead_days", 7))

    def items_for(date_s):
        out = []
        if date_s in holidays_flat:
            name, htype = holidays_flat[date_s]
            label = {"poya": "Poya", "national": "National", "festival": "Festival"}.get(htype, "Holiday")
            out.append(f"  - [{label}] {name}")
        day = reminders.get(date_s, [])
        day = sorted(day, key=lambda r: r.get("time", "") if isinstance(r, dict) else "")
        for r in day:
            if isinstance(r, dict):  # current format: {"text", "time", "planId"?...}
                plan = plans_by_id.get(r.get("planId"))
                tag = f" ({plan})" if plan else ""
                out.append(f"  - {r.get('time', '09:00')}  {r.get('text', '')}{tag}")
            else:                    # older format: plain string
                out.append(f"  - {r}")
        return out

    mode = cfg.get("notify_mode", "daily")
    today_items = items_for(today_s)

    if mode == "on_day":
        if not today_items:
            return None
        lines = [f"Today ({today.strftime('%A, %d %B %Y')}):"]
        lines.extend(today_items)
        return "\n".join(lines)

    # "daily" or "both": today's items + the week ahead
    lines = [f"Today ({today.strftime('%A, %d %B %Y')}):"]
    lines.extend(today_items if today_items else ["  - Nothing scheduled today."])
    lines.append("")
    lines.append(f"Next {lookahead} days:")
    any_upcoming = False
    for i in range(1, lookahead + 1):
        d = today + timedelta(days=i)
        d_s = d.strftime("%Y-%m-%d")
        d_items = items_for(d_s)
        if d_items:
            any_upcoming = True
            lines.append(f"{d.strftime('%a %d %b')}:")
            lines.extend(d_items)
    if not any_upcoming:
        lines.append("  - Nothing else coming up.")

    return "\n".join(lines)


def run():
    cfg = load_config()
    if not cfg.get("recipient_email"):
        log("No recipient configured. Run: python notifier.py --configure")
        sys.exit(1)

    body = build_digest(cfg)
    if body is None:
        log("Nothing to notify about today (on_day mode, empty day) — skipping email.")
        return

    subject = f"My Planner — {today_str()}"
    send_email(cfg["recipient_email"], subject, body)


if __name__ == "__main__":
    if "--configure" in sys.argv:
        configure()
    elif "--send-now" in sys.argv:
        run()
    else:
        run()
