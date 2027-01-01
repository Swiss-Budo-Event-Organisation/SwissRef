from collections.abc import Iterable
from datetime import datetime
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Exists
from django.db.models import Model
from django.db.models import OuterRef
from django.db.models import Prefetch
from django.db.models import Q
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from accounts.users import display_name
from competition import accommodation as accommodation_requests
from competition import attendance
from competition import expenses
from competition import feedback
from competition import grades
from competition.applications import ApplyBlocks
from competition.assignment import MAX_GRID_COMPETITIONS
from competition.backends import can_view_applications
from competition.backends import event_categories
from competition.backends import has_event_perm
from competition.backends import is_category_viewer
from competition.backends import viewed_competitions
from competition.backends import with_category_roles
from competition.conflicts import InvitationConflicts
from competition.conflicts import overlapping_appointments
from competition.invitations import current_invitation
from competition.invitations import locked_referees
from competition.invitations import observer_referees
from competition.invitations import with_head_referee_user
from competition.mailing import MAX_RECIPIENTS
from competition.mailing import addresses
from competition.mailing import mailable_users
from competition.models import MAX_TRAVEL_GROUPS
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import Event
from competition.models import Grade
from competition.models import Invitation
from competition.models import InvitedReferee
from competition.permissions import can_invite
from helper.models import Address
from helper.models import Location
from helper.serializers import AddressSerializer
from helper.serializers import LocationSerializer
from helper.serializers import NewLocationSerializer
from referee.models import Referee
from referee.models import RefereeLicense

MAX_FORWARD_EMAILS = 20


class OfferSerializer(serializers.ModelSerializer):
    """An accommodation offered at an event, with its address."""

    address = AddressSerializer(read_only=True)
    type_display = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = Accommodation
        fields = ["id", "name", "start", "end", "type", "type_display", "info"]
        fields += ["address"]
        read_only_fields = fields


class NestedAccommodationSerializer(serializers.ModelSerializer):
    """
    An accommodation saved together with its event (see EventFormSerializer).
    Existing ones carry their `id`; ones without are new. The address is
    always entered with it.
    """

    id = serializers.IntegerField(required=False, allow_null=True)
    address = AddressSerializer()

    class Meta:
        model = Accommodation
        fields = ["id", "name", "start", "end", "type", "info", "address"]
        extra_kwargs = {"info": {"required": False, "allow_blank": True}}

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check that the stay does not end before it starts.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If the latest check-out is before the earliest
                check-in.
        """
        attrs = super().validate(attrs)
        start, end = attrs.get("start"), attrs.get("end")
        if start is not None and end is not None and end < start:
            raise serializers.ValidationError(
                {"end": _("The latest check-out must be after the earliest check-in.")}
            )
        return attrs


class AccommodationRequestSerializer(serializers.ModelSerializer):
    """
    A referee's accommodation request for an event: one of the offers, or
    none (`accommodation` null). `can_edit` tells whether the referee may
    still change it (see competition.accommodation).
    """

    accommodation = serializers.PrimaryKeyRelatedField(
        queryset=Accommodation.objects.all(), allow_null=True
    )
    accommodation_name = serializers.CharField(
        source="accommodation.name", read_only=True, default=None
    )
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = AccommodationRequest
        fields = [
            "id",
            "event",
            "accommodation",
            "accommodation_name",
            "arrival",
            "departure",
            "remark",
            "can_edit",
        ]
        read_only_fields = ["event"]
        extra_kwargs = {"remark": {"required": False, "allow_blank": True}}

    def get_can_edit(self, request: HttpRequest) -> bool:
        """Tell whether the request can still be changed."""
        return not accommodation_requests.is_locked(request)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the request against the event's offers.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.
        """
        attrs = super().validate(attrs)
        event = self.instance.event if self.instance else self.context.get("event")
        if event is not None:
            check_request(event, attrs, self.instance)
        return attrs


def check_request(
    event: Event,
    attrs: dict[str, Any],
    instance: Model | None = None,
    field: str | None = None,
) -> None:
    """Check an accommodation request (see competition.accommodation).

    Args:
        event: The event.
        attrs: The request's fields, or the request itself.
        instance: The saved request, if it is changed.
        field: The field to put the errors under when the request is nested in
            another form.

    Raises:
        ValidationError: With the errors of the request.
    """

    def value(name: str) -> Any:
        return attrs.get(name, getattr(instance, name, None))

    errors = accommodation_requests.request_errors(
        event, value("accommodation"), value("arrival"), value("departure")
    )
    if errors:
        raise serializers.ValidationError({field: errors} if field else errors)


class RequestSummarySerializer(serializers.ModelSerializer):
    """An accommodation request as the invitation page lists it."""

    accommodation_name = serializers.CharField(
        source="accommodation.name", read_only=True, default=None
    )

    class Meta:
        model = AccommodationRequest
        fields = ["id", "accommodation", "accommodation_name", "arrival"]
        fields += ["departure", "remark"]
        read_only_fields = fields


class BookingRequestSerializer(RequestSummarySerializer):
    """A request on the booking list of an event (see competition.accommodation)."""

    name = serializers.CharField(source="referee.name", read_only=True)
    type_display = serializers.CharField(
        source="accommodation.get_type_display", read_only=True
    )

    class Meta(RequestSummarySerializer.Meta):
        fields = [*RequestSummarySerializer.Meta.fields, "referee", "name"]
        fields += ["type_display"]
        read_only_fields = fields


