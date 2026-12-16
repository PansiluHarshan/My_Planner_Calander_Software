"""
My Planner — Google sign-in, cloud sync (Firebase) and Gmail alerts.

How it fits together
--------------------
* Sign in with Google opens your normal web browser (Google blocks its
  sign-in page inside embedded app windows). Google verifies the Gmail
  address, and the app gets:
    - an ID token, which is exchanged for a Firebase account (same uid on
      every PC you sign in from), and
    - a Gmail "send only" token (token.json) used for reminder emails —
      the same file notifier.py uses, so the daily digest works too.
* Your tasks, plans and settings are stored in Firestore at
  users/<your uid> — only readable/writable by you (see the security
  rules in README.md). Sign in on another PC with the same Gmail and
  they appear there.

Needs two files from the Firebase / Google Cloud setup (README.md):
  firebase_config.json   {"apiKey": "...", "projectId": "..."}
  credentials.json       OAuth client of type "Desktop app"
They are looked for in %USERPROFILE%\\.sl_holiday_calendar, next to the
.exe / this script, and inside the bundled .exe.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.mime.text import MIMEText

import e2e

# Google sometimes returns the scopes in a different form than requested;
# don't treat that as an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

# Signing in only asks for your name + email (no Google review or user limit).
SIGNIN_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]
# "Send email" is a separate, optional permission — only asked when someone
# turns on Email alerts (see enable_email_alerts).
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"

DATA_DIR = os.path.join(os.path.expanduser("~"), ".sl_holiday_calendar")
SESSION_FILE = os.path.join(DATA_DIR, "session.json")
TOKEN_FILE = os.path.join(DATA_DIR, "token.json")
NOTIFIER_CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
MIRROR_FILES = [os.path.join(DATA_DIR, "reminders.json"), os.path.join(DATA_DIR, "plans.json")]

HTTP_TIMEOUT = 20


class CloudError(Exception):
    def __init__(self, message: str, offline: bool = False, reauth: bool = False, locked: bool = False):
        super().__init__(message)
        self.offline = offline
        self.reauth = reauth
        self.locked = locked


# ---------------------------------------------------------------- files

def _search_dirs():
    dirs = [DATA_DIR]
    if getattr(sys, "frozen", False):
        dirs.append(os.path.dirname(sys.executable))
    dirs.append(os.path.dirname(os.path.abspath(__file__)))
    if hasattr(sys, "_MEIPASS"):
        dirs.append(sys._MEIPASS)
    return dirs


def find_file(name: str):
    for d in _search_dirs():
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def firebase_config() -> dict:
    path = find_file("firebase_config.json")
    if not path:
        raise CloudError("firebase_config.json not found. Follow the Firebase setup steps in README.md.")
    cfg = _read_json(path, {}) or {}
    if not cfg.get("apiKey") or not cfg.get("projectId") or "PASTE" in json.dumps(cfg):
        raise CloudError("firebase_config.json is missing apiKey / projectId. See README.md.")
    return cfg


def setup_status() -> dict:
    """What's still missing before sign-in can work (shown in Settings)."""
    missing = []
    try:
        firebase_config()
    except CloudError:
        missing.append("firebase_config.json")
    if not find_file("credentials.json"):
        missing.append("credentials.json")
    try:
        import google_auth_oauthlib  # noqa: F401
    except ImportError:
        missing.append("Python packages (run: pip install -r requirements.txt)")
    return {"ready": not missing, "missing": missing}


# ---------------------------------------------------------------- http

def _http(method: str, url: str, body=None, headers=None, form=False):
    headers = dict(headers or {})
    data = None
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        return e.code, payload
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise CloudError(f"No internet connection ({e})", offline=True)


def _err_message(payload) -> str:
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict):
        return err.get("message") or err.get("status") or json.dumps(err)
    if isinstance(err, str):
        return payload.get("error_description") or err
    return json.dumps(payload)[:300]


# ---------------------------------------------------------------- session

