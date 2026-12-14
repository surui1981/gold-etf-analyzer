"""``users`` 表形状收敛迁移的测试（V0.129.0）。

背景
----
V0.128.8 的实跑审计查出：生产 MySQL 与开发 SQLite 的 ``users`` 表
**与 ORM 声明不一致** ⇒ 三个端点在生产返回 500（``Unknown column 'users.role'``）。

``users`` 表实际存在**三种形状**，而三处的 ``alembic_version`` 都写着 head
⇒ **版本号在骗人**：

| 来源 | 列 |
|---|---|
| 迁移链建的 | ``email`` + ``role`` ✅ 与 ORM 一致 |
| legacy（开发 SQLite / 生产 MySQL） | ``username``，**无** ``role`` ❌ |

本测试覆盖两个迁移：

- ``u3v4w5x6y7z_converge_users_shape``：把 legacy 形状收敛到 ORM 形状
- ``d5f81a3c9b47_auth_users_sessions``：给 ``users`` / ``sessions`` 的
  ``op.create_table`` 加存在性守卫（原先在已有该表的库上必炸
  ``table users already exists`` —— 实测复现）

跑法
----
本测试**直接调迁移函数**（不跑整条 alembic 链）⇒ 快、且能精确构造场景。
链级别的验证（新建库 / legacy 库跑完整链）另见
``test_migration_chain_*`` 两个用例。
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "migrations" / "versions"


def _load(revision: str):
    """按文件名加载一个迁移模块（alembic 迁移不是包，用文件路径导入）。"""
    path = next(MIGRATIONS_DIR.glob(f"{revision}_*.py"))
    spec = importlib.util.spec_from_file_location(f"_mig_{revision}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ──────────────── 场景构造 ────────────────

#: legacy 形状（= 审计查到的真实形状：username + 无 role）
_LEGACY_DDL = """
CREATE TABLE users (
    id INTEGER NOT NULL,
    username VARCHAR(64) NOT NULL,
    email VARCHAR(255),
    password_hash VARCHAR(255) NOT NULL,
    display_name VARCHAR(64) NOT NULL,
    is_active BOOLEAN NOT NULL,
    is_default BOOLEAN NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    last_login_at DATETIME,
    PRIMARY KEY (id),
    CONSTRAINT uq_users_username UNIQUE (username),
    CONSTRAINT uq_users_email UNIQUE (email)
)
"""

#: 权威形状（= ORM = 迁移链 d5f81a3c9b47 建的形状）
_TARGET_COLUMNS = {
    "id",
    "email",
    "display_name",
    "password_hash",
    "role",
    "is_active",
    "created_at",
    "updated_at",
    "last_login_at",
}


def _make_legacy_db(path: Path) -> sqlite3.Connection:
    """造一个 legacy 形状的库（照抄生产库的真实结构 + 那 1 行占位数据）。"""
    conn = sqlite3.connect(path)
    conn.executescript(_LEGACY_DDL)
    conn.execute(
        "INSERT INTO users (id, username, email, password_hash, display_name, "
        "is_active, is_default, created_at, updated_at, last_login_at) "
        "VALUES (1, 'owner', NULL, '!uninit!', '默认用户', 1, 1, "
        "'2026-01-01 00:00:00', '2026-01-01 00:00:00', NULL)"
    )
    conn.commit()
    return conn


def _columns(conn: sqlite3.Connection) -> set[str]:
    return {r[1] for r in conn.execute("PRAGMA table_info(users)")}


def _indexes(conn: sqlite3.Connection) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE tbl_name='users' AND type='index'"
        )
    ]


def _run_revision(revision: str, db_path: Path) -> None:
    """在给定库文件上跑某个迁移的 ``upgrade()``。

    ⚠ alembic 的 ``op`` 是**全局代理**（靠 ``Operations.context`` 绑定连接），
    这里手动装一个 context 把它指到测试连接上。
    ⚠ ``MigrationContext.configure`` 需要一个**带 dialect 的连接**
    （裸 ``sqlite3.Connection`` 没有 ``.dialect`` ⇒ AttributeError）
    ⇒ 用 SQLAlchemy 的 ``create_engine`` 打开同一个文件。
    """
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    module = _load(revision)
    engine = sa.create_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                module.upgrade()
    finally:
        engine.dispose()


# ──────────────── 收敛迁移 ────────────────


class TestConvergeUsersShape:
    """``u3v4w5x6y7z_converge_users_shape``：legacy → ORM 形状。"""

    def test_converges_legacy_shape(self, tmp_path: Path) -> None:
        """legacy 形状跑完 ⇒ 列集合与 ORM 完全一致。"""
        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        _run_revision("u3v4w5x6y7z", db)

        assert _columns(conn) == _TARGET_COLUMNS
        # 唯一索引：与 create_all / 迁移链的产物同名
        assert "ix_users_email" in _indexes(conn)

    def test_backfills_email_and_role(self, tmp_path: Path) -> None:
        """数据迁移：email 从 username 取值、role 给 owner。"""
        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        _run_revision("u3v4w5x6y7z", db)

        row = conn.execute("SELECT id, email, role, password_hash FROM users").fetchone()
        assert row is not None
        user_id, email, role, pw = row
        assert user_id == 1
        # legacy 的 username='owner' 不是合法邮箱 ⇒ 补后缀（email 是登录名）
        assert email == "owner@localhost.local"
        # 唯一的那行是这台机器的主人 ⇒ owner（否则 require_owner 会 403）
        assert role == "owner"
        # 密码哈希**不动**（!uninit! 不是 bcrypt ⇒ 登录仍不可用，与现状一致）
        assert pw == "!uninit!"

    def test_email_not_null_after(self, tmp_path: Path) -> None:
        """email 收敛成 NOT NULL（ORM 声明如此）⇒ 不能留 NULL。"""
        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        _run_revision("u3v4w5x6y7z", db)

        notnull = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(users)")}
        assert notnull["email"] == 1, "email 应是 NOT NULL"
        assert notnull["role"] == 1, "role 应是 NOT NULL"

    def test_idempotent(self, tmp_path: Path) -> None:
        """可重复执行：第二次是 no-op（不炸、不改数据）。"""
        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        _run_revision("u3v4w5x6y7z", db)
        before = conn.execute("SELECT id, email, role FROM users").fetchall()

        _run_revision("u3v4w5x6y7z", db)  # 第二次

        after = conn.execute("SELECT id, email, role FROM users").fetchall()
        assert after == before
        assert _columns(conn) == _TARGET_COLUMNS

    def test_noop_on_target_shape(self, tmp_path: Path) -> None:
        """已是目标形状的库 ⇒ no-op（新建库走的就是这条路径）。"""
        db = tmp_path / "target.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER NOT NULL,
                email VARCHAR(255) NOT NULL,
                display_name VARCHAR(64) NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(16) NOT NULL,
                is_active BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                last_login_at DATETIME,
                PRIMARY KEY (id)
            )
            """
        )
        conn.commit()

        _run_revision("u3v4w5x6y7z", db)  # 应 no-op

        assert _columns(conn) == _TARGET_COLUMNS
        assert "role" in _columns(conn)

    def test_matches_orm_metadata(self, tmp_path: Path) -> None:
        """收敛结果与 **ORM metadata** 逐列一致（不只是"看着像"）。

        ⇒ 这是「生产库 ↔ ORM」这条漂移链的**自动判据**：
        收敛后两边的列集合与可空性必须完全相同。
        """
        import app.models  # noqa: F401  注册全部模型
        from app.models.base import Base

        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        _run_revision("u3v4w5x6y7z", db)

        orm = {c.name: c for c in Base.metadata.tables["users"].columns}
        actual = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(users)")}

        assert set(orm) == set(actual), "列集合与 ORM 不一致"
        for name, col in orm.items():
            db_notnull = actual[name] == 1
            assert bool(col.nullable) != db_notnull or (not col.nullable and db_notnull), (
                f"{name} 可空性与 ORM 不一致（ORM nullable={col.nullable}）"
            )


