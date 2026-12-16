#!/usr/bin/env python3
"""生产 MySQL 的 ``users`` 表形状收敛（V0.129.1）。

背景
----
V0.128.8 的实跑审计查出：生产 MySQL 的 ``users`` 表**缺 ``role`` 列**
⇒ ``GET /api/v1/auth/me`` / ``GET /api/v1/admin/users`` / ``POST /api/v1/auth/register``
**三个端点 500**（实测 ``Unknown column 'users.role'``）。

V0.129.0 已在 **SQLite** 侧用迁移 ``u3v4w5x6y7z`` 收敛了形状。
但**生产 MySQL 不能跑 Alembic**（``migrations/env.py`` 硬性拒绝；且那些迁移是
"从零建库"脚本，在已有表的库上会中途失败、留下**半迁移 schema** 且版本号已推进）
⇒ MySQL 侧只能**定向 ALTER**，就是本脚本。

⚠ **为什么单独发版（V0.129.1）**：代码版本可 ``git revert``，
库结构变更要**反向 DDL + 数据回填** ⇒ 混在一版里，回滚时会以为"退代码就够了"。

⚠ **本脚本改的是生产数据**。跑之前必须依次完成（见 ``--help`` 与
``docs/engineering-plan.md`` §二 D）：

1. ``bash scripts/daily_backup.sh`` —— 备份
2. ``sudo bash scripts/verify_backup_restore.sh`` —— 验"能不能恢复"（不只看文件在）
3. **在演练表上跑一遍**（``--rehearse``）—— 同一台 MySQL、同一个库 ⇒ 形态完全一致
4. 才跑真表

用法
----
::

    # 演练（在库里建一张 users_rehearsal 影子表，跑完整套 ALTER，验完删掉）
    python scripts/converge_users_mysql.py --rehearse

    # 真表（先 dry-run 看计划）
    python scripts/converge_users_mysql.py --dry-run
    python scripts/converge_users_mysql.py --apply

    # 指定连接（默认读 .env.prod 的 DATABASE_URL）
    python scripts/converge_users_mysql.py --db-url "mysql+asyncmy://..."

退出码：0 = 成功（或已是目标形状），1 = 失败。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

from asyncmy.constants import CLIENT as MYSQL_CLIENT

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TABLE = "users"
SHADOW = "users_rehearsal"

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

#: legacy 形状要多出来的两列（本脚本要丢掉的）
_LEGACY_COLUMNS = ("username", "is_default")


def _read_db_url(env_file: Path) -> str:
    """从 ``.env.prod`` 读 DATABASE_URL（不把密码落进 argv / 日志）。"""
    if not env_file.is_file():
        raise SystemExit(f"[FAIL] 找不到 {env_file}")
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        if key.strip() == "DATABASE_URL":
            return val.strip().strip('"').strip("'")
    raise SystemExit(f"[FAIL] {env_file} 里没有 DATABASE_URL")


def _redact(url: str) -> str:
    """日志里不出现密码。"""
    if "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host = rest.rsplit("@", 1)
    user = creds.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}"


async def _columns(conn, table: str) -> dict[str, dict[str, Any]]:
    from sqlalchemy import text

    rows = (
        await conn.execute(
            text(
                "SELECT column_name, column_type, is_nullable, IFNULL(column_default, '<NULL>'), extra "
                "FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
            ),
            {"t": table},
        )
    ).fetchall()
    return {
        r[0]: {"type": r[1], "nullable": r[2] == "YES", "default": r[3], "extra": r[4]}
        for r in rows
    }


async def _indexes(conn, table: str) -> list[tuple[str, str, int]]:
    """``[(index_name, column_name, non_unique)]``。"""
    from sqlalchemy import text

    rows = (
        await conn.execute(
            text(
                "SELECT index_name, column_name, non_unique FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = :t AND seq_in_index = 1"
            ),
            {"t": table},
        )
    ).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


def _plan(cols: dict[str, dict[str, Any]], indexes: list[tuple[str, str, int]]) -> list[str]:
    """算出要执行的 DDL/DML 步骤（幂等：已是目标形状 ⇒ 空计划）。"""
    steps: list[str] = []

    # ① 加 role（NOT NULL DEFAULT 'member'）
    if "role" not in cols:
        steps.append(
            f"ALTER TABLE {TABLE} ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'member' "
            f"COMMENT '角色：owner（可管用户）/ member'"
        )
    # ② email 回填（legacy 行 email 是 NULL；username 才是登录名）
    if "username" in cols:
        steps.append(
            f"UPDATE {TABLE} SET email = CASE WHEN username LIKE '%@%' THEN username "
            f"ELSE CONCAT(username, '@localhost.local') END WHERE email IS NULL OR email = ''"
        )
    # ③ id=1 那行给 owner（它是这台机器的主人 ⇒ 给 member 会让 require_owner 403）
    steps.append(f"UPDATE {TABLE} SET role = 'owner' WHERE id = 1")
    # ④ email 改 NOT NULL（ORM 声明如此）
    if cols.get("email", {}).get("nullable"):
        steps.append(f"ALTER TABLE {TABLE} MODIFY COLUMN email VARCHAR(255) NOT NULL")
    # ⑤ 丢 username 的唯一索引（否则 DROP COLUMN 会失败）
    for name, col, non_unique in indexes:
        if col in _LEGACY_COLUMNS and non_unique == 0:
            steps.append(f"ALTER TABLE {TABLE} DROP INDEX {name}")
    # ⑥ 丢历史遗留列（全仓代码与前端都不读）
    for legacy in _LEGACY_COLUMNS:
        if legacy in cols:
            steps.append(f"ALTER TABLE {TABLE} DROP COLUMN {legacy}")
    # ⑦ email 的唯一索引统一改名（生产 uq_users_email → ORM ix_users_email）
    for name, col, non_unique in indexes:
        if col == "email" and non_unique == 0 and name != "ix_users_email":
            steps.append(f"ALTER TABLE {TABLE} RENAME INDEX {name} TO ix_users_email")
            break
    return steps


def _plan_rollback(
    cols: dict[str, dict[str, Any]], indexes: list[tuple[str, str, int]]
) -> list[str]:
    """反向计划：把目标形状还原成 legacy 形状。

    ⚠ **代码版本可 ``git revert``，库结构变更要反向 DDL + 数据回填** ——
    这正是 V0.129.1 单独占一个版本号的原因。
    """
    steps: list[str] = []

    # ① 加回 username（NOT NULL ⇒ 必须先有值）
    if "username" not in cols:
        steps.append(f"ALTER TABLE {TABLE} ADD COLUMN username VARCHAR(64) NOT NULL DEFAULT ''")
    # ② 加回 is_default
    if "is_default" not in cols:
        steps.append(f"ALTER TABLE {TABLE} ADD COLUMN is_default TINYINT(1) NOT NULL DEFAULT 0")
    # ③ email → username（email 是登录名；legacy 的 username 也是登录名）
    steps.append(
        f"UPDATE {TABLE} SET username = CASE WHEN email LIKE '%@%' THEN email "
        f"ELSE CONCAT(email, '@localhost.local') END WHERE username IS NULL OR username = ''"
    )
    # ④ email 改回可空（legacy 形状）
    if cols.get("email", {}).get("nullable") is False:
        steps.append(f"ALTER TABLE {TABLE} MODIFY COLUMN email VARCHAR(255) NULL")
    # ⑤ 删 role
    if "role" in cols:
        steps.append(f"ALTER TABLE {TABLE} DROP COLUMN role")
    # ⑥ email 唯一索引改回 legacy 的名字 + 给 username 建唯一索引
    for name, col, non_unique in indexes:
        if col == "email" and non_unique == 0 and name != "uq_users_email":
            steps.append(f"ALTER TABLE {TABLE} RENAME INDEX {name} TO uq_users_email")
            break
    if not any(c == "username" and nu == 0 for _, c, nu in indexes):
        steps.append(
            f"ALTER TABLE {TABLE} CREATE UNIQUE INDEX uq_users_username ON {TABLE} (username)"
        )
    return steps


async def _run_steps(conn, steps: list[str], *, dry_run: bool) -> None:
    """执行 DDL/DML。

    ⚠ **DDL 在 MySQL 里会隐式提交** ⇒ 不能用 ``engine.begin()`` 的显式事务
    （实测报 "Can't operate on closed transaction inside context manager"）。
    ⇒ 用**自动提交**连接（``isolation_level="AUTOCOMMIT"``）逐条执行。
    """
    from sqlalchemy import text

    for step in steps:
        if dry_run:
            print(f"  [dry-run] {step}")
            continue
        print(f"  [执行] {step}")
        await conn.execute(text(step))
        await conn.commit()


async def _verify(conn, table: str) -> list[str]:
    """收敛后核对：列集合、唯一性、可空性。返回问题列表（空 = 通过）。"""
    from sqlalchemy import text

    problems: list[str] = []
    cols = await _columns(conn, table)
    indexes = await _indexes(conn, table)

    missing = [c for c in _TARGET_COLUMNS if c not in cols]
    extra = [c for c in cols if c not in _TARGET_COLUMNS]
    if missing:
        problems.append(f"缺列: {missing}")
    if extra:
        problems.append(f"多余列: {extra}")
    if cols.get("email", {}).get("nullable"):
        problems.append("email 仍可空（应 NOT NULL）")
    if not any(c == "email" and nu == 0 for _, c, nu in indexes):
        problems.append("email 没有唯一约束")

    # 数据核对：id=1 必须是 owner
    row = (await conn.execute(text(f"SELECT id, email, role FROM {table} WHERE id = 1"))).fetchone()
    if row is None:
        problems.append("id=1 那行不见了")
    else:
        if row[2] != "owner":
            problems.append(f"id=1 的 role={row[2]!r}（应为 'owner'）")
        if not row[1]:
            problems.append("id=1 的 email 为空")

    return problems


async def _rehearse(conn) -> int:
    """在同库建一张影子表，跑完整套 ALTER，验完删掉。

    ⇒ **不需要 root**（应用账号对 ``gold_etf.*`` 有 ALL PRIVILEGES），
    且形态与真表**完全一致**（同一台 MySQL、同一套默认 collation）。
    """
    from sqlalchemy import text

    print(f"[演练] 建影子表 {SHADOW}（复制 {TABLE} 的结构与数据）")
    await conn.execute(text(f"DROP TABLE IF EXISTS {SHADOW}"))
    await conn.execute(text(f"CREATE TABLE {SHADOW} LIKE {TABLE}"))
    await conn.execute(text(f"INSERT INTO {SHADOW} SELECT * FROM {TABLE}"))
    await conn.commit()

    try:
        cols = await _columns(conn, SHADOW)
        indexes = await _indexes(conn, SHADOW)
        steps = _plan(cols, indexes)
        # ⚠ 影子表上的步骤要把表名换掉
        steps = [
            s.replace(f" {TABLE} ", f" {SHADOW} ").replace(f" {TABLE}\n", f" {SHADOW}\n")
            for s in steps
        ]
        steps = [s.replace(f"UPDATE {TABLE} SET", f"UPDATE {SHADOW} SET") for s in steps]
        print(f"[演练] 共 {len(steps)} 步")
        await _run_steps(conn, steps, dry_run=False)

        problems = await _verify(conn, SHADOW)
        if problems:
            print("[FAIL] 演练后核对不通过：")
            for p in problems:
                print(f"  - {p}")
            return 1
        print("[OK] 演练通过：影子表已收敛到目标形状且数据核对无误")
        return 0
    finally:
        await conn.execute(text(f"DROP TABLE IF EXISTS {SHADOW}"))
        await conn.commit()
        print(f"[演练] 影子表 {SHADOW} 已清理")


async def _main(args: argparse.Namespace) -> int:
    from sqlalchemy.ext.asyncio import create_async_engine

    url = args.db_url or _read_db_url(Path(args.env_file))
    print(f"目标库: {_redact(url)}")

    engine = create_async_engine(
        url,
        connect_args={
            "init_command": "SET time_zone='+00:00'",
            "client_flag": MYSQL_CLIENT.FOUND_ROWS,
        },
        pool_pre_ping=True,
        # ⚠ DDL 在 MySQL 里隐式提交 ⇒ 用自动提交，别开显式事务
        isolation_level="AUTOCOMMIT",
    )
    try:
        async with engine.connect() as conn:
            if args.rehearse:
                return await _rehearse(conn)

            cols = await _columns(conn, TABLE)
            indexes = await _indexes(conn, TABLE)
            print(f"[当前] {TABLE} 的列: {list(cols)}")
            steps = _plan_rollback(cols, indexes) if args.rollback else _plan(cols, indexes)
            if not steps:
                print("[OK] 已是目标形状，无需改动")
            else:
                print(f"[计划] 共 {len(steps)} 步：")
                await _run_steps(conn, steps, dry_run=args.dry_run)
                if args.dry_run:
                    print("[dry-run] 未做任何改动")
                    return 0

            problems = await _verify(conn, TABLE)
            if problems:
                print("[FAIL] 收敛后核对不通过：")
                for p in problems:
                    print(f"  - {p}")
                return 1
            print(
                f"[OK] {TABLE} 已收敛到目标形状（列集合 / 唯一性 / 可空性 / id=1 数据全部核对通过）"
            )
            return 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="生产 MySQL 的 users 表形状收敛（V0.129.1）",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="MySQL 连接串。默认读 .env.prod 的 DATABASE_URL。",
    )
    parser.add_argument(
        "--env-file",
        default=str(ROOT / ".env.prod"),
        help="读 DATABASE_URL 的文件（默认 .env.prod）",
    )
    parser.add_argument(
        "--rehearse",
        action="store_true",
        help="演练模式：建影子表跑完整套 ALTER，验完删掉（不改真表）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印计划，不做任何改动",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="**执行**（默认行为；写出来是为了让意图显式，不带它也会执行）",
    )
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="**反向**计划：把目标形状还原成 legacy 形状（代码可 git revert，库结构要反向 DDL）",
    )
    args = parser.parse_args(argv)

    if args.rehearse and args.dry_run:
        print("[FAIL] --rehearse 与 --dry-run 不能同时用")
        return 1

    try:
        return asyncio.run(_main(args))
    except Exception as exc:
        print(f"[FAIL] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
