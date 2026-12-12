from datetime import UTC
from datetime import date
from datetime import datetime
from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

BEFORE = [("competition", "0007_observer_grade_permissions")]
AFTER = [("competition", "0008_accommodation_request")]


class TestMoveRequests(TransactionTestCase):
    """
    The accommodation data of the applications moves into one request per
    referee and event, which all their applications for it point to.
    """

    # Keeps the data the migrations create (groups, licenses) for later tests.
    serialized_rollback = True

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def tearDown(self):
        self.migrate(executor_leaf())

    def test_moves_data_of_first_application(self):
        apps = self.migrate(BEFORE)
        User = apps.get_model("auth", "User")
        Referee = apps.get_model("referee", "Referee")
        Address = apps.get_model("helper", "Address")
        Location = apps.get_model("helper", "Location")
        Event = apps.get_model("competition", "Event")
        Competition = apps.get_model("competition", "Competition")
        Accommodation = apps.get_model("competition", "Accommodation")
        Application = apps.get_model("competition", "Application")
        RefereeLicense = apps.get_model("referee", "RefereeLicense")

        user = User.objects.create(username="anna")
        referee = Referee.objects.get_or_create(user=user)[0]
        other = Referee.objects.get_or_create(user=User.objects.create(username="b"))[0]
        address = Address.objects.create(street="Main", city="Bern")
        location = Location.objects.create(name="Dojo", address=address)
        start = timezone.now() + timedelta(days=10)
        event = Event.objects.create(
            name="Open", location=location, start=start, slug="open"
        )
        hotel = Accommodation.objects.create(event=event, name="Hotel", address=address)
        days = [
            Competition.objects.create(
                event=event,
                invitor=referee,
                desired_level=RefereeLicense.objects.first(),
                start=start + timedelta(days=n),
                duration=timedelta(hours=8),
            )
            for n in range(2)
        ]
        first = Application.objects.create(
            user=referee,
            competition=days[0],
            accommodation=hotel,
            accommodation_arrival=date(2030, 1, 1),
            accommodation_remark="Vegetarian",
        )
        second = Application.objects.create(user=referee, competition=days[1])
        plain = Application.objects.create(user=other, competition=days[0])

        apps = self.migrate(AFTER)
        Application = apps.get_model("competition", "Application")
        AccommodationRequest = apps.get_model("competition", "AccommodationRequest")

        request = AccommodationRequest.objects.get()
        self.assertEqual(
            (request.referee_id, request.accommodation_id, request.remark),
            (referee.pk, hotel.pk, "Vegetarian"),
        )
        self.assertEqual(request.arrival, date(2030, 1, 1))
        for pk in (first.pk, second.pk):
            self.assertEqual(
                Application.objects.get(pk=pk).accommodation_request_id, request.pk
            )
        self.assertIsNone(Application.objects.get(pk=plain.pk).accommodation_request_id)


class TestAvailabilityDays(TransactionTestCase):
    """The times an accommodation is available become local days."""

    serialized_rollback = True

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def tearDown(self):
        self.migrate(executor_leaf())

    def test_times_become_local_days(self):
        apps = self.migrate(AFTER)
        Address = apps.get_model("helper", "Address")
        Location = apps.get_model("helper", "Location")
        Event = apps.get_model("competition", "Event")
        Accommodation = apps.get_model("competition", "Accommodation")
        address = Address.objects.create(street="Main", city="Bern")
        location = Location.objects.create(name="Dojo", address=address)
        event = Event.objects.create(
            name="Open", location=location, start=timezone.now(), slug="open"
        )
        # 23:30 UTC is already the next day in Zurich.
        hotel = Accommodation.objects.create(
            event=event,
            name="Hotel",
            address=address,
            start=datetime(2030, 5, 1, 23, 30, tzinfo=UTC),
        )

        apps = self.migrate([("competition", "0009_accommodation_days")])
        Accommodation = apps.get_model("competition", "Accommodation")

        hotel = Accommodation.objects.get(pk=hotel.pk)
        self.assertEqual((hotel.start, hotel.end), (date(2030, 5, 2), None))


class TestAvailabilityTimes(TransactionTestCase):
    """The days become times again: the whole first and last day."""

    serialized_rollback = True

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def tearDown(self):
        self.migrate(executor_leaf())

    def test_days_become_the_whole_days(self):
        apps = self.migrate([("competition", "0009_accommodation_days")])
        Address = apps.get_model("helper", "Address")
        Location = apps.get_model("helper", "Location")
        Event = apps.get_model("competition", "Event")
        Accommodation = apps.get_model("competition", "Accommodation")
        address = Address.objects.create(street="Main", city="Bern")
        location = Location.objects.create(name="Dojo", address=address)
        event = Event.objects.create(
            name="Open", location=location, start=timezone.now(), slug="open"
        )
        hotel = Accommodation.objects.create(
            event=event,
            name="Hotel",
            address=address,
            start=date(2030, 5, 1),
            end=date(2030, 5, 3),
        )

        apps = self.migrate([("competition", "0010_accommodation_times")])
        Accommodation = apps.get_model("competition", "Accommodation")

        hotel = Accommodation.objects.get(pk=hotel.pk)
        self.assertEqual(
            [timezone.localtime(t).isoformat() for t in (hotel.start, hotel.end)],
            ["2030-05-01T00:00:00+02:00", "2030-05-03T23:59:00+02:00"],
        )


def executor_leaf():
    executor = MigrationExecutor(connection)
    return executor.loader.graph.leaf_nodes()
