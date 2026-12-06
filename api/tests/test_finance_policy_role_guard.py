"""Regression tests for generated SQL role identifiers in finance RLS rehearsals."""
import pytest

from scripts.staging_finance_read_policies import install_finance_read_policies
from scripts.staging_finance_write_policies import install_finance_write_policies


class RecordingConnection:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(str(statement))


@pytest.mark.parametrize(
    "installer",
    [install_finance_read_policies, install_finance_write_policies],
)
@pytest.mark.parametrize(
    "role",
    [
        "finance_rehearsal_" + "a" * 32 + "; DROP SCHEMA public CASCADE; --",
        "finance_rehearsal_" + "a" * 31,
        "finance_rehearsal_" + "g" * 32,
        "finance_rehearsal_" + "A" * 32,
        "public",
        "",
    ],
)
def test_rejects_untrusted_role_identifiers_before_any_sql(installer, role):
    connection = RecordingConnection()

    with pytest.raises(ValueError, match="Generated local finance rehearsal role required"):
        installer(connection, role)

    assert connection.statements == []


@pytest.mark.parametrize(
    "installer",
    [install_finance_read_policies, install_finance_write_policies],
)
def test_accepts_only_generated_local_rehearsal_role(installer):
    connection = RecordingConnection()
    role = "finance_rehearsal_" + "0123456789abcdef" * 2

    installer(connection, role)

    assert connection.statements
    policy_statements = [statement for statement in connection.statements if " TO " in statement]
    assert policy_statements
    assert all(role in statement for statement in policy_statements)
