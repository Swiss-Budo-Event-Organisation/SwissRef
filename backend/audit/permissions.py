"""
Who may open the operations pages: the audit log, the error log and the
background jobs. Each takes a permission, which the system administrators' group holds
and superusers have; being a staff member alone grants none of them.
"""

VIEW_LOG = "audit.view_logentry"
VIEW_ERRORS = "errorlog.view_errorlog"
CHANGE_ERRORS = "errorlog.change_errorlog"
MANAGE_TASKS = "errorlog.manage_tasks"
