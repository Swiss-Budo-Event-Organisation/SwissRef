"""
Helpers for the tests of the public forms. The factories of users, events
and competitions are in ref_sys.tests.factories.
"""

import time

import altcha

from accounts import guard


def solved_challenge() -> str:
    """An ALTCHA payload as the widget sends it, for a fresh challenge."""
    challenge = altcha.Challenge.from_dict(guard.new_challenge())
    solution = altcha.solve_challenge(challenge)
    return altcha.Payload(challenge, solution).to_base64()


def guard_fields(purpose, challenge=None):
    """Build what a public form sends besides its fields (see accounts.guard).

    That is a form token issued a minute ago, the empty honeypot, and for the
    registration a solved challenge.

    Args:
        purpose: What the form is for (a guard.Purpose), which the form token is
            made for.
        challenge: Whether to add a solved challenge. Defaults to True for the
            registration only.

    Returns:
        The extra fields of the form.
    """
    fields = {
        "form_token": guard.make_form_token(purpose, issued=time.time() - 60),
        "website": "",
    }
    if challenge is None:
        challenge = purpose == guard.Purpose.REGISTER
    if challenge:
        fields["altcha"] = solved_challenge()
    return fields


def login_data(username="john", password="s3cret-Pa55word", **extra):
    return {
        "username": username,
        "password": password,
        **guard_fields(guard.Purpose.LOGIN),
        **extra,
    }


def admin_login_data(username="john", password="s3cret-Pa55word", **extra):
    """What the admin's login page (allauth's login form) sends."""
    return {
        "login": username,
        "password": password,
        **guard_fields(guard.Purpose.LOGIN),
        **extra,
    }
