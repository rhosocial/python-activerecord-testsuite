# Configuration Guide

This document details the various configuration options available for the test suite.

## Table of Contents
- [1. Interface-Based Configuration System](#1-interface-based-configuration-system)
- [2. Capability-Based Test Selection](#2-capability-based-test-selection)

## [1. How a Backend Plugs In](#1-how-a-backend-plugs-in)

The shared suite is a pytest plugin: it installs itself through the
`rhosocial-activerecord-testsuite` package's `pytest11` entry point, so a backend
only has to depend on the package -- no `-p` flag and no provider interfaces are
involved.

A backend contributes a test tree with three thin layers:

1. `tests/conftest.py` defines `backend_scenario`, a parametrized fixture that
   yields one scenario per backend class and configuration (in-memory,
   file-based, server versions, ...).
2. Directory-level `conftest.py` files star-import the shared suite's own
   conftest, so fixtures and declarations come from the suite.
3. Bridge test modules star-import the shared test bodies:
   `from rhosocial.activerecord.testsuite.feature.<topic>.<group>.test_x import *`.

`backend_scenario` is the **only** contract a backend must implement. The suite
never names a backend class, driver or version; every test that reaches a
`database` fixture is parametrized over the backend's scenarios.

Model fixtures are layered: L0 `basic/fixtures/` (models, adapters, DDL/DML
operations), L1 `basic/conftest.py` (model handles configured against the
directory's config), L2 `<group>/conftest.py` (declaration, database, schema).
See `feature/basic/README.md` and `feature/basic/fixtures/README.md` for the
full layout.

Connection details (host, port, credentials, database) live in the backend's
own scenario and configuration code, not in the testsuite.

### Directory declarations

Each test directory declares its unit once in `conftest.py`:

```python
DECLARATION = Declaration(
    parallel=True,          # group this directory's tests per scenario for xdist
    uses_database=True,     # this scope opens a database (or nothing at all)
    requires=(...),         # dialect answers the fixtures depend on
    purpose=..., passes_means=..., fails_means=...,
)
```

`parallel=True` adds an `xdist_group` keyed by `(directory, scenario)`;
parallel runs must use `--dist=loadgroup`. `uses_database` defaults to `False`,
and a test that requests `database` / `schema` / `database_config` from an
undeclared scope is refused at collection time. The database name is derived
from the path below `feature/` / `benchmark/`, so two directories cannot collide
on one schema.

## [2. Capability-Based Test Selection](#2-capability-based-test-selection)

### Overview

Backend-specific capabilities that are not universal across every database
are expressed with exactly **two** generic pytest decorators, both defined in
`rhosocial.activerecord.testsuite.utils`:

| Decorator | Marker | Captures |
|-----------|--------|----------|
| `requires_protocol(ProtocolClass, method_name=None)` | `requires_protocol` | A capability expressed by a Protocol class on the dialect (optionally a specific `supports_*` method). |
| `requires_functions(*fn_names)` | `requires_functions` | A capability expressed by SQL function name(s) the dialect's `suggest_functions().functions` catalogue reports as available. |

Both expand to a single pytest marker; the runtime skip logic lives in
topic-level `conftest.py` files, which read the markers via
`request.node.get_closest_marker(...)`. When the required capability is not
supported, the test is skipped — not failed — on that backend.

Do **not** introduce per-feature alias markers (e.g. `requires_partition`,
`requires_cte`, `requires_json`). The two generic decorators are the only
capability markers in the codebase.

### Declaring a Protocol-class requirement

```python
from rhosocial.activerecord.backend.dialect.protocols import WindowFunctionSupport
from rhosocial.activerecord.testsuite.utils import requires_protocol

# Protocol-level requirement (any support)
@requires_protocol(WindowFunctionSupport)
def test_window_functions(order_fixtures):
    """Test requires window function support."""
    pass

# Specific method requirement
@requires_protocol(WindowFunctionSupport, "supports_window_functions")
def test_window_functions(order_fixtures):
    """Test requires the supports_window_functions capability."""
    pass
```

### Declaring a SQL-function requirement

```python
from rhosocial.activerecord.testsuite.utils import requires_functions

# Single function requirement
@requires_functions('json_array_insert')
def test_json_insert(json_fixtures):
    """Test requires the json_array_insert SQL function."""
    pass

# Multiple function requirements (all must be supported)
@requires_functions('json_array_insert', 'jsonb_array_insert')
def test_json_operations(json_fixtures):
    """Test requires multiple JSON SQL functions."""
    pass
```

### Capability Checking Process

```mermaid
sequenceDiagram
    participant Test as Test Function
    participant Marker as @requires_protocol / @requires_functions
    participant Conftest as topic conftest.py
    participant Dialect as Backend Dialect
    
    Test->>Marker: collect (marker attached)
    Conftest->>Dialect: inspect dialect Protocol / suggest_functions().functions
    Dialect-->>Conftest: True / False
    
    alt Capability Supported
        Conftest->>Test: proceed with test
    else Capability Not Supported
        Conftest->>Test: pytest.skip(reason)
    end
```

### Runtime vs Collection-Time Checking

Capability checks happen at **runtime**, after the directory fixtures have
configured the backend, because backend capabilities are only available once
the configured models are bound to a live backend for a given scenario.

- Topic-level `conftest.py` reads the marker during test execution
  (`request.node.get_closest_marker(...)`) and skips the test inline.
- Prefer the marker as the **single source of truth** for "this test requires
  capability X". Do **not** also re-check `supports_X()` in the test body;
  use inline `pytest.skip` only for scenario-local conditions.

### Fixtures vs Raw Objects Access Patterns

**Composite Fixtures Return Pattern:**
When fixtures return tuples of models (like `order_fixtures` returns
`(User, Order, OrderItem)`), the fixture must return a tuple even for a single
model, so the consuming test can index it consistently.

Fixture functions should therefore always return a tuple:

```python
# Correct — always a tuple, even for a single model
def tree_models(scenario):
    Node = configure_node(scenario)
    return (Node,)
```