from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import TYPE_CHECKING
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Prefetch
from django.db.models import Q
from django.db.models import QuerySet
from django.http import Http404
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.functional import cached_property
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from rest_framework import generics
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.exceptions import NotFound
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS
from rest_framework.permissions import BasePermission
from rest_framework.permissions import DjangoModelPermissions
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

import audit
from accounts import deletion
from accounts.permissions import CHANGE_USERS
from accounts.permissions import DEACTIVATE_USERS
from accounts.permissions import DELETE_USERS
from accounts.permissions import SEND_EMAIL
from accounts.permissions import can_change_user
from accounts.permissions import can_delete_user
from accounts.permissions import can_set_active
from accounts.serializers import DeleteAccountSerializer
from accounts.serializers import ManagedUserSerializer
from accounts.serializers import ProfileSerializer
from accounts.serializers import SetActiveSerializer
from accounts.serializers import UserSerializer
from accounts.users import display_name
from audit.serializers import LogEntrySerializer
from competition import accommodation
from competition import assignment
from competition import attendance
from competition import dashboard
from competition import expense_actions
from competition import expense_serializers
from competition import expense_sheet
from competition import expenses
from competition import feedback
from competition import grades
from competition import mailing
from competition import ranking
from competition.application_search import search_applications
from competition.applications import check_application
from competition.backends import can_view_applications
from competition.backends import is_category_viewer
from competition.backends import viewed_competitions
from competition.conflicts import overlapping_appointments
from competition.event_search import search_events
from competition.feedback_serializers import ContestFeedbackSerializer
from competition.grade_search import search_grades
from competition.invitations import cancel_application
from competition.invitations import current_invitation
from competition.invitations import email_text
from competition.invitations import invitation_email_text
from competition.invitations import invitation_overview
from competition.invitations import invitation_read_only
from competition.invitations import missing_emails
from competition.invitations import received_invitation
from competition.invitations import save_invitation
from competition.invitations import with_has_invitation
from competition.invitations import with_head_referee_user
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import ContestFeedback
from competition.models import Event
from competition.models import Expense
from competition.models import Grade
from competition.past_events import past_events
from competition.past_events import search_past_events
from competition.permissions import administers_any
from competition.permissions import can_invite
from competition.permissions import can_list_grades
from competition.permissions import full_profile_users
from competition.ranking_serializers import DetailedRankingSerializer
from competition.ranking_serializers import RankedEventSerializer
from competition.ranking_serializers import RankingQuerySerializer
from competition.ranking_serializers import RankingSerializer
from competition.serializers import AccommodationRequestSerializer
from competition.serializers import AssignmentSerializer
from competition.serializers import AttendanceFormSerializer
from competition.serializers import BookingRequestSerializer
from competition.serializers import CompetitionCategorySerializer
from competition.serializers import CreateGradesSerializer
from competition.serializers import EventApplicationSerializer
from competition.serializers import EventApplicationStatusSerializer
from competition.serializers import EventFormSerializer
from competition.serializers import EventSearchSerializer
from competition.serializers import EventSerializer
from competition.serializers import EventStatusSerializer
from competition.serializers import ForwardRequestsSerializer
from competition.serializers import GradeSerializer
from competition.serializers import InvitationFormSerializer
from competition.serializers import MailSerializer
from competition.serializers import OwnApplicationSerializer
from competition.serializers import PastEventSerializer
from competition.serializers import PublicGradeSerializer
from competition.serializers import events_for_list
from helper.models import Address
from helper.models import Location
from helper.permissions import has_object_permission
from helper.permissions import has_permission
from helper.serializers import AddressSerializer
from helper.serializers import LocationSerializer
from helper.serializers import NewAddressSerializer
from push.tasks import notify_status_changed
from referee.models import Examination
from referee.models import Referee
from referee.models import RefereeLicense
from referee.models import linked_licenses
from referee.permissions import can_edit_examination
from referee.permissions import can_examine
from referee.permissions import can_view_examinations
from referee.permissions import examinable_licenses
from referee.permissions import viewable_examinations
from referee.search import search_examinations
from referee.serializers import ExaminationDetailSerializer
from referee.serializers import ExaminationListSerializer
from referee.serializers import ExaminationSerializer
from referee.serializers import OwnExaminationSerializer
from referee.serializers import RefereeLicenseSerializer
from referee.serializers import RefereeOptionSerializer

if TYPE_CHECKING:
    from competition.models import Invitation


CanCreateEvents = has_permission(
    "competition.add_event", _("You may not create events.")
)
CanChangeEvent = has_object_permission(
    "competition.change_event", _("You may not edit this event.")
)
CanDeleteEvent = has_object_permission(
    "competition.delete_event", _("You may not delete this event.")
)
MayDeleteEvents = has_permission(
    "competition.delete_event", _("You may not search the events.")
)
MayMail = has_permission(SEND_EMAIL, _("You may not send e-mails."))
CanDeleteExamination = has_permission(
    "referee.delete_examination", _("You may not delete this examination.")
)


