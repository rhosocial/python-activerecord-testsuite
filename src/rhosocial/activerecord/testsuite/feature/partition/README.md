# Partition Tests

Table-partitioning maintenance support.

This directory owns **no database**. A partition-maintenance suggestion is a
dialect answer about *how to spell an operation*: it takes a request and returns
expressions, and it never touches data. The dialect is therefore taken from an
unconnected backend instance built from the scenario, the way
``basic/expressions`` does (README section 12). Executing the chain against a
real server is the backend's own live probe, not this suite's.

## The contract

One operation = one request class = one protocol = one method = one value
class. A backend either implements an operation's protocol or it does not:
absence is a **structural skip**, never an ``absent`` value. The resolution
layer (``resolve_partition_suggestion``) is keyed by the request class and
returns ``implemented`` plus the typed answer.

| ID | Assertion |
|----|-----------|
| C0 | every ``PartitionOperation`` has exactly one ``Partition<Operation>Request``, one ``Partition<Op>SuggestionSupport`` protocol and one ``suggest_partition_<op>`` method taking that request |
| C1 | every value class is a frozen dataclass whose fields are exactly ``status/state/operations/alternatives/property_reports``; ``alternatives`` is a ``PartitionOperation`` tuple |
| C2 | ``valued`` carries a chain; ``absorbed``/``absent`` carry none; ``refused`` is ``absent`` with non-empty ``alternatives`` |
| C3 | an implemented answer reports every property in ``request.requested`` |
| C4 | protocol present -> ``implemented=True`` and the answer is that operation's value class; protocol missing -> ``implemented=False`` and ``answer=None`` |
| C5 | ``table_drop`` is answerable on every dialect, including SQLite and Dummy |
| C6 | no family protocol and no ``suggest_partition_maintenance`` method exists |
| C7 | version-matrix cases belong to each backend's own tests (only a backend knows its engine version) |

## What is checked

| File | Question |
|------|----------|
| `test_maintenance_contract.py` | does the answer have the shared *shape* (C0-C6)? |
| `test_operation_matrix.py` | is the *content* one of the three reportable kinds, consistently? |

**Content** (per backend, without asserting a specific answer):

- an implemented operation is ``native`` (a chain to apply), ``refused`` (an
  ``absent`` value plus alternatives), or ``satisfied-no-value`` (nothing to
  append); there is no fourth kind;
- a refusal names ``PartitionOperation`` members, not free text;
- an absorbed answer carries no chain;
- the same request yields the same answer twice.

## The twenty-six operations

Parent partitions: ``build`` · ``add`` · ``drop`` · ``truncate`` · ``detach`` ·
``attach`` · ``exchange`` · ``split`` · ``merge`` · ``coalesce`` ·
``remove_partitioning`` · ``move`` · ``analyze`` · ``check`` · ``optimize`` ·
``rebuild`` · ``repair`` · ``retention`` · ``table_drop``.

Subpartitions: ``sub_add`` · ``sub_drop`` · ``sub_split`` · ``sub_merge`` ·
``sub_move`` · ``sub_exchange`` · ``sub_coalesce``.

``reorganize`` (MySQL/MariaDB) and ``switch`` (SQL Server) are *mechanisms* a
backend uses to reach an intent; they are not operations of their own.
