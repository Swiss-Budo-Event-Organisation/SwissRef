from typing import Any

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from rest_framework import generics
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.permissions import BasePermission
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from accounts import email_change
from accounts import emails
from accounts import guard
from accounts.guard import FormProblem
from accounts.guard import Purpose
from accounts.models import Account
from accounts.models import pending_users
from accounts.permissions import RESET_SECURITY
from accounts.permissions import can_add_users
from accounts.permissions import can_approve
from accounts.permissions import can_list_groups
from accounts.permissions import can_reset_security
from accounts.permissions import can_view_pending
from accounts.security import remove_second_factors
from accounts.serializers import ApprovalSerializer
from accounts.serializers import CreateUserSerializer
from accounts.serializers import GroupSerializer
from accounts.serializers import PendingAccountSerializer
from accounts.serializers import RegistrationSerializer
from accounts.serializers import SetPasswordSerializer
from accounts.serializers import TokenSerializer
from accounts.tasks import send_pending_digest
from accounts.tokens import check_email_change_token
from accounts.tokens import check_registration_token
from accounts.tokens import check_token
from push.tasks import notify_accounts_pending
from referee.models import RefereeLicense
from referee.permissions import examinable_licenses


class MayViewPendingAccounts(BasePermission):
    message = _("You may not see the accounts awaiting approval.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may see the registrations awaiting approval."""
        return can_view_pending(request.user)


class MayApproveAccounts(BasePermission):
    message = _("You may not approve accounts.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may approve registrations."""
        return can_approve(request.user)


class MayAddUsers(BasePermission):
    message = _("You may not create users.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may create users."""
        return can_add_users(request.user)


class RegistrationThrottle(AnonRateThrottle):
    def get_rate(self) -> str:
        """Give the throttle rate from REGISTRATION_THROTTLE_RATE."""
        return settings.REGISTRATION_THROTTLE_RATE


class FormGuardThrottle(AnonRateThrottle):
    scope = "form_guard"

    def get_rate(self) -> str:
        """Give the throttle rate from FORM_GUARD_THROTTLE_RATE."""
        return settings.FORM_GUARD_THROTTLE_RATE


class FormGuardView(APIView):
    """
    What a public form needs when it opens (see accounts.guard): a form
    token, and for the registration also a challenge to solve.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [FormGuardThrottle]

    def get(self, request: Request) -> Response:
        """Issue a form token for a form.

        Args:
            request: The current request, with the `purpose` of the form.

        Returns:
            The token, or 400 for an unknown form.
        """
        try:
            purpose = Purpose(request.query_params.get("purpose", ""))
        except ValueError:
            return Response(
                {"detail": _("Unknown form.")}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response({"token": guard.make_form_token(purpose)})


class ChallengeView(APIView):
    """A new ALTCHA challenge, fetched by the widget."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [FormGuardThrottle]

    def get(self, request: Request) -> Response:
        """Issue a challenge for the widget.

        Args:
            request: The current request.

        Returns:
            The signed challenge.
        """
        return Response(guard.new_challenge())


# The same answer whether or not the address already has an account.
REGISTERED = _("Your registration has been received. Please check your e-mail.")

# The code tells the form what to do (fetch a new form token or a new
# challenge) without reading the message, which is translated.
FORM_EXPIRED = _("This form has expired. Reload the page and try again.")
FORM_PROBLEMS = {
    FormProblem.MISSING: ("form_expired", FORM_EXPIRED),
    FormProblem.EXPIRED: ("form_expired", FORM_EXPIRED),
    FormProblem.TOO_FAST: (
        "form_too_fast",
        _("Please check your entries and submit again."),
    ),
}
CHALLENGE_UNSOLVED = _(
    "The automatic check did not finish. Wait a moment and submit again."
)


def guard_error(code: str, message: str) -> Response:
    """Build the response for a refused form.

    Args:
        code: The code the form reacts to.
        message: The message for the user.

    Returns:
        The response with status 400.
    """
    return Response(
        {"detail": message, "code": code}, status=status.HTTP_400_BAD_REQUEST
    )


class RegisterView(generics.CreateAPIView):
    """
    Register a new account. The user first gets an e-mail with a link to
    confirm their address; only then the registration waits for someone who
    may approve accounts, and subscribed approvers are told how many do.

    The form has to come with a form token, an empty honeypot and a solved
    challenge (see accounts.guard). A filled honeypot gets the usual answer,
    but nothing is registered.
    """

    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegistrationThrottle]

    @transaction.atomic
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Register a user.

        The form is checked first. A bot's form gets the same answer as a real
        one, without a registration. A confirmation link is sent to the address.

        Args:
            request: The current request.
            *args: Positional arguments of the view.
            **kwargs: Keyword arguments of the view.

        Returns:
            The response: 201 when registered, or when the address already has
            an account (which is told by e-mail), else 400.
        """
        problem = guard.check_form(request.data, Purpose.REGISTER)
        if problem == FormProblem.HONEYPOT:
            return Response({"detail": REGISTERED}, status=status.HTTP_201_CREATED)
        if problem is not None:
            return guard_error(*FORM_PROBLEMS[problem])
        solution = request.data.get("altcha")
        if not guard.verify_challenge(solution, consume=False):
            return guard_error("challenge_unsolved", CHALLENGE_UNSOLVED)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not guard.use_challenge(solution):
            return guard_error("challenge_unsolved", CHALLENGE_UNSOLVED)
        owner = (
            serializer.others()
            .filter(email__iexact=serializer.validated_data["email"])
            .first()
        )
        if owner is not None:
            emails.already_registered(owner)
            return Response({"detail": REGISTERED}, status=status.HTTP_201_CREATED)
        user = serializer.save()
        emails.confirm_registration(user)
        return Response({"detail": REGISTERED}, status=status.HTTP_201_CREATED)


class PendingAccountsView(generics.ListAPIView):
    """Registrations awaiting approval, for those who may see or approve them."""

    serializer_class = PendingAccountSerializer
    permission_classes = [MayViewPendingAccounts]

    def get_queryset(self) -> QuerySet[User]:
        """List the registrations awaiting approval, with their accounts."""
        return pending_users().select_related("account")


class PendingAccountDetailView(generics.DestroyAPIView):
    """Delete a registration awaiting approval."""

    permission_classes = [MayApproveAccounts]

    def get_queryset(self) -> QuerySet[User]:
        """Give the registrations awaiting approval."""
        return pending_users()


class ApproveAccountView(APIView):
    """
    Approve a registration: the account becomes active, gets the chosen
    groups and examinations, and its owner an e-mail with a link to confirm
    their address and complete their profile.
    """

    permission_classes = [MayApproveAccounts]

    @transaction.atomic
    def post(self, request: Request, pk: int) -> Response:
        """Approve a registration and tell the user.

        Args:
            request: The current request, with the groups and examinations.
            pk: The id of the registration.

        Returns:
            The confirmation.
        """
        user = get_object_or_404(pending_users(), pk=pk)
        serializer = ApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.approve(user, request.user)
        emails.account_approved(user)
        return Response({"detail": _("The account has been approved.")})


class MayListGroups(BasePermission):
    message = _("You may not assign groups.")

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may see the groups."""
        return can_list_groups(request.user)


class GroupListView(generics.ListAPIView):
    """The groups that may be assigned on approval or from the user list."""

    queryset = Group.objects.order_by("name")
    serializer_class = GroupSerializer
    permission_classes = [MayListGroups]


class ConfirmEmailView(APIView):
    """
    Confirm an e-mail address with the token from a link: of an active
    user, the new address an active user changes to, or of a new
    registration, which then waits for approval.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request: Request) -> Response:
        """Confirm an address with the token of a link.

        The token confirms a new address, a registration or the current address.

        Args:
            request: The current request, with the token.

        Returns:
            The confirmation, or 400 for an address in use or a bad token.
        """
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        changing = check_email_change_token(token)
        if changing is not None:
            if not email_change.confirm_change(changing):
                return Response(
                    {"detail": _("This e-mail address is already in use.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(
                {
                    "detail": _(
                        "Your new e-mail address is confirmed and replaces the old one."
                    )
                }
            )
        user = check_token(token)
        registration = user is None
        if registration:
            user = check_registration_token(token)
        if user is None:
            return Response(
                {"detail": _("This link is invalid or has expired.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        account = user.account
        newly_confirmed = not account.email_confirmed
        account.confirmed_email = user.email
        account.save(update_fields=["confirmed_email"])
        if not registration:
            return Response({"detail": _("Your e-mail address is confirmed.")})
        if newly_confirmed:
            transaction.on_commit(
                lambda: send_pending_digest.delay(Account.Notifications.IMMEDIATE)
            )
            transaction.on_commit(notify_accounts_pending.delay)
        return Response(
            {
                "detail": _(
                    "Your e-mail address is confirmed. A member of the commission "
                    "will now review your registration; we will send you an "
                    "e-mail once it is approved."
                ),
                "registration": True,
            }
        )


class SendConfirmationView(APIView):
    """Send the logged-in user a link to confirm their e-mail address."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        """Send the user a link to confirm their address.

        Args:
            request: The current request.

        Returns:
            The confirmation, or 400 if the user has no address.
        """
        user = request.user
        if not user.email:
            return Response(
                {"detail": _("Enter an e-mail address first.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.account.email_confirmed:
            return Response({"detail": _("Your e-mail address is already confirmed.")})
        emails.confirm_email(user)
        return Response({"detail": _("We sent you a link to confirm your address.")})


class CreateUserView(generics.CreateAPIView):
    """
    Create a user from the name and e-mail address (see
    CreateUserSerializer). The user is approved at once and gets an e-mail
    with a link to set their password.

    GET tells the form what it may offer: the licenses the requester may
    record examinations for with the new user.
    """

    serializer_class = CreateUserSerializer
    permission_classes = [MayAddUsers]

    def get(self, request: Request) -> Response:
        """List the licenses the user may record examinations for.

        Args:
            request: The current request.

        Returns:
            The ids of the licenses.
        """
        user = request.user
        licenses = (
            RefereeLicense.objects.all()
            if can_approve(user)
            else examinable_licenses(user)
        )
        return Response(
            {"examinable_licenses": sorted(licenses.values_list("pk", flat=True))}
        )

    @transaction.atomic
    def perform_create(self, serializer: BaseSerializer) -> None:
        """Create the user and invite them to set a password.

        Args:
            serializer: The validated serializer of the user.
        """
        user = serializer.save()
        emails.invitation(user, self.request.user)


class SetPasswordView(APIView):
    """
    A user sets a password with the token from an invitation or from a
    link a staff member sent, then logs in with it. Onboarded tells the
    frontend whether the profile still needs completing.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegistrationThrottle]

    def post(self, request: Request) -> Response:
        """Set the password with the token of a link.

        Args:
            request: The current request, with the token and the password.

        Returns:
            The confirmation with the username and whether they are onboarded.
        """
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {
                "detail": _("Your password is set."),
                "username": user.username,
                "onboarded": user.account.onboarded,
            }
        )


