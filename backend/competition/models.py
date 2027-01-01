import uuid
from datetime import datetime
from typing import Any
from typing import Self

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from helper.models import Address
from helper.models import Category
from helper.models import Location
from helper.models import SoftDeleteModel
from referee.models import Referee
from referee.models import RefereeLicense


class CompetitionCategory(Category):
    """
    Category of a competition. Members of the `admins` group manage
    competitions of this category; members of the `observers` group may view
    them and their applications. Members of the `viewers` group may only read
    the applications, invitations and attendance of its events.
    """

    members = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="member_categories",
        verbose_name=_("Member group"),
    )
    admins = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="administered_categories",
        verbose_name=_("Admin group"),
    )
    observers = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="observed_categories",
        verbose_name=_("Observer group"),
    )
    viewers = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="viewed_categories",
        verbose_name=_("Viewer group"),
    )

    class Meta:
        verbose_name = _("Competition category")
        verbose_name_plural = _("Competition categories")
        permissions = [
            ("manage_all_categories", _("Can act in all categories")),
        ]


class Event(models.Model):
    """
    Event class to store event details.

    The status decides where the event is shown: the overview lists only
    active events. Hidden and preview events are reached by their link.
    Events are not removed from the database: deleting or archiving one sets
    its status. `deleted_at` records when an event was deleted; it is set
    and cleared with the status. Superusers restore deleted events in the
    Django admin; those who may delete an event may also set it back to
    active (see api.views.EventStatusView).
    """

    class Status(models.IntegerChoices):
        DELETED = -2, _("Deleted")
        ARCHIVED = -1, _("Archived")
        ACTIVE = 0, _("Active")
        HIDDEN = 1, _("Hidden")
        PREVIEW = 2, _("Preview")

    name = models.CharField(max_length=240, verbose_name=_("Name"))
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField(blank=True, null=True, default=None)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    creator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="event_created",
    )
    info = models.TextField(verbose_name=_("Information"), blank=True)
    slug = models.SlugField(unique_for_year="start")
    status = models.SmallIntegerField(
        verbose_name=_("Status"),
        choices=Status,
        default=Status.ACTIVE,
        db_index=True,
    )
    deleted_at = models.DateTimeField(
        verbose_name=_("Deleted"),
        null=True,
        blank=True,
        editable=False,
        help_text=_("When the event was deleted."),
    )

    class Meta:
        ordering = ["start", "end", "name"]
        verbose_name = _("Event")
        verbose_name_plural = _("Events")

    def __str__(self) -> str:
        """
        Return the name as the string representation.
        """
        return f"{self.name}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save the event, keeping `deleted_at` in step with the status.

        Args:
            *args: Arguments of the save.
            **kwargs: Keyword arguments of the save.
        """
        deleted = self.status == self.Status.DELETED
        if deleted != (self.deleted_at is not None):
            self.deleted_at = timezone.now() if deleted else None
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "deleted_at"}
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        """Give the URL of the event's page."""
        return reverse(
            "event-detail", kwargs={"year": self.start.year, "slug": self.slug}
        )

    @classmethod
    def create(cls, name: str, start: datetime, **kwargs: Any) -> Self:
        """Create an event with a slug that is free for its year.

        Args:
            name: The name of the event.
            start: The start of the event.
            **kwargs: The other fields. A `slug` is used instead of one made from
                the name.

        Returns:
            The new event.
        """
        slug = kwargs.pop("slug", None) or slugify(name)
        qs = Event.objects.filter(slug=slug).filter(start__year=start.year)
        if qs.count() > 0:
            slug += f"-{qs.count()}"
        return Event.objects.create(name=name, start=start, slug=slug, **kwargs)

    def archive(self) -> None:
        """Archive the event: it stays in the database with its data."""
        self.status = self.Status.ARCHIVED
        self.save(update_fields=["status", "modified"])

    def mark_deleted(self) -> None:
        """Mark the event as deleted by setting its status.

        The event and its applications, attendance and grades stay in the
        database.
        """
        self.status = self.Status.DELETED
        self.save(update_fields=["status", "modified"])

    def restore(self) -> None:
        """Restore a deleted event; it becomes active again."""
        self.status = self.Status.ACTIVE
        self.save(update_fields=["status", "modified"])

    @property
    def date(self) -> str:
        """Give the date or the period of the event as text."""
        if self.end is None:
            return f"{self.start:%d %b %Y}"
        return f"{self.start:%d %b %Y} - {self.end:%d %b %Y}"


