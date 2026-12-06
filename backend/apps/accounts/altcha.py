"""
Proof-of-work check (auth plan A3), in the open ALTCHA format (altcha.org), self-hosted: no third-party service, no
cookies, no personal data, nothing for a person to click or read. The browser must find a number whose SHA-256
(with a random salt) matches the challenge: about a second of work for one person, very costly for a bot sending
thousands of attempts. It is asked for only after the limits in abuse.py are reached, so normal users never see it.

    challenge = create()                 -> sent to the browser (code "challenge_required")
    verify(request.data.get("altcha"))   -> True once for a correct, unexpired, unused solution
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import parse_qs

from django.conf import settings
from django.core.cache import cache

VALID_S = 600


def _key():
    return hashlib.sha256(f"altcha:{settings.SECRET_KEY}".encode()).digest()


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def create():
    maxnumber = int(getattr(settings, "ALTCHA_MAXNUMBER", 50_000))
    salt = f"{secrets.token_hex(12)}?expires={int(time.time()) + VALID_S}"
    number = secrets.randbelow(maxnumber)
    challenge = _sha(f"{salt}{number}")
    signature = hmac.new(_key(), challenge.encode(), hashlib.sha256).hexdigest()
    return {"algorithm": "SHA-256", "challenge": challenge, "maxnumber": maxnumber, "salt": salt,
            "signature": signature}


def verify(payload):
    """payload: base64 of {"algorithm", "challenge", "number", "salt", "signature"} (what the solver sends)."""
    try:
        data = json.loads(base64.b64decode(str(payload or ""), validate=True))
        challenge, salt, number = str(data["challenge"]), str(data["salt"]), int(data["number"])
        signature = str(data["signature"])
    except (ValueError, KeyError, TypeError):
        return False
    if data.get("algorithm") != "SHA-256":
        return False
    expires = parse_qs(salt.partition("?")[2]).get("expires", ["0"])[0]
    if not expires.isdigit() or int(expires) < time.time():
        return False
    expected = hmac.new(_key(), challenge.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature) or not hmac.compare_digest(_sha(f"{salt}{number}"), challenge):
        return False
    return cache.add(f"civicpulse:altcha:used:{challenge}", 1, VALID_S + 60)  # each solution works once


def solve(challenge):
    """Find the number (tests and scripts; the website solves it in the browser). Returns the payload to send."""
    for number in range(challenge["maxnumber"] + 1):
        if _sha(f"{challenge['salt']}{number}") == challenge["challenge"]:
            data = {k: challenge[k] for k in ("algorithm", "challenge", "salt", "signature")} | {"number": number}
            return base64.b64encode(json.dumps(data).encode()).decode()
    return None
