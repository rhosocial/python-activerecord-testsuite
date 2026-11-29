# src/rhosocial/activerecord/testsuite/utils.py
"""
Utility functions for the testsuite package.

This module provides:
1. Protocol checking decorators for marking test requirements
2. Runtime protocol validation functions
3. Convenience decorators for common protocol requirements
4. Datetime comparison helpers tolerant of database-side precision truncation

All tests across the entire testsuite should import protocol utilities from this module.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

import pytest


# ============================================================================
# Backend Access Functions
# ============================================================================

def get_current_backend():
    """
    Get the current database backend instance through the provider interface.

    This serves as a placeholder implementation. During the collection phase,
    we can't access the scenario-specific backends set up by the providers.
    This function returns None to allow collection to continue without crashing.

    Returns:
        None during collection phase, backend instance during execution
    """
    # For now, return None to allow collection to continue without crashing
    # The real protocol checking should happen at test execution time
    return None

def get_backend_from_model(model_class):
    """
    Get the backend instance from a model class.

    This function is used during test execution when we have access to
    provider-configured model classes.

    Args:
        model_class: A provider-configured model class

    Returns:
        Backend instance from the model class

    Raises:
        AttributeError: If model class doesn't have backend() method or __backend__ attribute
    """
    # Check for the correct backend access method according to IActiveRecord interface
    if hasattr(model_class, 'backend') and callable(getattr(model_class, 'backend')):
        # Use the class method approach as defined in IActiveRecord interface
        return model_class.backend()
    elif hasattr(model_class, '__backend__'):
        # Use the attribute approach as defined in IActiveRecord interface
        return model_class.__backend__
    else:
        raise AttributeError(
            f"Model class {model_class.__name__} doesn't have backend() method or __backend__ attribute. "
            f"Ensure it's properly configured by the provider according to IActiveRecord interface."
        )


# ============================================================================
# Protocol Checking Functions
# ============================================================================

def skip_test_if_protocol_unsupported(model_class, protocol_class, method_name=None):
    """
    Skip the current test if the backend doesn't support the required protocol.

    This function is called during test execution when we have access to
    the provider-configured model and can check its backend protocols.

    Args:
        model_class: A provider-configured model class
        protocol_class: The protocol class to check for (e.g., WindowFunctionSupport),
            or a fully-qualified dotted string (e.g. 'rhosocial.activerecord.backend.dialect.protocols.FulltextIndexSupport'),
            or None for no specific protocol
        method_name: Optional specific method name to check for (e.g., 'supports_window_functions')

    Raises:
        pytest.skip: If required protocol is not supported
        ValueError: If protocol_class is not provided and not None (when no specific protocol is required)
    """
    if protocol_class is None:
        return

    # Resolve string protocol_class to actual class
    if isinstance(protocol_class, str):
        import importlib
        try:
            module_path, class_name = protocol_class.rsplit('.', 1)
            module = importlib.import_module(module_path)
            protocol_class = getattr(module, class_name)
        except (ImportError, AttributeError, ValueError) as e:
            pytest.skip(
                f"Skipping test - unable to resolve protocol class '{protocol_class}': {e}"
            )

    backend = get_backend_from_model(model_class)

    # Check if backend implements the required protocol
    if not isinstance(backend.dialect, protocol_class):
        pytest.skip(
            f"Skipping test - backend dialect does not implement {protocol_class.__name__} protocol"
        )

    # If a specific method name is provided, check if it's supported
    if method_name:
        if hasattr(backend.dialect, method_name):
            method = getattr(backend.dialect, method_name)
            if callable(method):
                # For support checking methods that return bool, check if they return True
                if method_name.startswith('supports_'):
                    if not method():
                        pytest.skip(
                            f"Skipping test - backend dialect does not support {method_name.replace('supports_', '')}"
                        )


def skip_test_if_functions_unsupported(model_class, required_functions):
    """
    Skip a test if the backend dialect does not support the required functions.

    This function checks the backend dialect's suggest_functions() catalogue
    to determine if all required functions are available.

    Args:
        model_class: A provider-configured model class with backend access
        required_functions: List of function names that must be supported

    Raises:
        pytest.skip: If any required function is not supported
    """
    if not required_functions:
        return

    backend = get_backend_from_model(model_class)
    dialect = backend.dialect

    if not hasattr(dialect, 'suggest_functions'):
        pytest.skip(
            "Skipping test - backend dialect declares no suggest_functions() catalogue"
        )

    supported_functions = dialect.suggest_functions().functions

    unsupported = []
    for func_name in required_functions:
        support_info = supported_functions.get(func_name, False)
        if hasattr(support_info, "supported"):
            is_supported = support_info.supported
        else:
            is_supported = bool(support_info)
        if not is_supported:
            unsupported.append(func_name)

    if unsupported:
        pytest.skip(
            f"Skipping test - backend dialect does not support required functions: {', '.join(unsupported)}"
        )


# ============================================================================
# Protocol Requirement Decorators
# ============================================================================

def requires_protocol(protocol_class, method_name=None):
    """
    Decorator to mark a test function as requiring specific database protocol support.

    This decorator should be used by ALL tests in the testsuite that require
    specific database features. The actual protocol checking happens at runtime
    via the check_protocol_requirements fixture in conftest.py.

    Args:
        protocol_class: The protocol class to check for (e.g., WindowFunctionSupport), or None for no specific protocol
        method_name: Optional specific method name to check for (e.g., 'supports_window_functions')

    Returns:
        pytest.mark.requires_protocol decorator that will be processed by conftest.py

    Examples:
        # Protocol-level requirement
        @requires_protocol(WindowFunctionSupport)
        def test_window_functions(fixtures):
            pass

        # Specific method requirement
        @requires_protocol(WindowFunctionSupport, 'supports_window_functions')
        def test_window_functions(fixtures):
            pass
    """
    return pytest.mark.requires_protocol((protocol_class, method_name))


def requires_functions(*required_functions):
    """
    Decorator to mark a test function as requiring specific database functions.

    This decorator checks whether the backend dialect's suggest_functions()
    catalogue reports all specified function names as available. If any
    function is not available, the test will be skipped.

    Args:
        *required_functions: Variable number of function names to check (e.g., 'json_array_insert', 'jsonb_array_insert')

    Returns:
        pytest.mark.requires_functions decorator that will be processed by conftest.py

    Examples:
        # Single function requirement
        @requires_functions('json_array_insert')
        def test_json_insert(fixtures):
            pass

        # Multiple function requirements
        @requires_functions('json_array_insert', 'jsonb_array_insert')
        def test_json_operations(fixtures):
            pass
    """
    return pytest.mark.requires_functions(list(required_functions))


# ============================================================================
# Convenience Decorators for Common Protocols
# ============================================================================

def requires_window_functions():
    """
    Decorator for tests requiring window function support.
    """
    from rhosocial.activerecord.backend.dialect.protocols import WindowFunctionSupport
    return requires_protocol(WindowFunctionSupport, 'supports_window_functions')


def requires_window_frame_clause():
    """Decorator for tests requiring a window frame (ROWS/RANGE) clause.

    A dialect may answer ``supports_window_functions`` True while refusing the
    frame clause -- Firebird 3 is exactly that case. Gating frame tests on the
    window-function switch alone would send SQL the server rejects.
    """
    from rhosocial.activerecord.backend.dialect.protocols import WindowFunctionSupport
    return requires_protocol(WindowFunctionSupport, 'supports_window_frame_clause')

def requires_advanced_grouping():
    """Decorator for tests requiring advanced grouping operations (ROLLUP, CUBE, GROUPING SETS)."""
    from rhosocial.activerecord.backend.dialect.protocols import AdvancedGroupingSupport
    return requires_protocol(AdvancedGroupingSupport)

def requires_cube():
    """Decorator for tests requiring CUBE grouping."""
    from rhosocial.activerecord.backend.dialect.protocols import AdvancedGroupingSupport
    return requires_protocol(AdvancedGroupingSupport, 'supports_cube')

def requires_rollup():
    """Decorator for tests requiring ROLLUP grouping."""
    from rhosocial.activerecord.backend.dialect.protocols import AdvancedGroupingSupport
    return requires_protocol(AdvancedGroupingSupport, 'supports_rollup')

def requires_grouping_sets():
    """Decorator for tests requiring GROUPING SETS grouping."""
    from rhosocial.activerecord.backend.dialect.protocols import AdvancedGroupingSupport
    return requires_protocol(AdvancedGroupingSupport, 'supports_grouping_sets')

def requires_cte():
    """Decorator for tests requiring Common Table Expressions."""
    from rhosocial.activerecord.backend.dialect.protocols import CTESupport
    return requires_protocol(CTESupport, 'supports_basic_cte')

def requires_recursive_cte():
    """Decorator for tests requiring recursive CTEs."""
    from rhosocial.activerecord.backend.dialect.protocols import CTESupport
    return requires_protocol(CTESupport, 'supports_recursive_cte')

def requires_cte_order_by():
    """Decorator for tests requiring unconditional ORDER BY inside CTE definitions."""
    from rhosocial.activerecord.backend.dialect.protocols import CTESupport
    return requires_protocol(CTESupport, 'supports_unconditional_cte_order_by')

def requires_json_operations():
    """
    Decorator for tests requiring JSON operations.
    """
    from rhosocial.activerecord.backend.dialect.protocols import JSONSupport
    return requires_protocol(JSONSupport, 'supports_json_type')

def requires_returning_clause():
    """Decorator for tests requiring RETURNING clause."""
    from rhosocial.activerecord.backend.dialect.protocols import ReturningSupport
    return requires_protocol(ReturningSupport, 'supports_returning_clause')

def requires_set_operations():
    """
    Decorator for tests requiring set operations (UNION, INTERSECT, EXCEPT).
    """
    # Set operations are part of the core query functionality
    # Most backends support basic set operations
    # Since there isn't a specific SetOperationSupport protocol, we'll return a decorator
    # that doesn't require any specific protocol as basic set operations are typically supported by all backends
    return requires_protocol(None)  # No specific protocol required for basic set operations

def requires_lateral_joins():
    """Decorator for tests requiring LATERAL joins."""
    from rhosocial.activerecord.backend.dialect.protocols import LateralJoinSupport
    return requires_protocol(LateralJoinSupport, 'supports_lateral_join')

def requires_inner_join():
    """Decorator for tests requiring INNER JOIN support."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_inner_join')