class ForwardRequestsSerializer(serializers.Serializer):
    """
    The recipients of the booking list: users, e-mail addresses or both,
    and an optional message.
    """

    users = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        many=True,
        required=False,
        default=list,
    )
    emails = serializers.ListField(
        child=serializers.EmailField(),
        required=False,
        default=list,
        max_length=MAX_FORWARD_EMAILS,
    )
    message = serializers.CharField(allow_blank=True, required=False, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check that there is at least one recipient.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If no user and no address is given.
        """
        attrs = super().validate(attrs)
        if not attrs["users"] and not attrs["emails"]:
            raise serializers.ValidationError(
                {"users": [_("Choose at least one recipient.")]}
            )
        return attrs


class MailSerializer(serializers.Serializer):
    """
    An e-mail to users and further addresses: the recipients, subject and
    text. The users must be ones an e-mail may go to (see
    competition.mailing.mailable_users).
    """

    subject = serializers.CharField(max_length=150)
    body = serializers.CharField(max_length=20000)
    users = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, required=False, default=list
    )
    emails = serializers.ListField(
        child=serializers.EmailField(),
        required=False,
        default=list,
        max_length=MAX_RECIPIENTS,
    )

    def validate_subject(self, subject: str) -> str:
        """Check that the subject is one line.

        Args:
            subject: The subject.

        Returns:
            The subject.

        Raises:
            ValidationError: If it has several lines.
        """
        if "\n" in subject or "\r" in subject:
            raise serializers.ValidationError(
                _("The subject must not have several lines.")
            )
        return subject

    def validate_users(self, users: list[User]) -> list[User]:
        """Check that every user may be written to.

        Args:
            users: The users.

        Returns:
            The users.

        Raises:
            ValidationError: If a user is not one an e-mail may go to.
        """
        allowed = set(
            mailable_users()
            .filter(pk__in=[u.pk for u in users])
            .values_list("pk", flat=True)
        )
        if any(user.pk not in allowed for user in users):
            raise serializers.ValidationError(
                _("Some of the users cannot be written to.")
            )
        return users

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check that there are recipients, and not too many.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If there is no recipient or too many.
        """
        attrs = super().validate(attrs)
        count = len(addresses(attrs["users"], attrs["emails"]))
        if count == 0:
            raise serializers.ValidationError(
                {"users": [_("Choose at least one recipient.")]}
            )
        if count > MAX_RECIPIENTS:
            raise serializers.ValidationError(
                {
                    "users": [
                        _("An e-mail goes to at most %(count)d recipients.")
                        % {"count": MAX_RECIPIENTS}
                    ]
                }
            )
        return attrs


class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = [
            "id",
            "user",
            "created",
            "modified",
            "accommodation_request",
            "competition",
            "status",
        ]
        read_only_fields = ["created", "modified", "accommodation_request"]
        validators = [
            UniqueTogetherValidator(
                queryset=Application.objects.all(),
                fields=["user", "competition"],
                message=_(
                    "There must not be more than one application for an event per "
                    "referee."
                ),
            )
        ]


class OwnApplicationSerializer(ApplicationSerializer):
    """
    Application as seen by the applying referee: the status is set by the
    competition admins only. `has_invitation` tells whether the referee
    may read the invitation sent last. `competition_overview` describes the
    competition, so that the referee's list can be filtered without loading
    each competition on its own.
    """

    has_invitation = serializers.SerializerMethodField()
    can_cancel = serializers.BooleanField(source="can_be_cancelled", read_only=True)
    competition_overview = serializers.SerializerMethodField()
    # Sent with the first application for an event that offers
    # accommodation; the request is then created with the application.
    accommodation_request = AccommodationRequestSerializer(
        required=False, allow_null=True
    )

    class Meta(ApplicationSerializer.Meta):
        fields = [
            *ApplicationSerializer.Meta.fields,
            "has_invitation",
            "can_cancel",
            "competition_overview",
        ]
        read_only_fields = [
            *ApplicationSerializer.Meta.read_only_fields,
            "status",
        ]

    def get_has_invitation(self, application: Application) -> bool:
        """Tell whether an invitation invites the application.

        Lists annotate it (see competition.invitations.with_has_invitation).
        """
        if hasattr(application, "has_invitation"):
            # Annotated by competition.invitations.with_has_invitation.
            return application.has_invitation
        return current_invitation(application) is not None

    def get_competition_overview(self, application: Application) -> dict:
        """Describe the application's competition for the list."""
        return CompetitionOverviewSerializer(application.competition).data

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the accommodation request against the competition's event.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.
        """
        attrs = super().validate(attrs)
        request = attrs.get("accommodation_request")
        competition = attrs.get("competition")
        if request is not None and competition is not None:
            check_request(competition.event, request, field="accommodation_request")
        return attrs

    def update(self, instance: Model, validated_data: dict[str, Any]) -> Application:
        """Change the application, but not its accommodation request.

        Args:
            instance: The application.
            validated_data: The validated fields.

        Returns:
            The changed application.
        """
        # The request is changed on its own (see api.views).
        validated_data.pop("accommodation_request", None)
        return super().update(instance, validated_data)


class EventApplicationSerializer(ApplicationSerializer):
    """
    Application as listed and added by the admins of an event. Admins may add
    an application for any referee, without the checks referees face when
    applying themselves. Only one application per referee and competition
    is possible, though.
    """

    name = serializers.CharField(source="user.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta(ApplicationSerializer.Meta):
        fields = [
            "id",
            "user",
            "name",
            "competition",
            "status",
            "status_display",
            "created",
        ]
        read_only_fields = ["created", "status"]

    def validate_competition(self, competition: Competition) -> Competition:
        """Check that the competition belongs to the event.

        Args:
            competition: The competition.

        Returns:
            The competition.

        Raises:
            ValidationError: If it belongs to another event.
        """
        event = self.context["event"]
        if competition.event_id != event.pk:
            raise serializers.ValidationError(
                _("This competition does not belong to the event.")
            )
        return competition


class EventApplicationStatusSerializer(serializers.ModelSerializer):
    """
    The status change admins of an event may make to an application: they
    may only set it to cancelled or declined.
    """

    REMOVED = [Application.Status.CANCELLED, Application.Status.DECLINED]

    status = serializers.ChoiceField(
        choices=[(s.value, s.label) for s in REMOVED],
    )

    class Meta:
        model = Application
        fields = ["status"]

    def to_representation(self, instance: Model) -> dict[str, Any]:
        """Show the saved application as the event's applications list does.

        Args:
            instance: The application.

        Returns:
            The serialised application.
        """
        return EventApplicationSerializer(instance, context=self.context).data


class CompetitionSerializer(serializers.ModelSerializer):
    can_apply = serializers.SerializerMethodField()
    apply_blocked = serializers.SerializerMethodField()
    can_invite = serializers.SerializerMethodField()
    can_confirm_attendance = serializers.SerializerMethodField()
    can_enter_grades = serializers.SerializerMethodField()
    can_view_applications = serializers.SerializerMethodField()
    can_view_invitation = serializers.SerializerMethodField()
    can_view_attendance = serializers.SerializerMethodField()
    can_give_feedback = serializers.SerializerMethodField()
    invitation_sent = serializers.SerializerMethodField()
    own_application = serializers.SerializerMethodField()

    class Meta:
        model = Competition
        fields = [
            "id",
            "event",
            "invitor",
            "minimum_level",
            "desired_level",
            "start",
            "duration",
            "competition_fields",
            "category",
            "info",
            "referees",
            "observers",
            "application",
            "application_open",
            "application_close",
            "created",
            "modified",
            "can_apply",
            "apply_blocked",
            "can_invite",
            "can_confirm_attendance",
            "can_enter_grades",
            "can_view_applications",
            "can_view_invitation",
            "can_view_attendance",
            "can_give_feedback",
            "invitation_sent",
            "own_application",
        ]
        read_only_fields = ["created", "modified"]

    def get_apply_blocked(self, competition: Competition) -> str | None:
        """Tell why the requesting user may not apply for the competition.

        That is "permission" (no permission to apply), "category" (not a member
        of one of its categories) or "license" (below the minimum license), the
        first that applies, None if they may apply. Whether registration is
        open is up to the client (see the application dates).
        """
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return "permission"
        if "apply_blocks" not in self.context:
            self.context["apply_blocks"] = ApplyBlocks(request.user)
        return self.context["apply_blocks"].reason(competition)

    def get_can_apply(self, competition: Competition) -> bool:
        """Whether the requesting user may apply for competitions like this one.

        That is the permission to apply and a member group of one of its
        categories; the minimum license and the registration period are not
        part of it (see apply_blocked).
        """
        return self.get_apply_blocked(competition) not in (
            ApplyBlocks.PERMISSION,
            ApplyBlocks.CATEGORY,
        )

    def get_can_invite(self, competition: Competition) -> bool:
        """Whether the requesting user may prepare the invitation."""
        request = self.context.get("request")
        return request is not None and can_invite(request.user, competition)

    def get_can_confirm_attendance(self, competition: Competition) -> bool:
        """Tell whether the requesting user may confirm the attendance.

        That is the admins and head referees of the event and staff members, once
        it has started.
        """
        request = self.context.get("request")
        return request is not None and grades.can_confirm_attendance(
            request.user, competition
        )

    def get_can_enter_grades(self, competition: Competition) -> bool:
        """Tell whether the requesting user may open the attendance to enter grades.

        See competition.grades.may_grade_event. It is possible once the
        competition has started.
        """
        request = self.context.get("request")
        return request is not None and grades.can_open_attendance(
            request.user, competition
        )

    def get_can_view_applications(self, competition: Competition) -> bool:
        """Whether the requesting user may read the applications of this day."""
        request = self.context.get("request")
        if request is None:
            return False
        # Once for the event, not for each of its days.
        viewable = self.context.setdefault("viewable_events", {})
        if competition.event_id not in viewable:
            viewable[competition.event_id] = has_event_perm(
                request.user, "competition.view_event", competition.event
            )
        return viewable[competition.event_id] or self.get_can_view_invitation(
            competition
        )

    def get_can_view_invitation(self, competition: Competition) -> bool:
        """Whether the requesting user may read the invitation as a viewer."""
        request = self.context.get("request")
        if request is None:
            return False
        # All at once, not for each day.
        if "viewed_competitions" not in self.context:
            self.context["viewed_competitions"] = set(
                viewed_competitions(request.user).values_list("pk", flat=True)
            )
        return competition.pk in self.context["viewed_competitions"]

    def get_can_view_attendance(self, competition: Competition) -> bool:
        """Whether the requesting user may read the attendance as a viewer.

        It is possible once the competition has started.
        """
        return competition.start <= timezone.now() and self.get_can_view_invitation(
            competition
        )

    def get_can_give_feedback(self, competition: Competition) -> bool:
        """Tell whether the requesting user may give contest feedback here.

        See competition.feedback: from the day of the competition on, unless
        its event is archived.
        """
        request = self.context.get("request")
        if (
            request is None
            or not feedback.has_begun(competition)
            or competition.event.status == Event.Status.ARCHIVED
        ):
            return False
        if "feedback_events" not in self.context:
            self.context["feedback_events"] = feedback.feedback_events(request.user)
        events = self.context["feedback_events"]
        return events is None or competition.event_id in events

    def get_invitation_sent(self, competition: Competition) -> bool:
        """Tell whether an invitation was sent.

        Observers are checked against the categories only when an invitation is
        saved, so the event form warns when the categories of such a day change.
        Lists annotate it (see events_for_list).
        """
        if hasattr(competition, "has_sent_invitation"):
            return competition.has_sent_invitation
        return competition.invitations.filter(sent__isnull=False).exists()

    def get_own_application(self, competition: Competition) -> dict | None:
        """Give the requesting user's application for the competition.

        Lists prefetch it as `own_applications` (see events_for_list).

        Returns:
            The application, None if there is none.
        """
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return None
        if hasattr(competition, "own_applications"):
            own = competition.own_applications
            application = own[0] if own else None
        else:
            application = competition.applications.filter(
                user__user=request.user
            ).first()
        if application is None:
            return None
        return {
            "id": application.pk,
            "status": application.status,
            "can_cancel": application.can_be_cancelled(),
        }


class OpenAttendanceSerializer(serializers.ModelSerializer):
    """
    A competition with open attendance data, annotated as in
    competition.past_events.with_attendance_state.
    """

    open_attendance = serializers.IntegerField(read_only=True)
    head_referee = serializers.SerializerMethodField()

    class Meta:
        model = Competition
        fields = ["id", "start", "info", "open_attendance", "head_referee"]

    def get_head_referee(self, competition: Competition) -> str | None:
        """Give the name of the competition's head referee, None without one."""
        if competition.head_referee_user is None:
            return None
        name = " ".join(
            filter(
                None,
                [
                    competition.head_referee_first_name,
                    competition.head_referee_last_name,
                ],
            )
        )
        return name or competition.head_referee_username


class EventOverviewSerializer(serializers.ModelSerializer):
    location = LocationSerializer(many=False, read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "name",
            "location",
            "start",
            "end",
        ]


class PastEventSerializer(EventOverviewSerializer):
    """
    A past event for the list of past events, with its competitions with
    open attendance data that the user may confirm (see
    competition.past_events).
    """

    open_competitions = OpenAttendanceSerializer(many=True, read_only=True)
    # Whether the attendance of every started competition is recorded,
    # whoever their head referee is.
    attendance_complete = serializers.BooleanField(read_only=True)

    class Meta(EventOverviewSerializer.Meta):
        fields = [
            *EventOverviewSerializer.Meta.fields,
            "info",
            "attendance_complete",
            "open_competitions",
        ]


class CompetitionCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = CompetitionCategory
        fields = ["id", "name", "parent"]


class EventSerializer(serializers.ModelSerializer):
    location = LocationSerializer(many=False, read_only=True)
    competitions = CompetitionSerializer(many=True, read_only=True)
    accommodations = OfferSerializer(many=True, read_only=True)
    # The requesting referee's accommodation request, if they made one.
    own_accommodation_request = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    in_my_categories = serializers.SerializerMethodField()
    can_view_details = serializers.SerializerMethodField()
    can_manage_accommodation = serializers.SerializerMethodField()
    can_view_accommodation = serializers.SerializerMethodField()
    can_download_expenses = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id",
            "name",
            "location",
            "competitions",
            "start",
            "end",
            "created",
            "modified",
            "creator",
            "info",
            "slug",
            "status",
            "accommodations",
            "own_accommodation_request",
            "can_edit",
            "in_my_categories",
            "can_view_details",
            "can_manage_accommodation",
            "can_view_accommodation",
            "can_download_expenses",
        ]
        read_only_fields = ["created", "modified", "creator", "status"]
        # DRF's UniqueForYearValidator makes slug and start required even on
        # partial updates, so uniqueness is checked in validate() instead.
        validators = []

    def _user_may(self, perm: str, event: Event) -> bool:
        """Tell whether the requesting user holds the permission for the event.

        Args:
            perm: The permission.
            event: The event.

        Returns:
            True if the user does, False without a request.
        """
        request = self.context.get("request")
        if request is None:
            return False
        return has_event_perm(request.user, perm, event)

    def get_in_my_categories(self, event: Event) -> bool:
        """Tell whether the user is in a group of one of the event's categories.

        That is the member, admin, observer or viewer group.

        Lists annotate it (see with_category_roles).
        """
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False
        if hasattr(event, "user_member_category"):
            return bool(
                event.user_member_category
                or event.user_admins_category
                or event.user_observes_category
                or event.user_views_category
            )
        groups = request.user.groups.all()
        return (
            event_categories(event)
            .filter(
                Q(members__in=groups)
                | Q(admins__in=groups)
                | Q(observers__in=groups)
                | Q(viewers__in=groups)
            )
            .exists()
        )

    def get_can_edit(self, event: Event) -> bool:
        """Whether the requesting user may edit the event."""
        return self._user_may("competition.change_event", event)

    def get_can_view_details(self, event: Event) -> bool:
        """Tell whether the requesting user may see all details of the event.

        That includes applications (observers, viewers, admins and staff); viewers
        only those of their days (see CompetitionSerializer).
        """
        request = self.context.get("request")
        return request is not None and can_view_applications(request.user, event)

    def get_own_accommodation_request(self, event: Event) -> dict | None:
        """Give the requesting user's accommodation request for the event, if any."""
        if hasattr(event, "own_accommodation_requests"):
            # Prefetched by events_for_list.
            requests = event.own_accommodation_requests
            request = requests[0] if requests else None
        else:
            user = getattr(self.context.get("request"), "user", None)
            referee = getattr(user, "referee", None) if user else None
            if referee is None:
                return None
            request = accommodation_requests.request_of(referee, event)
        if request is None:
            return None
        return AccommodationRequestSerializer(request, context=self.context).data

    def get_can_manage_accommodation(self, event: Event) -> bool:
        """Tell whether the requesting user may see and forward the requests.

        That is those who may edit the event and its invitors.
        """
        request = self.context.get("request")
        if request is None or not event.accommodations.all():
            return False
        if self._user_may("competition.change_event", event):
            return True
        return accommodation_requests.can_manage_requests(request.user, event)

    def get_can_view_accommodation(self, event: Event) -> bool:
        """Whether the requesting user may read the requests as a viewer."""
        request = self.context.get("request")
        if request is None or not event.accommodations.all():
            return False
        return is_category_viewer(request.user, event)

    def get_can_download_expenses(self, event: Event) -> bool:
        """Tell whether the requesting user may download the expense form.

        That is the admins of the event, its invitors and head referees.
        """
        request = self.context.get("request")
        if request is None:
            return False
        return expenses.can_download(request.user, event)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check that the slug is free in the event's year.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If another event has the slug in that year.
        """
        attrs = super().validate(attrs)
        slug = attrs.get("slug", getattr(self.instance, "slug", None))
        start = attrs.get("start", getattr(self.instance, "start", None))
        if slug is not None and start is not None:
            clashes = Event.objects.filter(slug=slug, start__year=start.year)
            if self.instance is not None:
                clashes = clashes.exclude(pk=self.instance.pk)
            if clashes.exists():
                raise serializers.ValidationError(
                    {"slug": _("Slug must be unique for each calendar year.")}
                )
        return attrs


class EventStatusSerializer(serializers.ModelSerializer):
    """The status of an event, changed on its own."""

    class Meta:
        model = Event
        fields = ["id", "status"]
        read_only_fields = ["id"]
        extra_kwargs = {"status": {"required": True}}


class EventSearchSerializer(EventOverviewSerializer):
    """
    An event found by the search, with the categories of its competitions
    and what the user may do with it.
    """

    categories = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta(EventOverviewSerializer.Meta):
        fields = [
            *EventOverviewSerializer.Meta.fields,
            "status",
            "categories",
            "can_edit",
            "can_delete",
        ]

    def get_categories(self, event: Event) -> list[str]:
        """Give the names of the categories of the event's competitions, sorted."""
        names = {
            category.name
            for competition in event.competitions.all()
            for category in competition.category.all()
        }
        return sorted(names)

    def get_can_edit(self, event: Event) -> bool:
        """Tell whether the requesting user may change the event."""
        return self.context["request"].user.has_perm("competition.change_event", event)

    def get_can_delete(self, event: Event) -> bool:
        """Tell whether the requesting user may delete the event."""
        return self.context["request"].user.has_perm("competition.delete_event", event)


