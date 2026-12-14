from django.contrib import admin
from django.contrib import messages
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from accounts.deletion import restore_account
from accounts.models import Account


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = [
        "user",
        "approved",
        "onboarded",
        "hidden",
        "deleted",
        "deleted_at",
        "anonymised",
        "approval_notifications",
    ]
    list_filter = ["onboarded", "hidden", "deleted", "approval_notifications"]
    raw_id_fields = ["user", "approved_by"]
    readonly_fields = ["deleted_at", "anonymised"]
    actions = ["restore"]

    @admin.action(description=_("Restore the selected deleted accounts"))
    def restore(self, request: HttpRequest, queryset: QuerySet) -> None:
        """Restore the selected deleted accounts that are not anonymised yet.

        Args:
            request: The current request.
            queryset: The selected accounts.
        """
        restorable = queryset.filter(deleted=True, anonymised=None).select_related(
            "user"
        )
        count = 0
        for account in restorable:
            restore_account(account.user)
            count += 1
        self.message_user(
            request,
            ngettext(
                "%(count)d account was restored.",
                "%(count)d accounts were restored.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )
