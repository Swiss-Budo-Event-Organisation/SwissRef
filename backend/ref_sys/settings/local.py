from .base import *  # noqa: F403
from .base import INSTALLED_APPS
from .base import MIDDLEWARE
from .base import REST_FRAMEWORK
from .base import database_config
from .base import env

# Core
# ------------------------------------------------------------------------------
# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env(
    "SECRET_KEY",
    default="p1NRNVKXA8q4FErROMnXUPuZF2s0Qo2co30i3qWmuBLFWkMtp3mmwtDwmlY2yQCs",
)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = True

ALLOWED_HOSTS = ["localhost", "0.0.0.0", "127.0.0.1"]

# Database
# ------------------------------------------------------------------------------
DATABASES = database_config()

# Authentication and passwords
# ------------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = []

# Passkeys over plain http://localhost.
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = True

# Celery
# ------------------------------------------------------------------------------
CELERY_TASK_EAGER_PROPAGATES = True

# django-debug-toolbar
# ------------------------------------------------------------------------------
INSTALLED_APPS += ["debug_toolbar"]

MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]

DEBUG_TOOLBAR_CONFIG = {
    "DISABLE_PANELS": [
        "debug_toolbar.panels.redirects.RedirectsPanel",
        # Disable profiling panel due to an issue with Python 3.12+:
        # https://github.com/jazzband/django-debug-toolbar/issues/1875
        "debug_toolbar.panels.profiling.ProfilingPanel",
    ],
    "SHOW_TEMPLATE_CONTEXT": True,
}

# django-silk (request and SQL profiling, UI at /silk/)
# ------------------------------------------------------------------------------
INSTALLED_APPS += ["silk"]

MIDDLEWARE += ["silk.middleware.SilkyMiddleware"]

# https://django-debug-toolbar.readthedocs.io/en/latest/installation.html#internal-ips
INTERNAL_IPS = ["127.0.0.1", "10.0.2.2"]
if env("USE_DOCKER", default="no") == "yes":
    import socket

    hostname, _, ips = socket.gethostbyname_ex(socket.gethostname())
    INTERNAL_IPS += [".".join([*ip.split(".")[:-1], "1"]) for ip in ips]

# CORS
# ------------------------------------------------------------------------------
# The frontend runs on another port than the API.
CORS_ALLOW_ALL_ORIGINS = True

# REST API
# ------------------------------------------------------------------------------
# The browsable API, for development only. Production answers JSON alone.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": (
        "rest_framework.negotiation.DefaultContentNegotiation"
    ),
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ),
}
