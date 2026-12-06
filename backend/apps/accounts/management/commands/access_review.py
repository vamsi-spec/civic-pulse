"""Write the monthly access review (auth plan A6) to a file: python manage.py access_review --out review.xlsx"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.lifecycle import access_review_xlsx


class Command(BaseCommand):
    help = "Write the staff access review spreadsheet"

    def add_arguments(self, parser):
        parser.add_argument("--out", default=None)

    def handle(self, out, **opts):
        out = out or f"civicpulse-access-review-{timezone.localdate():%Y-%m}.xlsx"
        with open(out, "wb") as f:
            f.write(access_review_xlsx())
        self.stdout.write(self.style.SUCCESS(f"Written {out}"))
