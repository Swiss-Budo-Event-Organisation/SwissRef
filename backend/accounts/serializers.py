from collections.abc import Iterable
from typing import Any

from django.contrib.auth import password_validation
from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from accounts import deletion
from accounts import email_change
from accounts.models import Account
from accounts.models import request_language
from accounts.models import unconfirmed_registrations
from accounts.permissions import can_approve
from accounts.permissions import can_assign_groups
from accounts.permissions import can_change_user
from accounts.permissions import can_delete_user
from accounts.permissions import can_reset_security
from accounts.permissions import can_set_active
from accounts.security import second_factors
from accounts.tokens import check_password_token
from accounts.users import display_name
from accounts.users import email_taken
from accounts.users import free_username
from helper.serializers import AddressSerializer
from referee.models import Examination
from referee.models import Referee
from referee.models import highest_license
from referee.models import linked_licenses
from referee.permissions import can_examine
from referee.serializers import RefereeSerializer


class AccountSerializer(serializers.ModelSerializer):
    """
    The account state in the user's full profile: whether the e-mail address
    is confirmed (a changed address starts unconfirmed), whether the user
    completed the onboarding, for staff members how they want to hear about
    accounts awaiting approval, the language of the interface and the
    e-mails, and the theme of the interface. A new address the user changes
    to waits for confirmation (pending_email).
    """

    email_confirmed = serializers.BooleanField(read_only=True)

    class Meta:
        model = Account
        fields = [
            "onboarded",
            "email_confirmed",
            "pending_email",
            "approval_notifications",
            "language",
            "theme",
        ]
        extra_kwargs = {
            "onboarded": {"required": False},
            "approval_notifications": {"required": False},
            "language": {"required": False},
            "theme": {"required": False},
            "pending_email": {"read_only": True},
        }


