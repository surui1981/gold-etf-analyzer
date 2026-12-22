"""schema 漂移门禁的测试（V0.129.0）。

**两层断言纪律**（照 ``tests/test_scripts_check_pwa_assets.py`` 的写法）：

1. **负向**：临时目录注入坏 schema，确证脚本**真能抓到问题**。
   只靠「仓库当前恰好是干净的」无法证明门禁有效。
2. **金标准**：对真实仓库跑一遍，锁住当前的一致性状态。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_schema_drift  # noqa: E402


def _make_db(path: Path, ddl: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.executescript(ddl)
    conn.commit()
    return conn


#: 一个"最小但够用"的 users 表（权威形状）
_TARGET_DDL = """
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
    CONSTRAINT uq_users_email UNIQUE (email)
)
"""


def _orm_users() -> dict[str, dict]:
    """ORM 侧的 users 表声明（真源，不硬编码期望值）。"""
    return check_schema_drift._orm_schema()["users"]


class TestDetectsMissingColumn:
    """缺列（ORM 有、库里没有）⇒ 必须报。"""

    def test_detects_missing_role_column(self, tmp_path: Path) -> None:
        """legacy 表缺 ``role`` ⇒ 报「缺列」（这正是生产事故的形态）。"""
        conn = _make_db(tmp_path / "legacy.db", _LEGACY_DDL)
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "legacy.db"))
            problems = check_schema_drift._diff({"users": _orm_users()}, {"users": live["users"]})
        finally:
            conn.close()

        assert any("users.role" in p and "缺列" in p for p in problems), problems


class TestDetectsExtraColumn:
    """多余列（库里有、ORM 没有）⇒ 必须报，且区分「会不会炸 INSERT」。"""

    def test_detects_extra_columns(self, tmp_path: Path) -> None:
        """legacy 表多出 username / is_default ⇒ 报「多余列」。"""
        conn = _make_db(tmp_path / "legacy.db", _LEGACY_DDL)
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "legacy.db"))
            problems = check_schema_drift._diff({"users": _orm_users()}, {"users": live["users"]})
        finally:
            conn.close()

        assert any("users.username" in p and "多余列" in p for p in problems), problems

    def test_notnull_extra_column_is_flagged_as_insert_breaker(self, tmp_path: Path) -> None:
        """多余列若是 NOT NULL 无默认值 ⇒ 必须说明「INSERT 会炸」。

        ⇒ 这正是 ``users.username`` 的真实性质：它让 ``POST /auth/register`` 报 1364。
        """
        conn = _make_db(tmp_path / "legacy.db", _LEGACY_DDL)
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "legacy.db"))
            problems = check_schema_drift._diff({"users": _orm_users()}, {"users": live["users"]})
        finally:
            conn.close()

        assert any("username" in p and "INSERT" in p for p in problems), problems


class TestDetectsNullabilityAndType:
    """可空性与类型 ⇒ 危险方向必须报。"""

    def test_detects_dangerous_nullability(self, tmp_path: Path) -> None:
        """ORM 可空、库里 NOT NULL 无默认值 ⇒ 报（INSERT 会炸）。"""
        conn = _make_db(
            tmp_path / "x.db",
            "CREATE TABLE t (id INTEGER NOT NULL, v VARCHAR(8) NOT NULL, PRIMARY KEY(id));",
        )
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "x.db"))
            orm = {
                "t": {
                    "id": {"family": "int", "nullable": False, "unique": False},
                    "v": {"family": "text", "nullable": True, "unique": False},
                }
            }
            problems = check_schema_drift._diff(orm, {"t": live["t"]})
        finally:
            conn.close()

        assert any("可空性" in p for p in problems), problems

    def test_safe_direction_is_not_reported(self, tmp_path: Path) -> None:
        """⚠ **安全方向不报**：ORM NOT NULL、库里可空 ⇒ 无害。

        ⇒ 不分方向的话每张表都会误报（实测本仓有 6 处这种差异）⇒ 门禁会失信。
        """
        conn = _make_db(
            tmp_path / "x.db",
            "CREATE TABLE t (id INTEGER NOT NULL, v VARCHAR(8), PRIMARY KEY(id));",
        )
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "x.db"))
            orm = {
                "t": {
                    "id": {"family": "int", "nullable": False, "unique": False},
                    "v": {"family": "text", "nullable": False, "unique": False},
                }
            }
            problems = check_schema_drift._diff(orm, {"t": live["t"]})
        finally:
            conn.close()

        assert not any("可空性" in p for p in problems), problems

    def test_detects_type_family_mismatch(self, tmp_path: Path) -> None:
        """类型家族不同 ⇒ 报（int vs text）。"""
        conn = _make_db(
            tmp_path / "x.db",
            "CREATE TABLE t (id INTEGER NOT NULL, v TEXT, PRIMARY KEY(id));",
        )
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "x.db"))
            orm = {
                "t": {
                    "id": {"family": "int", "nullable": False, "unique": False},
                    "v": {"family": "int", "nullable": True, "unique": False},
                }
            }
            problems = check_schema_drift._diff(orm, {"t": live["t"]})
        finally:
            conn.close()

        assert any("类型" in p for p in problems), problems

    def test_detects_missing_uniqueness(self, tmp_path: Path) -> None:
        """ORM 声明 unique、库里没有唯一约束 ⇒ 报。"""
        conn = _make_db(
            tmp_path / "x.db",
            "CREATE TABLE t (id INTEGER NOT NULL, v VARCHAR(8) NOT NULL, PRIMARY KEY(id));",
        )
        try:
            live = check_schema_drift._sqlite_schema(str(tmp_path / "x.db"))
            orm = {
                "t": {
                    "id": {"family": "int", "nullable": False, "unique": False},
                    "v": {"family": "text", "nullable": False, "unique": True},
                }
            }
            problems = check_schema_drift._diff(orm, {"t": live["t"]})
        finally:
            conn.close()

        assert any("唯一性" in p for p in problems), problems


class TestMissingDefaults:
    """「ORM 会省略该列、但库里没有默认值」⇒ 要么 INSERT 炸，要么静默存 NULL。

    ⚠ **这正是 V0.130.0 在迁移链里实测踩到的那个 bug**：
    ``push_subscriptions.created_at`` 的迁移建表漏了 ``DEFAULT CURRENT_TIMESTAMP``
    ⇒ ORM 省略该列 ⇒ ``NOT NULL constraint failed``。
    """

    def test_detects_missing_default_that_breaks_insert(self, tmp_path: Path) -> None:
        """ORM NOT NULL + server_default，库里 NOT NULL 无默认 ⇒ 报「INSERT 会炸」。"""
        db = tmp_path / "x.db"
        conn = sqlite3.connect(db)
        conn.executescript(
            "CREATE TABLE t (id INTEGER NOT NULL PRIMARY KEY, created_at DATETIME NOT NULL);"
        )
        conn.commit()
        conn.close()

        live = check_schema_drift._sqlite_schema(str(db))
        orm = {
            "t": {
                "id": {
                    "family": "int",
                    "nullable": False,
                    "unique": False,
                    "server_default_only": False,
                },
                "created_at": {
                    "family": "datetime",
                    "nullable": False,
                    "unique": False,
                    # ⚠ 只有 server_default、无 Python 侧 default ⇒ INSERT 时被省略
                    "server_default_only": True,
                },
            }
        }
        problems = check_schema_drift._diff(orm, {"t": live["t"]})
        assert any("created_at" in p and "INSERT 会炸" in p for p in problems), problems

    def test_detects_missing_default_that_silently_stores_null(self, tmp_path: Path) -> None:
        """库里可空无默认 ⇒ 报「静默存 NULL」。"""
        db = tmp_path / "x.db"
        conn = sqlite3.connect(db)
        conn.executescript("CREATE TABLE t (id INTEGER NOT NULL PRIMARY KEY, v DATETIME);")
        conn.commit()
        conn.close()

        live = check_schema_drift._sqlite_schema(str(db))
        orm = {
            "t": {
                "id": {
                    "family": "int",
                    "nullable": False,
                    "unique": False,
                    "server_default_only": False,
                },
                "v": {
                    "family": "datetime",
                    "nullable": False,
                    "unique": False,
                    "server_default_only": True,
                },
            }
        }
        problems = check_schema_drift._diff(orm, {"t": live["t"]})
        assert any("静默存 NULL" in p for p in problems), problems

    def test_known_deviation_is_allowed(self) -> None:
        """已知且登记过的差异 ⇒ **不报**（避免门禁失信）。

        ⚠ ``news_scores.scored_at`` 是实测登记的那一条：create_all 建的库没有库侧
        默认值，而 ORM 只声明了 server_default ⇒ 契约不符，但仓库层总是显式写它
        ⇒ 实测库里没有 NULL 行 ⇒ 属"当前无害"。
        """
        assert "scored_at" in check_schema_drift.ALLOW_MISSING_DEFAULTS.get("news_scores", {})


class TestTypeFamilyMapping:
    """类型家族映射本身（MySQL 的 BOOLEAN 是 tinyint(1) 的别名）。"""

    def test_mysql_boolean_alias_maps_to_bool(self) -> None:
        """``tinyint(1)`` ⇒ bool（MySQL 的 BOOLEAN 别名）。

        ⇒ 不认它的话每个 Boolean 列都会被误报（实测本仓 7 个 Boolean 列 ⇒ 7 条假红）。
        """
        assert check_schema_drift._db_family("tinyint(1)") == "bool"
        assert check_schema_drift._db_family("TINYINT(1)") == "bool"

    def test_plain_tinyint_is_int(self) -> None:
        """裸 ``tinyint``（不是 (1)）⇒ int（不是 bool）。"""
        assert check_schema_drift._db_family("tinyint") == "int"

    @pytest.mark.parametrize(
        ("declared", "family"),
        [
            ("bigint", "int"),
            ("int", "int"),
            ("varchar(255)", "text"),
            ("longtext", "text"),
            ("datetime(6)", "datetime"),
            ("double", "num"),
            ("decimal(12,3)", "num"),
            ("date", "date"),
        ],
    )
    def test_db_family_mapping(self, declared: str, family: str) -> None:
        assert check_schema_drift._db_family(declared) == family

    def test_length_is_not_compared(self) -> None:
        """⚠ **长度不参与家族比较** —— VARCHAR(16) 与 VARCHAR(255) 同属 text。

        ⇒ 比长度必误报（SQLite 与 MySQL 的 VARCHAR 长度语义本就不同）。
        """
        assert check_schema_drift._db_family("varchar(16)") == check_schema_drift._db_family(
            "varchar(255)"
        )


class TestAllowList:
    """显式豁免清单（避免误报）。"""

    def test_alembic_version_table_is_allowed(self) -> None:
        """``alembic_version`` 表是 Alembic 自己的账本 ⇒ 不报「多表」。"""
        orm = {"t": {"id": {"family": "int", "nullable": False, "unique": False}}}
        live = {
            "t": {"id": {"family": "int", "nullable": False, "unique": False}},
            "alembic_version": {
                "version_num": {"family": "text", "nullable": False, "unique": False}
            },
        }
        problems = check_schema_drift._diff(orm, live)
        assert not any("alembic_version" in p for p in problems), problems

    def test_client_ts_extra_column_is_allowed(self) -> None:
        """``telemetry_events.client_ts`` 是迁移链建了、ORM 故意不映射的 ⇒ 不报。"""
        orm = {
            "telemetry_events": {
                "id": {"family": "int", "nullable": False, "unique": False},
            }
        }
        live = {
            "telemetry_events": {
                "id": {"family": "int", "nullable": False, "unique": False},
                "client_ts": {"family": "datetime", "nullable": True, "unique": False},
            }
        }
        problems = check_schema_drift._diff(orm, live)
        assert not any("client_ts" in p for p in problems), problems


class TestGoldenStandard:
    """金标准：真实仓库当前必须一致（锁住现状，防回归）。"""

    def test_real_repo_has_no_drift(self) -> None:
        """CI 模式对真实仓库跑一遍 ⇒ 无漂移。

        ⚠ 这一条会**重建一个临时库**（alembic + 运行时补列）⇒ 慢（~10s）但值。
        """
        assert check_schema_drift.main([]) == 0
