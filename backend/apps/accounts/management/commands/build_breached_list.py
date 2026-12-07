"""
Make the offline breached-password list (auth plan A6) from a plain word list, for servers without internet:

    python manage.py build_breached_list rockyou-top1M.txt --out /app/ml_models/breached-sha1.txt

Any list of common or leaked passwords works (one per line), for example SecLists' 10-million-password lists.
The output has one SHA-1 hash per line, sorted, which the sign-up check searches without loading it into memory.
Then set BREACHED_PASSWORDS_FILE to the output path (and BREACHED_PASSWORD_CHECK=both or offline).
"""

import hashlib

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Build the sorted SHA-1 file of breached passwords used by the offline password check"

    def add_arguments(self, parser):
        parser.add_argument("wordlist")
        parser.add_argument("--out", default="breached-sha1.txt")
        parser.add_argument("--limit", type=int, default=2_000_000, help="Use at most this many lines")

    def handle(self, wordlist, out, limit, **opts):
        hashes = set()
        with open(wordlist, encoding="utf-8", errors="ignore") as f:
            for n, line in enumerate(f):
                if n >= limit:
                    break
                word = line.rstrip("\r\n")
                if word:
                    hashes.add(hashlib.sha1(word.encode("utf-8"), usedforsecurity=False).hexdigest().upper())
        with open(out, "w", encoding="ascii", newline="\n") as f:
            for h in sorted(hashes):
                f.write(h + "\n")
        self.stdout.write(self.style.SUCCESS(f"{len(hashes):,} hashes written to {out}"))
