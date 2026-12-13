# src/rhosocial/activerecord/testsuite/feature/rules/backend/layering/test_imports.py
"""Backend code never references the ActiveRecord layer. Any occurrence is a defect.

The rule denies by default. Everything under the ``rhosocial.activerecord``
namespace that is not the backend's own layer is ActiveRecord content, and the
three names below are the whole of what a backend may name -- each with the
reason it carries no AR semantics:

* ``backend`` -- the backend layer itself, which is where this code lives;
* ``base`` -- the DDL declaration surface both layers share (``ColumnOptions``,
  ``IdentityAttribute``, the derivation helpers); declaring a parameter is not
  declaring AR behaviour;
* ``logging`` -- a **utility** that belongs to neither layer: levels,
  redaction, formatters, configuration. Where it is imported from says nothing
  about which layer a caller is in.

An **ActiveRecord CLI** is not on that list. It is a different command surface
from a backend CLI, and it is AR content: a backend CLI that reaches into it
has referenced the AR layer exactly as surely as one importing ``query`` or
``migration``.

The same claim covers a reference that is not written as an import: an imported
member whose dotted name names the package, a relative import resolved through
its module, a dynamic import whose literal argument names it, and a
``from <package> import <module>`` spelling -- all four are read.
"""

from rhosocial.activerecord.testsuite.feature.rules.contracts.imports import *  # noqa: F401,F403,E501
