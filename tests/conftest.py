"""pytest 全局配置：隔离测试数据库 + 内存级异步客户端。"""

import os
from pathlib import Path

# 必须在导入 app 之前设置环境变量，
# 保证 config / repositories 使用独立的测试库，不污染正式 data/。
REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_DB = Path(__file__).resolve().parent / "test_gold_etf.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB}"
os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "false"

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.repositories.db import async_session_factory, engine  # noqa: E402

# ── V0.130.0：可选的「按迁移链建库」测试模式 ──
#
# 为什么需要
# ----------
# 默认模式（``PM_TEST_SCHEMA=orm``）用 ``Base.metadata.create_all`` 建表
# ⇒ **测试库永远等于 ORM** ⇒ 「ORM 与真实库的差异」这类问题**结构上测不出来**
# （V0.128.8 审计查出的生产 `users` 表缺 `role` 列 ⇒ 三个端点 500，
#   而**全量用例全绿** —— 就是这个洞）。
#
# ⇒ ``PM_TEST_SCHEMA=migrations`` 模式：**按生产启动路径建库**
# （``alembic upgrade head`` **+** ``ensure_sqlite_columns`` 运行时补列），
# 每个用例**只清数据、不重建表** ⇒ 测试跑在与生产同源的 schema 上。
#
# ⚠ **两条路径的差别正是要测的东西**：迁移链建出的库与 ORM 若有差异，
#    这个模式会让它**炸出来**。
#
# 用法：``PM_TEST_SCHEMA=migrations pytest -q``
TEST_SCHEMA_MODE = os.environ.get("PM_TEST_SCHEMA", "orm").strip().lower()


@pytest.fixture(scope="session", autouse=True)
async def _build_schema_by_migrations() -> None:
    """按**迁移链**建库（仅 ``PM_TEST_SCHEMA=migrations`` 模式）。

    复现生产启动路径：``alembic upgrade head`` **+** ``ensure_sqlite_columns``。
    ⚠ **必须加上运行时补列那一步** —— ``positions.deleted_at`` 之类是
    ``db_migrate.py`` 补的、迁移链里没有（``grep deleted_at migrations/versions/*.py``
    ⇒ 0 命中）⇒ 只跑 alembic 的库与生产启动后的库**不是一回事**。

    只在 session 级跑**一次**（每个用例跑一次 alembic 会让两千多个用例慢到不可用）。
    """
    if TEST_SCHEMA_MODE != "migrations":
        yield
        return

    import subprocess
    import sys

    # ① 先 dispose 连接池，再删旧库文件（含 -wal / -shm）
    # ⚠ **顺序不能反**：`engine` 是模块级单例、导入时就建好了连接池 ⇒
    #    SQLite 会继续用**已删除但仍打开**的旧 inode ⇒
    #    alembic 以为表不存在、重新建了 users（带 role），
    #    但测试读到的却是旧 inode 里的表（**没有 role**）⇒
    #    实测报 "no such column: users.role"。
    await engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{TEST_DB}{suffix}")
        if candidate.exists():
            candidate.unlink()

    # ② 跑迁移链（子进程，与 main._run_alembic_upgrade 同一条路）
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{TEST_DB}",
        "PYTHONPATH": f"{REPO_ROOT}/src:{REPO_ROOT}",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"迁移链建库失败：\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")

    # ③ 运行时补列（与生产 lifespan 的 ensure_sqlite_columns 同一函数）
    from app.utils.db_migrate import ensure_sqlite_columns

    await ensure_sqlite_columns(engine)

    yield


async def _clear_data_only() -> None:
    """只清数据、不动表结构（迁移链模式下每个用例前调用）。

    ⚠ **顺序**：按依赖倒序删（先子后父）⇒ 否则外键会挡。
    ``Base.metadata.sorted_tables`` 已按依赖排好序 ⇒ 倒着删。
    ⚠ ``alembic_version`` 不清（那是版本账本，不是数据）。
    """
    from sqlalchemy import text

    tables = [t for t in reversed(Base.metadata.sorted_tables) if t.name != "alembic_version"]
    async with engine.begin() as conn:
        for table in tables:
            await conn.execute(text(f'DELETE FROM "{table.name}"'))
        # 自增序列归零（SQLite 的 AUTOINCREMENT 会记住最大值 ⇒ 不归零的话
        # 用例里新建的行 id 会一直往上飘，部分断言依赖固定 id）
        for table in tables:
            if table.autoincrement_column is not None:
                seq = table.name + "_seq"
                await conn.execute(text(f"DELETE FROM sqlite_sequence WHERE name = '{seq}'"))