class CompetitionOverviewSerializer(serializers.ModelSerializer):
    event = EventOverviewSerializer(many=False, read_only=True)

    class Meta:
        model = Competition
        fields = [
            "id",
            "event",
            "start",
            "info",
        ]


MAX_COPY_EMAILS = 50


class InvitedRefereeField(serializers.PrimaryKeyRelatedField):
    """
    A referee by id. The referees of the whole form are fetched in one
    query (see InvitationFormSerializer.to_internal_value) instead of one
    per entry.
    """

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("queryset", Referee.objects.select_related("user"))
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> Referee:
        """Find the referee, in the form's cache if it has one."""
        cache = self.context.get("referees")
        if cache is not None and not isinstance(data, bool):
            try:
                pk = int(data)
            except (TypeError, ValueError):
                return super().to_internal_value(data)
            if pk in cache:
                return cache[pk]
        return super().to_internal_value(data)


class InvitedRefereeFormSerializer(serializers.Serializer):
    """A referee to invite and their role, `referee` if left out."""

    referee = InvitedRefereeField()
    role = serializers.ChoiceField(
        choices=InvitedReferee.Role.choices,
        required=False,
        default=InvitedReferee.Role.REFEREE,
    )
    travel_group = serializers.IntegerField(
        min_value=1, max_value=MAX_TRAVEL_GROUPS, required=False, allow_null=True
    )