def load_session():
    s = _read_json(SESSION_FILE)
    return s if isinstance(s, dict) and s.get("uid") else None


def public_account(session=None):
    s = session or load_session()
    if not s:
        return None
    return {k: s.get(k, "") for k in ("uid", "email", "name", "picture")}


def _firebase_id_token(session: dict) -> str:
    """Firebase ID tokens last 1 hour; refresh with the long-lived refresh token."""
    if session.get("idToken") and session.get("expiresAt", 0) > time.time():
        return session["idToken"]
    cfg = firebase_config()
    status, data = _http(
        "POST",
        f"https://securetoken.googleapis.com/v1/token?key={cfg['apiKey']}",
        {"grant_type": "refresh_token", "refresh_token": session.get("refreshToken", "")},
        form=True,
    )
    if status != 200:
        raise CloudError(f"Your sign-in expired — please sign in again. ({_err_message(data)})", reauth=True)
    session["idToken"] = data["id_token"]
    session["refreshToken"] = data.get("refresh_token", session.get("refreshToken"))
    session["expiresAt"] = time.time() + int(data.get("expires_in", 3600)) - 120
    _write_json(SESSION_FILE, session)
    return session["idToken"]


# ---------------------------------------------------------------- sign in / out

def google_sign_in(timeout_seconds: int = 300) -> dict:
    cfg = firebase_config()
    client_file = find_file("credentials.json")
    if not client_file:
        raise CloudError("credentials.json (Google OAuth Desktop client) not found. See README.md.")
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise CloudError("Google sign-in packages are missing. Run: pip install -r requirements.txt")

    flow = InstalledAppFlow.from_client_secrets_file(client_file, SIGNIN_SCOPES)
    try:
        creds = flow.run_local_server(
            port=0,
            timeout_seconds=timeout_seconds,
            prompt="select_account",
            authorization_prompt_message="",
            success_message="Signed in to My Planner. You can close this tab and go back to the app.",
        )
    except Exception as e:  # browser closed / timed out / denied
        raise CloudError(f"Google sign-in was not completed ({e}).")
    if not creds or not getattr(creds, "id_token", None):
        raise CloudError("Google sign-in was not completed.")

    status, data = _http(
        "POST",
        f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key={cfg['apiKey']}",
        {
            "postBody": f"id_token={creds.id_token}&providerId=google.com",
            "requestUri": "http://localhost",
            "returnSecureToken": True,
            "returnIdpCredential": True,
        },
    )
    if status != 200:
        msg = _err_message(data)
        hint = ""
        if "CONFIGURATION_NOT_FOUND" in msg or "OPERATION_NOT_ALLOWED" in msg:
            hint = " Turn on Google in Firebase → Authentication → Sign-in method."
        elif "INVALID_IDP_RESPONSE" in msg or "audience" in msg.lower():
            hint = (" Add your Desktop OAuth client ID under Firebase → Authentication → "
                    "Sign-in method → Google → Safelist client IDs.")
        raise CloudError(f"Firebase sign-in failed: {msg}.{hint}")

    session = {
        "uid": data["localId"],
        "email": data.get("email", ""),
        "name": data.get("displayName") or data.get("fullName") or data.get("email", ""),
        "picture": data.get("photoUrl", ""),
        "idToken": data["idToken"],
        "refreshToken": data["refreshToken"],
        "expiresAt": time.time() + int(data.get("expiresIn", 3600)) - 120,
    }
    _write_json(SESSION_FILE, session)

    # the daily-digest notifier should email this person
    ncfg = _read_json(NOTIFIER_CONFIG_FILE, {}) or {}
    ncfg["recipient_email"] = session["email"]
    _write_json(NOTIFIER_CONFIG_FILE, ncfg)

    return public_account(session)


def gmail_ready() -> bool:
    """True once this PC has the optional 'send email' permission."""
    tok = _read_json(TOKEN_FILE)
    return (isinstance(tok, dict) and bool(tok.get("refresh_token"))
            and GMAIL_SEND_SCOPE in (tok.get("scopes") or []))


