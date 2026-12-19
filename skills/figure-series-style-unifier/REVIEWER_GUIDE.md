# Reviewer Guide — `figure-series-style-unifier` (v6.1.0)

## 快速核查路径
1. **入口与规则**：阅读精炼版 [SKILL.md](SKILL.md) 与 [references/domain-rules.md](references/domain-rules.md)，核对纯 SVG 优先三路径闭环与 `inherit-config` 增量复用。
2. **核心实现**：仅 2 个 Python 脚本 — [scripts/series_style_engine.py](scripts/series_style_engine.py) 与 [scripts/core_guardrails.py](scripts/core_guardrails.py)（零冗余模块、纯标准库 + 可选 Pillow/PyMuPDF/CairoSVG）。
3. **离线验证**：
   ```bash
   python3 -B -m unittest discover -s tests -v
   python3 -B benchmarks/run_ablation.py
   ```
4. **重点核查 `v6.1` 增益（`tests/test_v61_upgrades.py`）**：精确 SVG `alpha×opacity` 乘法 + `<defs><marker>` 箭头配色对齐 + 148 个 CSS 命名色；`01-03` 式 `assets_map.json` + 复用图标原地替换保持 z-order/宿主 `transform`/嵌套 `<text>`/连接箭头；`01-04` 式 `terms.csv` 跨图术语统一与审计；跨面板角色字号与线宽统一及 `status: "completed"` 保障。
