from datetime import datetime
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.db.models import F
from django.db.models import QuerySet
from django.utils import translation
from django.utils.translation import gettext_lazy as _

# Registrations not approved within this time are deleted.
PENDING_DAYS = 30
# Registrations whose address is not confirmed within this time are deleted.
UNCONFIRMED_HOURS = 1
# Deleted accounts are anonymised this long after they were deleted.
ANONYMISE_AFTER_DAYS = 365


class Account(models.Model):
    """
    The state of a user's account.

    Users who register are inactive until a staff member approves them;
    approved is then set. They wait for approval only once they confirmed
    their address with the link sent on registration. On their first login
    they complete their profile (onboarded). Their e-mail address counts as
    confirmed while it is the one they confirmed with a link
    (confirmed_email), so a changed address starts unconfirmed. Users who
    replace their confirmed address keep it until they confirm the new one
    (pending_email) with the link sent to it (see accounts.email_change).

    A link to set a password (an invitation, or one a staff member sends)
    works only while it is the last one sent (password_link_sent).

    Staff members may subscribe to an e-mail when accounts await approval.

    Hidden accounts, such as system accounts, are left out of the lists of
    users and referees in the app; they are managed in the admin.

    Approved users who are inactive (User.is_active) are deactivated: they
    cannot log in, and staff members may reactivate them. Deleted accounts
    (deleted) are deactivated too, and left out of the user list and of new
    invitations, but stay in earlier ones. ANONYMISE_AFTER_DAYS after they
    were deleted, their personal details are removed (anonymised, see
    accounts.deletion); they are then shown as "Deleted user".

    E-mails to the user are written in their language, which the frontend
    keeps in step with the language it shows them. The frontend does the same
    with the theme.
    """

    class Language(models.TextChoices):
        # The codes of the frontend; locale_of gives Django's.
        ENGLISH = "en", "English"
        GERMAN = "de", "Deutsch"
        FRENCH = "fr", "Français"

    class Theme(models.TextChoices):
        LIGHT = "light", _("Light")
        DARK = "dark", _("Dark")

    class Notifications(models.TextChoices):
        NEVER = "never", _("Never")
        IMMEDIATE = "immediate", _("Immediately")
        DAILY = "daily", _("Daily digest")
        WEEKLY = "weekly", _("Weekly digest")

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="account", verbose_name=_("User")
    )
    approved = models.DateTimeField(null=True, blank=True, verbose_name=_("Approved"))
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Approved by"),
    )
    onboarded = models.BooleanField(
        default=False,
        verbose_name=_("Profile completed"),
        help_text=_("Whether the user went through the onboarding."),
    )
    confirmed_email = models.EmailField(
        blank=True, verbose_name=_("Confirmed e-mail address")
    )
    pending_email = models.EmailField(
        blank=True,
        verbose_name=_("New e-mail address"),
        help_text=_("Replaces the confirmed address once it is confirmed."),
    )
    pending_email_sent = models.DateTimeField(
        null=True, blank=True, verbose_name=_("Link to the new address sent")
    )
    password_link_sent = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Password link sent"),
        help_text=_(
            "When the last link to set a password was sent. Older links no longer work."
        ),
    )
    approval_notifications = models.CharField(
        max_length=10,
        choices=Notifications,
        default=Notifications.NEVER,
        verbose_name=_("E-mail about accounts awaiting approval"),
        help_text=_("Only sent to members of the commission."),
    )
    language = models.CharField(
        max_length=2,
        choices=Language,
        blank=True,
        verbose_name=_("Language"),
        help_text=_("Of the interface and the e-mails. E-mails are English if unset."),
    )
    # The user's contact in Cycle Invoice, once the shop invoiced them.
    cycle_contact_id = models.UUIDField(null=True, blank=True, editable=False)
    hidden = models.BooleanField(
        default=False,
        verbose_name=_("Hidden"),
        help_text=_(
            "Leaves the account out of the lists of users and referees in the "
            "app, e.g. a system account."
        ),
    )
    deleted = models.BooleanField(
        default=False,
        verbose_name=_("Deleted"),
        help_text=_(
            "Deleted accounts cannot log in and are left out of the user list "
            "and of new invitations. They are anonymised a year later."
        ),
    )
    deleted_at = models.DateTimeField(
        null=True, blank=True, verbose_name=_("Deleted on")
    )
    anonymised = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Anonymised"),
        help_text=_("When the personal details of the deleted account were removed."),
    )
    theme = models.CharField(
        max_length=5,
        choices=Theme,
        blank=True,
        verbose_name=_("Theme"),
        help_text=_("Of the interface. Unset, it follows the browser's setting."),
    )

    class Meta:
        verbose_name = _("Account")
        verbose_name_plural = _("Accounts")
        permissions = [
            ("approve_account", _("Can approve accounts")),
            ("send_email", _("Can send e-mails to users")),
            ("deactivate_user", _("Can deactivate and reactivate users")),
            ("reset_security", _("Can reset the login security of users")),
            ("assign_groups", _("Can assign users to groups")),
            ("view_full_profiles", _("Can see and change the full profiles of users")),
        ]

    def __str__(self) -> str:
        """Return the name of the account's user."""
        return str(self.user)

    @property
    def email_confirmed(self) -> bool:
        """Tell whether the user's address is the confirmed one."""
        email = self.user.email.strip().lower()
        return bool(email) and email == self.confirmed_email.strip().lower()

    @property
    def is_pending(self) -> bool:
        """Tell whether the registration still awaits approval."""
        return not self.user.is_active and self.approved is None

    @property
    def is_deactivated(self) -> bool:
        """Approved, but inactive and not deleted."""
        return (
            not self.user.is_active and self.approved is not None and not self.deleted
        )

    @property
    def expires(self) -> datetime:
        """When a pending registration is deleted."""
        return self.user.date_joined + timedelta(days=PENDING_DAYS)


