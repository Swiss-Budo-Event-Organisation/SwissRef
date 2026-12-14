"""
The search of the events for those who may delete events: every event,
whatever its status, matching all criteria given. Criteria left out are
ignored, so without any all events are found.

- `start_after`, `start_before`: the event takes place, at least in part,
  between the dates (YYYY-MM-DD, both included).
- `location`: every word appears in the location's name, description or
  address, ignoring case.
- `status`: the event has one of the statuses (numbers, see
  Event.Status); the parameter may be repeated.
- `category`: a competition of the event has one of the categories; the
  parameter may be repeated.
"""

from django.db.models import QuerySet
from django.db.models.functions import Coalesce
from django.http import QueryDict
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from competition.models import Competition
from competition.models import Event
from competition.past_events import LOCATION_FIELDS
from competition.past_events import _categories
from competition.past_events import _date
from competition.past_events import _every_word_somewhere


def _statuses(params: QueryDict) -> list[int]:
    """Read the statuses from the query parameters.

    Args:
        params: The query parameters, where `status` may be repeated.

    Returns:
        The statuses.

    Raises:
        ValidationError: If one is not a status.
    """
    statuses = []
    for value in params.getlist("status"):
        try:
            statuses.append(Event.Status(int(value)))
        except ValueError:
            raise ValidationError(
                {"status": [_("Unknown status %(value)r.") % {"value": value}]}
            ) from None
    return statuses


def search_events(params: QueryDict) -> QuerySet[Event]:
    """The events matching the query parameters, see the module docstring."""
    events = Event.objects.all()
    start_after = _date(params, "start_after")
    start_before = _date(params, "start_before")
    if start_after and start_before and start_after > start_before:
        raise ValidationError({"start_before": [_("The end lies before the start.")]})
    if start_after:
        events = events.alias(last_day=Coalesce("end", "start")).filter(
            last_day__date__gte=start_after
        )
    if start_before:
        events = events.filter(start__date__lte=start_before)
    location = params.get("location", "").strip()
    if location:
        events = events.filter(_every_word_somewhere(location, LOCATION_FIELDS))
    statuses = _statuses(params)
    if statuses:
        events = events.filter(status__in=statuses)
    categories = _categories(params)
    if categories:
        events = events.filter(
            pk__in=Competition.objects.filter(category__in=categories).values("event")
        )
    return (
        events.select_related("location__address")
        .prefetch_related("competitions__category")
        .order_by("-start", "-pk")
    )
