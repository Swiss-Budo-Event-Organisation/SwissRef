"""
What the audit log records of examinations (#146).

An examination shows on the page of its candidate. Deleting one only marks it
deleted, and restoring it clears that; the log shows both as such.
"""

import audit
from audit import actions


def register() -> None:
    from referee.models import Examination

    audit.register(Examination, related="candidate", action=actions.soft_delete)
