# PostgreSQL audit identity scope — 15 December 2026

**Observed:** 15 December 2026  
**Purpose:** Prevent read-only Supabase management-query identity from being mistaken for the Render API's database runtime identity.

This is an evidence-scope clarification. It does not authorize a role, grant, connection-string, migration, or deployment change.

## What was queried

The Supabase connector executed the following read-only catalog query separately against the confirmed staging and production project refs:

```sql
select current_database() as database_name,
       current_user as current_role,
       r.rolsuper,
       r.rolbypassrls,
       (select count(*) from pg_tables
         where schemaname = 'public') as public_tables,
       (select count(*) from pg_policies
         where schemaname = 'public') as policy_count
from pg_roles r
where r.rolname = current_user;
```

## Observed results

| Environment | Project ref | Query current_user | rolsuper | rolbypassrls | Public tables | Policies |
|---|---|---|---:|---:|---:|---:|
| Staging | `ysshhqbemywakuahhazb` | `postgres` | false | true | 20 | 1 |
| Production | `xivzduvqpuqbecskxaoj` | `postgres` | false | true | 21 | 1 |

The query also returned `current_database() = postgres` for both connections.

## Critical interpretation boundary

These values describe the effective SQL identity used by the Supabase management/SQL connector for these audit queries. They **do not establish the database username used by the Render API service**.

In particular:

- Do not report that Render is running as `postgres` based only on this query.
- Do not treat this connector session as evidence that the application runtime bypasses RLS.
- Do not treat it as evidence that the application runtime is restricted.
- The actual Render `DATABASE_URL` value was not read or exposed during this audit.
- The Render service configuration confirms the service/repository/branch and deployment metadata, but does not identify the database role inside its secret connection string.

A separate, safely controlled runtime-identity verification is required. It should execute a non-mutating `SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user` through the same SQLAlchemy engine/connection configuration used by the running API, without logging or returning the connection URL or password.

## Related verified environment evidence

- Staging migration ledger: five entries, including the staging-only baseline.
- Production migration ledger: four entries.
- Supabase Security Issues: staging returned no warning-or-higher findings; production reports leaked-password protection disabled.
- Render service: `Chikoro-Digital`, repository `Mishtino/Chikoro-Digital`, branch `main`, root `api/`, automatic deploy on commit, PR previews disabled.
- Latest Render deployment record observed: commit `18ee44a066d2f49371d5a16f6b9e75e6c4a0db02`, status `live`, completed 5 November 2026.

The policy count is a catalog observation only. It does not by itself prove which roles can access which tables, whether FORCE RLS is enabled, or whether tenant predicates are correct.

## Next required evidence

1. Use an approved runtime diagnostic that runs through the actual Render API SQLAlchemy engine and emits only the effective role name and boolean privilege flags.
2. Verify that the runtime role is not superuser, does not have BYPASSRLS, does not inherit privileged memberships, and does not own protected tables.
3. Verify effective schema, table, sequence, and function privileges against the reviewed route-to-table access matrix.
4. Rehearse the candidate restricted role and negative cross-school tests on an isolated PostgreSQL 17 database.
5. Do not change Render secrets or the hosted database role until a separately authorized staging cutover plan exists.

## Safety

This record is documentation only. No SQL writes, DDL, role or grant changes, secret reads/changes, hosted migrations, production data changes, or deployments were performed. Production remains on HOLD.
