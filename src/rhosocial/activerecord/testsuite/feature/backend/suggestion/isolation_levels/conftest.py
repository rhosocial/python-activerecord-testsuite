# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/isolation_levels/conftest.py
"""Environment fixture for the isolation-level contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def isolation_levels_dialect(dialect):
    """The dialect that answers the isolation-level contract."""
    return dialect
