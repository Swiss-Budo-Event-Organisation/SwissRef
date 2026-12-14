import secrets

from django.contrib.auth.models import User
from django.db import models
from django.utils.translation import gettext_lazy as _


def new_token() -> str:
    """A random token for the URL of a feed, hard to guess."""
    return secrets.token_urlsafe(32)


class CalendarFeed(models.Model):
    """
    A user's calendar feed: the events they applied to as an .ics file that
    calendar apps subscribe to by its URL, which carries the token. The feed
    is off until the user turns it on; meanwhile its URL returns an error. A
    new token replaces the URL, e.g. when it got into the wrong hands.

    The file is built ahead (content, built) and served as it is. It is
    rebuilt nightly when something in it changed, and after an invitation
    is sent (see calendars.feed). `rebuild_due` is set while such a rebuild
    is waiting, so that further invitations don't add another.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="calendar_feed",
        verbose_name=_("User"),
    )
    token = models.CharField(
        max_length=64, unique=True, default=new_token, verbose_name=_("Token")
    )
    enabled = models.BooleanField(default=False, verbose_name=_("Enabled"))
    content = models.TextField(blank=True, editable=False)
    built = models.DateTimeField(
        null=True, blank=True, editable=False, verbose_name=_("Built")
    )
    rebuild_due = models.DateTimeField(
        null=True, blank=True, editable=False, verbose_name=_("Rebuild due")
    )

    class Meta:
        verbose_name = _("Calendar feed")
        verbose_name_plural = _("Calendar feeds")

    def __str__(self) -> str:
        """Return the user the feed belongs to."""
        return str(self.user)
