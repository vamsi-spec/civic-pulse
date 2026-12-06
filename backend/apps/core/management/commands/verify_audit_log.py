"""python manage.py verify_audit_log   – checks the audit log's hash chain (phase P7). Exit code 1 if broken."""

import sys

from django.core.management.base import BaseCommand

from apps.core.audit_chain import verify


class Command(BaseCommand):
    help = "Verify that no audit log row was changed, deleted or inserted outside the app."

    def handle(self, *args, **opts):
        r = verify()
        self.stdout.write(f"Checked {r['checked']:,} chained rows ({r['unhashedBeforeChain']:,} older rows before the "
                          f"chain). Newest hash: {r['head'] or '–'}")
        if r["ok"]:
            self.stdout.write(self.style.SUCCESS("Audit log intact."))
            return
        for p in r["problems"]:
            self.stdout.write(self.style.ERROR(p))
        sys.exit(1)
