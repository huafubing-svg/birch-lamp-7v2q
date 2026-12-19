# Figure Series Style Unifier (`figure-series-style-unifier` v6.1.0)

面向 **G01 科研绘图·系列图的素材与风格统一** 的精炼纯 SVG 优先双脚本引擎（`scripts/series_style_engine.py` + `scripts/core_guardrails.py`），统一支持 **Path A 纯 SVG 原地统一**、**Path B 锁定配置新图编排**、**Path C 缺失图回填** 与增量 `inherit-config` 复用。

## 核心能力
- **`init` 智能盘点**：自动区分同目录 `series_*.svg` 与素材 `.svg`，解析多形态 `assets_map.json`、`style.json`、`terms.csv`/`terms.json` 与 `resources.yaml`，自动识别缺失契约图。
- **纯 SVG 精确统一（`harmonize` + `auto_bind_assets`）**：剥离内联全部旧 `<style>`、支持 148 个 CSS 命名色与精确 `alpha×opacity` 乘法、对齐 `<defs><marker>` 箭头至 `connector_color`、跨面板角色字号与线宽统一；原地替换 `<symbol>`/`<use>` 并完整保留 z-order、宿主 `transform`/`mask`、嵌套 `<text>` 标签与组内箭头；幂等统一并审计 `terms.csv`/`terms.json` 跨图术语。
- **契约交付与复用**：输出扁平/嵌套系列图（SVG+PNG）、`style_config.json`、`asset_mapping.json`、`series-style-guide.md`、`panel-audit.csv`、`label-changes.csv`、色卡联审图 `series_contact_sheet.png`、`verify_series_style.py` 与 `result.json`。

## 离线复核
```bash
python3 -B -m unittest discover -s tests -v
python3 -B benchmarks/run_ablation.py
```
