import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from accounts.deletion import anonymise
from accounts.deletion import delete_account
from api.tests.test_grades import GradeTestCase
from api.tests.test_grades import Role
from api.tests.test_grades import make_user
from api.tests.test_grades import referee
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import ContestFeedback
from competition.models import Event
from competition.tasks import prune_deleted
from ref_sys.tests.factories import make_superuser


class FeedbackTestCase(GradeTestCase):
    """The event of GradeTestCase; Olga is invited as observer of the first day."""

    def setUp(self):
        super().setUp()
        self.olga = referee("olga", "Olga", "Observer")
        self.olga.user.groups.add(self.national.observers)
        self.invite(
            self.day1,
            (self.hanna, Role.HEAD_REFEREE),
            self.anna,
            self.ben,
            self.cleo,
            (self.eva, Role.EXAM_CANDIDATE),
            (self.olga, Role.OBSERVER),
        )

    def post(self, user=None, **data):
        if user is not None:
            self.client.force_authenticate(user)
        payload = {
            "competition": self.day1.pk,
            "referee": self.anna.pk,
            "score": 6,
            **data,
        }
        return self.client.post(reverse("feedback-list"), payload, format="json")

    def entry(self, author=None, **kwargs):
        fields = {
            "competition": self.day1,
            "referee": self.anna,
            "author": (author or self.hanna).user,
            "score": 4,
            **kwargs,
        }
        return ContestFeedback.objects.create(**fields)

    def listed(self, user, **params):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("feedback-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [row["id"] for row in response.data["results"]]

    def end_event(self):
        past = timezone.now() - timedelta(days=5)
        self.event.end = past
        self.event.save()
        for day in (self.day1, self.day2):
            day.start = past
            day.save()


class CreateFeedbackTests(FeedbackTestCase):
    def test_head_referee_and_observer_give_feedback(self):
        for giver in (self.hanna, self.olga, self.ben):
            with self.subTest(giver=giver.name):
                response = self.post(
                    giver.user if giver != self.ben else None,
                    **({} if giver != self.ben else {"referee": self.cleo.pk}),
                )
                self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_only_the_admins_of_the_events_categories_give_feedback(self):
        admin = make_user("admin")
        admin.groups.add(self.national.admins)
        self.assertEqual(self.post(admin).status_code, status.HTTP_201_CREATED)
        other = make_user("other")
        other.groups.add(CompetitionCategory.objects.create(name="Regional").admins)
        self.assertEqual(self.post(other).status_code, status.HTTP_403_FORBIDDEN)

    def test_saves_the_ratings_and_the_contest(self):
        response = self.post(penalty=0, comment="Early shido", mat=2, contest_number=41)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        entry = ContestFeedback.objects.get()
        self.assertEqual(
            (entry.score, entry.penalty, entry.voice, entry.mat, entry.author),
            (6, 0, None, 2, self.hanna.user),
        )

    def test_staff_gives_feedback(self):
        self.assertEqual(self.post(self.staff).status_code, status.HTTP_201_CREATED)

    def test_other_referees_may_not(self):
        response = self.post(self.cleo.user)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_nobody_rates_themselves(self):
        response = self.post(referee=self.hanna.pk)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referee", response.data)

    def test_only_referees_of_the_day(self):
        outsider = referee("otto", "Otto", "Out")
        for other in (outsider, self.olga):
            with self.subTest(other=other.name):
                response = self.post(referee=other.pk)
                self.assertIn("referee", response.data)

    def test_not_before_the_day(self):
        self.day1.start = timezone.now() + timedelta(days=2)
        self.day1.save()
        self.assertIn("competition", self.post().data)

    def test_not_for_an_archived_event(self):
        self.event.status = Event.Status.ARCHIVED
        self.event.save()
        self.assertGreaterEqual(self.post().status_code, 400)
        self.assertFalse(ContestFeedback.objects.exists())

    def test_needs_a_rating_or_a_comment(self):
        self.assertEqual(self.post(score=None).status_code, 400)
        self.assertEqual(self.post(score=None, comment="Calm").status_code, 201)

    def test_ratings_stay_on_their_scale(self):
        response = self.post(penalty=5, overall=7)
        self.assertEqual(set(response.data), {"penalty", "overall"})

    def test_sending_again_does_not_add_twice(self):
        key = str(uuid.uuid4())
        first = self.post(client_id=key)
        second = self.post(client_id=key)
        self.assertEqual(
            (first.status_code, second.status_code),
            (status.HTTP_201_CREATED, status.HTTP_200_OK),
        )
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(ContestFeedback.objects.count(), 1)

    def test_another_author_cannot_reuse_the_id(self):
        key = str(uuid.uuid4())
        self.post(client_id=key)
        response = self.post(self.olga.user, client_id=key)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("comment", response.data)


class ReadFeedbackTests(FeedbackTestCase):
    def test_who_reads(self):
        entry = self.entry()
        admin = referee("ada", "Ada", "Admin")
        admin.user.groups.add(self.national.admins)
        cases = {
            "author and head": (self.hanna.user, [entry.pk]),
            "head of another day": (self.ben.user, [entry.pk]),
            "observer": (self.olga.user, [entry.pk]),
            "category admin": (admin.user, [entry.pk]),
            "system administrator": (self.staff, [entry.pk]),
            "another referee": (self.cleo.user, []),
            "assessed during the event": (self.anna.user, []),
        }
        for name, (user, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.listed(user), expected)

    def test_assessed_referee_reads_after_the_event(self):
        entry = self.entry()
        self.end_event()
        self.assertEqual(self.listed(self.anna.user), [entry.pk])

    def test_assessed_head_referee_waits_too(self):
        entry = self.entry(author=self.olga, referee=self.ben)
        self.assertEqual(self.listed(self.ben.user), [])
        response = self.client.get(reverse("feedback-detail", args=[entry.pk]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_filters(self):
        first = self.entry()
        second = self.entry(referee=self.cleo, competition=self.day2)
        self.assertEqual(self.listed(self.hanna.user, referee=self.anna.pk), [first.pk])
        self.assertEqual(
            self.listed(self.hanna.user, competition=self.day2.pk), [second.pk]
        )
        response = self.client.get(reverse("feedback-list"), {"event": "x"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_queries_do_not_grow_with_the_entries(self):
        for user in (self.hanna.user, self.staff, self.cleo.user):
            with self.subTest(user=user.username):
                ContestFeedback.all_objects.all().delete()
                self.entry(author=self.cleo)
                self.listed(user)  # fill caches
                counts = []
                for extra in (0, 5):
                    for _ in range(extra):
                        self.entry(author=self.cleo, referee=self.ben)
                    user = type(user).objects.get(pk=user.pk)
                    self.client.force_authenticate(user)
                    with CaptureQueriesContext(connection) as queries:
                        self.client.get(reverse("feedback-list"))
                    counts.append(len(queries))
                self.assertEqual(counts[0], counts[1])

    def test_what_the_form_needs(self):
        url = reverse("feedback-form")
        response = self.client.get(url, {"competition": self.day1.pk})
        self.assertEqual(response.data["event_name"], "Swiss Open")
        self.assertEqual(
            [row["name"] for row in response.data["referees"]],
            ["Anna Arm", "Ben Bein", "Cleo Clinch", "Eva Exam"],
        )
        self.client.force_authenticate(self.cleo.user)
        response = self.client.get(url, {"competition": self.day1.pk})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class FeedbackButtonTests(FeedbackTestCase):
    def allowed(self, user):
        self.client.force_authenticate(user)
        response = self.client.get(reverse("event-detail", args=[self.event.pk]))
        return [day["can_give_feedback"] for day in response.data["competitions"]]

    def test_who_is_offered_feedback(self):
        admin = make_user("admin")
        admin.groups.add(self.national.admins)
        cases = {
            "category admin": (admin, [True, True]),
            "head referee": (self.hanna.user, [True, True]),
            "observer": (self.olga.user, [True, True]),
            "system administrator": (self.staff, [True, True]),
            "referee": (self.cleo.user, [False, False]),
        }
        for name, (user, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.allowed(user), expected)

    def test_not_before_the_day(self):
        self.day2.start = timezone.now() + timedelta(days=2)
        self.day2.save()
        self.assertEqual(self.allowed(self.hanna.user), [True, False])

    def test_no_query_more_for_more_days(self):
        admin = make_user("admin")
        admin.groups.add(self.national.admins)
        for user in (self.hanna.user, admin):
            with self.subTest(user=user.username):
                with CaptureQueriesContext(connection) as before:
                    self.allowed(User.objects.get(pk=user.pk))
                day = Competition.objects.get(pk=self.day1.pk)
                day.pk = None
                day.save()
                day.category.set(self.day1.category.all())
                with CaptureQueriesContext(connection) as after:
                    self.allowed(User.objects.get(pk=user.pk))
                self.assertEqual(len(after), len(before))

    def test_not_for_an_archived_event(self):
        self.event.status = Event.Status.ARCHIVED
        self.event.save()
        self.assertEqual(self.allowed(self.staff), [False, False])


class OwnFeedbackTests(FeedbackTestCase):
    def test_only_the_feedback_about_the_user(self):
        about_ben = self.entry(referee=self.ben)
        self.entry(author=self.ben, referee=self.cleo)
        self.assertEqual(self.listed(self.ben.user, own=1), [])
        self.end_event()
        self.assertEqual(self.listed(self.ben.user, own=1), [about_ben.pk])


class OwnFeedbackListTests(FeedbackTestCase):
    """All feedback about the user, for their grades page."""

    def own(self):
        # A fresh user, without permissions cached from an earlier request.
        user = User.objects.get(pk=self.anna.user_id)
        self.client.force_authenticate(user)
        return self.client.get(reverse("feedback-user"))

    def test_gives_all_entries_about_the_user_with_their_event(self):
        self.end_event()
        mine = [self.entry().pk for _ in range(101)]
        self.entry(referee=self.ben)
        response = self.own()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertCountEqual([entry["id"] for entry in response.data], mine)
        self.assertEqual(response.data[0]["event"], self.day1.event_id)
        self.assertIsNotNone(response.data[0]["event_start"])

    def test_nothing_before_the_event_has_ended(self):
        self.entry()
        self.assertEqual(self.own().data, [])

    def test_needs_a_login(self):
        response = self.client_class().get(reverse("feedback-user"))
        self.assertIn(response.status_code, (401, 403))

    def test_queries_do_not_grow_with_the_entries(self):
        self.end_event()
        self.entry()
        with CaptureQueriesContext(connection) as one:
            self.own()
        for author in (self.hanna, self.olga, self.hanna, self.olga):
            self.entry(author)
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(len(self.own().data), 5)
        self.assertEqual(len(many), len(one))


class ChangeFeedbackTests(FeedbackTestCase):
    def patch(self, entry, user=None, **data):
        if user is not None:
            self.client.force_authenticate(user)
        url = reverse("feedback-detail", args=[entry.pk])
        return self.client.patch(url, data, format="json")

    def test_author_changes_their_entry(self):
        entry = self.entry()
        response = self.patch(entry, voice=2, referee=self.cleo.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        entry.refresh_from_db()
        self.assertEqual((entry.voice, entry.referee), (2, self.cleo))

    def test_others_may_not_change_it(self):
        entry = self.entry()
        response = self.patch(entry, self.olga.user, voice=2)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_author_is_locked_out_after_the_edit_window(self):
        entry = self.entry()
        ContestFeedback.objects.update(created=timezone.now() - timedelta(weeks=5))
        self.assertEqual(self.patch(entry, voice=2).status_code, 403)
        self.assertEqual(self.patch(entry, self.staff, voice=2).status_code, 200)

    def test_competition_cannot_change(self):
        response = self.patch(self.entry(), competition=self.day2.pk)
        self.assertIn("competition", response.data)

    def test_deleting_takes_the_permission(self):
        entry = self.entry()
        url = reverse("feedback-detail", args=[entry.pk])
        self.assertEqual(self.client.delete(url).status_code, 403)
        root = make_superuser()
        self.client.force_authenticate(root)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertIsNotNone(ContestFeedback.all_objects.get().deleted_at)

    def test_pruned_a_year_after_deleting(self):
        self.entry(deleted_at=timezone.now() - timedelta(days=400))
        prune_deleted()
        self.assertFalse(ContestFeedback.all_objects.exists())

    def test_anonymising_the_referee_removes_their_feedback(self):
        self.entry()
        delete_account(self.anna.user)
        self.anna.user.refresh_from_db()
        anonymise(self.anna.user)
        self.assertFalse(ContestFeedback.all_objects.exists())
