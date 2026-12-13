"""
On PostgreSQL, the database itself refuses to change or delete log entries.

Allowed: setting `actor` to NULL when the user is deleted (nothing else
changes), and anything while `audit.allow_purge` is on, which only
`audit.purge` sets, for the length of its transaction. TRUNCATE (used to
reset the test database) is not a row operation and is not blocked.
"""

from django.db import migrations

CREATE = """
CREATE FUNCTION audit_logentry_immutable() RETURNS trigger AS $$
BEGIN
    IF current_setting('audit.allow_purge', true) = 'on' THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE'
       AND NEW.actor_id IS NULL
       AND (to_jsonb(NEW) - 'actor_id') = (to_jsonb(OLD) - 'actor_id') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Log entries cannot be changed or deleted.';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_logentry_immutable
BEFORE UPDATE OR DELETE ON audit_logentry
FOR EACH ROW EXECUTE FUNCTION audit_logentry_immutable();
"""

DROP = """
DROP TRIGGER IF EXISTS audit_logentry_immutable ON audit_logentry;
DROP FUNCTION IF EXISTS audit_logentry_immutable();
"""


def create(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(CREATE)


def drop(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(DROP)


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunPython(create, drop)]