class InvitationFormSerializer(serializers.Serializer):
    """
    The invitation as prepared by the invitor: the referees to invite, who
    may or may not have applied, each with their role, the e-mail text and
    the further recipients of a copy, users or e-mail addresses. Exactly one
    referee has to be the head referee before the invitation is sent.

    With `check_conflicts` in the context, an invitation of referees who
    have an overlapping appointment is refused with InvitationConflicts
    unless `acknowledge_conflicts` is set. The flag is not part of the
    validated data.
    """

    referees = InvitedRefereeFormSerializer(many=True)
    subject = serializers.CharField(max_length=240)
    message = serializers.CharField(allow_blank=True, required=False, default="")
    copy_users = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, required=False, default=list
    )
    copy_emails = serializers.ListField(
        child=serializers.EmailField(),
        required=False,
        default=list,
        max_length=MAX_COPY_EMAILS,
    )
    travel_groups = serializers.IntegerField(
        min_value=0, max_value=MAX_TRAVEL_GROUPS, required=False, default=0
    )
    acknowledge_conflicts = serializers.BooleanField(required=False, default=False)

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        """Look up all referees of the form in one query, then validate it."""
        entries = data.get("referees") if hasattr(data, "get") else None
        if isinstance(entries, list):
            pks = set()
            for entry in entries:
                pk = entry.get("referee") if isinstance(entry, dict) else None
                if isinstance(pk, int) and not isinstance(pk, bool):
                    pks.add(pk)
                elif isinstance(pk, str) and pk.isdigit():
                    pks.add(int(pk))
            self.context["referees"] = {
                r.pk: r
                for r in Referee.objects.filter(pk__in=pks).select_related("user")
            }
        return super().to_internal_value(data)

    def validate_referees(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Check the referees of the invitation.

        Args:
            entries: The referees with their roles.

        Returns:
            The entries.

        Raises:
            ValidationError: If a referee is listed twice, there is more than one
                head referee, or an observer is not allowed.
        """
        referees = [entry["referee"] for entry in entries]
        if len(set(referees)) != len(referees):
            raise serializers.ValidationError(
                _("Each referee can be selected only once.")
            )
        heads = [e for e in entries if e["role"] == InvitedReferee.Role.HEAD_REFEREE]
        if len(heads) > 1:
            raise serializers.ValidationError(
                _("Only one head referee can be selected.")
            )
        self._check_observers(
            [e["referee"] for e in entries if e["role"] == InvitedReferee.Role.OBSERVER]
        )
        return entries

    def _check_observers(self, referees: Iterable[Referee]) -> None:
        """Check that the referees may be observers.

        Only members of the observer group of one of the competition's categories
        may be observers. They may grade as long as the invitation sent last
        names them, also if they leave the group.

        Args:
            referees: The referees who are to be observers.

        Raises:
            ValidationError: If one is not a member of such a group.
        """
        if not referees:
            return
        allowed = set(
            observer_referees(self.context["competition"])
            .filter(pk__in=[r.pk for r in referees])
            .values_list("pk", flat=True)
        )
        refused = [r for r in referees if r.pk not in allowed]
        if refused:
            raise serializers.ValidationError(
                _(
                    "Only members of an observer group of the competition's "
                    "categories can be observers: %(names)s."
                )
                % {"names": ", ".join(sorted(r.name for r in refused))}
            )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the invitation as a whole.

        Args:
            attrs: The validated fields.

        Returns:
            The fields, with the referees as pairs of referee and role and the
            travel groups by referee.

        Raises:
            ValidationError: If a travel group does not exist, referees
                can't be invited, or sending lacks referees or a head referee.
            InvitationConflicts: If referees have overlapping appointments
                that were not acknowledged.
        """
        attrs = super().validate(attrs)
        competition = self.context["competition"]
        # Split the entries into (referee, role) and the travel groups.
        entries = attrs["referees"]
        referees = [(e["referee"], e["role"]) for e in entries]
        travel = {
            e["referee"]: e["travel_group"] for e in entries if e.get("travel_group")
        }
        too_high = sorted(
            r.name for r, n in travel.items() if n > attrs["travel_groups"]
        )
        if too_high:
            raise serializers.ValidationError(
                {
                    "referees": [
                        _(
                            "These referees are in a travel group that does not "
                            "exist: %(names)s."
                        )
                        % {"names": ", ".join(too_high)}
                    ]
                }
            )
        attrs["referees"] = referees
        attrs["travel_group_of"] = travel
        locked = locked_referees(
            competition, [r for r, _ in referees], self.context.get("user")
        )
        if locked:
            names = ", ".join(sorted(r.name for r in locked))
            raise serializers.ValidationError(
                {
                    "referees": [
                        _("These referees can't be invited: %(names)s.")
                        % {"names": names}
                    ]
                }
            )
        if self.context.get("send"):
            if not referees:
                raise serializers.ValidationError(
                    {"referees": [_("Select at least one referee.")]}
                )
            if not any(
                role == InvitedReferee.Role.HEAD_REFEREE for _, role in referees
            ):
                raise serializers.ValidationError(
                    {"head_referee": [_("Select the head referee.")]}
                )
        acknowledged = attrs.pop("acknowledge_conflicts", False)
        if self.context.get("check_conflicts") and not acknowledged:
            conflicts = overlapping_appointments(competition, [r for r, _ in referees])
            if conflicts:
                raise InvitationConflicts(conflicts)
        return attrs


class InvitationApplicationSerializer(serializers.ModelSerializer):
    """
    An application on the invitation page. `account` is "active", "inactive"
    (deactivated) or "deleted": the frontend offers only active referees for
    new invitations, but keeps those already invited.
    """

    name = serializers.CharField(source="user.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    has_email = serializers.SerializerMethodField()
    selectable = serializers.SerializerMethodField()
    account = serializers.SerializerMethodField()
    accommodation_request = RequestSummarySerializer(read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "user",
            "name",
            "status",
            "status_display",
            "created",
            "has_email",
            "selectable",
            "account",
            "accommodation_request",
        ]

    def get_has_email(self, application: Application) -> bool:
        """Tell whether the applicant has an e-mail address."""
        return bool(application.user.user.email)

    def get_account(self, application: Application) -> str:
        """Give the state of the applicant's account: active, inactive or deleted."""
        user = application.user.user
        account = getattr(user, "account", None)
        if account is not None and account.deleted:
            return "deleted"
        return "active" if user.is_active else "inactive"

    def get_selectable(self, application: Application) -> bool:
        """Tell whether the application may be selected, by its status."""
        return application.status in self.context["invitable"]


class NestedCompetitionSerializer(serializers.ModelSerializer):
    """
    A competition (tournament day) saved together with its event. When
    editing an event, existing days carry their `id`; days without one are
    new.
    """

    id = serializers.IntegerField(required=False, allow_null=True)
    category = serializers.PrimaryKeyRelatedField(
        queryset=CompetitionCategory.objects.all(), many=True, allow_empty=False
    )

    class Meta:
        model = Competition
        fields = [
            "id",
            "invitor",
            "minimum_level",
            "desired_level",
            "start",
            "duration",
            "competition_fields",
            "category",
            "info",
            "referees",
            "observers",
            "application",
            "application_open",
            "application_close",
        ]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the registration period and the duration.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If the registration closes before it opens or after
                the start, or the duration is not positive.
        """
        attrs = super().validate(attrs)
        opens = attrs.get("application_open")
        closes = attrs.get("application_close")
        if opens is not None and closes is not None and opens > closes:
            raise serializers.ValidationError(
                {"application_close": _("Registration must close after it opens.")}
            )
        if closes is not None and closes > attrs["start"]:
            raise serializers.ValidationError(
                {"application_close": _("Registration must close before the start.")}
            )
        if attrs["duration"].total_seconds() <= 0:
            raise serializers.ValidationError(
                {"duration": _("The duration must be positive.")}
            )
        return attrs


# The statuses that can be chosen in the event form.
SELECTABLE_EVENT_STATUSES = (
    Event.Status.ACTIVE,
    Event.Status.HIDDEN,
    Event.Status.PREVIEW,
)


class EventFormSerializer(serializers.ModelSerializer):
    """
    Create or edit an event together with all its competitions in one
    request.

    The location is either an existing one (`location`) or a new one
    (`new_location`). Start and end of the event are taken from its
    competitions. When editing, competitions missing from the request are
    deleted, unless someone applied for them.
    """

    location = serializers.PrimaryKeyRelatedField(
        queryset=Location.objects.all(), required=False, allow_null=True
    )
    new_location = NewLocationSerializer(required=False, write_only=True)
    competitions = NestedCompetitionSerializer(many=True, allow_empty=False)
    accommodations = NestedAccommodationSerializer(many=True, required=False)
    # Deleting and archiving have their own requests; a new event is active
    # unless the creator chooses to hide it or show it as a preview.
    status = serializers.ChoiceField(
        choices=[(choice.value, choice.label) for choice in SELECTABLE_EVENT_STATUSES],
        required=False,
    )

    class Meta:
        model = Event
        fields = [
            "id",
            "name",
            "location",
            "new_location",
            "info",
            "start",
            "end",
            "slug",
            "status",
            "competitions",
            "accommodations",
        ]
        read_only_fields = ["start", "end", "slug"]
        extra_kwargs = {"info": {"required": False, "allow_blank": True}}
        # The slug is derived from the name and made unique in Event.create.
        validators = []

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the event as a whole.

        It needs an existing or a new location, and when editing the days and
        accommodations have to match the event's. Accommodations need unique
        names.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If a rule is broken.
        """
        attrs = super().validate(attrs)
        has_existing = attrs.get("location") is not None
        has_new = attrs.get("new_location") is not None
        if has_existing == has_new:
            raise serializers.ValidationError(
                {"location": _("Choose an existing location or enter a new one.")}
            )
        if self.instance is not None:
            self._validate_days(attrs["competitions"])
            if "accommodations" in attrs:
                self._validate_accommodations(attrs["accommodations"])
        names = [a["name"].strip().lower() for a in attrs.get("accommodations", [])]
        if len(names) != len(set(names)):
            raise serializers.ValidationError(
                {
                    "accommodations": [
                        _("The accommodation name must be unique for each event.")
                    ]
                }
            )
        return attrs

    def _validate_accommodations(self, accommodations: list[dict[str, Any]]) -> None:
        """Check the accommodations sent when editing.

        Those sent with an id must be offers of this event, each once, and those
        left out must not be requested.

        Args:
            accommodations: The accommodations of the form.

        Raises:
            ValidationError: If a rule is broken.
        """
        existing = {a.pk: a for a in self.instance.accommodations.all()}
        ids = [a.get("id") for a in accommodations if a.get("id") is not None]
        if any(pk not in existing for pk in ids) or len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                {
                    "accommodations": [
                        _("An accommodation does not belong to this event.")
                    ]
                }
            )
        removed = [a for pk, a in existing.items() if pk not in ids]
        if any(a.requests.exists() for a in removed):
            raise serializers.ValidationError(
                {
                    "accommodations": [
                        _("An accommodation that referees asked for cannot be removed.")
                    ]
                }
            )

    def _validate_days(self, competitions: Iterable[Competition]) -> None:
        """Check the days sent when editing.

        Those sent with an id must be days of this event, each once, and the days
        left out must have no applications.

        Args:
            competitions: The days of the form.

        Raises:
            ValidationError: If a rule is broken.
        """
        existing = {c.pk: c for c in self.instance.competitions.all()}
        ids = [c.get("id") for c in competitions if c.get("id") is not None]
        if any(pk not in existing for pk in ids) or len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                {
                    "competitions": [
                        _("A competition day does not belong to this event.")
                    ]
                }
            )
        removed = [c for pk, c in existing.items() if pk not in ids]
        if any(c.applications.exists() for c in removed):
            raise serializers.ValidationError(
                {
                    "competitions": [
                        _("A competition day with applications cannot be removed.")
                    ]
                }
            )

    @staticmethod
    def _location(validated_data: dict[str, Any]) -> None:
        """Create the new location, if one is sent, and use it.

        Args:
            validated_data: The validated fields, changed in place.
        """
        new_location = validated_data.pop("new_location", None)
        if new_location is not None:
            address = Address.objects.create(**new_location.pop("address"))
            validated_data["location"] = Location.objects.create(
                address=address, **new_location
            )

    @staticmethod
    def _period(competitions: Iterable[Competition]) -> tuple[datetime, datetime]:
        """Work out the period the days cover.

        Args:
            competitions: The days of the form.

        Returns:
            The earliest start and the latest end.
        """
        start = min(c["start"] for c in competitions)
        end = max(c["start"] + c["duration"] for c in competitions)
        return start, end

    @staticmethod
    def _save_accommodations(
        event: Event, accommodations: list[dict[str, Any]]
    ) -> None:
        """Create, change and delete the event's accommodations as sent.

        A changed address is saved as a new one; the old one goes unless
        something else still uses it.

        Args:
            event: The event.
            accommodations: The accommodations of the form.
        """
        existing = {a.pk: a for a in event.accommodations.select_related("address")}
        ids = {a.get("id") for a in accommodations}
        for pk, accommodation in existing.items():
            if pk not in ids:
                address_id = accommodation.address_id
                accommodation.delete()
                Address.objects.delete_unused(address_id)
        for data in accommodations:
            data = dict(data)
            pk = data.pop("id", None)
            address_data = data.pop("address")
            accommodation = existing.get(pk) or Accommodation(event=event)
            old_address = accommodation.address if accommodation.pk else None
            if old_address is not None and all(
                getattr(old_address, field) == value
                for field, value in address_data.items()
            ):
                address = old_address
            else:
                address = Address.objects.create(**address_data)
            for field, value in data.items():
                setattr(accommodation, field, value)
            accommodation.address = address
            accommodation.save()
            if old_address is not None and old_address != address:
                Address.objects.delete_unused(old_address.pk)

    @transaction.atomic
    def create(self, validated_data: dict[str, Any]) -> Event:
        """Create the event with its days and accommodations.

        Args:
            validated_data: The validated fields.

        Returns:
            The new event.
        """
        competitions = validated_data.pop("competitions")
        accommodations = validated_data.pop("accommodations", [])
        self._location(validated_data)
        start, end = self._period(competitions)
        event = Event.create(start=start, end=end, **validated_data)
        self._save_accommodations(event, accommodations)
        for data in competitions:
            data.pop("id", None)
            categories = data.pop("category")
            competition = Competition.objects.create(event=event, **data)
            competition.category.set(categories)
        return event

    @transaction.atomic
    def update(self, instance: Model, validated_data: dict[str, Any]) -> Event:
        """Change the event, its days and accommodations.

        Days left out are deleted. The slug stays, so links to the event keep
        working.

        Args:
            instance: The event.
            validated_data: The validated fields.

        Returns:
            The changed event.
        """
        competitions = validated_data.pop("competitions")
        accommodations = validated_data.pop("accommodations", None)
        self._location(validated_data)
        if accommodations is not None:
            self._save_accommodations(instance, accommodations)
        # The days were checked in validate().
        existing = {c.pk: c for c in instance.competitions.prefetch_related("category")}
        for competition in existing.values():
            # Known already, so that logging a change doesn't query for it.
            competition.event = instance
        ids = {c.get("id") for c in competitions}
        removed = [c for pk, c in existing.items() if pk not in ids]

        # The slug stays, so links to the event keep working.
        for field in ("name", "info", "location", "status"):
            if field in validated_data:
                setattr(instance, field, validated_data[field])
        instance.start, instance.end = self._period(competitions)
        instance.save()

        for competition in removed:
            competition.delete()
        for data in competitions:
            pk = data.pop("id", None)
            categories = data.pop("category")
            if pk is None:
                competition = Competition.objects.create(event=instance, **data)
            else:
                competition = existing[pk]
                # Days that are the same as saved are left alone, which also
                # keeps them out of the log and out of the calendar feeds.
                if any(getattr(competition, f) != v for f, v in data.items()):
                    for field, value in data.items():
                        setattr(competition, field, value)
                    competition.save()
                if {c.pk for c in competition.category.all()} == {
                    c.pk for c in categories
                }:
                    continue
            competition.category.set(categories)
        return instance

    def to_representation(self, instance: Model) -> dict[str, Any]:
        """Add the event's days and accommodations to the representation."""
        data = super().to_representation(instance)
        # With the context, or the fields that depend on the user are empty.
        request = self.context.get("request")
        competitions = instance.competitions.all()
        if request is not None and request.user.is_authenticated:
            competitions = _competitions_with_what_they_show(competitions, request.user)
        data["competitions"] = CompetitionSerializer(
            competitions, many=True, context=self.context
        ).data
        data["accommodations"] = NestedAccommodationSerializer(
            instance.accommodations.select_related("address"), many=True
        ).data
        return data


