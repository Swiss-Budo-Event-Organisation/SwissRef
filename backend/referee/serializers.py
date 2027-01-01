from __future__ import annotations

from typing import TYPE_CHECKING
from typing import Any

from django.db import transaction
from django.db.models import Model
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from competition.models import Competition
from competition.models import Event
from helper.serializers import public_address
from referee.models import Examination
from referee.models import Referee
from referee.models import RefereeLicense
from referee.permissions import can_edit_examination

if TYPE_CHECKING:
    from decimal import Decimal

    from competition.models import Grade
    from helper.models import Address


class ExamGradeMixin:
    """
    The grade of an examination, none by default: `grade` links an
    existing grade of the candidate. `grade_value` shows its number and
    `feedback_note` and `admin_note` the grade's notes, read only and only
    for those who may read them (see competition.grades).
    """

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check that the grade belongs to the candidate.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If the grade is of another referee.
        """
        attrs = super().validate(attrs)
        grade = attrs.get("grade")
        candidate = attrs.get("candidate", getattr(self.instance, "candidate", None))
        if grade is not None and candidate is not None:
            if grade.referee_id != candidate.pk:
                raise serializers.ValidationError(
                    {"grade": [_("The grade must belong to the candidate.")]}
                )
        return attrs

    def to_representation(self, instance: Model) -> dict[str, Any]:
        """Add the grade's value, and its notes for those who may see them.

        A deleted grade is hidden, but the link stays for a restore.

        Args:
            instance: The examination.

        Returns:
            The serialised examination.
        """
        from competition import grades

        data = super().to_representation(instance)
        grade = instance.grade
        if grade is None or grade.deleted:
            # A deleted grade is hidden, but the link stays for a restore.
            grade = None
            data["grade"] = None
        data["grade_value"] = (
            serializers.DecimalField(max_digits=4, decimal_places=2).to_representation(
                grade.grade
            )
            if grade is not None and grade.grade is not None
            else None
        )
        request = self.context.get("request")
        user = request.user if request is not None else None
        if grade is not None and grades.can_see_feedback_note(user, grade):
            data["feedback_note"] = grade.feedback_note
        if grade is not None and grades.can_see_admin_note(user, grade):
            data["admin_note"] = grade.admin_note
        return data


class ExaminationSerializer(ExamGradeMixin, serializers.ModelSerializer):
    """
    Records an examination. Instead of linking an existing `grade`, the
    form may hand over a `new_grade` (1 to 10) and notes, saved together
    with the examination. For an exam taken at an event they are the
    candidate's grade for that event, which takes their attendance: without
    it the answer is `attendance_required`, and `attended_competition` then
    records the day they attended.
    """

    new_grade = serializers.DecimalField(
        max_digits=4,
        decimal_places=2,
        min_value=1,
        max_value=10,
        required=False,
        allow_null=True,
        write_only=True,
    )
    new_feedback_note = serializers.CharField(
        required=False, allow_blank=True, write_only=True
    )
    new_admin_note = serializers.CharField(
        required=False, allow_blank=True, write_only=True
    )

    # The event the exam was taken at: its competition on the exam day (or
    # else its first) is linked, and its location's address is the exam's
    # unless one is given.
    event = serializers.PrimaryKeyRelatedField(
        queryset=Event.objects.exclude(status=Event.Status.DELETED),
        required=False,
        allow_null=True,
        write_only=True,
    )

    # The day to record as attended, if the candidate has no attendance yet.
    attended_competition = serializers.PrimaryKeyRelatedField(
        queryset=Competition.objects.all(), required=False, write_only=True
    )

    def validate_address(self, address: Address | None) -> Address | None:
        """Check that the address is public, not a referee's personal address.

        Args:
            address: The address.

        Returns:
            The address.
        """
        return public_address(address)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validate the examination as a whole.

        The candidate cannot change. An event stands for one of its competitions:
        the one on the day of the exam, else the first, and its location is the
        default address. Linking an existing grade and entering a new one are
        exclusive.

        Args:
            attrs: The validated fields.

        Returns:
            The fields, with `event` replaced by the competition.

        Raises:
            ValidationError: If the candidate changes, the competition belongs to
                another event, or both a grade and a new one are sent.
        """
        attrs = super().validate(attrs)
        if (
            self.instance is not None
            and attrs.get("candidate", self.instance.candidate)
            != self.instance.candidate
        ):
            raise serializers.ValidationError(
                {"candidate": [_("The candidate of an examination cannot change.")]}
            )
        sent_event = "event" in attrs
        event = attrs.pop("event", None)
        if sent_event and event is None and self.instance is not None:
            attrs.setdefault("competition", None)
        if event is not None:
            if attrs.get("competition") is None:
                competitions = list(event.competitions.order_by("start"))
                day = attrs.get("date", getattr(self.instance, "date", None))
                same_day = [
                    c for c in competitions if timezone.localdate(c.start) == day
                ]
                chosen = (same_day or competitions or [None])[0]
                attrs["competition"] = chosen
            elif attrs["competition"].event_id != event.pk:
                raise serializers.ValidationError(
                    {"event": [_("The competition belongs to another event.")]}
                )
            if attrs.get("address") is None:
                attrs["address"] = event.location.address
        wants_new = any(
            attrs.get(name) not in (None, "")
            for name in ("new_grade", "new_feedback_note", "new_admin_note")
        )
        if wants_new and attrs.get("grade") is not None:
            raise serializers.ValidationError(
                {"grade": [_("Link an existing grade or enter a new one, not both.")]}
            )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Examination:
        """Record an examination, with a new grade if one is sent.

        Args:
            validated_data: The validated fields, with the `new_*` fields of the
                grade.

        Returns:
            The new examination.
        """

        number = validated_data.pop("new_grade", None)
        feedback = validated_data.pop("new_feedback_note", "")
        admin = validated_data.pop("new_admin_note", "")
        day = validated_data.pop("attended_competition", None)
        with transaction.atomic():
            if number is not None or feedback or admin:
                validated_data["grade"] = self._save_new_grade(
                    validated_data["candidate"],
                    validated_data.get("competition"),
                    number,
                    feedback,
                    admin,
                    day,
                )
            return super().create(validated_data)

    def _save_new_grade(
        self,
        candidate: Referee,
        competition: Competition | None,
        number: Decimal | None,
        feedback: str,
        admin: str,
        day: Competition | None,
    ) -> Grade:
        """Save the grade sent with an exam that links none yet.

        At a competition it is the candidate's grade for the event: the one
        they have is changed by what was sent, as a referee gets only one.

        Args:
            candidate: The candidate.
            competition: The competition of the exam, None outside an event.
            number: The grade.
            feedback: The note to the candidate.
            admin: The administrative note.
            day: The day to record as attended, if there is no attendance.

        Returns:
            The grade.
        """
        from competition.attendance import ensure_attendance
        from competition.models import Grade

        user = self.context["request"].user
        event = competition.event if competition is not None else None
        grade = None
        if event is not None:
            grade = Grade.objects.filter(event=event, referee=candidate).first()
            if grade is None or (number is not None and number != grade.grade):
                ensure_attendance(event, candidate, user, day)
        if grade is None:
            return Grade.objects.create(
                referee=candidate,
                event=event,
                grade=number,
                feedback_note=feedback,
                admin_note=admin,
                entered_by=user,
            )
        if number is not None and number != grade.grade:
            grade.grade = number
            grade.entered_by = user
        grade.feedback_note = feedback or grade.feedback_note
        grade.admin_note = admin or grade.admin_note
        grade.save()
        return grade

    def update(
        self, instance: Examination, validated_data: dict[str, Any]
    ) -> Examination:
        """Change the examination.

        A new grade or notes change the grade it holds, also that of an event
        (the change log shows who did it), or create one if it has none.

        Args:
            instance: The examination.
            validated_data: The validated fields, with the `new_*` fields of the
                grade.

        Returns:
            The changed examination.
        """
        from competition.attendance import ensure_attendance

        day = validated_data.pop("attended_competition", None)
        sent = {
            name: validated_data.pop(name)
            for name in ("new_grade", "new_feedback_note", "new_admin_note")
            if name in validated_data
        }
        with transaction.atomic():
            grade = instance.grade
            if grade is not None and grade.deleted:
                grade = None
            if sent and "grade" not in validated_data:
                user = self.context["request"].user
                if grade is None:
                    if any(value not in (None, "") for value in sent.values()):
                        validated_data["grade"] = self._save_new_grade(
                            instance.candidate,
                            validated_data.get("competition", instance.competition),
                            sent.get("new_grade"),
                            sent.get("new_feedback_note", ""),
                            sent.get("new_admin_note", ""),
                            day,
                        )
                else:
                    if "new_grade" in sent and sent["new_grade"] != grade.grade:
                        if grade.event is not None and sent["new_grade"] is not None:
                            ensure_attendance(grade.event, grade.referee, user, day)
                        grade.grade = sent["new_grade"]
                        grade.entered_by = user
                    if "new_feedback_note" in sent:
                        grade.feedback_note = sent["new_feedback_note"]
                    if "new_admin_note" in sent:
                        grade.admin_note = sent["new_admin_note"]
                    grade.save()
            return super().update(instance, validated_data)

    class Meta:
        model = Examination
        fields = [
            "id",
            "candidate",
            "license",
            "chief_examiner",
            "date",
            "competition",
            "event",
            "address",
            "grade",
            "passed",
            "new_grade",
            "new_feedback_note",
            "new_admin_note",
            "attended_competition",
        ]


