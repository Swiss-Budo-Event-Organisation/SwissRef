"""
Inspect and manage the background worker (Celery) for staff members: the
runs of the tasks and the periodic tasks of the scheduler (celery beat).
"""

import json
from datetime import datetime
from typing import Any

from celery import current_app
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django_celery_beat.models import PeriodicTask
from django_celery_results.models import TaskResult
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.permissions import MANAGE_TASKS
from helper.permissions import has_permission

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
# Results and tracebacks can be long; the list shows the start of them.
TEXT_LIMIT = 4000


def _clip(text: str | None) -> str:
    """Shorten a text to TEXT_LIMIT characters, marking the cut with an ellipsis."""
    text = text or ""
    return text if len(text) <= TEXT_LIMIT else text[:TEXT_LIMIT] + "…"


class TaskRunSerializer(serializers.ModelSerializer):
    result = serializers.SerializerMethodField()
    traceback = serializers.SerializerMethodField()

    class Meta:
        model = TaskResult
        fields = [
            "id",
            "task_id",
            "task_name",
            "status",
            "worker",
            "date_created",
            "date_started",
            "date_done",
            "result",
            "traceback",
        ]

    def get_result(self, obj: TaskResult) -> str:
        """Give the task run's result, clipped to TEXT_LIMIT characters."""
        return _clip(obj.result)

    def get_traceback(self, obj: TaskResult) -> str:
        """Give the task run's traceback, clipped to TEXT_LIMIT characters."""
        return _clip(obj.traceback)


class PeriodicTaskSerializer(serializers.ModelSerializer):
    schedule = serializers.SerializerMethodField()

    class Meta:
        model = PeriodicTask
        fields = [
            "id",
            "name",
            "task",
            "enabled",
            "schedule",
            "last_run_at",
            "total_run_count",
            "one_off",
        ]

    def get_schedule(self, obj: PeriodicTask) -> str:
        """Give the schedule of the periodic task as text, empty if it has none."""
        return str(obj.scheduler) if obj.scheduler else ""


def _periodic_tasks() -> QuerySet[PeriodicTask]:
    """Give the periodic tasks that staff may see and run.

    The scheduler's own housekeeping task is left out.
    """
    # The scheduler's own housekeeping task is not for staff to touch.
    return PeriodicTask.objects.exclude(name="celery.backend_cleanup")


class RunsView(APIView):
    """
    The task runs, newest first.

    Filters (optional): status (one or more, repeat or comma separated),
    task (the task's exact name), search (part of the task's name, any
    case), since and until (ISO dates or times, for when the run was
    queued). Paging: limit (default 20, at most 100) and
    before=<id of the last run seen>; `next_before` is set while there are
    older runs.
    """

    permission_classes = [has_permission(MANAGE_TASKS)]

    def get(self, request: Request) -> Response:
        """List the task runs, newest first, with filters.

        The query parameters `status` (comma-separated or repeated), `task`,
        `search`, `since` and `until` narrow the list. The list is paged by id:
        `limit` sets the page size, and `next_before` of one page is the `before`
        of the next.

        Args:
            request: The current request.

        Returns:
            The runs of one page and the id to continue from, if there are more.

        Raises:
            ValidationError: If a parameter is malformed.
        """
        params = request.query_params
        runs = TaskResult.objects.all()
        statuses = [v for raw in params.getlist("status") for v in raw.split(",") if v]
        if statuses:
            runs = runs.filter(status__in=statuses)
        if task := params.get("task"):
            runs = runs.filter(task_name=task)
        if search := params.get("search", "").strip():
            runs = runs.filter(task_name__icontains=search)
        for name, lookup in (
            ("since", "date_created__gte"),
            ("until", "date_created__lte"),
        ):
            if value := params.get(name):
                runs = runs.filter(**{lookup: _moment(name, value)})
        if before := params.get("before"):
            if not before.isdigit():
                raise ValidationError({"before": "Use a run id."})
            runs = runs.filter(id__lt=int(before))
        limit = DEFAULT_LIMIT
        if (raw := params.get("limit")) is not None:
            if not raw.isdigit() or int(raw) < 1:
                raise ValidationError({"limit": "Use a positive number."})
            limit = min(int(raw), MAX_LIMIT)

        page = list(runs.order_by("-id")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response(
            {
                "results": TaskRunSerializer(page, many=True).data,
                "next_before": page[-1].id if more else None,
            }
        )


class SchedulesView(APIView):
    """The periodic tasks."""

    permission_classes = [has_permission(MANAGE_TASKS)]

    def get(self, request: Request) -> Response:
        """List the periodic tasks by name.

        Args:
            request: The current request.

        Returns:
            The periodic tasks.
        """
        tasks = _periodic_tasks().order_by("name")
        return Response(PeriodicTaskSerializer(tasks, many=True).data)


class ScheduleView(APIView):
    """Switch a periodic task on or off (`enabled`)."""

    permission_classes = [has_permission(MANAGE_TASKS)]

    def patch(self, request: Request, pk: int) -> Response:
        """Enable or disable a periodic task.

        Args:
            request: The current request, with `enabled` as true or false.
            pk: The id of the periodic task.

        Returns:
            The changed task.

        Raises:
            ValidationError: If `enabled` is not a boolean.
        """
        task = get_object_or_404(_periodic_tasks(), pk=pk)
        enabled = request.data.get("enabled")
        if not isinstance(enabled, bool):
            raise ValidationError({"enabled": "Use true or false."})
        task.enabled = enabled
        # Saving tells the scheduler that the schedule changed.
        task.save()
        return Response(PeriodicTaskSerializer(task).data)


class RunScheduleView(APIView):
    """Queue a periodic task now, with its own arguments."""

    permission_classes = [has_permission(MANAGE_TASKS)]

    def post(self, request: Request, pk: int) -> Response:
        """Run a periodic task now, in addition to its schedule.

        Args:
            request: The current request.
            pk: The id of the periodic task.

        Returns:
            The id of the queued task, with status 202.
        """
        task = get_object_or_404(_periodic_tasks(), pk=pk)
        result = current_app.send_task(
            task.task,
            args=(task.args and _loads(task.args)) or [],
            kwargs=(task.kwargs and _loads(task.kwargs)) or {},
        )
        return Response({"task_id": result.id}, status=202)


def _loads(text: str) -> Any:
    """Parse the JSON of a periodic task's arguments."""
    return json.loads(text)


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
    parsed = parse_datetime(value)
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            raise ValidationError({name: "Use an ISO date or time."}) from None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed
