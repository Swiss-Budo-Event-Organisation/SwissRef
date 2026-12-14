from typing import Any

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.db.models import Model
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from rest_framework import serializers

from audit.models import LogEntry


def model_of(entry_type: ContentType | None) -> type[Model] | None:
    """Give the model of a content type.

    Args:
        entry_type: The content type, if any.

    Returns:
        The model, None without a content type.
    """
    return entry_type.model_class() if entry_type is not None else None


def _display(model: type[Model] | None, field_name: str | None, value: Any) -> Any:
    """A value as the reader sees it: choice labels are translated."""
    if isinstance(value, dict) and "repr" in value:
        return value["repr"] if value["repr"] is not None else str(value["pk"])
    if model is None or not field_name:
        return value
    try:
        field = model._meta.get_field(field_name)
    except Exception:
        return value
    if getattr(field, "choices", None):
        labels = dict(field.flatchoices)
        return str(labels.get(value, value))
    if isinstance(value, bool):
        return _("Yes") if value else _("No")
    return value


class LogEntrySerializer(serializers.ModelSerializer):
    action_display = serializers.CharField(source="get_action_display")
    source_display = serializers.CharField(source="get_source_display")
    target = serializers.SerializerMethodField()
    related = serializers.SerializerMethodField()
    actor = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()

    class Meta:
        model = LogEntry
        fields = [
            "id",
            "created",
            "action",
            "action_display",
            "target",
            "related",
            "actor",
            "source",
            "source_display",
            "task",
            "batch_id",
            "changes",
        ]

    def get_target(self, obj: LogEntry) -> dict:
        """Describe the target of the entry: type, label, id and name."""
        return {
            "type": _type_name(obj.target_type),
            "label": _type_label(obj.target_type),
            "id": obj.target_id,
            "repr": obj.target_repr,
        }

    def get_related(self, obj: LogEntry) -> dict | None:
        """Describe the related object of the entry, None without one."""
        if obj.related_type_id is None:
            return None
        return {"type": _type_name(obj.related_type), "id": obj.related_id}

    def get_actor(self, obj: LogEntry) -> dict | None:
        """Describe the user who made the change, None for the system."""
        if obj.actor_id is None and not obj.actor_repr:
            return None
        return {"id": obj.actor_id, "repr": obj.actor_repr}

    def get_changes(self, obj: LogEntry) -> list[dict]:
        """Give the changes with their values as the reader sees them.

        Args:
            obj: The entry.

        Returns:
            The changes, with the labels of choices translated.
        """
        model = model_of(obj.target_type)
        out = []
        for change in obj.changes:
            item = dict(change)
            if "old" in change or "new" in change:
                item["old"] = _display(model, change.get("field"), change.get("old"))
                item["new"] = _display(model, change.get("field"), change.get("new"))
            out.append(item)
        return out


def _type_label(ctype: ContentType) -> str:
    """The kind of object as the reader sees it, e.g. "Event"."""
    model = ctype.model_class()
    return str(capfirst(model._meta.verbose_name)) if model else ctype.model


def _type_name(ctype: ContentType) -> str:
    """Give the name of a content type as app_label.model.

    Args:
        ctype: The content type.

    Returns:
        The name.
    """
    return f"{ctype.app_label}.{ctype.model}"


def target_content_type(name: str) -> ContentType | None:
    """The content type for 'app_label.model', or None."""
    from django.contrib.contenttypes.models import ContentType

    try:
        app_label, model = name.lower().split(".", 1)
        apps.get_model(app_label, model)
        return ContentType.objects.get_by_natural_key(app_label, model)
    except (ValueError, LookupError, ContentType.DoesNotExist):
        return None
