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

RLS is enabled on 20 inspected public tables. Nineteen currently have no policies; `profiles` has one. RLS enabled without a policy is not proof of exposure by itself: table grants and the actual connecting role must also be evaluated. It is, however, insufficient evidence for a least-privilege API cutover.

## Read-only catalog checks

Run only with a read-only inspection connection. Substitute the exact proposed role name; do not create it as part of this check.

```sql
-- 1. Role flags and login capability.
SELECT rolname, rolcanlogin, rolsuper, rolbypassrls,
       rolinherit, rolcreatedb, rolcreaterole
FROM pg_roles
WHERE rolname IN ('postgres', 'service_role', 'authenticator',
                  'authenticated', 'anon', '<candidate_runtime_role>');

-- 2. Direct and inherited membership paths for the candidate.
SELECT member.rolname AS member_role,
       granted.rolname AS granted_role,
       m.admin_option, m.set_option, m.inherit_option
FROM pg_auth_members m
JOIN pg_roles member ON member.oid = m.member
JOIN pg_roles granted ON granted.oid = m.roleid
WHERE member.rolname = '<candidate_runtime_role>'
   OR granted.rolname = '<candidate_runtime_role>';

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

-- 4. Effective table privileges for the candidate.
SELECT table_schema, table_name, privilege_type
FROM information_schema.role_table_grants
WHERE grantee = '<candidate_runtime_role>'
  AND table_schema = 'public'
ORDER BY table_name, privilege_type;
```

## Mandatory acceptance gates

A proposed FastAPI runtime identity is **not accepted** until all of the following are evidenced:

1. It is a dedicated login role, not `postgres`, `service_role`, `anon`, `authenticated`, or `authenticator`.
2. `rolsuper = false`, `rolbypassrls = false`, `rolcreatedb = false`, and `rolcreaterole = false`.
3. It has no inherited membership path to a privileged role and no ability to `SET ROLE` into one.
4. Schema/table/sequence grants are explicit and limited to the API operations actually required. No broad `PUBLIC` grants.
5. Every accessed tenant table has reviewed policies for the runtime role. Verify both RLS enabled and policy applicability; consider `FORCE ROW LEVEL SECURITY` where table ownership could otherwise bypass policy evaluation.
6. Tenant context is established from a cryptographically verified Supabase subject and server-resolved school membership, inside the transaction. Client-supplied school IDs or role metadata are never authoritative.
7. Integration tests run through the same connection identity and prove School A cannot read or mutate School B data, including joins, aggregates, allocations, receipts and audit rows.
8. Missing, malformed, stale and cross-tenant context fail closed. Connection-pool reuse tests prove context is cleared on commit, rollback and exceptions.
9. Financial migration tests verify populated synthetic fixtures, value preservation, negative ownership cases, and rollback before any hosted execution is proposed.
10. Record the role flags, memberships, grants, policy inventory, migration ledger, test commit and results in the release evidence.

## Stop conditions

Stop the cutover if the connection identity cannot be positively identified, if any privileged membership exists, if a required table has no applicable policy, if context survives pool reuse, or if financial data/constraint checks differ from the approved rehearsal. Do not compensate by granting `BYPASSRLS` or switching to `service_role`.

**Execution boundary:** this checklist is read-only. Role creation, grants, policy DDL, hosted migrations, credential changes and Render configuration changes require separate review and explicit authorization. Production remains on HOLD.
