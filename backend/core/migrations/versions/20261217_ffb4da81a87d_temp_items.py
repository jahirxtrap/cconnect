from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'ffb4da81a87d'
down_revision: Union[str, Sequence[str], None] = '8e41c07a5d92'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "temp_items"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("path", sa.String(), primary_key=True, comment="Shared-relative path of a file or folder directly inside a project's temp folder"),
        sa.Column("expires_at", sa.String(), nullable=False, comment="When the server deletes it, in UTC"),
        sa.Column("chosen", sa.Boolean(), nullable=False, server_default=sa.false(), comment="Whether a person or Claude set that time; one left to the default moves later when its contents change"),
        comment="When each item in a project's temp shared folder is deleted",
    )


def downgrade() -> None:
    op.drop_table(TABLE)