def enable_email_alerts(timeout_seconds: int = 300) -> bool:
    """Ask Google for the optional 'send email' permission (opens the browser)."""
    session = load_session()
    if not session:
        raise CloudError("Sign in with Google first.", reauth=True)
    client_file = find_file("credentials.json")
    if not client_file:
        raise CloudError("credentials.json (Google OAuth Desktop client) not found. See README.md.")
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise CloudError("Google sign-in packages are missing. Run: pip install -r requirements.txt")
    flow = InstalledAppFlow.from_client_secrets_file(client_file, [GMAIL_SEND_SCOPE])
    try:
        creds = flow.run_local_server(
            port=0,
            timeout_seconds=timeout_seconds,
            prompt="consent",  # makes sure a refresh token comes back
            login_hint=session.get("email", ""),
            authorization_prompt_message="",
            success_message="Email alerts are on. You can close this tab and go back to My Planner.",
        )
    except Exception as e:
        raise CloudError(f"Permission was not granted ({e}).")
    if GMAIL_SEND_SCOPE not in (creds.scopes or []) or not creds.refresh_token:
        raise CloudError("The 'send email' permission wasn't allowed, so email alerts stay off.")
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    return True


def delete_account() -> bool:
    """Permanently delete the cloud data and the Firebase account (Google requires this option)."""
    session = load_session()
    if not session:
        raise CloudError("Not signed in.", reauth=True)
    cfg = firebase_config()
    token = _firebase_id_token(session)
    auth = {"Authorization": f"Bearer {token}"}
    status, data = _http("DELETE", _doc_url(cfg, session["uid"]), headers=auth)
    if status not in (200, 404):
        raise _firestore_error(status, data)
    status, data = _http(
        "POST", f"https://identitytoolkit.googleapis.com/v1/accounts:delete?key={cfg['apiKey']}", {"idToken": token}
    )
    if status != 200:
        msg = _err_message(data)
        if "CREDENTIAL_TOO_OLD" in msg:
            raise CloudError("For security, sign out, sign in again, then delete your account.", reauth=True)
        raise CloudError(f"Couldn't delete the account: {msg}")
    sign_out()
    return True


def sign_out():
    tok = _read_json(TOKEN_FILE, {}) or {}
    revoke = tok.get("refresh_token") or tok.get("token")
    if revoke:  # best effort: tell Google this PC no longer has access
        try:
            _http("POST", "https://oauth2.googleapis.com/revoke", {"token": revoke}, form=True)
        except CloudError:
            pass
    for p in [SESSION_FILE, TOKEN_FILE] + MIRROR_FILES:
        _remove(p)
    e2e.forget_local()
    ncfg = _read_json(NOTIFIER_CONFIG_FILE)
    if isinstance(ncfg, dict) and ncfg.get("recipient_email"):
        ncfg["recipient_email"] = ""
        _write_json(NOTIFIER_CONFIG_FILE, ncfg)


# ---------------------------------------------------------------- Firestore

def _doc_url(cfg, uid):
    return (f"https://firestore.googleapis.com/v1/projects/{cfg['projectId']}"
            f"/databases/(default)/documents/users/{uid}")


def _firestore_error(status, data) -> CloudError:
    msg = _err_message(data)
    if status in (401, 403):
        return CloudError(f"Cloud access denied — check the Firestore security rules in README.md. ({msg})")
    if status == 404:
        return CloudError(f"Firestore database not found — create it in the Firebase console. ({msg})")
    return CloudError(f"Cloud sync error {status}: {msg}")


def _context():
    session = load_session()
    if not session:
        raise CloudError("Not signed in.", reauth=True)
    cfg = firebase_config()
    auth = {"Authorization": f"Bearer {_firebase_id_token(session)}"}
    return session, _doc_url(cfg, session["uid"]), auth


