from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '6b2e9d0c4f71'
down_revision: Union[str, Sequence[str], None] = 'ffb4da81a87d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "mcp_sign_ins"
NOW = sa.text("(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("url", sa.String(), primary_key=True, comment="Address of the remote MCP server the sign-in is for; every server name that points there shares it"),
        sa.Column("client", sa.JSON(), nullable=True, comment="OAuth client CConnect registered with that server's authorization server, reused by every sign-in and refresh"),
        sa.Column("tokens", sa.JSON(), nullable=True, comment="Access and refresh tokens the server granted, with the epoch second the access token expires; empty once signed out"),
        sa.Column("updated_at", sa.String(), nullable=False, server_default=NOW, comment="When the client or the tokens last changed, in UTC"),
        comment="The one sign-in CConnect holds for each remote MCP server, used by the CLI of every account through the local proxy",
    )


def downgrade() -> None:
    op.drop_table(TABLE)