def requires_left_join():
    """Decorator for tests requiring LEFT JOIN support."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_left_join')

def requires_cross_join():
    """Decorator for tests requiring CROSS JOIN support."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_cross_join')

def requires_natural_join():
    """Decorator for tests requiring NATURAL JOIN support."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_natural_join')

def requires_right_join():
    """Decorator for tests requiring RIGHT JOIN support (typically not supported by SQLite)."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_right_join')

def requires_full_join():
    """Decorator for tests requiring FULL JOIN support (typically not supported by SQLite)."""
    from rhosocial.activerecord.backend.dialect.protocols import JoinSupport
    return requires_protocol(JoinSupport, 'supports_full_join')

def requires_upsert():
    """Decorator for tests requiring UPSERT operations."""
    from rhosocial.activerecord.backend.dialect.protocols import UpsertSupport
    return requires_protocol(UpsertSupport, 'supports_upsert')

def requires_array_operations():
    """Decorator for tests requiring array operations."""
    from rhosocial.activerecord.backend.dialect.protocols import ArraySupport
    return requires_protocol(ArraySupport, 'supports_array_type')


# ============================================================================
# Module Exports
# ============================================================================

__all__ = [
    # Backend access
    'get_current_backend',
    'get_backend_from_model',

    # Protocol and function checking
    'skip_test_if_protocol_unsupported',
    'skip_test_if_functions_unsupported',

    # Decorators
    'requires_protocol',
    'requires_functions',

    # Convenience decorators
    'requires_window_functions',
    'requires_advanced_grouping',
    'requires_cube',
    'requires_rollup',
    'requires_grouping_sets',
    'requires_cte',
    'requires_recursive_cte',
    'requires_json_operations',
    'requires_inner_join',
    'requires_left_join',
    'requires_cross_join',
    'requires_natural_join',
    'requires_right_join',
    'requires_full_join',
    'requires_lateral_joins',
    'requires_upsert',
    'requires_array_operations',
    'requires_returning_clause',
    'requires_set_operations',
    # Datetime comparison helpers
    'assert_datetime_equal',
    'assert_datetime_close',
]


