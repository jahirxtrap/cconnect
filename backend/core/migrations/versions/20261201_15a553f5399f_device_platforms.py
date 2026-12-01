from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '15a553f5399f'
down_revision: Union[str, Sequence[str], None] = 'c3e2b6fe14b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "devices"
KEYS_TABLE = "app_store_connect_keys"
NOW = sa.text("(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")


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
        batch.add_column(sa.Column(
            "control_expires", sa.String(), nullable=True,
            comment="When the provisioning profile of the control this machine signed and installed on the iPhone expires, in UTC, so it is renewed before; NULL when the control came from elsewhere",
        ))
    op.create_table(
        KEYS_TABLE,
        sa.Column("key_id", sa.String(), primary_key=True, comment="App Store Connect API key ID the user created, which signs every request to Apple"),
        sa.Column("issuer_id", sa.String(), nullable=False, comment="Issuer ID of the team that owns the key"),
        sa.Column("private_key", sa.String(), nullable=False, comment="PEM contents of the key's .p8 file"),
        sa.Column("certificate_id", sa.String(), nullable=True, comment="App Store Connect ID of the development certificate this machine created with the key; NULL until the first control is signed"),
        sa.Column("certificate", sa.String(), nullable=True, comment="PEM development certificate this machine signs iPhone controls with, reused until it is about to expire"),
        sa.Column("certificate_key", sa.String(), nullable=True, comment="PEM private key of that development certificate"),
        sa.Column("certificate_expires", sa.String(), nullable=True, comment="When that development certificate expires, in UTC"),
        sa.Column("created_at", sa.String(), nullable=False, server_default=NOW, comment="When the key was given to this machine, in UTC"),
        comment="App Store Connect API key the Devices panel uses to sign and install the control on iPhones, and the development certificate it made with it",
    )


def downgrade() -> None:
    op.drop_table(KEYS_TABLE)
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column("control_expires")
        batch.drop_column("private_key")
        batch.drop_column("certificate")
        batch.drop_column("token")
        batch.drop_column("port")
        batch.drop_column("shared")
        batch.drop_column("platform")
