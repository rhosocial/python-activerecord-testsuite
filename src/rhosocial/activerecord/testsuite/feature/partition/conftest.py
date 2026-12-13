# src/rhosocial/activerecord/testsuite/feature/partition/conftest.py
"""L2 environment fixtures for ``partition`` (README section 12).

A partition-maintenance suggestion is a *dialect* answer about how to spell an
operation: it is read from a request and returns expressions, and it never
touches data. This directory therefore owns no database either -- it takes the
dialect from an *unconnected* backend instance built from the scenario, the way
``basic/expressions`` does.

The difference from a database-backed group is that the contract here is about
*what the dialect answers*, not about what the server accepts: the execution
side is exercised by each backend's own live probes.
"""

import pytest

from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionMaintenanceSuggestionSupport,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration

DECLARATION = Declaration(
    parallel=True,
    purpose=(
        "Every backend answers the single partition-maintenance protocol for "
        "all nineteen operations, in the shared value/answer vocabulary."
    ),
    passes_means=(
        "each operation gets an answer -- a satisfied suggestion with a value "
        "state, or a refusal that names a fallback and a reason -- and the "
        "requested properties are covered one by one"
    ),
    fails_means=(
        "an operation is left unanswered, a status or value state is invented, "
        "a refusal has no fallback or no reason, or the method answers with a "
        "bare \"False\"/\"None\" instead of a value"
    ),
)


@pytest.fixture(scope="session")
def partition_backend(backend_scenario):
    """A backend instance that was constructed but never connected."""
    config = backend_scenario.make_config("test_partition")
    return backend_scenario.backend_class(connection_config=config)


@pytest.fixture(scope="session")
def dialect(partition_backend):
    """The dialect the maintenance answers are read from, without a database."""
    found = getattr(partition_backend, "dialect", None)
    if found is None:
        pytest.skip(
            "{} exposes no dialect; this directory owns no database".format(
                type(partition_backend).__name__
            )
        )
    return found


@pytest.fixture(scope="session")
def maintenance_dialect(dialect):
    """The dialect, when it implements the partition-maintenance protocol.

    The protocol is deliberately not gated per operation: every backend --
    including one with no partitioning at all -- implements it and refuses, so
    the structural answer is always available. A dialect that implements none
    of it is a defect rather than an unsupported case.
    """
    if not isinstance(dialect, PartitionMaintenanceSuggestionSupport):
        pytest.fail(
            "{} does not implement PartitionMaintenanceSuggestionSupport; "
            "every backend must answer the family, if only with a refusal".format(
                type(dialect).__name__
            )
        )
    return dialect
