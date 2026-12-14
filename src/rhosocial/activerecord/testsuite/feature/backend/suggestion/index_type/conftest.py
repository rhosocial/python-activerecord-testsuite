# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/index_type/conftest.py
"""Environment fixture for the index-type contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def index_type_dialect(dialect):
    """The dialect that answers the index-type contract."""
    return dialect
