#!/usr/bin/env python3
"""校验站点首页、架构总览、AI Agent 指南及 llms.txt 的发版单元分类与总数口径。

事实来源：站点内的 `docs/public/versions.json` 与 `docs/public/deps.json`。
校验内容：
1. `versions.json` 中的根模块集合不包含 BOM 伞仓 `oekit`（避免重复计入）；
2. `deps.json` 中 `oekit` 恰好出现一次，且根模块集合、嵌套模块集合与 `versions.json` 完全一致；
3. 根模块数 + 嵌套模块数 + 1 个 BOM 伞仓 = 发版单元总数；
4. 中文入口（`docs/index.md`、`docs/about/architecture.md`、`docs/guide/ai-agent.md`、
   `docs/public/llms.txt`）与英文入口（`docs/en/index.md`、`docs/en/about/architecture.md`、
   `docs/en/guide/ai-agent.md`）均明确包含完整的「根模块 + 嵌套模块 + 1 个 BOM 伞仓 = 总数」
   三段式分类口径，且各项数字与事实来源完全一致。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BOM_UNIT = "oekit"

ZH_FILES = (
    "docs/index.md",
    "docs/about/architecture.md",
    "docs/guide/ai-agent.md",
    "docs/public/llms.txt",
)

EN_FILES = (
    "docs/en/index.md",
    "docs/en/about/architecture.md",
    "docs/en/guide/ai-agent.md",
)

ZH_BREAKDOWN_RE = re.compile(
    r"(\d+)\s*个独立发版的根模块\s*[+＋]\s*(\d+)\s*个嵌套模块\s*[+＋]\s*(\d+)\s*个\s*BOM\s*伞仓"
    r"(?:\s*`oekit`)?\s*=\s*(\d+)\s*个发版单元"
)

EN_BREAKDOWN_RE = re.compile(
    r"(\d+)\s+independently released root modules\s*\+\s*(\d+)\s+nested modules\s*\+\s*(\d+)\s+"
    r"BOM umbrella repo(?:\s*`oekit`)?\s*=\s*(\d+)\s+release units"
)


def load_authoritative_counts(site: Path) -> tuple[dict[str, int], list[str]]:
    """从 versions.json 和 deps.json 提取并交叉校验发版单元计数。"""
    problems: list[str] = []
    versions_path = site / "docs/public/versions.json"
    deps_path = site / "docs/public/deps.json"

    if not versions_path.is_file():
        return {}, [f"缺少权威数据文件: {versions_path.relative_to(site)}"]
    if not deps_path.is_file():
        return {}, [f"缺少权威数据文件: {deps_path.relative_to(site)}"]

    versions = json.loads(versions_path.read_text(encoding="utf-8"))
    deps = json.loads(deps_path.read_text(encoding="utf-8"))

    modules = versions.get("modules", [])
    v_roots = [m["module"] for m in modules]
    if BOM_UNIT in v_roots:
        problems.append(
            f"docs/public/versions.json: BOM 伞仓 `{BOM_UNIT}` 被重复计入根模块列表 `modules`"
        )
    if len(v_roots) != len(set(v_roots)):
        problems.append("docs/public/versions.json: `modules` 存在重复根模块")

    v_nested: list[str] = []
    for m in modules:
        root_name = m["module"]
        for sub in m.get("nested", []):
            sub_name = sub.get("path") or sub.get("module") if isinstance(sub, dict) else str(sub)
            v_nested.append(sub_name if sub_name.startswith(f"{root_name}/") else f"{root_name}/{sub_name}")
    if len(v_nested) != len(set(v_nested)):
        problems.append("docs/public/versions.json: `nested` 存在重复嵌套模块")

    units = deps.get("units", [])
    d_unit_names = [u["unit"] for u in units]
    bom_count = d_unit_names.count(BOM_UNIT)
    if bom_count != 1:
        problems.append(
            f"docs/public/deps.json: BOM 伞仓 `{BOM_UNIT}` 应恰好出现 1 次，实际出现 {bom_count} 次"
        )

    d_roots = [u for u in d_unit_names if "/" not in u and u != BOM_UNIT]
    d_nested = [u for u in d_unit_names if "/" in u]

    if set(d_roots) != set(v_roots):
        only_v = sorted(set(v_roots) - set(d_roots))
        only_d = sorted(set(d_roots) - set(v_roots))
        problems.append(
            f"根模块集合在 versions.json 与 deps.json 不一致（仅 versions: {only_v}；仅 deps: {only_d}）"
        )
    if set(d_nested) != set(v_nested):
        only_v = sorted(set(v_nested) - set(d_nested))
        only_d = sorted(set(d_nested) - set(v_nested))
        problems.append(
            f"嵌套模块集合在 versions.json 与 deps.json 不一致（仅 versions: {only_v}；仅 deps: {only_d}）"
        )

    root_count = len(v_roots)
    nested_count = len(v_nested)
    total_count = root_count + nested_count + bom_count
    if len(units) != total_count:
        problems.append(
            f"docs/public/deps.json: units 总数 ({len(units)}) 与 根({root_count})+嵌套({nested_count})+BOM({bom_count})={total_count} 不一致"
        )

    counts = {
        "root": root_count,
        "nested": nested_count,
        "bom": bom_count,
        "total": total_count,
    }
    return counts, problems


def _check_file(site: Path, rel: str, pattern: re.Pattern[str], counts: dict[str, int]) -> list[str]:
    path = site / rel
    if not path.is_file():
        return [f"{rel}: 文件缺失"]
    text = path.read_text(encoding="utf-8")
    matches = list(pattern.finditer(text))
    if not matches:
        return [
            f"{rel}: 缺少完整的三段式发版单元口径"
            f"（应明确包含 根模块 {counts['root']} + 嵌套模块 {counts['nested']} + BOM {counts['bom']} = 总计 {counts['total']}）"
        ]
    problems: list[str] = []
    for m in matches:
        r, n, b, t = (int(m.group(i)) for i in (1, 2, 3, 4))
        if r + n + b != t:
            problems.append(f"{rel}: 算式不自洽（{r} + {n} + {b} != {t}）")
        if (r, n, b, t) != (counts["root"], counts["nested"], counts["bom"], counts["total"]):
            problems.append(
                f"{rel}: 发版单元口径漂移（文案为 {r}+{n}+{b}={t}，"
                f"权威清单为 {counts['root']}+{counts['nested']}+{counts['bom']}={counts['total']}）"
            )
    return problems


def verify_site(site: Path) -> tuple[dict[str, int], list[str]]:
    counts, problems = load_authoritative_counts(site)
    if not counts:
        return counts, problems
    for rel in ZH_FILES:
        problems.extend(_check_file(site, rel, ZH_BREAKDOWN_RE, counts))
    for rel in EN_FILES:
        problems.extend(_check_file(site, rel, EN_BREAKDOWN_RE, counts))
    return counts, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验站点发版单元分类与总数口径（含 BOM）")
    parser.add_argument("--site", type=Path, default=Path("."), help="站点仓库根目录")
    args = parser.parse_args(argv)

    counts, problems = verify_site(args.site.resolve())
    if problems:
        for p in problems:
            print(f"❌ {p}", file=sys.stderr)
        return 1

    print(
        f"✅ 发版单元口径校验通过：{counts['root']} 个独立发版的根模块 + "
        f"{counts['nested']} 个嵌套模块 + {counts['bom']} 个 BOM 伞仓 = {counts['total']} 个发版单元"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