@pytest.fixture(autouse=True)
async def _reset_db() -> None:
    """每个用例前重建数据表，保证用例之间完全隔离。"""
    # V0.79.0 Step G：清空后台任务追踪集合。
    #
    # ⚠ V0.80.0 更正：原注释写「不能 await 它们，否则 Event loop is closed」
    # （悬挂 task 可能绑定在已关闭的 loop 上，gather 会 RuntimeError）——
    # **那个理由成立，但据此得出的「只 clear() 就够了」是错的**。
    # clear() 只丢掉强引用，task 仍在运行；而锁的**真正持有者是连接池**
    # （见下方 `engine.dispose()` 的说明），清 task 只是辅助。
    # 这里保持 clear() 不 await：它能回收引用，且不引入跨 loop 的 await 风险。
    from app.services.background import _BACKGROUND_TASKS

    _BACKGROUND_TASKS.clear()

    from app.repositories import market_data
    from app.services import backtest_throttle as throttle
    from app.services import cache as served_cache
    from app.services import macro as macro_mod  # V0.79.0 Step E：模块级 _CACHE
    from app.services import price_forecast as forecast_mod  # V0.127.0：区间预测缓存
    from app.services import task_registry  # V0.79.0 Step G
    from app.services.settings import clear_weights_cache

    clear_weights_cache()  # 配置内存缓存随库重建失效
    served_cache.invalidate()  # 当日 served 缓存：跨测试隔离（避免模块级缓存污染）
    throttle.clear()  # 回测 5 分钟节流缓存（V0.71.0）
    task_registry.clear()  # 异步任务注册表（V0.79.0 Step G）
    # V0.79.0 Step E：MacroFactorService._CACHE 是模块级 dict，跨测试必须清空
    macro_mod._CACHE = {"ts": 0.0, "result": None}
    # V0.127.0：PriceForecastService._CACHE 是模块级 dict，跨测试必须清空
    # （key 含最新收盘日与收盘价，但不同用例可能种下同样的日期 ⇒ 必须清）
    forecast_mod.clear_cache()
    # V0.60.0：行情缓存（_cache_get/_cache_set）也是进程级 dict，跨测试必须清空
    with market_data._CACHE_LOCK:
        market_data._CACHE.clear()

    # ⚠⚠ V0.80.0 修 database is locked：drop_all / create_all 之前先 dispose 连接池。
    #
    # 根因由 SQLAlchemy 自己打印在告警里：
    #   "The garbage collector is trying to clean up non-checked-in connection
    #    <AdaptedConnection ...> ... Please ensure that SQLAlchemy pooled connections
    #    are returned to the pool explicitly"
    #
    # 成因链条（三环缺一不可）：
    #   ① `repositories/db.py` 的 `engine` 是**模块级单例**，导入时创建 ⇒
    #      连接池被**第一个** event loop 的线程绑定；
    #   ② pytest-asyncio 默认**每个测试函数新建 event_loop**（asyncio_mode=auto）；
    #   ③ 上一个用例遗留的 pooled 连接**没有 check-in** ⇒ 本用例的 drop_all
    #      在旧连接上执行 ⇒ sqlite 报 database is locked。
    #
    # ⚠ 不是「掩盖问题」：dispose 正是上面那句 SQLAlchemy 告警要求的
    # 「return connections to the pool explicitly」。dispose 后 pool 会重建，
    # 下一个用例的 engine.begin() 自然拿到新连接 —— 语义正确。
    #
    # **负向验证（2026-10-07）**：移除此行 ⇒ `test_async_backtest.py`
    # 精确复现「1 passed / 10 errors」；加回 ⇒「11 passed」。
    # 因果关系已确认，不是碰巧通过。
    await engine.dispose()

    if TEST_SCHEMA_MODE == "migrations":
        # 迁移链模式：**只清数据**，表结构保持"生产同款"
        await _clear_data_only()
    else:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(autouse=True)
def _reset_sse_app_status() -> None:
    """每个用例前重置 sse_starlette 的模块级 ``AppStatus`` 全局。

    **为什么需要（V0.116.1 修 CI 预存红）**
    ``sse_starlette.sse.AppStatus`` 是**类级全局**：

    - ``should_exit_event`` 在 ``_listen_for_exit_signal()`` 里**惰性**创建
      （``if AppStatus.should_exit_event is None: AppStatus.should_exit_event = anyio.Event()``），
      一旦创建就**永久留在类上**；
    - ``anyio.Event`` 在 Python 3.10+ 底下的 ``asyncio.Event`` 会在**首次 await 时**
      把 ``_loop`` 绑死（``asyncio.mixins._get_loop``）；
    - pytest-asyncio 默认**每个测试函数新建 event_loop** ⇒ 第二个用到 SSE 的用例
      await 了一个**绑在别的 loop 上**的 Event ⇒
      ``RuntimeError: ... is bound to a different event loop``。

    **症状**：``tests/test_api/test_ai_chat_endpoints.py`` 里
    ``test_send_message_stream_error_event_yields_error`` **单跑必绿**、
    **跑整个文件必挂** —— 典型的「同文件内测试顺序污染」，不是 flaky。

    **修法**：每个用例前把这两个全局清回初始值，让 Event 在**本用例自己的 loop**
    里重新惰性创建。

    ⚠ 只重置 ``should_exit_event`` 不够 —— ``should_exit=True`` 同样会短路
    ``_listen_for_exit_signal`` 的等待逻辑（它开头就 ``if AppStatus.should_exit: return``），
    那个状态下 SSE 的关闭信号被吞掉。两个一起重置。
    """
    from sse_starlette.sse import AppStatus

    AppStatus.should_exit_event = None
    AppStatus.should_exit = False


@pytest.fixture
async def db_session():
    """服务层测试用的独立数据库会话。"""
    async with async_session_factory() as session:
        yield session


@pytest.fixture
async def client() -> AsyncClient:
    """内存级异步测试客户端：直接走 ASGI 通道，不监听端口。"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
