from collections.abc import Iterable
from typing import Any
from typing import Self

from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.db import models
from django.utils.translation import gettext_lazy as _

from helper.models import Address
from helper.models import Category
from helper.models import SoftDeleteModel


class RefereeLicense(Category):
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        default=None,
        related_name="children",
        related_query_name="child",
        null=True,
        blank=True,
        verbose_name=_("Next higher license"),
    )
    examiners = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="examined_licenses",
        verbose_name=_("Examiner group"),
        help_text=_("Members of this group may record examinations for this license."),
    )

    class Meta:
        verbose_name = _("Referee license")
        verbose_name_plural = _("Referee licenses")


def linked_licenses() -> dict[int, RefereeLicense]:
    """Load all licenses, each linked to its parent in memory.

    Comparing them then takes no further queries.

    Returns:
        The licenses by id.
    """
    licenses = {license.pk: license for license in RefereeLicense.objects.all()}
    for license in licenses.values():
        license.parent = licenses.get(license.parent_id)
    return licenses


def highest_license(licenses: Iterable[RefereeLicense]) -> RefereeLicense | None:
    """The highest of the given licenses, None if there are none."""
    highest = None
    for license in licenses:
        if highest is None or license > highest:
            highest = license
    return highest


class Referee(models.Model):
    """
    Referee
    User profile containing additional information required for referees.

    Fields:
        user (User): User this profile belongs to
        address (Address): Living address of the person, personal to them
            (see Address); it is deleted once the referee no longer uses it
        dob (Date): Date of birth of the person
        share_email, share_phone, share_mobile, share_dob, share_address
            (bool): Whether other users may see that piece of information. The
            IBAN is never shared; only staff members and the invitors of the
            competitions the referee is invited to may see it.
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name=_("User"))
    address = models.ForeignKey(
        Address,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="domiciled",
        related_query_name="domiciled",
    )
    dob = models.DateField(
        verbose_name=_("Date of birth"),
        blank=True,
        null=True,
    )
    iban = models.CharField(max_length=34, verbose_name=_("IBAN"), blank=True)
    phone = models.CharField(
        max_length=25, verbose_name=_("Phone number"), default="", blank=True
    )
    mobile = models.CharField(
        max_length=25, verbose_name=_("Mobile phone number"), default="", blank=True
    )
    # The referee's person id in JudoManager.
    judomanager_id = models.PositiveIntegerField(
        verbose_name=_("JudoManager ID"), blank=True, null=True
    )
    share_email = models.BooleanField(
        default=False,
        verbose_name=_("Share e-mail address"),
        help_text=_("Other users may see your e-mail address."),
    )
    share_phone = models.BooleanField(
        default=False,
        verbose_name=_("Share phone number"),
        help_text=_("Other users may see your phone number."),
    )
    share_mobile = models.BooleanField(
        default=False,
        verbose_name=_("Share mobile phone number"),
        help_text=_("Other users may see your mobile phone number."),
    )
    share_dob = models.BooleanField(
        default=False,
        verbose_name=_("Share date of birth"),
        help_text=_("Other users may see your date of birth."),
    )
    share_address = models.BooleanField(
        default=False,
        verbose_name=_("Share address"),
        help_text=_("Other users may see your personal address."),
    )

    class Meta:
        verbose_name = _("Referee profile")
        verbose_name_plural = _("Referee profiles")
        order_with_respect_to = "user"

    def __str__(self) -> str:
        """Return the name of the license."""
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save the referee and delete the previous address if nothing uses it now.

        Args:
            *args: Arguments for the save.
            **kwargs: Keyword arguments for the save.
        """
        previous = None
        if self.pk is not None:
            previous = (
                Referee.objects.filter(pk=self.pk)
                .values_list("address_id", flat=True)
                .first()
            )
        super().save(*args, **kwargs)
        if previous is not None and previous != self.address_id:
            Address.objects.delete_unused(previous)

    @property
    def passed_exams(self) -> models.QuerySet:
        """Give the exams the referee passed."""
        return self.exams.filter(passed=True)

    @property
    def licenses(self) -> models.QuerySet:
        """Give the names of the licenses the referee passed."""
        return self.passed_exams.values_list("license__name", flat=True)

    @property
    def name(self) -> str:
        """The full name, or the username; "Deleted user" once anonymised."""
        from accounts.users import display_name

        return display_name(self.user)

    def highest_license(self) -> RefereeLicense | None:
        """The highest license among the passed exams, None without one."""
        return highest_license(
            exam.license for exam in self.passed_exams.select_related("license__parent")
        )

    def licenses_below(self, child_of: RefereeLicense) -> list[RefereeLicense]:
        """List the passed licenses below another one.

        Args:
            child_of: The license to compare with.

        Returns:
            The licenses the referee passed that are lower than child_of.

        Raises:
            TypeError: If child_of is not a RefereeLicense.
        """
        if not isinstance(child_of, RefereeLicense):
            raise TypeError(f"{child_of} must be of type {type(self)}.")
        return [license for license in self.licenses if license < child_of]

    def is_qualified(self, qualification: RefereeLicense) -> bool:
        """Tell whether the referee holds the license or a higher one.

        Args:
            qualification: The license required.

        Returns:
            True if one of the referee's licenses is at least the qualification.
        """
        for license in self.licenses:
            if RefereeLicense.objects.get(name=license) >= qualification:
                return True
        return False


