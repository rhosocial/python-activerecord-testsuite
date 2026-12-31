# Test Suite Documentation

This documentation provides comprehensive guides for using the test suite.

## Table of Contents
- [1. Introduction](#1-introduction)
- [2. Getting Started for Backend Developers](#2-getting-started-for-backend-developers)

## [1. Introduction](#1-introduction)

Welcome to the ActiveRecord Test Suite. This package provides a standardized testing contract for all database backends integrating with the `rhosocial-activerecord` library.

The primary goal is to ensure that every backend, whether official or third-party, behaves consistently and correctly according to the core library's expectations. The suite is built on three pillars:

- **Feature Tests**: Validate individual, atomic functionalities (e.g., CRUD operations, query methods, field types).
- **Real-world Scenarios**: Simulate complex business logic to test interactions between different components.
- **Benchmark Tests**: Measure and compare performance metrics across different backends.

**Important**: This test suite contains only the test logic and shared fixture contracts; it does not manage your database environment. A backend provides `backend_scenario`, directory-level fixtures and schema setup for its own test environment. The backend suggestion contracts are documented in `src/rhosocial/activerecord/testsuite/feature/backend/suggestion/README.md`.

### Architecture Overview

The test suite and backend relationship follows a clear separation of concerns:

```mermaid
graph TB
    subgraph "Backend Packages" 
        direction TB
        MYSQL[rhosocial-activerecord-mysql<br/>- Backend implementation<br/>- Schema definitions<br/>- Backend-specific tests]
        DEFAULT[rhosocial-activerecord<br/>- Default backend<br/>- Core functionality<br/>- Backend-specific tests]
    end

    subgraph "Testsuite Package" 
        direction TB
        TS[rhosocial-activerecord-testsuite<br/>- Standardized test contracts<br/>- Feature tests<br/>- Real-world scenarios<br/>- Performance benchmarks]
    end

    subgraph "Backend Developer Responsibilities" 
        direction TB
        PROVIDER[Define backend_scenario<br/>- Parametrize backend classes<br/>- Provide config factories<br/>- Reset the database]
        SCHEMA[Directory fixtures<br/>- Set up database schemas<br/>- Configure test models<br/>- Provide shared fixtures]
        REPORT[Generate compatibility reports<br/>- Run standardized tests<br/>- Track compatibility scores]
    end

    subgraph "Testsuite Author Responsibilities" 
        direction TB
        TESTDEF[Test Definition<br/>- Write backend-agnostic<br/>  test functions<br/>- Define test contracts<br/>- Provide test utilities]
        MARKER[Test Marking<br/>- Standard pytest markers<br/>- Categorization system<br/>- Feature identification]
        UTIL[Test Utilities<br/>- Shared conftest fixtures<br/>- Helper functions<br/>- Declarations]
    end

    %% Relationship arrows
    MYSQL -.->|uses| TS
    DEFAULT -.->|uses| TS
    PROVIDER -->|fulfills| TS
    SCHEMA -->|supports| TS
    REPORT -->|verifies| TS
    TESTDEF -->|provides| TS
    MARKER -->|organizes| TS
    UTIL -->|facilitates| TS

    style TS fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style MYSQL fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
    style DEFAULT fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
    style PROVIDER fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style SCHEMA fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style REPORT fill:#e8f5e8,stroke:#1b5e20,stroke-width:2px
    style TESTDEF fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style MARKER fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style UTIL fill:#fff3e0,stroke:#e65100,stroke-width:2px
```

### Testing Layer Architecture

```mermaid
graph LR
    subgraph "Testsuite Layer"
        TEST[Test Functions<br/>Backend-agnostic logic]
        IFACE[Shared conftest & fixtures<br/>Contract definitions]
        CAPS[Capability Markers<br/>requires_protocol / requires_functions]
    end
    
    subgraph "Backend Layer"
        PROV[backend_scenario +<br/>directory fixtures]
        SCHEMA[SQL Schemas<br/>Database structure]
        DIALECT[Dialect<br/>Protocols & supported functions]
    end
    
    subgraph "Database Layer"
        DB[(Database<br/>SQLite/MySQL/PostgreSQL)]
    end
    
    TEST -->|uses| IFACE
    TEST -->|requires| CAPS
    IFACE -->|implemented by| PROV
    CAPS -->|checked against| DIALECT
    PROV -->|creates| SCHEMA
    PROV -->|configures models with| DIALECT
    SCHEMA -->|executed on| DB
    DIALECT -->|describes| DB
```

### Responsibilities Division

#### Testsuite Authors MUST:
- Write backend-agnostic test logic
- Define shared fixtures and directory declarations
- Keep one copy of every test body; backends bridge it, never fork it
- NEVER assume backend-specific features
- NEVER write SQL directly in tests
- Document required capabilities using `requires_protocol` / `requires_functions`

#### Backend Developers MUST:
- Define `backend_scenario` (the only required contract)
- Provide directory-level `database` / `schema` fixtures
- Create backend-specific schema setup where the suite needs it
- Handle database connection and cleanup
- Import the testsuite into your own `tests/` tree via thin bridge files

### Fixture Responsibilities

The fixture layer is what a backend implements. `backend_scenario` is a
parametrized fixture: each parameter is one scenario (backend class,
configuration factory, database reset). Directory-level `conftest.py` files then
provide:

1. **Environment preparation** (setup):
   - Creating database schemas (tables, indexes, constraints)
   - Establishing database connections
   - Configuring test models with backend-specific implementations

2. **Environment cleanup** (teardown):
   - Dropping test tables
   - Closing cursors properly
   - Disconnecting from the database

**Critical: Cleanup Order**

Cleanup MUST happen in the correct order to avoid issues:

```
Correct Order:
1. Execute DROP TABLE statements (cleanup data)
2. Close all cursors
3. Disconnect from database

Incorrect Order:
1. Disconnect first  ❌
2. Then try to cleanup  ❌ (connection already closed!)
```

**Why This Matters:**

Different backends have different requirements:

- **MySQL Async**: Closing connection before cursors can cause `RuntimeError: Set changed size during iteration` (due to WeakSet modification during iteration)
- **Table Conflicts**: Not dropping tables can cause "table already exists" errors
- **Data Contamination**: Not cleaning up can cause context-dependent tests to fail
- **Connection Issues**: Improper cleanup can leave dangling connections, causing resource exhaustion

**Implementation shape:**

```python
@pytest.fixture
def schema(backend_scenario):
    backend = backend_scenario.backend_class(
        connection_config=backend_scenario.make_config("")
    )
    backend.connect()
    try:
        create_tables(backend)
        yield backend
    finally:
        drop_tables(backend)   # data first
        backend.disconnect()   # connection last
```

### Division of Labor

| Component | Testsuite | Backend |
|-----------|-----------|---------|
| Test logic | ✅ Defines | Uses |
| Shared fixtures and declarations | ✅ Defines | Consumes |
| Database setup | Defines the contract | ✅ Implements |
| Model configuration | Defines shared models | ✅ Provides backend models |
| Cleanup/teardown | Defines the contract | ✅ Implements |
| Capability handling | Defines requirements via `requires_protocol` / `requires_functions` | ✅ Implements dialect protocols & functions |

## [2. Getting Started for Backend Developers](#2-getting-started-for-backend-developers)

To use this test suite to validate your custom database backend, follow these steps:

### Prerequisites

- A working database backend implementation that inherits from `rhosocial.activerecord.backend.StorageBackend`.
- Your backend package should be installable in the test environment.
- Your backend must define `backend_scenario` and provide the directory-level fixtures and schema setup the suite declares.

### Installation

Add `rhosocial-activerecord-testsuite` as a development dependency in your backend's `pyproject.toml`:

```toml
[project.optional-dependencies]
dev = [
    "rhosocial-activerecord-testsuite",
    "pytest-cov"
]
```