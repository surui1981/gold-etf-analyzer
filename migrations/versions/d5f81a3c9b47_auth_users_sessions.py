"""V0.75.0：认证骨架（users + sessions 表）

Revision ID: d5f81a3c9b47
Revises: 9e2f4a1b8c7d
Create Date: 2026-09-29 14:40:00.000000

迁移策略
--------
- 新建 ``users`` 表：``email`` 规范化小写 + **唯一索引**（防重复注册）；
  密码只存 bcrypt(cost=12) 哈希；``is_active`` 支持「禁用而不删数据」。
- 新建 ``sessions`` 表：主键为不透明随机串（cookie 值本身），
  ``user_id`` / ``expires_at`` / ``ix_sessions_user_revoked`` 三个索引覆盖
  「按 ID 取会话」「清理过期」「列出某用户在线设备」三条查询路径。
- **不建外键**：与 ``push_subscriptions`` 保持一致的取舍 —— SQLite 默认关闭
  ``PRAGMA foreign_keys``，外键形同注释却会在批量迁移时引入锁等待；
  归属关系由服务层保证（``sessions.user_id`` 只由 AuthService 写入）。
- **不改任何既有表**：本版是「认证骨架」，``user_id`` 透传到业务表
  属 V0.75.1 数据隔离，届时另一支迁移（含复合索引调整）单独处理。
- **不 seed 任何行**：单用户模式（``AUTH_ENABLED=false``）下 Users 表允许为空，
  请求以 ``LEGACY_USER_ID=1`` 运行，与 V0.74.3 行为一致。

回滚
----
``downgrade()`` 仅 drop 两张表；因本版未改动既有表，
既有的 ``accounts.user_id``（恒为 1）等历史数据**不受影响**，可安全回滚。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5f81a3c9b47"
down_revision: str | Sequence[str] | None = "9e2f4a1b8c7d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    ⚠ **V0.129.0 hotfix：`users` 表加了存在性守卫。**

    原实现是裸 ``op.create_table("users", ...)`` ⇒ 在**已经有** ``users`` 表的库上
    必炸 ``sqlite3.OperationalError: table users already exists``（已实测复现）。

    ⚠ **这不是假想**：生产库与开发 SQLite 的 ``users`` 表**早于本迁移**就存在
    （legacy 形状：``username`` + 无 ``role``），而它们的 ``alembic_version``
    却一路标到了 head ⇒ **版本号在骗人**（详见
    ``docs/engineering-audit.md`` §3.3 与 ``docs/engineering-plan.md`` §二 A）。

    ⇒ 加守卫后：表已存在就**跳过建表**，让后续的
    ``u3v4w5x6y7z_converge_users_shape`` 收敛它的形状。

    ⚠ 守卫只包住 ``users``（**不是**整个 ``upgrade()``）⇒
    ``sessions`` 表与它的三个索引**照建** —— 否则「users 已存在」会把
    sessions 一起跳过（实测：新库被 stamp 到本迁移之前再 upgrade 时
    会报 "no such table: sessions"）。

    ⚠ **存在性要在建表之前判断一次并记住**（``_users_exists``）——
    不能在建表之后再看（那时表已经在了 ⇒ 新建库的 ``ix_users_email``
    会被跳过，实测新建库的 users 表**没有唯一索引**）。
    """
    _users_exists = "users" in sa.inspect(op.get_bind()).get_table_names()
    if not _users_exists:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column(
                "email",
                sa.String(length=255),
                nullable=False,
                comment="登录名（小写）",
            ),
            sa.Column(
                "display_name",
                sa.String(length=64),
                nullable=False,
                server_default="",
                comment="展示名（顶栏 chip）",
            ),
            sa.Column(
                "password_hash",
                sa.String(length=255),
                nullable=False,
                comment="bcrypt 哈希，明文永不落库",
            ),
            sa.Column(
                "role",
                sa.String(length=16),
                nullable=False,
                server_default="member",
                comment="角色：owner（可管用户）/ member",
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
                comment="False = 已禁用（登录被拒 + 会话作废）",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column(
                "last_login_at",
                sa.DateTime(timezone=True),
                nullable=True,
                comment="最近一次登录成功时间",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    # unique=True + index=True 在 SQLAlchemy 侧生成的就是「唯一索引」，名称固定 ix_users_email。
    # ⚠ 只在**本次真的建了表**时才建：legacy 表已有 email 的唯一约束
    #    （uq_users_email）⇒ 再建会造成 email 上挂两重唯一性。
    #    形状统一由 u3v4w5x6y7z 负责。
    if not _users_exists:
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    # ⚠ sessions 同样加守卫（与 users 同类问题：历史库里它也早于本迁移存在）
    _sessions_exists = "sessions" in sa.inspect(op.get_bind()).get_table_names()
    if not _sessions_exists:
        op.create_table(
            "sessions",
            sa.Column(
                "id",
                sa.String(length=64),
                nullable=False,
                comment="不透明会话 ID（cookie 值本身）",
            ),
            sa.Column("user_id", sa.Integer(), nullable=False, comment="归属用户 users.id"),
            sa.Column(
                "expires_at",
                sa.DateTime(timezone=True),
                nullable=False,
                comment="过期时间（朴素 UTC，绝对过期）",
            ),
            sa.Column(
                "last_seen_at",
                sa.DateTime(timezone=True),
                nullable=True,
                comment="最近一次用该会话发请求的时间",
            ),
            sa.Column(
                "revoked_at",
                sa.DateTime(timezone=True),
                nullable=True,
                comment="非空 = 已撤销（登出 / 改密 / 禁用）",
            ),
            sa.Column("user_agent", sa.String(length=256), nullable=True),
            sa.Column("ip", sa.String(length=64), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    # ⚠ 同理：只在**本次真的建了表**时才建索引（否则 "index ... already exists"）
    if not _sessions_exists:
        op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
        op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])
        op.create_index("ix_sessions_user_revoked", "sessions", ["user_id", "revoked_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_sessions_user_revoked", table_name="sessions")
    op.drop_index("ix_sessions_expires_at", table_name="sessions")
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
