"""The URLs of the project: the admin, the API and the login (allauth)."""

from allauth.account import views as account_views
from allauth.account.decorators import secure_admin_login
from allauth.mfa.base import views as mfa_views
from django.apps import apps
from django.contrib import admin
from django.urls import include
from django.urls import path

from accounts.login_guard import login
from accounts.other_sessions import end_other_sessions_view
from accounts.other_sessions import sessions_view
from accounts.password_change import change_password

# The admin's own login checks the password only. It sends visitors to
# allauth's login instead (LOGIN_URL), which asks for the second factor and
# applies the rate limits and the bot protection of the app's login.
# https://docs.allauth.org/en/latest/common/admin.html
admin.site.login = secure_admin_login(admin.site.login)

# allauth's server-rendered login, only as far as the admin needs it. It is
# under /admin/, so it is reachable from the same addresses as the admin.
admin_login_urls = [
    path("", account_views.login, name="account_login"),
    path("2fa/", mfa_views.authenticate, name="mfa_authenticate"),
    path("cancel/", account_views.logout, name="account_logout"),
    path("inactive/", account_views.account_inactive, name="account_inactive"),
]

urlpatterns = [
    path("admin/sign-in/", include(admin_login_urls)),
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("api/", include("audit.urls")),
    path("api/", include("worker.urls")),
    path("api/", include("errorlog.urls")),
    path("api/", include("shop.urls")),
    # Login, second factors and tokens (django-allauth, headless). The
    # password change comes first: it also hands out new tokens. So do
    # logging out the other sessions and the login, which is guarded against
    # bots. The list of sessions also says when each was last used.
    path(
        "_allauth/app/v1/account/password/change",
        change_password,
        name="change-password",
    ),
    path("_allauth/app/v1/auth/sessions", sessions_view, name="sessions"),
    path(
        "_allauth/app/v1/auth/sessions/others",
        end_other_sessions_view,
        name="end-other-sessions",
    ),
    path("_allauth/app/v1/auth/login", login, name="login"),
    path("_allauth/", include("allauth.headless.urls")),
]

if apps.is_installed("debug_toolbar"):
    urlpatterns += [path("__debug__/", include("debug_toolbar.urls"))]

if apps.is_installed("silk"):
    urlpatterns += [path("silk/", include("silk.urls", namespace="silk"))]

handler400 = "api.errors.bad_request"
handler403 = "api.errors.permission_denied"
handler404 = "api.errors.not_found"
handler500 = "api.errors.server_error"
