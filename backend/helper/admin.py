from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Model
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from helper.models import Address
from helper.models import Location

admin.site.register(Address)
admin.site.register(Location)


class SoftDeleteAdmin(admin.ModelAdmin):
    """
    Admin for a SoftDeleteModel: lists the deleted entries too, and lets
    superusers restore them. Deleting in the admin deletes for good, with
    Django's delete permission.
    """

    actions = ["restore"]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Include the deleted entries, in the model's ordering.

        Args:
            request: The current request.

        Returns:
            The entries of all_objects.
        """
        qs = self.model.all_objects.get_queryset()
        ordering = self.get_ordering(request)
        if ordering:
            qs = qs.order_by(*ordering)
        return qs

    def get_readonly_fields(
        self, request: HttpRequest, obj: Model | None = None
    ) -> list[str]:
        """Make `deleted_at` read only.

        Args:
            request: The current request.
            obj: The entry being edited, if any.

        Returns:
            The names of the read-only fields.
        """
        return [*super().get_readonly_fields(request, obj), "deleted_at"]

    def has_restore_permission(self, request: HttpRequest) -> bool:
        """Tell whether the user may restore deleted entries: superusers only.

        Args:
            request: The current request.

        Returns:
            True if the user is a superuser.
        """
        return request.user.is_superuser

    @admin.action(
        description=_("Restore the selected deleted entries"), permissions=["restore"]
    )
    def restore(self, request: HttpRequest, queryset: QuerySet) -> None:
        """Restore the selected deleted entries.

        An entry that would conflict with an existing one, by a constraint of its
        model, stays deleted and is reported.

        Args:
            request: The current request.
            queryset: The selected entries.
        """
        restored = 0
        conflicts = 0
        for entry in queryset.exclude(deleted_at=None):
            entry.deleted_at = None
            try:
                entry.validate_constraints()
            except ValidationError:
                conflicts += 1
                continue
            entry.restore()
            restored += 1
        self.message_user(
            request,
            ngettext(
                "%(count)d entry was restored.",
                "%(count)d entries were restored.",
                restored,
            )
            % {"count": restored},
            messages.SUCCESS,
        )
        if conflicts:
            self.message_user(
                request,
                ngettext(
                    "%(count)d entry was not restored, because it would "
                    "conflict with an existing one.",
                    "%(count)d entries were not restored, because they would "
                    "conflict with existing ones.",
                    conflicts,
                )
                % {"count": conflicts},
                messages.WARNING,
            )
