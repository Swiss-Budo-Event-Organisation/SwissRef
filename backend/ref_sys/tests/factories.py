"""
Factories for the tests of every app: users, permissions, locations, events
and competitions with the categories and licenses the migrations create.
"""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.auth.models import User
from django.utils import timezone

from competition.groups import SYSTEM_ADMIN_GROUP
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import Event
from helper.models import Address
from helper.models import Location
from referee.models import RefereeLicense


def make_user(username="john", password="s3cret-Pa55word", **kwargs):
    """Create a user. Staff members join the system administrators' group,
    as staff members did by migration; `system_admin=False` leaves them out."""
    system_admin = kwargs.pop("system_admin", True)
    user = User.objects.create_user(username=username, password=password, **kwargs)
    if user.is_staff and system_admin:
        # Not through the relation, which the audit log would record.
        User.groups.through.objects.create(
            user=user, group=Group.objects.get(name=SYSTEM_ADMIN_GROUP)
        )
        user = User.objects.get(pk=user.pk)
    return user


def make_superuser(username="root", password="s3cret-Pa55word", **kwargs):
    kwargs.setdefault("email", f"{username}@example.com")
    return User.objects.create_superuser(username=username, password=password, **kwargs)


def member_of(username, *group_names, **kwargs):
    """A user in the named groups, fresh so no permissions are cached. They are
    no customer of the shop, as accounts are by default, unless named."""
    user = make_user(username, **kwargs)
    # Not through the relation, which the audit log would record.
    User.groups.through.objects.filter(user=user, group__name="Shop customers").delete()
    user.groups.add(*Group.objects.filter(name__in=group_names))
    return User.objects.get(pk=user.pk)


def grant(user, *codenames):
    user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))
    # Drop the cached permissions so the new ones are seen.
    return User.objects.get(pk=user.pk)


def make_location(name="Dojo"):
    address = Address.objects.create(street="Main Street", city="Bern")
    return Location.objects.create(name=name, address=address)


def make_event(name="Test Event", start=None, location=None, **kwargs):
    if start is None:
        start = timezone.now() + timedelta(days=30)
    if location is None:
        location = make_location()
    return Event.create(name=name, start=start, location=location, **kwargs)


def make_competition(event, invitor, category_names=("National",), **kwargs):
    fields = {
        "minimum_level": RefereeLicense.objects.get(name="Regional"),
        "desired_level": RefereeLicense.objects.get(name="National B"),
        "start": event.start,
        "duration": timedelta(hours=8),
        "application_open": timezone.now() - timedelta(days=1),
        "application_close": timezone.now() + timedelta(days=10),
        **kwargs,
    }
    competition = Competition.objects.create(event=event, invitor=invitor, **fields)
    competition.category.set(
        CompetitionCategory.objects.filter(name__in=category_names)
    )
    return competition


def join_system_admins(user):
    """Add the user to the system administrators' group.

    Not through the relation, which the audit log would record. Returns the
    user fresh from the database, so that no permissions are cached.
    """
    User.groups.through.objects.get_or_create(
        user=user, group=Group.objects.get(name=SYSTEM_ADMIN_GROUP)
    )
    return User.objects.get(pk=user.pk)


def leave_system_admins(user):
    """Remove the user from the system administrators' group; see
    join_system_admins."""
    User.groups.through.objects.filter(
        user=user, group__name=SYSTEM_ADMIN_GROUP
    ).delete()
    return User.objects.get(pk=user.pk)
