# Phase 0 rollback floor

## Minimum safe application version

The minimum safe application rollback target is the first deployed AEGIS-CI
application build that includes the Phase 0 non-destructive claim-generation
implementation. The release artifact or deployment manifest must record that
build's immutable source revision. The current working-tree changes are not an
immutable release identifier until they are committed and released.

Do not roll back to an application build whose
`generate_claims_from_intelligence()` implementation deletes all claims for a
case before regeneration. That implementation can delete both manually created
and generated claims, along with associated assumptions, evidence links,
verification history, and claim versions.

## Database handling

Application-code rollback must leave Alembic revisions 0009, 0010, 0011, and 0012
applied. Never downgrade the database as part of application rollback.
Do not run `alembic downgrade`, restore an older schema, or otherwise downgrade
the database as part of application rollback. These revisions add durable
Phase 0 history and snapshot structures; their downgrade guards intentionally
refuse to proceed when protected Phase 0 data exists.

Keep the prior Phase 0 code artifact available as the rollback target. It
retains non-destructive claim generation and does not rewrite claim statements,
assumptions, review decisions, evidence links, verification history, or
historical intelligence references during generation.

The deployment status of revisions 0009 and 0010 cannot be established from
this repository. Their presence as local migration files does not show whether
they have been deployed elsewhere. Release gate: before deploying revision
0011, operators must inspect each target database's Alembic version and verify
that revision 0010 is applied, and must verify that the shipped artifact
contains the existing non-destructive claim-generation implementation. No
permitted application rollback artifact may contain pre-Phase 0 destructive
claim generation.

Clients that need retry-safe analysis runs, relationship decisions, or guidance
updates should send a UUID `Idempotency-Key` and reuse it for retries. The
header remains optional for compatibility; requests without it do not receive
the persisted retry guarantee.
