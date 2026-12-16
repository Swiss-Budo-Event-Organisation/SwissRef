"""Celery: changes made by a task are logged as the system's, in one batch."""

from typing import Any

from celery import Task
from celery.signals import task_postrun
from celery.signals import task_prerun
from django.db import transaction

from audit import context

_scopes: dict = {}


class AtomicTask(Task):
    """
    A task that runs in one transaction.

    A request is atomic, so a change and its log entry are saved together.
    A task is not, and Django writes the entry after the change is saved:
    without this a failing entry would leave the change unlogged.
    """

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Run the task in a transaction, which is undone if it fails."""
        with transaction.atomic():
            return super().__call__(*args, **kwargs)


def _start(task_id: str | None = None, task: Task = None, **kwargs: Any) -> None:
    """Open a scope for a Celery task that is about to run.

    Args:
        task_id: The id of the run.
        task: The task.
        **kwargs: Other arguments of the signal.
    """
    scope = context.scope(actor=None, source="task", task=task.name, request=None)
    scope.__enter__()
    _scopes[task_id] = scope


def _stop(task_id: str | None = None, **kwargs: Any) -> None:
    """Close the scope of a Celery task that ran.

    Args:
        task_id: The id of the run.
        **kwargs: Other arguments of the signal.
    """
    scope = _scopes.pop(task_id, None)
    if scope is not None:
        scope.__exit__(None, None, None)


def connect() -> None:
    """Connect the handlers that put Celery tasks into a scope of their own."""
    task_prerun.connect(_start, weak=False, dispatch_uid="audit_task_start")
    task_postrun.connect(_stop, weak=False, dispatch_uid="audit_task_stop")
