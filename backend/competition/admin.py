from typing import Any

from django import forms
from django.contrib import admin
from django.contrib import messages
from django.db.models import ForeignKey
from django.db.models import Model
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

import audit
from competition.grades import grade_problem
from competition.models import Accommodation
from competition.models import AccommodationRequest
from competition.models import Application
from competition.models import Competition
from competition.models import CompetitionCategory
from competition.models import ContestFeedback
from competition.models import Event
from competition.models import Expense
from competition.models import ExpenseDay
from competition.models import ExpenseSettings
from competition.models import Grade
from competition.models import Invitation
from competition.models import InvitedReferee
from competition.permissions import can_assign_categories
from competition.permissions import can_manage_competition
from competition.permissions import managed_competitions
from competition.permissions import observed_competitions
from helper.admin import SoftDeleteAdmin


class CompetitionAdminForm(forms.ModelForm):
    user = None

    class Meta:
        model = Competition
        fields = [
            "event",
            "invitor",
            "minimum_level",
            "desired_level",
            "start",
            "duration",
            "competition_fields",
            "category",
            "info",
            "referees",
            "observers",
            "application",
            "application_open",
            "application_close",
        ]

    def clean_category(self) -> QuerySet[CompetitionCategory]:
        """Check that the user may assign the categories.

        Returns:
            The categories.

        Raises:
            ValidationError: If the user may not assign one of them.
        """
        categories = self.cleaned_data["category"]
        current = self.instance.category.all() if self.instance.pk else []
        if not can_assign_categories(self.user, categories, current):
            raise forms.ValidationError(
                _("You may only assign categories you administer.")
            )
        return categories


