"""
The ranking of the referees by their grades.

A referee is ranked by the average of their grades, then by the number of
graded events. Referees equal in both share a position, and the following
positions are skipped (1, 2, 2, 4). The average is rounded to AVERAGE_STEP
before it is compared, so referees whose averages look the same are ranked
by the number of events. The referees listed are those recorded as having
attended an event that counts; an invitation or application alone is not
enough. Those without a grade that counts share the last place.

An event counts if it starts within the period, has one of the categories and
was not deleted. Only grades with a number count, given for such an event
which the referee attended. Grades of exams held outside an event
have no event and so no category or date to filter by. Hidden and deleted
accounts are not listed, and of those without a grade no deactivated ones.

Every logged-in user may see the ranking; the grade of each event only the
admins, observers and viewers of a category and those who act in all
categories.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from dataclasses import field
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from decimal import ROUND_HALF_UP
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from django.db.models import Exists
from django.db.models import OuterRef
from django.db.models import QuerySet
from django.utils import timezone

from accounts.users import display_name
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import Event
from competition.models import Grade
from competition.permissions import observed_categories
from referee.models import Referee

if TYPE_CHECKING:
    from django.contrib.auth.models import User

AVERAGE_STEP = Decimal("0.1")


class Period(StrEnum):
    """The time the ranking covers, by the day the event starts."""

    CURRENT_YEAR = "current_year"
    LAST_YEAR = "last_year"
    CURRENT_AND_LAST_YEAR = "current_and_last_year"
    ROLLING_12_MONTHS = "rolling_12_months"
    ROLLING_24_MONTHS = "rolling_24_months"


DEFAULT_PERIOD = Period.ROLLING_12_MONTHS


def can_view_ranking(user: User) -> bool:
    """Tell whether the user may see the ranking: every logged-in user."""
    return user is not None and user.is_authenticated and user.is_active


def can_view_ranking_details(user: User) -> bool:
    """Tell whether the user may see the grade of each event in the ranking.

    The admins, observers and viewers of a category may, and those who act in
    all categories.
    """
    if not can_view_ranking(user):
        return False
    return (
        observed_categories(user).exists()
        or CompetitionCategory.objects.filter(viewers__in=user.groups.all()).exists()
    )


def _years_before(day: date, years: int) -> date:
    """Give the same date `years` before, 28 February for a 29th."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def period_days(period: Period, today: date) -> tuple[date, date]:
    """Give the first and the last day of the period.

    Rolling periods end today and start the day after the same date 12 or 24
    months ago. Periods of the current year end today.

    Args:
        period: The period.
        today: The current day.

    Returns:
        The first and the last day, both included.
    """
    year = today.year
    match period:
        case Period.CURRENT_YEAR:
            return date(year, 1, 1), today
        case Period.LAST_YEAR:
            return date(year - 1, 1, 1), date(year - 1, 12, 31)
        case Period.CURRENT_AND_LAST_YEAR:
            return date(year - 1, 1, 1), today
        case Period.ROLLING_12_MONTHS:
            return _years_before(today, 1) + timedelta(days=1), today
        case Period.ROLLING_24_MONTHS:
            return _years_before(today, 2) + timedelta(days=1), today
    raise ValueError(period)


@dataclass
class RankedEvent:
    """An event with at least one grade that counts."""

    id: int
    name: str
    start: datetime
    # The category of the event, if all its competitions together have one.
    category: CompetitionCategory | None = None


@dataclass
class RankedReferee:
    """A referee of the ranking, with their grades by the id of the event."""

    referee: int
    name: str
    sort_name: tuple[str, str]
    grades: dict[int, Decimal] = field(default_factory=dict)
    position: int = 0

    @property
    def events(self) -> int:
        """The number of graded events."""
        return len(self.grades)

    @property
    def average(self) -> Decimal | None:
        """The average of the grades, rounded to AVERAGE_STEP; None without one."""
        if not self.grades:
            return None
        mean = sum(self.grades.values()) / len(self.grades)
        return mean.quantize(AVERAGE_STEP, rounding=ROUND_HALF_UP)


def _start_of(day: date) -> datetime:
    """Give the first moment of the day in the current time zone."""
    return timezone.make_aware(datetime.combine(day, time.min))


