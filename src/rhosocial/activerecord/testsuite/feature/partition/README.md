# Partition Tests

Table-partitioning maintenance support.

This directory owns **no database**. A partition-maintenance suggestion is a
dialect answer about *how to spell an operation*: it takes a request and returns
expressions, and it never touches data. The dialect is therefore taken from an
unconnected backend instance built from the scenario, the way
``basic/expressions`` does (README section 12). Executing the chain against a
real server is the backend's own live probe, not this suite's.

## What is checked

Two files, split by the question they answer:

| File | Question |
|------|----------|
| `test_maintenance_contract.py` | does the answer have the shared *shape*? |
| `test_operation_matrix.py` | is the *content* one of the three reportable kinds, consistently? |

**Shape** (every backend, including one with no partitioning at all):

- one runtime-checkable protocol, one method, one decision point -- the
  operation is a *request field*, so a new operation adds no protocol;
- the answer is one frozen value whose ``status`` is ``satisfied`` or
  ``refused`` and whose ``state`` is ``valued`` / ``absorbed`` / ``absent``;
- every one of the nineteen operations gets an answer; silence is not an
  answer, and neither is a bare ``False`` or ``None`` (rule SUG-08);
- a ``valued`` answer carries an expression chain and no fallback; every other
  state carries no chain;
- a refusal is ``absent``, names at least one ``PartitionFallback`` member, and
  gives a reason a caller can show an operator;
- the request declares its properties; each one is reported by name, and only
  the requested ones are reported;
- the answer echoes the operation it was asked about and is reproducible.

**Content** (per backend, without asserting a specific answer):

- an operation is ``native`` (a chain to apply), ``refused`` (a fallback plus a
  reason), or ``satisfied-no-value`` (nothing to append); there is no fourth
  kind, and no backend may invent one;
- a native answer reports which property it honoured;
- an absorbed answer says the engine does the work, and why;
- a backend whose probes say there is no partition DDL to address refuses every
  operation -- it never fabricates a chain;
- narrowing a request narrows the report, never the decision.

## The nineteen operations

``build`` · ``add`` · ``drop`` · ``truncate`` · ``detach`` · ``attach`` ·
``exchange`` · ``split`` · ``merge`` · ``coalesce`` ·
``remove_partitioning`` · ``move`` · ``analyze`` · ``check`` · ``optimize`` ·
``rebuild`` · ``repair`` · ``retention`` · ``table_drop``.

``reorganize`` (MySQL/MariaDB) and ``switch`` (SQL Server) are *mechanisms* a
backend names in ``reason``/``alternatives`` when it uses one to reach an
intent; they are not operations of their own.