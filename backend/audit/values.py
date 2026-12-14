"""Turning field values into what the log stores (JSON)."""

import datetime
import decimal
import enum
import uuid
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Field


def serialise(field: Field, value: Any, instance: Any = None) -> Any:
    """The value of a field as JSON. Foreign keys keep the key and a name.

    Args:
        field: The field.
        value: Its value.
        instance: The object the value is from. A related object it has loaded
            already names the key without another query.
    """
    if value is None:
        return None
    if field.is_relation and field.many_to_one:
        if instance is not None and field.is_cached(instance):
            target = field.get_cached_value(instance)
            if target is not None and target.pk == value:
                return {"pk": value, "repr": str(target)}
        return {"pk": value, "repr": _repr_of(field, value)}
    if getattr(field, "decimal_places", None) is not None:
        # 9, 9.0 and 9.00 are the same value, however it was entered.
        return f"{field.to_python(value):.{field.decimal_places}f}"
    return plain(value)


def plain(value: Any) -> Any:
    """Turn a value into one that can be stored as JSON.

    Args:
        value: The value.

    Returns:
        The value itself for plain types, text for the others.
    """
    if isinstance(value, bool | int | float | str):
        return value.value if isinstance(value, enum.Enum) else value
    if isinstance(value, decimal.Decimal | uuid.UUID):
        return str(value)
    if isinstance(value, datetime.datetime | datetime.date | datetime.time):
        return value.isoformat()
    if isinstance(value, datetime.timedelta):
        return str(value)
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    return str(value)


def _repr_of(field: Field, pk: int) -> str | None:
    """Describe the object a foreign key points to.

    Args:
        field: The foreign key.
        pk: The key.

    Returns:
        The name of the object, None if it does not exist.
    """
    try:
        target = field.related_model._base_manager.filter(pk=pk).first()
    except (ObjectDoesNotExist, ValueError):
        target = None
    return str(target) if target is not None else None
