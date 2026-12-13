"""
Which models are logged, and which of their fields.

    @audit.audited(exclude=["notes"], related="competition")
    class Invitation(models.Model): ...

    audit.register(User, exclude=["password"])  # a model of another app

`related` names the parent whose detail page shows the entry as well: an
attribute (dotted for a path) or a function of the instance.
"""

from dataclasses import dataclass
from dataclasses import field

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

    def field_names(self) -> list[str]:
        """The concrete fields of the model that are logged (by name)."""
        names = []
        for f in self.model._meta.concrete_fields:
            if f.primary_key:
                continue
            if not f.editable and f.name not in (self.fields or ()):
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
    model,
    *,
    fields=None,
    exclude=(),
    related=None,
    m2m=(),
    action=None,
    purge_on_delete=False,
):
    config = Config(
        model=model,
        fields=tuple(fields) if fields is not None else None,
        exclude=frozenset(exclude),
        related=related,
        m2m=tuple(m2m),
        action=action,
        purge_on_delete=purge_on_delete,
    )
    _registry[model._meta.concrete_model] = config
    return model


def audited(**options):
    def decorator(model):
        return register(model, **options)

    return decorator


def get(model) -> Config | None:
    return _registry.get(model._meta.concrete_model)


def is_audited(model) -> bool:
    return get(model) is not None


def clear() -> None:
    """For tests."""
    _registry.clear()