class ExaminationListSerializer(ExamGradeMixin, serializers.ModelSerializer):
    """
    An examination for the list and the detail view: who took it, who
    examined, where and the result, to read only.
    """

    candidate_name = serializers.CharField(source="candidate.name", read_only=True)
    license_name = serializers.CharField(source="license.name", read_only=True)
    chief_examiner_name = serializers.SerializerMethodField()
    event = serializers.SerializerMethodField()
    event_name = serializers.SerializerMethodField()

    def get_chief_examiner_name(self, exam: Examination) -> str | None:
        """Give the name of the chief examiner, None without one."""
        return exam.chief_examiner.name if exam.chief_examiner else None

    def get_event(self, exam: Examination) -> int | None:
        """Give the id of the competition's event, None without a competition."""
        return exam.competition.event_id if exam.competition else None

    def get_event_name(self, exam: Examination) -> str | None:
        """Give the name of the competition's event, None without a competition."""
        return str(exam.competition.event) if exam.competition else None

    class Meta:
        model = Examination
        fields = [
            "id",
            "candidate",
            "candidate_name",
            "license",
            "license_name",
            "chief_examiner",
            "chief_examiner_name",
            "date",
            "competition",
            "event",
            "event_name",
            "address",
            "grade",
            "passed",
            "created",
        ]
        read_only_fields = fields


