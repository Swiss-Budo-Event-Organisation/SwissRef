from datetime import datetime

from django.db import connection
from django.db.models import Q
from django.http import QueryDict
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import LogEntry
from audit.permissions import VIEW_LOG
from audit.serializers import LogEntrySerializer
from audit.serializers import target_content_type
from helper.permissions import has_permission

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


class LogView(APIView):
    """
    The log, newest first, for staff members.

    Filters (all optional, combined with "and"):
    - target: "app_label.model:id"; also finds the entries of children that
      name this object as their parent.
    - type: "app_label.model", all entries about that kind of object.
    - action, source, field: one or more (repeat or comma separated); `field`
      is a changed field.
    - actor: a user id; since, until: ISO dates or times.
    Paging: limit (default 20, at most 100); before=<id of the last entry
    seen>. The answer has `next_before` while there are older entries.
    """

    permission_classes = [has_permission(VIEW_LOG)]

    def get(self, request: Request) -> Response:
        """List the log entries, newest first, with filters.

        Filters: `target` (app_label.model:id), `type`, `actor`, `field` and a
        period. Paging: see the class.

        Args:
            request: The current request.

        Returns:
            The entries of one page and `next_before` if there are more.

        Raises:
            ValidationError: If a parameter is malformed.
        """
        params = request.query_params
        entries = LogEntry.objects.select_related("target_type", "related_type")

        if target := params.get("target"):
            name, _sep, pk = target.partition(":")
            ctype = target_content_type(name)
            if ctype is None or not pk:
                raise ValidationError({"target": "Use app_label.model:id."})
            entries = entries.filter(
                Q(target_type=ctype, target_id=pk)
                | Q(related_type=ctype, related_id=pk)
            )
        if kind := params.get("type"):
            ctype = target_content_type(kind)
            if ctype is None:
                raise ValidationError({"type": "Unknown type."})
            entries = entries.filter(target_type=ctype)
        for name in ("action", "source"):
            values = _values(params, name)
            if values:
                entries = entries.filter(**{f"{name}__in": values})
        if actor := params.get("actor"):
            if not actor.isdigit():
                raise ValidationError({"actor": "Use a user id."})
            entries = entries.filter(actor_id=int(actor))
        if fields := _values(params, "field"):
            query = Q()
            for name in fields:
                query |= _changed(name)
            entries = entries.filter(query)
        for name, lookup in (("since", "created__gte"), ("until", "created__lte")):
            if value := params.get(name):
                entries = entries.filter(**{lookup: _moment(name, value)})

        before = params.get("before")
        if before:
            if not before.isdigit():
                raise ValidationError({"before": "Use an entry id."})
            entries = entries.filter(id__lt=int(before))
        limit = _limit(params.get("limit"))

        page = list(entries.order_by("-id")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response(
            {
                "results": LogEntrySerializer(page, many=True).data,
                "next_before": page[-1].id if more else None,
            }
        )


def _changed(name: str) -> Q:
    """Entries that changed the field."""
    if connection.vendor == "postgresql":
        return Q(changes__contains=[{"field": name}])
    # SQLite has no JSON containment; the stored text is enough for tests.
    return Q(changes__icontains=f'"field": "{name}"')


def _values(params: QueryDict, name: str) -> list[str]:
    """Read a list from the query parameters.

    Args:
        params: The query parameters.
        name: The name of the parameter, which may be repeated or
            comma-separated.

    Returns:
        The values.
    """
    return [v for raw in params.getlist(name) for v in raw.split(",") if v]


def _limit(raw: str | None) -> int:
    """Read the page size from the query.

    Args:
        raw: The value of `limit`, if sent.

    Returns:
        The page size, at most MAX_LIMIT.

    Raises:
        ValidationError: If it is not a positive number.
    """
    if raw is None:
        return DEFAULT_LIMIT
    if not raw.isdigit() or int(raw) < 1:
        raise ValidationError({"limit": "Use a positive number."})
    return min(int(raw), MAX_LIMIT)


def _moment(name: str, value: str) -> datetime:
    """Parse a date or time given as a query parameter.

    Args:
        name: The name of the parameter, for the error.
        value: The ISO date or time.

    Returns:
        The time, made aware of the time zone if it was naive.

    Raises:
        ValidationError: If the value is no ISO date or time.
    """
    from django.utils import timezone

    parsed = parse_datetime(value)
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            raise ValidationError({name: "Use an ISO date or time."}) from None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed
