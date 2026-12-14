"""
Who made a change, and from where.

The context lives in a context variable, so it is private to each request,
thread or task. The middleware sets the request; the Celery hooks and
`scope()` set the source, the actor and the batch for tasks and scripts.
All entries of one request, task or scope share a batch id.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import AbstractContextManager
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import Any

if TYPE_CHECKING:
    from django.contrib.auth.models import User


_UNSET = object()


@dataclass(frozen=True)
class Context:
    request: object = None
    actor: object = _UNSET  # a User, None (the system) or _UNSET (ask the request)
    source: str = ""
    task: str = ""
    batch_id: uuid.UUID | None = None
    suppressed: bool = False


_NONE = Context()


_CURRENT: ContextVar[Context] = ContextVar("audit_context", default=_NONE)


def _var() -> ContextVar:
    """Give the variable that holds the current context."""
    return _CURRENT


def current() -> Context:
    """Give the current context."""
    return _var().get()


@contextmanager
def scope(
    *,
    actor: object = _UNSET,
    source: str | None = None,
    task: str | None = None,
    request: object = _UNSET,
    suppressed: bool | None = None,
    new_batch: bool = True,
) -> Iterator[None]:
    """Run a block with its own actor, source and batch.

    Use it for a script or a management command:
    `with audit.scope(source="system"):`.

    Args:
        actor: The user who acts. The enclosing scope's if not given.
        source: Where the change comes from.
        task: The name of the task that makes the change.
        request: The request that makes the change.
        suppressed: Whether the changes are left out of the log.
        new_batch: Whether the changes make a batch of their own.

    Yields:
        None. The scope lasts for the block.
    """
    var = _var()
    ctx = var.get()
    changes = {}
    if actor is not _UNSET:
        changes["actor"] = actor
    if source is not None:
        changes["source"] = source
    if task is not None:
        changes["task"] = task
    if request is not _UNSET:
        changes["request"] = request
    if suppressed is not None:
        changes["suppressed"] = suppressed
    if new_batch or ctx.batch_id is None:
        changes["batch_id"] = uuid.uuid4()
    token = var.set(replace(ctx, **changes))
    try:
        yield
    finally:
        var.reset(token)


def suppressed() -> AbstractContextManager[None]:
    """Run a block without recording changes (e.g. when anonymising)."""
    return scope(suppressed=True, new_batch=False)


def _request_user(request: object) -> User | None:
    """Give the user of the request.

    Args:
        request: The request, if any.

    Returns:
        The user, None if the request is missing or anonymous.
    """
    user = getattr(request, "user", None)
    return user if user is not None and user.is_authenticated else None


def current_actor() -> Any:
    """The user who makes the change, or None for the system."""
    ctx = current()
    if ctx.actor is not _UNSET:
        return ctx.actor
    if ctx.request is not None:
        return _request_user(ctx.request)
    return None


def current_source() -> str:
    """Give where the current change comes from.

    Returns:
        The source of the scope if set, else "admin" or "api" for a request
        and "system" without one.
    """
    ctx = current()
    if ctx.source:
        return ctx.source
    request = ctx.request
    if request is not None:
        path = getattr(request, "path", "") or ""
        return "admin" if path.startswith("/admin/") else "api"
    return "system"


def current_batch() -> uuid.UUID:
    """Give the batch the current change belongs to.

    Returns:
        The id of the batch, a new one outside a scope.
    """
    return current().batch_id or uuid.uuid4()