class RegistrationSerializer(serializers.ModelSerializer):
    """
    A new user: inactive until a staff member approves them. The password is
    entered twice.

    Registrations whose address is not confirmed do not hold on to their
    username or address: registering again replaces them. So someone who
    lost the link, or whose address a bot registered, can register at once.
    """

    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    password_repeat = serializers.CharField(
        write_only=True, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "password",
            "password_repeat",
        ]
        # Checked below, leaving out unconfirmed registrations.
        extra_kwargs = {"username": {"validators": []}}

    @staticmethod
    def others() -> QuerySet[User]:
        """Give the users that do not block a new registration."""
        return User.objects.exclude(pk__in=unconfirmed_registrations().values("pk"))

    def validate_username(self, username: str) -> str:
        """Check that the username is valid and not in use.

        Args:
            username: The username.

        Returns:
            The username.

        Raises:
            ValidationError: If it is invalid or in use.
        """
        for validator in User._meta.get_field("username").validators:
            try:
                validator(username)
            except DjangoValidationError as error:
                raise serializers.ValidationError(list(error.messages)) from error
        if self.others().filter(username__iexact=username).exists():
            raise serializers.ValidationError(_("This username is already in use."))
        return username

    def validate_email(self, email: str) -> str:
        """Check that the address is not in use.

        Args:
            email: The address.

        Returns:
            The address.

        Raises:
            ValidationError: If it is in use.
        """
        if self.others().filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                _("This e-mail address is already in use.")
            )
        return email

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the passwords of the registration.

        Args:
            attrs: The validated fields.

        Returns:
            The fields without the repeated password.

        Raises:
            ValidationError: If the passwords differ or the password is too weak.
        """
        if attrs["password"] != attrs.pop("password_repeat"):
            raise serializers.ValidationError(
                {"password_repeat": [_("The passwords do not match.")]}
            )
        candidate = User(
            username=attrs["username"],
            email=attrs["email"],
            first_name=attrs["first_name"],
            last_name=attrs["last_name"],
        )
        try:
            password_validation.validate_password(attrs["password"], candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"password": list(error.messages)}
            ) from error
        return attrs

    def create(self, validated_data: dict[str, Any]) -> User:
        """Create the inactive user of a registration.

        An earlier registration with the same username or address that was never
        confirmed is deleted first.

        Args:
            validated_data: The validated fields.

        Returns:
            The new user.
        """
        deletion.delete_registrations(
            unconfirmed_registrations().filter(
                Q(username__iexact=validated_data["username"])
                | Q(email__iexact=validated_data["email"])
            )
        )
        user = User.objects.create_user(is_active=False, **validated_data)
        # E-mails follow the language the person registered in.
        user.account.language = request_language()
        user.account.save(update_fields=["language"])
        return user


class PendingAccountSerializer(serializers.ModelSerializer):
    """A registration as staff members see it in the approval list."""

    expires = serializers.DateTimeField(source="account.expires", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "date_joined",
            "expires",
        ]
        read_only_fields = fields


class HeldExaminationSerializer(serializers.ModelSerializer):
    """
    An examination the new user already passed, recorded on approval,
    without a grade.
    """

    class Meta:
        model = Examination
        fields = ["license", "date", "chief_examiner"]
        extra_kwargs = {
            "chief_examiner": {"required": False},
        }


class ApprovalSerializer(serializers.Serializer):
    """Approve a registration, with groups and examinations to record."""

    groups = serializers.PrimaryKeyRelatedField(
        queryset=Group.objects.all(), many=True, required=False
    )
    examinations = HeldExaminationSerializer(many=True, required=False)

    @transaction.atomic
    def approve(self, user: User, approver: User) -> User:
        """Approve a registration.

        The user becomes active, gets the groups and the examinations of the
        approval.

        Args:
            user: The registration to approve.
            approver: The user who approves it.

        Returns:
            The approved user.
        """
        user.is_active = True
        user.save(update_fields=["is_active"])
        account = user.account
        account.approved = timezone.now()
        account.approved_by = approver
        account.save(update_fields=["approved", "approved_by"])
        groups = self.validated_data.get("groups", [])
        if groups:
            user.groups.add(*groups)
        referee = Referee.objects.get(user=user)
        for exam in self.validated_data.get("examinations", []):
            Examination.objects.create(candidate=referee, passed=True, **exam)
        return user


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ["id", "name"]


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField()


class CreateUserSerializer(serializers.ModelSerializer):
    """
    A user created by someone who may add users: only the name and the
    e-mail address are needed. The username is taken from the address
    unless one is given. The user is approved at once, has no password
    until they set one with the link in the invitation, and completes their
    profile on the first login. The invitation is written in the language
    given, or else in the creator's.

    Examinations the user already passed may be recorded with them, as on
    approval, without a grade. The creator must be able to record each of
    them otherwise: as an examiner of its license or as someone who may
    approve accounts.
    """

    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    username = serializers.CharField(max_length=150, required=False, allow_blank=True)
    examinations = HeldExaminationSerializer(many=True, required=False, write_only=True)
    language = serializers.ChoiceField(
        Account.Language.choices, required=False, write_only=True
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "examinations",
            "language",
        ]
        read_only_fields = ["id"]
        # The username is checked below, so that it may be left empty.
        extra_kwargs = {"username": {"validators": []}}

    def validate_email(self, email: str) -> str:
        """Check that the address is not in use.

        Args:
            email: The address.

        Returns:
            The address.

        Raises:
            ValidationError: If it is in use.
        """
        if email_taken(email):
            raise serializers.ValidationError(
                _("This e-mail address is already in use.")
            )
        return email

    def validate_username(self, username: str) -> str:
        """Check that the username is valid and not in use.

        Args:
            username: The username. An empty one is replaced when creating.

        Returns:
            The username.

        Raises:
            ValidationError: If it is invalid or in use.
        """
        username = username.strip()
        if not username:
            return username
        for validator in User._meta.get_field("username").validators:
            try:
                validator(username)
            except DjangoValidationError as error:
                raise serializers.ValidationError(list(error.messages)) from error
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError(_("This username is already in use."))
        return username

    def validate_examinations(
        self, examinations: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Check that the creator may record the examinations.

        Args:
            examinations: The examinations to record for the new user.

        Returns:
            The examinations.

        Raises:
            ValidationError: If a license is not one the creator may examine.
        """
        creator = self.context["request"].user
        if can_approve(creator):
            return examinations
        refused = sorted(
            {
                exam["license"].name
                for exam in examinations
                if not can_examine(creator, exam["license"])
            }
        )
        if refused:
            raise serializers.ValidationError(
                _("You may not record examinations for %(licenses)s.")
                % {"licenses": ", ".join(refused)}
            )
        return examinations

    @transaction.atomic
    def create(self, validated_data: dict[str, Any]) -> User:
        """Create a user without a password, and record their examinations.

        The creator approves the user. A username is made from the address if
        none is given. The user still has to set a password and be onboarded.

        Args:
            validated_data: The validated fields.

        Returns:
            The new user.
        """
        creator = self.context["request"].user
        examinations = validated_data.pop("examinations", [])
        language = validated_data.pop("language", None) or request_language()
        if not validated_data.get("username"):
            validated_data["username"] = free_username(validated_data["email"])
        user = User.objects.create_user(password=None, **validated_data)
        account = user.account
        account.approved_by = creator
        # Created active, so the signal counted the user as onboarded.
        account.onboarded = False
        account.language = language
        account.save(update_fields=["approved_by", "onboarded", "language"])
        for exam in examinations:
            Examination.objects.create(candidate=user.referee, passed=True, **exam)
        return user


