# Staging RLS and role baseline — 22 December 2026

This is a read-only release-gate snapshot for the Chikoro Digital staging Supabase project. It is evidence for review, not an authorization to change the database.

## Environment

- PostgreSQL: 17.12
- Project: Chikoro Digital Staging
- Inspection method: Supabase SQL executed inside an explicit `BEGIN READ ONLY` transaction and rolled back.
- No schema, data, grants, policies, roles, or migration history were changed.

## Observed role posture

| Role | LOGIN | SUPERUSER | BYPASSRLS | INHERIT |
|---|---:|---:|---:|---:|
| anon | false | false | false | true |
| authenticated | false | false | false | true |
| service_role | false | false | true | true |
| chikoro_runtime | absent | — | — | — |
| chikoro_login | absent | — | — | — |

The absence of the dedicated runtime and login roles is a release blocker. Do not infer that a service role is an acceptable substitute: `service_role` has `BYPASSRLS`.

## Public relation posture

The catalog query returned 20 ordinary public tables:

- All 20 have RLS enabled.
- None has FORCE ROW LEVEL SECURITY.
- All 20 are owned by `postgres`.
- `anon` has no SELECT privilege on any of the 20 tables.
- `authenticated` has SELECT privilege on `public.profiles` only.
- The remaining 19 tables have no authenticated SELECT privilege.

The profiles table's effective SELECT grant is not itself proof of tenant isolation. The profile policy and all write privileges/policies must be inspected and tested separately. Likewise, no FORCE RLS is not an immediate browser-role bypass while browser roles lack table privileges, but it remains a required defense-in-depth gate before transferring ownership to a restricted runtime role.

## Release gates

1. Provision dedicated non-superuser, NOINHERIT, non-BYPASSRLS login/runtime identities in an isolated staging rehearsal.
2. Prove the login identity cannot inherit elevated memberships and the runtime identity cannot assume privileged roles.
3. Grant only the minimum required table/sequence/function privileges to the runtime identity.
4. Enable and verify FORCE RLS on every runtime-owned tenant table.
5. Run cross-school SELECT/INSERT/UPDATE/DELETE tests under the actual runtime identity, including attempted school reassignment.
6. Verify `public.profiles` SELECT and mutation policies separately.
7. Repeat the audit after each staging migration and preserve the output as release evidence.

## Reproduction query

Run only as a read-only audit. Do not append DDL or grants.

```sql
BEGIN READ ONLY;

SELECT
  c.relname AS table_name,
  c.relkind,
  c.relrowsecurity AS rls_enabled,
  c.relforcerowsecurity AS force_rls,
  pg_get_userbyid(c.relowner) AS owner,
  has_table_privilege('anon', c.oid, 'SELECT') AS anon_select,
  has_table_privilege('authenticated', c.oid, 'SELECT') AS authenticated_select
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
ORDER BY c.relname;

SELECT
  rolname, rolsuper, rolbypassrls, rolinherit, rolcanlogin
FROM pg_roles
WHERE rolname IN (
  'chikoro_runtime', 'chikoro_login',
  'anon', 'authenticated', 'service_role'
)
ORDER BY rolname;

ROLLBACK;
```

## Safety boundary

This document does not authorize role creation, grants, policy changes, FORCE RLS changes, migrations, production changes, or deployments. Production remains on HOLD until the complete release checklist is independently satisfied.
