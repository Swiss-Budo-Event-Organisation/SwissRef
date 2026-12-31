"""
Which models are logged, and which of their fields.

    @audit.audited(exclude=["notes"], related="competition")
    class Invitation(models.Model): ...

    audit.register(User, exclude=["password"])  # a model of another app

`related` names the parent whose detail page shows the entry as well: an
attribute (dotted for a path) or a function of the instance.
"""

from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass
from dataclasses import field
from typing import Any

from django.db.models import Model

# Never logged, whatever the model says.
ALWAYS_EXCLUDED = {"modified", "last_login"}
EXCLUDED_PARTS = ("password", "token", "secret")


@dataclass
class Config:
    model: type
    fields: tuple | None = None
    exclude: frozenset = frozenset()
    related: object = None
    m2m: tuple = ()
    action: object = None  # function (old, new, created) -> action or None
    # Deleting an object removes its log instead of adding an entry.
    purge_on_delete: bool = False
    labels: dict = field(default_factory=dict)
    # Fields that are logged although they are not editable.
    include: frozenset = frozenset()

    def field_names(self) -> list[str]:
        """The concrete fields of the model that are logged (by name)."""
        names = []
        for f in self.model._meta.concrete_fields:
            if f.primary_key:
                continue
            if not f.editable and f.name not in (*(self.fields or ()), *self.include):
                continue
            if self.fields is not None and f.name not in self.fields:
                continue
            if f.name in self.exclude or f.name in ALWAYS_EXCLUDED:
                continue
            if any(part in f.name for part in EXCLUDED_PARTS):
                continue
            names.append(f.name)
        return names


_registry: dict[type, Config] = {}


def register(
    model: type[Model],
    *,
    fields: Iterable[str] | None = None,
    exclude: Iterable[str] = (),
    related: str | Callable | None = None,
    m2m: Iterable[str] = (),
    action: Callable | None = None,
    purge_on_delete: bool = False,
    include: Iterable[str] = (),
) -> type[Model]:
    """Register a model with the audit log.

    Args:
        model: The model to log.
        fields: The names of the fields to log. Defaults to all editable ones.
        exclude: The names of fields to leave out.
        related: The object the entries belong to as well: a dotted path of
            attributes, or a function of the instance.
        m2m: The names of many-to-many fields to log.
        action: Function that classifies a change as an action of its own,
            e.g. audit.actions.status.
        purge_on_delete: Whether the log goes with the object when it is
            deleted.
        include: The names of fields that are not editable to log as well.

    Returns:
        The model, so that it works as a decorator.
    """
    config = Config(
        model=model,
        fields=tuple(fields) if fields is not None else None,
        exclude=frozenset(exclude),
        related=related,
        m2m=tuple(m2m),
        action=action,
        purge_on_delete=purge_on_delete,
        include=frozenset(include),
    )
    _registry[model._meta.concrete_model] = config
    return model


def audited(**options: Any) -> Callable[[type[Model]], type[Model]]:
    """Make a decorator that registers a model.

    Args:
        **options: The arguments of register.

    Returns:
        The decorator.
    """

    def decorator(model: type[Model]) -> type[Model]:
        return register(model, **options)

    return decorator


def get(model: type[Model]) -> Config | None:
    """Look up the configuration of a model.

    Args:
        model: The model.

    Returns:
        Its configuration, None if it is not registered.
    """
    return _registry.get(model._meta.concrete_model)


def is_audited(model: type[Model]) -> bool:
    """Tell whether the model is registered.

    Args:
        model: The model.

    Returns:
        True if it is logged.
    """
    return get(model) is not None


def clear() -> None:
    """For tests."""
    _registry.clear()
