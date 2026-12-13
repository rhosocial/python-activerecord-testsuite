# src/rhosocial/activerecord/testsuite/feature/rules/contracts/dialect_diff.py
"""Re-export of the capability-surface kernel, which lives in the framework.

The kernel began here, because the rules needed it first. It is not a test
concern: a caller asking "what does this dialect answer, and where does it differ
from the shared vocabulary" is asking a question about the framework, and the
answer has to be available to anyone who installs ``rhosocial-activerecord``
rather than only to whoever installs the test suite.

So the implementation moved to
:mod:`rhosocial.activerecord.backend.dialect.capability_surface`, and this module
re-exports it unchanged. Every import path that existed keeps working, which
matters because the contract modules and the rule tests both address the kernel
by this name, and because renaming the address would have made a pure move look
like a redesign.
"""

from rhosocial.activerecord.backend.dialect.capability_surface import *  # noqa: F401,F403,E501
from rhosocial.activerecord.backend.dialect.capability_surface import (  # noqa: F401
    __all__ as _kernel_all,
)

__all__ = list(_kernel_all)
