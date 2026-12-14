"""
Changes that skip the signals, logged by hand.

`queryset.update()` and `bulk_create()` send no signals; use these instead
on audited models. They write one entry per object.
"""

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.db.models import Model
from django.db.models import QuerySet

from audit import context
from audit import registry
from audit import signals
from audit.models import LogEntry


@transaction.atomic
def bulk_update(queryset: QuerySet, **changes: Any) -> int:
    """`queryset.update(**changes)`, with an entry for each changed object."""
    config = registry.get(queryset.model)
    if config is None or context.current().suppressed:
        return queryset.update(**changes)
    objects = list(queryset.select_related(None))
    before = {obj.pk: signals.snapshot(config, obj) for obj in objects}
    count = queryset.model._base_manager.filter(pk__in=[o.pk for o in objects]).update(
        **changes
    )
    for obj in queryset.model._base_manager.filter(pk__in=before):
        new = signals.snapshot(config, obj)
        old = before[obj.pk]
        diffs = signals.diff(config, obj, old, new)
        if not diffs:
            continue
        action = LogEntry.Action.UPDATED
        if config.action is not None:
            action = config.action(old, new, False) or action
        signals.write(obj, action, diffs, config)
    return count


@transaction.atomic
def bulk_create(model: type[Model], objs: Iterable[Model], **kwargs: Any) -> list:
    """`model.objects.bulk_create(objs)`, with an entry for each object."""
    created = model._base_manager.bulk_create(objs, **kwargs)
    config = registry.get(model)
    if config is None or context.current().suppressed:
        return created
    for obj in created:
        new = signals.snapshot(config, obj)
        diffs = signals.diff(
            config, obj, {}, {k: v for k, v in new.items() if v not in (None, "")}
        )
        action = LogEntry.Action.CREATED
        if config.action is not None:
            action = config.action({}, new, True) or action
        signals.write(obj, action, diffs, config)
    return created
