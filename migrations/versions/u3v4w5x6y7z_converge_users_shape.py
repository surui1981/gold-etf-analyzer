"""收敛 ``users`` 表形状 → 与 ORM / 迁移链一致（V0.129.0）。

背景
----
V0.128.8 的实跑审计查出：生产 MySQL 与开发 SQLite 的 ``users`` 表
**与 ORM 声明不一致** ⇒ 三个端点在生产返回 500（``Unknown column 'users.role'``）。

``users`` 表实际存在**三种形状**：

| 来源 | 列 |
|---|---|
| 迁移链建的（本迁移的目标形状） | ``email`` + ``role`` ✅ 与 ORM 一致 |
| 开发 SQLite ``data/gold_etf.db`` | ``username``，**无** ``role`` ❌ |
| 生产 MySQL ``gold_etf`` | ``username``，**无** ``role** ❌ |

⇒ 而三处的 ``alembic_version`` 都写着 head ⇒ **版本号在骗人**。
（V0.75.0 的 ``d5f81a3c9b47`` 用裸 ``op.create_table("users")``、**无**
``has_table`` 守卫 ⇒ 在已有 ``users`` 的库上会炸 ``table users already exists``，
实测复现 —— 版本号却越过了它。）

本迁移做的事
------------
把**已经存在**的 legacy ``users`` 表收敛到 ORM 形状：

1. ``email``：ORM 声明 NOT NULL UNIQUE，legacy 是可空且值为 NULL
   ⇒ 先把 ``username`` 的值搬进 ``email``（已是合法邮箱则原样搬，
   否则补 ``@localhost.local`` 后缀 —— legacy 行的 ``username='owner'``
   不是合法邮箱，而 ``email`` 是登录名）。
2. ``role``：新增 NOT NULL DEFAULT ``'member'``。
3. 丢弃 ``username`` 与 ``is_default``：**全仓代码与前端都不读这两列**
   （``users.username`` / ``users.is_default`` 是历史遗留，
   ``accounts.is_default`` 是另一张表、与此无关）。
4. 用 ``batch_alter_table(recreate="always")`` 重建
   —— ⚠ **必须**重建：SQLite 直接 ``DROP COLUMN username`` 会失败
   （``uq_users_username`` 唯一约束建了自动索引），
   实测报 ``error in table users after drop column: no such column: username``。

幂等
----
``upgrade()`` 先判形状：**已是目标形状**（有 ``role`` 且无 ``username``）
⇒ 直接 return ⇒ 新建库（``d5f81a3c9b47`` 建的）跑本迁移是 **no-op**。
本迁移可重复执行。

MySQL
-----
⚠ **本迁移只在 SQLite 上跑**。MySQL 生产库的 schema 由
``scripts/migrate_sqlite_to_mysql.py`` 建立与维护，**禁跑 Alembic**
（``migrations/env.py`` 硬性拒绝）⇒ 生产库的同形状收敛是**定向 ALTER**，
见 ``docs/engineering-plan.md`` §二 A 的第 4 步。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "u3v4w5x6y7z"
down_revision: str | None = "t2u3v4w5x6y"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "users"

#: 目标形状（= ORM ``src/app/models/user.py`` = 迁移链 ``d5f81a3c9b47`` 建的形状）
_TARGET_COLUMNS = (
    "id",
    "email",
    "display_name",
    "password_hash",
    "role",
    "is_active",
    "created_at",
    "updated_at",
    "last_login_at",
)


def _columns() -> set[str]:
    """``users`` 表当前的列集合。"""
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}


def _table_exists() -> bool:
    return TABLE in sa.inspect(op.get_bind()).get_table_names()


def _is_target_shape() -> bool:
    """是否已是目标形状（有 ``role``、无 ``username``/``is_default``）。"""
    cols = _columns()
    return "role" in cols and "username" not in cols and "is_default" not in cols


def upgrade() -> None:
    """把 legacy ``users`` 收敛到 ORM 形状（已是目标形状则 no-op）。"""
    if not _table_exists():
        # 表不存在（理论上不会走到：d5f81a3c9b47 会先建好）⇒ 交给它
        return
    if _is_target_shape():
        return

    conn = op.get_bind()

    # ── 1) 数据迁移：username → email ──
    # ⚠ legacy 行的 email 是 NULL（ORM 声明它 NOT NULL）⇒ 必须先补值。
    #    legacy 的 username 才是登录名；ORM 的 email 也是登录名（"登录名（小写）"）。
    #    已是合法邮箱则原样搬；否则补 @localhost.local（legacy 行的 username='owner'
    #    不是合法邮箱，而 auth 侧用 _EMAIL_RE 校验）。
    conn.execute(
        sa.text(
            f"UPDATE {TABLE} SET email = CASE "
            f"WHEN username LIKE '%@%' THEN username "
            f"ELSE username || '@localhost.local' END "
            f"WHERE email IS NULL OR email = ''"
        )
    )

    # ── 2) 重建表 ──
    # ⚠ 必须 recreate="always"：SQLite 不能直接 DROP COLUMN（有唯一约束的列会失败，
    #    实测报 "error in table users after drop column: no such column: username"）。
    with op.batch_alter_table(TABLE, recreate="always") as batch_op:
        batch_op.add_column(
            sa.Column(
                "role",
                sa.String(length=16),
                nullable=False,
                server_default="member",
                comment="角色：owner（可管用户）/ member",
            )
        )
        # email 改 NOT NULL（ORM 声明如此；上一步已把 NULL 补齐）
        batch_op.alter_column(
            "email",
            existing_type=sa.String(length=255),
            nullable=False,
        )
        # ⚠ 丢掉 legacy 的**表级** UNIQUE 约束（uq_users_email / uq_users_username）。
        #    不丢的话重建后会同时存在「表级约束」+「下面的 ix_users_email 索引」
        #    ⇒ email 上挂两重唯一性（实测重建后确实多出 sqlite_autoindex_users_1）。
        #    ORM 声明的是 `unique=True, index=True` ⇒ 产物是**单个**唯一索引 ix_users_email。
        for uc in sa.inspect(op.get_bind()).get_unique_constraints(TABLE):
            if uc["name"]:
                batch_op.drop_constraint(uc["name"], type_="unique")
        # 丢弃历史遗留列：全仓代码与前端都不读（见模块 docstring）
        batch_op.drop_column("username")
        batch_op.drop_column("is_default")

    # ── 3) 重建唯一索引 ──
    # ⚠ batch 重建后索引名可能变（实测 legacy 的 uq_users_email 会变成
    #    sqlite_autoindex_users_1）⇒ 显式重建 ORM 期望的 ix_users_email。
    #    索引**名**不同不构成漂移（drift 门禁比「列 + 唯一性」不比索引名），
    #    但统一成 ix_users_email 才能与 create_all / 迁移链的产物一致。
    inspector = sa.inspect(conn)
    for idx in inspector.get_indexes(TABLE):
        if idx.get("unique") and list(idx.get("column_names") or []) == ["email"]:
            op.drop_index(idx["name"], TABLE)
    op.create_index("ix_users_email", TABLE, ["email"], unique=True)

    # ── 4) role 的初值 ──
    # ⚠ legacy 行的 role 语义是「这台机器的主人」⇒ 给 **owner** 而不是默认的 member。
    #    单用户模式下 /admin/users 与 require_owner 都看 role ⇒ 给 member 会让
    #    唯一的那个用户**不是 owner**（require_owner 会 403）。
    conn.execute(sa.text(f"UPDATE {TABLE} SET role = 'owner' WHERE id = 1"))


def downgrade() -> None:
    """反向：把目标形状还原成 legacy 形状（加回 username / is_default，删 role）。

    ⚠ 这条路径**只为完整性**：legacy 形状本身是历史遗留（不是本仓库任何一次
    迁移的产物）⇒ 正常情况下不该走到这里。真要回滚到"能跑旧代码"，
    更该走 ``docs/engineering-plan.md`` §二 A 描述的定向 ALTER 逆操作。
    """
    if not _table_exists():
        return
    cols = _columns()
    if "role" not in cols:
        return  # 已是 legacy 形状

    conn = op.get_bind()

    # email → username（legacy 的 username 是 NOT NULL ⇒ 必须有值）
    conn.execute(
        sa.text(
            f"UPDATE {TABLE} SET username = CASE "
            f"WHEN email LIKE '%@%' THEN email "
            f"ELSE email || '@localhost.local' END "
            f"WHERE username IS NULL OR username = ''"
        )
    )

    with op.batch_alter_table(TABLE, recreate="always") as batch_op:
        batch_op.add_column(
            sa.Column("username", sa.String(length=64), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.alter_column(
            "email",
            existing_type=sa.String(length=255),
            nullable=True,
        )
        batch_op.drop_column("role")

    inspector = sa.inspect(conn)
    for idx in inspector.get_indexes(TABLE):
        if list(idx.get("column_names") or []) == ["email"]:
            op.drop_index(idx["name"], TABLE)
    op.create_index("uq_users_email", TABLE, ["email"], unique=True)
    op.create_index("uq_users_username", TABLE, ["username"], unique=True)