class Competition(models.Model):
    event = models.ForeignKey(
        Event,
        related_name="competitions",
        on_delete=models.CASCADE,
    )
    invitor = models.ForeignKey(Referee, on_delete=models.PROTECT)
    minimum_level = models.ForeignKey(
        RefereeLicense,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("Minimum license"),
        help_text=_("Leave empty to also accept candidates without a license."),
    )
    desired_level = models.ForeignKey(
        RefereeLicense,
        on_delete=models.PROTECT,
        related_name="+",
    )
    start = models.DateTimeField(db_index=True)
    duration = models.DurationField()
    competition_fields = models.IntegerField(
        validators=[MaxValueValidator(25), MinValueValidator(0)],
        blank=True,
        null=True,
    )
    category = models.ManyToManyField(CompetitionCategory, verbose_name=_("Category"))
    info = models.TextField(verbose_name=_("Information"), blank=True)
    referees = models.IntegerField(
        verbose_name=_("Number of referees"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        blank=True,
        null=True,
    )
    observers = models.IntegerField(
        verbose_name=_("Number of observers"),
        validators=[MinValueValidator(0), MaxValueValidator(25)],
        blank=True,
        null=True,
    )
    application_open = models.DateTimeField(
        verbose_name=_("Registration opens"), blank=True, null=True
    )
    application_close = models.DateTimeField(
        verbose_name=_("Registration closes"), blank=True, null=True
    )
    application = models.BooleanField(
        verbose_name=_("Allow registration"), default=True
    )
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start", "referees"]
        verbose_name = _("Competition")
        verbose_name_plural = _("Competitions")

    def __str__(self) -> str:
        """Describe the competition by its event's name and the date."""
        return f"{self.event.name} ({self.start.date()})"

    @property
    def registration_closes(self) -> datetime:
        """Give the end of the registration period.

        Returns:
            The closing date if one is set, otherwise the start of the
            competition.
        """
        return self.application_close or self.start

    def registration_open(self) -> bool:
        """Tell whether registration is open now.

        Without an opening date it is open right away; without a closing date it
        stays open until the competition starts.

        Returns:
            True if registration is open.
        """
        if not self.application:
            return False
        now = timezone.now()
        if self.application_open is not None and now < self.application_open:
            return False
        return now <= self.registration_closes

    def is_eligible(self, user: Referee) -> bool:
        """Check whether the referee holds the minimum license or a higher one.

        Without a minimum license everyone is eligible, also candidates who don't
        have a license yet.

        Args:
            user: The referee.

        Returns:
            True if the referee is eligible.
        """
        if self.minimum_level is None:
            return True
        return user.is_qualified(self.minimum_level)

    def application_allowed(self, user: Referee | None = None) -> bool:
        """Check whether application is possible now.

        Args:
            user: The referee to check for, if one is given.

        Returns:
            True if applying is possible.
        """
        if not self.registration_open():
            return False
        return user is None or self.is_eligible(user)


class Accommodation(models.Model):
    class RoomType(models.IntegerChoices):
        PRIVATE = 0, _("Private")
        SINGLE_S = 1, _("Single room (surcharge)")
        DOUBLE = 2, _("Double room")
        TRIPLE = 3, _("Triple room")
        SINGLE = 10, _("Single room")
        DORM = 11, _("Dorm")

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="accommodations"
    )
    name = models.CharField(max_length=240, verbose_name=_("Name of accommodation"))
    # When the accommodation is available. Requests ask for days: their
    # arrival and departure must fall on the days of these times.
    start = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Earliest check-in")
    )
    end = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Latest check-out")
    )
    type = models.IntegerField(
        verbose_name=_("Room type"),
        choices=RoomType,
        default=RoomType.DOUBLE,
    )
    info = models.TextField(verbose_name=_("Information"), blank=True)
    address = models.ForeignKey(Address, on_delete=models.PROTECT)

    class Meta:
        ordering = ["start", "end", "name"]
        verbose_name = _("Accommodation")
        verbose_name_plural = _("Accommodations")

    def __str__(self) -> str:
        """Return the name of the accommodation."""
        return self.name


