import pytest

from app.database_security import verify_runtime_database_role


class FakeResult:
    def __init__(self, row):
        self.row = row

    def one(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.statement = None

    def execute(self, statement):
        self.statement = str(statement)
        return FakeResult(self.row)


def test_accepts_non_superuser_role_without_bypassrls():
    connection = FakeConnection(("chikoro_runtime", False, False))

    assert verify_runtime_database_role(connection) == (
        "chikoro_runtime", False, False
    )
    assert "pg_roles" in connection.statement


@pytest.mark.parametrize(
    "role",
    [
        ("postgres", True, False),
        ("service_role", False, True),
        ("unsafe_role", True, True),
    ],
)
def test_rejects_superuser_or_bypassrls_runtime_role(role):
    with pytest.raises(RuntimeError, match="must not be a superuser"):
        verify_runtime_database_role(FakeConnection(role))


def test_database_catalog_error_propagates_to_startup_guard():
    class BrokenConnection:
        def execute(self, statement):
            raise OSError("database unavailable")

    with pytest.raises(OSError, match="database unavailable"):
        verify_runtime_database_role(BrokenConnection())
