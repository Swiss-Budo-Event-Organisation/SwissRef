"""The representation of contest feedback (see competition.feedback)."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from accounts.users import display_name
from competition import feedback
from competition.models import Competition
from competition.models import ContestFeedback
from competition.models import Event


class ContestFeedbackSerializer(serializers.ModelSerializer):
    """
    A contest feedback entry. The competition cannot change afterwards;
    `client_id` is chosen by the client when it creates the entry.
    """

    competition = serializers.PrimaryKeyRelatedField(
        queryset=Competition.objects.exclude(
            event__status=Event.Status.DELETED
        ).select_related("event")
    )
    client_id = serializers.UUIDField(required=False)
    referee_name = serializers.CharField(source="referee.name", read_only=True)
    author_name = serializers.SerializerMethodField()
    event = serializers.IntegerField(source="competition.event_id", read_only=True)
    event_name = serializers.CharField(source="competition.event.name", read_only=True)
    event_start = serializers.DateTimeField(
        source="competition.event.start", read_only=True
    )
    can_edit = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = ContestFeedback
        fields = [
            "id",
            "client_id",
            "competition",
            "event",
            "event_name",
            "event_start",
            "referee",
            "referee_name",
            "author_name",
            "mat",
            "contest_number",
            "contest_label",
            "jm_contest_id",
            *ContestFeedback.RATINGS,
            "comment",
            "created",
            "modified",
            "can_edit",
            "can_delete",
        ]
        read_only_fields = ["created", "modified"]

    def get_author_name(self, entry: ContestFeedback) -> str | None:
        """Give the name of the author, None if the account is gone."""
        return display_name(entry.author) if entry.author else None

    def get_can_edit(self, entry: ContestFeedback) -> bool:
        """Tell whether the requesting user may change the entry."""
        return feedback.can_change_feedback(self.context["request"].user, entry)

    def get_can_delete(self, entry: ContestFeedback) -> bool:
        """Tell whether the requesting user may delete the entry."""
        user = self.context["request"].user
        return user.has_perm("competition.delete_contestfeedback")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the entry as a whole.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If the competition changes or has not begun, the
                referee can't get feedback there, or nothing is rated or written.
        """
        user = self.context["request"].user
        entry = self.instance
        competition = attrs.get("competition", getattr(entry, "competition", None))
        if entry is not None:
            if competition != entry.competition:
                raise serializers.ValidationError(
                    {"competition": [_("The competition cannot change.")]}
                )
            attrs.pop("client_id", None)
        elif not feedback.has_begun(competition):
            raise serializers.ValidationError(
                {"competition": [_("This day has not started yet.")]}
            )
        referee = attrs.get("referee")
        if referee is not None and (entry is None or referee != entry.referee):
            allowed = feedback.assessable_referees(competition, user)
            if not allowed.filter(pk=referee.pk).exists():
                raise serializers.ValidationError(
                    {"referee": [_("You can't give feedback on this referee here.")]}
                )

        def value(name: str) -> Any:
            return attrs.get(name, getattr(entry, name, None))

        rated = any(value(name) is not None for name in ContestFeedback.RATINGS)
        if not rated and not value("comment"):
            raise serializers.ValidationError(
                _("Rate at least one criterion or write a comment.")
            )
        return attrs
