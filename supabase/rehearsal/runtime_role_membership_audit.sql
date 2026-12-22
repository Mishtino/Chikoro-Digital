-- Read-only PostgreSQL 16+ role and membership audit for staging release rehearsal.
-- Run as a privileged audit identity; this file performs no DDL, grants, or role changes.
BEGIN READ ONLY;

WITH target_roles(role_name) AS (
  VALUES ('chikoro_runtime'), ('chikoro_login')
)
SELECT
  target_roles.role_name,
  roles.rolname IS NOT NULL AS role_exists,
  roles.rolcanlogin,
  roles.rolsuper,
  roles.rolcreaterole,
  roles.rolcreatedb,
  roles.rolinherit,
  roles.rolbypassrls,
  roles.rolreplication
FROM target_roles
LEFT JOIN pg_roles AS roles ON roles.rolname = target_roles.role_name
ORDER BY target_roles.role_name;

-- A runtime/login identity must not inherit or SET into privileged memberships.
-- This lists direct memberships; inspect each returned granted role's own memberships
-- before approval if any rows appear.
SELECT
  member_role.rolname AS member_role,
  granted_role.rolname AS granted_role,
  membership.admin_option,
  membership.inherit_option,
  membership.set_option
FROM pg_auth_members AS membership
JOIN pg_roles AS member_role ON member_role.oid = membership.member
JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
WHERE member_role.rolname IN ('chikoro_runtime', 'chikoro_login')
ORDER BY member_role.rolname, granted_role.rolname;

ROLLBACK;