def _get_fields(url, auth):
    """The user's document as {name: string value}, or None if there isn't one yet."""
    status, data = _http("GET", url, headers=auth)
    if status == 404 and "Document" in _err_message(data):
        return None
    if status != 200:
        raise _firestore_error(status, data)
    return {k: v.get("stringValue", v.get("integerValue", "")) for k, v in data.get("fields", {}).items()}


def _patch(session, url, auth, values: dict):
    values = dict(values, email=session.get("email", ""))
    fields = {k: ({"integerValue": str(v)} if isinstance(v, int) else {"stringValue": v})
              for k, v in values.items()}
    # no update mask: the document is replaced, so old readable data is removed
    status, data = _http("PATCH", url, {"fields": fields}, headers=auth)
    if status != 200:
        raise _firestore_error(status, data)


def _encrypted_values(uid, key, header, data_json, now):
    # updatedAt stays 0 on purpose: versions before 1.3 then never treat this as
    # newer data, so they can't replace what's on their PC with nothing.
    return {"enc": json.dumps(header), "cipher": e2e.encrypt(uid, key, data_json),
            "updatedAt": 0, "encUpdatedAt": now}


LOCKED_MESSAGE = "Your synced data is encrypted. Enter your passphrase to unlock it on this PC."


def _open_encrypted(uid, fields):
    """(plaintext, local key entry), or (None, None) if this PC can't read it."""
    header = json.loads(fields["enc"])
    local = e2e.load_local(uid)
    if not local or local["header"].get("keyId") != header.get("keyId"):
        return None, None
    try:
        return e2e.decrypt(uid, local["key"], fields.get("cipher", "")), local
    except e2e.WrongSecret:
        return None, None


def pull() -> dict:
    session, url, auth = _context()
    uid = session["uid"]
    fields = _get_fields(url, auth)
    if fields is None:
        return {"exists": False, "encrypted": e2e.load_local(uid) is not None}
    if "enc" in fields:
        updated = int(fields.get("encUpdatedAt") or 0)
        text, local = _open_encrypted(uid, fields)
        if text is None:
            return {"exists": True, "locked": True, "encrypted": True, "updatedAt": updated}
        e2e.save_local(uid, local["key"], json.loads(fields["enc"]))  # passphrase may have changed
        return {"exists": True, "encrypted": True, "data": text, "updatedAt": updated}
    result = {"exists": True, "encrypted": False, "data": fields.get("data", "{}"),
              "updatedAt": int(fields.get("updatedAt") or 0)}
    if e2e.load_local(uid):
        if fields.get("encOffAt"):  # turned off on another PC
            e2e.forget_local()
        else:  # something older overwrote it with readable data: encrypt it again
            result.update(encrypted=True, needsEncrypt=True)
    return result


def push(data_json: str) -> int:
    session, url, auth = _context()
    uid = session["uid"]
    fields = _get_fields(url, auth) or {}
    now = int(time.time() * 1000)
    local = e2e.load_local(uid)
    if "enc" in fields:
        header = json.loads(fields["enc"])
        if not local or local["header"].get("keyId") != header.get("keyId"):
            raise CloudError(LOCKED_MESSAGE, locked=True)  # never overwrite what we can't read
        _patch(session, url, auth, _encrypted_values(uid, local["key"], header, data_json, now))
    elif local and not fields.get("encOffAt"):
        _patch(session, url, auth, _encrypted_values(uid, local["key"], local["header"], data_json, now))
    else:
        values = {"data": data_json, "updatedAt": now}
        if fields.get("encOffAt"):
            values["encOffAt"] = int(fields["encOffAt"])
            e2e.forget_local()
        _patch(session, url, auth, values)
    return now


# ---------------------------------------------------------------- end-to-end encryption

def encryption_on_this_pc() -> bool:
    session = load_session()
    return bool(session and e2e.load_local(session["uid"]))