# ──────────────── 建表守卫 ────────────────


class TestCreateTableGuards:
    """``d5f81a3c9b47``：``users`` / ``sessions`` 的建表加了存在性守卫。

    ⚠ **反向验证**：把守卫去掉 ⇒ 必炸 ``table users already exists``
    （这正是审计里复现到的原事故形态）。
    """

    def test_users_guard_prevents_crash(self, tmp_path: Path) -> None:
        """``users`` 已存在时，迁移**不再**炸 "table users already exists"。"""
        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        # 只跑到 d5f81a3c9b47 这一步（后面的迁移与本用例无关）
        _run_revision("d5f81a3c9b47", db)

        # users 表**没被动过**（守卫是"跳过建表"，不是"删了重建"）
        assert "username" in _columns(conn), "守卫不该改动已存在的表"
        # sessions 照建（守卫只包住 users）
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "sessions" in tables, "sessions 必须照建"

    def test_guard_is_what_prevents_the_crash(self, tmp_path: Path) -> None:
        """反向验证：**没有守卫**时 ⇒ 复现原事故。

        ⚠ 不改迁移源码（改了就脏了工作区），而是**绕过守卫**直接建表：
        这正是守卫存在之前 ``d5f81a3c9b47`` 会做的事。
        """
        import sqlalchemy as sa
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        db = tmp_path / "legacy.db"
        _make_legacy_db(db)
        module = _load("d5f81a3c9b47")

        # 守卫确实在源码里（否则本用例的前提不成立）
        src = next(MIGRATIONS_DIR.glob("d5f81a3c9b47_*.py")).read_text(encoding="utf-8")
        assert "_users_exists" in src, "本用例假定迁移里仍有守卫"

        engine = sa.create_engine(f"sqlite:///{db}")
        try:
            with engine.begin() as conn:
                ctx = MigrationContext.configure(conn)
                # 绕过守卫 = 修复前的原始行为 ⇒ 必须报 already exists
                # （SQLAlchemy 会把 sqlite3 的 OperationalError 包一层 ⇒ 两种都收）
                with (
                    Operations.context(ctx),
                    pytest.raises(sa.exc.OperationalError, match="already exists"),
                ):
                    module.op.create_table(
                        "users",
                        module.sa.Column(
                            "id", module.sa.Integer(), autoincrement=True, nullable=False
                        ),
                    )
        finally:
            engine.dispose()