class AccommodationRequest(models.Model):
    """
    The accommodation a referee asks for at an event: one of its offers, or
    none (`accommodation` empty) when they don't need one. A referee has one
    request per event, which all their applications for its competitions
    point to (see competition.accommodation).
    """

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="accommodation_requests"
    )
    referee = models.ForeignKey(
        Referee, on_delete=models.CASCADE, related_name="accommodation_requests"
    )
    accommodation = models.ForeignKey(
        Accommodation,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="requests",
        verbose_name=_("Accommodation"),
    )
    arrival = models.DateField(verbose_name=_("Arrival day"), blank=True, null=True)
    departure = models.DateField(verbose_name=_("Departure day"), blank=True, null=True)
    remark = models.TextField(verbose_name=_("Remark"), blank=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event", "referee"]
        verbose_name = _("Accommodation request")
        verbose_name_plural = _("Accommodation requests")
        constraints = [
            models.UniqueConstraint(
                fields=["event", "referee"], name="one_accommodation_request"
            )
        ]

    def __str__(self) -> str:
        """Describe the request by event and referee."""
        return f"{self.event.name}: {self.referee.name}"


class Application(models.Model):
    class Status(models.IntegerChoices):
        NOSHOW = -4, _("No show")
        DECLINED = -3, _("Declined")
        CANCELLED = -2, _("Cancelled")
        NOTSELECTED = -1, _("Not selected")
        APPLIED = 0, _("Applied")
        SELECTED = 1, _("Selected")
        INVITED = 2, _("Invited")
        PARTICIPATED = 3, _("Participated")

    user = models.ForeignKey(Referee, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    accommodation_request = models.ForeignKey(
        "AccommodationRequest",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="applications",
        verbose_name=_("Accommodation request"),
    )
    competition = models.ForeignKey(
        Competition,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    status = models.IntegerField(choices=Status, default=Status.APPLIED)

    class Meta:
        order_with_respect_to = "user"
        verbose_name = _("Application")
        verbose_name_plural = _("Applications")
        permissions = [
            ("apply_competition", _("Can apply for competitions")),
            ("purge_application", _("Can delete applications from the database")),
        ]

    def __str__(self) -> str:
        """Describe the application by event, date and referee."""
        return (
            f"Application: {self.competition.event.name} "
            f"({self.competition.start.date()}) by {self.user.name}"
        )

    def can_be_cancelled(self) -> bool:
        """Tell whether the referee may still withdraw the application.

        That is possible until an invitation is sent, which invites or declines
        it.

        Returns:
            True if it can be cancelled.
        """
        return self.status in (
            self.Status.APPLIED,
            self.Status.SELECTED,
            self.Status.NOTSELECTED,
        )


# The most travel groups an invitation can have.
MAX_TRAVEL_GROUPS = 20


class Invitation(models.Model):
    """
    Invitation of referees to a competition, prepared and sent by its
    invitor. An invitation is a draft until it is sent. Changes after
    sending go into a new invitation that points to the one sent before.
    """

    competition = models.ForeignKey(
        Competition,
        verbose_name=_("Competition"),
        on_delete=models.CASCADE,
        related_name="invitations",
        blank=True,
        null=True,
    )
    previous_invitation = models.OneToOneField(
        "self",
        on_delete=models.SET_NULL,
        verbose_name=_("Previous invitation"),
        blank=True,
        null=True,
        related_name="updated_invitation",
        related_query_name="update",
    )
    invited = models.ManyToManyField(
        Application,
        verbose_name=_("Invited"),
        related_name="invitation",
        related_query_name="invitation",
        through="InvitedReferee",
        blank=True,
    )
    send_copy = models.ManyToManyField(
        User, blank=True, verbose_name=_("Further recipients (users)")
    )
    copy_emails = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Further recipients (e-mail addresses)"),
    )
    subject = models.CharField(max_length=240)
    message = models.TextField(blank=True)
    # The number of travel groups (carpools) the invitor set up: the invited
    # referees can be assigned to group 1 to this number.
    travel_groups = models.PositiveSmallIntegerField(
        default=0,
        validators=[MaxValueValidator(MAX_TRAVEL_GROUPS)],
        verbose_name=_("Travel groups"),
    )
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    sent = models.DateTimeField(blank=True, null=True)
    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="+",
        verbose_name=_("Sent by"),
    )
    # False when the invitor sent the invitation from their own mail program
    # and only marked it as sent here.
    emailed = models.BooleanField(default=True, verbose_name=_("Sent by e-mail"))

    class Meta:
        ordering = ["created", "sent"]
        permissions = [
            ("invite_any_competition", _("Can invite for any competition")),
        ]

    def __str__(self) -> str:
        """Describe the invitation by id and subject."""
        return f"Invitation {self.pk}: {self.subject}"

    @property
    def is_sent(self) -> bool:
        """Tell whether the invitation was sent."""
        return self.sent is not None

    @property
    def head_referee(self) -> Referee | None:
        """The referee invited as head referee, if there is one."""
        invited = (
            self.invited_referees.filter(role=InvitedReferee.Role.HEAD_REFEREE)
            .select_related("application__user__user")
            .first()
        )
        return invited.application.user if invited is not None else None


class InvitedReferee(models.Model):
    """
    An application invited with an invitation, and the role the referee
    has in it. Every invitation has at most one head referee.
    """

    class Role(models.TextChoices):
        REFEREE = "referee", _("Referee")
        HEAD_REFEREE = "head_referee", _("Head referee")
        OBSERVER = "observer", _("Observer")
        CANDIDATE = "candidate", _("Candidate")
        EXAM_CANDIDATE = "exam_candidate", _("Exam candidate")
        SPORT_COMMISSIONER = "sport_commissioner", _("Sport commissioner")

    invitation = models.ForeignKey(
        Invitation,
        on_delete=models.CASCADE,
        related_name="invited_referees",
        verbose_name=_("Invitation"),
    )
    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="invited_as",
        verbose_name=_("Application"),
    )
    role = models.CharField(
        max_length=20,
        choices=Role,
        default=Role.REFEREE,
        verbose_name=_("Role"),
    )
    # Number of the travel group (carpool) of the referee, if they are in one.
    travel_group = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_TRAVEL_GROUPS)],
        verbose_name=_("Travel group"),
    )

    class Meta:
        verbose_name = _("Invited referee")
        verbose_name_plural = _("Invited referees")
        constraints = [
            models.UniqueConstraint(
                fields=["invitation", "application"],
                name="unique_invited_application",
            ),
            models.UniqueConstraint(
                fields=["invitation"],
                condition=models.Q(role="head_referee"),
                name="one_head_referee_per_invitation",
                violation_error_message=_("Only one head referee can be selected."),
            ),
        ]

    def __str__(self) -> str:
        """Describe the invited referee by name and role."""
        return f"{self.application.user.name} ({self.get_role_display()})"

    @property
    def competition(self) -> Competition:
        """Give the competition of the invitation."""
        return self.invitation.competition


