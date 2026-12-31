import os
from pathlib import Path

import environ
from celery.schedules import crontab
from corsheaders.defaults import default_headers

# Shared settings. SECRET_KEY and DATABASES are set per environment in
# local.py, test.py and production.py.

# Paths and environment
# ------------------------------------------------------------------------------
# Build paths inside the project like this: BASE_DIR / 'subdir'.
# settings/base.py -> settings/ -> ref_sys/ -> backend/
BASE_DIR = Path(__file__).resolve(strict=True).parent.parent.parent

env = environ.Env()
env.read_env(str(BASE_DIR / env.str("ENV_PATH", ".env")))

# Core
# ------------------------------------------------------------------------------
# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default="127.0.0.1")

ROOT_URLCONF = "ref_sys.urls"

WSGI_APPLICATION = "ref_sys.wsgi.application"

# Where the React app runs, for links in e-mails.
FRONTEND_URL = env.str("FRONTEND_URL", default="http://localhost:8080").rstrip("/")

# Operator of this installation (see api.legal)
# Who runs the shop, if not the operator above (see shop.operator). Empty
# values are left out.
SHOP_ORGANISATION_NAME = env.str("SHOP_ORGANISATION_NAME", default="").strip()
# Lines are separated by \n.
SHOP_ORGANISATION_ADDRESS = (
    env.str("SHOP_ORGANISATION_ADDRESS", default="").replace("\\n", "\n").strip()
)
SHOP_ORGANISATION_EMAIL = env.str("SHOP_ORGANISATION_EMAIL", default="").strip()
SHOP_ORGANISATION_PHONE = env.str("SHOP_ORGANISATION_PHONE", default="").strip()
SHOP_ORGANISATION_WEBSITE = env.str("SHOP_ORGANISATION_WEBSITE", default="").strip()
SHOP_ORGANISATION_UID = env.str("SHOP_ORGANISATION_UID", default="").strip()

# Invoicing tool of the shop (see shop.cycle_invoice). Without both, nothing is
# passed on to it.
CYCLE_INVOICE_USERNAME = env.str("CYCLE_INVOICE_USERNAME", default="").strip()
CYCLE_INVOICE_PASSWORD = env.str("CYCLE_INVOICE_PASSWORD", default="")
CYCLE_INVOICE_URL = env.str("CYCLE_INVOICE_URL", default="https://inv.sbeo.ch")
# Confirm and send invoices without the shop approving each one.
CYCLE_INVOICE_AUTOMATIC = env.bool("CYCLE_INVOICE_AUTOMATIC", default=False)

# ------------------------------------------------------------------------------
# Shown on the imprint and privacy page. Empty values are shown as not provided.
ORGANISATION_NAME = env.str("ORGANISATION_NAME", default="").strip()
# Lines are separated by \n.
ORGANISATION_ADDRESS = (
    env.str("ORGANISATION_ADDRESS", default="").replace("\\n", "\n").strip()
)
ORGANISATION_EMAIL = env.str("ORGANISATION_EMAIL", default="").strip()
# Where the data is stored, e.g. a country.
DATA_LOCATION = env.str("DATA_LOCATION", default="").strip()
# Who runs a changed version has to offer its source to its users (AGPL-3.0,
# section 13).
SOURCE_CODE_URL = env.str(
    "SOURCE_CODE_URL",
    default="https://github.com/Swiss-Budo-Event-Organisation/SwissRef",
).strip()

# Applications, middleware and templates
# ------------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_celery_results",
    "django_celery_beat",
    "api",
    "accounts",
    "referee",
    "competition",
    "helper",
    "push",
    "calendars",
    "audit",
    "errorlog",
    "shop",
    "worker",
    "rest_framework",
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "allauth.headless",
    # Keeps a record of each login's session, so that a user can log out
    # their other sessions (accounts.other_sessions).
    "allauth.usersessions",
    # Without allauth.socialaccount: no login with other providers.
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    # Keeps the refresh token in an HttpOnly cookie.
    "accounts.refresh_cookie.RefreshTokenCookieMiddleware",
    # Remembers the request, for who made a change (the audit log).
    "audit.middleware.AuditMiddleware",
    # Records unexpected errors for staff and answers the API generically.
    "errorlog.middleware.ErrorLogMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Database
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/5.1/ref/settings/#databases


