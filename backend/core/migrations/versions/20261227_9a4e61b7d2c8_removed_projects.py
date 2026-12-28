from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '9a4e61b7d2c8'
down_revision: Union[str, Sequence[str], None] = '7d3f18c2a9b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "project_meta"


def upgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(
            sa.Column("removed", sa.Boolean(), nullable=False, server_default=sa.false(), comment="Taken off the list with its chats kept, until it is added or used again")
        )


def downgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column("removed")
