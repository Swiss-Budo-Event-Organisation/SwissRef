"""
Who runs the shop. It may be another organisation than the operator of the
installation; its details are set in the environment (see
ref_sys.settings.base).
"""

from django.conf import settings

FIELDS = ("name", "address", "email", "phone", "website", "uid")


def shop_organisation() -> dict[str, str] | None:
    """Give the shop's own organisation.

    Returns:
        Its details, empty where not set, or None if none is set.
    """
    details = {
        field: getattr(settings, f"SHOP_ORGANISATION_{field.upper()}")
        for field in FIELDS
    }
    return details if any(details.values()) else None
