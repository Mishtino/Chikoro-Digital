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


def test_accepts_non_privileged_runtime_role():
    connection = FakeConnection(("chikoro_runtime", False, False, False))

    assert verify_runtime_database_role(connection) == (
        "chikoro_runtime", False, False, False
    )
    assert "pg_roles" in connection.statement
    assert "pg_has_role" in connection.statement
    assert "'MEMBER'" in connection.statement


@pytest.mark.parametrize(
    "role",
    [
        ("postgres", True, False, False),
        ("service_role", False, True, False),
        ("unsafe_role", True, True, False),
        ("chikoro_runtime", False, False, True),
    ],
)
def test_rejects_direct_or_membership_based_privileged_role(role):
    with pytest.raises(RuntimeError, match="privileged role"):
        verify_runtime_database_role(FakeConnection(role))


def test_database_catalog_error_propagates_to_startup_guard():
    class BrokenConnection:
        def execute(self, statement):
            raise OSError("database unavailable")

    with pytest.raises(OSError, match="database unavailable"):
        verify_runtime_database_role(BrokenConnection())
