"""
Accommodation at events.

Those who edit an event offer accommodation in the event form. A referee who
applies for a competition of an event with offers chooses one of them, or
none, together with the first application for the event. That request
belongs to the event: the referee's applications for its other competitions
point to the same request, so applying for another day asks nothing again.

The referee may change the request until one of their applications is
invited. A referee with an active application but no request, e.g. one whose
withdrawn application an invitor selected again, may make one until they are
invited; after that only the invitor arranges their accommodation.
The request is deleted once the referee withdraws, or is taken off, every application
for the event (see `drop_if_unused`). Applications declined by an
invitation keep it, because an update of the invitation may invite them
again.

The admins and invitors of an event get the requests of the invited referees
that ask for one of the offers, as a CSV file or by e-mail to users and
further addresses (see `request_mails`). The e-mail is not saved.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from collections.abc import Mapping
from datetime import date
from datetime import datetime
from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.db import transaction
from django.db.models import QuerySet
from django.template.loader import render_to_string
from django.utils import formats
from django.utils import timezone
from django.utils import translation
from django.utils.translation import gettext as _

import audit
from accounts.models import user_language
from accounts.users import display_name
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Event
from competition.permissions import can_invite
from helper.spreadsheet import csv_text
from referee.models import Referee

if TYPE_CHECKING:
    from competition.models import Accommodation

Status = Application.Status

# Applications with these statuses no longer need the request.
INACTIVE = (Status.CANCELLED, Status.DECLINED)

# Once an application is invited, the referee may no longer change the
# request: it may already be booked.
LOCKED = (Status.INVITED, Status.PARTICIPATED, Status.NOSHOW)

# The applications whose referees are listed for booking.
BOOKED = (Status.INVITED, Status.PARTICIPATED)


def has_offers(event: Event) -> bool:
    """Tell whether the event offers accommodation."""
    return event.accommodations.exists()


def request_of(referee: Referee, event: Event) -> AccommodationRequest | None:
    """Find the referee's accommodation request for the event.

    Args:
        referee: The referee.
        event: The event.

    Returns:
        The request, None if there is none.
    """
    return AccommodationRequest.objects.filter(referee=referee, event=event).first()


def link_request(
    application: Application,
    requests: Mapping[int, AccommodationRequest] | None = None,
) -> None:
    """Point the application to the referee's request for its event.

    Nothing changes if the referee has no request for the event.

    Args:
        application: The application.
        requests: The requests of the event by referee id, if the caller has
            them already (saves a query per application).
    """
    if requests is None:
        request = request_of(application.user, application.competition.event)
    else:
        request = requests.get(application.user_id)
    if request is not None and application.accommodation_request_id != request.pk:
        application.accommodation_request = request
        application.save(update_fields=["accommodation_request", "modified"])


def link_requests(applications: Iterable[Application]) -> None:
    """Point the applications to the referees' requests for their events.

    Like `link_request` for each application, with the same queries for any
    number of them.

    Args:
        applications: The applications, with their competition's event loaded.
    """
    applications = list(applications)
    requests: dict[tuple[int, int], AccommodationRequest] = {}
    for request in (
        AccommodationRequest.objects.filter(
            referee__in={a.user_id for a in applications},
            event__in={a.competition.event_id for a in applications},
        )
        .select_related("event", "referee__user")
        .order_by("pk")
    ):
        requests.setdefault((request.referee_id, request.event_id), request)
    changed = []
    for application in applications:
        request = requests.get((application.user_id, application.competition.event_id))
        if request is not None and application.accommodation_request_id != request.pk:
            application.accommodation_request = request
            application.modified = timezone.now()
            changed.append(application)
    audit.bulk_save(changed, ["accommodation_request", "modified"])


def active_applications(referee: Referee, event: Event) -> QuerySet[Application]:
    """The referee's applications for the event that still need a request."""
    return Application.objects.filter(user=referee, competition__event=event).exclude(
        status__in=INACTIVE
    )


