# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/functions/conftest.py
"""Environment fixture for the function-catalogue contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def functions_dialect(dialect):
    """The dialect that answers the function-catalogue contract."""
    return dialect
