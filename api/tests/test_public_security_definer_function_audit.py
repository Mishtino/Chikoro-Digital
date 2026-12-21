"""Regression tests for exposed SECURITY DEFINER function auditing."""
from scripts.staging_rls_policy_coverage_audit import (
    PUBLIC_SECURITY_DEFINER_FUNCTION_SQL,
    evaluate_public_security_definer_functions,
)


def row(*, anon=False, authenticated=False, settings=None, name="lookup_school"):
    return {
        "schema_name": "public",
        "function_name": name,
        "identity_arguments": "school_id integer",
        "function_settings": settings,
        "anon_can_execute": anon,
        "authenticated_can_execute": authenticated,
    }


def test_browser_executable_definer_without_search_path_fails():
    result = evaluate_public_security_definer_functions([row(anon=True)])
    assert result["passed"] is False
    assert result["security_definer_functions_without_safe_search_path"] == [
        "public.lookup_school(school_id integer)"
    ]


def test_browser_executable_definer_with_trusted_path_and_temp_last_passes():
    result = evaluate_public_security_definer_functions([
        row(authenticated=True, settings=["search_path=pg_catalog, app_private, pg_temp"])
    ])
    assert result["passed"] is True
    assert result["browser_executable_security_definer_functions"] == [
        "public.lookup_school(school_id integer)"
    ]


def test_public_schema_or_user_controlled_search_path_fails():
    result = evaluate_public_security_definer_functions([
        row(anon=True, settings=["search_path=public, pg_temp"], name="unsafe_public"),
        row(authenticated=True, settings=["search_path=$user, app_private, pg_temp"], name="unsafe_user"),
    ])
    assert result["passed"] is False
    assert len(result["security_definer_functions_without_safe_search_path"]) == 2


def test_unexposed_definer_function_does_not_fail_browser_gate():
    result = evaluate_public_security_definer_functions([row(settings=None, name="internal_only")])
    assert result["passed"] is True
    assert result["browser_executable_security_definer_functions"] == []


def test_catalog_query_is_limited_to_public_security_definer_functions():
    assert "n.nspname = 'public'" in PUBLIC_SECURITY_DEFINER_FUNCTION_SQL
    assert "p.prosecdef" in PUBLIC_SECURITY_DEFINER_FUNCTION_SQL
    assert "has_function_privilege('anon'" in PUBLIC_SECURITY_DEFINER_FUNCTION_SQL
    assert "has_function_privilege('authenticated'" in PUBLIC_SECURITY_DEFINER_FUNCTION_SQL
