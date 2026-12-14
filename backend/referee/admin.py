from typing import Any

from django.contrib import admin
from django.db.models import ForeignKey
from django.db.models import QuerySet
from django.http import HttpRequest

from helper.admin import SoftDeleteAdmin
from referee.models import Examination
from referee.models import Referee
from referee.models import RefereeLicense
from referee.permissions import examinable_licenses
from referee.permissions import sees_all_examinations


@admin.register(Examination)
class ExaminationAdmin(SoftDeleteAdmin):
    list_display = ["__str__", "date", "license", "passed", "deleted_at"]
    list_filter = ["license", "passed", ("deleted_at", admin.EmptyFieldListFilter)]
    raw_id_fields = ["grade"]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Limit the examinations to those the user may see.

        Args:
            request: The current request.

        Returns:
            All examinations for those who see all, else those of the licenses the
            user examines.
        """
        qs = super().get_queryset(request)
        if sees_all_examinations(request.user):
            return qs
        return qs.filter(license__in=examinable_licenses(request.user))

    def formfield_for_foreignkey(
        self, db_field: ForeignKey, request: HttpRequest, **kwargs: Any
    ) -> Any:
        """Offer only the licenses the user may examine.

        Args:
            db_field: The foreign key field.
            request: The current request.
            **kwargs: Arguments for the form field.

        Returns:
            The form field.
        """
        if db_field.name == "license" and not request.user.is_superuser:
            kwargs["queryset"] = examinable_licenses(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


admin.site.register(Referee)
admin.site.register(RefereeLicense)
