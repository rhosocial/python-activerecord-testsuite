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

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration

DECLARATION = Declaration(
    parallel=True,
    purpose=(
        "Every backend answers each partition operation through its own "
        "protocol, in the shared value/answer vocabulary."
    ),
    passes_means=(
        "each operation has one request class, one protocol, one method and one "
        "value class; an implemented protocol answers with that value, an "
        "unimplemented one is a structural skip, and every refusal names "
        "PartitionOperation alternatives"
    ),
    fails_means=(
        "an operation is missing its request, protocol or value; an answer uses "
        "an invented status or value state; a refusal has no alternatives; or a "
        "structural skip is reported as an absent value"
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
