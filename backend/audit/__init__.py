"""
An audit log of changes to chosen models (issue 141).

    audit.register(Model, exclude=[...], related="parent")  # or @audit.audited()
    with audit.scope(actor=user, source="system"): ...       # scripts
    audit.bulk_update(queryset, field=value)                 # instead of update()
    audit.purge(user)                                        # when anonymising

Importing this package loads no models; the functions that need them import
them when called.
"""

from audit.context import scope
from audit.context import suppressed
from audit.registry import audited
from audit.registry import register

__all__ = [
    "audited",
    "bulk_create",
    "bulk_update",
    "purge",
    "record_anonymised",
    "register",
    "scope",
    "suppressed",
]


def bulk_update(queryset, **changes):
    from audit import bulk

    return bulk.bulk_update(queryset, **changes)


def bulk_create(model, objs, **kwargs):
    from audit import bulk

    return bulk.bulk_create(model, objs, **kwargs)


def purge(*objects):
    from audit import anonymise as module

    return module.purge(*objects)


def record_anonymised(obj, how=""):
    from audit import anonymise as module

    return module.record_anonymised(obj, how)
