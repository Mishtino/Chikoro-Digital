# Staging financial runtime-role audit — 18 December 2026

## Scope and safety

This is a read-only catalog and grant inspection of the Supabase project **Chikoro Digital Staging** (`ysshhqbemywakuahhazb`) performed on 18 December 2026. Queries used PostgreSQL system catalogs and `information_schema.role_table_grants` only. No DDL, DML, role changes, grants, migrations, or production connections were used.

This audit is not a test of the Render application's live connection. The Supabase SQL connector uses its own administrative connection; the results describe the staging database catalog.

## Role inventory

The non-`pg_*` role inventory returned:

| Role | Superuser | BYPASSRLS | INHERIT | LOGIN |
|---|---:|---:|---:|---:|
| anon | no | no | yes | no |
| authenticated | no | no | yes | no |
| authenticator | no | no | no | yes |
| dashboard_user | no | no | yes | no |
| pgbouncer | no | no | yes | yes |
| postgres | no | **yes** | yes | yes |
| service_role | no | **yes** | yes | no |
| supabase_admin | **yes** | **yes** | yes | yes |
| supabase_auth_admin | no | no | no | yes |
| supabase_etl_admin | no | **yes** | yes | yes |
| supabase_privileged_role | no | no | yes | no |
| supabase_read_only_user | no | **yes** | yes | yes |
| supabase_realtime_admin | no | no | no | no |
| supabase_replication_admin | no | no | yes | yes |
| supabase_storage_admin | no | no | no | yes |

No dedicated Chikoro application runtime role appeared in this complete non-`pg_*` inventory. The `postgres` login role has `BYPASSRLS`; the built-in `service_role` also has `BYPASSRLS`. Neither is suitable as the intended least-privilege application runtime identity.

## Financial table grants

For the selected tables `invoices`, `payments`, `payment_allocations`, `paynow_attempts`, `receipts`, and `students`, the catalog query returned full table privileges for `postgres` and `service_role`.

It returned no table-grant rows for `anon` or `authenticated` on those selected tables. This is consistent with keeping browser roles away from direct financial-table access.

The selected-table policy query returned no rows in `pg_policies`. Supabase's security issue inventory separately reports RLS-enabled tables without policies. No claim is made here that API queries are protected by RLS: the observed privileged roles bypass it.

## Release implications

1. **Staging is not yet evidence of least-privilege API runtime access.** A dedicated, non-superuser, non-BYPASSRLS application role must be designed and provisioned through a reviewed staging-only migration.
2. Before switching the API connection, inventory every API, worker, callback, identity-resolution, and migration operation and grant only the required schema, table, sequence, and narrowly scoped identity privileges.
3. Run the full API, financial, guardian, Paynow, report, and tenant-isolation rehearsals using that exact role. Include positive same-school operations and negative cross-school reads/writes.
4. Confirm browser roles remain unable to access financial tables directly.
5. Capture the actual runtime connection identity from the staging service logs after a controlled staging configuration change. Do not infer it from the Supabase SQL connector's administrative session.
6. Keep production unchanged until the staging role, grants, API suite, tenant isolation, migration rollback, and coordinated release gates have been independently reviewed.

## Related live evidence

- Staging migration ledger currently contains five records: the staging baseline plus four identity/guardian migrations. The financial runtime-role migration is not recorded.
- Supabase staging security issue inventory currently reports 19 RLS-enabled tables without policies (informational severity); the warning-level security query returned no staging findings. The current role inventory includes the `pgbouncer` login role, which is not a Chikoro application identity. This audit does not establish the Render application's actual connection role.
- The existing repository security posture notes describe the earlier privileged `postgres` application connection; this audit refreshes the staging role and selected-table grant evidence.

**Decision: staging runtime least-privilege gate NOT PASSED. Production remains HOLD.**


## Additional role-membership verification — 18 December 2026, 08:57 CAT

A second read-only query joined `pg_auth_members` to `pg_roles` and selected memberships whose granted role is superuser or has `BYPASSRLS`.

The same three edges were returned in both staging and production:

| Member role | Granted role | Granted role BYPASSRLS | Admin option |
|---|---|---:|---:|
| `authenticator` | `service_role` | yes | no |
| `postgres` | `service_role` | yes | yes |
| `supabase_realtime_admin` | `service_role` | yes | no |

Neither project returned a direct membership in a superuser role from this filtered query. The returned membership edges nevertheless matter: `authenticator` is a member of the built-in `service_role`, which carries `BYPASSRLS`. This is a Supabase platform role relationship and does not prove that the Chikoro FastAPI process connects as `authenticator` or assumes `service_role`.

The runtime guard's membership test is deliberately conservative: it rejects any application connection role that is a member (including a non-inheriting path usable via `SET ROLE`) of a role marked superuser or `BYPASSRLS`. This behavior must be validated against the actual connection identity and the exact role arrangement selected for the application; do not weaken the guard to accommodate a platform connection without understanding its effective role.

The selected financial-table grant query also reconfirmed that `postgres` and `service_role` have all table privileges on the seven inspected financial/learner tables (`invoices`, `invoice_lines`, `payments`, `payment_allocations`, `receipts`, `students`, and `paynow_attempts` where present). No direct grants to `anon` or `authenticated` were returned for those tables. This does not rule out inherited grants, function execution, owner access, or other API paths; the proposed runtime role must be tested with effective privileges, not only direct grant rows.

**Updated decision:** staging and production expose the same Supabase platform membership edge from `authenticator` to `service_role`. This reinforces that the API's database connection must use a dedicated restricted identity and must not be confused with the Supabase PostgREST authenticator role. Actual Render connection identity remains unverified. No role, grant, migration, setting, or data was changed.
