# Hosted RLS and table-grant inventory — 2026-12-16

## Scope and method

Read-only catalog inspection of the Chikoro Digital staging and production Supabase PostgreSQL projects on 2026-12-16. Queries inspected `pg_class.relrowsecurity`, `pg_class.relforcerowsecurity`, `pg_policy`, and `information_schema.role_table_grants`. No DDL, grants, policies, Auth settings, or data were changed.

This is a point-in-time inventory, not a penetration test and not proof that API tenant authorization is correct.

## Results

| Measure | Staging | Production |
| --- | ---: | ---: |
| PostgreSQL | 17.12.0.000 | 17.11.0.011 |
| Ordinary public tables | 20 | 21 |
| Tables with RLS enabled | 20 | 21 |
| Tables with FORCE RLS | 0 | 0 |
| Tables with at least one explicit policy | 1 | 1 |
| Tables with no explicit policy | 19 | 20 |
| Recorded migrations | 5 | 4 |

The only explicit policy in both projects is `profiles` / `Users can read their own profile`, command SELECT, with predicate `auth.uid() = id`.

The extra production table is `paynow_attempts`; it is not present in the staging public-table inventory.

## Browser-role grants

For both projects, the catalog query returned only one table grant to the browser-facing roles:

- `authenticated`: SELECT on `profiles`.
- `anon`: no public-table grants returned.

No table grants to `PUBLIC` were returned by the same query.

Therefore the 19/20 tables with RLS but no explicit policy should not be described as a demonstrated browser data leak: the inspected anon/authenticated roles have no table grants on those tables, and RLS without a matching policy is default-deny. The profile SELECT policy is restricted to the caller's own `id`.

## Privileged service role

The `service_role` has broad table privileges (including SELECT/INSERT/UPDATE/DELETE and other table privileges) across the application tables in both projects. Supabase service-role credentials are privileged and must never be exposed to browsers.

Because RLS is not forced on any inspected table and service-role access is privileged, the API's server-side tenant authorization and credential handling remain critical. This catalog query does not establish which credential Render currently uses at runtime, nor whether every API query enforces school scope.

## Release implications

1. Keep production on HOLD.
2. Do not add broad browser grants merely to make the policy count look complete. Design table-specific policies and grants together, based on the actual client access model.
3. Verify the Render runtime database identity and ensure service-role credentials remain server-only.
4. Add integration tests for two-school isolation through the actual API and, where intended, authenticated PostgREST access.
5. Rehearse all proposed financial migrations in a disposable PostgreSQL 17 database and then approved hosted staging; this inventory did not apply any migration.
6. Reconcile the one-table production/staging schema difference and migration-ledger difference before coordinated release.

## Source project references

- Staging project: `ysshhqbemywakuahhazb` (Chikoro Digital Staging).
- Production project: `xivzduvqpuqbecskxaoj` (Chikoro Prod).

This document records observed catalog results only. Repeat the queries immediately before any release decision; counts and grants can change.