def enable_encryption(passphrase: str, data_json: str) -> dict:
    session, url, auth = _context()
    uid = session["uid"]
    if "enc" in (_get_fields(url, auth) or {}):
        raise CloudError("Encryption is already on for this account. Enter your passphrase instead.", locked=True)
    try:
        key, header, recovery = e2e.new_key(uid, passphrase)
    except ValueError as e:
        raise CloudError(str(e))
    now = int(time.time() * 1000)
    e2e.save_local(uid, key, header)  # first, so the key can't be lost after uploading
    try:
        _patch(session, url, auth, _encrypted_values(uid, key, header, data_json, now))
    except CloudError:
        e2e.forget_local()
        raise
    return {"recoveryKey": recovery, "updatedAt": now}


def unlock_encryption(secret: str) -> bool:
    session, url, auth = _context()
    uid = session["uid"]
    fields = _get_fields(url, auth) or {}
    if "enc" not in fields:
        raise CloudError("This account isn't encrypted.")
    header = json.loads(fields["enc"])
    try:
        key = e2e.unlock(uid, header, secret.strip())
    except e2e.WrongSecret:
        raise CloudError("That passphrase or recovery key isn't right.")
    e2e.save_local(uid, key, header)
    return True


def change_passphrase(passphrase: str) -> int:
    session, url, auth = _context()
    uid = session["uid"]
    fields = _get_fields(url, auth) or {}
    if "enc" not in fields:
        raise CloudError("This account isn't encrypted.")
    text, local = _open_encrypted(uid, fields)
    if text is None:
        raise CloudError(LOCKED_MESSAGE, locked=True)
    try:
        header = e2e.rewrap(uid, json.loads(fields["enc"]), local["key"], passphrase)
    except ValueError as e:
        raise CloudError(str(e))
    now = int(time.time() * 1000)
    _patch(session, url, auth, _encrypted_values(uid, local["key"], header, text, now))
    e2e.save_local(uid, local["key"], header)
    return now


def disable_encryption(data_json: str) -> int:
    session, url, auth = _context()
    fields = _get_fields(url, auth) or {}
    if "enc" in fields and _open_encrypted(session["uid"], fields)[0] is None:
        raise CloudError(LOCKED_MESSAGE, locked=True)
    now = int(time.time() * 1000)
    _patch(session, url, auth, {"data": data_json, "updatedAt": now, "encOffAt": now})
    e2e.forget_local()
    return now


# ---------------------------------------------------------------- Gmail

def _gmail_access_token() -> str:
    tok = _read_json(TOKEN_FILE)
    if not tok:
        raise CloudError("Turn on Email alerts in Settings first (it asks Google for permission to send).", reauth=True)
    if tok.get("token") and tok.get("expiry_ts", 0) > time.time():
        return tok["token"]
    status, data = _http(
        "POST",
        tok.get("token_uri") or "https://oauth2.googleapis.com/token",
        {
            "client_id": tok.get("client_id", ""),
            "client_secret": tok.get("client_secret", ""),
            "refresh_token": tok.get("refresh_token", ""),
            "grant_type": "refresh_token",
        },
        form=True,
    )
    if status != 200:
        raise CloudError("Gmail permission expired — turn Email alerts off and on again in Settings.", reauth=True)
    tok["token"] = data["access_token"]
    tok["expiry_ts"] = time.time() + int(data.get("expires_in", 3600)) - 120
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(tok, f)
    return tok["token"]


def send_email(subject: str, body: str, to_addr: str = "") -> None:
    session = load_session() or {}
    to_addr = to_addr or session.get("email")
    if not to_addr:
        raise CloudError("Sign in with Google to turn on email alerts.", reauth=True)
    msg = MIMEText(body, "plain", "utf-8")
    msg["to"] = to_addr
    msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    status, data = _http(
        "POST",
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        {"raw": raw},
        headers={"Authorization": f"Bearer {_gmail_access_token()}"},
    )
    if status != 200:
        msg_text = _err_message(data)
        if "has not been used" in msg_text or "disabled" in msg_text:
            msg_text += " (Enable the Gmail API in Google Cloud Console.)"
        raise CloudError(f"Couldn't send the email: {msg_text}")
