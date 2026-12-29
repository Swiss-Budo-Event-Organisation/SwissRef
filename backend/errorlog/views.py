"""The error log for staff members: list, one error, and marking it as read."""

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.permissions import CHANGE_ERRORS
from audit.permissions import VIEW_ERRORS
from audit.views import _limit
from audit.views import _moment
from errorlog.models import ErrorLog
from errorlog.serializers import ErrorLogDetailSerializer
from errorlog.serializers import ErrorLogSerializer
from helper.permissions import has_permission

READ_FILTERS = {"read": {"read_at__isnull": False}, "unread": {"read_at__isnull": True}}


class ErrorListView(APIView):
    """
    The recorded errors, newest first.

    Filters (optional): search (part of the endpoint, the type or message of
    the error or the user, any case), status (`read` or `unread`), since and
    until (ISO dates or times). Paging: limit (default 20, at most 100) and
    before=<id of the last error seen>; `next_before` is set while there are
    older errors.
    """

    permission_classes = [has_permission(VIEW_ERRORS)]

    def get(self, request: Request) -> Response:
        """List the errors, newest first, with filters.

        Args:
            request: The current request.

        Returns:
            The errors of one page and `next_before` if there are more.

        Raises:
            ValidationError: If a parameter is malformed.
        """
        params = request.query_params
        errors = ErrorLog.objects.all()
        if search := params.get("search", "").strip():
            errors = errors.filter(
                Q(endpoint__icontains=search)
                | Q(error_type__icontains=search)
                | Q(message__icontains=search)
                | Q(user_repr__icontains=search)
            )
        if status := params.get("status"):
            if status not in READ_FILTERS:
                raise ValidationError({"status": "Use read or unread."})
            errors = errors.filter(**READ_FILTERS[status])
        for name, lookup in (
            ("since", "occurred_at__gte"),
            ("until", "occurred_at__lte"),
        ):
            if value := params.get(name):
                errors = errors.filter(**{lookup: _moment(name, value)})
        if before := params.get("before"):
            if not before.isdigit():
                raise ValidationError({"before": "Use an error id."})
            errors = errors.filter(id__lt=int(before))
        limit = _limit(params.get("limit"))
        page = list(errors.order_by("-id")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response(
            {
                "results": ErrorLogSerializer(page, many=True).data,
                "next_before": page[-1].id if more else None,
            }
        )


class ErrorDetailView(APIView):
    """One error with its payload and stack."""

    permission_classes = [has_permission(VIEW_ERRORS)]

    def get(self, request: Request, pk: int) -> Response:
        """Give the error in full.

        Args:
            request: The current request.
            pk: The id of the error.

        Returns:
            The error.
        """
        return Response(
            ErrorLogDetailSerializer(get_object_or_404(ErrorLog, pk=pk)).data
        )


class ErrorReadView(APIView):
    """Mark an error as read, once."""

    permission_classes = [has_permission(CHANGE_ERRORS)]

    @transaction.atomic
    def post(self, request: Request, pk: int) -> Response:
        """Mark the error as read by the user, if nobody did yet.

        The check and the change are one statement, so of two staff members
        who press the button at the same time only the first one marks it.

        Args:
            request: The current request.
            pk: The id of the error.

        Returns:
            The error. Status 409 if it was marked as read before; the
            answer then shows who did.
        """
        error = get_object_or_404(ErrorLog, pk=pk)
        changed = ErrorLog.objects.filter(pk=pk, read_at__isnull=True).update(
            read_at=timezone.now(),
            read_by=request.user,
            read_by_repr=str(request.user)[:255],
        )
        error.refresh_from_db()
        data = ErrorLogDetailSerializer(error).data
        if not changed:
            return Response(
                {"detail": "The error was already marked as read.", "error": data},
                status=409,
            )
        return Response(data)
