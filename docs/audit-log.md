# Audit log

The `audit` app (backend) records changes to chosen models: what changed, who made the change, when and from where. Entries are written in the transaction of the change, so a change that is rolled back leaves no entry. This page is for developers; the app shows the log to staff members only.

## Recording a model

```python
import audit


@audit.audited(exclude=["notes"], related="competition")
class Invitation(models.Model): ...


audit.register(User, exclude=["email"])  # a model of another app
```

- `fields` / `exclude` choose the logged fields. `modified`, `last_login` and fields with `password`, `token` or `secret` in the name are never logged.
- `related` names the parent whose page shows the entry as well (grades, exams and personal addresses name the user, not the referee profile: the user is the page staff members open) (an attribute, dotted for a path, or a function of the instance).
- `m2m` lists many-to-many fields to log (only from the side that declares them).
- `action` classifies a change: `audit.actions.soft_delete` for models with `deleted_at`, `audit.actions.status(archived=..., deleted=...)` for status fields.

Values are stored as JSON, foreign keys as the key plus the object's name. Personal data stays in the log.

## Who and where

The middleware (`audit.middleware.AuditMiddleware`) remembers the request; the user is read when the entry is written, because the API authenticates inside the view. Celery tasks log as the system with source `task` and the task's name, and run in one transaction (`audit.tasks.AtomicTask`, the app's task class), so that a change and its entry are saved together: a request is atomic by `ATOMIC_REQUESTS`, but outside of one Django writes the entry after the change has been committed. For scripts and management commands use `with audit.scope(actor=None, source="system"):` inside `transaction.atomic()`. All entries of one request, task or scope share a `batch_id`.

## Changes that send no signals

`queryset.update()` and `bulk_create()` are not logged. On audited models use `audit.bulk_update(queryset, **changes)`, `audit.bulk_create(Model, objs)` and `audit.bulk_delete(queryset)` instead (`audit.bulk_save(objs, fields)` saves objects changed in memory).

## Immutability

Entries cannot be changed or deleted through the ORM (`ImmutableError`), and the admin shows them read-only. On PostgreSQL a trigger refuses raw `UPDATE` and `DELETE` as well. Two things are allowed: setting `actor` to NULL when a user is deleted, and `audit.purge(...)`.

## Anonymising

`audit.purge(user, referee, ...)` deletes the entries about the objects (and entries that name them as parent) and strips the name from entries they made. Afterwards `audit.record_anonymised(obj, "how")` writes the one entry that stays.

## API

`GET /api/log/`, staff members only, newest first. Filters: `target=app.model:id` (includes children that name it as parent), `type=app.model`, `action`, `source`, `field` (repeat or comma separated), `actor` (user id), `since`, `until`. Paging: `limit` (default 20, at most 100) and `before=<id>`; the answer has `next_before` while older entries exist.

## In the app

`frontend/src/features/AuditLog` has the panel, `<AuditLog target="competition.event:3" types={...} />`. It shows nothing unless the logged-in user is a staff member, stays collapsed, and loads the log only when opened: the last 20 entries, grouped by batch, with "Show older changes" and filters for action, source, kind of object and date. It is on the event page (`competition.event`), the invitation page of a competition (`competition.competition`) and the window to edit a user (`auth.user`). Locations have no page of their own, so their log is only in the admin.
