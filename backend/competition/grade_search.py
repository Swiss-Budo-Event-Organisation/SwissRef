"""
Searching and filtering the list of grades.

Query parameters, all optional and combined with "and":

- `search`: every word appears in the graded referee's name or the event's
  name.
- `event`: the id of the event, the parameter may be repeated.
- `referee`: a referee id.
- `kind`: `event` for grades of an event, `exam` for those of exams held
  outside an event.
- `has_value`: `yes` for grades with a number, `no` for those with notes only.
- `date_after`, `date_before`: the event took place (or the exam was taken)
  on or after, and on or before, the date (YYYY-MM-DD).
"""

from datetime import date

from django.db.models import DateField
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import QuerySet
from django.db.models import Subquery
from django.db.models.functions import Coalesce
from django.db.models.functions import TruncDate
from django.http import QueryDict
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from referee.models import Examination

NAME_FIELDS = ("first_name", "last_name", "username")


def _date(params: QueryDict, name: str) -> date | None:
    """Read an optional date from the query parameters.

    Args:
        params: The query parameters.
        name: The name of the parameter.

    Returns:
        The date, None if it is missing or empty.

    Raises:
        ValidationError: If it is not a date as YYYY-MM-DD.
    """
    value = params.get(name, "").strip()
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValidationError({name: [_("Use a date as YYYY-MM-DD.")]})
    return parsed


def _ids(params: QueryDict, name: str) -> list[int]:
    """Read a list of ids from the query parameters.

    Args:
        params: The query parameters.
        name: The name of the parameter, which may be repeated.

    Returns:
        The ids.

    Raises:
        ValidationError: If a value is not a number.
    """
    values = [value for value in params.getlist(name) if value.strip()]
    if not all(value.strip().isdigit() for value in values):
        raise ValidationError({name: [_("Use ids.")]})
    return [int(value) for value in values]


def with_date(grades: QuerySet) -> QuerySet:
    """Annotate the date of each grade as `date`.

    Args:
        grades: The grades.

    Returns:
        The grades, with the day of the grade's event, or the date of the exam
        for a grade of an exam held outside an event.
    """
    exam_date = Examination.objects.filter(grade=OuterRef("pk")).values("date")[:1]
    return grades.annotate(
        date=Coalesce(
            TruncDate("event__start"), Subquery(exam_date, output_field=DateField())
        )
    )


def search_grades(grades: QuerySet, params: QueryDict) -> QuerySet:
    """The grades matching the query parameters, see the module docstring."""
    grades = with_date(grades)
    for word in params.get("search", "").split():
        match = Q(event__name__icontains=word)
        for field in NAME_FIELDS:
            match |= Q(**{f"referee__user__{field}__icontains": word})
        grades = grades.filter(match)
    if events := _ids(params, "event"):
        grades = grades.filter(event__in=events)
    if referees := _ids(params, "referee"):
        grades = grades.filter(referee__in=referees)
    kind = params.get("kind", "").strip()
    if kind == "event":
        grades = grades.filter(event__isnull=False)
    elif kind == "exam":
        grades = grades.filter(event__isnull=True)
    elif kind:
        raise ValidationError({"kind": [_("Use event or exam.")]})
    has_value = params.get("has_value", "").strip()
    if has_value == "yes":
        grades = grades.filter(grade__isnull=False)
    elif has_value == "no":
        grades = grades.filter(grade__isnull=True)
    elif has_value:
        raise ValidationError({"has_value": [_("Use yes or no.")]})
    after = _date(params, "date_after")
    before = _date(params, "date_before")
    if after and before and after > before:
        raise ValidationError({"date_before": [_("The end lies before the start.")]})
    if after:
        grades = grades.filter(date__gte=after)
    if before:
        grades = grades.filter(date__lte=before)
    return grades
