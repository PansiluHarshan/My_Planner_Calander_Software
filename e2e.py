"""
End-to-end encryption for synced data (optional, off by default).

* A random 256-bit data key encrypts the planner with AES-256-GCM.
* The data key is stored online only in *wrapped* form: once under a key derived
  from the user's passphrase (scrypt) and once under a random recovery key.
  Neither the passphrase nor the recovery key ever leaves the PC.
* So each PC doesn't ask every time, the data key is kept in e2e_key.bin,
  protected with Windows DPAPI (only this Windows user can open it).
"""
import base64
import json
import os
import secrets
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

KEY_FILE = os.path.join(os.path.expanduser("~"), ".sl_holiday_calendar", "e2e_key.bin")
MIN_PASSPHRASE = 8
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}


class WrongSecret(Exception):
    pass


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def _aad(uid: str, purpose: str) -> bytes:
    # ties every ciphertext to one account and one use
    return f"myplanner:v1:{purpose}:{uid}".encode("utf-8")


def _seal(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def _open(key: bytes, blob: bytes, aad: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
    except InvalidTag:
        raise WrongSecret()


def _passphrase_key(passphrase: str, salt: bytes, params: dict) -> bytes:
    n, r, p = int(params["n"]), int(params["r"]), int(params["p"])
    if n > 2 ** 18 or r > 16 or p > 4:  # don't let a tampered header exhaust memory
        raise WrongSecret()
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(passphrase.encode("utf-8"))


def _recovery_wrap_key(recovery: str, salt: bytes) -> bytes:
    clean = "".join(c for c in recovery.upper() if c.isalnum())
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt,
                info=b"myplanner-recovery").derive(clean.encode("utf-8"))


def check_passphrase(passphrase: str) -> None:
    if len(passphrase or "") < MIN_PASSPHRASE:
        raise ValueError(f"Use at least {MIN_PASSPHRASE} characters for the passphrase.")


def _passphrase_part(uid: str, key: bytes, passphrase: str) -> dict:
    salt = os.urandom(16)
    wrapped = _seal(_passphrase_key(passphrase, salt, SCRYPT), key, _aad(uid, "pass"))
    return dict(SCRYPT, salt=_b64(salt), wrapped=_b64(wrapped))


def new_key(uid: str, passphrase: str):
    """Returns (data_key, header, recovery_key)."""
    check_passphrase(passphrase)
    key = AESGCM.generate_key(bit_length=256)
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii")  # 32 chars, 160 bits
    recovery = "-".join(text[i:i + 4] for i in range(0, len(text), 4))
    salt = os.urandom(16)
    header = {
        "v": 1,
        "keyId": secrets.token_hex(8),
        "pass": _passphrase_part(uid, key, passphrase),
        "recovery": {"salt": _b64(salt),
                     "wrapped": _b64(_seal(_recovery_wrap_key(recovery, salt), key, _aad(uid, "recovery")))},
    }
    return key, header, recovery


def rewrap(uid: str, header: dict, key: bytes, passphrase: str) -> dict:
    """A copy of the header with a new passphrase (same data key and recovery key)."""
    check_passphrase(passphrase)
    return dict(header, **{"pass": _passphrase_part(uid, key, passphrase)})


def unlock(uid: str, header: dict, secret: str) -> bytes:
    """Get the data key from a passphrase or a recovery key."""
    part = header["pass"]
    try:
        return _open(_passphrase_key(secret, _unb64(part["salt"]), part), _unb64(part["wrapped"]),
                     _aad(uid, "pass"))
    except WrongSecret:
        rec = header["recovery"]
        return _open(_recovery_wrap_key(secret, _unb64(rec["salt"])), _unb64(rec["wrapped"]),
                     _aad(uid, "recovery"))


def encrypt(uid: str, key: bytes, text: str) -> str:
    return _b64(_seal(key, text.encode("utf-8"), _aad(uid, "data")))


def decrypt(uid: str, key: bytes, blob: str) -> str:
    return _open(key, _unb64(blob), _aad(uid, "data")).decode("utf-8")


# ---------------------------------------------------------------- key on this PC

def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows Data Protection API, tied to the signed-in Windows user."""
    if sys.platform != "win32":
        return data
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(result)):
        raise OSError("Windows couldn't protect the encryption key.")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(result.pbData)


def save_local(uid: str, key: bytes, header: dict) -> None:
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    raw = json.dumps({"uid": uid, "key": _b64(key), "header": header}).encode("utf-8")
    with open(KEY_FILE, "wb") as f:
        f.write(_dpapi(raw, True))


def load_local(uid: str):
    """{"key": bytes, "header": dict} for this account, or None."""
    try:
        with open(KEY_FILE, "rb") as f:
            d = json.loads(_dpapi(f.read(), False).decode("utf-8"))
        if d.get("uid") != uid:
            return None
        return {"key": _unb64(d["key"]), "header": d["header"]}
    except (OSError, ValueError, KeyError):
        return None


def forget_local() -> None:
    try:
        os.remove(KEY_FILE)
    except OSError:
        pass
