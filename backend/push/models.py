from django.contrib.auth.models import User
from django.db import models
from django.utils.translation import gettext_lazy as _


class PushSubscription(models.Model):
    """
    A browser or installed app a user turned push notifications on for: the
    address its push service accepts messages at (endpoint) and the keys
    the messages are encrypted with. A device belongs to the user who turned
    them on there last, and logging out turns them off again. Subscriptions
    the push service no longer knows are deleted when a message to them
    bounces (see push.tasks).
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="push_subscriptions",
        verbose_name=_("User"),
    )
    endpoint = models.URLField(max_length=1000, unique=True, verbose_name=_("Endpoint"))
    p256dh = models.CharField(max_length=200, verbose_name=_("Public key"))
    auth = models.CharField(max_length=100, verbose_name=_("Authentication secret"))
    user_agent = models.CharField(max_length=300, blank=True, verbose_name=_("Browser"))
    created = models.DateTimeField(auto_now_add=True, verbose_name=_("Created"))

    class Meta:
        verbose_name = _("Push subscription")
        verbose_name_plural = _("Push subscriptions")

    def __str__(self) -> str:
        """Describe the subscription by user and device."""
        return f"{self.user} ({self.user_agent or self.endpoint[:50]})"

    @property
    def info(self) -> dict:
        """The subscription as the browser gave it, for pywebpush."""
        return {
            "endpoint": self.endpoint,
            "keys": {"p256dh": self.p256dh, "auth": self.auth},
        }


class Notification(models.Model):
    """
    A kind of notification users may choose to get on a channel, by push or
    by e-mail, e.g. about invitations. The code that sends one finds it by
    its key (see push.notify); a kind offered on both channels has a row for
    each. The table is filled with the kinds the code knows by the
    migrations. A user who chooses one becomes one of its subscribers, so
    nobody gets a kind until they choose it. Kinds with a permission are
    only offered to, and sent to, the users who have it.
    """

    class Channel(models.TextChoices):
        PUSH = "push", _("Push notification")
        EMAIL = "email", _("E-mail")

    key = models.SlugField(max_length=50, verbose_name=_("Key"))
    channel = models.CharField(
        max_length=10,
        choices=Channel,
        default=Channel.PUSH,
        verbose_name=_("Channel"),
    )
    name = models.CharField(max_length=200, verbose_name=_("Name"))
    description = models.TextField(blank=True, verbose_name=_("Description"))
    permission = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Permission"),
        help_text=_("Only users with this permission (app_label.codename) may get it."),
    )
    subscribers = models.ManyToManyField(
        User,
        blank=True,
        related_name="notifications",
        verbose_name=_("Subscribers"),
    )

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["key", "channel"], name="unique_notification_per_channel"
            )
        ]
        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")

    def __str__(self) -> str:
        """Describe the notification by name and channel."""
        return f"{self.name} ({self.get_channel_display()})"

    def allowed(self, user: User) -> bool:
        """May the user get it?"""
        return not self.permission or user.has_perm(self.permission)

    @classmethod
    def offered_to(cls, user: User, channel: str) -> list["Notification"]:
        """The kinds the user may choose on the channel, in their order."""
        return [
            kind for kind in cls.objects.filter(channel=channel) if kind.allowed(user)
        ]
