# Load the Celery app when Django starts, so tasks can be queued from views (production phase P6).
# Older images without Celery installed keep working with the APScheduler worker.
try:
    from .celery import app as celery_app
except ImportError:  # pragma: no cover
    celery_app = None

__all__ = ("celery_app",)