def _events(period: Period, categories: Collection[int]) -> QuerySet[Event]:
    """The events that count for the ranking, for use as a subquery."""
    first, last = period_days(period, timezone.localdate())
    events = Event.objects.filter(
        start__gte=_start_of(first),
        start__lt=_start_of(last + timedelta(days=1)),
    ).exclude(status=Event.Status.DELETED)
    if categories:
        events = events.filter(
            pk__in=Competition.objects.filter(category__in=categories).values("event")
        )
    return events


def _grades(events: QuerySet[Event]) -> QuerySet[Grade]:
    """The grades given for the events to referees who attended, with one query."""
    attended = Application.objects.filter(
        user=OuterRef("referee"),
        status=Application.Status.PARTICIPATED,
        competition__event=OuterRef("event"),
    )
    return (
        Grade.objects.filter(Exists(attended), grade__isnull=False, event__in=events)
        .exclude(referee__user__account__hidden=True)
        .exclude(referee__user__account__deleted=True)
        .select_related("event", "referee__user")
    )


def _ungraded(events: QuerySet[Event], graded: Collection[int]) -> list[RankedReferee]:
    """The referees who attended one of the events and are not among `graded`.

    Args:
        events: The events that count.
        graded: The ids of the referees to leave out.

    Returns:
        The referees by name.
    """
    attended = Application.objects.filter(
        user=OuterRef("pk"),
        status=Application.Status.PARTICIPATED,
        competition__event__in=events,
    )
    referees = (
        Referee.objects.filter(Exists(attended), user__is_active=True)
        .exclude(pk__in=graded)
        .exclude(user__account__hidden=True)
        .exclude(user__account__deleted=True)
        .select_related("user")
    )
    return sorted(
        (_ranked(referee) for referee in referees),
        key=lambda r: (r.sort_name, r.referee),
    )


def _set_categories(events: dict[int, RankedEvent]) -> None:
    """Give each event with exactly one category that one, with one query.

    Args:
        events: The events by their id, changed in place.
    """
    links = Competition.category.through.objects.filter(
        competition__event__in=events
    ).select_related("competition", "competitioncategory")
    found: dict[int, set[CompetitionCategory]] = {}
    for link in links:
        found.setdefault(link.competition.event_id, set()).add(link.competitioncategory)
    for event, categories in found.items():
        if len(categories) == 1:
            events[event].category = categories.pop()


def _ranked(referee: Referee) -> RankedReferee:
    """Start the entry of the referee in the ranking."""
    user = referee.user
    return RankedReferee(
        referee=referee.pk,
        name=display_name(user),
        sort_name=(user.last_name.casefold(), user.first_name.casefold()),
    )


def ranking(
    period: Period, categories: Collection[int] = ()
) -> tuple[list[RankedReferee], list[RankedEvent]]:
    """Rank the referees by their grades, see the module docstring.

    The number of queries does not depend on the number of referees or events.

    Args:
        period: The time the events must start in.
        categories: The ids of the categories; an event counts if one of its
            competitions has one of them. Empty for all events.

    Returns:
        The referees in the order of the ranking, and the events they were
        graded at, the oldest first.
    """
    referees: dict[int, RankedReferee] = {}
    events: dict[int, RankedEvent] = {}
    counting = _events(period, categories)
    for grade in _grades(counting):
        referee = referees.get(grade.referee_id)
        if referee is None:
            referee = referees[grade.referee_id] = _ranked(grade.referee)
        referee.grades[grade.event_id] = grade.grade
        events[grade.event_id] = RankedEvent(
            id=grade.event_id, name=grade.event.name, start=grade.event.start
        )

    ranked = sorted(
        referees.values(),
        key=lambda r: (-r.average, -r.events, r.sort_name, r.referee),
    )
    shared = None
    position = 0
    for index, referee in enumerate(ranked, start=1):
        key = (referee.average, referee.events)
        if key != shared:
            shared, position = key, index
        referee.position = position
    last = len(ranked) + 1
    for referee in _ungraded(counting, referees.keys()):
        referee.position = last
        ranked.append(referee)
    _set_categories(events)
    return ranked, sorted(events.values(), key=lambda e: (e.start, e.name, e.id))
