"""Celery: changes made by a task are logged as the system's, in one batch."""

from celery.signals import task_postrun
from celery.signals import task_prerun

from audit import context

_scopes: dict = {}


def _start(task_id=None, task=None, **kwargs):
    scope = context.scope(actor=None, source="task", task=task.name, request=None)
    scope.__enter__()
    _scopes[task_id] = scope


def _stop(task_id=None, **kwargs):
    scope = _scopes.pop(task_id, None)
    if scope is not None:
        scope.__exit__(None, None, None)


def connect() -> None:
    task_prerun.connect(_start, weak=False, dispatch_uid="audit_task_start")
    task_postrun.connect(_stop, weak=False, dispatch_uid="audit_task_stop")