@admin.register(Competition)
class CompetitionAdmin(admin.ModelAdmin):
    form = CompetitionAdminForm
    list_display = ["__str__", "start"]
    list_filter = ["category"]

    def get_form(
        self,
        request: HttpRequest,
        obj: Model | None = None,
        change: bool = False,
        **kwargs: Any,
    ) -> Any:
        """Give the form the user who edits, for its checks."""
        form = super().get_form(request, obj, change, **kwargs)
        form.user = request.user
        return form

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Show the competitions the user observes."""
        qs = super().get_queryset(request)
        return qs.filter(pk__in=observed_competitions(request.user))

    def has_change_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Allow changing the competitions the user manages."""
        allowed = super().has_change_permission(request, obj)
        if obj is None:
            return allowed
        return allowed and can_manage_competition(request.user, obj)

    def has_delete_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Allow deleting the competitions the user manages."""
        allowed = super().has_delete_permission(request, obj)
        if obj is None:
            return allowed
        return allowed and can_manage_competition(request.user, obj)


class CompetitionScopedAdmin(admin.ModelAdmin):
    """
    Admin for models belonging to a competition: visible to observers of the
    competition's categories, editable by its admins.
    """

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Show the entries of the competitions the user observes."""
        qs = super().get_queryset(request)
        return qs.filter(competition__in=observed_competitions(request.user))

    def formfield_for_foreignkey(
        self, db_field: ForeignKey, request: HttpRequest, **kwargs: Any
    ) -> Any:
        """Offer only the competitions the user manages."""
        if db_field.name == "competition":
            kwargs["queryset"] = managed_competitions(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def _manages(self, request: HttpRequest, obj: Model) -> bool:
        """Tell whether the user manages the competition of the entry.

        Args:
            request: The current request.
            obj: The entry.

        Returns:
            True if it has a competition the user manages.
        """
        return obj.competition is not None and can_manage_competition(
            request.user, obj.competition
        )

    def has_change_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Allow changing the entries of the competitions the user manages."""
        allowed = super().has_change_permission(request, obj)
        if obj is None:
            return allowed
        return allowed and self._manages(request, obj)

    def has_delete_permission(
        self, request: HttpRequest, obj: Model | None = None
    ) -> bool:
        """Allow deleting the entries of the competitions the user manages."""
        allowed = super().has_delete_permission(request, obj)
        if obj is None:
            return allowed
        return allowed and self._manages(request, obj)


@admin.register(Application)
class ApplicationAdmin(CompetitionScopedAdmin):
    list_display = ["__str__", "status"]
    list_filter = ["status", "competition__category"]


class InvitedRefereeInline(admin.TabularInline):
    model = InvitedReferee
    extra = 0
    raw_id_fields = ["application"]


@admin.register(Invitation)
class InvitationAdmin(CompetitionScopedAdmin):
    inlines = [InvitedRefereeInline]
    list_display = ["__str__", "competition", "sent", "emailed"]
    list_filter = ["emailed"]


@admin.register(InvitedReferee)
class InvitedRefereeAdmin(CompetitionScopedAdmin):
    """The invited referees and their roles, scoped by the invitation's competition."""

    list_display = ["__str__", "invitation", "role"]
    list_filter = ["role"]
    raw_id_fields = ["invitation", "application"]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        """Show the entries of the invitations of the competitions the user observes."""
        qs = super(CompetitionScopedAdmin, self).get_queryset(request)
        return qs.filter(
            invitation__competition__in=observed_competitions(request.user)
        )


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["name", "start", "location", "status", "deleted_at"]
    list_filter = ["status"]
    search_fields = ["name"]
    readonly_fields = ["deleted_at"]
    actions = ["archive", "mark_deleted", "restore"]

    @admin.action(description=_("Archive the selected events"))
    def archive(self, request: HttpRequest, queryset: QuerySet) -> None:
        """Archive the selected events.

        Args:
            request: The current request.
            queryset: The selected events.
        """
        audit.bulk_update(
            queryset,
            status=Event.Status.ARCHIVED,
            deleted_at=None,
            modified=timezone.now(),
        )

    @admin.action(description=_("Mark the selected events as deleted"))
    def mark_deleted(self, request: HttpRequest, queryset: QuerySet) -> None:
        """Mark the selected events as deleted.

        Args:
            request: The current request.
            queryset: The selected events.
        """
        now = timezone.now()
        audit.bulk_update(
            queryset.exclude(status=Event.Status.DELETED),
            status=Event.Status.DELETED,
            deleted_at=now,
            modified=now,
        )

    def has_restore_permission(self, request: HttpRequest) -> bool:
        """Allow superusers to restore events."""
        return request.user.is_superuser

    @admin.action(
        description=_("Restore the selected deleted events"), permissions=["restore"]
    )
    def restore(self, request: HttpRequest, queryset: QuerySet) -> None:
        """Restore the selected deleted events as active.

        Args:
            request: The current request.
            queryset: The selected events.
        """
        count = audit.bulk_update(
            queryset.filter(status=Event.Status.DELETED),
            status=Event.Status.ACTIVE,
            deleted_at=None,
            modified=timezone.now(),
        )
        self.message_user(
            request,
            ngettext(
                "%(count)d event was restored.",
                "%(count)d events were restored.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )


admin.site.register(CompetitionCategory)
admin.site.register(Accommodation)
admin.site.register(AccommodationRequest)
admin.site.register(Expense)
admin.site.register(ExpenseDay)
admin.site.register(ExpenseSettings)


class GradeAdminForm(forms.ModelForm):
    def clean(self) -> dict[str, Any]:
        """Refuse a grade for an event the referee did not attend.

        Returns:
            The cleaned data.

        Raises:
            ValidationError: If a new or moved grade, or a new value, has no
                attendance.
        """
        data = super().clean()
        event, referee = data.get("event"), data.get("referee")
        changed = {"event", "referee", "grade"} & set(self.changed_data)
        if event and referee and (self.instance._state.adding or changed):
            problem = grade_problem(event, referee)
            if problem is not None:
                raise forms.ValidationError(problem)
        return data


@admin.register(Grade)
class GradeAdmin(SoftDeleteAdmin):
    form = GradeAdminForm
    list_display = ["__str__", "event", "referee", "grade", "entered_by", "deleted_at"]
    list_filter = ["event", ("deleted_at", admin.EmptyFieldListFilter)]
    raw_id_fields = ["event", "referee", "entered_by"]
    # The personal note is for the graded referee only.
    exclude = ["personal_note"]


@admin.register(ContestFeedback)
class ContestFeedbackAdmin(SoftDeleteAdmin):
    list_display = ["__str__", "competition", "referee", "author", "deleted_at"]
    list_filter = [("deleted_at", admin.EmptyFieldListFilter)]
    list_select_related = ["competition__event", "referee__user", "author"]
    raw_id_fields = ["competition", "referee", "author"]