class PublicGradeSerializer(serializers.ModelSerializer):
    """A grade with minimal information: the score, who got it and for what."""

    event_name = serializers.CharField(
        source="event.name", read_only=True, default=None
    )
    event_start = serializers.DateTimeField(
        source="event.start", read_only=True, default=None
    )
    referee_name = serializers.CharField(source="referee.name", read_only=True)

    class Meta:
        model = Grade
        fields = [
            "id",
            "event",
            "event_name",
            "event_start",
            "referee",
            "referee_name",
            "grade",
        ]
        read_only_fields = fields


class GradeSerializer(PublicGradeSerializer):
    """
    A grade as the requesting user may see it: the notes they may not read
    are left out (see competition.grades). The `can_edit_*` flags tell which
    parts the user may change.
    """

    examinations = serializers.SerializerMethodField()
    entered_by_name = serializers.SerializerMethodField()
    grade = serializers.DecimalField(
        max_digits=4,
        decimal_places=2,
        min_value=grades.MIN_GRADE,
        max_value=grades.MAX_GRADE,
        allow_null=True,
    )
    can_edit_grade = serializers.SerializerMethodField()
    can_edit_admin_note = serializers.SerializerMethodField()
    can_edit_personal_note = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Grade
        fields = [
            "id",
            "event",
            "event_name",
            "event_start",
            "referee",
            "referee_name",
            "grade",
            "entered_by",
            "entered_by_name",
            "examinations",
            "created",
            "modified",
            "admin_note",
            "feedback_note",
            "personal_note",
            "can_edit_grade",
            "can_edit_admin_note",
            "can_edit_personal_note",
            "can_delete",
        ]
        read_only_fields = ["event", "referee", "entered_by", "created", "modified"]

    def _user(self) -> User | None:
        """Give the user the grade is shown to, from the context."""
        if "user" in self.context:
            return self.context["user"]
        request = self.context.get("request")
        return request.user if request is not None else None

    def get_examinations(self, grade: Grade) -> list[dict]:
        """The exams this grade counts for."""
        return [
            {
                "id": exam.pk,
                "license": exam.license_id,
                "license_name": exam.license.name,
                "date": exam.date,
                "passed": exam.passed,
            }
            for exam in grade.examinations.all()
        ]

    def get_entered_by_name(self, grade: Grade) -> str | None:
        """Give the name of the user who entered the grade, if any."""
        user = grade.entered_by
        if user is None:
            return None
        return display_name(user)

    def get_can_edit_grade(self, grade: Grade) -> bool:
        """Tell whether the user may change the grade."""
        return grades.can_change_grade(self._user(), grade)

    def get_can_edit_admin_note(self, grade: Grade) -> bool:
        """Tell whether the user may change the admin note."""
        return grades.can_change_admin_note(self._user(), grade)

    def get_can_edit_personal_note(self, grade: Grade) -> bool:
        """Tell whether the user may edit the personal note."""
        return grades.can_edit_personal_note(self._user(), grade)

    def get_can_delete(self, grade: Grade) -> bool:
        """Tell whether the user may delete the grade."""
        return self._user().has_perm("competition.delete_grade")

    def to_representation(self, instance: Model) -> dict[str, Any]:
        """Leave out the notes the user may not see.

        Args:
            instance: The grade.

        Returns:
            The serialised grade.
        """
        data = super().to_representation(instance)
        user = self._user()
        if not grades.can_see_admin_note(user, instance):
            data.pop("admin_note")
        if not grades.can_see_feedback_note(user, instance):
            data.pop("feedback_note")
        if not grades.can_edit_personal_note(user, instance):
            data.pop("personal_note")
        return data


