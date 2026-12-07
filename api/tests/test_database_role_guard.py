from app.database_role_guard import (
    RuntimeDatabaseRole,
    inspect_runtime_database_role,
    require_least_privilege_runtime_role,
)


class FakeResult:
    def __init__(self, row):
        self.row = row

    def one(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.executed = False

    def execute(self, statement):
        self.executed = True
        return FakeResult(self.row)


def test_inspection_reports_effective_role_flags():
    connection = FakeConnection(("chikoro_api", False, False))

    role = inspect_runtime_database_role(connection)

    assert role == RuntimeDatabaseRole("chikoro_api", False, False)
    assert connection.executed


def test_least_privilege_guard_accepts_restricted_role():
    connection = FakeConnection(("chikoro_api", False, False))

    role = require_least_privilege_runtime_role(connection)

    assert role.name == "chikoro_api"


def test_least_privilege_guard_rejects_superuser():
    connection = FakeConnection(("postgres", True, True))

    try:
        require_least_privilege_runtime_role(connection)
    except RuntimeError as exc:
        assert "SUPERUSER" in str(exc)
    else:
        raise AssertionError("Superuser API role must be rejected")


def test_least_privilege_guard_rejects_bypassrls_role():
    connection = FakeConnection(("postgres", False, True))

    try:
        require_least_privilege_runtime_role(connection)
    except RuntimeError as exc:
        assert "BYPASSRLS" in str(exc)
    else:
        raise AssertionError("BYPASSRLS API role must be rejected")