class EventArchived(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = _(
        "This event is archived and can't be changed. Set it to active first."
    )
    default_code = "event_archived"


def ensure_not_archived(event: Event) -> None:
    """Check that the event is not archived.

    Archived events are read only: only their status may be changed, so they
    must be set to active before anything else can be changed.

    Args:
        event: The event to be changed.

    Raises:
        EventArchived: If the event is archived.
    """
    if event.status == Event.Status.ARCHIVED:
        raise EventArchived()


class DetailUserView(generics.RetrieveUpdateAPIView):
    """
    The full, unredacted profile (see full_profile_users). Other users see
    the redacted profile at profiles/<pk>/.
    """

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the users the requesting user may see in full, read only for reading."""
        return full_profile_users(
            self.request.user, read_only=self.request.method in SAFE_METHODS
        ).select_related("referee", "account")


def listed_users(requester: User) -> QuerySet[User]:
    """List the users of the user list.

    Deleted accounts and registrations awaiting approval are never listed
    (see accounts.deletion).

    Args:
        requester: The user who asks for the list.

    Returns:
        The active users, and for those who may deactivate users also the
        deactivated ones.
    """
    users = User.objects.exclude(account__deleted=True)
    if requester.has_perm(DEACTIVATE_USERS):
        return users.filter(Q(is_active=True) | Q(account__approved__isnull=False))
    return users.filter(is_active=True)


class ProfileQuerysetMixin:
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the listed users with their referee profile and passed exams."""
        return (
            listed_users(self.request.user)
            .select_related("referee", "referee__address")
            .prefetch_related(
                Prefetch(
                    "referee__exams",
                    queryset=Examination.objects.filter(passed=True),
                    to_attr="passed_exam_list",
                )
            )
            .order_by("last_name", "first_name", "username")
        )

    def get_serializer_context(self) -> dict[str, Any]:
        """Add the licenses, linked to their parents, to the serializer's context."""
        return {**super().get_serializer_context(), "licenses": linked_licenses()}


class ListProfilesView(ProfileQuerysetMixin, generics.ListAPIView):
    """
    The redacted profiles of all active users that are not hidden, for any
    logged-in user; staff members also see the deactivated ones.
    """

    def get_queryset(self) -> QuerySet:
        """Leave out the users who chose to be hidden."""
        return super().get_queryset().exclude(account__hidden=True)


class DetailProfileView(ProfileQuerysetMixin, generics.RetrieveAPIView):
    """
    The redacted profile of one user (by user id), for any logged-in user.
    """


class MayManageUser(BasePermission):
    """Editing needs the change_user permission, deleting delete_user."""

    message = _("You may not manage this user.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those with the permission to delete or change users."""
        perm = DELETE_USERS if request.method == "DELETE" else CHANGE_USERS
        return request.user.has_perm(perm)

    def has_object_permission(self, request: Request, view: APIView, obj: User) -> bool:
        """Allow what the user may do with this user.

        Nobody deletes their own account here: they do it from their profile.
        """
        if request.method == "DELETE":
            if obj.pk == request.user.pk:
                self.message = _("Delete your own account from your profile.")
            return can_delete_user(request.user, obj)
        return can_change_user(request.user, obj)


def managed_users() -> QuerySet[User]:
    """Approved users who are not deleted, active or deactivated."""
    return User.objects.filter(account__approved__isnull=False).exclude(
        account__deleted=True
    )


def _delete_account(
    user: User, request: Request, by: User | None = None, notify: bool = True
) -> None:
    """Delete the account once the typed name confirms it.

    See accounts.deletion.

    Args:
        user: The account to delete.
        request: The request with the confirmation.
        by: The staff member who deletes it, None if the user does.
        notify: Whether to tell the user by e-mail. A staff member decides this
            in the request.

    Raises:
        ValidationError: If the typed name does not confirm the deletion.
        UserInUse: If the user still invites open competitions.
        OpenOrders: If the user still has goods to get from the shop.
    """
    serializer = DeleteAccountSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    if not deletion.confirms(user, serializer.validated_data["confirm"]):
        raise ValidationError(
            {
                "confirm": [
                    _("Type the name %(name)s to confirm.")
                    % {"name": display_name(user)}
                ]
            }
        )
    competitions = deletion.open_invited_competitions(user)
    if competitions:
        raise UserInUse(user, competitions)
    if deletion.has_open_orders(user):
        raise OpenOrders(user)
    if by is not None:
        notify = serializer.validated_data["notify"]
    deletion.delete_account(user, by=by, notify=notify)


class ManageUserView(generics.RetrieveUpdateDestroyAPIView):
    """
    Edit or delete another user from the user list (see
    accounts.permissions), active or deactivated. Registrations awaiting
    approval are handled at the API's accounts/pending/. Deleting only marks
    the account deleted (see accounts.deletion): the request confirms it with
    the user's name (confirm) and may leave out the e-mail to them
    (notify). A user who invites competitions cannot be deleted until
    someone else invites them.
    """

    queryset = managed_users().select_related("referee")
    serializer_class = ManagedUserSerializer
    permission_classes = [IsAuthenticated, MayManageUser]

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Delete the account of the user, as the staff member who asks."""
        _delete_account(self.get_object(), request, by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MaySetActive(BasePermission):
    message = _("Only System Administrators may deactivate or reactivate users.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may deactivate users."""
        return request.user.has_perm(DEACTIVATE_USERS)

    def has_object_permission(self, request: Request, view: APIView, obj: User) -> bool:
        """Allow deactivating others than oneself, as the permissions say."""
        if obj.pk == request.user.pk:
            self.message = _("You cannot deactivate your own account.")
        return can_set_active(request.user, obj)


class SetUserActiveView(generics.GenericAPIView):
    """
    Deactivate another user ({"active": false}), who can then no longer log
    in, or reactivate them ({"active": true}). Staff members only.
    """

    queryset = managed_users()
    permission_classes = [IsAuthenticated, MaySetActive]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Deactivate or reactivate the user.

        Returns:
            The id and the new state of the user.
        """
        user = self.get_object()
        serializer = SetActiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        deletion.set_active(user, serializer.validated_data["active"])
        return Response({"id": user.pk, "is_active": user.is_active})


class DeleteOwnAccountView(APIView):
    """
    Delete one's own account, confirmed with its name (confirm). The user is
    logged out, as they are no longer active, and told by e-mail.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Delete the account of the requesting user."""
        _delete_account(request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserInUse(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, user: User, competitions: Iterable[Competition]) -> None:
        """Describe the competitions that block the deletion of the user.

        Args:
            user: The user to be deleted.
            competitions: The competitions the user invites.
        """
        names = sorted({str(competition) for competition in competitions})
        super().__init__(
            gettext(
                "%(name)s cannot be deleted while inviting these competitions: "
                "%(competitions)s. Choose another invitor first."
            )
            % {"name": display_name(user), "competitions": ", ".join(names)}
        )


class OpenOrders(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, user: User) -> None:
        """Say that open orders block the deletion of the user.

        Args:
            user: The user to be deleted.
        """
        super().__init__(
            gettext(
                "%(name)s cannot be deleted while having open orders in the shop. "
                "Complete or cancel them first."
            )
            % {"name": display_name(user)}
        )


class CreateEventWithCompetitionsView(generics.CreateAPIView):
    """
    Create an event together with its competitions from a single form.

    Staff members may create any event; others need the permission to add
    events and must administer one of the categories of the event.
    """

    queryset = Event.objects.all()
    serializer_class = EventFormSerializer
    permission_classes = [IsAuthenticated, CanCreateEvents]

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the event as its creator.

        Raises:
            PermissionDenied: If the user administers none of the categories.
        """
        if not administers_any(self.request.user, _form_categories(serializer)):
            raise PermissionDenied(detail=NOT_CATEGORY_ADMIN)
        serializer.save(creator=self.request.user)


NOT_CATEGORY_ADMIN = _("You must be an admin of at least one of the categories.")


def _form_categories(serializer: BaseSerializer) -> list[CompetitionCategory]:
    """Collect the categories of the form's competitions.

    Args:
        serializer: The validated serializer of the event.

    Returns:
        The categories of all competitions.
    """
    return [
        category
        for competition in serializer.validated_data["competitions"]
        for category in competition["category"]
    ]


class EditEventWithCompetitionsView(generics.RetrieveUpdateDestroyAPIView):
    """
    Load and save an event with its competitions for the edit form. Admins of
    one of the event's categories and staff members may edit it; afterwards
    the user must still administer one of the categories.

    Deleting the event only sets its status to deleted: it stays in the
    database with its applications, attendance and grades, but is no longer
    shown.
    """

    queryset = Event.objects.exclude(status=Event.Status.DELETED)
    serializer_class = EventFormSerializer
    http_method_names = ["get", "put", "delete", "head", "options"]

    def get_permissions(self) -> list[BasePermission]:
        """Require the right to delete for DELETE and to change otherwise."""
        if self.request.method == "DELETE":
            return [IsAuthenticated(), CanDeleteEvent()]
        return [IsAuthenticated(), CanChangeEvent()]

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change the event, unless it is archived."""
        ensure_not_archived(self.get_object())
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Save the changed event.

        Raises:
            PermissionDenied: If the user administers none of the categories.
        """
        if not administers_any(self.request.user, _form_categories(serializer)):
            raise PermissionDenied(detail=NOT_CATEGORY_ADMIN)
        serializer.save()

    def perform_destroy(self, instance: Event) -> None:
        """Mark the event as deleted instead of removing it."""
        instance.mark_deleted()


class EventStatusView(generics.GenericAPIView):
    """
    Change the status of an event, also of an archived or deleted one:
    archive it, set it back to active (reactivate it), hide it or show it
    as a preview. Those who may edit the event may change its status;
    deleting it, or restoring a deleted one, takes the permission to delete
    it.
    """

    queryset = Event.objects.all()
    serializer_class = EventStatusSerializer
    permission_classes = [IsAuthenticated]

    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change the status of the event.

        The right to change is needed, and to delete when deleting or restoring
        the event.

        Raises:
            PermissionDenied: If the user lacks the right.
        """
        event = self.get_object()
        serializer = self.get_serializer(event, data=request.data)
        serializer.is_valid(raise_exception=True)
        new = serializer.validated_data["status"]
        deleting = Event.Status.DELETED in (event.status, new)
        perm = "competition.delete_event" if deleting else "competition.change_event"
        if not request.user.has_perm(perm, event):
            message = CanDeleteEvent.message if deleting else CanChangeEvent.message
            raise PermissionDenied(detail=message)
        serializer.save()
        return Response(serializer.data)


class SearchEventsView(generics.ListAPIView):
    """
    All events matching the criteria, whatever their status, for those who
    may delete events; see competition.event_search.search_events. Without
    any criteria all events are listed.
    """

    serializer_class = EventSearchSerializer
    permission_classes = [IsAuthenticated, MayDeleteEvents]
    pagination_class = None

    def get_queryset(self) -> QuerySet:
        """Give the events that match the search."""
        return search_events(self.request.query_params)


class EventApplicationsView(generics.ListCreateAPIView):
    """
    All applications for the competitions of an event, by competition, status
    (furthest along first) and date. Observers, admins and staff may list
    them, viewers of a category those of its days. Those who may edit the event
    may also add an application for any referee, bypassing the registration,
    license and membership checks.
    """

    serializer_class = EventApplicationSerializer
    permission_classes = [IsAuthenticated]

    def get_event(self) -> Event:
        """Find the event of the URL, and check that the user may use it.

        Viewing needs the view permission, changing the change permission and an
        event that is not archived.

        Returns:
            The event.

        Raises:
            PermissionDenied: If the user may not do it.
        """
        event = get_object_or_404(Event, pk=self.kwargs["pk"])
        if self.request.method in SAFE_METHODS:
            if not can_view_applications(self.request.user, event):
                raise PermissionDenied(detail=_("You may not view this event."))
        elif not self.request.user.has_perm("competition.change_event", event):
            raise PermissionDenied(detail=CanChangeEvent.message)
        else:
            ensure_not_archived(event)
        return event

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        """Look up the event of the URL before the request is handled."""
        super().initial(request, *args, **kwargs)
        self.event = self.get_event()

    def get_serializer_context(self) -> dict[str, Any]:
        """Add the event to the serializer's context."""
        context = super().get_serializer_context()
        if hasattr(self, "event"):
            context["event"] = self.event
        return context

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the application and link the referee's accommodation request."""
        # The referee's request for the event, if they made one already.
        request = accommodation.request_of(
            serializer.validated_data["user"], self.event
        )
        serializer.save(accommodation_request=request)

    def get_queryset(self) -> QuerySet:
        """Give the applications of the event, by start of the competition."""
        applications = Application.objects.filter(competition__event=self.event)
        # Viewers of a category read only its days.
        if self.request.method in SAFE_METHODS and not self.request.user.has_perm(
            "competition.view_event", self.event
        ):
            applications = applications.filter(
                competition__in=viewed_competitions(self.request.user)
            )
        return applications.select_related("user__user").order_by(
            "competition__start", "-status", "created"
        )


class EventApplicationDetailView(EventApplicationsView, generics.UpdateAPIView):
    """
    Remove an application of an event: those who may edit the event may set
    its status to cancelled or declined; only staff members may delete it
    from the database.
    """

    serializer_class = EventApplicationStatusSerializer
    http_method_names = ["patch", "delete", "options"]

    def get_object(self) -> Application:
        """Find the application of the URL among the event's."""
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["application"])

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Save the application and notify the referee of a changed status.

        The serializer only allows the statuses that take the referee out
        (accommodation.INACTIVE), so their accommodation request may go with
        it. The notification is sent in the background (see
        push.notify.status_changed).
        """
        before = serializer.instance.status
        application = serializer.save()
        if application.status == before:
            return
        user = self.request.user
        transaction.on_commit(
            lambda: notify_status_changed.delay([application.pk], user.pk)
        )
        accommodation.drop_if_unused(application.user, application.competition.event)

    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Delete the application, for system administrators only.

        Raises:
            PermissionDenied: If the user is not a system administrator.
        """
        if not request.user.has_perm("competition.purge_application"):
            raise PermissionDenied(
                detail=_(
                    "Only System Administrators may delete applications. "
                    "Set the status to cancelled or declined instead."
                )
            )
        application = self.get_object()
        application.delete()
        accommodation.drop_if_unused(application.user, self.event)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListFutureEventsView(generics.ListAPIView):
    serializer_class = EventSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the active events that have not started."""
        # The time of the request, not the time the server started.
        events = Event.objects.filter(
            start__gte=timezone.now(), status=Event.Status.ACTIVE
        )
        return events_for_list(events, self.request.user)


class PastEventPagination(PageNumberPagination):
    page_size = 20


class ListPastEventsView(generics.ListAPIView):
    """
    The events that have started, the latest first and in pages
    (`?page=2`), each with its competitions with open attendance data the
    user may confirm. The list may be narrowed down as described in
    `competition.past_events.search_past_events`.
    """

    serializer_class = PastEventSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = PastEventPagination

    def get_queryset(self) -> QuerySet:
        """Give the past events."""
        return past_events()

    def filter_queryset(self, queryset: QuerySet) -> QuerySet:
        """Search the past events with the query parameters."""
        return search_past_events(
            queryset, self.request.user, self.request.query_params
        )


class DetailEventView(generics.RetrieveAPIView):
    """
    An event, for reading. It is changed through ``events/<pk>/edit/``, which
    checks the event's categories; the model permissions alone don't.
    Hidden, preview and archived events are reached by their link; deleted
    ones are gone.
    """

    serializer_class = EventSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the events that are not deleted, with everything loaded."""
        events = Event.objects.exclude(status=Event.Status.DELETED)
        return events_for_list(events, self.request.user)


class ListCompetitionCategoriesView(generics.ListAPIView):
    queryset = CompetitionCategory.objects.all()
    serializer_class = CompetitionCategorySerializer
    permission_classes = [IsAuthenticated]


class ListRefereesView(generics.ListAPIView):
    """
    The referees to pick from in forms: active users only, without hidden
    accounts, so deactivated and deleted users are not offered for new
    invitations.
    """

    queryset = (
        Referee.objects.filter(user__is_active=True)
        .exclude(user__account__hidden=True)
        .exclude(user__account__deleted=True)
        .select_related("user")
        .order_by("user__last_name", "user__first_name", "user__username")
    )
    serializer_class = RefereeOptionSerializer
    permission_classes = [IsAuthenticated]

    #: The most referees a search (`?search=`) returns.
    SEARCH_LIMIT = 20

    def get_queryset(self) -> QuerySet[Referee]:
        """Give the referees, narrowed down by the optional criteria.

        `?examiner=true` keeps those who belong to an examiner group of at
        least one license; `?search=` keeps those whose first name, last
        name or username contains every word, and gives at most
        `SEARCH_LIMIT` of them.
        """
        referees = super().get_queryset()
        params = self.request.query_params
        if params.get("examiner", "").lower() in ("1", "true"):
            referees = referees.filter(
                user__groups__examined_licenses__isnull=False
            ).distinct()
        words = params.get("search", "").split()
        for word in words:
            referees = referees.filter(
                Q(user__first_name__icontains=word)
                | Q(user__last_name__icontains=word)
                | Q(user__username__icontains=word)
            )
        if words:
            referees = referees[: self.SEARCH_LIMIT]
        return referees


class OwnApplicationPagination(PageNumberPagination):
    """Pages of a referee's applications, so that long histories load in parts."""

    page_size = 20


def own_applications(user: User) -> QuerySet[Application]:
    """List the user's own applications.

    Args:
        user: The user.

    Returns:
        The applications, leaving out those of deleted events, which the user
        no longer sees.
    """
    return Application.objects.filter(user__user=user).exclude(
        competition__event__status=Event.Status.DELETED
    )


class CreateListApplicationView(generics.ListCreateAPIView):
    """
    The referee's own applications, the latest competition first and in
    pages (`?page=2`), and applying for a competition. The list may be
    narrowed down as described in `search_applications`.
    """

    serializer_class = OwnApplicationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OwnApplicationPagination

    def get_queryset(self) -> QuerySet:
        """Give the user's own applications, the latest competition first."""
        return with_has_invitation(
            own_applications(self.request.user)
            .select_related("competition__event__location")
            .order_by("-competition__start", "-pk")
        )

    def filter_queryset(self, queryset: QuerySet) -> QuerySet:
        """Search the applications with the query parameters."""
        return search_applications(queryset, self.request.query_params)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Apply for a competition, again if the application was withdrawn.

        A withdrawn (cancelled) application of the referee for the competition
        is applied again instead of a second one being created.

        Returns:
            The application, with status 201.
        """
        # Before any other check: whether another referee already applied must
        # not show in the answer (see check_application).
        applicant = request.data.get("user")
        if applicant not in (None, "") and str(applicant) != str(
            request.user.referee.pk
        ):
            raise PermissionDenied(
                detail=_("You are not allowed to apply someone else.")
            )
        try:
            competition = int(request.data.get("competition"))
        except (TypeError, ValueError):
            competition = None
        withdrawn = Application.objects.filter(
            user__user=request.user,
            competition=competition,
            status=Application.Status.CANCELLED,
        ).first()
        serializer = self.get_serializer(withdrawn, data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the application, or apply again after withdrawing.

        Raises:
            ValidationError: If the event was deleted.
        """
        event = serializer.validated_data["competition"].event
        if event.status == Event.Status.DELETED:
            raise ValidationError({"competition": [_("This event was deleted.")]})
        ensure_not_archived(event)
        check_application(
            self.request.user,
            serializer.validated_data.get("user"),
            serializer.validated_data["competition"],
        )
        referee = self.request.user.referee
        data = serializer.validated_data.pop("accommodation_request", None)
        request = accommodation.request_of(referee, event)
        if (
            request is None
            and accommodation.has_offers(event)
            and not accommodation.invited(referee, event)
        ):
            if data is None:
                raise ValidationError(
                    {
                        "accommodation_request": [
                            _("Choose one of the accommodations or none.")
                        ]
                    }
                )
            request = AccommodationRequest.objects.create(
                event=event, referee=referee, **data
            )
        serializer.save(
            user=referee,
            accommodation_request=request,
            status=Application.Status.APPLIED,
        )


class OwnApplicationInvitationView(APIView):
    """
    The invitation sent last for one of the user's own applications, read
    only. Only referees invited in it may read it.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the invitation of the user's application.

        Raises:
            NotFound: If the user was not invited.
        """
        application = get_object_or_404(
            own_applications(request.user).select_related(
                "competition__event__location__address"
            ),
            pk=self.kwargs["pk"],
        )
        invitation = current_invitation(application)
        if invitation is None:
            raise NotFound(detail=_("You were not invited for this competition."))
        return Response(received_invitation(invitation, application))


class DashboardView(APIView):
    """
    The overview shown after login, for the user who asks: see
    competition.dashboard.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the dashboard: invitations, last participation, actions, birthdays."""
        user = request.user
        birthdays = listed_users(user).exclude(account__hidden=True)
        return Response(
            {
                "invitations": dashboard.upcoming_invitations(user),
                "last_participation": dashboard.last_participation(user),
                "actions": dashboard.due_actions(user),
                "birthdays": dashboard.upcoming_birthdays(
                    birthdays, timezone.localdate()
                ),
                "missing_referees": dashboard.missing_referees(user),
            }
        )


class CancelOwnApplicationView(APIView):
    """
    A referee withdraws their own application, until an invitation is sent.
    Afterwards only a changed invitation can cancel it.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Cancel the user's own application.

        Raises:
            ValidationError: If it can not be cancelled any more.
        """
        application = get_object_or_404(
            own_applications(request.user), pk=self.kwargs["pk"]
        )
        ensure_not_archived(application.competition.event)
        if not application.can_be_cancelled():
            raise ValidationError(
                {
                    "status": [
                        _(
                            "The invitation was already sent. Ask the invitor to "
                            "cancel your application."
                        )
                    ]
                }
            )
        cancel_application(application)
        return Response(
            OwnApplicationSerializer(application, context={"request": request}).data
        )


NOT_INVITOR = _("Only the invitor of the competition may invite referees.")


class CompetitionInvitationView(APIView):
    """
    The invitation of a competition, for its invitor and staff members. The
    viewers of its categories may read the draft and the invitation sent last,
    and nothing else.

    GET returns the draft (or the invitation sent last as starting point)
    with all applications. PUT saves the draft: selected applications become
    selected, the others not selected. Referees who didn't apply get an
    application.

    Saving and sending are refused with 409 and the list of conflicts while
    invited referees have an overlapping appointment, until the request
    sets acknowledge_conflicts (see competition.conflicts).
    """

    permission_classes = [IsAuthenticated]
    send = False
    email = True

    def find_competition(self) -> Competition:
        """Find the competition of the URL.

        Returns:
            The competition.
        """
        return get_object_or_404(
            Competition.objects.select_related(
                "event__location", "desired_level", "minimum_level"
            ),
            pk=self.kwargs["pk"],
        )

    def get_competition(self) -> Competition:
        """Find the competition of the URL, if the user may invite for it.

        Returns:
            The competition.

        Raises:
            PermissionDenied: If the user is not its invitor.
        """
        competition = self.find_competition()
        if not can_invite(self.request.user, competition):
            raise PermissionDenied(detail=NOT_INVITOR)
        return competition

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the invitation form, or for viewers the invitation to read.

        Raises:
            PermissionDenied: If the user is neither.
        """
        competition = self.find_competition()
        if can_invite(request.user, competition):
            return Response(invitation_overview(competition, request.user))
        if viewed_competitions(request.user).filter(pk=competition.pk).exists():
            return Response(invitation_read_only(competition))
        raise PermissionDenied(detail=NOT_INVITOR)

    def save(self, request: Request, competition: Competition) -> Invitation:
        """Validate and save the invitation form.

        Args:
            request: The current request, with the form.
            competition: The competition to invite for.

        Returns:
            The saved invitation, sent if this view sends it.
        """
        ensure_not_archived(competition.event)
        serializer = InvitationFormSerializer(
            data=request.data,
            context={
                "competition": competition,
                "send": self.send,
                "user": request.user,
                "check_conflicts": True,
            },
        )
        serializer.is_valid(raise_exception=True)
        # Sending gives the applications their final status.
        return save_invitation(
            competition,
            **serializer.validated_data,
            update_statuses=not self.send,
            send=self.send,
            sender=request.user,
            email=self.email,
        )

    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the invitation without sending it."""
        competition = self.get_competition()
        self.save(request, competition)
        return Response(invitation_overview(competition, request.user))


class SendCompetitionInvitationView(CompetitionInvitationView):
    """
    Save and send the invitation: the invited applications become invited,
    all others declined. Every invited referee gets an e-mail with the list
    of all invited referees, grouped by role.
    """

    send = True
    http_method_names = ["post", "options"]

    @transaction.atomic(savepoint=False)
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the invitation and send it, with the referees without an address."""
        competition = self.get_competition()
        invitation = self.save(request, competition)
        data = invitation_overview(competition, request.user)
        data["missing_email"] = missing_emails(invitation)
        return Response(data)


class MarkCompetitionInvitationSentView(CompetitionInvitationView):
    """
    Save the invitation and mark it as sent without e-mailing it, because
    the invitor sends it from their own mail program: the invited
    applications become invited, all others declined, as when sending it.
    The response includes the e-mail to copy.
    """

    send = True
    email = False
    http_method_names = ["post", "options"]

    @transaction.atomic(savepoint=False)
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the invitation as sent without e-mails, and give the text to send."""
        competition = self.get_competition()
        invitation = self.save(request, competition)
        data = invitation_overview(competition, request.user)
        data["email"] = invitation_email_text(invitation)
        return Response(data)


class CompetitionInvitationEmailView(CompetitionInvitationView):
    """
    The e-mail of the posted invitation form, to send from one's own mail
    program: subject, plain text, recipients and those without an e-mail
    address. The form is checked as when saving it, but nothing is saved.
    """

    http_method_names = ["post", "options"]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the text of the invitation e-mail for the form."""
        competition = self.get_competition()
        serializer = InvitationFormSerializer(
            data=request.data,
            context={"competition": competition, "user": request.user},
        )
        serializer.is_valid(raise_exception=True)
        return Response(
            email_text(competition, **serializer.validated_data, sender=request.user)
        )


class CompetitionInvitationConflictsView(CompetitionInvitationView):
    """
    The invited referees of the posted invitation form who have an
    overlapping appointment, so the page can show them before it asks to
    send. The form is checked as when saving it, but nothing is saved.
    """

    http_method_names = ["post", "options"]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Check the invited referees for overlapping appointments."""
        competition = self.get_competition()
        serializer = InvitationFormSerializer(
            data=request.data,
            context={"competition": competition, "user": request.user},
        )
        serializer.is_valid(raise_exception=True)
        referees = [referee for referee, _role in serializer.validated_data["referees"]]
        return Response({"conflicts": overlapping_appointments(competition, referees)})


class AssignmentCompetitionsView(APIView):
    """
    The competitions the user may invite for, which the assignment page
    offers. `?date=YYYY-MM-DD` lists one day. Otherwise `?start=` and `?end=`
    (both included) narrow the days: without them the next 30 days from
    today are listed, and without `end` the 30 days after `start`.
    """

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _day(request: Request, name: str) -> date | None:
        """Read a date from the query parameters.

        Args:
            request: The current request.
            name: The name of the parameter.

        Returns:
            The date, None if the parameter is missing.

        Raises:
            ValidationError: If it is not a date as YYYY-MM-DD.
        """
        if name not in request.query_params:
            return None
        day = parse_date(request.query_params[name])
        if day is None:
            raise ValidationError({name: [_("Enter a date as YYYY-MM-DD.")]})
        return day

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """List the competitions the user may assign referees to.

        They are limited by `date`, or by `start` and `end`.

        Raises:
            ValidationError: If a date is invalid or the end lies before the start.
        """
        day = self._day(request, "date")
        if day is not None:
            start = end = day
        else:
            start = self._day(request, "start")
            end = self._day(request, "end")
            if start is not None and end is not None and end < start:
                raise ValidationError({"end": [_("The end lies before the start.")]})
        competitions = assignment.assignable_competitions(request.user, start, end)
        return Response(assignment.competitions_to_choose(competitions))


class AssignmentOptionsView(APIView):
    """
    What the assignment page may offer: whether the user may use it
    (`can_assign`), and the user groups whose referees can be added to the
    grid, with their number of referees (`groups`).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Tell whether the user may assign referees, and the groups to pick from."""
        allowed = assignment.can_assign(request.user)
        return Response(
            {
                "can_assign": allowed,
                "groups": assignment.groups_with_members() if allowed else [],
            }
        )


class AssignmentView(APIView):
    """
    The assignment grid of several competitions (`?competitions=1,2,3`, plus
    `?referees=4,5` for referees the invitor added and `?groups=1,2` for all
    referees of those user groups). PUT picks the referees
    per competition: `{"competitions": {"1": [4, 5], "2": [6]}}`, which
    lists every competition of the grid with all its picked referees. It
    prepares the invitations and sends nothing.
    """

    permission_classes = [IsAuthenticated]

    def _competitions(self, ids: Iterable[int]) -> list[Competition]:
        """Load the competitions of the grid.

        Args:
            ids: The ids of the competitions.

        Returns:
            The competitions the user may assign to, by start.

        Raises:
            NotFound: If one does not exist.
        """
        competitions = list(
            Competition.objects.filter(pk__in=ids)
            .select_related("event__location", "invitor__user")
            .prefetch_related("category")
            .order_by("start", "pk")
        )
        if len(competitions) != len(set(ids)):
            raise NotFound()
        for competition in competitions:
            if not can_invite(self.request.user, competition):
                raise PermissionDenied(
                    detail=_("Only the invitor of the competition may invite referees.")
                )
        return competitions

    @staticmethod
    def _ids(value: str, name: str) -> list[int]:
        """Read a comma-separated list of ids.

        Args:
            value: The text.
            name: The name of the parameter, for the error.

        Returns:
            The ids.

        Raises:
            ValidationError: If the text is not a list of ids.
        """
        try:
            return [int(part) for part in value.split(",") if part]
        except ValueError:
            raise ValidationError(
                {name: [_("Enter a comma separated list of ids.")]}
            ) from None

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the assignment grid of the competitions.

        Raises:
            ValidationError: If no competitions or too many are given.
        """
        ids = self._ids(request.query_params.get("competitions", ""), "competitions")
        if not ids:
            raise ValidationError({"competitions": [_("This field is required.")]})
        if len(set(ids)) > assignment.MAX_GRID_COMPETITIONS:
            raise ValidationError({"competitions": [_("Too many competitions.")]})
        extra = self._ids(request.query_params.get("referees", ""), "referees")
        groups = self._ids(request.query_params.get("groups", ""), "groups")
        if groups:
            extra += sorted(assignment.group_members(groups))
        return Response(assignment.assignment_overview(self._competitions(ids), extra))

    @transaction.atomic
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the referees picked for each competition of the grid.

        The invitations are prepared and nothing is sent.

        Raises:
            ValidationError: If the picks are invalid.
        """
        serializer = AssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        picks = serializer.validated_data["competitions"]
        competitions = self._competitions(list(picks))
        for competition in competitions:
            ensure_not_archived(competition.event)
        assignment.save_assignment(competitions, picks, request.user)
        return Response(
            assignment.assignment_overview(
                competitions,
                {pk for referees in picks.values() for pk in referees},
            )
        )


ALREADY_INVITED = _(
    "You were already invited. Ask the invitor to change your accommodation."
)


class OwnAccommodationRequestView(generics.RetrieveUpdateAPIView):
    """
    A referee's own accommodation request. They may change it until one of
    their applications for the event is invited (see
    competition.accommodation).
    """

    serializer_class = AccommodationRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "options"]

    def get_queryset(self) -> QuerySet:
        """Give the user's own accommodation requests."""
        return AccommodationRequest.objects.filter(
            referee__user=self.request.user
        ).select_related("event", "accommodation")

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Change the accommodation request.

        Raises:
            ValidationError: If the user was invited already, which locks it.
        """
        request = serializer.instance
        ensure_not_archived(request.event)
        if accommodation.is_locked(request):
            raise ValidationError({"accommodation": [ALREADY_INVITED]})
        serializer.save()


class EventOwnAccommodationRequestView(generics.CreateAPIView):
    """
    A referee with an active application for the event but no accommodation
    request makes one, e.g. after an invitor selected their withdrawn
    application again, until one of their applications is invited. Otherwise
    applying for the first day makes it. All their active applications for
    the event point to it.
    """

    serializer_class = AccommodationRequestSerializer
    permission_classes = [IsAuthenticated]

    def get_event(self) -> Event:
        """Find the event of the URL, unless it was deleted."""
        return get_object_or_404(
            Event.objects.exclude(status=Event.Status.DELETED), pk=self.kwargs["pk"]
        )

    def get_serializer_context(self) -> dict[str, Any]:
        """Add the event to the serializer's context."""
        return {**super().get_serializer_context(), "event": self.get_event()}

    @transaction.atomic
    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the user's accommodation request for the event.

        It is linked to the user's applications for it.

        Raises:
            ValidationError: If the user has no application that needs it, asked
                already or was invited.
        """
        event = serializer.context["event"]
        ensure_not_archived(event)
        referee = getattr(self.request.user, "referee", None)
        applications = (
            accommodation.active_applications(referee, event)
            if referee is not None
            else Application.objects.none()
        )
        if not accommodation.has_offers(event) or not applications.exists():
            raise ValidationError(
                {
                    "accommodation": [
                        _("You have no application for this event that needs it.")
                    ]
                }
            )
        if accommodation.request_of(referee, event) is not None:
            raise ValidationError(
                {"accommodation": [_("You already asked for accommodation.")]}
            )
        if accommodation.invited(referee, event):
            raise ValidationError({"accommodation": [ALREADY_INVITED]})
        request = serializer.save(event=event, referee=referee)
        audit.bulk_update(
            applications, accommodation_request=request, modified=timezone.now()
        )


class EventAccommodationRequestsView(APIView):
    """
    The booking list of an event: the accommodation requests of the invited
    referees who asked for one of the offers. Those who may edit the event
    and its invitors may read it, download it as CSV (`csv/`) or e-mail it
    (`email/`) to users and further addresses. The e-mail is not saved.
    Viewers of one of the event's categories may only read it.
    """

    permission_classes = [IsAuthenticated]

    def get_event(self, reading: bool = False) -> Event:
        """Find the event of the URL, if the user may see its requests.

        Args:
            reading: Whether the list is only shown, which viewers may too.

        Raises:
            PermissionDenied: If the user may neither manage nor, when only
                reading, view the requests.
        """
        event = get_object_or_404(
            Event.objects.exclude(status=Event.Status.DELETED), pk=self.kwargs["pk"]
        )
        user = self.request.user
        if not (
            accommodation.can_manage_requests(user, event)
            or (reading and is_category_viewer(user, event))
        ):
            raise PermissionDenied(
                detail=_("You may not see the accommodation requests of this event.")
            )
        return event

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the accommodation requests of the event for the booking."""
        event = self.get_event(reading=True)
        return Response(
            BookingRequestSerializer(
                accommodation.booking_requests(event), many=True
            ).data
        )