class Grade(SoftDeleteModel):
    """
    The grade a referee got for their work at an event, entered by a head
    referee of the event or a staff member once the referee's attendance
    is confirmed. A referee gets at most one grade per event, however many
    days it lasts, and not every referee gets one. The value may be empty,
    for a grade that holds only notes. An exam links to a grade
    (Examination.grade) and its notes are the grade's; an exam taken at
    the event links to this one. Grades of exams held outside an event
    have no event.

    The notes are read by different people (see competition.grades): the
    administrative note by the admins of the event's categories, its head
    referees and staff members, the feedback from the head referee also by
    the graded referee, and the personal note only by the referee, who
    alone may change it.

    Deleting a grade only marks it deleted (see SoftDeleteModel); superusers
    can restore it, and it is deleted for good a year later.
    """

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="grades",
        verbose_name=_("Event"),
        null=True,
        blank=True,
        help_text=_("Empty for the grade of an exam held outside an event."),
    )
    referee = models.ForeignKey(
        Referee,
        on_delete=models.CASCADE,
        related_name="grades",
        verbose_name=_("Referee"),
    )
    grade = models.DecimalField(
        verbose_name=_("Grade"),
        max_digits=4,
        decimal_places=2,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        null=True,
        blank=True,
        help_text=_("Empty for a grade that holds only notes."),
    )
    entered_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Entered by"),
    )
    admin_note = models.TextField(verbose_name=_("Administrative note"), blank=True)
    feedback_note = models.TextField(
        verbose_name=_("Note from the head referee"), blank=True
    )
    personal_note = models.TextField(verbose_name=_("Personal note"), blank=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-event__start", "referee__user__last_name"]
        verbose_name = _("Grade")
        verbose_name_plural = _("Grades")
        permissions = [
            ("grade_all_events", _("Can grade and confirm attendance at any event")),
            (
                "edit_locked_records",
                _("Can change grades and exams after the edit window"),
            ),
            # Granted by the groups "Ranking Viewer" and "Detailed Ranking
            # Viewer" (see competition.ranking).
            ("view_ranking", _("Can view the ranking")),
            ("view_detailed_ranking", _("Can view the ranking by event")),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "referee"],
                condition=models.Q(deleted_at__isnull=True),
                name="one_grade_per_event_and_referee",
                violation_error_message=_("A referee gets only one grade per event."),
            ),
            models.CheckConstraint(
                condition=models.Q(grade__isnull=True)
                | models.Q(grade__gte=1) & models.Q(grade__lte=10),
                name="grade_between_1_and_10",
            ),
        ]

    def __str__(self) -> str:
        """Describe the grade by event, referee and value."""
        where = self.event if self.event is not None else _("Examination")
        return f"{where}: {self.referee.name} ({self.grade})"


