# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/generated_key/conftest.py
"""Environment fixture for the generated-key contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def generated_key_dialect(dialect):
    """The dialect that answers the generated-key contract."""
    return dialect
