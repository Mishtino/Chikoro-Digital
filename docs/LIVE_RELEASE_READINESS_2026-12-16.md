# Live release-readiness evidence — 16 December 2026

**Purpose:** record a read-only snapshot of the connected GitHub, Supabase, Render and Vercel state. This is evidence, not deployment authorization.

## GitHub

- PR #2 remains open and draft; head `work/migration-and-financial-hardening-20261105`, commit `37abbbcfc4c13d0136d68c373c357fb91d2a4337`, base `main`.
- PR #3 remains open and draft; head `work/virtual-classroom-design-20261110`, commit `25fc141629e5bca2ec9e4b7f17607c5d231eea21`, base is the financial-hardening branch.
- PR #171 remains open and draft; its proposed same-school student composite foreign keys are not merged.
- PR #172 remains open and draft; its finance API rehearsal fixture correction is not merged.
- PR #173 remains open and draft; its CI API job failed during container initialization before checkout, dependency installation, tests or database rehearsals. Both frontend builds passed. This is an infrastructure failure, not a test failure.
- PR #174 remains open and draft; its production role/grant audit documentation has a successful API workflow run: https://github.com/Mishtino/Chikoro-Digital/actions/runs/49926283707.
- PR #2 and #3 have no submitted reviews in the current review query. Their Vercel comments are deployment status comments, not code reviews.
- PR #172 head `2343cda96969ea9241339adf3d1382c5c8307ba7` has a completed successful Actions run: https://github.com/Mishtino/Chikoro-Digital/actions/runs/49879092468. API tests, identity PostgreSQL rehearsal, financial PostgreSQL 17 rehearsal, finance API/RLS rehearsal, tenant-context/RLS rehearsal, and both frontend builds passed.

## Supabase environments

The connected projects are explicitly identified; do not treat production as staging:

| Environment | Project ref | PostgreSQL | Applied migration count |
|---|---|---:|---:|
| Staging | `ysshhqbemywakuahhazb` | 17.12 | 5 |
| Production | `xivzduvqpuqbecskxaoj` | 17.11 | 4 |

A direct, read-only catalog query on 17 December 2026 returned:

| Financial table | Staging | Production |
|---|---|---|
| `invoices` | RLS enabled, 0 policies | RLS enabled, 0 policies |
| `payments` | RLS enabled, 0 policies | RLS enabled, 0 policies |
| `payment_allocations` | RLS enabled, 0 policies | RLS enabled, 0 policies |
| `invoice_lines` | RLS enabled, 0 policies | RLS enabled, 0 policies |
| `students` | RLS enabled, 0 policies | RLS enabled, 0 policies |
| `paynow_attempts` | absent | RLS enabled, 0 policies |

The migration ledgers differ: staging has `20261118061807_staging_baseline_schema_from_repo` in addition to the four identity/guardian migrations recorded in production. Do not manually insert migration-history rows or infer that ledger parity exists.

### Production database role and grants audit — 17 December 2026

Read-only queries against `pg_roles`, `pg_auth_members`, `information_schema.role_table_grants` and `pg_class` returned:

- `service_role`: `rolbypassrls = true`, not superuser, no additional role memberships in the returned membership query.
- `postgres`: `rolbypassrls = true`, `rolcreaterole = true`, `rolcreatedb = true), with multiple elevated memberships.
- The owner of the inspected financial tables (`invoices`, `payments`, `payment_allocations`, `invoice_lines`, `paynow_attempts`, `students`) is `postgres`.
- `service_role` has DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE and UPDATE privileges on each of those six production financial/learner tables.
- The `anon` and `authenticated` roles have no direct table grants on those six tables in the returned grant inventory.

**Interpretation:** RLS enabled with zero policies is default-deny for ordinary roles, but it is not a tenant boundary for `service_role` or `postgres`, because both bypass RLS. The broad service-role grants include TRUNCATE and must not be treated as least privilege.

**Important limitation:** this audit does not identify the credential or database role actually used by the live Render process. Render environment-variable values were not read. The application runtime identity must be established through a safe, non-secret runtime diagnostic or deployment configuration review before claiming that a dedicated non-BYPASSRLS role is in use. Do not print credentials or change runtime credentials as part of this audit.

### Application wiring finding — 17 December 2026

The inspected feature-branch source `api/app/database.py` creates the normal application engine from `settings.database_url` and exposes a plain SQLAlchemy `SessionLocal`. It does not configure `TenantContextSession` as the application session class.

The inspected `api/app/tenant_context.py` explicitly describes itself as an opt-in staging foundation and says it is not wired into the production Session factory. The CI rehearsal `scripts/rehearse_tenant_context.py` creates a synthetic NOLOGIN/NOBYPASSRLS role and temporary schema on guarded loopback PostgreSQL; it proves session-context mechanics in that synthetic environment only.

**Release implication:** the successful tenant-context rehearsal does not prove that live FastAPI requests set transaction-local tenant context or execute under a non-bypass role. Do not describe production financial RLS tenant isolation as enforced until the application Session factory, runtime database identity, role grants, and connection-pool transaction boundaries are integrated and verified together. This is a release blocker, not authorization to wire it into production without a reviewed change.

The Paynow table and migration-ledger differences remain blockers for the financial staging rehearsal. The candidate migration must be reviewed against the live production definition and repository migration history before staging application. This snapshot does not authorize applying it.

## Render production API

The live service record for `Chikoro-Digital` is:

- Service ID: `srv-dbifhi49v7es739svs7g`
- Repository: `Mishtino/Chikoro-Digital`
- Branch: `main`
- Root directory: `api/`
- Auto-deploy: enabled on commit
- Health path: `/health`
- Network allowlist: `0.0.0.0/0`
- Preview services: off

Because Render auto-deploys from `main`, do not push unapproved work to `main`. The unrestricted network allowlist remains a hardening item. No Render settings or deployment were changed during this audit.

## Vercel

Vercel's latest deployment records show READY previews for PR #172 commit `2343cda96969ea9241339adf3d1382c5c8307ba7`, PR #173 documentation commit `2d122823c1fe9af970689205f3796604e44fe803`, and PR #174 audit commit `7b596a6c2e8146986781971424499925b98923ee` in both school and admin projects. These records have no production target and must not be described as production releases.

## Required next actions

1. Complete review of the production `paynow_attempts` definition and reconcile the staging baseline migration without fabricating ledger rows.
2. Rehearse the proposed financial migration against a disposable PostgreSQL 17 database, including preflight failures, idempotency and rollback.
3. Establish which database role the Render API actually uses without exposing credentials; verify `BYPASSRLS = false`, no elevated role membership, and least-privilege grants for that runtime.
4. Integrate verified tenant context into the actual application Session lifecycle only after a dedicated non-bypass role and transaction-local context design are reviewed; test connection-pool reuse, commit/rollback boundaries and negative cross-school reads/writes.
5. Restrict Render network access through a separately reviewed settings change.
6. Resolve the production leaked-password-protection finding through a reviewed Auth configuration change.
7. Complete classroom provider authentication and join-token/callback security before classroom release.

## Safety decision

**Production remains HOLD.** This snapshot records observations only. No hosted migration, DDL, grant, role, Auth setting, production data, Render setting, merge, or production deployment was changed.
