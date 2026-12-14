"""Forms of allauth's server-rendered pages, which only the admin uses."""

from typing import Any

from allauth.account.forms import LoginForm
from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from accounts import guard
from accounts.guard import HONEYPOT_FIELD
from accounts.guard import Purpose
from accounts.login_guard import check_attempt
from accounts.login_guard import record_result

# The admin's login page has no ALTCHA widget, so after too many failures it
# can only ask to wait until they expire (guard.FAILURE_SECONDS).
ADMIN_CHALLENGE_REQUIRED = _("Too many failed attempts. Try again in 15 minutes.")


class AdminLoginForm(LoginForm):
    """
    allauth's login form, with the same protection against bots as the app's
    login (accounts.login_guard): a form token and a honeypot, counted
    failures, and after too many of them a solved challenge.

    allauth then checks the password with its rate limits and continues
    with the second factor, if the user has one.
    """

    form_token = forms.CharField(required=False, widget=forms.HiddenInput)
    website = forms.CharField(
        required=False,
        label=_("Leave this field empty"),
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Set up the form with a fresh form token.

        Args:
            *args: Positional arguments of the form.
            **kwargs: Keyword arguments of the form.
        """
        super().__init__(*args, **kwargs)
        assert HONEYPOT_FIELD == "website"  # nosec
        self.sent = {}
        if self.is_bound:
            self.sent = {
                "form_token": self.data.get("form_token"),
                HONEYPOT_FIELD: self.data.get(HONEYPOT_FIELD),
                "altcha": self.data.get("altcha"),
            }
            # A form shown again after an error gets a new token, so an
            # expired one does not stick.
            self.data = self.data.copy()
            self.data["form_token"] = guard.make_form_token(Purpose.LOGIN)
        else:
            self.initial["form_token"] = guard.make_form_token(Purpose.LOGIN)

    def clean(self) -> dict[str, Any]:
        """Check the guard before allauth checks the password.

        Failures are counted and a refused attempt is reported as a form error.

        Returns:
            The cleaned data.

        Raises:
            ValidationError: If the guard refuses the attempt or the login fails.
        """
        username = str(self.data.get("login") or "").strip()
        refusal = check_attempt(self.request, self.sent, username)
        if refusal is not None:
            message = (
                ADMIN_CHALLENGE_REQUIRED
                if refusal.code == "challenge_required"
                else refusal.message
            )
            raise ValidationError(message, code=refusal.code)
        try:
            cleaned_data = super().clean()
        except ValidationError:
            record_result(self.request, username, password_correct=False)
            raise
        if self.user is not None:
            record_result(self.request, username, password_correct=True)
        return cleaned_data
