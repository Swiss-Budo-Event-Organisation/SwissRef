"""
Which push services the server sends notifications to.

A subscription's endpoint is a URL the browser got from its push service, but
the client sends it, so anyone could name a URL of their own and make the
server send requests to it. Only the hosts of the known push services
(settings.PUSH_ALLOWED_HOSTS) are accepted.
"""

from urllib.parse import urlsplit

from django.conf import settings


def is_allowed(endpoint: str) -> bool:
    """Tell whether the endpoint belongs to one of the allowed push services.

    The URL needs https on the default port, no user name or password, and a
    host that is one of settings.PUSH_ALLOWED_HOSTS, or a subdomain of an entry
    that starts with "*.".

    Args:
        endpoint: The endpoint of the subscription.

    Returns:
        True if the server may send to it.
    """
    try:
        url = urlsplit(endpoint)
        port = url.port
    except ValueError:
        return False
    if url.scheme != "https" or url.username or url.password or port not in (None, 443):
        return False
    host = (url.hostname or "").rstrip(".").lower()
    if not host:
        return False
    for pattern in settings.PUSH_ALLOWED_HOSTS:
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]):
                return True
        elif host == pattern:
            return True
    return False
