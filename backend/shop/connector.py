"""
The connection to an invoicing tool. Without one, which is the case until a
connector is configured, invoices are made by hand (see shop.invoicing).
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from typing import Protocol

if TYPE_CHECKING:
    from shop.models import Invoice


class Unreachable(Exception):
    """The tool could not be reached; trying again later can help."""


class Refused(Exception):
    """The tool did not accept the invoice; a person has to look at it."""


class Connector(Protocol):
    """What the shop needs of an invoicing tool."""

    def send(self, invoice: Invoice) -> str:
        """Make and send the invoice of an order.

        Sending the same order again must not make a second invoice, as a try
        whose answer was lost is repeated.

        Args:
            invoice: The invoice, with its `total`, order, user and lines.

        Returns:
            The number of the invoice in the tool.

        Raises:
            Unreachable: If it is worth trying again.
            Refused: If it is not.
        """


def connector() -> Connector | None:
    """Give the configured connection, or None without one."""
    return None
