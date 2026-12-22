#!/usr/bin/env python3
"""schema 漂移门禁：ORM 声明的表结构 ↔ **真实数据库**的实际结构。

**为什么需要这道门禁**
------------------
V0.128.8 的实跑审计查出一个线上缺陷：生产 MySQL 的 ``users`` 表**缺 ``role`` 列**
⇒ ``GET /api/v1/auth/me`` 等**三个端点 500**（实测 ``Unknown column 'users.role'``）。

而这一切**没有任何门禁报红**，因为本仓有**三处「只会说绿」的地方**，它们合起来
让这类缺陷活到了线上：

1. ``tests/conftest.py`` 用 ``Base.metadata.create_all`` 建测试库
   ⇒ 测试库**永远等于 ORM** ⇒ 「ORM vs 真实库」的差异**结构上测不出来**；
2. **CI 只跑 SQLite、且不跑迁移链** ⇒ 生产用的那条建库路径
   （``scripts/migrate_sqlite_to_mysql.py``）**在 CI 里从未被执行过**；
3. ``src/app/main.py::_verify_mysql_schema()`` **只比表名**
   （``set(Base.metadata.tables)`` vs ``SHOW TABLES``）⇒ **列级漂移完全不可见**。

⇒ 本门禁是那三处的**补集**：它**拿真实库**（或**按真实建库路径重建出来的库**）
跟 ORM 逐列对账。

**两种模式**
-----------

**① CI 模式（默认）** —— 在临时库里跑**完整启动路径**
（``alembic upgrade head`` **+** ``ensure_sqlite_columns`` 运行时补列），
再跟 ORM 对账。

⚠ **必须复现完整启动路径，不能只跑 alembic**：
``positions.deleted_at`` 是由 ``src/app/utils/db_migrate.py::COLUMN_MIGRATIONS``
**运行时补**的，迁移链里没有（实测：只跑 alembic ⇒ 缺 1 列；两者都跑 ⇒ 缺 0 列）。
只跑 alembic 会**误报** —— 而**误报让门禁失信**，比没有门禁更坏。

**② 运维模式（``--db-url``）** —— 拿一个**活库**（生产 MySQL / 任何 SQLite）跟 ORM 对账。
这是「线上库到底漂没漂」的现状核查，生产变更前后都该跑。

**比什么**
---------
- **列集合**（两个方向）：ORM 有而库里没有 ⇒ **SELECT 报 Unknown column**；
  库里多出来的列 ⇒ **INSERT 可能报 1364**（当它是 NOT NULL 无默认值时）。
- **可空性**：⚠ **只报危险方向** ——
  **ORM 可空、库里 NOT NULL 且无默认值** ⇒ ORM 省略该列时 INSERT 炸；
  反方向（ORM NOT NULL、库里可空）**安全**（ORM 总会带值）⇒ **不报**。
  不分方向的话每张表都会误报。
- **唯一性**：ORM 声明 ``unique=True`` 的列，库里必须有唯一约束。
- **列类型**：按**类型家族**比（int / text / num / bool / datetime / date），
  **不比长度**（SQLite 与 MySQL 的 VARCHAR 长度语义本就不同，比长度必误报）。
- **索引名**：**不比**（生产是 ``uq_users_email``、迁移链建的是 ``ix_users_email``，
  语义等价、名字不同）。

**用法**
-----
::

    # CI 模式（重建临时库 + 对账）—— 不需要任何数据库服务
    python scripts/check_schema_drift.py

    # 运维模式：核查一个活库
    python scripts/check_schema_drift.py --db-url "sqlite:///./data/gold_etf.db"
    DATABASE_URL=... python scripts/check_schema_drift.py --db-url "$DATABASE_URL"

    # 只看漂移明细（人读）
    python scripts/check_schema_drift.py --verbose

退出码：0 = 无漂移，1 = 有漂移。
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

from asyncmy.constants import CLIENT as MYSQL_CLIENT

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# ──────────────── 类型家族（ORM 侧 与 库侧 各一套） ────────────────

#: ORM 类型对象 → 家族
_ORM_FAMILY: dict[str, str] = {
    "Integer": "int",
    "BigInteger": "int",
    "SmallInteger": "int",
    "Float": "num",
    "Numeric": "num",
    "Decimal": "num",
    "String": "text",
    "Text": "text",
    "Unicode": "text",
    "Boolean": "bool",
    "DateTime": "datetime",
    "Date": "date",
    "Time": "time",
    "JSON": "json",
    "LargeBinary": "blob",
    "Enum": "text",
}

#: 库侧声明类型 → 家族（**只认前缀**，长度不参与比较）
_DB_FAMILY: list[tuple[str, str]] = [
    ("BIGINT", "int"),
    ("SMALLINT", "int"),
    ("TINYINT", "int"),
    ("MEDIUMINT", "int"),
    ("INTEGER", "int"),
    ("INT", "int"),
    ("LONGTEXT", "text"),
    ("MEDIUMTEXT", "text"),
    ("TINYTEXT", "text"),
    ("VARCHAR", "text"),
    ("CHAR", "text"),
    ("NVARCHAR", "text"),
    ("TEXT", "text"),
    ("CLOB", "text"),
    ("DOUBLE", "num"),
    ("REAL", "num"),
    ("FLOAT", "num"),
    ("DECIMAL", "num"),
    ("NUMERIC", "num"),
    ("BOOLEAN", "bool"),
    ("DATETIME", "datetime"),
    ("TIMESTAMP", "datetime"),
    ("DATE", "date"),
    ("TIME", "time"),
    ("JSON", "json"),
    ("BLOB", "blob"),
    ("LONGBLOB", "blob"),
]

#: ORM 侧 ``SourceId`` 这类自定义类型 ⇒ 按其基类（``String``）归家族
_ORM_FAMILY_FALLBACK = "text"


def _orm_family(col_type: Any) -> str:
    """ORM 类型对象 → 家族名。"""
    name = type(col_type).__name__
    if name in _ORM_FAMILY:
        return _ORM_FAMILY[name]
    # 自定义类型（如 SourceId）⇒ 看它继承了什么
    for base in type(col_type).__mro__:
        if base.__name__ in _ORM_FAMILY:
            return _ORM_FAMILY[base.__name__]
    return _ORM_FAMILY_FALLBACK


def _db_family(declared: str) -> str:
    """库侧声明类型字符串 → 家族名（**只看前缀**，不比长度）。

    ⚠ **MySQL 的 ``BOOLEAN`` 是 ``TINYINT(1)`` 的别名** —— 实测
    ``information_schema.columns.data_type`` 报的是 ``tinyint``（不带 (1)），
    只有 ``column_type`` 才是 ``tinyint(1)``。
    ⇒ 不认 ``tinyint(1)`` 的话，**每个 Boolean 列都会被误报成「ORM bool / 库里 int」**
    （本仓有 7 个 Boolean 列 ⇒ 7 条假红）。
    ⇒ 门禁必须读 ``column_type``（不是 ``data_type``）。
    """
    s = (declared or "").strip().upper()
    if not s:
        return "?"
    # tinyint(1) 是 MySQL 的 BOOLEAN 别名 ⇒ 归 bool（ORM 的 Boolean 落库就是它）
    if s.startswith("TINYINT(1)"):
        return "bool"
    for prefix, fam in _DB_FAMILY:
        if s.startswith(prefix):
            return fam
    return "?"


# ──────────────── 已知可接受的差异（显式豁免，避免误报） ────────────────

#: 库里多出来、但**故意**不在 ORM 里的列（表名 → 列名集合）
ALLOW_EXTRA_COLUMNS: dict[str, set[str]] = {
    # Alembic 自己的版本账本表（由 Alembic 创建，不由任何 ORM 模型声明）
    "alembic_version": {"version_num"},
    # 迁移链建了、ORM 故意不映射（"客户端事件时间，仅参考；服务端以 created_at 为准"）
    "telemetry_events": {"client_ts"},
}


#: 「ORM 会省略该列、但库里没有默认值」的**已知**豁免。
#:
#: 判据：ORM 该列**只有** server_default（无 Python 侧 default）⇒ INSERT 时
#: SQLAlchemy **省略**该列 ⇒ 库里必须自己填。库里没默认值 ⇒
#:   ① 库里 NOT NULL ⇒ **INSERT 直接炸**（真 bug）
#:   ② 库里可空 ⇒ 静默存 NULL（ORM 声明 NOT NULL ⇒ 契约被破坏）
#:
#: 条目格式：``{表名: {列名: 原因}}``
ALLOW_MISSING_DEFAULTS: dict[str, dict[str, str]] = {
    # V0.130.0 实测：开发 SQLite 与生产 MySQL 的这张表都是 **create_all** 建的
    # ⇒ 该列没有库侧默认值；而 ORM 只声明了 server_default（无 Python default）
    # ⇒ INSERT 时该列被省略。
    # ⚠ 实测**没有真的存进 NULL**（仓库层总是显式写 scored_at）⇒ 属"契约不符但当前无害"。
    # ⇒ 修它要改生产表结构（NOT NULL + 默认值）⇒ 属"定向 ALTER"那一类，另行处理。
    "news_scores": {
        "scored_at": "create_all 建的库没有库侧默认值；仓库层总是显式写该列 ⇒ 实测无 NULL（契约不符但当前无害）",
    },
}


def _allow_extra(table: str, column: str) -> bool:
    return column in ALLOW_EXTRA_COLUMNS.get(table, set())


# ──────────────── 读 ORM 侧 ────────────────


def _orm_schema() -> dict[str, dict[str, dict[str, Any]]]:
    """ORM 声明的 schema：``{表: {列: {"family":…, "nullable":…, "unique":…}}}``。"""
    import app.models  # noqa: F401  注册全部模型
    from app.models.base import Base

    out: dict[str, dict[str, dict[str, Any]]] = {}
    for table_name, table in Base.metadata.tables.items():
        cols: dict[str, dict[str, Any]] = {}
        for col in table.columns:
            cols[col.name] = {
                "family": _orm_family(col.type),
                "nullable": bool(col.nullable),
                "unique": bool(col.unique),
                # ⚠ 只有 server_default（无 Python 侧 default）⇒ INSERT 时 SQLAlchemy
                #    **省略**该列 ⇒ 库里必须自己填默认值
                "server_default_only": (col.server_default is not None and col.default is None),
            }
        out[table_name] = cols
    return out


# ──────────────── 读库侧 ────────────────


def _sqlite_schema(db_path: str) -> dict[str, dict[str, dict[str, Any]]]:
    """SQLite：``PRAGMA table_info`` + ``PRAGMA index_list``。"""
    conn = sqlite3.connect(db_path)
    try:
        out: dict[str, dict[str, dict[str, Any]]] = {}
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        for t in tables:
            cols: dict[str, dict[str, Any]] = {}
            for r in conn.execute(f'PRAGMA table_info("{t}")'):
                # r = (cid, name, type, notnull, dflt_value, pk)
                cols[r[1]] = {
                    "family": _db_family(r[2]),
                    "nullable": not bool(r[3]),
                    "unique": False,
                    # ⚠ NOT NULL 且无默认值 ⇒ ORM 不知道这列 ⇒ INSERT 时它拿不到值
                    #    ⇒ SQLite 报 "NOT NULL constraint failed"（MySQL 报 1364）。
                    #    这与 MySQL 侧的判定**同一套语义**（两种方言都要算出来）。
                    "notnull_no_default": bool(r[3]) and r[4] is None,
                    # ⚠ 「库里有没有默认值」——ORM 会省略只有 server_default 的列 ⇒ 靠它填
                    "has_default": r[4] is not None,
                }
            # 唯一性：PRAGMA index_list 的 unique 标记
            for idx in conn.execute(f'PRAGMA index_list("{t}")'):
                # idx = (seq, name, unique, origin, partial)
                if not idx[2]:
                    continue
                names = [r[2] for r in conn.execute(f'PRAGMA index_info("{idx[1]}")')]
                if len(names) == 1 and names[0] in cols:
                    cols[names[0]]["unique"] = True
            out[t] = cols
        return out
    finally:
        conn.close()


def _mysql_schema(db_url: str) -> dict[str, dict[str, dict[str, Any]]]:
    """MySQL：``information_schema.columns`` + ``information_schema.statistics``。

    ⚠ 必须用**异步**引擎（``asyncmy``）：同步 ``create_engine`` 驱动不了
    ``mysql+asyncmy://``，实测报 ``MissingGreenlet: greenlet_spawn has not been called``。
    ⇒ 连接参数与线上**完全一致**（UTC 会话时区 + CLIENT_FOUND_ROWS），
    照 ``scripts/migrate_sqlite_to_mysql.py::_mysql_engine`` 的写法。
    """
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _read() -> dict[str, dict[str, dict[str, Any]]]:
        engine = create_async_engine(
            db_url,
            connect_args={
                "init_command": "SET time_zone='+00:00'",
                "client_flag": MYSQL_CLIENT.FOUND_ROWS,
            },
            pool_pre_ping=True,
        )
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(
                        text(
                            "SELECT table_name, column_name, column_type, is_nullable, "
                            "column_default FROM information_schema.columns "
                            "WHERE table_schema = DATABASE() "
                            "ORDER BY table_name, ordinal_position"
                        )
                    )
                ).fetchall()
                cols_by_table: dict[str, dict[str, dict[str, Any]]] = {}
                for table_name, column_name, data_type, is_nullable, column_default in rows:
                    cols_by_table.setdefault(table_name, {})[column_name] = {
                        "family": _db_family(data_type),
                        "nullable": is_nullable == "YES",
                        "unique": False,
                        # NOT NULL 且无默认值 ⇒ ORM 省略该列时 INSERT 会炸（MySQL 1364）
                        "notnull_no_default": (is_nullable == "NO" and column_default is None),
                        # ⚠ 「库里有没有默认值」——ORM 会省略只有 server_default 的列 ⇒ 靠它填
                        #   （MySQL 8.0 报 `now()` / `CURRENT_TIMESTAMP` 等字面量，非 NULL）
                        "has_default": column_default is not None,
                    }
                # 唯一性
                idx_rows = (
                    await conn.execute(
                        text(
                            "SELECT table_name, non_unique, column_name "
                            "FROM information_schema.statistics "
                            "WHERE table_schema = DATABASE() AND seq_in_index = 1"
                        )
                    )
                ).fetchall()
                for table_name, non_unique, col in idx_rows:
                    cols = cols_by_table.get(table_name)
                    if cols and non_unique == 0 and col in cols:
                        cols[col]["unique"] = True
                return cols_by_table
        finally:
            await engine.dispose()

    return asyncio.run(_read())


# ──────────────── 对账 ────────────────


def _diff(
    orm: dict[str, dict[str, dict[str, Any]]],
    live: dict[str, dict[str, dict[str, Any]]],
) -> list[str]:
    """ORM ↔ 库 的逐列对账，返回**问题描述列表**（空 = 无漂移）。"""
    problems: list[str] = []

    for table in sorted(set(orm) | set(live)):
        if table not in live:
            problems.append(f"[缺表] {table} —— ORM 声明了但库里没有")
            continue
        if table not in orm:
            # 库里多出的整张表：只有 alembic_version 属已知豁免
            if table in ALLOW_EXTRA_COLUMNS:
                continue
            problems.append(f"[多表] {table} —— 库里有但 ORM 没有")
            continue

        orm_cols = orm[table]
        live_cols = live[table]

        for col in sorted(set(orm_cols) - set(live_cols)):
            problems.append(
                f"[缺列] {table}.{col} —— ORM 有、库里没有 ⇒ SELECT 会报 Unknown column"
            )
        for col in sorted(set(live_cols) - set(orm_cols)):
            if _allow_extra(table, col):
                continue
            info = live_cols[col]
            if info.get("notnull_no_default"):
                problems.append(
                    f"[多余列] {table}.{col} —— 库里 NOT NULL 无默认值、ORM 不知道 ⇒ INSERT 会炸"
                )
            else:
                problems.append(f"[多余列] {table}.{col} —— 库里有、ORM 没有（ORM 不会写它）")

        for col in sorted(set(orm_cols) & set(live_cols)):
            want, got = orm_cols[col], live_cols[col]
            # ⚠ 类型：只比家族，不比长度（SQLite 与 MySQL 的 VARCHAR 长度语义不同）
            if want["family"] != got["family"] and got["family"] != "?":
                problems.append(
                    f"[类型] {table}.{col} —— ORM 是 {want['family']}、库里是 {got['family']}"
                )
            # ⚠ 可空性：**只报危险方向**（ORM 可空、库 NOT NULL 无默认值 ⇒ INSERT 炸）
            if want["nullable"] and not got["nullable"] and got.get("notnull_no_default"):
                problems.append(
                    f"[可空性] {table}.{col} —— ORM 可空、库里 NOT NULL 无默认值 ⇒ INSERT 会炸"
                )
            # 唯一性
            if want["unique"] and not got["unique"]:
                problems.append(f"[唯一性] {table}.{col} —— ORM 声明 unique=True、库里没有唯一约束")
            # ⚠ 默认值：ORM 会省略该列、库里没默认值 ⇒ 要么 INSERT 炸，要么静默存 NULL
            #   （判据：ORM 该列**只有** server_default、无 Python 侧 default ⇒ INSERT 时省略）
            if (
                want.get("server_default_only")
                and not got.get("has_default")
                and col not in ALLOW_MISSING_DEFAULTS.get(table, {})
            ):
                if got["nullable"]:
                    problems.append(
                        f"[默认值] {table}.{col} —— ORM 会省略该列、库里没有默认值 ⇒ 静默存 NULL"
                    )
                else:
                    problems.append(
                        f"[默认值] {table}.{col} —— ORM 会省略该列、库里 NOT NULL 无默认值 ⇒ INSERT 会炸"
                    )

    return problems


# ──────────────── CI 模式：按真实启动路径重建一个临时库 ────────────────


def _build_temp_db(db_path: Path) -> str:
    """在临时库里跑**完整启动路径**（alembic + 运行时补列），返回它的 URL。

    ⚠ 只跑 alembic 会**误报** ``positions.deleted_at`` 缺失 ——
    那列是 ``db_migrate.py::ensure_sqlite_columns`` **运行时补**的。
    """
    import subprocess

    url = f"sqlite+aiosqlite:///{db_path}"
    env = {**os.environ, "DATABASE_URL": url, "PYTHONPATH": f"{ROOT}/src:{ROOT}"}
    r = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if r.returncode != 0:
        raise RuntimeError(f"alembic upgrade head 失败：\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")

    # 运行时补列（与 src/app/main.py 的 lifespan 同一步）
    import asyncio

    from sqlalchemy.ext.asyncio import create_async_engine

    from app.utils.db_migrate import ensure_sqlite_columns

    engine = create_async_engine(url)

    async def _patch() -> None:
        try:
            await ensure_sqlite_columns(engine)
        finally:
            await engine.dispose()

    asyncio.run(_patch())
    return url


# ──────────────── 主流程 ────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="schema 漂移门禁：ORM ↔ 真实库逐列对账")
    parser.add_argument(
        "--db-url",
        default=None,
        help="活库 URL（运维模式）。不给则走 CI 模式：重建临时库再对账。",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="打印逐表逐列的明细（人读）",
    )
    args = parser.parse_args(argv)

    orm = _orm_schema()

    tmpdir: tempfile.TemporaryDirectory | None = None
    try:
        if args.db_url:
            url = args.db_url
            print(f"运维模式：比对活库 {url}")
        else:
            tmpdir = tempfile.TemporaryDirectory(prefix="schema-drift-")
            db_path = Path(tmpdir.name) / "drift.db"
            print("CI 模式：按完整启动路径（alembic + 运行时补列）重建临时库…")
            url = _build_temp_db(db_path)

        if url.startswith("sqlite"):
            live = _sqlite_schema(url.split("///", 1)[-1] if "///" in url else url)
        elif url.startswith(("mysql", "mariadb")):
            live = _mysql_schema(url)
        else:
            print(f"[FAIL] 不支持的数据库 URL：{url}")
            return 1
    except Exception as exc:
        print(f"[FAIL] 取 schema 失败：{type(exc).__name__}: {exc}")
        return 1
    finally:
        if tmpdir is not None:
            tmpdir.cleanup()

    problems = _diff(orm, live)

    if args.verbose:
        print("\n逐表对账明细：")
        for table in sorted(set(orm) | set(live)):
            orm_cols = orm.get(table, {})
            live_cols = live.get(table, {})
            status = "OK" if set(orm_cols) == set(live_cols) else "DIFF"
            print(f"  [{status}] {table}（ORM {len(orm_cols)} 列 / 库 {len(live_cols)} 列）")
            for col in sorted(set(orm_cols) | set(live_cols)):
                orm_col = orm_cols.get(col)
                live_col = live_cols.get(col)
                if orm_col and live_col:
                    mark = " " if orm_col["family"] == live_col["family"] else "!"
                    print(
                        f"      {mark} {col:24s} ORM={orm_col['family']:8s} 库={live_col['family']:8s}"
                    )
                elif orm_col:
                    print(f"      ! {col:24s} ORM={orm_col['family']:8s} 库=—— 缺失")
                else:
                    print(f"      ! {col:24s} ORM=——        库={live_col['family']}")

    print()
    if problems:
        print(f"[FAIL] 发现 {len(problems)} 处 schema 漂移：")
        for p in problems:
            print(f"  - {p}")
        print()
        print("修法见 docs/engineering-plan.md §二（收敛 users 形状 / 定向 ALTER）。")
        return 1

    print(
        f"[OK] schema 漂移门禁通过：ORM {len(orm)} 张表与真实库的列集合、类型家族、"
        f"唯一性、可空性全部一致"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
