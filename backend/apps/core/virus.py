"""
Virus scan for uploads with ClamAV (production phase P7).

Talks to the clamd daemon over TCP with its INSTREAM command (no extra Python package). Settings:
    CLAMAV_HOST / CLAMAV_PORT   where clamd listens (docker-compose: the "clamav" service)
    CLAMAV_REQUIRED             refuse uploads when the scanner cannot be reached (default: on in production)
Without CLAMAV_HOST nothing is scanned (development). Photos are also decoded and re-encoded by Pillow, which
removes anything hidden in them; CSV imports are only parsed as text.
"""

import logging
import socket
import struct

from django.conf import settings

log = logging.getLogger("civicpulse.security")
CHUNK = 64 * 1024


class UploadRejected(ValueError):
    """The file is infected, or could not be checked while scanning is required."""


def _scan_bytes(data):
    with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=30) as s:
        s.sendall(b"zINSTREAM\0")
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            s.sendall(struct.pack("!L", len(part)) + part)
        s.sendall(struct.pack("!L", 0))
        reply = b""
        while not reply.endswith(b"\0"):
            got = s.recv(4096)
            if not got:
                break
            reply += got
    return reply.rstrip(b"\0").decode(errors="replace")


def scan(upload, what="file"):
    """Raise UploadRejected if the upload is infected. Leaves the file position at the start."""
    if not settings.CLAMAV_HOST:
        return "not scanned"
    upload.seek(0)
    data = upload.read()
    upload.seek(0)
    try:
        reply = _scan_bytes(data)
    except OSError as exc:
        log.error("virus scanner unreachable: %s", exc)
        if settings.CLAMAV_REQUIRED:
            raise UploadRejected("The upload could not be checked for viruses. Please try again in a few minutes.") \
                from exc
        return "scanner unreachable"
    if reply.endswith("FOUND"):
        name = reply.split(":", 1)[-1].removesuffix("FOUND").strip()
        log.warning("infected %s rejected: %s", what, name)
        raise UploadRejected(f"This {what} was rejected by the virus scanner ({name}).")
    if not reply.endswith("OK"):
        log.error("unexpected virus scanner reply: %s", reply)
        if settings.CLAMAV_REQUIRED:
            raise UploadRejected("The upload could not be checked for viruses. Please try again in a few minutes.")
    return "clean"