def _rating(label: str, steps: int) -> models.PositiveSmallIntegerField:
    """A criterion of the contest feedback: 0 to `steps`, empty if not rated."""
    return models.PositiveSmallIntegerField(
        verbose_name=label,
        null=True,
        blank=True,
        validators=[MaxValueValidator(steps)],
    )


class ContestFeedback(SoftDeleteModel):
    """
    Feedback on how a referee did in one contest, entered on the spot by a
    head referee or an observer of the event (see competition.feedback).
    It is independent of the referee's grade for the event: a referee can
    get any number of them, and no grade is calculated from them.

    Each criterion is rated on a scale with a half step between two named
    positions, from 0 up to the number in RATINGS; empty means not rated.
    The best position differs from one criterion to the next. The contest
    is described as far as it is known, without the contestants' names.
    """

    # The criteria and the highest step of each. The named positions are
    # the even steps.
    RATINGS = {
        # Wrong person, wrong score, right but hesitant, right.
        "score": 6,
        # Too early, just right, too late or missed.
        "penalty": 4,
        # Too close, just right, too far.
        "positioning": 4,
        # Too hesitant, just right, too forceful.
        "voice": 4,
        # Hesitant, unclear form, good, held too long.
        "gestures": 6,
        # No communication, takes input, good two-way.
        "teamwork": 4,
        # Not good, OK, good, exceptional.
        "overall": 6,
    }

    competition = models.ForeignKey(
        Competition,
        on_delete=models.CASCADE,
        related_name="feedback",
        verbose_name=_("Competition"),
    )
    referee = models.ForeignKey(
        Referee,
        on_delete=models.CASCADE,
        related_name="contest_feedback",
        verbose_name=_("Referee"),
    )
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Author"),
    )
    # Chosen by the client, so that sending an entry again does not add it twice.
    client_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    mat = models.PositiveSmallIntegerField(verbose_name=_("Mat"), null=True, blank=True)
    contest_number = models.PositiveIntegerField(
        verbose_name=_("Contest number"), null=True, blank=True
    )
    contest_label = models.CharField(
        verbose_name=_("Contest description"), max_length=100, blank=True
    )
    # The id of the contest in JudoManager, if it was picked from there.
    jm_contest_id = models.PositiveIntegerField(
        verbose_name=_("JudoManager contest id"), null=True, blank=True
    )
    score = _rating(_("Score"), RATINGS["score"])
    penalty = _rating(_("Penalty"), RATINGS["penalty"])
    positioning = _rating(_("Positioning"), RATINGS["positioning"])
    voice = _rating(_("Voice"), RATINGS["voice"])
    gestures = _rating(_("Gestures"), RATINGS["gestures"])
    teamwork = _rating(_("Teamwork"), RATINGS["teamwork"])
    overall = _rating(_("Overall"), RATINGS["overall"])
    comment = models.TextField(verbose_name=_("Comment"), blank=True, max_length=4000)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created", "-pk"]
        verbose_name = _("Contest feedback")
        verbose_name_plural = _("Contest feedback")
        # The names are repeated here as the class body of Meta can't see RATINGS.
        constraints = [
            models.CheckConstraint(
                condition=models.Q((f"{name}__isnull", True))
                | models.Q((f"{name}__lte", steps)),
                name=f"feedback_{name}_in_range",
            )
            for name, steps in (
                ("score", 6),
                ("penalty", 4),
                ("positioning", 4),
                ("voice", 4),
                ("gestures", 6),
                ("teamwork", 4),
                ("overall", 6),
            )
        ]

    def __str__(self) -> str:
        """Describe the feedback by event and referee."""
        return f"{self.competition.event}: {self.referee.name}"


