# Runtime database role guard

The API can optionally fail startup when its PostgreSQL connection is privileged enough to bypass tenant row-level security.

## Setting

Set `DATABASE_ROLE_GUARD_ENABLED=true` only after the target environment has a dedicated application role and its tenant policies/grants have passed the staging acceptance suite.

When enabled, startup:
- requires PostgreSQL (SQLite is not accepted for this check);
- queries the effective `current_user`, `rolsuper`, and `rolbypassrls` flags using the same SQLAlchemy engine used by the API;
- refuses to start if the role is missing, is a superuser, has `BYPASSRLS`, or is a direct/transitive member of any other superuser or `BYPASSRLS` role (including membership usable through `SET ROLE`).

The setting defaults to `false` to avoid unexpectedly taking down existing environments before the restricted role is provisioned. This is a migration gate, not proof that tenant policies are correct. A non-superuser role can still have excessive grants or incomplete RLS policies.

## Staging acceptance sequence

1. Provision a dedicated role with `NOSUPERUSER NOBYPASSRLS` through a reviewed staging-only migration.
2. Grant only the schema/table/sequence/function privileges required by the API.
3. Ensure the runtime role has no direct or transitive membership in privileged roles; add and validate school-scoped RLS policies and tenant-safe transaction context.
4. Configure the staging API connection to use the dedicated role.
5. Set `DATABASE_ROLE_GUARD_ENABLED=true` in staging.
6. Verify startup succeeds and run positive and negative cross-school API tests, including pooled-connection context reset.
7. Keep production guard disabled until the coordinated release is separately approved and the production role/policies are provisioned and verified.

Never use the Supabase `postgres` or `service_role` identity as the application runtime role. This change does not create roles, grant privileges, alter database schemas, or change any hosted environment setting.