class EventAccommodationCsvView(EventAccommodationRequestsView):
    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponse:
        """Download the accommodation requests of the event as CSV."""
        event = self.get_event()
        response = HttpResponse(
            accommodation.requests_csv(event), content_type="text/csv; charset=utf-8"
        )
        filename = accommodation.csv_filename(event)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class EventAccommodationEmailView(EventAccommodationRequestsView):
    http_method_names = ["post", "options"]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Forward the accommodation requests by e-mail to the recipients."""
        event = self.get_event()
        serializer = ForwardRequestsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        sent_to = accommodation.send_request_mails(
            event, request.user, data["users"], data["emails"], data["message"]
        )
        return Response({"recipients": sent_to})


class MailOptionsView(APIView):
    """
    What the e-mail form may offer: whether the user may send e-mails
    (`can_send`), and the user groups to add, with the number of users they
    would add (`groups`).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Tell whether the user may send e-mails, and the groups to pick from."""
        allowed = request.user.has_perm(SEND_EMAIL)
        return Response(
            {
                "can_send": allowed,
                "groups": mailing.groups_with_members() if allowed else [],
            }
        )


def _id_list(value: str, name: str) -> list[int]:
    """Read a comma-separated list of ids from a query parameter.

    Args:
        value: The text.
        name: The name of the parameter, for the error.

    Returns:
        The ids.

    Raises:
        ValidationError: If the text is not a list of ids.
    """
    try:
        return [int(part) for part in value.split(",") if part]
    except ValueError:
        raise ValidationError(
            {name: [_("Enter a comma separated list of ids.")]}
        ) from None


class MailUsersView(APIView):
    """
    The users an e-mail may go to, with their current license, by name:
    `?groups=1,2` narrows them down to the members of those user groups and
    `?licenses=3` to those whose current license is one of those.
    """

    permission_classes = [IsAuthenticated, MayMail]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """List the users to write to."""
        return Response(
            mailing.users_for(
                _id_list(request.query_params.get("groups", ""), "groups"),
                _id_list(request.query_params.get("licenses", ""), "licenses"),
            )
        )


class MailView(APIView):
    """
    POST sends an e-mail (`subject`, `body`, `users` and `emails`) in the
    background: each recipient gets their own e-mail, which answers to the
    sender. Nothing is saved. The answer has the number of recipients.
    """

    permission_classes = [IsAuthenticated, MayMail]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Queue the e-mail."""
        serializer = MailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        count = mailing.send(
            request.user, data["subject"], data["body"], data["users"], data["emails"]
        )
        return Response({"recipients": count})


