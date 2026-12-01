from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '15a553f5399f'
down_revision: Union[str, Sequence[str], None] = 'c3e2b6fe14b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "devices"


def upgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column(
            "platform", sa.String(), nullable=False, server_default="android",
            comment="android or ios: an Android device is reached through adb, an iPhone through go-ios and WebDriverAgent",
        ))
        batch.add_column(sa.Column(
            "shared", sa.Boolean(), nullable=False, server_default=sa.false(),
            comment="An iPhone by cable whose control also answers other machines on the network, not only this one",
        ))
        batch.add_column(sa.Column(
            "port", sa.Integer(), nullable=True,
            comment="Port an iPhone by cable offers its control on, kept so a server that saved its address reaches it again; NULL until first offered",
        ))
        batch.add_column(sa.Column(
            "token", sa.String(), nullable=True,
            comment="Secret an iPhone's control demands: the one this machine hands out for an iPhone by cable, or the one another server gave when paired; NULL for Android",
        ))
        batch.add_column(sa.Column(
            "certificate", sa.String(), nullable=True,
            comment="PEM TLS certificate of an iPhone's control: the one this machine serves for an iPhone by cable, or the one another server presented when paired, which every later connection must present; NULL for Android",
        ))
        batch.add_column(sa.Column(
            "private_key", sa.String(), nullable=True,
            comment="PEM private key of the certificate this machine serves for an iPhone by cable; NULL otherwise",
        ))


def downgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column("private_key")
        batch.drop_column("certificate")
        batch.drop_column("token")
        batch.drop_column("port")
        batch.drop_column("shared")
        batch.drop_column("platform")