class SetPasswordSerializer(serializers.Serializer):
    """
    A password set with the token from an invitation or from a link a
    staff member sent. Setting it also confirms the e-mail address the link
    was sent to.
    """

    token = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    password_repeat = serializers.CharField(
        write_only=True, style={"input_type": "password"}
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Check the token and the new password.

        Args:
            attrs: The validated fields.

        Returns:
            The fields, with the user of the token.

        Raises:
            ValidationError: If the token is invalid, the passwords differ or the
                password is too weak.
        """
        user = check_password_token(attrs["token"])
        if user is None:
            raise serializers.ValidationError(
                {"token": [_("This link is invalid, has expired or was already used.")]}
            )
        if attrs["password"] != attrs["password_repeat"]:
            raise serializers.ValidationError(
                {"password_repeat": [_("The passwords do not match.")]}
            )
        try:
            password_validation.validate_password(attrs["password"], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"password": list(error.messages)}
            ) from error
        attrs["user"] = user
        return attrs

    @transaction.atomic
    def save(self, **kwargs: Any) -> User:
        """Set the password and count the address as confirmed.

        Args:
            **kwargs: Not used.

        Returns:
            The user.
        """
        user = self.validated_data["user"]
        user.set_password(self.validated_data["password"])
        user.save(update_fields=["password"])
        account = user.account
        account.confirmed_email = user.email
        account.save(update_fields=["confirmed_email"])
        return user


class UserSerializer(serializers.ModelSerializer):
    """
    The full profile: the user, their referee profile and their account
    state (see AccountSerializer).
    """

    referee = RefereeSerializer(many=False, read_only=False)
    account = AccountSerializer(required=False)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "username",
            "email",
            "password",
            "referee",
            "permissions",
            "is_staff",
            "account",
        ]
        extra_kwargs = {
            "password": {"write_only": True},
            "is_staff": {"read_only": True},
        }

    def _own_profile(self) -> bool:
        """Tell whether the requesting user is the one being edited."""
        request = self.context.get("request")
        return request is not None and request.user == self.instance

    def validate_email(self, email: str) -> str:
        """Check that the address is not in use and not removed.

        Args:
            email: The address.

        Returns:
            The address.

        Raises:
            ValidationError: If it is in use, or users remove their own.
        """
        if email and email_taken(email, exclude=self.instance):
            raise serializers.ValidationError(
                _("This e-mail address is already in use.")
            )
        if not email and self._own_profile() and self.instance.email:
            raise serializers.ValidationError(
                _("You cannot remove your e-mail address, only replace it.")
            )
        return email

    def _value(self, attrs: dict[str, Any], field: str) -> Any:
        """Read a field of the new data, else of the saved user.

        Args:
            attrs: The validated fields.
            field: The name of the field.

        Returns:
            The value, empty if there is none.
        """
        if field in attrs:
            return attrs[field]
        return getattr(self.instance, field, "")

    def _validate_account(self, attrs: dict[str, Any]) -> None:
        """Validate the account settings.

        Onboarding needs a first and last name, and only those who approve can
        choose to be notified of registrations.

        Args:
            attrs: The validated fields.

        Raises:
            ValidationError: If a rule is broken.
        """
        account = attrs.get("account", {})
        if account.get("onboarded"):
            missing = {
                field: [_("This field is required.")]
                for field in ("first_name", "last_name")
                if not str(self._value(attrs, field)).strip()
            }
            if missing:
                raise serializers.ValidationError(missing)
        notifications = account.get("approval_notifications")
        if notifications not in (
            None,
            Account.Notifications.NEVER,
        ) and not can_approve(self.instance):
            raise serializers.ValidationError(
                {
                    "account": {
                        "approval_notifications": [
                            _("Only those who may approve accounts get these e-mails.")
                        ]
                    }
                }
            )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validate the user as a whole.

        A referee's address is personal: nothing else may use it.

        Args:
            attrs: The validated fields.

        Returns:
            The fields.

        Raises:
            ValidationError: If the account settings or the address are invalid.
        """
        self._validate_account(attrs)
        # A referee's address is personal: nothing else may use it.
        address = attrs.get("referee", {}).get("address")
        referee = getattr(self.instance, "referee", None)
        if address is not None and address.is_used(except_referee=referee):
            raise serializers.ValidationError(
                {"referee": {"address": [_("This address is used elsewhere.")]}}
            )
        return attrs

    def get_permissions(self, user: User) -> list[str]:
        """Model permissions, e.g. "competition.add_event", for the frontend."""
        return sorted(user.get_all_permissions())

    @staticmethod
    def _update_referee(user: User, referee_data: dict[str, Any]) -> None:
        """Save the fields of the user's referee profile.

        Args:
            user: The user.
            referee_data: The fields to change.
        """
        # The referee profile is created with the user (referee.signals).
        referee = user.referee
        for field, value in referee_data.items():
            setattr(referee, field, value)
        referee.save()

    @transaction.atomic
    def create(self, validated_data: dict[str, Any]) -> User:
        """Create a user and set their referee profile.

        Args:
            validated_data: The validated fields.

        Returns:
            The new user.
        """
        validated_data.pop("account", None)
        referee_data = validated_data.pop("referee", None)
        user = User.objects.create_user(**validated_data)
        if referee_data:
            self._update_referee(user, referee_data)
        return user

    @transaction.atomic
    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        """Change the user, their referee profile and account.

        A new address of the user themselves has to be confirmed first (see
        accounts.email_change).

        Args:
            instance: The user.
            validated_data: The validated fields.

        Returns:
            The changed user.
        """
        referee_data = validated_data.pop("referee", None)
        account_data = validated_data.pop("account", None)
        password = validated_data.pop("password", None)
        if "email" in validated_data and self._own_profile():
            # A confirmed address stays until the new one is confirmed.
            if email_change.request_change(instance, validated_data["email"]):
                validated_data.pop("email")
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        if referee_data:
            self._update_referee(instance, referee_data)
        if account_data:
            account = instance.account
            for field, value in account_data.items():
                setattr(account, field, value)
            account.save()
        return instance


class ProfileSerializer(serializers.ModelSerializer):
    """
    A user as other users see them. Each piece of personal information (the
    e-mail address, phone number, mobile phone number, date of birth and
    personal address) is null unless the user shares it; the IBAN and
    permissions are never shown. The highest license the user passed an
    exam for is always shown, null without one. `can_change` and
    `can_delete` tell whether the requester may edit or delete the user
    (see ManagedUserSerializer), `can_set_active` whether they may
    deactivate or reactivate them; `is_active` is false for deactivated
    users, whom only staff members see.

    A list of profiles passes the licenses (see linked_licenses) in the
    context and prefetches the passed exams as `passed_exam_list`, so that
    each profile takes no further queries.
    """

    name = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()
    mobile = serializers.SerializerMethodField()
    dob = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    highest_license = serializers.SerializerMethodField()
    can_change = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    can_set_active = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "name",
            "is_active",
            "highest_license",
            "email",
            "phone",
            "mobile",
            "dob",
            "address",
            "can_change",
            "can_delete",
            "can_set_active",
        ]
        read_only_fields = fields

    def _requester(self) -> User | None:
        """Give the user who makes the request, None without a request."""
        request = self.context.get("request")
        return request.user if request is not None else None

    def get_can_change(self, user: User) -> bool:
        """Tell whether the requesting user may edit the user."""
        return can_change_user(self._requester(), user)

    def get_can_delete(self, user: User) -> bool:
        """Tell whether the requesting user may delete the user."""
        return can_delete_user(self._requester(), user)

    def get_can_set_active(self, user: User) -> bool:
        """Tell whether the requesting user may deactivate or reactivate the user."""
        return can_set_active(self._requester(), user)

    @staticmethod
    def _referee(user: User) -> Referee | None:
        """Give the user's referee profile, None if there is none."""
        return getattr(user, "referee", None)

    def _shared(self, user: User, flag: str) -> Referee | None:
        """The referee profile if it shares the given flag, else None."""
        referee = self._referee(user)
        if referee is not None and getattr(referee, flag):
            return referee
        return None

    def get_name(self, user: User) -> str:
        """Give the name to show for the user."""
        return display_name(user)

    def get_email(self, user: User) -> str | None:
        """Give the address if the user shares it, else None."""
        return user.email if self._shared(user, "share_email") else None

    def get_phone(self, user: User) -> str | None:
        """Give the phone number if the user shares it, else None."""
        referee = self._shared(user, "share_phone")
        return referee.phone if referee else None

    def get_mobile(self, user: User) -> str | None:
        """Give the mobile number if the user shares it, else None."""
        referee = self._shared(user, "share_mobile")
        return referee.mobile if referee else None

    def get_dob(self, user: User) -> str | None:
        """Give the date of birth if the user shares it, else None."""
        referee = self._shared(user, "share_dob")
        if referee is None or referee.dob is None:
            return None
        return referee.dob.isoformat()

    def get_address(self, user: User) -> dict | None:
        """Give the postal address if the user shares it, else None."""
        referee = self._shared(user, "share_address")
        if referee is None or referee.address is None:
            return None
        return AddressSerializer(referee.address).data

    def get_highest_license(self, user: User) -> dict | None:
        """Give the highest license the user passed.

        Args:
            user: The user.

        Returns:
            The id and name of the license, None if there is none.
        """
        referee = self._referee(user)
        if referee is None:
            return None
        exams = getattr(referee, "passed_exam_list", None)
        if exams is None:
            exams = referee.passed_exams
        licenses = self.context.get("licenses")
        if licenses is None:
            licenses = linked_licenses()
        highest = highest_license(licenses[exam.license_id] for exam in exams)
        if highest is None:
            return None
        return {"id": highest.pk, "name": highest.name}


