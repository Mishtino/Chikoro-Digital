-- Read-only PostgreSQL 16+ role and transitive membership audit for staging release rehearsal.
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

-- Walk every direct and nested membership edge. A privileged role granted
-- indirectly is still an escalation path even when the root role has no
-- direct membership rows. The path guard prevents catalog cycles.
WITH RECURSIVE membership_path(
  root_role, member_oid, granted_oid, depth, role_path,
  inherit_option, set_option, admin_option
) AS (
  SELECT
    member_role.rolname,
    membership.member,
    membership.roleid,
    1,
    ARRAY[membership.member, membership.roleid]::oid[],
    membership.inherit_option,
    membership.set_option,
    membership.admin_option
  FROM pg_auth_members AS membership
  JOIN pg_roles AS member_role ON member_role.oid = membership.member
  WHERE member_role.rolname IN ('chikoro_runtime', 'chikoro_login')

  UNION ALL

  SELECT
    path.root_role,
    membership.member,
    membership.roleid,
    path.depth + 1,
    path.role_path || membership.roleid,
    membership.inherit_option,
    membership.set_option,
    membership.admin_option
  FROM membership_path AS path
  JOIN pg_auth_members AS membership ON membership.member = path.granted_oid
  WHERE NOT membership.roleid = ANY(path.role_path)
)
SELECT
  path.root_role,
  member_role.rolname AS member_role,
  granted_role.rolname AS granted_role,
  path.depth,
  ARRAY(
    SELECT path_role.rolname
    FROM unnest(path.role_path) AS role_oid(oid)
    JOIN pg_roles AS path_role ON path_role.oid = role_oid.oid
  ) AS membership_path,
  path.inherit_option,
  path.set_option,
  path.admin_option
FROM membership_path AS path
JOIN pg_roles AS member_role ON member_role.oid = path.member_oid
JOIN pg_roles AS granted_role ON granted_role.oid = path.granted_oid
ORDER BY path.root_role, path.depth, granted_role.rolname;

ROLLBACK;