def invited(referee: Referee, event: Event) -> bool:
    """Tell whether the referee was invited to the event.

    From then on they may no longer ask for accommodation.

    Args:
        referee: The referee.
        event: The event.

    Returns:
        True if one of the referee's applications for the event is invited.
    """
    return Application.objects.filter(
        user=referee, competition__event=event, status__in=LOCKED
    ).exists()


def is_locked(request: AccommodationRequest) -> bool:
    """Whether one of the referee's applications for the event is invited."""
    return request.applications.filter(status__in=LOCKED).exists()


def drop_if_unused(referee: Referee, event: Event) -> None:
    """Delete the referee's request once it is not needed any more.

    That is when none of their applications for the event is active.

    Args:
        referee: The referee.
        event: The event.
    """
    request = request_of(referee, event)
    if request is None:
        return
    if not active_applications(referee, event).exists():
        request.delete()


def request_errors(
    event: Event,
    accommodation: Accommodation | None,
    arrival: date | None,
    departure: date | None,
) -> dict:
    """Find what is wrong with an accommodation request.

    The accommodation must be one of the event's offers, and the stay must
    not end before it starts nor leave the times of the offer.

    Args:
        event: The event.
        accommodation: The requested accommodation.
        arrival: The day of arrival.
        departure: The day of departure.

    Returns:
        The errors by field name, empty if the request is fine.
    """
    errors = {}
    if accommodation is not None and accommodation.event_id != event.pk:
        errors["accommodation"] = [_("This accommodation is not offered at the event.")]
        return errors
    if arrival is not None and departure is not None and departure < arrival:
        errors["departure"] = [_("The departure must not be before the arrival.")]
    if accommodation is None:
        return errors
    first, last = _day(accommodation.start), _day(accommodation.end)
    if arrival is not None and (
        (first is not None and arrival < first) or (last is not None and arrival > last)
    ):
        errors["arrival"] = [_("The accommodation is not available on that day.")]
    if departure is not None and (
        (last is not None and departure > last)
        or (first is not None and departure < first)
    ):
        errors["departure"] = [_("The accommodation is not available on that day.")]
    return errors


def _day(moment: datetime | None) -> date | None:
    """The local day of a time, or None."""
    return timezone.localdate(moment) if moment is not None else None


def can_manage_requests(user: User, event: Event) -> bool:
    """Tell whether the user may see and forward the requests.

    Those who may edit the event and the invitors of its competitions may.

    Args:
        user: The user.
        event: The event.

    Returns:
        True if the user may.
    """
    if not user.is_authenticated or not user.is_active:
        return False
    if user.has_perm("competition.change_event", event):
        return True
    return any(can_invite(user, c) for c in event.competitions.all())


def booking_requests(event: Event) -> QuerySet[AccommodationRequest]:
    """List the requests to book.

    These are the requests for one of the offers by referees invited to a
    competition of the event.

    Args:
        event: The event.

    Returns:
        The requests, by accommodation and name.
    """
    invited = Application.objects.filter(
        competition__event=event, status__in=BOOKED
    ).values("user")
    return (
        AccommodationRequest.objects.filter(
            event=event, accommodation__isnull=False, referee__in=invited
        )
        .select_related("accommodation", "referee__user__account")
        .order_by(
            "accommodation__name",
            "referee__user__last_name",
            "referee__user__first_name",
        )
    )


def _date(value: date | None) -> str:
    """Format a date as day.month.year.

    Args:
        value: The date, if any.

    Returns:
        The text, empty without a date.
    """
    return formats.date_format(value, "d.m.Y") if value else ""


def _rows(requests: Iterable[AccommodationRequest]) -> list[list[str]]:
    """Make the table rows of the requests.

    Args:
        requests: The requests.

    Returns:
        One row of texts for each, as in _header.
    """
    return [
        [
            r.referee.name,
            r.accommodation.name,
            str(r.accommodation.get_type_display()),
            _date(r.arrival),
            _date(r.departure),
            r.remark,
        ]
        for r in requests
    ]


def _header() -> list[str]:
    """Give the headings of the booking table."""
    return [
        _("Name"),
        _("Accommodation"),
        _("Room type"),
        _("Arrival day"),
        _("Departure day"),
        _("Remark"),
    ]


