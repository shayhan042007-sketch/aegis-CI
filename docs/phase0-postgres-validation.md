# Phase 0 PostgreSQL validation and runtime role

The Phase 0 integration suite requires an isolated PostgreSQL database. It must
not target a developer, staging, or production database. A release validation
environment must provision a disposable database from an immutable base at
revision `0008_phase9_reports`; the migration job must upgrade it through
`0012_operation_idempotency`, verify the schema, and exercise downgrade refusal after
representative Phase 0 rows have been inserted. A second empty disposable
database should verify the clean upgrade path. Do not use SQLite for these
checks: advisory locks, trigger SQLSTATEs, partial indexes, and PostgreSQL
transaction isolation are PostgreSQL-specific.

The configured database URL must connect directly to PostgreSQL or through a
session-pooling proxy. Transaction-pooling proxies are unsupported for these
session-level advisory locks: backend affinity can end at commit, and a client
disconnect may not promptly release a lock held by a pooled backend. The lock
guard detects backend changes and aborts protected SQL, but it cannot safely
recover a lock leaked inside an incompatible proxy.

The deployment state of local revisions 0009 and 0010 is unknown from source
files. Operators must inspect the Alembic version on every deployment target
before 0011 is released. Do not rewrite revisions 0009 or 0010 to compensate
for unknown deployment history.

## Runtime database role check

The application role name and grants are deployment configuration and are not
declared in this repository. Run the following checks while connected as the
actual application runtime role in the isolated validation database:

```sql
SELECT current_user;
SELECT
  has_table_privilege(current_user, 'intel_relationship_review_history', 'SELECT') AS relationship_history_select,
  has_table_privilege(current_user, 'intel_relationship_review_history', 'INSERT') AS relationship_history_insert,
  has_table_privilege(current_user, 'intel_relationship_review_history', 'UPDATE') AS relationship_history_update,
  has_table_privilege(current_user, 'intel_relationship_review_history', 'DELETE') AS relationship_history_delete,
  has_table_privilege(current_user, 'intel_relationship_review_history', 'TRUNCATE') AS relationship_history_truncate;
```

Repeat for `intel_guidance_status_history`,
`claim_intelligence_reference_history`, and `claim_staleness_history`.
Expected history-table access is SELECT and INSERT; UPDATE, DELETE, and
TRUNCATE should be false. Migrations revoke mutation privileges from PUBLIC
and install database triggers. Operators must grant only the required SELECT
and INSERT privileges to the runtime role. Do not grant ownership or elevated
roles to the runtime account. Trigger protection cannot constrain a PostgreSQL
superuser, table owner capable of disabling triggers, or a privileged role
that bypasses normal protections.

The PostgreSQL suite should also connect as that runtime role and verify that
an append succeeds and each mutation attempt fails with SQLSTATE `P0001`.
These checks are release gates and have not been run as part of this change.
