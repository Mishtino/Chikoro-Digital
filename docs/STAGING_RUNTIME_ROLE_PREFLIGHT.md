# Staging runtime-role preflight

**Purpose:** read-only gate before any proposed FastAPI database-role cutover or hosted staging migration. This document does not create roles, grant privileges, alter policies, or execute migrations.

## Verified staging baseline — 18 December 2026

Project: `ysshhqbemywakuahhazb` (Chikoro Digital Staging), PostgreSQL 17.12.

The live migration ledger contains five entries:

- `20261118061807` — `staging_baseline_schema_from_repo`
- `20261118061814` — `create_profiles_identity_foundation`
- `20261118061818` — `lock_down_public_data_api`
- `20261118061823` — `add_verified_guardian_link_foundation`
- `20261118061827` — `add_guardian_activation_fields`

No candidate financial allocation migration is recorded in staging. The production ledger is different (four canonical identity migrations); never infer staging readiness from production history.

A read-only catalog query found the built-in `postgres` and `service_role` roles have `BYPASSRLS`; `authenticator` is `NOINHERIT`, and `authenticated` is not a login role. No dedicated Chikoro FastAPI runtime login role was identified in the inspected role set. Do not treat `authenticator` or `service_role` as the application role.

RLS is enabled on 20 inspected public tables. Nineteen currently have no policies; `profiles` has one. A fresh role lookup found no `chikoro_app` role, and the recursive membership-path probe therefore returned no rows. RLS enabled without a policy is not proof of exposure by itself: table grants and the actual connecting role must also be evaluated. It is, however, insufficient evidence for a least-privilege API cutover.

## Read-only catalog checks

Run only with a read-only inspection connection. Substitute the exact proposed role name; do not create it as part of this check.

```sql
-- 1. Role flags and login capability.
SELECT rolname, rolcanlogin, rolsuper, rolbypassrls,
       rolinherit, rolcreatedb, rolcreaterole
FROM pg_roles
WHERE rolname IN ('postgres', 'service_role', 'authenticator',
                  'authenticated', 'anon', '<candidate_runtime_role>');

-- 2. Complete direct/transitive membership paths from the candidate.
-- PostgreSQL 16+ exposes per-membership SET and INHERIT options.
-- This walks outward from the candidate, reports every reachable role,
-- and prevents cycles. A row with a privileged reached role is a stop signal.
WITH RECURSIVE role_path AS (
  SELECT r.oid AS root_oid, r.oid AS reached_oid,
         ARRAY[r.oid]::oid[] AS oid_path,
         ARRAY[r.rolname::text] AS name_path,
         true AS can_set_role,
         true AS can_inherit,
         0 AS depth
  FROM pg_roles r
  WHERE r.rolname = '<candidate_runtime_role>'
  UNION ALL
  SELECT rp.root_oid, m.roleid,
         rp.oid_path || m.roleid,
         rp.name_path || granted.rolname::text,
         rp.can_set_role AND m.set_option,
         rp.can_inherit AND m.inherit_option,
         rp.depth + 1
  FROM role_path rp
  JOIN pg_auth_members m ON m.member = rp.reached_oid
  JOIN pg_roles granted ON granted.oid = m.roleid
  WHERE NOT m.roleid = ANY(rp.oid_path)
    AND rp.depth < 32
)
SELECT root.rolname AS candidate_role,
       reached.rolname AS reachable_role,
       rp.name_path AS membership_path,
       rp.depth,
       rp.can_set_role,
       rp.can_inherit,
       reached.rolsuper,
       reached.rolbypassrls,
       reached.rolcreatedb,
       reached.rolcreaterole
FROM role_path rp
JOIN pg_roles root ON root.oid = rp.root_oid
JOIN pg_roles reached ON reached.oid = rp.reached_oid
WHERE rp.depth > 0
ORDER BY rp.depth, rp.name_path;

-- 3. RLS state and policy count for public tables.
SELECT c.relname,
       c.relrowsecurity AS rls_enabled,
       c.relforcerowsecurity AS force_rls,
       count(p.policyname) AS policy_count
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_policies p
  ON p.schemaname = n.nspname AND p.tablename = c.relname
WHERE n.nspname = 'public' AND c.relkind IN ('r','p')
GROUP BY c.relname, c.relrowsecurity, c.relforcerowsecurity
ORDER BY c.relname;

-- 4. Effective table privileges, including inherited and PUBLIC grants.
-- has_table_privilege evaluates the candidate's effective privileges rather
-- than only direct rows in information_schema.role_table_grants.
WITH public_tables AS (
  SELECT c.oid, n.nspname AS schema_name, c.relname AS table_name
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
),
candidate_privileges AS (
  SELECT t.schema_name, t.table_name, p.privilege,
         has_table_privilege(
           '<candidate_runtime_role>',
           t.oid,
           p.privilege
         ) AS effective
  FROM public_tables t
  CROSS JOIN (VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE'),
                     ('TRUNCATE'), ('REFERENCES'), ('TRIGGER')) AS p(privilege)
)
SELECT schema_name, table_name, privilege
FROM candidate_privileges
WHERE effective
ORDER BY table_name, privilege;

-- 5. Effective sequence privileges, including inherited and PUBLIC grants.
SELECT n.nspname AS schema_name, c.relname AS sequence_name,
       p.privilege,
       has_sequence_privilege(
         '<candidate_runtime_role>', c.oid, p.privilege
       ) AS effective
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN (VALUES ('USAGE'), ('SELECT'), ('UPDATE')) AS p(privilege)
WHERE n.nspname = 'public' AND c.relkind = 'S'
  AND has_sequence_privilege(
        '<candidate_runtime_role>', c.oid, p.privilege
      )
ORDER BY c.relname, p.privilege;

-- 6. Explicit PUBLIC table grants are separately visible here.
-- Review these even when the candidate-specific effective checks above pass.
SELECT table_schema, table_name, privilege_type
FROM information_schema.role_table_grants
WHERE grantee = 'PUBLIC' AND table_schema = 'public'
ORDER BY table_name, privilege_type;
```

