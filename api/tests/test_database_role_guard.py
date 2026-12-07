import pytest

from app.database_role_guard import (
    RuntimeDatabaseRole,
    inspect_runtime_database_role,
    require_least_privilege_runtime_role,
)


class FakeResult:
    def __init__(self, row):
        self.row = row

    def one_or_none(self):
        return self.row


class FakeConnection:
    def __init__(self, row=None, error=None):
        self.row = row
        self.error = error
        self.executed = False

    def execute(self, statement):
        self.executed = True
        if self.error:
            raise self.error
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

    with pytest.raises(RuntimeError, match="SUPERUSER"):
        require_least_privilege_runtime_role(connection)


def test_least_privilege_guard_rejects_bypassrls_role():
    connection = FakeConnection(("postgres", False, True))

    with pytest.raises(RuntimeError, match="BYPASSRLS"):
        require_least_privilege_runtime_role(connection)


def test_missing_role_catalog_row_fails_closed():
    connection = FakeConnection(None)

    with pytest.raises(RuntimeError, match="Unable to verify"):
        require_least_privilege_runtime_role(connection)


def test_role_catalog_query_error_is_not_treated_as_safe():
    connection = FakeConnection(error=RuntimeError("catalog unavailable"))

    with pytest.raises(RuntimeError, match="catalog unavailable"):
        require_least_privilege_runtime_role(connection)
