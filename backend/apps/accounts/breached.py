"""
Is this password known from data breaches? (auth plan A6, ASVS 2.1.7, gap G7)

Two sources, chosen with BREACHED_PASSWORD_CHECK:
  online   Have I Been Pwned "range" API with k-anonymity: only the first 5 characters of the password's SHA-1 are
           sent; the answer lists every breached hash starting with them (plus padding), and the match is done here.
           The password, and even its full hash, never leave the server.
  offline  BREACHED_PASSWORDS_FILE: a sorted list of SHA-1 hashes, one per line (make it with
           `python manage.py build_breached_list <wordlist.txt>`). Searched by bisection, so a 1-million-line file
           costs no memory.
  both     online, and the file when the API cannot be reached (recommended)
  off      no check (development and tests)
If no source answers, the check passes (it is logged): a network problem must not stop people choosing a password.
"""

import hashlib
import logging
import mmap
import os
import urllib.request

from django.conf import settings

log = logging.getLogger("civicpulse.security")
API = "https://api.pwnedpasswords.com/range/{}"
LINE = 41  # 40 hex characters + newline


def sha1(password):
    return hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()


def _online(digest):
    """Times seen in breaches (0 if never), or None if the API could not be asked."""
    prefix, suffix = digest[:5], digest[5:]
    request = urllib.request.Request(API.format(prefix), headers={
        "Add-Padding": "true", "User-Agent": "CivicPulse-GVMC-password-check"})
    try:
        with urllib.request.urlopen(request, timeout=settings.BREACHED_PASSWORD_TIMEOUT) as response:
            body = response.read().decode("ascii", "replace")
    except Exception as exc:
        log.warning("breached-password API not reachable: %s", exc.__class__.__name__)
        return None
    for line in body.splitlines():
        found, _, count = line.partition(":")
        if found.strip() == suffix:
            n = int(count.strip() or 0)
            return n  # padding lines have a count of 0
    return 0


def _offline(digest):
    """True/False from the sorted hash file, or None if there is no usable file."""
    path = settings.BREACHED_PASSWORDS_FILE
    if not path or not os.path.exists(path):
        return None
    size = os.path.getsize(path)
    if size == 0 or size % LINE:
        log.warning("breached-password file %s is not one 40-character hash per line", path)
        return None
    target = digest.encode()
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        lo, hi = 0, size // LINE
        while lo < hi:
            mid = (lo + hi) // 2
            line = m[mid * LINE: mid * LINE + 40]
            if line == target:
                return True
            if line < target:
                lo = mid + 1
            else:
                hi = mid
    return False


def times_breached(password):
    """How often the password appears in known breaches: 0 = not found, None = could not check."""
    mode = settings.BREACHED_PASSWORD_CHECK
    if mode == "off" or not password:
        return 0
    digest = sha1(password)
    if mode in ("online", "both"):
        n = _online(digest)
        if n is not None:
            return n
        if mode == "online":
            return None
    found = _offline(digest)
    if found is None:
        return None
    return 1 if found else 0
