import pytest

from core import db
from mcps import databases as tools
from services import database_data, database_engines, databases


def test_names_without_a_schema_take_the_one_the_call_names():
    [created, inserted, indexed, qualified] = database_data._effects_in(
        "CREATE TABLE things (id int); INSERT INTO things VALUES (1); CREATE INDEX by_id ON things (id); DELETE FROM other.things",
        "postgres",
        "shop",
    )
    assert (created["schema"], created["name"]) == ("shop", "things")
    assert (inserted["schema"], inserted["name"]) == ("shop", "things")
    assert indexed["schema"] is None
    assert qualified["schema"] == "other"


def test_every_engine_that_switches_schema_says_how():
    for engine, item in database_engines.ENGINES.items():
        switch = item["schema"]
        if switch is not None:
            assert "{schema}" in switch["session"], engine
            assert "{schema}" in switch.get("transaction", "{schema}"), engine


def test_an_engine_without_schemas_refuses_one(tmp_path):
    db.init_db()
    entry = databases.create({"name": "lite", "engine": "sqlite", "path": str(tmp_path / "plain.sqlite")})
    try:
        with pytest.raises(databases.DatabaseError) as refused:
            database_data.query(databases.Scope(entry["id"], None, "main"), "SELECT 1", False)
        assert refused.value.reason == database_data.NO_SCHEMA
        assert "write the schema before each name" in tools._failure(refused.value)
        assert database_data.query(databases.Scope(entry["id"]), "SELECT 1 AS one", False)["rows"] == [[1]]
    finally:
        databases.close(entry["id"])
        databases.remove(entry["id"])


def test_the_chat_block_names_the_schema():
    view = tools.query_view("mcp__cconnect__db_query", {"connection": "shop", "schema": "tenant_7", "sql": "SELECT 1"})
    assert view["query"]["schema"] == "tenant_7"
    assert tools.query_view("mcp__cconnect__db_query", {"connection": "shop", "sql": "SELECT 1"})["query"]["schema"] is None
