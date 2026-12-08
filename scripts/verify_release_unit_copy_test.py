#!/usr/bin/env python3
"""verify_release_unit_copy.py 的单元测试与回归测试（含漏计 BOM / 重复计入 BOM / 模块增减漂移）。"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import verify_release_unit_copy as vruc

REPO_ROOT = Path(__file__).resolve().parent.parent


class VerifyReleaseUnitCopyTest(unittest.TestCase):
    def _copy_site(self) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="oekit-site-test-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        files = [
            "docs/public/versions.json",
            "docs/public/deps.json",
            *vruc.ZH_FILES,
            *vruc.EN_FILES,
        ]
        for rel in files:
            src = REPO_ROOT / rel
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        return tmp

    def test_current_repo_passes(self) -> None:
        counts, problems = vruc.verify_site(REPO_ROOT)
        self.assertEqual(problems, [])
        self.assertEqual(counts["bom"], 1)
        self.assertEqual(counts["root"] + counts["nested"] + counts["bom"], counts["total"])

    def test_missing_bom_in_index_fails(self) -> None:
        site = self._copy_site()
        p = site / "docs/index.md"
        p.write_text(
            p.read_text(encoding="utf-8").replace(
                "23 个独立发版的根模块 + 23 个嵌套模块 + 1 个 BOM 伞仓 = 47 个发版单元",
                "23 个独立发版的 Go 模块（根模块）＋ 23 个嵌套模块，合计 47 个发版单元",
            ),
            encoding="utf-8",
        )
        _, problems = vruc.verify_site(site)
        self.assertTrue(any("docs/index.md" in x for x in problems), problems)

    def test_missing_bom_in_architecture_fails(self) -> None:
        site = self._copy_site()
        p = site / "docs/about/architecture.md"
        p.write_text(
            p.read_text(encoding="utf-8").replace(
                "23 个独立发版的根模块 + 23 个嵌套模块 + 1 个 BOM 伞仓 = 47 个发版单元",
                "23 个独立发版的 Go 模块仓库（根模块），另有 23 个嵌套模块各自独立发版，合计 47 个发版单元",
            ),
            encoding="utf-8",
        )
        _, problems = vruc.verify_site(site)
        self.assertTrue(any("docs/about/architecture.md" in x for x in problems), problems)

    def test_missing_bom_in_llms_txt_fails(self) -> None:
        site = self._copy_site()
        p = site / "docs/public/llms.txt"
        p.write_text(
            p.read_text(encoding="utf-8").replace(
                "23 个独立发版的根模块 + 23 个嵌套模块 + 1 个 BOM 伞仓 `oekit` = 47 个发版单元",
                "23 个独立发版的 Go 模块（根模块），另有 23 个嵌套模块各自独立发版，合计 47 个发版单元",
            ),
            encoding="utf-8",
        )
        _, problems = vruc.verify_site(site)
        self.assertTrue(any("docs/public/llms.txt" in x for x in problems), problems)

    def test_module_added_drift_fails(self) -> None:
        site = self._copy_site()
        vp = site / "docs/public/versions.json"
        dp = site / "docs/public/deps.json"
        vdata = json.loads(vp.read_text(encoding="utf-8"))
        ddata = json.loads(dp.read_text(encoding="utf-8"))
        vdata["modules"].append({"module": "newmod", "latest": "v0.1.0", "nested": []})
        ddata["units"].append({"unit": "newmod", "module": "github.com/oekit/newmod"})
        vp.write_text(json.dumps(vdata), encoding="utf-8")
        dp.write_text(json.dumps(ddata), encoding="utf-8")

        _, problems = vruc.verify_site(site)
        self.assertTrue(any("口径漂移" in x for x in problems), problems)

    def test_bom_double_counted_in_versions_fails(self) -> None:
        site = self._copy_site()
        vp = site / "docs/public/versions.json"
        vdata = json.loads(vp.read_text(encoding="utf-8"))
        vdata["modules"].append({"module": "oekit", "latest": "v0.12.16", "nested": []})
        vp.write_text(json.dumps(vdata), encoding="utf-8")

        _, problems = vruc.verify_site(site)
        self.assertTrue(any("重复计入根模块" in x for x in problems), problems)

    def test_bom_missing_from_deps_fails(self) -> None:
        site = self._copy_site()
        dp = site / "docs/public/deps.json"
        ddata = json.loads(dp.read_text(encoding="utf-8"))
        ddata["units"] = [u for u in ddata["units"] if u["unit"] != "oekit"]
        dp.write_text(json.dumps(ddata), encoding="utf-8")

        _, problems = vruc.verify_site(site)
        self.assertTrue(any("BOM 伞仓 `oekit` 应恰好出现 1 次" in x for x in problems), problems)

    def test_en_count_drift_fails(self) -> None:
        site = self._copy_site()
        p = site / "docs/en/index.md"
        p.write_text(
            p.read_text(encoding="utf-8").replace(
                "23 independently released root modules + 23 nested modules + 1 BOM umbrella repo = 47 release units",
                "23 independently released root modules + 15 nested modules + 1 BOM umbrella repo = 39 release units",
            ),
            encoding="utf-8",
        )
        _, problems = vruc.verify_site(site)
        self.assertTrue(any("docs/en/index.md" in x for x in problems), problems)


if __name__ == "__main__":
    unittest.main()
