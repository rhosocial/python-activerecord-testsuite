# src/rhosocial/activerecord/testsuite/feature/rules/backend/source/test_source.py
"""Every file of a backend namespace parses and stays addressable.

No directory is exempt: a shipped example, a CLI module and a driver adapter are
all statements about the backend. A file that cannot be parsed is reported
rather than skipped, and an identity taken from a string (``getattr`` and its
family, ``eval``/``exec``, ``__import__``) is reported wherever it is written.
"""

from rhosocial.activerecord.testsuite.feature.rules.contracts.source import *  # noqa: F401,F403,E501
