"""python manage.py move_media_to_storage [--dry-run]

Copies photos that were uploaded before object storage was switched on (production phase P6) from the local
media folder into the bucket, under the same names, so their links keep working. Safe to run twice.
"""

from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

from apps.complaints.models import Complaint, Evidence
from apps.ingestion.models import ImportBatch

FIELDS = [(Complaint, ["photo"]), (Evidence, ["before_photo", "after_photo"]), (ImportBatch, ["file"])]


class Command(BaseCommand):
    help = "Copy locally stored uploads into the object-storage bucket."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, dry_run=False, **opts):
        if not getattr(settings, "S3_BUCKET", ""):
            raise CommandError("Object storage is not switched on (set S3_BUCKET and the S3_* settings first).")
        root = Path(settings.MEDIA_ROOT)
        copied = present = missing = 0
        for model, fields in FIELDS:
            for obj in model.objects.all().only("pk", *fields):
                for field in fields:
                    name = getattr(obj, field).name
                    if not name:
                        continue
                    if default_storage.exists(name):
                        present += 1
                        continue
                    local = root / name
                    if not local.exists():
                        missing += 1
                        self.stdout.write(f"  missing on disk: {name}")
                        continue
                    if not dry_run:
                        with local.open("rb") as fh:
                            saved = default_storage.save(name, File(fh))
                        if saved != name:  # the store picked another name: point the record at it
                            model.objects.filter(pk=obj.pk).update(**{field: saved})
                    copied += 1
        verb = "Would copy" if dry_run else "Copied"
        self.stdout.write(f"{verb} {copied} file(s); {present} already in the bucket; {missing} missing on disk.")
