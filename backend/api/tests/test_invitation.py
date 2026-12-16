from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from competition.invitations import head_referee as competition_head_referee
from competition.models import Application
from competition.models import CompetitionCategory
from competition.models import Invitation
from competition.models import InvitedReferee
from helper.models import Address
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_user
from referee.models import Examination
from referee.models import RefereeLicense

Status = Application.Status
Role = InvitedReferee.Role


def referee(username, first_name, last_name, email=True):
    user = make_user(
        username,
        first_name=first_name,
        last_name=last_name,
        email=f"{username}@example.ch" if email else "",
    )
    return user.referee


class InvitationTestCase(APITestCase):
    def setUp(self):
        self.invitor = make_user("invitor", email="invitor@example.ch")
        self.event = make_event("Swiss Open")
        self.competition = make_competition(self.event, self.invitor.referee)
        self.anna = referee("anna", "Anna", "Arm")
        self.ben = referee("ben", "Ben", "Bein")
        self.cleo = referee("cleo", "Cleo", "Clinch")
        self.dan = referee("dan", "Dan", "Dojo", email=False)
        # Only observers of the competition's category can be observers.
        self.observers = CompetitionCategory.objects.get(name="National").observers
        for observer in (self.anna, self.ben, self.cleo):
            observer.user.groups.add(self.observers)
        self.applied = {
            r.pk: Application.objects.create(user=r, competition=self.competition)
            for r in (self.anna, self.ben, self.cleo)
        }
        self.client.force_authenticate(self.invitor)

    def url(self, send=False):
        name = "competition-invitation-send" if send else "competition-invitation"
        return reverse(name, args=[self.competition.pk])

    def data(self, referees, head_referee=None, roles=None, travel=None, **kwargs):
        """Build the payload of an invitation.

        The head referee (added first if missing from the referees) gets the role
        head referee, the others the role given in `roles` or none at all, which
        means referee.

        Args:
            referees: The invited referees.
            head_referee: The head referee.
            roles: The roles of the referees, if not the default.
            travel: The travel groups.
            **kwargs: More fields of the payload.

        Returns:
            The payload.
        """
        referees = list(referees)
        if head_referee is not None and head_referee not in referees:
            referees.insert(0, head_referee)
        roles = roles or {}
        travel = travel or {}
        entries = []
        for referee in referees:
            entry = {"referee": referee.pk}
            if referee in travel:
                entry["travel_group"] = travel[referee]
            if referee == head_referee:
                entry["role"] = Role.HEAD_REFEREE
            elif referee in roles:
                entry["role"] = roles[referee]
            entries.append(entry)
        return {
            "referees": entries,
            "subject": "Invitation Swiss Open",
            "message": "See you on the mat.",
            **kwargs,
        }

    def save(self, *referees, head_referee=None, roles=None, **kwargs):
        return self.client.put(
            self.url(),
            self.data(referees, head_referee, roles, **kwargs),
            format="json",
        )

    def send(self, *referees, head_referee=None, roles=None, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                self.url(send=True),
                self.data(referees, head_referee, roles, **kwargs),
                format="json",
            )

    def status_of(self, referee):
        return Application.objects.get(
            user=referee, competition=self.competition
        ).status


class TestInvitationAccess(InvitationTestCase):
    def test_invitor_may_load_the_invitation(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["invitation"]["id"], None)
        self.assertIn("Swiss Open", response.data["invitation"]["subject"])
        self.assertEqual(len(response.data["applications"]), 3)
        self.assertNotIn("head_referee", response.data["competition"])
        self.assertNotIn("head_referee", response.data["invitation"])

    def test_lists_the_license_asked_for_and_those_held(self):
        regional = RefereeLicense.objects.get(name="Regional")
        national = RefereeLicense.objects.get(name="National B")
        for license in (regional, national):
            Examination.objects.create(
                candidate=self.anna, license=license, date="2030-01-01"
            )
        Examination.objects.create(
            candidate=self.ben, license=regional, date="2030-01-01", passed=False
        )
        data = self.client.get(self.url()).data
        self.assertEqual(data["competition"]["desired_level"], "National B")
        self.assertEqual(data["competition"]["minimum_level"], "Regional")
        # Anna holds two licenses, the highest counts; a failed exam doesn't count.
        self.assertEqual(data["licenses"][self.anna.pk]["name"], "National B")
        self.assertNotIn(self.ben.pk, data["licenses"])

    def test_lists_the_roles(self):
        roles = self.client.get(self.url()).data["roles"]
        self.assertEqual(
            roles,
            [
                {"value": "head_referee", "label": "Head referee"},
                {"value": "observer", "label": "Observer"},
                {"value": "referee", "label": "Referee"},
                {"value": "exam_candidate", "label": "Exam candidate"},
                {"value": "sport_commissioner", "label": "Sport commissioner"},
                {"value": "candidate", "label": "Candidate"},
            ],
        )

    def test_lists_the_referees_who_may_be_observers(self):
        # Dan is in no observer group, the invitor only in another category's.
        other = CompetitionCategory.objects.exclude(name="National").first()
        self.invitor.groups.add(other.observers)
        observers = self.client.get(self.url()).data["observers"]
        self.assertEqual(
            observers, sorted(r.pk for r in (self.anna, self.ben, self.cleo))
        )

    def test_defaults_to_the_selected_applications_as_referees(self):
        for referee in (self.anna, self.ben):
            application = self.applied[referee.pk]
            application.status = Status.SELECTED
            application.save()
        data = self.client.get(self.url()).data["invitation"]
        self.assertCountEqual(
            data["referees"],
            [
                {"referee": self.anna.pk, "role": "referee", "travel_group": None},
                {"referee": self.ben.pk, "role": "referee", "travel_group": None},
            ],
        )

    def test_others_may_not(self):
        self.client.force_authenticate(self.anna.user)
        for response in (
            self.client.get(self.url()),
            self.save(self.anna),
            self.send(self.anna, head_referee=self.anna),
        ):
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Invitation.objects.exists())

    def test_staff_may(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_200_OK)

    def test_event_shows_who_may_invite(self):
        response = self.client.get(reverse("event-detail", args=[self.event.pk]))
        self.assertTrue(response.data["competitions"][0]["can_invite"])
        self.client.force_authenticate(self.anna.user)
        response = self.client.get(reverse("event-detail", args=[self.event.pk]))
        self.assertFalse(response.data["competitions"][0]["can_invite"])