The recursive membership query is an inventory, not a substitute for reviewing role flags and actual connection identity. It reports both the path's ability to `SET ROLE` and its ability to inherit privileges. The table and sequence checks use PostgreSQL's `has_*_privilege` functions to report effective privileges, including inherited and PUBLIC grants; the final query separately lists explicit PUBLIC table grants. Re-run all checks after any role or grant change and preserve the result in release evidence.

## Mandatory acceptance gates

A proposed FastAPI runtime identity is **not accepted** until all of the following are evidenced:

1. It is a dedicated login role, not `postgres`, `service_role`, `anon`, `authenticated`, or `authenticator`.
2. `rolsuper = false`, `rolbypassrls = false`, `rolcreatedb = false`, and `rolcreaterole = false`.
3. The recursive membership inventory contains no path to a privileged role and no path that permits `SET ROLE` into one. Review both `can_set_role` and `can_inherit`; do not rely only on the candidate's `rolinherit` flag.
4. Schema/table/sequence grants are explicit and limited to the API operations actually required. No broad `PUBLIC` grants.
5. Every accessed tenant table has reviewed policies for the runtime role. Verify both RLS enabled and policy applicability; consider `FORCE ROW LEVEL SECURITY` where table ownership could otherwise bypass policy evaluation.
6. Tenant context is established from a cryptographically verified Supabase subject and server-resolved school membership, inside the transaction. Client-supplied school IDs or role metadata are never authoritative.
7. Integration tests run through the same connection identity and prove School A cannot read or mutate School B data, including joins, aggregates, allocations, receipts and audit rows.
8. Missing, malformed, stale and cross-tenant context fail closed. Connection-pool reuse tests prove context is cleared on commit, rollback and exceptions.
9. Financial migration tests verify populated synthetic fixtures, value preservation, negative ownership cases, and rollback before any hosted execution is proposed.
10. Record the role flags, complete membership paths, grants, policy inventory, migration ledger, test commit and results in the release evidence.

## Stop conditions

Stop the cutover if the connection identity cannot be positively identified, if any privileged membership path exists, if a required table has no applicable policy, if context survives pool reuse, or if financial data/constraint checks differ from the approved rehearsal. Do not compensate by granting `BYPASSRLS` or switching to `service_role`.

**Execution boundary:** this checklist is read-only. Role creation, grants, policy DDL, hosted migrations, credential changes and Render configuration changes require separate review and explicit authorization. Production remains on HOLD.


## Fresh staging grant and policy evidence — 18 December 2026, 19:57 CAT

A second read-only inspection was run directly against project `ysshhqbemywakuahhazb` after the original preflight was committed. The following results are exact catalog observations, not inferred from the Supabase Advisor summary:

| Principal | Direct public-table grants | Tables | Privileges |
|---|---:|---:|---|
| `authenticated` | 1 | 1 | SELECT |
| `service_role` | 140 | 20 | DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE, UPDATE |
| `PUBLIC` | 0 | 0 | none returned |
| `anon` | 0 | 0 | none returned |
| `authenticator` | 0 | 0 | none returned |

The single `authenticated` grant is SELECT on `profiles`. The 140 `service_role` grant rows cover all 20 inspected public tables and include broad write, truncate and trigger privileges. This is consistent with `service_role` being a privileged Supabase API role; it is **not** an acceptable FastAPI runtime identity. Do not infer that Render currently connects as `service_role`: the actual Render database connection identity remains unverified.

The fresh table/policy inventory found 20 RLS-enabled public tables, with one policy total (a SELECT policy on `profiles`) and no policy on the other 19 tables. `relforcerowsecurity` was false on every inspected table. RLS enabled with no policy ordinarily denies access to roles subject to RLS, but table ownership and BYPASSRLS identities can bypass it; verify the actual connection role before drawing an exposure conclusion.

The staging role catalog returned:
- `postgres`: LOGIN, BYPASSRLS, CREATEDB and CREATEROLE.
- `service_role`: NOLOGIN, BYPASSRLS.
- `authenticator`: LOGIN, NOINHERIT, no BYPASSRLS.
- `authenticated` and `anon`: NOLOGIN, no BYPASSRLS.
- `chikoro_app`: absent.

The revised table/policy, role-flag and grant-summary SELECT queries all executed successfully against staging. No role, grant, policy, data, migration or setting was changed.

**Release consequence:** do not route FastAPI through `service_role` or `postgres` as a workaround. Before any staging cutover, separately authorize creation/configuration of a dedicated least-privilege role, define policies for the API's actual access pattern (or explicitly prove the intended server-side isolation model), and test using the exact Render runtime connection identity. Because all inspected tables currently have `FORCE ROW LEVEL SECURITY = false`, ownership-based bypass must also be explicitly excluded.