# ============================================================================
# Datetime comparison helpers
# ============================================================================
#
# Some database backends store timestamps with less microsecond precision than
# Python's `datetime` (which always carries 6-digit microseconds). For example
# Firebird's `TIMESTAMP` defaults to 4-digit precision (10ths of milliseconds),
# Oracle's `DATE` carries no fractional seconds, and SQL Server's `datetime`
# rounds to increments of 1/300 second. This causes round-trip equality
# checks (insert a datetime, reload it, compare) to fail on those backends.
#
# The helpers below treat two datetimes as "equal for testing purposes" when
# either they match exactly OR they differ only by a small amount attributable
# to database-side truncation/rounding. Use them in tests wherever an original
# Python-side datetime is later compared against the same value after a
# database round-trip.

#: Default tolerance in microseconds for treating two datetimes as equal
#: after a round-trip through a database. The chosen value (10ms = 10000us)
#: is generous: it accommodates Firebird's 4-digit precision (~100us
#: granularity) and SQL Server's 1/300s rounding (~3.3ms granularity), while
#: being small enough to surface genuine off-by-large-interval bugs.
DEFAULT_DATETIME_TOLERANCE = timedelta(microseconds=10_000)


def _normalize_for_compare(value: datetime) -> datetime:
    """Normalize a datetime onto the naive UTC wall clock for comparison.

    Timezone-aware values are converted to UTC and then stripped of their
    tzinfo, so two datetimes representing the *same instant* compare equal
    regardless of the session time zone they were read back in. Naive values
    pass through unchanged (compared as wall-clock values).
    """
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def assert_datetime_equal(
    actual: Optional[datetime],
    expected: Optional[datetime],
    *,
    tolerance: timedelta = DEFAULT_DATETIME_TOLERANCE,
) -> None:
    """Assert two datetimes are equal within a tolerance.

    This is the timezone- and precision-tolerant replacement for
    ``assert actual == expected`` when comparing datetimes that have passed
    through a database (which may truncate fractional seconds).

    Args:
        actual: The datetime read back from the database (or reloaded model).
        expected: The original Python-side datetime to compare against.
        tolerance: Maximum acceptable absolute difference. Defaults to
            ``DEFAULT_DATETIME_TOLERANCE`` (10 ms). Use ``timedelta(0)``
            for strict equality when precision must match exactly.

    Raises:
        AssertionError: If either value is None, or if the absolute
            difference exceeds ``tolerance``.
    """
    assert actual is not None, "actual datetime is None"
    assert expected is not None, "expected datetime is None"

    a = _normalize_for_compare(actual)
    e = _normalize_for_compare(expected)
    diff = a - e
    if diff < timedelta(0):
        diff = -diff
    assert diff <= tolerance, (
        f"datetimes differ by {diff.total_seconds() * 1000:.3f} ms "
        f"(tolerance {tolerance.total_seconds() * 1000:.3f} ms): "
        f"actual={actual!r}, expected={expected!r}"
    )


def assert_datetime_close(
    actual: Optional[datetime],
    reference: Optional[datetime],
    *,
    tolerance: timedelta = DEFAULT_DATETIME_TOLERANCE,
) -> None:
    """Alias for :func:`assert_datetime_equal`."""
    assert_datetime_equal(actual, reference, tolerance=tolerance)