class ExpenseSettings(models.Model):
    """
    Settings of the expense form of an event. `split` divides the grand total
    of all referees' expenses among that many payers (see competition.expense_math).
    """

    event = models.OneToOneField(
        Event, on_delete=models.CASCADE, related_name="expense_settings"
    )
    split = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Split"),
        help_text=_("Divide the total by this number; empty for no split."),
    )

    class Meta:
        verbose_name = _("Expense settings")
        verbose_name_plural = _("Expense settings")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(split__isnull=True) | models.Q(split__gte=2),
                name="expense_split_at_least_2",
            )
        ]

    def __str__(self) -> str:
        """Describe the settings by event."""
        return f"{self.event}: {self.split or '-'}"


class Expense(models.Model):
    """
    The expenses of a referee at an event: travel, meals and accommodation,
    and one amount per competition day (see ExpenseDay). An amount of None
    is empty, 0 is shown as a dash.

    Both the head referee and the referee must confirm a row (see
    competition.expense_flow). `locked_fields` names the fields the referee
    may not change; they are set when the confirmation is requested.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        REQUESTED = "requested", _("Confirmation requested")
        REFEREE_CHANGED = "referee_changed", _("Changed by the referee")
        CONFIRMED = "confirmed", _("Confirmed")

    # The fields with an amount of their own; days are rows of ExpenseDay.
    AMOUNT_FIELDS = ("travel", "meals", "accommodation")

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="expenses")
    referee = models.ForeignKey(
        Referee, on_delete=models.PROTECT, related_name="expenses"
    )
    travel = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=_("Travel")
    )
    meals = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=_("Meals")
    )
    accommodation = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Accommodation"),
    )
    status = models.CharField(
        max_length=20, choices=Status, default=Status.DRAFT, verbose_name=_("Status")
    )
    # Names of the fields the referee may not change: "travel", "meals",
    # "accommodation" or "day:<competition id>".
    locked_fields = models.JSONField(default=list, blank=True)
    iban_requested = models.BooleanField(default=False)
    requested_at = models.DateTimeField(null=True, blank=True)
    referee_confirmed_at = models.DateTimeField(null=True, blank=True)
    head_confirmed_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event", "referee__user__last_name", "referee__user__first_name"]
        verbose_name = _("Expense")
        verbose_name_plural = _("Expenses")
        constraints = [
            models.UniqueConstraint(
                fields=["event", "referee"], name="one_expense_per_event_and_referee"
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(travel__isnull=True) | models.Q(travel__gte=0))
                    & (models.Q(meals__isnull=True) | models.Q(meals__gte=0))
                    & (
                        models.Q(accommodation__isnull=True)
                        | models.Q(accommodation__gte=0)
                    )
                ),
                name="expense_amounts_not_negative",
            ),
        ]

    def __str__(self) -> str:
        """Describe the expense by event and referee."""
        return f"{self.event}: {self.referee.name}"


class ExpenseDay(models.Model):
    """
    The amount a referee claims for a competition day. There is a row only
    for days the referee is present or entered an amount for.
    """

    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name="days")
    competition = models.ForeignKey(
        Competition, on_delete=models.CASCADE, related_name="+"
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        verbose_name = _("Expense of a day")
        verbose_name_plural = _("Expenses of days")
        constraints = [
            models.UniqueConstraint(
                fields=["expense", "competition"], name="one_expense_per_day"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="expense_day_not_negative"
            ),
        ]

    def __str__(self) -> str:
        """Describe the amount by referee and day."""
        return f"{self.expense}: {self.competition_id} {self.amount}"