def locale_of(language: str) -> str:
    """Translate one of Account.Language to Django's language code.

    Args:
        language: The account's language, possibly empty.

    Returns:
        Django's language, e.g. "de-ch", and the default language for an empty
        one.
    """
    for code, _name in settings.LANGUAGES:
        if language and code.split("-")[0] == language:
            return code
    return settings.LANGUAGE_CODE


def request_language() -> str:
    """The Account.Language of the active language, e.g. a request's."""
    language = (translation.get_language() or "").split("-")[0]
    return language if language in Account.Language.values else ""


def user_language(user: User | None, default: str | None = None) -> str:
    """Give the language for e-mails to the user (see locale_of).

    Args:
        user: The recipient.
        default: The language to use if the user has none. Defaults to
            LANGUAGE_CODE.

    Returns:
        The user's own language, or else the default.
    """
    account = getattr(user, "account", None) if user is not None else None
    if account is not None and account.language:
        return locale_of(account.language)
    return default or settings.LANGUAGE_CODE


def registrations() -> QuerySet[User]:
    """Users who registered and are not approved yet, confirmed or not."""
    return User.objects.filter(
        is_active=False, account__approved=None, account__deleted=False
    )


def pending_users() -> QuerySet[User]:
    """List the users waiting for approval.

    These registered and confirmed their address.

    Returns:
        The users, oldest first.
    """
    return (
        registrations()
        .exclude(email="")
        .filter(account__confirmed_email__iexact=F("email"))
        .order_by("date_joined")
    )


def unconfirmed_registrations() -> QuerySet[User]:
    """Registrations whose address is not confirmed yet."""
    return registrations().exclude(pk__in=pending_users().values("pk"))


def notified_approvers(frequency: str) -> QuerySet[User]:
    """List the users to tell about accounts awaiting approval.

    Args:
        frequency: The notification frequency.

    Returns:
        The users who may approve accounts (see accounts.permissions) and
        subscribed to the given frequency.
    """
    from accounts.permissions import approvers

    return (
        approvers().filter(account__approval_notifications=frequency).exclude(email="")
    )
