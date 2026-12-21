"""`check_readme_facts.py` 的测试（V0.130.0）。

**为什么现在才有** —— 这道门禁此前**没有任何 pytest 包装**（其余门禁都有），
而它守的恰恰是「文档里的派生数字」⇒ 一旦它自己坏了，**没人会发现**。

**两层断言纪律**（照 ``tests/test_scripts_check_pwa_assets.py``）：

1. **负向**：注入坏数据，确证门禁**真能抓到**。
2. **金标准**：对真实仓库跑一遍，锁住当前的一致性状态。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_readme_facts  # noqa: E402


class TestFactsValues:
    """各项事实的真值本身。"""

    def test_version_matches_source(self) -> None:
        facts = check_readme_facts.Facts()
        init = (REPO_ROOT / "src" / "app" / "__init__.py").read_text(encoding="utf-8")
        assert f'"{facts.version}"' in init

    def test_gate_count_equals_glob(self) -> None:
        """门禁总数 = ``scripts/check_*.py`` + ``check_*.mjs``（活 glob）。"""
        facts = check_readme_facts.Facts()
        expected = len(list((REPO_ROOT / "scripts").glob("check_*.py"))) + len(
            list((REPO_ROOT / "scripts").glob("check_*.mjs"))
        )
        assert facts.gates == expected

    def test_ci_gate_count_covers_all_three_paths(self) -> None:
        """「CI 跑门禁」的口径 = 三类**并集**。

        ⚠ **这是 V0.130.0 的核心断言** —— 此前 README 写「CI 跑其中 7 道」
        而实际是 9 道，**没有任何门禁校这句话** ⇒ 长期腐化。
        """
        import re

        facts = check_readme_facts.Facts()
        ci = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        direct = set(re.findall(r"scripts/(check_[a-z0-9_]+\.(?:py|mjs))", ci))

        via_pytest: set[str] = set()
        for f in (REPO_ROOT / "tests").rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            via_pytest.update(re.findall(r"(?<![a-z0-9_])(check_[a-z0-9_]+\.(?:py|mjs))", text))

        via_shell: set[str] = set()
        for s in (REPO_ROOT / "scripts").glob("*.sh"):
            text = s.read_text(encoding="utf-8")
            via_shell.update(re.findall(r"(?<![a-z0-9_])(check_[a-z0-9_]+\.(?:py|mjs))", text))

        assert facts.gates_in_ci == len(direct | via_pytest | via_shell)
        # ⇒ 至少覆盖「直接调」与「经 shell 包」两类（否则口径退化了也不报红）
        assert direct, "ci.yml 里应当有直接调用的门禁"
        assert via_shell, "scripts/*.sh 里应当有被间接调用的门禁"

    def test_all_gates_are_in_ci(self) -> None:
        """**全部**门禁都在 CI 里跑（V0.130.0 的目标）。

        ⚠ 这条断言是"当前状态"的锁 —— 将来若有意把某道门禁移出 CI，
        这条会变红 ⇒ 那时应当**显式改这条断言**，而不是让它悄悄漂过去。
        """
        facts = check_readme_facts.Facts()
        assert facts.gates_in_ci == facts.gates, (
            f"有 {facts.gates - facts.gates_in_ci} 道门禁不在 CI 里跑："
            f"{facts.gates} 道总数 vs {facts.gates_in_ci} 道在 CI"
        )


class TestGoldenStandard:
    """金标准：真实仓库当前必须一致。"""

    def test_real_repo_passes(self) -> None:
        """README 的 facts 块与代码实际值一致 ⇒ 门禁退出码 0。"""
        assert check_readme_facts.main() == 0

    @pytest.mark.parametrize(
        ("label", "wrong"),
        [
            ("当前版本", "V0.0.0"),
            ("CI 跑门禁", "3"),
            ("脚本门禁", "1"),
        ],
    )
    def test_detects_wrong_fact(self, tmp_path: Path, label: str, wrong: str) -> None:
        """**负向**：把某个事实改错 ⇒ 门禁必须报红。

        ⚠ 用 tmp_path 造一份假的 README，**不动真实仓库**
        （文档里的真实数字不能被测试改坏）。
        """
        doc = tmp_path / "README.md"
        original = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        doc.write_text(
            original.replace(f"| {label} |", f"| {label} | **X** |", 1), encoding="utf-8"
        )

        # 让门禁只读这份假文档
        original_files = check_readme_facts.DOC_FILES
        try:
            check_readme_facts.DOC_FILES = [doc]
            rc = check_readme_facts.main()
        finally:
            check_readme_facts.DOC_FILES = original_files
        assert rc == 1, f"把「{label}」改错后门禁应当报红"
