# src/rhosocial/activerecord/testsuite/feature/basic/update_all_json/test_update_all_json_list_async.py
"""The async twin of the bulk-update document contract.

Same table, same declarations, same statements: only the call shape differs, so
a one-sided drift between the two tracks surfaces here rather than in a
backend's own tree.
"""


async def _row(model, name, artifacts, items):
    row = model(name=name, artifacts=artifacts, items=items)
    await row.save()
    return row


async def test_an_empty_list_replaces_the_stored_documents(async_json_row_class):
    await _row(async_json_row_class, "empty-artifacts", [{"name": "sheet"}], [{"name": "initial"}])

    affected = (
        await async_json_row_class.query()
        .where(async_json_row_class.c.name == "empty-artifacts")
        .update_all({"artifacts": []})
    )

    assert affected == 1
    stored = (
        await async_json_row_class.query()
        .where(async_json_row_class.c.name == "empty-artifacts")
        .one()
    )
    assert stored.artifacts == []
    assert stored.items == [{"name": "initial"}]


async def test_a_non_empty_list_replaces_the_stored_documents(async_json_row_class):
    await _row(async_json_row_class, "filled", [], [])

    await async_json_row_class.query().where(async_json_row_class.c.name == "filled").update_all(
        {
            "artifacts": [{"name": "sheet"}, {"name": "chart"}],
            "items": [{"name": "custom-column"}],
        }
    )

    stored = await async_json_row_class.query().where(async_json_row_class.c.name == "filled").one()
    assert stored.artifacts == [{"name": "sheet"}, {"name": "chart"}]
    assert stored.items == [{"name": "custom-column"}]


async def test_the_column_name_reaches_the_same_field(async_json_row_class):
    """A bulk update accepts the column name where the field maps to another."""
    await _row(async_json_row_class, "mapped", [], [{"name": "old"}])

    await async_json_row_class.query().where(async_json_row_class.c.name == "mapped").update_all(
        {"items_json": [{"name": "new"}]}
    )

    stored = await async_json_row_class.query().where(async_json_row_class.c.name == "mapped").one()
    assert stored.items == [{"name": "new"}]


async def test_a_sql_expression_is_carried_without_conversion(async_json_row_class):
    """A column expression is a statement, not a value to convert."""
    await _row(async_json_row_class, "expression", [{"name": "kept"}], [])

    await async_json_row_class.query().where(
        async_json_row_class.c.name == "expression"
    ).update_all({"name": async_json_row_class.c.name})

    stored = (
        await async_json_row_class.query().where(async_json_row_class.c.name == "expression").one()
    )
    assert stored.name == "expression"
    assert stored.artifacts == [{"name": "kept"}]