def database_config() -> dict[str, object]:
    """DATABASE_URL if set, otherwise the POSTGRES_* variables."""
    database: dict[str, object]
    if os.getenv("DATABASE_URL"):
        database = env.db("DATABASE_URL")
    else:
        database = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env.str("POSTGRES_DB"),
            "USER": env.str("POSTGRES_USER"),
            "PASSWORD": env.str("POSTGRES_PASSWORD"),
            "HOST": env.str("POSTGRES_HOST", default="postgres"),
            "PORT": env.str("POSTGRES_PORT", default="5432"),
        }
    database["ATOMIC_REQUESTS"] = True
    return {"default": database}


# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Authentication and passwords
# ------------------------------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    # Permissions on events and competitions from the groups of their
    # categories.
    "competition.backends.CategoryPermissionBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

PASSWORD_HASHERS = [
    # https://docs.djangoproject.com/en/dev/topics/auth/passwords/#using-argon2-with-django
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation."
        "UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# django-allauth: accounts
# ------------------------------------------------------------------------------
# Headless only: the React app talks to the "app" client under
# /_allauth/app/v1/. It logs in with X-Session-Token and gets a pair of JWTs
# once the user is fully authenticated, i.e. after the second factor.
# https://docs.allauth.org/en/latest/headless/

# Users sign in with their username. Registration and e-mail confirmation
# stay in the accounts app (approval by staff), so allauth's signup is off
# (accounts.adapter.AccountAdapter) and it does not verify addresses.
ACCOUNT_LOGIN_METHODS = {"username"}
ACCOUNT_SIGNUP_FIELDS = ["username*", "email", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = False
# Users who forgot their password request a link by e-mail
# (accounts/templates/account/email/password_reset_key_*). Its subject has no
# prefix, like the other e-mails.
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
# The link works for 24 hours, like the other links to set a password
# (accounts.tokens.PASSWORD_MAX_AGE).
PASSWORD_RESET_TIMEOUT = 24 * 60 * 60
# An unknown address gets no e-mail: allauth would send it a sign-up link,
# which needs a frontend URL that does not exist (sign-up is by registration
# and approval), and the request would fail for unknown addresses only. All
# addresses get the same answer.
ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False
# allauth's built-in rate limits (login, failed logins, MFA codes) stay on.

# The admin signs in through allauth's server-rendered login and second
# factor (see ref_sys.urls), with the bot protection of the app's login.
LOGIN_URL = "account_login"
# The admin's login lasts 24 hours. App logins keep their sessions as long as
# their refresh tokens (accounts.token_strategy).
SESSION_COOKIE_AGE = 24 * 60 * 60
LOGIN_REDIRECT_URL = "admin:index"
ACCOUNT_FORMS = {"login": "accounts.forms.AdminLoginForm"}

# django-allauth: headless API and JWTs
# ------------------------------------------------------------------------------
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ("app",)
# The OpenAPI specification of every endpoint at /_allauth/openapi.html.
HEADLESS_SERVE_SPECIFICATION = DEBUG

# allauth's JWTs, with the server-side session kept as long as the refresh
# token (accounts.token_strategy).
HEADLESS_TOKEN_STRATEGY = "accounts.token_strategy.JWTTokenStrategy"
# RS256 with a PEM private key from the environment. Without one, HS256
# signs with SECRET_KEY, which is fine for development and tests only;
# production requires the key. In .env files the line breaks of the PEM
# may be written as \n.
JWT_PRIVATE_KEY = env.str("JWT_PRIVATE_KEY", default="").replace("\\n", "\n")
HEADLESS_JWT_ALGORITHM = "RS256" if JWT_PRIVATE_KEY else "HS256"
HEADLESS_JWT_PRIVATE_KEY = JWT_PRIVATE_KEY
HEADLESS_JWT_ACCESS_TOKEN_EXPIRES_IN = 5 * 60
# A refresh token is rotated on every use, and each new one is valid for 30
# days. So a login lasts until it has not been used for 30 days.
HEADLESS_JWT_REFRESH_TOKEN_EXPIRES_IN = 30 * 24 * 60 * 60
# Tokens are checked against the server-side session, so logging out
# revokes them at once.
HEADLESS_JWT_STATEFUL_VALIDATION_ENABLED = True
# The refresh token is not in the response body but in an HttpOnly cookie
# (accounts.refresh_cookie). Browsers only keep Secure cookies from https
# origins, localhost aside in some, so it is Secure in production only.
REFRESH_TOKEN_COOKIE_SECURE = False

# django-allauth: second factors
# ------------------------------------------------------------------------------
# Authenticator apps, passkeys and security keys, recovery codes. All are
# optional for now.
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_TOTP_ISSUER = "SwissRef"
# allauth only lets users with a verified address add a factor. Addresses
# are confirmed by the accounts app instead, which allauth does not know of.
MFA_ALLOW_UNVERIFIED_EMAIL = True
MFA_ADAPTER = "accounts.adapter.MFAAdapter"
# Passkeys and security keys only from https origins. The local and test
# settings allow plain http; `check --deploy` rejects that.
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = False
# The domain passkeys are bound to. Empty: the host of each request, which is
# fine for development only.
MFA_WEBAUTHN_RP_ID = ""
# Fernet keys that encrypt TOTP secrets and recovery code seeds, newest
# first. Empty: a key derived from SECRET_KEY (development and tests).
MFA_ENCRYPTION_KEYS: list[str] = []

# REST API and CORS
# ------------------------------------------------------------------------------
REST_FRAMEWORK = {
    # The access tokens django-allauth hands out after login (see above).
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "allauth.headless.contrib.rest_framework.authentication.JWTTokenAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    # JSON only: no browsable API with its HTML pages (local.py adds it).
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    # An Accept header asking for HTML does not change the answer.
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "api.errors.JsonOnlyNegotiation",
    # OPTIONS is refused: it would describe the fields of the serializers.
    "DEFAULT_METADATA_CLASS": None,
    # Errors never carry more than a generic message (api.errors).
    "EXCEPTION_HANDLER": "api.errors.exception_handler",
}

# Error pages of the API are JSON (api.errors); the admin keeps Django's.
CSRF_FAILURE_VIEW = "api.errors.csrf_failure"

# How often one address may register (see accounts.views.RegisterView).
REGISTRATION_THROTTLE_RATE = "5/hour"
# How often one address may fetch form tokens and challenges.
FORM_GUARD_THROTTLE_RATE = "60/hour"
# How often one address may fetch calendar feeds (see calendars.views).
CALENDAR_FEED_THROTTLE_RATE = "120/hour"

# Bot protection of registration and login (see accounts.guard)
# ------------------------------------------------------------------------------
# A form sent sooner than this after it opened was not filled in by a person;
# one older than the maximum age has to be reloaded.
FORM_GUARD_MIN_SECONDS = 2
FORM_GUARD_MAX_AGE = 2 * 60 * 60
# Signs the ALTCHA challenges. Without one, a key derived from SECRET_KEY,
# which is fine for development and tests; production requires it.
ALTCHA_HMAC_KEY = env.str("ALTCHA_HMAC_KEY", default="")
# PBKDF2 iterations per attempt: about 256 attempts take well under a second.
ALTCHA_COST = 2000
# Failed logins from one address or for one username, within 15 minutes,
# after which the login also needs a solved challenge.
LOGIN_CHALLENGE_AFTER = 3

# Off unless a settings module turns it on (local and test do): with
# credentials, any website could otherwise call the API as the logged-in user
# in a deployment that starts without the production settings.
CORS_ALLOW_ALL_ORIGINS = False
# The app sends the refresh token cookie to tokens/refresh (see
# accounts.refresh_cookie), also from another origin than the API's.
CORS_ALLOW_CREDENTIALS = True
# allauth's app client sends the session token during login.
CORS_ALLOW_HEADERS = (*default_headers, "x-session-token")
# The app reads the file name of downloads from this header; without it the
# browser hides it from cross-origin requests and the app falls back to a
# generic name such as expenses.pdf.
CORS_EXPOSE_HEADERS = ["Content-Disposition"]

# E-mail
# ------------------------------------------------------------------------------
# EMAIL is a URL such as consolemail:// or smtp+tls://user:pass@host:587.
# env.email() returns EMAIL_BACKEND, EMAIL_HOST, ... which are set here.
EMAIL_CONFIG = env.email("EMAIL", default="consolemail://")
vars().update(EMAIL_CONFIG)

# Push notifications (see push.notify)
# ------------------------------------------------------------------------------
# The key pair (VAPID) the push services know the server by, and a contact
# for them (mailto: or https: URL). Push notifications are off while any of
# them is empty. `manage.py vapid_keys` generates a key pair.
VAPID_PUBLIC_KEY = env.str("VAPID_PUBLIC_KEY", default="")
VAPID_PRIVATE_KEY = env.str("VAPID_PRIVATE_KEY", default="")
VAPID_SUBJECT = env.str("VAPID_SUBJECT", default="")
# The hosts of the push services that subscriptions may name (see
# push.endpoints); "*." stands for any subdomain. Chrome and Edge (FCM),
# Firefox, Safari and Windows.
PUSH_ALLOWED_HOSTS = [
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "*.push.services.mozilla.com",
    "web.push.apple.com",
    "*.push.apple.com",
    "*.notify.windows.com",
]

# Celery
# ------------------------------------------------------------------------------
CELERY_BROKER_URL = env.str("CELERY_BROKER_URL", default="redis://valkey:6379/0")
CELERY_RESULT_BACKEND = "django-db"
CELERY_RESULT_EXTENDED = True
CELERY_TIMEZONE = "Europe/Zurich"
# A task that hangs, e.g. on an unreachable mail server, does not hold a
# worker for ever.
CELERY_TASK_SOFT_TIME_LIMIT = 540
CELERY_TASK_TIME_LIMIT = 600
# The database scheduler of django_celery_beat picks these up.
CELERY_BEAT_SCHEDULE = {
    "pending-accounts-daily-digest": {
        "task": "accounts.tasks.send_pending_digest",
        "schedule": crontab(hour=7, minute=0),
        "args": ["daily"],
    },
    "pending-accounts-weekly-digest": {
        "task": "accounts.tasks.send_pending_digest",
        "schedule": crontab(hour=7, minute=0, day_of_week="mon"),
        "args": ["weekly"],
    },
    "delete-expired-registrations": {
        "task": "accounts.tasks.delete_expired_registrations",
        "schedule": crontab(hour=3, minute=0),
    },
    "delete-expired-email-changes": {
        "task": "accounts.tasks.delete_expired_email_changes",
        "schedule": crontab(hour=3, minute=10),
    },
    "clear-expired-sessions": {
        "task": "accounts.tasks.clear_expired_sessions",
        "schedule": crontab(hour=3, minute=15),
    },
    "anonymise-deleted-accounts": {
        "task": "accounts.tasks.anonymise_deleted_accounts",
        # Monthly: early on the first of the month.
        "schedule": crontab(hour=3, minute=30, day_of_month=1),
    },
    "prune-deleted": {
        "task": "competition.tasks.prune_deleted",
        # Monthly, after the accounts are anonymised.
        "schedule": crontab(hour=3, minute=40, day_of_month=1),
    },
    "rebuild-calendar-feeds": {
        "task": "calendars.tasks.rebuild_changed_feeds",
        "schedule": crontab(hour=3, minute=20),
    },
    "remind-open-attendance": {
        "task": "push.tasks.remind_open_attendance",
        "schedule": crontab(hour=9, minute=0),
    },
    "remind-due-invitations": {
        "task": "push.tasks.remind_due_invitations",
        "schedule": crontab(hour=8, minute=0),
    },
    # In batches from 8 to 10 o'clock, not all at once (push.notify).
    "notify-weekly-invitations": {
        "task": "push.tasks.notify_weekly_invitations",
        "schedule": crontab(minute="*/10", hour="8-9", day_of_week="mon"),
    },
    "archive-past-events": {
        "task": "competition.tasks.archive_past_events",
        # Weekly is enough: early on Tuesday morning.
        "schedule": crontab(hour=3, minute=20, day_of_week="tue"),
    },
}

# Internationalization
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/5.1/topics/i18n/
# English is the default; the frontend sends the language the user picked in
# Accept-Language ("en", "de" or "fr"), and LocaleMiddleware answers in the
# variant below. The variants bring the British and Swiss date formats (the
# frontend uses the same ones); the texts come from the "de" and "fr"
# catalogues in LOCALE_PATHS.
LANGUAGE_CODE = "en-gb"

LANGUAGES = [
    ("en-gb", "English"),
    ("de-ch", "Deutsch"),
    ("fr-ch", "Français"),
]

LOCALE_PATHS = [BASE_DIR / "locale"]

# A canonical IANA name: legacy aliases such as "CET" are missing from
# newer Linux tzdata (e.g. Ubuntu 26.04), and Django rejects them there.
TIME_ZONE = "Europe/Zurich"

USE_I18N = True

USE_TZ = True

DATE_FORMAT = "%d/%b/%Y"

DATE_INPUT_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d/%m/%y",
    "%d-%m-%Y",
    "%d-%m-%y",
    "%d %b &Y",
    "%d %B %Y",
    "%B %d %Y",
]

# Static and media files
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/5.1/howto/static-files/
STATIC_ROOT = str(BASE_DIR / "staticfiles")
# https://docs.djangoproject.com/en/dev/ref/settings/#static-url
STATIC_URL = "/static/"
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#std:setting-STATICFILES_DIRS
STATICFILES_DIRS = [d for d in [BASE_DIR / "static"] if d.is_dir()]
# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#staticfiles-finders
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# https://docs.djangoproject.com/en/dev/ref/settings/#media-root
MEDIA_ROOT = str(BASE_DIR / "media")
# https://docs.djangoproject.com/en/dev/ref/settings/#media-url
MEDIA_URL = "/media/"
