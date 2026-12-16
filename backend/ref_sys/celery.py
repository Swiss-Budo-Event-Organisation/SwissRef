import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ref_sys.settings.local")

# Tasks run in a transaction, so that changes and their log entries are saved together.
app = Celery("ref_sys", task_cls="audit.tasks:AtomicTask")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
