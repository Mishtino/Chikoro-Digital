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