class AttendanceEntrySerializer(serializers.Serializer):
    """Step 1: whether a listed referee attended, didn't show up or cancelled."""

    application = serializers.IntegerField()
    attendance = serializers.ChoiceField(choices=attendance.CHOICES)


def _unique_applications(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Check that every application is listed once.

    Args:
        entries: The entries with an `application`.

    Returns:
        The entries.

    Raises:
        ValidationError: If an application is listed twice.
    """
    ids = [entry["application"] for entry in entries]
    if len(set(ids)) != len(ids):
        raise serializers.ValidationError(_("Each referee can be listed only once."))
    return entries


class AttendanceFormSerializer(serializers.Serializer):
    """Step 1: the attendance of the listed referees and those to add."""

    referees = AttendanceEntrySerializer(many=True)
    add = serializers.PrimaryKeyRelatedField(
        queryset=Referee.objects.select_related("user"),
        many=True,
        required=False,
        default=list,
    )

    def validate_referees(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Check that every referee is listed once."""
        return _unique_applications(entries)


class ExamResultSerializer(serializers.Serializer):
    """
    The result of an exam candidate, recorded with the grades. The notes
    are those of the grade the exam links to.
    """

    license = serializers.PrimaryKeyRelatedField(queryset=RefereeLicense.objects.all())
    passed = serializers.BooleanField()


class GradeEntrySerializer(serializers.Serializer):
    """
    Step 2: the grade of a referee who attended, a number or null for none,
    the notes and, for exam candidates, the exam result (null removes it).
    A grade without a value keeps its notes; without notes either it goes.
    Keys left out stay as they are.
    """

    application = serializers.IntegerField()
    grade = serializers.DecimalField(
        max_digits=4,
        decimal_places=2,
        min_value=grades.MIN_GRADE,
        max_value=grades.MAX_GRADE,
        allow_null=True,
        required=False,
    )
    feedback_note = serializers.CharField(allow_blank=True, required=False)
    admin_note = serializers.CharField(allow_blank=True, required=False)
    exam = ExamResultSerializer(allow_null=True, required=False)


class CreateGradesSerializer(serializers.Serializer):
    """The grades of a competition, saved as step 2 of the attendance form."""

    referees = GradeEntrySerializer(many=True)
    competition = serializers.PrimaryKeyRelatedField(
        queryset=Competition.objects.select_related("event")
    )

    def validate_referees(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Check that every referee is listed once."""
        return _unique_applications(entries)


def _competitions_with_what_they_show(
    competitions: QuerySet[Competition], user: User
) -> QuerySet[Competition]:
    """Load what CompetitionSerializer shows of the competitions in few queries.

    Args:
        competitions: The competitions.
        user: The requesting user.

    Returns:
        The competitions with their categories, invitor, whether an invitation
        was sent and the user's own application loaded.
    """
    return (
        with_head_referee_user(competitions.select_related("invitor"))
        .annotate(
            has_sent_invitation=Exists(
                Invitation.objects.filter(
                    competition=OuterRef("pk"), sent__isnull=False
                )
            )
        )
        .prefetch_related(
            "category",
            Prefetch(
                "applications",
                queryset=Application.objects.filter(user__user=user),
                to_attr="own_applications",
            ),
        )
    )


def events_for_list(events: QuerySet[Event], user: User) -> QuerySet[Event]:
    """Load what EventSerializer shows of the events in a few queries.

    The number of events does not matter. It loads the location, the
    accommodations, the user's permissions from the categories and the
    competitions with their categories, invitor, head referee and the user's
    own application.

    Args:
        events: The events.
        user: The requesting user.

    Returns:
        The events with everything loaded.
    """
    competitions = with_head_referee_user(
        Competition.objects.select_related("invitor")
    ).annotate(
        has_sent_invitation=Exists(
            Invitation.objects.filter(competition=OuterRef("pk"), sent__isnull=False)
        )
    )
    events = with_category_roles(events, user)
    return events.select_related("location").prefetch_related(
        "accommodations__address",
        Prefetch(
            "accommodation_requests",
            queryset=AccommodationRequest.objects.filter(
                referee__user=user
            ).select_related("accommodation"),
            to_attr="own_accommodation_requests",
        ),
        Prefetch("competitions", queryset=competitions),
        "competitions__category",
        Prefetch(
            "competitions__applications",
            queryset=Application.objects.filter(user__user=user),
            to_attr="own_applications",
        ),
    )


class AssignmentSerializer(serializers.Serializer):
    """
    The picks of the assignment grid: for every competition in it, the ids
    of all referees picked for it, `{"competitions": {"1": [4, 5]}}`.
    """

    competitions = serializers.DictField(
        child=serializers.ListField(
            child=serializers.IntegerField(), allow_empty=True, max_length=500
        ),
        allow_empty=False,
    )

    def validate_competitions(
        self, value: dict[str, list[int]]
    ) -> dict[int, list[int]]:
        """Check the picks of the grid.

        Args:
            value: The referee ids by competition id.

        Returns:
            The picks with integer keys and sorted, unique ids.

        Raises:
            ValidationError: If there are too many competitions or a key is not
                an id.
        """
        if len(value) > MAX_GRID_COMPETITIONS:
            raise serializers.ValidationError(_("Too many competitions."))
        try:
            return {int(key): sorted(set(ids)) for key, ids in value.items()}
        except ValueError:
            raise serializers.ValidationError(
                _("The keys have to be competition ids.")
            ) from None
