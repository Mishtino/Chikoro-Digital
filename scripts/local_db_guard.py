"""Refuse to run database tooling unless DATABASE_URL targets an approved local Chikoro PostgreSQL instance.

Usage:
  DATABASE_URL=postgresql://... python scripts/local_db_guard.py -- alembic upgrade head

This guard is intentionally strict. It does not execute SQL itself and does not
make a Supabase-specific migration compatible with vanilla PostgreSQL.
"""
from __future__ import annotations

import os
import subprocess
import sys
from urllib.parse import unquote, urlparse


ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
# Exact host/port/database tuples only. The second target is a dedicated,
# disposable PostgreSQL service for the same-student financial rehearsal.
ALLOWED_TARGETS = {
    (host, 55432, "chikoro_local") for host in ALLOWED_HOSTS
} | {
    (host, 55433, "chikoro_rehearsal") for host in ALLOWED_HOSTS
}
ALLOWED_SCHEMES = {"postgres", "postgresql"}


def validate_database_url(database_url: str) -> tuple[bool, str]:
    if not database_url:
        return False, "DATABASE_URL is not set."

    try:
        parsed = urlparse(database_url)
        port = parsed.port
    except ValueError:
        return False, "DATABASE_URL is malformed."

    database = unquote(parsed.path.lstrip("/"))
    # libpq accepts connection parameters in the URI query string. Reject them
    # so a validated loopback authority cannot be paired with an overriding
    # host/hostaddr/service parameter when the child process opens the URL.
    if parsed.query or parsed.fragment:
        return False, "Query parameters and fragments are not allowed in DATABASE_URL."
    if parsed.scheme not in ALLOWED_SCHEMES:
        return False, "Only PostgreSQL URLs are accepted."
    if parsed.hostname not in ALLOWED_HOSTS:
        return False, "Refusing non-local database host."
    if (parsed.hostname, port, database) not in ALLOWED_TARGETS:
        return False, (
            "Refusing database target; use an explicitly approved local "
            "Chikoro database and port."
        )
    return True, "Approved local Chikoro PostgreSQL target verified."


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--":
        args.pop(0)
    if not args:
        print("Usage: python scripts/local_db_guard.py -- <database command>", file=sys.stderr)
        return 2

    allowed, message = validate_database_url(os.environ.get("DATABASE_URL", ""))
    if not allowed:
        print(f"BLOCKED: {message}", file=sys.stderr)
        return 2

    print(f"OK: {message}")
    return subprocess.run(args, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
