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


@transaction.atomic(savepoint=False)
def bulk_update(
    queryset: QuerySet, select_related: Iterable[str] = (), **changes: Any
) -> int:
    """`queryset.update(**changes)`, with an entry for each changed object.

    The entries are written with one query, however many objects change.

    Args:
        queryset: The objects to change.
        select_related: The relations to load with the objects, which the
            description and the related object of the entries use.
        **changes: The new values of the fields.

    Returns:
        The number of changed objects.
    """
    config = registry.get(queryset.model)
    if config is None or context.current().suppressed:
        return queryset.update(**changes)
    objects = list(queryset.select_related(*select_related))
    before = {obj.pk: signals.snapshot(config, obj, lazy=True) for obj in objects}
    count = queryset.model._base_manager.filter(pk__in=[o.pk for o in objects]).update(
        **changes
    )
    if any(hasattr(value, "resolve_expression") for value in changes.values()):
        # The new values are computed by the database.
        changed = queryset.model._base_manager.select_related(*select_related)
        objects = list(changed.filter(pk__in=before))
    else:
        for obj in objects:
            for name, value in changes.items():
                setattr(obj, name, value)
    entries = []
    for obj in objects:
        new = signals.snapshot(config, obj, lazy=True)
        old = before[obj.pk]
        diffs = signals.diff(config, obj, old, new)
        if not diffs:
            continue
        action = LogEntry.Action.UPDATED
        if config.action is not None:
            action = config.action(old, new, False) or action
        entries.append(signals.build_entry(obj, action, diffs, config))
    signals.write_many(entries)
    return count


@transaction.atomic(savepoint=False)
def bulk_create(model: type[Model], objs: Iterable[Model], **kwargs: Any) -> list:
    """`model.objects.bulk_create(objs)`, with an entry for each object."""
    created = model._base_manager.bulk_create(objs, **kwargs)
    config = registry.get(model)
    if config is None or context.current().suppressed:
        return created
    entries = []
    for obj in created:
        new = signals.snapshot(config, obj, lazy=True)
        diffs = signals.diff(
            config, obj, {}, {k: v for k, v in new.items() if v not in (None, "")}
        )
        action = LogEntry.Action.CREATED
        if config.action is not None:
            action = config.action({}, new, True) or action
        entries.append(signals.build_entry(obj, action, diffs, config))
    signals.write_many(entries)
    return created


@transaction.atomic(savepoint=False)
def bulk_save(objs: Iterable[Model], fields: Iterable[str]) -> int:
    """`Model.objects.bulk_update(objs, fields)`, with an entry for each change.

    Objects of one model whose values were changed in memory are saved with
    one query, and the entries are written with one more.

    Args:
        objs: The objects, with the new values.
        fields: The names of the fields to save.

    Returns:
        The number of objects saved.
    """
    objs = list(objs)
    fields = list(fields)
    if not objs:
        return 0
    model = type(objs[0])
    config = registry.get(model)
    logged = config is not None and not context.current().suppressed
    before = {}
    if logged:
        before = {
            obj.pk: signals.snapshot(config, obj, fields, lazy=True)
            for obj in model._base_manager.filter(pk__in=[o.pk for o in objs])
        }
    count = model._base_manager.bulk_update(objs, fields)
    if not logged:
        return count
    entries = []
    for obj in objs:
        new = signals.snapshot(config, obj, fields, lazy=True)
        old = before.get(obj.pk, {})
        diffs = signals.diff(config, obj, old, new)
        if not diffs:
            continue
        action = LogEntry.Action.UPDATED
        if config.action is not None:
            action = config.action(old, new, False) or action
        entries.append(signals.build_entry(obj, action, diffs, config))
    signals.write_many(entries)
    return count


@transaction.atomic(savepoint=False)
def bulk_delete(queryset: QuerySet, select_related: Iterable[str] = ()) -> int:
    """`queryset.delete()`, with an entry for each deleted object.

    Models that nothing else points to are deleted with one query and their
    entries written with one more. Those with related objects, or whose log
    goes with them, are deleted one by one, as `Model.delete()` does.

    Args:
        queryset: The objects to delete.
        select_related: The relations to load with the objects, which the
            description and the related object of the entries use.

    Returns:
        The number of deleted objects.
    """
    model = queryset.model
    objects = list(queryset.select_related(*select_related))
    if not objects:
        return 0
    config = registry.get(model)
    alone = not model._meta.related_objects and not model._meta.many_to_many
    if not alone or (config is not None and config.purge_on_delete):
        for obj in objects:
            obj.delete()
        return len(objects)
    entries = []
    if config is not None and not context.current().suppressed:
        for obj in objects:
            old = signals.snapshot(config, obj, lazy=True)
            diffs = signals.diff(config, obj, old, {k: None for k in old})
            entries.append(
                signals.build_entry(obj, LogEntry.Action.DELETED, diffs, config)
            )
    model._base_manager.filter(pk__in=[o.pk for o in objects])._raw_delete(queryset.db)
    signals.write_many(entries)
    return len(objects)