class ExaminationDetailSerializer(ExaminationListSerializer):
    """The examination of the detail view, telling whether the user may change it."""

    can_edit = serializers.SerializerMethodField()

    def get_can_edit(self, exam: Examination) -> bool:
        """Tell whether the requesting user may change the examination."""
        request = self.context.get("request")
        return can_edit_examination(request.user if request else None, exam)

    class Meta(ExaminationListSerializer.Meta):
        fields = [*ExaminationListSerializer.Meta.fields, "can_edit"]
        read_only_fields = fields


class OwnExaminationSerializer(ExamGradeMixin, serializers.ModelSerializer):
    """
    An examination as its candidate sees it, with the grade's note to them
    but not its administrative note.
    """

    class Meta:
        model = Examination
        fields = [
            "id",
            "candidate",
            "license",
            "chief_examiner",
            "date",
            "address",
            "grade",
            "passed",
        ]
        read_only_fields = fields


class RefereeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Referee
        fields = [
            "id",
            "address",
            "dob",
            "iban",
            "phone",
            "mobile",
            "judomanager_id",
            "share_email",
            "share_phone",
            "share_mobile",
            "share_dob",
            "share_address",
        ]
        read_only_fields = ["id"]


class RefereeLicenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = RefereeLicense
        fields = ["id", "name", "parent"]


class RefereeOptionSerializer(serializers.ModelSerializer):
    """
    Just enough of a referee to pick them in a form.
    """

    name = serializers.CharField(read_only=True)

    class Meta:
        model = Referee
        fields = ["id", "user", "name"]