class Examination(SoftDeleteModel):
    """
    Examination
    Class to store information on an examination

    Fields:
        candidate (Referee): Candidate who took the exam
        license (RefereeLicense): License the examinee was testing for
        chief_examiner (Referee): Examiner responsible for the examination (optional)
        date (date): Date when the exam was carried out
        competition (Competition): Competition the exam was taken at, if
            recorded with the attendance (optional)
        address (Address): Address of where the exam was held (optional)
        grade (Grade): Grade achieved in the exam, none by default; for an
            exam taken at an event it should be the referee's grade for that
            event, so that only one grade is recorded. The notes on the exam
            are the grade's: the note to the examinee and the administrative
            note.
        passed (bool): Indication whether the exam was passed or not
        created (datetime): When the exam was recorded; four weeks later
            only staff members may change it (see competition.grades)

    Deleting an exam only marks it deleted (see SoftDeleteModel); superusers
    can restore it, and it is deleted for good a year later. Deleted exams
    don't count for the licenses.
    """

    candidate = models.ForeignKey(
        Referee,
        on_delete=models.CASCADE,
        related_name="exams",
        verbose_name=_("Candidate"),
    )
    license = models.ForeignKey(
        RefereeLicense,
        on_delete=models.PROTECT,
        related_name="exams",
        verbose_name=_("License"),
    )
    chief_examiner = models.ForeignKey(
        Referee,
        on_delete=models.SET_NULL,
        related_name="examined",
        null=True,
        blank=True,
        verbose_name=_("Chief examiner"),
    )
    date = models.DateField(verbose_name=_("Examination date"))
    competition = models.ForeignKey(
        "competition.Competition",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="examinations",
        verbose_name=_("Competition"),
        help_text=_("The competition the exam was taken at, if any."),
    )
    address = models.ForeignKey(
        Address,
        on_delete=models.PROTECT,
        verbose_name=_("Address"),
        null=True,
        blank=True,
        related_name="exams",
        related_query_name="exam",
    )
    grade = models.ForeignKey(
        "competition.Grade",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        default=None,
        related_name="examinations",
        verbose_name=_("Grade"),
    )
    passed = models.BooleanField(verbose_name=_("Passed"), default=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("Examination")
        verbose_name_plural = _("Examinations")
        ordering = ["-date"]
        permissions = [
            ("view_all_examinations", _("Can see all examinations")),
        ]

    def __str__(self) -> str:
        """Describe the exam by license, candidate and result."""
        return (
            f"{self.license}: {self.candidate.name} "
            f"({_('passed') if self.passed else _('failed')})"
        )

    @classmethod
    def create(cls, candidate: Referee | User, **kwargs: Any) -> Self:
        """Create an examination.

        Args:
            candidate: The referee, or the user of the referee.
            **kwargs: The other fields of the examination.

        Returns:
            The new examination.
        """
        if isinstance(candidate, User):
            candidate = candidate.referee
        return Examination.objects.create(candidate=candidate, **kwargs)