def load_expense_event(pk: int) -> Event:
    """Load an event for the expense views.

    The competitions come with their invitor and head referee, so that the
    permission checks (expenses.can_download) don't query for each one.

    Args:
        pk: The id of the event.

    Returns:
        The event.

    Raises:
        Http404: If there is none, or it is deleted.
    """
    return get_object_or_404(
        Event.objects.exclude(status=Event.Status.DELETED)
        .select_related("location__address")
        .prefetch_related(
            Prefetch(
                "competitions",
                queryset=with_head_referee_user(
                    Competition.objects.select_related("invitor")
                ),
            )
        ),
        pk=pk,
    )


class EventExpensesPdfView(APIView):
    """
    The expense form of an event as PDF (see competition.expenses). The
    invitors of its competitions, its head referees and the admins of the
    event may download it. The bank details (`iban=1`) are left out unless
    asked for.
    """

    permission_classes = [IsAuthenticated]
    content_type = "application/pdf"
    extension = "pdf"

    def get_event(self) -> Event:
        """Find the event of the URL, if the user may download its expense form.

        Raises:
            PermissionDenied: If the user may not.
        """
        event = load_expense_event(self.kwargs["pk"])
        if not expenses.can_download(self.request.user, event):
            raise PermissionDenied(
                detail=_("You may not download the expense form of this event.")
            )
        return event

    def render(self, form: expenses.Form) -> bytes:
        """Render the expense form as a PDF."""
        return expenses.render_pdf(form)

    def get(self, request: Request, *args: Any, **kwargs: Any) -> HttpResponse:
        """Download the expense form, with the IBAN and addresses if asked for."""
        event = self.get_event()
        include_iban = request.query_params.get("iban") in ("1", "true")
        include_address = request.query_params.get("address") in ("1", "true")
        response = HttpResponse(
            self.render(expenses.build_form(event, include_iban, include_address)),
            content_type=self.content_type,
        )
        filename = expenses.filename(event, self.extension)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class EventExpensesXlsxView(EventExpensesPdfView):
    """The expense form as XLSX file for editing."""

    content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    extension = "xlsx"

    def render(self, form: expenses.Form) -> bytes:
        """Render the expense form as a spreadsheet."""
        return expenses.render_xlsx(form)


