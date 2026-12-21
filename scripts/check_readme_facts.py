#!/usr/bin/env python
"""README / docs **派生事实**门禁（V0.128.6）。

为什么需要这道门禁
------------------
文档里的「当前版本 / 用例数 / 门禁数 / 页面数 / 里程碑份数 / i18n key 数」都是
**派生数字** —— 它们由代码与产物决定，**写死就必然腐化**。

实测证据（2026-12-06）：根 ``README.md`` 写着 **V0.127.1**，而应用实际已经是
**V0.128.5** —— **落后 7 个版本**；同时用例数（2285 vs 2316）、门禁数（10 vs 15）、
里程碑份数（13 vs 14）、子页数（14 vs 15）、i18n key 数（1569/1570/1455 vs
1630/1516/1631）**全部是错的**，而**没有任何门禁会报红**。

⚠ 为什么不能简单地「扫全文里的数字」：
文档里**大量**数字是**历史值**（版本历程里的 V0.126.0、算例里的 442.08 …），
无差别扫描会天天假红。
⇒ 做法：文档里必须把「当前事实」集中写在**带锚点**的段落里（本门禁按锚点核对），
其余数字不管。这样既不误判历史值，也不漏判当前值。

判据形式
--------
文档里写（**锚点标记刻意取得很独特**，免得被正文里提到时误判）::

    <!-- facts:begin -->
    | 当前版本 | **V0.128.5** | ... |
    | 测试用例 | **2316** 个用例（CI 口径） | ... |
    <!-- facts:end -->

本门禁逐行核对 ``<!-- facts -->`` 与 ``<!-- /facts -->`` 之间的**每一个**
``| 标签 | 值 |`` 行：标签必须在本门禁的已知清单里，值必须等于代码实际值。

⇒ 任何一项对不上 ⇒ **变红**（附实际值与文档值）。
⇒ 锚点外的文字一律不看（历史值 / 算例 / 其它说明不受影响）。

跑法
----
::

    PYTHONPATH=src:. .venv/bin/python scripts/check_readme_facts.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: 被核对的文件（根 README + docs 直接子文件）
DOC_FILES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]

#: 锚点标记
FACT_BEGIN = "<!-- facts:begin -->"
FACT_END = "<!-- facts:end -->"

#: 表格行：`| 标签 | 值 | ...`
ROW_RE = re.compile(r"^\|\s*(?P<label>[^|]+?)\s*\|\s*(?P<value>[^|]+?)\s*(?:\||$)")
#: 标签里的行内代码/粗体标记要剥掉
STRIP_RE = re.compile(r"[`*_]")


class Facts:
    """各项事实的真值（从代码 / 产物现算）。"""

    def __init__(self) -> None:
        self.version = self._version()
        self.static_pages = len(list((ROOT / "static").glob("*.html")))
        self.scenes = self._count(r"^\s{6}key: \"", ROOT / "static" / "topnav.js")
        self.subpages = self._count(r"path: \"/", ROOT / "static" / "topnav.js") - self.scenes
        self.gates = len(list((ROOT / "scripts").glob("check_*.py"))) + len(
            list((ROOT / "scripts").glob("check_*.mjs"))
        )
        self.gates_in_ci = self._count_ci_gates()
        self.milestones = len(list((ROOT / "docs" / "releases" / "milestones").glob("m*.md")))
        self.i18n = {
            lang: self._count(r"^\s+\"[a-z0-9._-]+\":", ROOT / "static" / "i18n" / f"{lang}.js")
            for lang in ("zh-CN", "zh-TW", "en-US")
        }
        self.tests_ci = self._collect_tests()

    # ── 取值 ──

    @staticmethod
    def _count_ci_gates() -> int:
        """**CI 里真正跑了几道门禁**。

        ⚠ V0.130.0 起纳入 facts 门禁 —— 此前 README 写「CI 跑其中 7 道」而
        实际是 9 道，**没有任何门禁校这句话** ⇒ 它能长期腐化。
        （同类教训：memory「写死的页面数字会腐化」）

        口径：从 ``.github/workflows/ci.yml`` 里数出**真正会被执行**的门禁 ——
        ① ``run:`` 步骤里直接调 ``scripts/check_*`` 的；
        ② 经 pytest 包进去的（``check_cluster_render.mjs``）；
        ③ 经 shell 脚本包进去的（``scripts/ci_browser_gates.sh`` 里的 4 道）。
        ⇒ 这三类的**并集**才是「CI 跑了几道」。
        """
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        # ① run: 步骤里直接调 scripts/check_*.py|mjs
        direct = set(re.findall(r"scripts/(check_[a-z0-9_]+\.(?:py|mjs))", ci))
        # ② 经 pytest 包进去的（tests/ 下引用了脚本名）
        via_pytest: set[str] = set()
        for test_file in (ROOT / "tests").rglob("*.py"):
            text = test_file.read_text(encoding="utf-8")
            for name in re.findall(r"(?<![a-z0-9_])(check_[a-z0-9_]+\.(?:py|mjs))", text):
                via_pytest.add(name)
        # ③ 经 shell 脚本包进去的（脚本里列出 gate 名）
        via_shell: set[str] = set()
        for sh in (ROOT / "scripts").glob("*.sh"):
            text = sh.read_text(encoding="utf-8")
            for name in re.findall(r"(?<![a-z0-9_])(check_[a-z0-9_]+\.(?:py|mjs))", text):
                via_shell.add(name)
        return len(direct | via_pytest | via_shell)

    @staticmethod
    def _version() -> str:
        text = (ROOT / "src" / "app" / "__init__.py").read_text(encoding="utf-8")
        m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
        if not m:
            raise RuntimeError("读不到 __version__")
        return m.group(1)

    @staticmethod
    def _count(pattern: str, path: Path) -> int:
        rx = re.compile(pattern, re.M)
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if rx.search(line))

    @staticmethod
    def _collect_tests() -> int:
        """pytest 用例数（**CI 口径**：排除 2 个联网 fetcher 文件）。

        ⚠ 用 ``--collect-only`` ⇒ 只读、**不建表** ⇒ 不会与全量跑抢 SQLite 锁。
        """
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "--ignore=tests/test_services/test_irfcl_fetcher.py",
            "--ignore=tests/test_services/test_h15_fetcher.py",
        ]
        env = {"PYTHONPATH": f"src:{'.'}"}
        import os

        env_full = {**os.environ, **env}
        try:
            out = subprocess.run(
                cmd, cwd=ROOT, capture_output=True, text=True, timeout=300, env=env_full
            ).stdout
        except (subprocess.TimeoutExpired, OSError) as exc:
            raise RuntimeError(f"pytest 收集失败：{exc}") from exc
        m = re.search(r"(\d+) tests? collected", out)
        if not m:
            raise RuntimeError("pytest 收集结果里找不到用例数")
        return int(m.group(1))


#: 标签 → (取值函数, 期望文本构造)
#: 标签写成「机器可读」的形式，门禁据此逐项核对。
LABELS: dict[str, tuple[str, str]] = {
    "当前版本": ("version", "V{version}"),
    "静态页": ("static_pages", "{static_pages}"),
    "顶栏场景": ("scenes", "{scenes}"),
    "顶栏子页": ("subpages", "{subpages}"),
    "脚本门禁": ("gates", "{gates}"),
    "CI 跑门禁": ("gates_in_ci", "{gates_in_ci}"),
    "里程碑": ("milestones", "{milestones}"),
    "测试用例": ("tests_ci", "{tests_ci}"),
    "i18n key": ("i18n", "{i18n_zh}/{i18n_tw}/{i18n_en}"),
}


def fmt(facts: Facts, kind: str) -> str:
    if kind == "version":
        return f"V{facts.version}"
    if kind == "i18n":
        return f"{facts.i18n['zh-CN']}/{facts.i18n['zh-TW']}/{facts.i18n['en-US']}"
    return str(getattr(facts, kind))


def _display_path(doc: Path) -> str:
    """文档的显示路径（相对仓库根）。

    ⚠ ``Path.relative_to`` 在文档**不在仓库根下**时会抛 ``ValueError``
    ⇒ 门禁会**崩掉**而不是报出真实问题。
    ⇒ 这里容错：不在根下就显示绝对路径。
    （实测：单测用 tmp_path 造假文档时崩在这行。）
    """
    try:
        return str(doc.relative_to(ROOT))
    except ValueError:
        return str(doc)


def main() -> int:
    facts = Facts()
    print("事实真值：")
    print(f"  当前版本      = V{facts.version}")
    print(f"  静态页        = {facts.static_pages}")
    print(f"  顶栏场景/子页 = {facts.scenes} / {facts.subpages}")
    print(f"  脚本门禁      = {facts.gates}")
    print(f"  CI 跑门禁     = {facts.gates_in_ci}")
    print(f"  里程碑        = {facts.milestones}")
    print(f"  测试用例(CI)  = {facts.tests_ci}")
    print(f"  i18n key      = {facts.i18n['zh-CN']}/{facts.i18n['zh-TW']}/{facts.i18n['en-US']}\n")

    errors: list[str] = []
    checked = 0
    for doc in DOC_FILES:
        if not doc.exists():
            continue
        text = doc.read_text(encoding="utf-8")
        if FACT_BEGIN not in text:
            continue
        if FACT_END not in text:
            errors.append(f"{_display_path(doc)}: 有 {FACT_BEGIN} 但没有 {FACT_END}")
            continue
        block = text.split(FACT_BEGIN, 1)[1].split(FACT_END, 1)[0]
        for line in block.splitlines():
            m = ROW_RE.match(line.strip())
            if not m:
                continue
            label = STRIP_RE.sub("", m.group("label")).strip()
            value = STRIP_RE.sub("", m.group("value")).strip()
            # 跳过表头行与分隔行（`| 项 | 值 | …` / `|---|---|`）
            if not label or set(label) <= {"-"}:
                continue
            if label in ("项", "标签", "事实") or label.startswith("---"):
                continue
            if label not in LABELS:
                errors.append(
                    f"{_display_path(doc)}: 事实区里的标签「{label}」不在门禁已知清单里"
                    f"（已知：{', '.join(LABELS)}）"
                )
                continue
            kind, _ = LABELS[label]
            expect = fmt(facts, kind)
            checked += 1
            if value != expect:
                errors.append(
                    f"{_display_path(doc)}: 「{label}」写的是「{value}」，实际是「{expect}」"
                )

    print(f"核对了 {checked} 项事实")
    if errors:
        print("\n[FAIL] 文档里的派生事实与代码对不上：")
        for e in errors:
            print(f"  ✗ {e}")
        return 1
    print("[OK] 文档事实门禁通过：所有被标注为「当前」的派生数字与代码一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
