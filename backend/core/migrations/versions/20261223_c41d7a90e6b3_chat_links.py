from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c41d7a90e6b3'
down_revision: Union[str, Sequence[str], None] = '6b2e9d0c4f71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GRANTS = "peer_grants"
MESSAGES = "peer_messages"
NOW = sa.text("(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")


def upgrade() -> None:
    op.create_table(
        GRANTS,
        sa.Column("sender", sa.String(), primary_key=True, comment="Transcript id of the chat whose messages are let through"),
        sa.Column("receiver", sa.String(), primary_key=True, comment="Transcript id of the chat that gets them without asking"),
        sa.Column("granted_at", sa.String(), nullable=False, server_default=NOW, comment="When the user allowed it, in UTC"),
        comment="Pairs of chats the user always lets message each other's way, although their permission modes differ",
    )
    op.create_table(
        MESSAGES,
        sa.Column("tool_use_id", sa.String(), primary_key=True, comment="SendMessage call that sent it, as the sender's transcript names it"),
        sa.Column("sender", sa.String(), nullable=False, comment="Transcript id of the chat that wrote it"),
        sa.Column("receiver", sa.String(), nullable=False, comment="Transcript id of the chat it went to, which the transcript names only by a title that can change"),
        comment="Which chat each message between chats went to, so its row opens that chat",
    )


def downgrade() -> None:
    op.drop_table(MESSAGES)
    op.drop_table(GRANTS)
