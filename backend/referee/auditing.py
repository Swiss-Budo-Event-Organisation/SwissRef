"""
What the audit log records of examinations (#146).

An examination shows on the page of its candidate (their user). Deleting one
only marks it deleted, and restoring it clears that; the log shows both as
such.
"""

import audit
from audit import actions


def register() -> None:
    """Register the models of referee with the audit log."""
    from referee.models import Examination

    audit.register(Examination, related="candidate.user", action=actions.soft_delete)
