# Backend suggestion scenarios

This directory tests the **four suggestion groups together**. Each group has
its own contract elsewhere (types in `basic/ddl`, DML returning in
`basic/dml`); what is tested here is that the answers agree with each other and
with what the server actually does.

| File | Groups | What it proves |
|---|---|---|
| `test_type_triad_lifecycle.py` | data types | one bare field is declared, bound and read back through the three suggestion tables |
| `test_generated_key_lifecycle.py` | generated key + DML returning | the DDL answer is the mechanism in the table, the INSERT gets a key, and the read-back plan is a mechanism that can return it |
| `test_function_over_typed_columns.py` | functions + data types | the concatenation answer is in the function catalogue, renders, and executes |
| `test_suggestion_shape.py` | all four (no database) | a preference is honoured or refused (never silently replaced); a read-back mechanism does not rest on a key the DDL declines; the catalogue is a supported set |

## Fixtures

`fixtures/suggestion_models.py` defines three models and
`fixtures/operations.py` declares their tables. The bare-field model uses a
small, universally storable subset of `FRAMEWORK_PYTHON_TYPES`: the type
contract already covers all 26 keys, while this suite only needs a value that
every backend can store and return unchanged.

The directory creates its three tables before each test and drops them after,
so identity state resets for every generated-key test.

## Execution level

Level 1 (`basic`-adjacent): these are core contracts every backend integration
is expected to pass. A failure is a suggestion that disagrees with its own
backend; a skip is a documented missing mechanism (for example a dialect with
no read-back), never a diluted assertion.