class TestSaveInvitation(InvitationTestCase):
    def test_marks_selected_and_not_selected(self):
        response = self.save(self.anna, self.ben, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.anna), Status.SELECTED)
        self.assertEqual(self.status_of(self.ben), Status.SELECTED)
        self.assertEqual(self.status_of(self.cleo), Status.NOTSELECTED)
        self.assertEqual(len(mail.outbox), 0)

    def test_adds_referees_who_did_not_apply(self):
        response = self.save(self.anna, self.dan)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.dan), Status.SELECTED)
        self.assertCountEqual(
            response.data["invitation"]["referees"],
            [
                {"referee": self.anna.pk, "role": "referee", "travel_group": None},
                {"referee": self.dan.pk, "role": "referee", "travel_group": None},
            ],
        )

    def test_assigns_roles(self):
        response = self.save(
            self.anna,
            self.ben,
            self.cleo,
            self.dan,
            head_referee=self.anna,
            roles={
                self.ben: Role.OBSERVER,
                self.cleo: Role.CANDIDATE,
                self.dan: Role.EXAM_CANDIDATE,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            response.data["invitation"]["referees"],
            [
                {"referee": self.anna.pk, "role": "head_referee", "travel_group": None},
                {"referee": self.ben.pk, "role": "observer", "travel_group": None},
                {"referee": self.cleo.pk, "role": "candidate", "travel_group": None},
                {
                    "referee": self.dan.pk,
                    "role": "exam_candidate",
                    "travel_group": None,
                },
            ],
        )
        invitation = Invitation.objects.get()
        self.assertEqual(invitation.head_referee, self.anna)
        self.assertEqual(
            invitation.invited_referees.get(application__user=self.ben).role,
            Role.OBSERVER,
        )

    def test_role_defaults_to_referee(self):
        self.save(self.anna)
        row = InvitedReferee.objects.get()
        self.assertEqual(row.role, Role.REFEREE)
        self.assertIsNone(row.invitation.head_referee)

    def test_rejects_invalid_role(self):
        response = self.save(self.anna, roles={self.anna: "coach"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referees", response.data)
        self.assertFalse(Invitation.objects.exists())

    def test_only_one_head_referee(self):
        response = self.save(
            self.anna,
            self.ben,
            roles={self.anna: Role.HEAD_REFEREE, self.ben: Role.HEAD_REFEREE},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn(
            "Only one head referee can be selected.", str(response.data["referees"])
        )
        self.assertFalse(Invitation.objects.exists())

    def test_each_referee_only_once(self):
        data = self.data([self.anna])
        data["referees"].append({"referee": self.anna.pk, "role": "observer"})
        response = self.client.put(self.url(), data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referees", response.data)

    def test_many_of_the_other_roles(self):
        response = self.save(
            self.anna,
            self.ben,
            self.cleo,
            roles={self.anna: Role.OBSERVER, self.ben: Role.OBSERVER},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(InvitedReferee.objects.filter(role=Role.OBSERVER).count(), 2)

    def test_head_referee_is_kept_in_the_draft(self):
        self.save(self.anna, head_referee=self.ben)
        self.assertEqual(self.status_of(self.ben), Status.SELECTED)
        self.assertEqual(Invitation.objects.get().head_referee, self.ben)
        # The competition has a head referee only once the invitation is sent.
        self.assertIsNone(competition_head_referee(self.competition))

    def test_changing_roles_in_the_draft(self):
        self.save(self.anna, self.ben, head_referee=self.anna)
        response = self.save(self.anna, self.ben, head_referee=self.ben)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Invitation.objects.get().head_referee, self.ben)
        self.assertEqual(
            InvitedReferee.objects.get(application__user=self.anna).role, Role.REFEREE
        )

    def test_saving_again_updates_the_draft(self):
        self.save(self.anna, self.ben)
        response = self.save(self.cleo, subject="Changed")
        self.assertEqual(Invitation.objects.count(), 1)
        self.assertEqual(response.data["invitation"]["subject"], "Changed")
        self.assertEqual(self.status_of(self.anna), Status.NOTSELECTED)
        self.assertEqual(self.status_of(self.cleo), Status.SELECTED)

    def test_cancelled_applications_cannot_be_invited(self):
        application = self.applied[self.cleo.pk]
        application.status = Status.CANCELLED
        application.save()
        response = self.save(self.anna, self.cleo)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Cleo Clinch", str(response.data["referees"]))
        self.save(self.anna)
        self.assertEqual(self.status_of(self.cleo), Status.CANCELLED)


class TestSendInvitation(InvitationTestCase):
    def test_marks_invited_and_declined(self):
        response = self.send(self.anna, self.ben, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.anna), Status.INVITED)
        self.assertEqual(self.status_of(self.ben), Status.INVITED)
        self.assertEqual(self.status_of(self.cleo), Status.DECLINED)
        self.assertIsNotNone(response.data["last_sent"]["sent"])

    def test_the_invitation_is_logged_once_when_saved_and_sent_together(self):
        from audit.models import LogEntry

        self.send(self.anna, self.ben, head_referee=self.anna)

        entries = LogEntry.objects.filter(target_type__model="invitation")
        self.assertEqual([e.action for e in entries], ["created"])
        self.assertIn("sent", {c["field"] for c in entries[0].changes})

    def test_a_draft_that_is_sent_is_logged_once(self):
        from audit.models import LogEntry

        self.save(self.anna, head_referee=self.anna)
        before = (
            LogEntry.objects.order_by("-id").values_list("id", flat=True).first() or 0
        )
        self.send(self.anna, self.ben, head_referee=self.anna, subject="Changed")

        entries = LogEntry.objects.filter(
            target_type__model="invitation", id__gt=before
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(
            {c["field"] for c in entries[0].changes} >= {"sent", "sender"}, True
        )

    def test_head_referee_of_the_competition(self):
        self.send(self.anna, self.ben, head_referee=self.ben)
        self.assertEqual(competition_head_referee(self.competition), self.ben)

    def test_mails_list_of_invited_referees_by_role(self):
        self.send(
            self.anna,
            self.ben,
            self.dan,
            self.cleo,
            head_referee=self.ben,
            roles={self.cleo: Role.OBSERVER},
        )
        recipients = sorted(m.to[0] for m in mail.outbox)
        # Dan has no e-mail address; the invitor gets a copy.
        self.assertEqual(
            recipients,
            [
                "anna@example.ch",
                "ben@example.ch",
                "cleo@example.ch",
                "invitor@example.ch",
            ],
        )
        message = next(m for m in mail.outbox if m.to == ["anna@example.ch"])
        self.assertEqual(message.subject, "Invitation Swiss Open")
        self.assertEqual(message.reply_to, ["invitor@example.ch"])
        self.assertIn("See you on the mat.", message.body)
        self.assertIn(
            "Head referee (1):\n- Ben Bein\n\n"
            "Observers (1):\n- Cleo Clinch\n\n"
            "Referees (2):\n- Anna Arm\n- Dan Dojo\n",
            message.body,
        )
        self.assertNotIn("Candidates", message.body)
        html = message.alternatives[0].content
        self.assertIn("Head referee (1)</h3>", html)
        self.assertIn("Referees (2)</h3>", html)
        self.assertIn("Observers (1)</h3>", html)
        self.assertLess(
            html.index("<li>Ben Bein</li>"), html.index("<li>Anna Arm</li>")
        )
        self.assertLess(
            html.index("<li>Cleo Clinch</li>"), html.index("<li>Dan Dojo</li>")
        )

    def test_html_mail_has_the_logo_header_from_the_frontend(self):
        self.send(self.anna, head_referee=self.anna)
        message = next(m for m in mail.outbox if m.to == ["anna@example.ch"])
        html = message.alternatives[0].content
        self.assertIn(
            '<img src="http://frontend.test/email/swissref-header@2x.png"', html
        )
        self.assertIn('alt="SwissRef \u2013 Swiss Referees"', html)
        # The content is still there, inside the layout.
        self.assertIn("See you on the mat.", html)
        self.assertLess(
            html.index("swissref-header"), html.index("See you on the mat.")
        )

    def test_reports_referees_without_email(self):
        response = self.send(self.anna, self.dan, head_referee=self.anna)
        self.assertEqual(response.data["missing_email"], ["Dan Dojo"])

    def test_needs_referees_and_head_referee(self):
        response = self.send(self.anna)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            [str(e) for e in response.data["head_referee"]],
            ["Select the head referee."],
        )
        response = self.send()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referees", response.data)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

    def test_sends_the_saved_draft(self):
        self.save(self.anna)
        self.send(self.anna, self.ben, head_referee=self.anna)
        invitation = Invitation.objects.get()
        self.assertIsNotNone(invitation.sent)
        self.assertEqual(invitation.sender, self.invitor)


class TestUpdateInvitation(InvitationTestCase):
    def setUp(self):
        super().setUp()
        self.send(self.anna, self.ben, head_referee=self.anna)
        mail.outbox.clear()

    def test_loads_sent_invitation_as_starting_point(self):
        data = self.client.get(self.url()).data
        self.assertIsNone(data["invitation"]["id"])
        self.assertEqual(
            data["invitation"]["referees"],
            [
                {"referee": self.anna.pk, "role": "head_referee", "travel_group": None},
                {"referee": self.ben.pk, "role": "referee", "travel_group": None},
            ],
        )
        self.assertEqual(data["last_sent"]["referees"], data["invitation"]["referees"])

    def test_role_changes_in_the_draft_leave_the_sent_invitation_alone(self):
        self.save(
            self.anna, self.ben, head_referee=self.ben, roles={self.anna: Role.OBSERVER}
        )
        data = self.client.get(self.url()).data
        self.assertEqual(
            data["last_sent"]["referees"],
            [
                {"referee": self.anna.pk, "role": "head_referee", "travel_group": None},
                {"referee": self.ben.pk, "role": "referee", "travel_group": None},
            ],
        )
        self.assertCountEqual(
            data["invitation"]["referees"],
            [
                {"referee": self.ben.pk, "role": "head_referee", "travel_group": None},
                {"referee": self.anna.pk, "role": "observer", "travel_group": None},
            ],
        )
        self.assertEqual(competition_head_referee(self.competition), self.anna)

    def test_invited_stay_invited_until_the_update_is_sent(self):
        self.save(self.anna, self.cleo, head_referee=self.anna)
        self.assertEqual(self.status_of(self.ben), Status.INVITED)
        self.assertEqual(self.status_of(self.anna), Status.INVITED)
        self.assertEqual(self.status_of(self.cleo), Status.SELECTED)
        self.assertEqual(len(mail.outbox), 0)

    def test_sending_the_update(self):
        self.send(self.anna, self.cleo, head_referee=self.cleo)
        self.assertEqual(self.status_of(self.ben), Status.DECLINED)
        self.assertEqual(self.status_of(self.cleo), Status.INVITED)
        first, update = Invitation.objects.order_by("created")
        self.assertEqual(update.previous_invitation, first)
        self.assertIn("update of the invitation", mail.outbox[0].body)
        self.assertEqual(competition_head_referee(self.competition), self.cleo)
        self.assertEqual(first.head_referee, self.anna)


class TestFurtherRecipients(InvitationTestCase):
    def setUp(self):
        super().setUp()
        self.coach = make_user("coach", first_name="Carl", last_name="Coach")
        self.coach.email = "coach@example.ch"
        self.coach.save()
        self.nomail = make_user("nomail", first_name="No", last_name="Mail")

    def test_saves_users_and_addresses(self):
        response = self.save(
            self.anna,
            copy_users=[self.coach.pk],
            copy_emails=["office@example.ch", "Office@example.ch", "club@example.ch"],
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data = response.data["invitation"]
        self.assertEqual(data["copy_users"], [self.coach.pk])
        self.assertEqual(data["copy_emails"], ["office@example.ch", "club@example.ch"])

    def test_rejects_invalid_addresses(self):
        response = self.save(self.anna, copy_emails=["not an address"])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("copy_emails", response.data)

    def test_sends_a_copy_to_each_once(self):
        self.send(
            self.anna,
            head_referee=self.anna,
            copy_users=[self.coach.pk, self.nomail.pk],
            copy_emails=["office@example.ch", "ANNA@example.ch"],
        )
        recipients = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(
            recipients,
            [
                "anna@example.ch",
                "coach@example.ch",
                "invitor@example.ch",
                "office@example.ch",
            ],
        )
        copy = next(m for m in mail.outbox if m.to == ["office@example.ch"])
        self.assertTrue(copy.body.startswith("Hello"))
        self.assertIn("Head referee (1):\n- Anna Arm\n", copy.body)
        coach = next(m for m in mail.outbox if m.to == ["coach@example.ch"])
        self.assertTrue(coach.body.startswith("Dear Carl Coach"))

    def test_reports_recipients_without_email(self):
        response = self.send(
            self.anna, head_referee=self.anna, copy_users=[self.nomail.pk]
        )
        self.assertEqual(response.data["missing_email"], ["No Mail"])

    def test_carries_recipients_over_to_the_update(self):
        self.send(
            self.anna,
            head_referee=self.anna,
            copy_users=[self.coach.pk],
            copy_emails=["office@example.ch"],
        )
        data = self.client.get(self.url()).data["invitation"]
        self.assertEqual(data["copy_users"], [self.coach.pk])
        self.assertEqual(data["copy_emails"], ["office@example.ch"])


class TestStaffInvitesCancelled(InvitationTestCase):
    def setUp(self):
        super().setUp()
        self.cancelled = self.applied[self.cleo.pk]
        self.cancelled.status = Status.CANCELLED
        self.cancelled.save()
        self.declined = self.applied[self.ben.pk]
        self.declined.status = Status.DECLINED
        self.declined.save()

    def selectable(self):
        data = self.client.get(self.url()).data["applications"]
        return {a["user"]: a["selectable"] for a in data}

    def test_invitor_may_not_invite_cancelled(self):
        self.assertFalse(self.selectable()[self.cleo.pk])
        response = self.save(self.cleo)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.save(self.anna, head_referee=self.cleo)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.status_of(self.cleo), Status.CANCELLED)

    def test_invitor_may_invite_declined_again(self):
        self.assertTrue(self.selectable()[self.ben.pk])
        self.save(self.ben)
        self.assertEqual(self.status_of(self.ben), Status.SELECTED)

    def test_staff_and_superusers_may_select_and_invite_cancelled(self):
        for user in (
            make_user("staff", is_staff=True),
            make_user("root", is_superuser=True),
        ):
            with self.subTest(user=user.username):
                self.cancelled.status = Status.CANCELLED
                self.cancelled.save()
                self.client.force_authenticate(user)
                self.assertTrue(self.selectable()[self.cleo.pk])
                response = self.save(self.cleo, self.ben, head_referee=self.cleo)
                self.assertEqual(
                    response.status_code, status.HTTP_200_OK, response.data
                )
                self.assertEqual(self.status_of(self.cleo), Status.SELECTED)
                self.assertEqual(self.status_of(self.ben), Status.SELECTED)

    def test_staff_sends_to_cancelled(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        response = self.send(self.cleo, head_referee=self.cleo)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.cleo), Status.INVITED)
        self.assertIn("cleo@example.ch", [m.to[0] for m in mail.outbox])

    def test_cancelled_stay_cancelled_when_not_selected(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.send(self.anna, head_referee=self.anna)
        self.assertEqual(self.status_of(self.cleo), Status.CANCELLED)

    def test_selected_by_staff_can_be_kept_by_the_invitor(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.save(self.cleo)
        self.client.force_authenticate(self.invitor)
        response = self.save(self.cleo, self.anna, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.cleo), Status.SELECTED)


class TestReadOwnInvitation(InvitationTestCase):
    def setUp(self):
        super().setUp()
        self.coach = make_user("coach", email="coach@example.ch")

    def own(self, referee):
        self.client.force_authenticate(referee.user)
        response = self.client.get(reverse("application-create-list"))
        return {a["id"]: a for a in response.data["results"]}

    def read(self, referee):
        self.client.force_authenticate(referee.user)
        application = self.applied[referee.pk]
        return self.client.get(reverse("application-invitation", args=[application.pk]))

    def test_shows_the_invitation_sent_last_to_the_invited(self):
        self.send(
            self.anna,
            self.ben,
            self.cleo,
            head_referee=self.ben,
            roles={self.cleo: Role.CANDIDATE},
            copy_users=[self.coach.pk],
            copy_emails=["office@example.ch"],
        )
        self.assertTrue(
            self.own(self.anna)[self.applied[self.anna.pk].pk]["has_invitation"]
        )
        response = self.read(self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(data["subject"], "Invitation Swiss Open")
        self.assertEqual(data["message"], "See you on the mat.")
        self.assertEqual(data["event_name"], "Swiss Open")
        self.assertIsNotNone(data["sent"])
        self.assertFalse(data["is_update"])
        self.assertEqual(
            data["groups"],
            [
                {
                    "role": "head_referee",
                    "label": "Head referee",
                    "referees": ["Ben Bein"],
                },
                {"role": "referee", "label": "Referees", "referees": ["Anna Arm"]},
                {
                    "role": "candidate",
                    "label": "Candidates",
                    "referees": ["Cleo Clinch"],
                },
            ],
        )
        self.assertNotIn("referees", data)
        self.assertEqual(data["role"], "referee")
        self.assertEqual(data["role_display"], "Referee")
        data = self.read(self.ben).data
        self.assertEqual(data["role"], "head_referee")
        self.assertEqual(data["role_display"], "Head referee")
        self.assertEqual(self.read(self.cleo).data["role"], "candidate")
        # Further recipients stay private.
        self.assertNotIn("office@example.ch", str(data))
        self.assertNotIn("copy_users", data)

    def test_lists_the_competition_with_the_application(self):
        overview = self.own(self.anna)[self.applied[self.anna.pk].pk][
            "competition_overview"
        ]
        self.assertEqual(overview["id"], self.competition.pk)
        self.assertEqual(overview["event"]["name"], "Swiss Open")
        self.assertIn("name", overview["event"]["location"])
        self.assertIn("start", overview)

    def test_not_for_those_not_invited(self):
        self.send(self.anna, head_referee=self.anna)
        self.assertFalse(
            self.own(self.cleo)[self.applied[self.cleo.pk].pk]["has_invitation"]
        )
        self.assertEqual(self.read(self.cleo).status_code, status.HTTP_404_NOT_FOUND)

    def test_not_before_sending(self):
        self.save(self.anna, head_referee=self.anna)
        self.assertFalse(
            self.own(self.anna)[self.applied[self.anna.pk].pk]["has_invitation"]
        )
        self.assertEqual(self.read(self.anna).status_code, status.HTTP_404_NOT_FOUND)

    def test_shows_the_update_and_hides_it_from_those_left_out(self):
        self.send(self.anna, self.ben, head_referee=self.anna)
        self.client.force_authenticate(self.invitor)
        self.send(self.anna, head_referee=self.anna, subject="Changed")
        response = self.read(self.anna)
        self.assertEqual(response.data["subject"], "Changed")
        self.assertTrue(response.data["is_update"])
        self.assertEqual(self.read(self.ben).status_code, status.HTTP_404_NOT_FOUND)

    def test_only_own_applications(self):
        self.send(self.anna, head_referee=self.anna)
        self.client.force_authenticate(self.cleo.user)
        application = self.applied[self.anna.pk]
        response = self.client.get(
            reverse("application-invitation", args=[application.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class TestMarkInvitationSent(InvitationTestCase):
    """The invitor sends the e-mail from their own mail program."""

    def mark_sent(self, *referees, head_referee=None, roles=None, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                reverse("competition-invitation-mark-sent", args=[self.competition.pk]),
                self.data(referees, head_referee, roles, **kwargs),
                format="json",
            )

    def test_marks_invited_and_declined_without_mails(self):
        response = self.mark_sent(self.anna, self.ben, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(self.status_of(self.anna), Status.INVITED)
        self.assertEqual(self.status_of(self.ben), Status.INVITED)
        self.assertEqual(self.status_of(self.cleo), Status.DECLINED)
        self.assertEqual(len(mail.outbox), 0)
        invitation = Invitation.objects.get()
        self.assertIsNotNone(invitation.sent)
        self.assertEqual(invitation.sender, self.invitor)
        self.assertFalse(invitation.emailed)
        self.assertEqual(competition_head_referee(self.competition), self.anna)

    def test_responds_with_the_overview_and_the_email(self):
        response = self.mark_sent(
            self.anna, self.dan, head_referee=self.anna, copy_emails=["o@example.ch"]
        )
        data = response.data
        self.assertIsNotNone(data["last_sent"]["sent"])
        self.assertFalse(data["last_sent"]["emailed"])
        self.assertIsNone(data["invitation"]["id"])
        self.assertEqual(len(data["applications"]), 4)
        email = data["email"]
        self.assertEqual(email["subject"], "Invitation Swiss Open")
        self.assertTrue(email["body"].startswith("Hello\n"))
        self.assertIn("Head referee (1):\n- Anna Arm\n", email["body"])
        self.assertIn("Referees (1):\n- Dan Dojo\n", email["body"])
        self.assertNotIn("update of the invitation", email["body"])
        self.assertEqual(
            email["recipients"],
            ["anna@example.ch", "invitor@example.ch", "o@example.ch"],
        )
        self.assertEqual(email["missing_email"], ["Dan Dojo"])

    def test_needs_referees_and_head_referee(self):
        response = self.mark_sent(self.anna)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("head_referee", response.data)
        response = self.mark_sent()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referees", response.data)
        self.assertFalse(Invitation.objects.filter(sent__isnull=False).exists())
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

    def test_others_may_not(self):
        self.client.force_authenticate(self.anna.user)
        response = self.mark_sent(self.anna, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(None)
        response = self.mark_sent(self.anna, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(Invitation.objects.exists())
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

    def test_staff_may(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        response = self.mark_sent(self.anna, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_only_post(self):
        url = reverse("competition-invitation-mark-sent", args=[self.competition.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_sending_an_update_by_email_afterwards(self):
        self.mark_sent(self.anna, self.ben, head_referee=self.anna)
        response = self.send(self.anna, self.cleo, head_referee=self.cleo)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["last_sent"]["emailed"])
        first, update = Invitation.objects.order_by("created")
        self.assertFalse(first.emailed)
        self.assertTrue(update.emailed)
        self.assertEqual(update.previous_invitation, first)
        self.assertEqual(self.status_of(self.ben), Status.DECLINED)
        self.assertEqual(self.status_of(self.cleo), Status.INVITED)
        self.assertEqual(
            sorted(m.to[0] for m in mail.outbox),
            ["anna@example.ch", "cleo@example.ch", "invitor@example.ch"],
        )
        self.assertIn("update of the invitation", mail.outbox[0].body)

    def test_marking_an_update_as_sent(self):
        self.send(self.anna, head_referee=self.anna)
        mail.outbox.clear()
        response = self.mark_sent(self.anna, self.ben, head_referee=self.ben)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.status_of(self.ben), Status.INVITED)
        self.assertIn("update of the invitation", response.data["email"]["body"])


class TestInvitationEmailText(InvitationTestCase):
    """The e-mail to copy into the invitor's own mail program, unsaved."""

    def setUp(self):
        super().setUp()
        self.coach = make_user("coach", first_name="Carl", last_name="Coach")
        self.coach.email = "coach@example.ch"
        self.coach.save()
        self.nomail = make_user("nomail", first_name="No", last_name="Mail")

    def email(self, *referees, head_referee=None, roles=None, **kwargs):
        return self.client.post(
            reverse("competition-invitation-email", args=[self.competition.pk]),
            self.data(referees, head_referee, roles, **kwargs),
            format="json",
        )

    def test_renders_the_email_of_the_form(self):
        response = self.email(
            self.anna,
            self.ben,
            self.cleo,
            self.dan,
            head_referee=self.ben,
            roles={self.cleo: Role.OBSERVER, self.dan: Role.CANDIDATE},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        data = response.data
        self.assertEqual(data["subject"], "Invitation Swiss Open")
        body = data["body"]
        self.assertTrue(body.startswith("Hello\n"))
        self.assertIn("See you on the mat.", body)
        self.assertIn("Swiss Open\nDate: ", body)
        self.assertIn(
            "Head referee (1):\n- Ben Bein\n\n"
            "Observers (1):\n- Cleo Clinch\n\n"
            "Referees (1):\n- Anna Arm\n\n"
            "Candidates (1):\n- Dan Dojo\n",
            body,
        )
        self.assertNotIn("update of the invitation", body)
        self.assertEqual(
            data["recipients"],
            [
                "ben@example.ch",
                "cleo@example.ch",
                "anna@example.ch",
                "invitor@example.ch",
            ],
        )
        self.assertEqual(data["missing_email"], ["Dan Dojo"])

    def test_body_is_the_email_a_further_recipient_gets(self):
        form = {
            "head_referee": self.anna,
            "roles": {self.ben: Role.EXAM_CANDIDATE},
            "copy_emails": ["office@example.ch"],
        }
        body = self.email(self.anna, self.ben, **form).data["body"]
        self.send(self.anna, self.ben, **form)
        copy = next(m for m in mail.outbox if m.to == ["office@example.ch"])
        self.assertEqual(body, copy.body)

    def test_recipients_in_order_without_repetitions(self):
        response = self.email(
            self.anna,
            self.dan,
            head_referee=self.anna,
            copy_users=[self.coach.pk, self.nomail.pk, self.invitor.pk],
            copy_emails=["office@example.ch", "ANNA@example.ch", "Office@example.ch"],
        )
        self.assertEqual(
            response.data["recipients"],
            [
                "anna@example.ch",
                "invitor@example.ch",
                "coach@example.ch",
                "office@example.ch",
            ],
        )
        self.assertEqual(response.data["missing_email"], ["Dan Dojo", "No Mail"])

    def test_saves_nothing(self):
        self.save(self.anna, subject="Draft")
        draft = Invitation.objects.get()
        modified = draft.modified
        response = self.email(self.ben, self.cleo, head_referee=self.ben)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(Invitation.objects.count(), 1)
        draft.refresh_from_db()
        self.assertEqual(draft.subject, "Draft")
        self.assertEqual(draft.modified, modified)
        self.assertEqual(
            [r.application.user for r in draft.invited_referees.all()], [self.anna]
        )
        self.assertEqual(self.status_of(self.anna), Status.SELECTED)
        self.assertEqual(self.status_of(self.ben), Status.NOTSELECTED)
        self.assertEqual(len(mail.outbox), 0)

    def test_creates_no_draft_nor_applications(self):
        response = self.email(self.dan, head_referee=self.anna)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(Invitation.objects.exists())
        self.assertFalse(Application.objects.filter(user=self.dan).exists())
        self.assertEqual(self.status_of(self.anna), Status.APPLIED)

    def test_works_without_a_head_referee(self):
        response = self.email(self.anna, self.ben)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertNotIn("Head referee", response.data["body"])
        self.assertIn("Referees (2):\n- Anna Arm\n- Ben Bein\n", response.data["body"])

    def test_is_an_update_once_an_invitation_was_sent(self):
        self.send(self.anna, head_referee=self.anna)
        response = self.email(self.anna, self.ben, head_referee=self.ben)
        self.assertIn("update of the invitation", response.data["body"])

    def test_validates_like_saving(self):
        response = self.email(self.anna, roles={self.anna: "coach"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("referees", response.data)
        response = self.email(
            self.anna,
            self.ben,
            roles={self.anna: Role.HEAD_REFEREE, self.ben: Role.HEAD_REFEREE},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn(
            "Only one head referee can be selected.", str(response.data["referees"])
        )
        response = self.email(self.anna, copy_emails=["not an address"])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("copy_emails", response.data)

    def test_others_may_not(self):
        self.client.force_authenticate(self.anna.user)
        self.assertEqual(self.email(self.anna).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(None)
        self.assertEqual(
            self.email(self.anna).status_code, status.HTTP_401_UNAUTHORIZED
        )

    def test_staff_may(self):
        self.client.force_authenticate(make_user("staff", is_staff=True))
        self.assertEqual(self.email(self.anna).status_code, status.HTTP_200_OK)


class TestInvitationEmailed(InvitationTestCase):
    def test_sent_by_email_is_marked_as_emailed(self):
        response = self.send(self.anna, head_referee=self.anna)
        self.assertTrue(Invitation.objects.get().emailed)
        self.assertTrue(response.data["last_sent"]["emailed"])

    def test_overview_shows_emailed(self):
        self.assertTrue(self.client.get(self.url()).data["invitation"]["emailed"])
        self.save(self.anna)
        data = self.client.get(self.url()).data
        self.assertTrue(data["invitation"]["emailed"])
        self.assertIsNone(data["last_sent"])


class TestTravelGroups(InvitationTestCase):
    """Referees can be put into numbered travel groups (carpools)."""

    def setUp(self):
        super().setUp()
        address = Address.objects.create(
            street="Mattenweg", house_number="1", area_code="8000", city="Zürich"
        )
        self.anna.address = address
        self.anna.save()

    def groups(self):
        return {
            r["referee"]: r["travel_group"]
            for r in self.client.get(self.url()).data["invitation"]["referees"]
        }

    def test_saves_the_groups(self):
        response = self.save(
            self.anna,
            self.ben,
            self.cleo,
            head_referee=self.anna,
            travel={self.anna: 1, self.ben: 1, self.cleo: 2},
            travel_groups=2,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["invitation"]["travel_groups"], 2)
        self.assertEqual(
            self.groups(), {self.anna.pk: 1, self.ben.pk: 1, self.cleo.pk: 2}
        )

    def test_changes_and_removes_groups(self):
        self.save(self.anna, self.ben, travel={self.anna: 1}, travel_groups=1)
        self.save(self.anna, self.ben, travel={self.ben: 2}, travel_groups=2)
        self.assertEqual(self.groups(), {self.anna.pk: None, self.ben.pk: 2})

    def test_refuses_a_group_that_does_not_exist(self):
        response = self.save(self.anna, travel={self.anna: 3}, travel_groups=2)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Anna Arm", str(response.data["referees"]))

    def test_refuses_too_many_groups(self):
        response = self.save(self.anna, travel_groups=21)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_email_lists_groups_but_no_address(self):
        body = self.client.post(
            reverse("competition-invitation-email", args=[self.competition.pk]),
            self.data(
                [self.anna, self.ben, self.cleo],
                head_referee=self.anna,
                travel={self.anna: 1, self.ben: 1},
                travel_groups=2,
            ),
            format="json",
        ).data["body"]
        self.assertIn("- Anna Arm (G1)\n", body)
        self.assertNotIn("Zürich", body)
        self.assertIn("- Ben Bein (G1)", body)
        self.assertIn("- Cleo Clinch\n", body)
        self.assertIn("Travel groups:\nG1: Anna Arm, Ben Bein\n", body)
        self.assertNotIn("G2", body)

    def test_email_without_groups_has_no_travel_section(self):
        body = self.client.post(
            reverse("competition-invitation-email", args=[self.competition.pk]),
            self.data([self.ben], head_referee=self.ben),
            format="json",
        ).data["body"]
        self.assertNotIn("Travel groups", body)
        self.assertIn("- Ben Bein\n", body)

    def test_sent_email_has_the_groups(self):
        self.send(
            self.anna,
            self.ben,
            head_referee=self.anna,
            travel={self.anna: 1, self.ben: 1},
            travel_groups=1,
        )
        body = mail.outbox[0].body
        self.assertIn("Travel groups", body)
        self.assertIn("G1: Anna Arm, Ben Bein", body)