class MayResetSecurity(BasePermission):
    message = _(
        "Only members of the commission may reset the login security of other users."
    )

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Allow those who may reset the security of users."""
        return bool(request.user and request.user.has_perm(RESET_SECURITY))

    def has_object_permission(self, request: Request, view: APIView, obj: User) -> bool:
        """Allow those who may reset the user's security.

        Args:
            request: The current request.
            view: The view.
            obj: The user whose security is reset.

        Returns:
            True if the request is allowed.
        """
        if obj.pk == request.user.pk:
            self.message = _("Change your own login security in your account settings.")
        return can_reset_security(request.user, obj)


class SecurityView(generics.GenericAPIView):
    queryset = User.objects.filter(is_active=True).select_related("account")
    permission_classes = [IsAuthenticated, MayResetSecurity]


class RemoveSecondFactorsView(SecurityView):
    """
    Remove another user's authenticator app, recovery codes and passkeys,
    for example when they lost their phone. They then log in with the
    password alone and may set up a second factor again.
    """

    def post(self, request: Request, pk: int) -> Response:
        """Remove the user's second factors.

        Args:
            request: The current request.
            pk: The id of the user.

        Returns:
            How many second factors were removed.
        """
        user = self.get_object()
        removed = remove_second_factors(user)
        if not removed:
            return Response(
                {"detail": _("The user had no second factor."), "removed": 0}
            )
        return Response(
            {
                "detail": _(
                    "The second factors were removed. "
                    "The user now logs in with the password alone."
                ),
                "removed": removed,
            }
        )


class SendPasswordLinkView(SecurityView):
    """
    Send another user an e-mail with a link to set a new password. Links
    sent before stop working; the current password keeps working until the
    new one is set.
    """

    @transaction.atomic
    def post(self, request: Request, pk: int) -> Response:
        """Send the user a link to set a new password.

        Args:
            request: The current request.
            pk: The id of the user.

        Returns:
            The confirmation, or 400 if the user has no address.
        """
        user = self.get_object()
        if not user.email:
            return Response(
                {"detail": _("The user has no e-mail address to send the link to.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        emails.password_link(user, request.user)
        return Response(
            {
                "detail": _("A link to set a new password was sent to %(email)s.")
                % {"email": user.email}
            }
        )
