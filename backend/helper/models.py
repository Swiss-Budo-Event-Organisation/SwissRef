from __future__ import annotations

from typing import TYPE_CHECKING
from typing import Any

from django.db import models
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from referee.models import Referee


def _list_items_as_string(*args: Any) -> list[str]:
    """
    Helper function returning a list of strings from *args
    """
    return [str(item) for item in args if item is not None and str(item) != ""]


class NotDeletedManager(models.Manager):
    """The rows that are not soft-deleted."""

    def get_queryset(self) -> QuerySet:
        """Leave out the soft-deleted rows."""
        return super().get_queryset().filter(deleted_at__isnull=True)


class SoftDeleteModel(models.Model):
    """
    A model whose rows are soft-deleted: deleting one sets `deleted_at`, and
    the default manager (`objects`) leaves it out. `all_objects` includes
    the deleted rows, for the Django admin, the pruning and the cascades of
    a hard delete. Related managers leave deleted rows out too; use
    `related(manager="all_objects")` to include them.
    """

    deleted_at = models.DateTimeField(
        verbose_name=_("Deleted"),
        null=True,
        blank=True,
        db_index=True,
        help_text=_(
            "Deleted entries are hidden. They can be restored, and are deleted "
            "for good a year later."
        ),
    )

    objects = NotDeletedManager()
    all_objects = models.Manager()  # noqa: DJ012 (ruff takes it for a field)

    class Meta:
        abstract = True

    @property
    def deleted(self) -> bool:
        """Tell whether the entry is soft-deleted."""
        return self.deleted_at is not None

    def soft_delete(self) -> None:
        """Soft-delete the entry: set `deleted_at` to now and save it."""
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at"])

    def restore(self) -> None:
        """Restore a soft-deleted entry by clearing `deleted_at`."""
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])


class AddressManager(models.Manager):
    def delete_unused(self, pk: int) -> None:
        """Delete the address unless something still uses it.

        An address may be unused e.g. after a referee moved (a former personal
        address). See Address.is_used.

        Args:
            pk: The id of the address.
        """
        address = self.filter(pk=pk).first()
        if address is not None and not address.is_used():
            address.delete()


class Address(models.Model):
    """
    Class to store a regular address
    composed of fields for street, house number, area code, city and country
    string representation gives comma separated concatenation

    An address a referee points to is that referee's personal address. It
    belongs to that referee alone: no other referee, location, accommodation
    or examination uses it, so changing it affects nobody else. Two referees
    living together each have their own copy. Any other address may be seen
    by all users.
    """

    street = models.CharField(max_length=150, verbose_name=_("Street"))
    house_number = models.CharField(
        max_length=10, verbose_name=_("House number"), default="", blank=True
    )
    area_code = models.CharField(
        max_length=15, verbose_name=_("Postal code"), default="", blank=True
    )
    city = models.CharField(max_length=180, verbose_name=_("City"))
    country = models.CharField(
        max_length=100, verbose_name=_("Country"), default="", blank=True
    )

    objects = AddressManager()

    class Meta:
        verbose_name = _("Address")
        verbose_name_plural = _("Addresses")
        ordering = ["country", "city", "street", "house_number"]

    def __str__(self) -> str:
        """
        return string of comma separated concatenation of fields
        """
        line = ", ".join(
            [
                " ".join(_list_items_as_string(self.street, self.house_number)),
                " ".join(_list_items_as_string(self.area_code, self.city)),
                self.country,
            ]
        )
        return line

    @property
    def is_personal(self) -> bool:
        """Whether a referee lives here."""
        return self.domiciled.exists()

    def is_used(self, except_referee: Referee | None = None) -> bool:
        """Tell whether something uses the address.

        Args:
            except_referee: A referee to disregard.

        Returns:
            True if a referee (other than except_referee), location,
            accommodation or examination uses the address.
        """
        referees = self.domiciled.all()
        if except_referee is not None:
            referees = referees.exclude(pk=except_referee.pk)
        return (
            referees.exists()
            or self.location_set.exists()
            or self.accommodation_set.exists()
            # Soft-deleted exams still hold on to their address.
            or self.exams(manager="all_objects").exists()
        )


class Location(models.Model):
    """
    Class to store a location as combination of a name, description and an
    instance of the previous address class.
    """

    name = models.CharField(max_length=50, verbose_name=_("Name"))
    description = models.TextField(verbose_name=_("Description"), default="")
    address = models.ForeignKey(
        Address, blank=True, null=True, on_delete=models.SET_NULL
    )

    class Meta:
        verbose_name = _("Location")
        verbose_name_plural = _("Locations")
        ordering = ["name"]

    def __str__(self) -> str:
        """
        return string representation as name
        """
        return self.name

    def with_address(self) -> str:
        """
        return string representation including the address, separated by comma
        """
        return ", ".join(_list_items_as_string(self, self.address))


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True, verbose_name=_("Name"))
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        default=None,
        related_name="children",
        null=True,
        blank=True,
        verbose_name=_("Next higher category"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Category")
        verbose_name_plural = _("Categories")

    def __str__(self) -> str:
        """Return the name of the category."""
        return self.name

    def __lt__(self, other: Any) -> bool:
        """Tell whether the category is a descendant of the other."""
        return self.is_child_of(other)

    def __gt__(self, other: Any) -> bool:
        """Tell whether the category is an ancestor of the other."""
        return self.is_parent_of(other)

    def __le__(self, other: Any) -> bool:
        """Tell whether the category is a descendant of the other or the same."""
        return self < other or self == other

    def __ge__(self, other: Any) -> bool:
        """Tell whether the category is an ancestor of the other or the same."""
        return self > other or self == other

    def is_parent_of(self, other: Any) -> bool:
        """Tell whether the category is an ancestor of the other.

        Args:
            other: The category to compare with.

        Returns:
            True if the category is the parent of the other or higher up.

        Raises:
            TypeError: If other is not a Category.
        """
        if not isinstance(other, Category):
            raise TypeError(
                f"{other} is of type {type(other)} which cannot be compared with "
                f"{type(self)}."
            )
        if other.parent is None:
            return False
        if other.parent == self:
            return True
        return self.is_parent_of(other.parent)

    def is_child_of(self, other: Any) -> bool:
        """Tell whether the category is a descendant of the other.

        Args:
            other: The category to compare with.

        Returns:
            True if the category is a child of the other or lower down.

        Raises:
            TypeError: If other is not a Category.
        """
        if not isinstance(other, Category):
            raise TypeError(
                f"{other} is of type {type(other)} which cannot be compared with "
                f"{type(self)}."
            )
        if self.parent is None:
            return False
        if self.parent == other:
            return True
        return self.parent.is_child_of(other)

    @property
    def level(self) -> int:
        """Give the depth of the category in the tree, 0 for a root."""
        value = 0
        obj = self
        while obj.parent is not None:
            value += 1
            obj = obj.parent
        return value