class ManagedUserSerializer(serializers.ModelSerializer):
    """
    What those who may change other users edit from the user list: the
    name, username, e-mail address, phone numbers and date of birth, shared
    or not, and the language of their e-mails. The address, IBAN, sharing
    choices, password and single permissions stay with the user and the
    admin.

    Staff members also see which second factors the user set up (security),
    to reset them, and the user's groups, to assign them (see
    accounts.permissions); for others both are null.
    """

    phone = serializers.CharField(
        source="referee.phone", max_length=25, allow_blank=True, required=False
    )
    mobile = serializers.CharField(
        source="referee.mobile", max_length=25, allow_blank=True, required=False
    )
    dob = serializers.DateField(source="referee.dob", allow_null=True, required=False)
    language = serializers.ChoiceField(
        Account.Language.choices,
        source="account.language",
        allow_blank=True,
        required=False,
    )
    security = serializers.SerializerMethodField()
    groups = serializers.PrimaryKeyRelatedField(
        queryset=Group.objects.all(), many=True, required=False
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "mobile",
            "dob",
            "language",
            "security",
            "groups",
        ]
        read_only_fields = ["id"]

    def _may_assign_groups(self, obj: User) -> bool:
        """Tell whether the requesting user may set the user's groups."""
        request = self.context.get("request")
        return request is not None and can_assign_groups(request.user, obj)

    def to_representation(self, instance: User) -> dict[str, Any]:
        """Hide the groups from those who may not set them.

        Args:
            instance: The user.

        Returns:
            The serialised user.
        """
        data = super().to_representation(instance)
        if not self._may_assign_groups(instance):
            data["groups"] = None
        return data

    def validate_groups(self, groups: Iterable[Group]) -> Iterable[Group]:
        """Check that the requesting user may set the groups.

        Args:
            groups: The groups.

        Returns:
            The groups.

        Raises:
            PermissionDenied: If the user may not assign groups to this user.
        """
        if self.instance is None or not self._may_assign_groups(self.instance):
            raise PermissionDenied(_("You may not assign groups to this user."))
        return groups

    def get_security(self, obj: User) -> dict | None:
        """Show the user's second factors to those who may reset them.

        Args:
            obj: The user.

        Returns:
            What the user has set up, None for others.
        """
        request = self.context.get("request")
        if request is None or not can_reset_security(request.user, obj):
            return None
        return second_factors(obj)

    def validate_email(self, email: str) -> str:
        """Check that the address is not in use.

        Args:
            email: The address.

        Returns:
            The address.

        Raises:
            ValidationError: If it is in use.
        """
        if email and email_taken(email, exclude=self.instance):
            raise serializers.ValidationError(
                _("This e-mail address is already in use.")
            )
        return email

    @transaction.atomic
    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        """Change the user, their groups, referee profile and language.

        Args:
            instance: The user.
            validated_data: The validated fields.

        Returns:
            The changed user.
        """
        referee_data = validated_data.pop("referee", {})
        account_data = validated_data.pop("account", {})
        groups = validated_data.pop("groups", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if groups is not None:
            instance.groups.set(groups)
        if referee_data:
            UserSerializer._update_referee(instance, referee_data)
        if "language" in account_data:
            instance.account.language = account_data["language"]
            instance.account.save(update_fields=["language"])
        return instance


class DeleteAccountSerializer(serializers.Serializer):
    """
    Confirms deleting an account with the name it is shown by (confirm).
    Staff members may leave out the e-mail to the user (notify).
    """

    confirm = serializers.CharField(allow_blank=True, trim_whitespace=True)
    notify = serializers.BooleanField(default=True)


class SetActiveSerializer(serializers.Serializer):
    active = serializers.BooleanField()
