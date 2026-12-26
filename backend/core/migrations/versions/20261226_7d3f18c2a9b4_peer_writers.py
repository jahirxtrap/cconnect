from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7d3f18c2a9b4'
down_revision: Union[str, Sequence[str], None] = 'c41d7a90e6b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "peer_writers"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("message_id", sa.String(), primary_key=True, comment="Id the message carries, the same in the transcript of the chat that got it"),
        sa.Column("sender", sa.String(), nullable=False, comment="Transcript id of the chat that wrote it"),
        comment="Which chat wrote each message between chats, so the row of the one that got it opens that chat",
    )


def downgrade() -> None:
    op.drop_table(TABLE)