def requests_csv(
    event: Event, requests: Iterable[AccommodationRequest] | None = None
) -> str:
    """The booking list as CSV, in the active language."""
    if requests is None:
        requests = booking_requests(event)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(_header())
    writer.writerows([csv_text(cell) for cell in row] for row in _rows(requests))
    return output.getvalue()


def csv_filename(event: Event) -> str:
    """Give the file name of the event's booking list.

    Args:
        event: The event.

    Returns:
        The name of the CSV file.
    """
    return f"accommodation-{event.slug}-{event.start:%Y}.csv"


def _recipients(
    sender: User | None, users: Iterable[User], emails: Iterable[str]
) -> list[tuple[str | None, str, str]]:
    """Work out who gets the booking list.

    Users get it in their own language and further addresses in the sender's.
    Those without an address are left out, and nobody gets it twice, ignoring
    case.

    Args:
        sender: The sender, whose language is used for further addresses.
        users: The users to write to.
        emails: Further addresses.

    Returns:
        The name, address and language of each recipient.
    """
    sender_language = user_language(sender)
    candidates = [(display_name(u), u.email, user_language(u)) for u in users]
    candidates += [(None, e.strip(), sender_language) for e in emails]
    recipients = []
    seen = set()
    for name, email, language in candidates:
        if email and email.lower() not in seen:
            seen.add(email.lower())
            recipients.append((name, email, language))
    return recipients


def request_mails(
    event: Event,
    sender: User | None,
    users: Iterable[User] = (),
    emails: Iterable[str] = (),
    message: str = "",
) -> list[mail.EmailMessage]:
    """Build the booking list e-mails.

    Each recipient gets a table in the e-mail and the CSV file attached, in
    their language.

    Args:
        event: The event.
        sender: The user who sends it.
        users: The users to write to.
        emails: Further addresses.
        message: The sender's message.

    Returns:
        The e-mails.
    """
    requests = list(booking_requests(event))
    reply_to = [sender.email] if sender is not None and sender.email else []
    messages = []
    for name, email, language in _recipients(sender, users, emails):
        with translation.override(language):
            context = {
                "recipient": name,
                "sender": display_name(sender) if sender else None,
                "message": message,
                "event": event,
                "header": _header(),
                "rows": _rows(requests),
                "frontend_url": settings.FRONTEND_URL,
            }
            subject = _("Accommodation requests: %(event)s") % {"event": event.name}
            text = render_to_string("competition/accommodation_email.txt", context)
            html = render_to_string("competition/accommodation_email.html", context)
            attachment = requests_csv(event, requests)
        message_ = mail.EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
            reply_to=reply_to,
        )
        message_.attach_alternative(html, "text/html")
        message_.attach(csv_filename(event), attachment, "text/csv")
        messages.append(message_)
    return messages


def recipient_addresses(
    sender: User | None, users: Iterable[User] = (), emails: Iterable[str] = ()
) -> list[str]:
    """The addresses the booking list goes to, as `request_mails` sends it."""
    return [email for _name, email, _language in _recipients(sender, users, emails)]


def send_request_mails(
    event: Event,
    sender: User | None,
    users: Iterable[User] = (),
    emails: Iterable[str] = (),
    message: str = "",
) -> list[str]:
    """Send the booking list in the background.

    The sending is queued (see competition.tasks.send_accommodation_mails)
    for when the request's changes are saved. The e-mails are built when they
    are sent, so they list the requests as they are then.

    Args:
        event: The event.
        sender: The user who sends it.
        users: The users to write to.
        emails: Further addresses.
        message: The sender's message.

    Returns:
        The addresses it goes to.
    """
    from competition.tasks import send_accommodation_mails

    users = list(users)
    emails = list(emails)
    addresses = recipient_addresses(sender, users, emails)
    if addresses:
        transaction.on_commit(
            lambda: send_accommodation_mails.delay(
                event.pk,
                sender.pk if sender is not None else None,
                [u.pk for u in users],
                emails,
                message,
            )
        )
    return addresses
