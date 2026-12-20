"""Add reseller user identities, sessions, and tenant ownership.

Revision ID: 0003_user_rbac_foundation
Revises: 0002_bot_admin_allowlist
"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_user_rbac_foundation"
down_revision = "0002_bot_admin_allowlist"
branch_labels = None
depends_on = None


def _index_exists(bind, table_name: str, index_name: str) -> bool:
    return any(item["name"] == index_name for item in inspect(bind).get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.String(36), nullable=False),
            sa.Column("username", sa.String(64), nullable=False),
            sa.Column("email", sa.String(255), nullable=True),
            sa.Column("phone", sa.String(20), nullable=True),
            sa.Column("password_hash", sa.String(255), nullable=True),
            sa.Column("role", sa.String(32), server_default="reseller", nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("must_reset_password", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    for name, columns, unique in (
        ("ix_users_username", ["username"], True),
        ("ix_users_email", ["email"], True),
        ("ix_users_phone", ["phone"], True),
        ("ix_users_role", ["role"], False),
    ):
        if not _index_exists(bind, "users", name):
            op.create_index(name, "users", columns, unique=unique)

    if "user_sessions" not in set(inspect(bind).get_table_names()):
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.String(36), nullable=False),
            sa.Column("user_id", sa.String(36), nullable=False),
            sa.Column("refresh_jti", sa.String(64), nullable=False),
            sa.Column("token_family_id", sa.String(36), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("replaced_by_jti", sa.String(64), nullable=True),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(512), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_sessions_user_id", ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    for name, columns, unique in (
        ("ix_user_sessions_user_id", ["user_id"], False),
        ("ix_user_sessions_refresh_jti", ["refresh_jti"], True),
        ("ix_user_sessions_token_family_id", ["token_family_id"], False),
    ):
        if not _index_exists(bind, "user_sessions", name):
            op.create_index(name, "user_sessions", columns, unique=unique)

    tenant_columns = {c["name"] for c in inspect(bind).get_columns("tenants")}
    if "owner_user_id" not in tenant_columns:
        with op.batch_alter_table("tenants") as batch:
            batch.add_column(sa.Column("owner_user_id", sa.String(36), nullable=True))
            batch.create_foreign_key(
                "fk_tenants_owner_user_id", "users", ["owner_user_id"], ["id"], ondelete="RESTRICT"
            )
    if not _index_exists(bind, "tenants", "ix_tenants_owner_user_id"):
        op.create_index("ix_tenants_owner_user_id", "tenants", ["owner_user_id"], unique=True)

    audit_columns = {c["name"] for c in inspect(bind).get_columns("audit_events")}
    if "actor_user_id" not in audit_columns:
        with op.batch_alter_table("audit_events") as batch:
            batch.add_column(sa.Column("actor_user_id", sa.String(36), nullable=True))
            batch.create_foreign_key(
                "fk_audit_events_actor_user_id", "users", ["actor_user_id"], ["id"], ondelete="SET NULL"
            )
    if not _index_exists(bind, "audit_events", "ix_audit_events_actor_user_id"):
        op.create_index("ix_audit_events_actor_user_id", "audit_events", ["actor_user_id"])

    # Backfill one locked, password-less account per legacy tenant. Existing status is untouched.
    tenants = sa.table(
        "tenants",
        sa.column("id", sa.String(36)),
        sa.column("slug", sa.String(64)),
        sa.column("owner_user_id", sa.String(36)),
    )
    users = sa.table(
        "users",
        sa.column("id", sa.String(36)),
        sa.column("username", sa.String(64)),
        sa.column("password_hash", sa.String(255)),
        sa.column("role", sa.String(32)),
        sa.column("is_active", sa.Boolean()),
        sa.column("must_reset_password", sa.Boolean()),
    )
    rows = bind.execute(
        sa.select(tenants.c.id, tenants.c.slug).where(tenants.c.owner_user_id.is_(None))
    ).fetchall()
    for row in rows:
        tenant_id = str(row.id)
        user_id = str(uuid4())
        base = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in (row.slug or "tenant"))
        username = f"reseller_{base}"[:55]
        if bind.execute(sa.select(users.c.id).where(users.c.username == username)).first():
            username = f"reseller_{tenant_id.replace('-', '')[:20]}"
        bind.execute(
            users.insert().values(
                id=user_id,
                username=username,
                password_hash=None,
                role="reseller",
                is_active=False,
                must_reset_password=True,
            )
        )
        bind.execute(tenants.update().where(tenants.c.id == tenant_id).values(owner_user_id=user_id))


def downgrade() -> None:
    bind = op.get_bind()
    if "audit_events" in inspect(bind).get_table_names():
        columns = {c["name"] for c in inspect(bind).get_columns("audit_events")}
        if "actor_user_id" in columns:
            if _index_exists(bind, "audit_events", "ix_audit_events_actor_user_id"):
                op.drop_index("ix_audit_events_actor_user_id", table_name="audit_events")
            with op.batch_alter_table("audit_events") as batch:
                batch.drop_constraint("fk_audit_events_actor_user_id", type_="foreignkey")
                batch.drop_column("actor_user_id")

    if "tenants" in inspect(bind).get_table_names():
        columns = {c["name"] for c in inspect(bind).get_columns("tenants")}
        if "owner_user_id" in columns:
            if _index_exists(bind, "tenants", "ix_tenants_owner_user_id"):
                op.drop_index("ix_tenants_owner_user_id", table_name="tenants")
            with op.batch_alter_table("tenants") as batch:
                batch.drop_constraint("fk_tenants_owner_user_id", type_="foreignkey")
                batch.drop_column("owner_user_id")

    for table, index in (
        ("user_sessions", "ix_user_sessions_token_family_id"),
        ("user_sessions", "ix_user_sessions_refresh_jti"),
        ("user_sessions", "ix_user_sessions_user_id"),
        ("users", "ix_users_role"),
        ("users", "ix_users_phone"),
        ("users", "ix_users_email"),
        ("users", "ix_users_username"),
    ):
        if table in inspect(bind).get_table_names() and _index_exists(bind, table, index):
            op.drop_index(index, table_name=table)
    if "user_sessions" in inspect(bind).get_table_names():
        op.drop_table("user_sessions")
    if "users" in inspect(bind).get_table_names():
        op.drop_table("users")