class EventExpenseSheetView(APIView):
    """
    The expenses of all referees of an event, for the head referees, invitors
    and admins (see competition.expense_sheet). GET shows the sheet, PUT saves
    rows and the split.
    """

    permission_classes = [IsAuthenticated]

    def get_event(self) -> Event:
        """Find the event if the user may manage its expenses.

        Raises:
            PermissionDenied: If the user may not.
        """
        event = load_expense_event(self.kwargs["pk"])
        if not expenses.can_download(self.request.user, event):
            raise PermissionDenied(
                detail=_("You may not enter the expenses of this event.")
            )
        return event

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the sheet."""
        return Response(expense_sheet.load_sheet(self.get_event()))

    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the rows and the split, and show the sheet."""
        event = self.get_event()
        serializer = expense_serializers.SheetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(expense_sheet.save_sheet(event, serializer.validated_data))


class EventExpenseRequestView(EventExpenseSheetView):
    """Ask referees to confirm their expenses; for those who manage them."""

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Not offered."""
        raise MethodNotAllowed("GET")

    put = None

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Ask the referees (or all) to confirm, then show the sheet."""
        event = self.get_event()
        serializer = expense_serializers.RequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        expense_actions.request_confirmation(event, serializer.validated_data)
        return Response(expense_sheet.load_sheet(event))


