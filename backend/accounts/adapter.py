"""How django-allauth fits the accounts of this project."""

import base64
import hashlib
from typing import Any
from urllib.parse import quote

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core import context
from allauth.mfa.adapter import DefaultMFAAdapter
from cryptography.fernet import Fernet
from cryptography.fernet import MultiFernet
from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.http import HttpRequest
from django.utils import translation
from django.utils.html import strip_tags
from django.utils.translation import get_language

from accounts.models import user_language


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        """Tell whether allauth's own signup is open. It is not.

        New users register through accounts.views.RegisterView, which holds
        the account for approval, so allauth's own signup stays closed.

        Args:
            request: The current request.

        Returns:
            Always False.
        """
        return False

    def send_mail(
        self, template_prefix: str, email: str, context: dict[str, Any]
    ) -> None:
        """Send one of allauth's e-mails, such as a password reset.

        The e-mail is written in the user's language, or else in the language of
        the request. Where an HTML template exists, allauth adds it as an
        alternative; it needs frontend_url for the logo header
        (helper/templates/email/base.html).

        Args:
            template_prefix: Prefix of the allauth templates to render.
            email: The recipient's address.
            context: The context to render the templates with.
        """
        context = {**context, "frontend_url": settings.FRONTEND_URL}
        with translation.override(user_language(context.get("user"), get_language())):
            super().send_mail(template_prefix, email, context)

    def render_mail(
        self,
        template_prefix: str,
        email: str,
        context: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> EmailMessage:
        """Render an e-mail now and queue it for sending.

        The e-mail is rendered during the request, in the language chosen
        above, but sent by Celery once the request's transaction commits: a
        slow mail server neither holds up the request nor shows, by the time
        it takes, whether an address has an account.

        Args:
            template_prefix: Prefix of the allauth templates to render.
            email: The recipient's address.
            context: The context to render the templates with.
            headers: Extra headers of the e-mail.

        Returns:
            The rendered message.
        """
        message = super().render_mail(template_prefix, email, context, headers)
        message.send = lambda fail_silently=False: queue_mail(message)
        return message

    def get_reset_password_from_key_url(self, key: str) -> str:
        """The link of a password reset opens the frontend's reset page."""
        return f"{settings.FRONTEND_URL}/reset-password?key={quote(key)}"


def queue_mail(message: EmailMessage) -> int:
    """Queue a rendered e-mail to be sent in the background.

    Queues the plain text, and the HTML version if there is one, with
    accounts.tasks.send_plain_mail.

    Args:
        message: The rendered e-mail.

    Returns:
        The number of recipients, as EmailMessage.send returns the number of
        messages sent.
    """
    from accounts.tasks import send_plain_mail

    if message.content_subtype == "html":
        html = message.body
        body = strip_tags(html)
    else:
        body = message.body
        html = next(
            (
                content
                for content, mimetype in getattr(message, "alternatives", [])
                if mimetype == "text/html"
            ),
            "",
        )
    subject, to = message.subject, list(message.to)
    transaction.on_commit(lambda: send_plain_mail.delay(subject, body, to, html=html))
    return len(to)


def fallback_key() -> str:
    """A Fernet key derived from SECRET_KEY, for development and tests."""
    digest = hashlib.sha256(f"mfa-secrets:{settings.SECRET_KEY}".encode()).digest()
    return base64.urlsafe_b64encode(digest).decode()


def mfa_fernet() -> MultiFernet:
    """Build the cipher for the second factors' secrets.

    Encrypts with the first key of MFA_ENCRYPTION_KEYS and decrypts with any
    of them, so a new key can be put first while the old ones still work.

    Returns:
        The cipher over all configured keys.
    """
    keys = settings.MFA_ENCRYPTION_KEYS or [fallback_key()]
    return MultiFernet([Fernet(key) for key in keys])


class MFAAdapter(DefaultMFAAdapter):
    def encrypt(self, text: str) -> str:
        """TOTP secrets and recovery code seeds are stored encrypted."""
        return mfa_fernet().encrypt(text.encode()).decode()

    def decrypt(self, encrypted_text: str) -> str:
        """Decrypt a stored secret.

        Args:
            encrypted_text: The encrypted text.

        Returns:
            The plain text.
        """
        return mfa_fernet().decrypt(encrypted_text.encode()).decode()

    def get_public_key_credential_rp_entity(self) -> dict[str, str]:
        """Give the relying party of passkeys.

        It is a fixed domain where one is set (production), rather than whatever
        Host header a request carries. Passkeys only work for this domain and its
        subdomains.

        Returns:
            The id and name of the relying party.
        """
        rp_id = (
            settings.MFA_WEBAUTHN_RP_ID or context.request.get_host().partition(":")[0]
        )
        return {"id": rp_id, "name": settings.MFA_TOTP_ISSUER}
