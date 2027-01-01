# src/rhosocial/activerecord/testsuite/feature/basic/update_all_json/test_update_all_json_list.py
"""A bulk update on a JSON document column keeps the stored list.

The column is declared as a JSON document while the field's Python type is a
list, so the two write paths -- ``save()`` and ``update_all()`` -- have to
agree on what reaches the driver: a document, not a container. Every assertion
here reads the row back, so a backend that stores the value as text and one
that refuses a container are both judged by the same statement.
"""


def _row(model, name, artifacts, items):
    row = model(name=name, artifacts=artifacts, items=items)
    row.save()
    return row


def test_an_empty_list_replaces_the_stored_documents(json_row_class):
    _row(json_row_class, "empty-artifacts", [{"name": "sheet"}], [{"name": "initial"}])

    affected = (
        json_row_class.query()
        .where(json_row_class.c.name == "empty-artifacts")
        .update_all({"artifacts": []})
    )

    assert affected == 1
    stored = json_row_class.query().where(json_row_class.c.name == "empty-artifacts").one()
    assert stored.artifacts == []
    # The untouched sibling keeps its value: a bulk update names its columns.
    assert stored.items == [{"name": "initial"}]


def test_a_non_empty_list_replaces_the_stored_documents(json_row_class):
    _row(json_row_class, "filled", [], [])

    json_row_class.query().where(json_row_class.c.name == "filled").update_all(
        {
            "artifacts": [{"name": "sheet"}, {"name": "chart"}],
            "items": [{"name": "custom-column"}],
        }
    )

    stored = json_row_class.query().where(json_row_class.c.name == "filled").one()
    assert stored.artifacts == [{"name": "sheet"}, {"name": "chart"}]
    assert stored.items == [{"name": "custom-column"}]


def test_the_column_name_reaches_the_same_field(json_row_class):
    """A bulk update accepts the column name where the field maps to another."""
    _row(json_row_class, "mapped", [], [{"name": "old"}])

    json_row_class.query().where(json_row_class.c.name == "mapped").update_all(
        {"items_json": [{"name": "new"}]}
    )

    stored = json_row_class.query().where(json_row_class.c.name == "mapped").one()
    assert stored.items == [{"name": "new"}]


def test_a_sql_expression_is_carried_without_conversion(json_row_class):
    """A column expression is a statement, not a value to convert."""
    _row(json_row_class, "expression", [{"name": "kept"}], [])

    json_row_class.query().where(json_row_class.c.name == "expression").update_all(
        {"name": json_row_class.c.name}
    )

    stored = json_row_class.query().where(json_row_class.c.name == "expression").one()
    assert stored.name == "expression"
    assert stored.artifacts == [{"name": "kept"}]
