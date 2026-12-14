# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/string_concatenation/conftest.py
"""Environment fixture for the string-concatenation contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def string_concatenation_dialect(dialect):
    """The dialect that answers the concatenation contract."""
    return dialect