class EventExpenseRowView(EventExpenseRequestView):
    """The head referee confirms or reopens the row of a referee."""

    step = "confirm"

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Take the step for the referee of the URL and show the sheet."""
        event = self.get_event()
        referee = self.kwargs["referee"]
        if self.step == "reopen":
            expense_actions.reopen(event, referee)
        else:
            # An empty body is a page opened before the amounts were sent.
            seen = None
            if request.data:
                serializer = expense_serializers.SeenSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                seen = serializer.validated_data
            expense_actions.head_confirm(event, referee, seen)
        return Response(expense_sheet.load_sheet(event))


class EventOwnExpensesView(APIView):
    """
    The expenses of the requesting referee at an event. They see their row once
    confirmation was requested, change what is not locked, enter their IBAN if
    asked for, and confirm.
    """

    permission_classes = [IsAuthenticated]

    def row(self) -> tuple[Event, Expense]:
        """Find the event and the row of the user.

        Raises:
            PermissionDenied: If they have no row they may see.
        """
        event = get_object_or_404(
            Event.objects.exclude(status=Event.Status.DELETED),
            pk=self.kwargs["pk"],
        )
        expense = expenses.own_expense(self.request.user, event)
        if expense is None:
            raise PermissionDenied(detail=_("You have no expenses to confirm here."))
        return event, expense

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the row."""
        event, expense = self.row()
        return Response(expense_actions.own_view(event, expense))

    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the changes and the IBAN, and show the row."""
        event, expense = self.row()
        serializer = expense_serializers.OwnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            expense_actions.save_own(event, expense, serializer.validated_data)
        )


class EventOwnExpensesConfirmView(EventOwnExpensesView):
    """The referee confirms their expenses as they are."""

    # `get = None` would make DRF call None: a 500 instead of a 405.
    http_method_names = ["post", "options"]

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Confirm and show the row."""
        event, expense = self.row()
        seen = None
        # An empty body comes from a page opened before the amounts were sent.
        if request.data:
            serializer = expense_serializers.SeenSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            seen = serializer.validated_data
        return Response(expense_actions.confirm_own(event, expense, seen))


class EventExpenseLogView(EventExpenseSheetView):
    """The log of the expense entries of an event, for those who manage them."""

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """List the entries, newest first; `limit` and `before` page."""
        event = self.get_event()
        params = request.query_params
        try:
            limit = int(params.get("limit", expense_sheet.DEFAULT_LIMIT))
            before = int(params["before"]) if "before" in params else None
        except ValueError:
            raise ValidationError(
                {"detail": _("limit and before are numbers.")}
            ) from None
        page, next_before = expense_sheet.log_entries(event, limit, before)
        return Response(
            {
                "results": LogEntrySerializer(page, many=True).data,
                "next_before": next_before,
            }
        )

    put = None


class CreateAddressView(generics.CreateAPIView):
    """
    Create an address. By default it becomes the requester's personal
    address, replacing (and so deleting) their previous one. Creating a public
    address (personal false) for locations, accommodations and examinations
    takes the add address permission, which category admins have.
    """

    serializer_class = NewAddressSerializer
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the address.

        A personal address becomes the user's address. Public ones need the
        permission to add.

        Raises:
            PermissionDenied: If the user may not add public addresses.
        """
        personal = serializer.validated_data.pop("personal")
        user = self.request.user
        if not personal and not user.has_perm("helper.add_address"):
            raise PermissionDenied(_("You may only create your personal address."))
        address = serializer.save()
        if personal:
            referee = Referee.objects.select_for_update().get(user=user)
            referee.address = address
            referee.save()


class AddressView(generics.RetrieveUpdateDestroyAPIView):
    """
    Addresses of locations, accommodations and examinations are open to any
    logged-in user. A referee's personal address is open to whoever may see
    that referee's full profile (see full_profile_users); other users see it
    only in the referee's profile, if the referee shares it.

    The referee and staff members may change a personal address. Changing a
    public address takes the change address permission, which category
    admins have, or being a staff member.

    Personal addresses can't be deleted here: they go with their referee, or
    when the referee moves to another address. A public address may be
    deleted with the delete address permission or by staff members, once
    nothing uses it any more.
    """

    queryset = Address.objects.all()
    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self) -> Address:
        """Find the address, checking the right to change public ones.

        Raises:
            PermissionDenied: If the user may not change or delete public
                addresses.
        """
        address = super().get_object()
        if not address.is_personal:
            if self.request.method in SAFE_METHODS:
                return address
            if self.request.method == "DELETE":
                action, message = "delete", _("You may not delete public addresses.")
            else:
                action, message = "change", _("You may not change public addresses.")
            if self.request.user.has_perm(f"helper.{action}_address"):
                return address
            raise PermissionDenied(message)
        if (
            full_profile_users(
                self.request.user, read_only=self.request.method in SAFE_METHODS
            )
            .filter(referee__address=address)
            .exists()
        ):
            return address
        # Don't reveal that the address exists.
        raise NotFound()

    def perform_destroy(self, instance: Address) -> None:
        """Delete the address.

        Raises:
            PermissionDenied: If it is a personal address.
            ValidationError: If it is still in use.
        """
        if instance.is_personal:
            raise PermissionDenied(_("Personal addresses can't be deleted."))
        if instance.is_used():
            raise ValidationError(_("This address is still in use."))
        instance.delete()


class ListLocationsView(generics.ListAPIView):
    queryset = Location.objects.all()
    serializer_class = LocationSerializer
    permission_classes = [IsAuthenticated]


class ListLicenseView(generics.ListAPIView):
    queryset = RefereeLicense.objects.all()
    serializer_class = RefereeLicenseSerializer
    permission_classes = [IsAuthenticated]


class CanViewExaminations(BasePermission):
    message = _("You may not view examinations.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may open the list of examinations."""
        return can_view_examinations(request.user)


class ExaminationPagination(PageNumberPagination):
    page_size = 50
    max_page_size = 50


