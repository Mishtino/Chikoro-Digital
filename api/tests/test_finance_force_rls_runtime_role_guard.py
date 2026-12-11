"""Runtime tests for the generated-role boundary in finance rehearsal installers."""

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


class NoSqlConnection:
    def __init__(self):
        self.executed = []

    def execute(self, statement, params=None):
        self.executed.append((statement, params))


def load_installer(name, relative_path):
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("relative_path", "function_name", "role_argument"),
    [
        ("scripts/staging_finance_read_policies.py", "install_finance_read_policies", "public"),
        ("scripts/staging_finance_write_policies.py", "install_finance_write_policies", "authenticated"),
    ],
)
def test_finance_installers_reject_browser_roles_before_executing_sql(
    relative_path, function_name, role_argument
):
    module = load_installer("finance_policy_installer_under_test", relative_path)
    connection = NoSqlConnection()

    with pytest.raises(ValueError, match="Generated local finance rehearsal role required"):
        getattr(module, function_name)(connection, role_argument)

    assert connection.executed == []
