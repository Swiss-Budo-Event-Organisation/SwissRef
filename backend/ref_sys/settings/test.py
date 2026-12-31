"""
Settings for the test suite: fast, self-contained and with no outside services.

`manage.py test` selects this module automatically.
"""

from .base import *  # noqa: F403
from .base import PUSH_ALLOWED_HOSTS
from .base import env

# Core
# ------------------------------------------------------------------------------
SECRET_KEY = "test-only-insecure-secret-key-not-for-real-use"

DEBUG = False

ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

FRONTEND_URL = "http://frontend.test"

# Database
# ------------------------------------------------------------------------------
# SQLite test databases are created in memory, so no Postgres is needed.
# To run the tests on Postgres instead, as CI also does, set TEST_DATABASE_URL,
# e.g. postgres://postgres:postgres@localhost:5432/postgres; Django creates
# and drops a separate test_<name> database. DATABASE_URL is ignored here, so
# the tests in the local containers still use SQLite.
DATABASES = {"default": env.db("TEST_DATABASE_URL", default="sqlite://:memory:")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

# Invoicing
# ------------------------------------------------------------------------------
# Never the real one, whatever the environment says.
CYCLE_INVOICE_USERNAME = ""
CYCLE_INVOICE_PASSWORD = ""
CYCLE_INVOICE_URL = "http://invoice.test"
CYCLE_INVOICE_AUTOMATIC = False

# Authentication and passwords
# ------------------------------------------------------------------------------
# Argon2 is deliberately slow; MD5 keeps user-heavy tests fast.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Passkeys over plain http in tests, as in development.
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = True

# CORS
# ------------------------------------------------------------------------------
# The tests of the CORS middleware (ref_sys.tests.test_middleware).
CORS_ALLOW_ALL_ORIGINS = True

# REST API
# ------------------------------------------------------------------------------
REGISTRATION_THROTTLE_RATE = None
FORM_GUARD_THROTTLE_RATE = None
CALENDAR_FEED_THROTTLE_RATE = None

# Bot protection
# ------------------------------------------------------------------------------
# Cheap challenges, so the tests can solve them quickly.
ALTCHA_COST = 1

# E-mail
# ------------------------------------------------------------------------------
# Mails go to django.core.mail.outbox instead of the console or SMTP.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Celery
# ------------------------------------------------------------------------------
# Run Celery tasks in-process and without a broker.
CELERY_BROKER_URL = "memory://"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Push notifications
# ------------------------------------------------------------------------------
# The push service the tests subscribe to.
PUSH_ALLOWED_HOSTS = [*PUSH_ALLOWED_HOSTS, "push.example.com"]

# Storage
# ------------------------------------------------------------------------------
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
