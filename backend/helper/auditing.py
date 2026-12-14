"""
What the audit log records of locations and addresses (#145).

An address shows on the page of the user who lives there (their personal
address), otherwise on the location that uses it. Addresses are deleted only
once nothing uses them, and their log goes with them: that is how the
personal address of an anonymised referee leaves the log (see
accounts.deletion).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth.models import User

import audit

if TYPE_CHECKING:
    from helper.models import Address
    from helper.models import Location


def address_parent(address: Address) -> User | Location | None:
    """The user who lives at the address, else a location that uses it."""
    referee = address.domiciled.select_related("user").first()
    return referee.user if referee is not None else address.location_set.first()


def register() -> None:
    """Register the models of helper with the audit log."""
    from helper.models import Address
    from helper.models import Location

    audit.register(Address, related=address_parent, purge_on_delete=True)
    audit.register(Location)