# ──────────────── 链级别 ────────────────


class TestMigrationChain:
    """整条 alembic 链在两种库上的行为。"""

    def test_fresh_build_creates_target_shape(self, tmp_path: Path) -> None:
        """全新库跑完整条链 ⇒ users 是目标形状（新建库路径不能被迁移搞坏）。"""
        import subprocess
        import sys

        db = tmp_path / "fresh.db"
        env = {
            "DATABASE_URL": f"sqlite+aiosqlite:///{db}",
            "PYTHONPATH": f"{REPO_ROOT}/src:{REPO_ROOT}",
            "PATH": "/usr/bin:/bin:/usr/local/bin",
        }
        import os

        env = {**os.environ, **env}
        r = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert r.returncode == 0, f"alembic upgrade 失败：\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"

        conn = sqlite3.connect(db)
        assert _columns(conn) == _TARGET_COLUMNS
        assert "ix_users_email" in _indexes(conn)

    def test_legacy_db_converges_via_chain(self, tmp_path: Path) -> None:
        """legacy 库跑完整条链 ⇒ 收敛到目标形状（这正是生产要做的事）。"""
        import os
        import subprocess
        import sys

        db = tmp_path / "legacy.db"
        conn = _make_legacy_db(db)
        # 其它表也补上（迁移链里别的迁移会碰它们）—— 造一个"最小的完整库"：
        # 直接用真实 dev 库的结构 ⇒ 这里改为拷贝生产同形状的 users + 手工补 alembic_version
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        conn.execute("INSERT INTO alembic_version VALUES ('t2u3v4w5x6y')")
        conn.commit()
        conn.close()

        env = {
            "DATABASE_URL": f"sqlite+aiosqlite:///{db}",
            "PYTHONPATH": f"{REPO_ROOT}/src:{REPO_ROOT}",
        }
        env = {**os.environ, **env}
        r = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert r.returncode == 0, f"alembic upgrade 失败：\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"

        conn = sqlite3.connect(db)
        assert _columns(conn) == _TARGET_COLUMNS
        row = conn.execute("SELECT email, role FROM users WHERE id=1").fetchone()
        assert row == ("owner@localhost.local", "owner")
