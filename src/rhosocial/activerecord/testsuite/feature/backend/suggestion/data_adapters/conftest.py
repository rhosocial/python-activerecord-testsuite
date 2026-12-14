# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/data_adapters/conftest.py
"""Environment fixture for the data-adapter contract."""

import pytest

from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403


@pytest.fixture
def data_adapters_backend(database):
    """The backend that answers the data-adapter contract."""
    return database
