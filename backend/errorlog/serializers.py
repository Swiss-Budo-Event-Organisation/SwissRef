from rest_framework import serializers

from errorlog.models import ErrorLog

SUMMARY_LENGTH = 200


class ErrorLogSerializer(serializers.ModelSerializer):
    """What the list shows: no payload and no stack."""

    summary = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()
    read_by = serializers.SerializerMethodField()

    class Meta:
        model = ErrorLog
        fields = [
            "id",
            "occurred_at",
            "method",
            "endpoint",
            "error_type",
            "summary",
            "user",
            "read_at",
            "read_by",
        ]

    def get_summary(self, obj: ErrorLog) -> str:
        """Give the start of the error's message."""
        text = " ".join(obj.message.split())
        return text if len(text) <= SUMMARY_LENGTH else text[:SUMMARY_LENGTH] + "…"

    def get_user(self, obj: ErrorLog) -> dict | None:
        """Describe the user who made the call, None without one."""
        if obj.user_id is None and not obj.user_repr:
            return None
        return {"id": obj.user_id, "repr": obj.user_repr}

    def get_read_by(self, obj: ErrorLog) -> dict | None:
        """Describe who marked the error as read, None while unread."""
        if obj.read_at is None:
            return None
        return {"id": obj.read_by_id, "repr": obj.read_by_repr}


class ErrorLogDetailSerializer(ErrorLogSerializer):
    """The full entry, with message, payload and stack."""

    class Meta(ErrorLogSerializer.Meta):
        fields = [*ErrorLogSerializer.Meta.fields, "message", "payload", "error_stack"]
