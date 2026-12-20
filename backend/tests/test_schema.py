from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from core import db, models, paths

OWN_TABLES = {"schema_migrations"}


def _scripts() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(paths.MIGRATIONS_DIR))
    return ScriptDirectory.from_config(config)


def _own(change) -> bool:
    return isinstance(change, tuple) and change[0] == "remove_table" and change[1].name in OWN_TABLES


def test_every_table_and_column_carries_a_comment():
    tables = models.Base.metadata.tables.values()
    missing = [table.name for table in tables if not table.comment]
    missing += [f"{table.name}.{column.name}" for table in tables for column in table.columns if not column.comment]
    assert missing == []


def test_migrations_form_one_line():
    assert len(_scripts().get_heads()) == 1


def test_every_migration_can_be_undone():
    assert [script.revision for script in _scripts().walk_revisions() if not callable(getattr(script.module, "downgrade", None))] == []


def test_the_models_mirror_the_migrations():
    db.init_db()
    with db.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, models.Base.metadata)
    assert [change for change in differences if not _own(change)] == []
