from django.urls import path

from accounts.views import ApproveAccountView
from accounts.views import ChallengeView
from accounts.views import ConfirmEmailView
from accounts.views import CreateUserView
from accounts.views import FormGuardView
from accounts.views import GroupListView
from accounts.views import PendingAccountDetailView
from accounts.views import PendingAccountsView
from accounts.views import RegisterView
from accounts.views import RemoveSecondFactorsView
from accounts.views import SendConfirmationView
from accounts.views import SendPasswordLinkView
from accounts.views import SetPasswordView
from api.legal import LegalNoticeView
from api.views import AddressView
from api.views import AssignmentCompetitionsView
from api.views import AssignmentOptionsView
from api.views import AssignmentView
from api.views import CancelOwnApplicationView
from api.views import CompetitionApplicationsView
from api.views import CompetitionAttendanceView
from api.views import CompetitionInvitationConflictsView
from api.views import CompetitionInvitationEmailView
from api.views import CompetitionInvitationView
from api.views import CreateAddressView
from api.views import CreateCompetitionView
from api.views import CreateEventWithCompetitionsView
from api.views import CreateListApplicationView
from api.views import DashboardView
from api.views import DeleteOwnAccountView
from api.views import DetailCompetitionView
from api.views import DetailEventView
from api.views import DetailLicenseView
from api.views import DetailLocationView
from api.views import DetailOwnApplicationView
from api.views import DetailProfileView
from api.views import DetailUserView
from api.views import EditEventWithCompetitionsView
from api.views import EventAccommodationCsvView
from api.views import EventAccommodationEmailView
from api.views import EventAccommodationRequestsView
from api.views import EventApplicationDetailView
from api.views import EventApplicationsView
from api.views import EventExpenseLogView
from api.views import EventExpenseRequestView
from api.views import EventExpenseRowView
from api.views import EventExpenseSheetView
from api.views import EventExpensesPdfView
from api.views import EventExpensesXlsxView
from api.views import EventOwnAccommodationRequestView
from api.views import EventOwnExpensesConfirmView
from api.views import EventOwnExpensesView
from api.views import EventStatusView
from api.views import ExaminationDetailView
from api.views import ExaminationOptionsView
from api.views import GradeDetailView
from api.views import GradeOptionsView
from api.views import ListCompetitionCategoriesView
from api.views import ListCreateExaminationView
from api.views import ListCreateGradesView
from api.views import ListEventsView
from api.views import ListExaminationsView
from api.views import ListFutureEventsView
from api.views import ListLicenseView
from api.views import ListLocationsView
from api.views import ListPastEventsView
from api.views import ListProfilesView
from api.views import ListRefereesView
from api.views import MailOptionsView
from api.views import MailUsersView
from api.views import MailView
from api.views import ManageApplicationView
from api.views import ManageUserView
from api.views import MarkCompetitionInvitationSentView
from api.views import OwnAccommodationRequestView
from api.views import OwnApplicationInvitationView
from api.views import OwnGradeNoteView
from api.views import OwnGradesView
from api.views import SearchEventsView
from api.views import SendCompetitionInvitationView
from api.views import SetUserActiveView
from calendars.views import CalendarFeedFileView
from calendars.views import CalendarFeedResetView
from calendars.views import CalendarFeedView
from push.views import NotificationsView
from push.views import PushKeyView
from push.views import PushSubscriptionView

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("legal/", LegalNoticeView.as_view(), name="legal"),
    path("user/register/", RegisterView.as_view(), name="user-register"),
    path("user/form-guard/", FormGuardView.as_view(), name="form-guard"),
    path("user/challenge/", ChallengeView.as_view(), name="challenge"),
    path("accounts/pending/", PendingAccountsView.as_view(), name="pending-list"),
    path(
        "accounts/pending/<int:pk>/",
        PendingAccountDetailView.as_view(),
        name="pending-detail",
    ),
    path(
        "accounts/pending/<int:pk>/approve/",
        ApproveAccountView.as_view(),
        name="pending-approve",
    ),
    path("accounts/groups/", GroupListView.as_view(), name="group-list"),
    path("accounts/users/", CreateUserView.as_view(), name="user-create"),
    path("accounts/set-password/", SetPasswordView.as_view(), name="set-password"),
    path("accounts/confirm-email/", ConfirmEmailView.as_view(), name="confirm-email"),
    path(
        "accounts/confirm-email/send/",
        SendConfirmationView.as_view(),
        name="confirm-email-send",
    ),
    path("user/<int:pk>/", DetailUserView.as_view(), name="user"),
    path("profiles/", ListProfilesView.as_view(), name="profile-list"),
    path("profiles/<int:pk>/", DetailProfileView.as_view(), name="profile-detail"),
    path("users/<int:pk>/manage/", ManageUserView.as_view(), name="user-manage"),
    path("users/<int:pk>/active/", SetUserActiveView.as_view(), name="user-active"),
    path("user/delete/", DeleteOwnAccountView.as_view(), name="user-delete-own"),
    path(
        "users/<int:pk>/security/remove-factors/",
        RemoveSecondFactorsView.as_view(),
        name="user-remove-factors",
    ),
    path(
        "users/<int:pk>/security/password-link/",
        SendPasswordLinkView.as_view(),
        name="user-password-link",
    ),
    path("events/", ListEventsView.as_view(), name="event-list"),
    path(
        "events/create/",
        CreateEventWithCompetitionsView.as_view(),
        name="event-create",
    ),
    path("events/future/", ListFutureEventsView.as_view(), name="event-list-future"),
    path("events/past/", ListPastEventsView.as_view(), name="event-list-past"),
    path("events/search/", SearchEventsView.as_view(), name="event-search"),
    path("events/<int:pk>/", DetailEventView.as_view(), name="event-detail"),
    path(
        "events/<int:pk>/edit/",
        EditEventWithCompetitionsView.as_view(),
        name="event-edit",
    ),
    path(
        "events/<int:pk>/applications/",
        EventApplicationsView.as_view(),
        name="event-applications",
    ),
    path(
        "events/<int:pk>/applications/<int:application>/",
        EventApplicationDetailView.as_view(),
        name="event-application-detail",
    ),
    path(
        "events/<int:pk>/accommodation-requests/",
        EventAccommodationRequestsView.as_view(),
        name="event-accommodation-requests",
    ),
    path(
        "events/<int:pk>/expenses/",
        EventExpenseSheetView.as_view(),
        name="event-expenses",
    ),
    path(
        "events/<int:pk>/expenses/request/",
        EventExpenseRequestView.as_view(),
        name="event-expenses-request",
    ),
    path(
        "events/<int:pk>/expenses/mine/",
        EventOwnExpensesView.as_view(),
        name="event-expenses-mine",
    ),
    path(
        "events/<int:pk>/expenses/mine/confirm/",
        EventOwnExpensesConfirmView.as_view(),
        name="event-expenses-mine-confirm",
    ),
    path(
        "events/<int:pk>/expenses/<int:referee>/confirm/",
        EventExpenseRowView.as_view(step="confirm"),
        name="event-expenses-confirm",
    ),
    path(
        "events/<int:pk>/expenses/<int:referee>/reopen/",
        EventExpenseRowView.as_view(step="reopen"),
        name="event-expenses-reopen",
    ),
    path(
        "events/<int:pk>/expenses/log/",
        EventExpenseLogView.as_view(),
        name="event-expenses-log",
    ),
    path(
        "events/<int:pk>/expenses/pdf/",
        EventExpensesPdfView.as_view(),
        name="event-expenses-pdf",
    ),
    path(
        "events/<int:pk>/expenses/xlsx/",
        EventExpensesXlsxView.as_view(),
        name="event-expenses-xlsx",
    ),
    path(
        "events/<int:pk>/accommodation-requests/csv/",
        EventAccommodationCsvView.as_view(),
        name="event-accommodation-csv",
    ),
    path(
        "events/<int:pk>/accommodation-requests/email/",
        EventAccommodationEmailView.as_view(),
        name="event-accommodation-email",
    ),
    path(
        "events/<int:pk>/accommodation-request/",
        EventOwnAccommodationRequestView.as_view(),
        name="event-own-accommodation-request",
    ),
    path(
        "accommodation-requests/<int:pk>/",
        OwnAccommodationRequestView.as_view(),
        name="accommodation-request",
    ),
    path("events/<int:pk>/status/", EventStatusView.as_view(), name="event-status"),
    path("competition/", CreateCompetitionView.as_view(), name="competition-create"),
    path(
        "competition/<int:pk>/attendance/",
        CompetitionAttendanceView.as_view(),
        name="competition-attendance",
    ),
    path(
        "competition/<int:pk>/applications/",
        CompetitionApplicationsView.as_view(),
        name="competition-applications",
    ),
    path(
        "competition/<int:pk>/invitation/",
        CompetitionInvitationView.as_view(),
        name="competition-invitation",
    ),
    path(
        "competition/<int:pk>/invitation/send/",
        SendCompetitionInvitationView.as_view(),
        name="competition-invitation-send",
    ),
    path(
        "competition/<int:pk>/invitation/mark-sent/",
        MarkCompetitionInvitationSentView.as_view(),
        name="competition-invitation-mark-sent",
    ),
    path(
        "competition/<int:pk>/invitation/conflicts/",
        CompetitionInvitationConflictsView.as_view(),
        name="competition-invitation-conflicts",
    ),
    path("mail/", MailView.as_view(), name="mail"),
    path("mail/options/", MailOptionsView.as_view(), name="mail-options"),
    path("mail/users/", MailUsersView.as_view(), name="mail-users"),
    path(
        "competition/<int:pk>/invitation/email/",
        CompetitionInvitationEmailView.as_view(),
        name="competition-invitation-email",
    ),
    path(
        "competition/assignment/",
        AssignmentView.as_view(),
        name="competition-assignment",
    ),
    path(
        "competition/assignment/options/",
        AssignmentOptionsView.as_view(),
        name="competition-assignment-options",
    ),
    path(
        "competition/assignment/competitions/",
        AssignmentCompetitionsView.as_view(),
        name="competition-assignment-competitions",
    ),
    path(
        "competition/<int:pk>/",
        DetailCompetitionView.as_view(),
        name="competition-detail",
    ),
    path("categories/", ListCompetitionCategoriesView.as_view(), name="category-list"),
    path("referees/", ListRefereesView.as_view(), name="referee-list"),
    path("locations/", ListLocationsView.as_view(), name="locations-list"),
    path("locations/<int:pk>/", DetailLocationView.as_view(), name="locations-detail"),
    path("licenses/", ListLicenseView.as_view(), name="license-list"),
    path("licenses/<int:pk>/", DetailLicenseView.as_view(), name="license-detail"),
    path(
        "applications/",
        CreateListApplicationView.as_view(),
        name="application-create-list",
    ),
    path(
        "applications/<int:pk>/",
        DetailOwnApplicationView.as_view(),
        name="application-detail",
    ),
    path(
        "applications/<int:pk>/cancel/",
        CancelOwnApplicationView.as_view(),
        name="application-cancel",
    ),
    path(
        "applications/<int:pk>/invitation/",
        OwnApplicationInvitationView.as_view(),
        name="application-invitation",
    ),
    path(
        "applications/<int:pk>/manage/",
        ManageApplicationView.as_view(),
        name="application-manage",
    ),
    path("calendar/", CalendarFeedView.as_view(), name="calendar-feed"),
    path(
        "calendar/reset/",
        CalendarFeedResetView.as_view(),
        name="calendar-feed-reset",
    ),
    path(
        "calendar/<str:token>.ics",
        CalendarFeedFileView.as_view(),
        name="calendar-feed-file",
    ),
    path("push/", PushKeyView.as_view(), name="push-key"),
    path(
        "push/subscriptions/",
        PushSubscriptionView.as_view(),
        name="push-subscriptions",
    ),
    path(
        "notifications/<str:channel>/",
        NotificationsView.as_view(),
        name="notifications",
    ),
    path("address/", CreateAddressView.as_view(), name="address-create"),
    path("address/<int:pk>/", AddressView.as_view(), name="address-detail"),
    path("grades/", ListCreateGradesView.as_view(), name="grade-list"),
    path("grades/options/", GradeOptionsView.as_view(), name="grade-options"),
    path("grades/user/", OwnGradesView.as_view(), name="grades-user"),
    path("grades/user/<int:pk>/", OwnGradeNoteView.as_view(), name="grades-user-note"),
    path("grades/<int:pk>/", GradeDetailView.as_view(), name="grade-detail"),
    path(
        "examinations/", ListCreateExaminationView.as_view(), name="examination-create"
    ),
    path(
        "examinations/options/",
        ExaminationOptionsView.as_view(),
        name="examination-options",
    ),
    path(
        "examinations/<int:pk>/",
        ExaminationDetailView.as_view(),
        name="examination-detail",
    ),
    path(
        "examinations/user/", ListExaminationsView.as_view(), name="examinations-user"
    ),
]