class ListCreateExaminationView(generics.ListCreateAPIView):
    """
    The examinations the user may read, the latest first and in pages
    (see referee.permissions.viewable_examinations and
    referee.search.search_examinations for the criteria), read only.

    Examiners may record examinations for the licenses of their examiner
    group.
    """

    queryset = Examination.objects.all()
    pagination_class = ExaminationPagination

    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self) -> list[BasePermission]:
        """Pick the permission by method: view, edit for PATCH, model permissions."""
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated(), CanViewExaminations()]
        if self.request.method == "PATCH":
            return [IsAuthenticated(), CanEditExamination()]
        return [DjangoModelPermissions()]

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Use the list serializer to read and the full one to write."""
        if self.request.method in SAFE_METHODS:
            return ExaminationListSerializer
        return ExaminationSerializer

    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change the examination with the `id` sent.

        It takes the same fields as recording one (the candidate stays), and may
        be done by those who may record examinations (see
        referee.permissions.can_edit_examination).

        Args:
            request: The request with the id and the fields to change.
            *args: Positional arguments of the view.
            **kwargs: Keyword arguments of the view.

        Returns:
            The response with the changed examination.

        Raises:
            ValidationError: If no id is sent.
            PermissionDenied: If the user may not record examinations for the
                license.
        """
        pk = request.data.get("id")
        if not str(pk).isdigit():
            raise ValidationError({"id": [_("Send the id of the examination.")]})
        exam = get_object_or_404(viewable_examinations(request.user), pk=int(pk))
        self.check_object_permissions(request, exam)
        serializer = self.get_serializer(exam, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        license = serializer.validated_data.get("license")
        if license is not None and not can_examine(request.user, license):
            raise PermissionDenied(
                detail=_("You may not record examinations for this license.")
            )
        serializer.save()
        return Response(serializer.data)

    def get_queryset(self) -> QuerySet:
        """Give the examinations the user may see, filtered by the search."""
        if self.request.method not in SAFE_METHODS:
            return super().get_queryset()
        exams = viewable_examinations(self.request.user)
        exams = search_examinations(exams, self.request.query_params)
        return exams.select_related(
            "candidate__user",
            "license",
            "chief_examiner__user",
            "competition__event",
            "grade",
        ).order_by("-date", "-id")

    def perform_create(self, serializer: BaseSerializer) -> None:
        """Record the examination.

        Raises:
            PermissionDenied: If the user may not examine the license.
        """
        if not can_examine(self.request.user, serializer.validated_data["license"]):
            raise PermissionDenied(
                detail=_("You may not record examinations for this license.")
            )
        serializer.save()


class ExaminationOptionsView(APIView):
    """
    What the examination pages may offer the user: whether they may view
    the list (`can_view`), whether they may record examinations (`can_add`)
    and the licenses they may record them for.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Tell what the user may do with examinations, and for which licenses."""
        licenses = examinable_licenses(request.user)
        return Response(
            {
                "can_view": can_view_examinations(request.user),
                "can_add": request.user.has_perm("referee.add_examination")
                and licenses.exists(),
                "examinable_licenses": sorted(licenses.values_list("pk", flat=True)),
            }
        )


class CanEditExamination(BasePermission):
    message = _("You may not change this examination.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may record examinations."""
        return request.user.has_perm("referee.add_examination")

    def has_object_permission(
        self, request: Request, view: APIView, obj: Examination
    ) -> bool:
        """Allow those who may change the examination."""
        return can_edit_examination(request.user, obj)


class ExaminationDetailView(generics.RetrieveDestroyAPIView):
    """
    Read an examination the user may see (see ListCreateExaminationView), or
    delete one with the delete permission. Deleting only marks it deleted;
    superusers can restore it in the Django admin.
    """

    queryset = Examination.objects.all()

    def get_permissions(self) -> list[BasePermission]:
        """Require the right to view to read and to delete otherwise."""
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated(), CanViewExaminations()]
        return [IsAuthenticated(), CanDeleteExamination()]

    serializer_class = ExaminationDetailSerializer

    def get_queryset(self) -> QuerySet:
        """Give the examinations the user may read, all for other methods."""
        if self.request.method in SAFE_METHODS:
            return viewable_examinations(self.request.user)
        return super().get_queryset()

    def perform_destroy(self, instance: Examination) -> None:
        """Delete the examination softly, so that it can be restored."""
        instance.soft_delete()


class ListExaminationsView(generics.ListAPIView):
    """
    The logged-in referee's own examinations, without the internal note.
    """

    serializer_class = OwnExaminationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the user's own examinations with their grades."""
        user = self.request.user
        exam_grades = grades.with_user_roles(
            Grade.objects.select_related("referee", "event"), user
        )
        return Examination.objects.filter(candidate=user.referee).prefetch_related(
            Prefetch("grade", queryset=exam_grades)
        )


class CanConfirmAttendance(BasePermission):
    """
    Once the competition has started, the admins and head referees of the
    event and staff members may confirm the attendance; those who may grade
    at the event may read it and enter grades (see competition.grades).
    """

    message = _(
        "Only the admins and head referees of the event and System "
        "Administrators may confirm the attendance, once the competition has "
        "started."
    )

    def has_object_permission(
        self, request: Request, view: APIView, obj: Competition
    ) -> bool:
        """Allow opening the attendance to read and confirming it to change."""
        if request.method in SAFE_METHODS:
            return grades.can_open_attendance(request.user, obj) or (
                obj.start <= timezone.now()
                and viewed_competitions(request.user).filter(pk=obj.pk).exists()
            )
        return grades.can_confirm_attendance(request.user, obj)


class CompetitionAttendanceView(APIView):
    """
    Step 1 of confirming the attendance at a competition (see
    competition.attendance). GET lists the referees invited in the
    invitation sent last and those added, by surname, with their grades
    and exams; both steps use it. Viewers of the categories get only the
    names, roles and attendance. PUT saves who attended, who didn't show
    up and whose invitation is cancelled, and adds referees as attended.
    The response names the referees whose grade or exam was removed.
    """

    permission_classes = [IsAuthenticated, CanConfirmAttendance]
    http_method_names = ["get", "put", "options"]

    def get_competition(self) -> Competition:
        """Find the competition of the URL, checking the permission.

        Returns:
            The competition.
        """
        competition = get_object_or_404(
            Competition.objects.select_related("event"), pk=self.kwargs["pk"]
        )
        self.check_object_permissions(self.request, competition)
        return competition

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Show the attendance of the competition."""
        competition = self.get_competition()
        if not grades.can_open_attendance(request.user, competition):
            return Response(attendance.attendance_read_only(competition))
        return Response(attendance.attendance_overview(competition, request.user))

    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save the attendance of the competition.

        Returns:
            The attendance with the number of grades removed.

        Raises:
            ValidationError: If the attendance is invalid.
        """
        competition = self.get_competition()
        ensure_not_archived(competition.event)
        serializer = AttendanceFormSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            removed = attendance.save_attendance(
                competition,
                serializer.validated_data["referees"],
                serializer.validated_data["add"],
                user=request.user,
            )
        except attendance.AttendanceError as error:
            raise ValidationError({"referees": error.errors}) from error
        data = attendance.attendance_overview(competition, request.user)
        data["removed_grades"] = removed
        return Response(data)


class GradePagination(PageNumberPagination):
    """Pages of at most 100 grades: the 100 latest, then the next 100."""

    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 100


class RankingView(APIView):
    """
    The ranking of the referees by their grades, see competition.ranking.

    Query parameters, all optional:

    - `period`: one of competition.ranking.Period, the last 12 months if left
      out.
    - `category`: the id of a category, may be repeated; all if left out.
    - `details`: `true` adds the events and each referee's grade at them.

    `can_view_details` of the response tells whether the user may ask for
    them.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Give the ranking.

        Raises:
            PermissionDenied: If the user may not see it.
            ValidationError: If a query parameter is invalid.
        """
        details = request.query_params.get("details") == "true"
        may_view_details = ranking.can_view_ranking_details(request.user)
        if not ranking.can_view_ranking(request.user) or (
            details and not may_view_details
        ):
            raise PermissionDenied
        serializer = RankingQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        referees, events = ranking.ranking(
            serializer.validated_data["period"],
            serializer.validated_data["category"],
        )
        if details:
            return Response(
                {
                    "can_view_details": may_view_details,
                    "events": RankedEventSerializer(events, many=True).data,
                    "referees": DetailedRankingSerializer(referees, many=True).data,
                }
            )
        return Response(
            {
                "can_view_details": may_view_details,
                "referees": RankingSerializer(referees, many=True).data,
            }
        )


class GradeOptionsView(APIView):
    """What the grade pages may offer: whether to list all grades (`can_list`)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Tell whether the user may list all grades."""
        return Response({"can_list": can_list_grades(request.user)})


class ListCreateGradesView(generics.ListCreateAPIView):
    """
    GET lists the grades, the latest first and in pages (criteria: see
    competition.grade_search). Everyone logged in gets the grades with a
    score and minimal information: the score, the referee and the event.
    Staff members and the admins and observers of a category (see
    competition.permissions.can_list_grades) get every grade with all
    details they may read (see GradeSerializer for the notes).

    POST saves the grades of a competition, step 2 of the attendance form
    (see competition.attendance): `competition` and `referees`, the grades,
    notes and exam results, all or nothing. Those who may grade at the event
    may; the response is the attendance overview.
    """

    permission_classes = [IsAuthenticated]
    pagination_class = GradePagination
    http_method_names = ["get", "post", "head", "options"]

    @cached_property
    def may_list_all(self) -> bool:
        """Whether the user gets every grade with all details."""
        return can_list_grades(self.request.user)

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Pick the serializer: to create, the full one to list, else the public one."""
        if self.request.method == "POST":
            return CreateGradesSerializer
        if self.may_list_all:
            return GradeSerializer
        return PublicGradeSerializer

    def get_queryset(self) -> QuerySet:
        """Give the visible grades that match the search, newest first."""
        found = search_grades(
            grades.visible_grades(self.request.user), self.request.query_params
        )
        if not self.may_list_all:
            found = found.filter(grade__isnull=False)
        return found.order_by("-date", "-pk")

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create the grades of the competition's referees.

        Raises:
            PermissionDenied: If the user may not open the attendance.
            ValidationError: If the grades are invalid.
        """
        serializer = CreateGradesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        competition = serializer.validated_data["competition"]
        if not grades.can_open_attendance(request.user, competition):
            raise PermissionDenied(detail=CanConfirmAttendance.message)
        ensure_not_archived(competition.event)
        try:
            attendance.save_grades(
                competition, serializer.validated_data["referees"], request.user
            )
        except attendance.AttendanceError as error:
            raise ValidationError({"referees": error.errors}) from error
        # Grades are created, changed and removed together: 200, not 201.
        return Response(attendance.attendance_overview(competition, request.user))


class OwnGradesView(generics.ListAPIView):
    """The logged-in referee's own grades, with all details and their personal notes."""

    serializer_class = GradeSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet:
        """Give the user's own grades."""
        return grades.visible_grades(self.request.user).filter(
            referee__user=self.request.user
        )


# Who may change which field of a grade.
GRADE_FIELD_RULES = {
    "grade": grades.can_change_grade,
    "feedback_note": grades.can_change_grade,
    "admin_note": grades.can_change_admin_note,
    "personal_note": grades.can_edit_personal_note,
}


class GradePermission(BasePermission):
    """
    Everyone logged in may read a grade, with the details they may see (see
    GradeDetailView). Changing it takes those who manage the grade (see
    grades.can_manage_grade) and checks each field sent against
    GRADE_FIELD_RULES; deleting it takes the delete permission.
    """

    message = _("You may not change this grade.")

    def has_object_permission(
        self, request: Request, view: APIView, obj: Grade
    ) -> bool:
        """Allow reading to all and changing to those who manage the grade.

        Changing a field needs the right to it; deleting needs the right to
        delete.
        """
        user = request.user
        if request.method in SAFE_METHODS:
            return True
        if not grades.can_manage_grade(user, obj):
            return False
        if request.method == "DELETE":
            return user.has_perm("competition.delete_grade")
        fields = GRADE_FIELD_RULES.keys() & request.data.keys()
        allowed = {f for f, rule in GRADE_FIELD_RULES.items() if rule(user, obj)}
        return bool(allowed) and fields <= allowed


class OwnGradeNoteView(generics.UpdateAPIView):
    """The graded referee changes the personal note of their own grade."""

    serializer_class = GradeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["patch", "options"]

    def get_queryset(self) -> QuerySet:
        """Give the user's own grades."""
        return grades.visible_grades(self.request.user).filter(
            referee__user=self.request.user
        )

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Change the personal note.

        Raises:
            ValidationError: If other fields are sent.
        """
        if set(self.request.data.keys()) - {"personal_note"}:
            raise ValidationError(
                {"detail": [_("Only the personal note can be changed here.")]}
            )
        serializer.save()


class GradeDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Read a grade, change the parts the user may change, or delete it.
    Everyone logged in reads a grade with a score with minimal information;
    those who manage it (see grades.can_manage_grade) get all details they
    may read. A new grade value records the user as the one who entered it.
    Deleting only marks the grade deleted; superusers can restore it in the
    Django admin.
    """

    permission_classes = [IsAuthenticated, GradePermission]
    http_method_names = ["get", "patch", "delete", "options"]
    #: Whether the user manages the grade, set once it is loaded.
    manages = False

    def get_queryset(self) -> QuerySet:
        """Give the grades the user may see."""
        return grades.visible_grades(self.request.user)

    def get_object(self) -> Grade:
        """Find the grade.

        One without a value is hidden from those who may not manage it.

        Raises:
            Http404: If the grade is hidden from the user.
        """
        grade = super().get_object()
        self.manages = grades.can_manage_grade(self.request.user, grade)
        if grade.grade is None and not self.manages:
            raise Http404
        return grade

    def get_serializer_class(self) -> type[BaseSerializer]:
        """Use the full serializer to manage the grade, else the public one."""
        if self.manages:
            return GradeSerializer
        return PublicGradeSerializer

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Change the grade.

        Changing the value needs a problem-free grade of the event, and records
        who entered it.

        Raises:
            ValidationError: If the event cannot be graded for the referee.
        """
        grade = serializer.instance
        if grade.event is not None:
            ensure_not_archived(grade.event)
        value = serializer.validated_data.get("grade", grade.grade)
        if value != grade.grade and grade.event is not None:
            problem = grades.grade_problem(grade.event, grade.referee)
            if problem is not None:
                raise ValidationError({"grade": [problem]})
            serializer.save(entered_by=self.request.user)
        else:
            serializer.save()

    def perform_destroy(self, instance: Grade) -> None:
        """Delete the grade softly, unless its event is archived."""
        if instance.event is not None:
            ensure_not_archived(instance.event)
        instance.soft_delete()


class ContestFeedbackListView(generics.ListCreateAPIView):
    """
    GET lists the contest feedback the user may read (see
    competition.feedback), the latest first and in pages, optionally of one
    `event`, `competition` or `referee`, or with `own` only those about the
    user.

    POST saves an entry. Sending the same `client_id` again returns the entry
    saved before with status 200.
    """

    serializer_class = ContestFeedbackSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = GradePagination

    def get_queryset(self) -> QuerySet:
        """Give the readable entries that match the criteria.

        Raises:
            ValidationError: If a criterion is not a number.
        """
        entries = feedback.visible_feedback(self.request.user)
        for name, lookup in (
            ("event", "competition__event"),
            ("competition", "competition"),
            ("referee", "referee"),
        ):
            value = self.request.query_params.get(name)
            if value:
                if not value.isdecimal():
                    raise ValidationError({name: [_("Enter a number.")]})
                entries = entries.filter(**{lookup: value})
        if self.request.query_params.get("own"):
            entries = entries.filter(referee__user=self.request.user)
        return entries

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Save an entry, once for each `client_id`.

        Raises:
            PermissionDenied: If the user may not give feedback at the event.
            ValidationError: If the entry is invalid.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        competition = serializer.validated_data["competition"]
        if not feedback.may_give_feedback(request.user, competition.event):
            raise PermissionDenied(
                _("You may not give feedback at this event."),
            )
        ensure_not_archived(competition.event)
        client_id = serializer.validated_data.get("client_id")
        if client_id is None:
            serializer.save(author=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        entry, created = ContestFeedback.all_objects.get_or_create(
            client_id=client_id,
            defaults={**serializer.validated_data, "author": request.user},
        )
        if entry.author_id != request.user.pk:
            raise ValidationError({"client_id": [_("This id is taken.")]})
        return Response(
            self.get_serializer(entry).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class OwnFeedbackView(generics.ListAPIView):
    """
    All contest feedback about the logged-in referee that they may read, the
    latest first. Not in pages, as it is shown with their grades.
    """

    serializer_class = ContestFeedbackSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self) -> QuerySet:
        """Give the readable entries about the user."""
        return feedback.visible_feedback(self.request.user).filter(
            referee__user=self.request.user
        )


class ContestFeedbackFormView(APIView):
    """
    What the feedback form needs for the `competition`: its event and start,
    and the referees the user may give feedback on.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Give the competition and its referees.

        Raises:
            Http404: If there is no such competition.
            PermissionDenied: If the user may not give feedback at the event.
        """
        value = request.query_params.get("competition", "")
        if not value.isdecimal():
            raise Http404
        competition = get_object_or_404(
            Competition.objects.select_related("event").exclude(
                event__status=Event.Status.DELETED
            ),
            pk=value,
        )
        if not feedback.may_give_feedback(request.user, competition.event):
            raise PermissionDenied(_("You may not give feedback at this event."))
        referees = feedback.assessable_referees(competition, request.user)
        return Response(
            {
                "competition": competition.pk,
                "event": competition.event_id,
                "event_name": competition.event.name,
                "start": competition.start,
                "referees": RefereeOptionSerializer(referees, many=True).data,
            }
        )


class ContestFeedbackDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Read, change or delete one contest feedback entry (see
    competition.feedback). Deleting only marks it deleted.
    """

    serializer_class = ContestFeedbackSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self) -> QuerySet:
        """Give the entries the user may read."""
        return feedback.visible_feedback(self.request.user)

    def perform_update(self, serializer: BaseSerializer) -> None:
        """Change the entry.

        Raises:
            PermissionDenied: If the user may not change it.
        """
        entry = serializer.instance
        if not feedback.can_change_feedback(self.request.user, entry):
            raise PermissionDenied(_("You may not change this feedback."))
        ensure_not_archived(entry.competition.event)
        serializer.save()

    def perform_destroy(self, instance: ContestFeedback) -> None:
        """Delete the entry softly.

        Raises:
            PermissionDenied: Without the delete permission.
        """
        if not self.request.user.has_perm("competition.delete_contestfeedback"):
            raise PermissionDenied(_("You may not delete this feedback."))
        ensure_not_archived(instance.competition.event)
        instance.soft_delete()
