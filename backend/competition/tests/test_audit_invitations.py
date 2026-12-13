from datetime import date

from django.test import TestCase

import audit
from accounts import deletion
from audit.models import LogEntry
from competition.invitations import save_invitation
from competition.invitations import send_invitation
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import InvitedReferee
from ref_sys.tests.factories import make_competition
from ref_sys.tests.factories import make_event
from ref_sys.tests.factories import make_location
from ref_sys.tests.factories import make_user

Role = InvitedReferee.Role


def entries(**filters):
    return LogEntry.objects.filter(**filters).order_by("id")


class InvitationLogTests(TestCase):
    def setUp(self):
        self.invitor = make_user("invitor").referee
        self.anna = make_user("anna", first_name="Anna").referee
        self.bea = make_user("bea", first_name="Bea").referee
        self.event = make_event("Open")
        self.competition = make_competition(self.event, self.invitor)

    def save(self, referees):
        return save_invitation(self.competition, referees, "Invitation", "Text")

    def test_invitation_and_invited_referees_show_on_the_competition(self):
        invitation = self.save([(self.anna, Role.HEAD_REFEREE), self.bea])
        created = entries(target_type__model="invitation").get()
        self.assertEqual(created.action, "created")
        self.assertEqual(created.related_type.model, "competition")
        self.assertEqual(created.related_id, str(self.competition.pk))
        rows = entries(target_type__model="invitedreferee")
        self.assertEqual(rows.count(), 2)
        self.assertEqual({e.related_id for e in rows}, {str(self.competition.pk)})
        self.assertEqual(invitation.invited_referees.count(), 2)

    def test_saving_again_logs_only_what_changed(self):
        self.save([(self.anna, Role.HEAD_REFEREE), self.bea])
        before = LogEntry.objects.count()
        self.save([(self.anna, Role.HEAD_REFEREE), self.bea])
        self.assertEqual(LogEntry.objects.count(), before)

        self.save([(self.bea, Role.HEAD_REFEREE)])
        new = list(LogEntry.objects.order_by("id")[before:])
        invited = [e for e in new if e.target_type.model == "invitedreferee"]
        self.assertEqual(sorted(e.action for e in invited), ["deleted", "updated"])
        updated = next(e for e in invited if e.action == "updated")
        self.assertEqual(
            [(c["field"], c["old"], c["new"]) for c in updated.changes],
            [("role", "referee", "head_referee")],
        )

    def test_moving_the_head_referee(self):
        invitation = self.save([(self.anna, Role.HEAD_REFEREE), self.bea])
        self.save([self.anna, (self.bea, Role.HEAD_REFEREE)])
        roles = {
            row.application.user_id: row.role
            for row in invitation.invited_referees.all()
        }
        self.assertEqual(roles[self.anna.pk], Role.REFEREE)
        self.assertEqual(roles[self.bea.pk], Role.HEAD_REFEREE)

    def test_sending_is_logged(self):
        invitation = self.save([self.anna])
        with audit.scope(actor=self.invitor.user):
            send_invitation(invitation, self.invitor.user, email=False)
        sent = entries(target_type__model="invitation", action="updated").last()
        self.assertIn("sent", [c["field"] for c in sent.changes])
        self.assertEqual(sent.actor, self.invitor.user)


class AccommodationRequestLogTests(TestCase):
    def test_request_shows_on_the_event(self):
        referee = make_user("anna").referee
        event = make_event("Open")
        hotel = Accommodation.objects.create(
            event=event, name="Hotel", address=make_location().address
        )
        request = AccommodationRequest.objects.create(
            event=event, referee=referee, accommodation=hotel
        )
        request.arrival = date(2027, 1, 1)
        request.remark = "Late"
        request.save()
        rows = entries(target_type__model="accommodationrequest")
        self.assertEqual([e.action for e in rows], ["created", "updated"])
        self.assertEqual(rows[0].related_type.model, "event")
        self.assertEqual(rows[0].related_id, str(event.pk))
        self.assertEqual(
            sorted(c["field"] for c in rows[1].changes), ["arrival", "remark"]
        )


class AnonymisingTests(TestCase):
    def test_names_leave_the_log_of_invitations_and_requests(self):
        staff = make_user("staff", is_staff=True)
        invitor = make_user("invitor").referee
        user = make_user("bea", first_name="Bea", last_name="Secretname")
        event = make_event("Open")
        competition = make_competition(event, invitor)
        hotel = Accommodation.objects.create(
            event=event, name="Hotel", address=make_location().address
        )
        with audit.scope(actor=staff):
            save_invitation(competition, [user.referee], "Invitation", "Text")
            AccommodationRequest.objects.create(
                event=event, referee=user.referee, accommodation=hotel, remark="Vegan"
            )
        self.assertTrue(entries(target_type__model="invitedreferee").exists())
        deletion.delete_account(user, by=staff, notify=False)
        deletion.anonymise(user)
        self.assertFalse(
            entries(
                target_type__model__in=["invitedreferee", "accommodationrequest"]
            ).exists()
        )
        dump = " ".join(str(e.changes) + e.target_repr for e in LogEntry.objects.all())
        for secret in ("Secretname", "Vegan", "Bea"):
            self.assertNotIn(secret, dump)
        # The invitation itself stays.
        self.assertTrue(entries(target_type__model="invitation").exists())
