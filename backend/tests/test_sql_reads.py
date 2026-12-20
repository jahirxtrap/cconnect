import pytest

from services import database_data

READS = [
    ("sqlite", "SELECT * FROM users"),
    ("postgres", "SELECT 1 UNION SELECT 2"),
    ("postgres", "WITH recent AS (SELECT * FROM orders) SELECT * FROM recent"),
    ("mysql", "SHOW TABLES"),
    ("mysql", "DESCRIBE users"),
    ("sqlite", "PRAGMA table_info(users)"),
    ("postgres", "EXPLAIN SELECT * FROM users"),
    ("postgres", "EXPLAIN (FORMAT JSON) SELECT * FROM users"),
    ("postgres", "EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM users"),
]

WRITES = [
    ("sqlite", "INSERT INTO users VALUES (1)"),
    ("postgres", "UPDATE users SET name = 'x'"),
    ("postgres", "DELETE FROM users"),
    ("postgres", "WITH gone AS (DELETE FROM users RETURNING *) SELECT * FROM gone"),
    ("postgres", "SELECT * INTO copied FROM users"),
    ("tsql", "SELECT * INTO copied FROM users"),
    ("postgres", "EXPLAIN ANALYZE DELETE FROM users"),
    ("postgres", "EXPLAIN (ANALYZE, BUFFERS) DELETE FROM users"),
    ("postgres", "EXPLAIN (FORMAT ')') SELECT 1; DELETE FROM users"),
    ("postgres", "EXPLAIN (ANALYZE /* ) SELECT 1 */) DELETE FROM users"),
    ("postgres", "EXPLAIN (ANALYZE /* ) SELECT 1 -- */) DELETE FROM users"),
    ("postgres", "EXPLAIN (ANALYZE, COSTS (off)) DELETE FROM users"),
    ("postgres", 'EXPLAIN (FORMAT ")") DELETE FROM users'),
    ("sqlite", "PRAGMA journal_mode = WAL"),
    ("postgres", "CREATE TABLE notes (id int)"),
    ("postgres", "ALTER TABLE users ADD COLUMN age int"),
    ("postgres", "DROP TABLE users"),
    ("postgres", "TRUNCATE users"),
    ("mysql", "GRANT ALL ON *.* TO someone"),
    ("postgres", "VACUUM"),
    ("postgres", "this is not sql at all"),
]


@pytest.mark.parametrize(("dialect", "statement"), READS)
def test_reading_statements(dialect, statement):
    assert database_data.reads(statement, dialect)


@pytest.mark.parametrize(("dialect", "statement"), WRITES)
def test_anything_else_writes(dialect, statement):
    assert not database_data.reads(statement, dialect)


def test_statements_split_on_semicolons_outside_strings():
    found = database_data.statements("SELECT 1; SELECT ';' ;\nSELECT 2;", "postgres")
    assert found == ["SELECT 1", "SELECT ';'", "SELECT 2"]


def test_no_statements_in_blank_text():
    assert database_data.statements("  ;  ;", "sqlite") == []
