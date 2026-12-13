from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '8e41c07a5d92'
down_revision: Union[str, Sequence[str], None] = '15a553f5399f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KEYS_TABLE = "ssh_keys"
VPNS_TABLE = "vpns"
HOSTS_TABLE = "ssh_hosts"
NOW = sa.text("(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))")


def upgrade() -> None:
    op.create_table(
        KEYS_TABLE,
        sa.Column("id", sa.String(), primary_key=True, comment="Slug of the name the key was created with, used in the app's routes"),
        sa.Column("name", sa.String(), nullable=False, comment="Name the Connections panel shows"),
        sa.Column("algorithm", sa.String(), nullable=False, comment="SSH key algorithm, such as ssh-ed25519"),
        sa.Column("public_key", sa.String(), nullable=False, comment="Public key in OpenSSH's one-line format, the one copied to a host's authorized_keys"),
        sa.Column("private_key", sa.String(), nullable=False, comment="Private key in OpenSSH format, unencrypted so the server signs in without asking; it never leaves the server"),
        sa.Column("created_at", sa.String(), nullable=False, server_default=NOW, comment="When the key was created, in UTC"),
        comment="SSH keys created on the server for its SSH hosts; the private half never leaves it",
    )
    op.create_table(
        VPNS_TABLE,
        sa.Column("id", sa.String(), primary_key=True, comment="Slug of the name the VPN was added with, used in the app's routes"),
        sa.Column("name", sa.String(), nullable=False, comment="Name the Connections panel shows"),
        sa.Column("config", sa.String(), nullable=False, comment="WireGuard configuration ([Interface] and [Peer]) wireproxy runs, private key included; it never leaves the server"),
        sa.Column("claude", sa.Boolean(), nullable=False, server_default=sa.true(), comment="Whether Claude may connect it to reach the machines of that network"),
        sa.Column("created_at", sa.String(), nullable=False, server_default=NOW, comment="When the VPN was added, in UTC"),
        comment="WireGuard VPNs the server joins through wireproxy, in user space: only what goes through their proxy uses them, the server's own network never changes",
    )
    op.create_table(
        HOSTS_TABLE,
        sa.Column("id", sa.String(), primary_key=True, comment="Random hex id of the host"),
        sa.Column("name", sa.String(), nullable=False, comment="Name the panels show; the host itself when none was given"),
        sa.Column("host", sa.String(), nullable=False, comment="Address the server connects to"),
        sa.Column("port", sa.Integer(), nullable=False, server_default="22", comment="SSH port"),
        sa.Column("user", sa.String(), nullable=False, comment="User it signs in as"),
        sa.Column("password", sa.String(), nullable=True, comment="Password it signs in with; NULL when it uses a key"),
        sa.Column("key_id", sa.String(), nullable=True, comment="Id of the ssh_keys row it signs in with; NULL when it uses a password"),
        sa.Column("vpn_id", sa.String(), nullable=True, comment="Id of the vpns row the connection goes through; NULL for a direct connection"),
        sa.Column("claude", sa.Boolean(), nullable=False, server_default=sa.true(), comment="Whether Claude may run commands and open tunnels on it"),
        sa.Column("host_key", sa.String(), nullable=True, comment="Host key the server presented the first time, in OpenSSH format; a different one later is refused until the host is saved again"),
        sa.Column("os", sa.String(), nullable=True, comment="Operating system the host reported, for its icon; NULL until the first connection"),
        sa.Column("created_at", sa.String(), nullable=False, server_default=NOW, comment="When the host was added, in UTC"),
        sa.Column("updated_at", sa.String(), nullable=False, server_default=NOW, comment="When it was last saved, in UTC"),
        comment="SSH hosts saved on the server: its terminal opens them, and Claude reaches them when allowed",
    )


def downgrade() -> None:
    op.drop_table(HOSTS_TABLE)
    op.drop_table(VPNS_TABLE)
    op.drop_table(KEYS_TABLE)
