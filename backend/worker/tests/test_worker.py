from datetime import UTC
from datetime import datetime
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django_celery_beat.models import CrontabSchedule
from django_celery_beat.models import PeriodicTask
from django_celery_results.models import TaskResult
from rest_framework.test import APIClient

from ref_sys.tests.factories import make_user


class WorkerTestCase(TestCase):
    def setUp(self):
        self.staff = make_user("staff", is_staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.staff)
        cron = CrontabSchedule.objects.create(hour="3", minute="0")
        self.periodic = PeriodicTask.objects.create(
            name="nightly", task="accounts.tasks.clear_expired_sessions", crontab=cron
        )
        PeriodicTask.objects.create(
            name="celery.backend_cleanup", task="celery.backend_cleanup", crontab=cron
        )


class AccessTests(WorkerTestCase):
    def urls(self):
        pk = self.periodic.pk
        return [
            reverse("worker-runs"),
            reverse("worker-schedules"),
            reverse("worker-schedule", args=[pk]),
            reverse("worker-schedule-run", args=[pk]),
        ]

    def test_anonymous(self):
        client = APIClient()
        for url in self.urls():
            self.assertIn(client.get(url).status_code, (401, 403), url)

    def test_referee_is_refused(self):
        client = APIClient()
        client.force_authenticate(make_user("referee"))
        for url in self.urls():
            self.assertEqual(client.get(url).status_code, 403, url)


class RunsTests(WorkerTestCase):
    def setUp(self):
        super().setUp()
        for i in range(3):
            TaskResult.objects.create(
                task_id=f"id-{i}",
                task_name="a.b" if i else "c.d",
                status="FAILURE" if i == 2 else "SUCCESS",
                traceback="x" * 5000 if i == 2 else None,
            )

    def test_newest_first_and_clipped(self):
        data = self.client.get(reverse("worker-runs")).json()
        self.assertEqual(
            [r["task_id"] for r in data["results"]], ["id-2", "id-1", "id-0"]
        )
        self.assertIsNone(data["next_before"])
        self.assertTrue(data["results"][0]["traceback"].endswith("…"))
        self.assertLess(len(data["results"][0]["traceback"]), 4100)

    def test_filters_and_paging(self):
        url = reverse("worker-runs")
        data = self.client.get(url, {"status": "FAILURE"}).json()
        self.assertEqual(len(data["results"]), 1)
        data = self.client.get(url, {"task": "c.d"}).json()
        self.assertEqual([r["task_id"] for r in data["results"]], ["id-0"])
        data = self.client.get(url, {"limit": 2}).json()
        self.assertEqual(len(data["results"]), 2)
        older = self.client.get(url, {"limit": 2, "before": data["next_before"]}).json()
        self.assertEqual([r["task_id"] for r in older["results"]], ["id-0"])

    def test_search_by_part_of_the_name(self):
        data = self.client.get(reverse("worker-runs"), {"search": "A."}).json()
        self.assertEqual([r["task_id"] for r in data["results"]], ["id-2", "id-1"])
        data = self.client.get(reverse("worker-runs"), {"search": "nothing"}).json()
        self.assertEqual(data["results"], [])

    def test_filter_by_date(self):
        old = TaskResult.objects.get(task_id="id-0")
        TaskResult.objects.filter(pk=old.pk).update(
            date_created=datetime(2026, 1, 5, 12, tzinfo=UTC)
        )
        url = reverse("worker-runs")
        data = self.client.get(url, {"until": "2026-01-05T23:59:59Z"}).json()
        self.assertEqual([r["task_id"] for r in data["results"]], ["id-0"])
        data = self.client.get(url, {"since": "2026-01-06"}).json()
        self.assertEqual([r["task_id"] for r in data["results"]], ["id-2", "id-1"])
        data = self.client.get(
            url, {"since": "2026-01-05", "until": "2026-01-05T23:59:59"}
        ).json()
        self.assertEqual([r["task_id"] for r in data["results"]], ["id-0"])

    def test_bad_parameters(self):
        url = reverse("worker-runs")
        self.assertEqual(self.client.get(url, {"since": "yesterday"}).status_code, 400)
        url = reverse("worker-runs")
        self.assertEqual(self.client.get(url, {"limit": "0"}).status_code, 400)
        self.assertEqual(self.client.get(url, {"before": "x"}).status_code, 400)


class SchedulesTests(WorkerTestCase):
    def test_list_hides_housekeeping(self):
        data = self.client.get(reverse("worker-schedules")).json()
        self.assertEqual([t["name"] for t in data], ["nightly"])
        self.assertTrue(data[0]["enabled"])
        self.assertTrue(data[0]["schedule"])

    def test_switch_off(self):
        url = reverse("worker-schedule", args=[self.periodic.pk])
        response = self.client.patch(url, {"enabled": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.periodic.refresh_from_db()
        self.assertFalse(self.periodic.enabled)

    def test_enabled_must_be_boolean(self):
        url = reverse("worker-schedule", args=[self.periodic.pk])
        response = self.client.patch(url, {"enabled": "no"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_housekeeping_is_not_found(self):
        task = PeriodicTask.objects.get(name="celery.backend_cleanup")
        url = reverse("worker-schedule", args=[task.pk])
        self.assertEqual(
            self.client.patch(url, {"enabled": False}, format="json").status_code, 404
        )

    def test_run_now(self):
        self.periodic.args = '["daily"]'
        self.periodic.save()
        with mock.patch("worker.views.current_app.send_task") as send:
            send.return_value.id = "abc"
            response = self.client.post(
                reverse("worker-schedule-run", args=[self.periodic.pk])
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"task_id": "abc"})
        send.assert_called_once_with(
            "accounts.tasks.clear_expired_sessions", args=["daily"], kwargs={}
        )
