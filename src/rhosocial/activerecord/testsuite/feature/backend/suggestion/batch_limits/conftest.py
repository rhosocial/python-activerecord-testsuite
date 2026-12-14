# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/batch_limits/conftest.py
"""Environment fixture for the batch-limit contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def batch_limits_dialect(dialect):
    """The dialect that answers the batch-limit contract."""
    return dialect
