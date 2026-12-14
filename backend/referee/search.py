"""
Searching and filtering the list of examinations.

Query parameters, all optional and combined with "and":

- `search`: every word appears in the candidate's or the chief examiner's
  name.
- `license`: one of the licenses, the parameter may be repeated.
- `result`: `passed` or `failed`.
- `candidate`, `chief_examiner`: a referee id.
- `event`: the id of the event the exam was taken at.
- `date_after`, `date_before`: the exam took place on or after, and on or
  before, the date (YYYY-MM-DD).
"""

from datetime import date

from django.db.models import Q
from django.db.models import QuerySet
from django.http import QueryDict
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

NAME_FIELDS = ("first_name", "last_name", "username")


def _date(params: QueryDict, name: str) -> date | None:
    """Read an optional date from the query parameters.

    Args:
        params: The query parameters.
        name: The name of the parameter.

    Returns:
        The date, or None if the parameter is empty or missing.

    Raises:
        ValidationError: If the value is not a date as YYYY-MM-DD.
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


def _every_word_in_a_name(search: str, prefix: str) -> Q:
    """Make a filter that matches every word in a person's name.

    Each word has to be in the first name, last name or username.

    Args:
        search: The words to look for.
        prefix: The path to the referee, to which `__user__` is added.

    Returns:
        The filter.
    """
    query = Q()
    for word in search.split():
        any_field = Q()
        for field in NAME_FIELDS:
            any_field |= Q(**{f"{prefix}__user__{field}__icontains": word})
        query &= any_field
    return query


def search_examinations(exams: QuerySet, params: QueryDict) -> QuerySet:
    """The examinations matching the query parameters, see the module docstring."""
    search = params.get("search", "").strip()
    if search:
        exams = exams.filter(
            _every_word_in_a_name(search, "candidate")
            | _every_word_in_a_name(search, "chief_examiner")
        )
    if licenses := _ids(params, "license"):
        exams = exams.filter(license__in=licenses)
    result = params.get("result", "").strip()
    if result in ("passed", "failed"):
        exams = exams.filter(passed=result == "passed")
    elif result:
        raise ValidationError({"result": [_("Use passed or failed.")]})
    for name in ("candidate", "chief_examiner"):
        if ids := _ids(params, name):
            exams = exams.filter(**{f"{name}__in": ids})
    if events := _ids(params, "event"):
        exams = exams.filter(competition__event__in=events)
    after = _date(params, "date_after")
    before = _date(params, "date_before")
    if after and before and after > before:
        raise ValidationError({"date_before": [_("The end lies before the start.")]})
    if after:
        exams = exams.filter(date__gte=after)
    if before:
        exams = exams.filter(date__lte=before)
    return exams
