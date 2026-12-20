from mcps import databases
from services import database_data

USERS = {"action": "updated", "object": "table", "schema": None, "name": "users"}


def _result(*items: dict, wrote: bool = False) -> dict:
    return {"results": list(items), "elapsed": 12, "wrote": wrote, "transaction": wrote}


def _rows(columns: list, rows: list, more: bool = False) -> dict:
    return {"kind": database_data.ROWS, "columns": columns, "rows": rows, "more": more, "effect": None, "affected": None}


def test_rows_survive_the_text_claude_reads():
    rows = [
        [1, "tab\there", None],
        [2, "line\nbreak and \\ backslash", {"nested": [1, 2]}],
        [3, "\\N", True],
        [4, "ñandú 東京", ""],
    ]
    [read] = databases.statements_of(databases.render(_result(_rows(["id", "note", "extra"], rows)), 0))
    assert read["kind"] == database_data.ROWS
    assert read["columns"] == ["id", "note", "extra"]
    assert read["rows"] == [
        ["1", "tab\there", None],
        ["2", "line\nbreak and \\ backslash", '{"nested":[1,2]}'],
        ["3", "\\N", "true"],
        ["4", "ñandú 東京", ""],
    ]
    assert read["more"] is False


def test_a_partial_page_says_there_is_more():
    text = databases.render(_result(_rows(["id"], [[1], [2]], more=True)), 40)
    assert "more from offset 42" in text
    assert databases.statements_of(text)[0]["more"] is True


def test_changed_rows_keep_their_count_and_returned_rows():
    plain = {"kind": database_data.CHANGED, "effect": USERS, "affected": 3, "columns": None, "rows": None}
    returned = {"kind": database_data.CHANGED, "effect": USERS, "affected": 5, "columns": ["id"], "rows": [[7], [8]]}
    first, second = databases.statements_of(databases.render(_result(plain, returned, wrote=True), 0))
    assert (first["index"], first["kind"], first["affected"], first["rows"]) == (1, database_data.CHANGED, 3, None)
    assert (second["index"], second["affected"], second["rows"], second["more"]) == (2, 5, [["7"], ["8"]], True)


def test_a_created_table_keeps_its_columns():
    created = {"action": "created", "object": "table", "schema": "main", "name": "notes"}
    structure = [
        {"name": "id", "type": "INTEGER", "primary_key": True, "nullable": False, "auto": True, "default": None},
        {"name": "body", "type": "TEXT", "primary_key": False, "nullable": True, "auto": False, "default": "''"},
    ]
    item = {"kind": database_data.STRUCTURE, "effect": created, "structure": structure, "changes": None}
    [read] = databases.statements_of(databases.render(_result(item, wrote=True), 0))
    assert read["kind"] == database_data.STRUCTURE
    assert read["structure"] == structure
