"""Recording changes of audited models, in the transaction of the change."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING
from typing import Any

from django.db.models import Field
from django.db.models import Model
from django.db.models.signals import m2m_changed
from django.db.models.signals import post_delete
from django.db.models.signals import post_save
from django.db.models.signals import pre_delete
from django.db.models.signals import pre_save
from django.utils.text import capfirst

from audit import context
from audit import registry
from audit.models import LogEntry
from audit.values import resolve
from audit.values import same
from audit.values import serialise

if TYPE_CHECKING:
    from audit.registry import Config

logger = logging.getLogger(__name__)


def connect() -> None:
    """Connect the signal handlers of the audit log."""
    pre_save.connect(on_pre_save, dispatch_uid="audit_pre_save")
    post_save.connect(on_post_save, dispatch_uid="audit_post_save")
    pre_delete.connect(on_pre_delete, dispatch_uid="audit_pre_delete")
    post_delete.connect(on_post_delete, dispatch_uid="audit_post_delete")
    m2m_changed.connect(on_m2m_changed, dispatch_uid="audit_m2m_changed")


def _fields(
    config: Config, instance: Model, only: Iterable[str] | None = None
) -> list[Field]:
    """The audited fields that are loaded (and named in `only`, if given)."""
    deferred = instance.get_deferred_fields()
    fields = []
    for name in config.field_names():
        f = instance._meta.get_field(name)
        if f.attname in deferred:
            continue
        if only is not None and name not in only and f.attname not in only:
            continue
        fields.append(f)
    return fields


def snapshot(
    config: Config,
    instance: Model,
    only: Iterable[str] | None = None,
    lazy: bool = False,
) -> dict:
    """The audited values of an instance: {field name: JSON value}.

    With `lazy` the names of foreign keys that would take a query are left
    out, and `diff` adds them for the fields that changed.
    """
    return {
        f.name: serialise(f, getattr(instance, f.attname), instance, lazy)
        for f in _fields(config, instance, only)
    }


def stored_snapshot(
    config: Config, instance: Model, names: Iterable[str]
) -> dict | None:
    """The values in the database now, for the given field names."""
    fields = [instance._meta.get_field(n) for n in names]
    row = (
        type(instance)
        ._base_manager.filter(pk=instance.pk)
        .values(*[f.attname for f in fields])
        .first()
    )
    if row is None:
        return None
    return {f.name: serialise(f, row[f.attname], lazy=True) for f in fields}


def diff(config: Config, instance: Model, old: dict, new: dict) -> list[dict]:
    """List the fields that changed.

    Args:
        config: The configuration of the model.
        instance: The instance.
        old: The values before.
        new: The values after.

    Returns:
        One change for each field that differs, with its label and values.
    """
    changes = []
    for name, value in new.items():
        before = old.get(name)
        if same(before, value):
            continue
        f = instance._meta.get_field(name)
        before, value = resolve(f, before), resolve(f, value)
        changes.append(
            {
                "field": name,
                "label": str(capfirst(f.verbose_name)),
                "old": before,
                "new": value,
            }
        )
    return changes


def related_of(config: Config, instance: Model) -> Model | None:
    """Find the object the entry also belongs to.

    Args:
        config: The configuration of the model.
        instance: The instance.

    Returns:
        The related object, None if there is none or it cannot be found.
    """
    related = config.related
    if related is None:
        return None
    try:
        if callable(related):
            return related(instance)
        target = instance
        for part in related.split("."):
            target = getattr(target, part)
            if target is None:
                return None
        return target
    except Exception:
        return None


def build_entry(
    instance: Model,
    action: str,
    changes: list[dict],
    config: Config | None = None,
    target_repr: str | None = None,
) -> LogEntry | None:
    """Make the entry for the instance, without saving it.

    Args:
        instance: The instance the entry is about.
        action: What happened to it.
        changes: The changed fields.
        config: The configuration of the model, found if left out.
        target_repr: The description of the instance, `str(instance)` if left
            out.

    Returns:
        The unsaved entry, None while logging is suppressed.
    """
    from django.contrib.contenttypes.models import ContentType

    ctx = context.current()
    if ctx.suppressed:
        return None
    config = config or registry.get(type(instance))
    actor = context.current_actor()
    related = related_of(config, instance) if config else None
    get_for = ContentType.objects.get_for_model
    return LogEntry(
        action=action,
        target_type=get_for(instance, for_concrete_model=True),
        target_id=str(instance.pk),
        target_repr=str(instance) if target_repr is None else target_repr,
        related_type=get_for(related) if related is not None else None,
        related_id=str(related.pk) if related is not None else "",
        actor=actor,
        actor_repr=str(actor) if actor is not None else "",
        source=context.current_source(),
        task=ctx.task,
        changes=changes,
        batch_id=context.current_batch(),
    )


def write(
    instance: Model,
    action: str,
    changes: list[dict],
    config: Config | None = None,
    target_repr: str | None = None,
) -> LogEntry | None:
    """Write an entry for the instance, as part of the current transaction."""
    entry = build_entry(instance, action, changes, config, target_repr)
    if entry is None:
        return None
    entry.save(force_insert=True)
    return entry


def write_many(entries: Iterable[LogEntry | None]) -> list[LogEntry]:
    """Write the entries made by `build_entry` with one query.

    Args:
        entries: The entries, those that are None (suppressed) are skipped.

    Returns:
        The written entries.
    """
    return LogEntry.objects.bulk_create([e for e in entries if e is not None])


def on_pre_save(
    sender: type[Model],
    instance: Model,
    raw: bool = False,
    update_fields: Iterable[str] | None = None,
    **kwargs: Any,
) -> None:
    """Remember the stored values before an instance is saved.

    Args:
        sender: The model.
        instance: The instance about to be saved.
        raw: Whether it is loaded from a fixture.
        update_fields: The fields to save, if limited.
        **kwargs: Other arguments of the signal.
    """
    config = registry.get(sender)
    if config is None or raw or context.current().suppressed:
        return
    instance._audit_old = None
    if instance._state.adding or instance.pk is None:
        return
    names = [f.name for f in _fields(config, instance, update_fields)]
    instance._audit_old = stored_snapshot(config, instance, names) if names else {}


def on_post_save(
    sender: type[Model],
    instance: Model,
    created: bool,
    raw: bool = False,
    update_fields: Iterable[str] | None = None,
    **kwargs: Any,
) -> None:
    """Log the creation or the change of an instance.

    Nothing is logged if no logged field changed.

    Args:
        sender: The model.
        instance: The saved instance.
        created: Whether it was just created.
        raw: Whether it is loaded from a fixture.
        update_fields: The fields saved, if limited.
        **kwargs: Other arguments of the signal.
    """
    config = registry.get(sender)
    if config is None or raw or context.current().suppressed:
        return
    new = snapshot(config, instance, update_fields, lazy=True)
    if created:
        old = {}
        changes = diff(
            config, instance, old, {k: v for k, v in new.items() if v not in (None, "")}
        )
        action = LogEntry.Action.CREATED
    else:
        old = getattr(instance, "_audit_old", None) or {}
        changes = diff(config, instance, old, new)
        if not changes:
            return
        action = LogEntry.Action.UPDATED
    if config.action is not None:
        action = config.action(old, new, created) or action
    write(instance, action, changes, config)


def on_pre_delete(sender: type[Model], instance: Model, **kwargs: Any) -> None:
    """Purge the log of objects whose log goes with them before they are deleted.

    It happens while the entries they made still name them (the foreign key
    is cleared by the delete).

    Args:
        sender: The model of the deleted object.
        instance: The object about to be deleted.
        **kwargs: Other arguments of the signal.
    """
    config = registry.get(sender)
    if config is None or not config.purge_on_delete:
        return
    from audit.anonymise import purge

    purge(instance)


def on_post_delete(sender: type[Model], instance: Model, **kwargs: Any) -> None:
    """Log the deletion of an instance, unless its log goes with it.

    Args:
        sender: The model.
        instance: The deleted instance.
        **kwargs: Other arguments of the signal.
    """
    config = registry.get(sender)
    if config is None or context.current().suppressed:
        return
    if config.purge_on_delete:
        return
    old = snapshot(config, instance, lazy=True)
    changes = diff(config, instance, old, {k: None for k in old})
    write(instance, LogEntry.Action.DELETED, changes, config)


def on_m2m_changed(
    sender: type[Model],
    instance: Model,
    action: str,
    reverse: bool,
    model: type[Model],
    pk_set: set[int] | None,
    **kwargs: Any,
) -> None:
    """Log the members a many-to-many field gained or lost.

    Args:
        sender: The through model.
        instance: The object whose field changed.
        action: The kind of change, as the signal gives it.
        reverse: Whether the change was made from the other side. Those are
            not logged.
        model: The model of the added or removed objects.
        pk_set: The ids added or removed.
        **kwargs: Other arguments of the signal.
    """
    if reverse:
        return
    config = registry.get(type(instance))
    if config is None or context.current().suppressed:
        return
    field = next(
        (
            f
            for f in instance._meta.many_to_many
            if f.remote_field.through is sender and f.name in config.m2m
        ),
        None,
    )
    if field is None:
        return
    if action == "pre_clear":
        instance._audit_cleared = [str(o) for o in getattr(instance, field.name).all()]
        return
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    if action == "post_clear":
        names, key = getattr(instance, "_audit_cleared", []), "removed"
    else:
        names = [str(o) for o in model._base_manager.filter(pk__in=pk_set)]
        key = "added" if action == "post_add" else "removed"
    if not names:
        return
    change = {
        "field": field.name,
        "label": str(capfirst(field.verbose_name)),
        "added": [],
        "removed": [],
    }
    change[key] = names
    write(instance, LogEntry.Action.UPDATED, [change], config)
