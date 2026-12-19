---
name: figure-series-style-unifier
description: Unify scientific SVG figure series with shared reusable vector assets, locked palette/typography/strokes/corner-radii, and canonical terminology (G01). Lean 2-script pure-SVG-first engine featuring full CSS <style> strip/inline (148 named colors, exact alpha*opacity multiplication, <defs><marker> arrowhead alignment), in-place <symbol>/<use> binding preserving z-order, transforms, nested <text> & arrows, normalized terms.csv/terms.json unification, Path B SVG composition, Path C missing-figure backfill, inherit-config reuse, and contact-sheet audit.
license: MIT
metadata:
  version: "7.0.0"
  compatibility: "Python 3.9+ with Pillow (optional cairosvg / pymupdf / rsvg-convert)"
---

# 科研绘图｜G01 系列图素材复用与风格统一（v7.0）

> 预算：**64 请求 / 900 秒 / 16,384 tokens**。轻量双脚本（`series_style_engine.py` + `core_guardrails.py`）三步闭环：**盘点锁规 (`init` / `inherit-config`) → 矢量统一与增补 (`Path A / B / C`) → 量化复核与契约交付 (`build` + `verify`)**；详尽规则与提示词模板见 [references/domain-rules.md](references/domain-rules.md)。

## 4 条不可违背的红线
1. **科学内容与拓扑零篡改**：完整保留对象数量、阶段顺序、布局朝向、箭头方向与虚实、数值、单位大小写（`mW`≠`MW`、`mg`≠`Mg`）、比较符与上下标，绝不臆造科学内容。
2. **素材与样式真复用**：同一对象跨图复用给定 `.svg` 素材（`<defs><symbol>` + `<use>` 原地替换，保持层序、宿主 `transform`、卡片框、嵌套 `<text>` 零遮挡与连接箭头）及锁定规则（`style.json` + `assets_map.json` + `terms.csv`/`terms.json`）。
3. **零旧样式与隐式漂移残留**：剥离内联旧 `<style>`（含 `:root`/`var()`/`rgba()`/`hsl()`/148 命名色与精确 `alpha×opacity`）、对齐 `<defs><marker>` 箭头色、补齐缺失画布底色、跨图统一**含无标签 `<text>`/`<tspan>` 层级字号、隐式 `stroke-width` 与卡片圆角**，并支持跨 `<tspan>` 术语统一。
4. **契约对齐与如实交付**：扁平/嵌套路径与 `result.json` 顶层字段严格对齐 `/input/case.json` 的 `output_contract`；交付真实图稿与可复用配置，软告警不误伤有效成品图。

## 第 1 步：盘点素材、区分系列与锁定配置（`init` / `inherit-config`）

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/series_style_engine.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
cp /app/work/series-spec.starter.json /app/work/series-spec.json
```

仅首次复制 starter（后续直接编辑 `/app/work/series-spec.json`，切勿覆盖）。阅读 `/app/work/corpus-digest.md`（汇集 `environment/resources.yaml`、同目录 `series_*.svg` 与素材 `.svg` 自动区分、`style.json`、`assets_map.json`（含 `required_counts`）、`terms.csv`/`terms.json`、`off_palette` 偏差与缺失契约图 `missing_required_figures`）。增量新增/替换图稿若输入已有既有 `style_config.json` 与 `asset_mapping.json`，先运行不可变继承：

```bash
python3 -B "$SKILL_DIR/scripts/series_style_engine.py" inherit-config \
  --style /input/style_config.json --mapping /input/asset_mapping.json \
  --out-style /app/work/style_config.json --out-mapping /app/work/asset_mapping.json \
  --spec /app/work/series-spec.json
```

## 第 2 步：按需选路径完善 `/app/work/series-spec.json`

### Path A — 纯 SVG 系列原地统一（默认主路径）
- 核对 `target_svgs`（仅列系列主图，自动排除独立素材 `.svg`）、`style_tokens`（锁定 `font_family`、`font_sizes` 角色字号、`palette`/`connector_color`、`stroke_width`/`connector_width`、`corner_radius`、`background`）、`color_remapping`、`term_replacements`（默认自动合并 `terms.csv`/`terms.json`，幂等且规范化空格/大小写）与 `protected_by_file`。
- **原地素材绑定**：`"auto_bind_assets": true` 自动按 `id`/`class`/`data-object`/`stage_to_asset` 及组内（含嵌套标签组）`<text>` 回退（`label_ancestor`）注入统一着色的 `<symbol>`+`<use>`，**严格保留原有 z-order、宿主 `transform`/`clip-path`/`opacity`/`mask`、嵌套 `<text>` 与连接箭头**，并核验 `required_counts`。显式槽位可通过 `asset_bindings` 指定。

### Path B — 基于锁定配置编排全新可编辑 SVG（`compose_figures`）
若契约要求新增可由给定素材与节点关系表达的新图，填 `compose_figures`（支持 `row`/`column`/`grid`、`count` 与 `edges`）：

```json
{"compose_figures": [{"id": "series_c", "title": "Integrated assay",
  "layout": {"type": "row", "canvas": [1100, 640], "connect_sequence": true, "margin": 80, "gap": 90},
  "objects": [{"id": "sample_tube", "asset": "sample_tube", "label": "Sample Tube"},
              {"id": "incubator", "asset": "incubator", "label": "Incubator"}],
  "output_svg": "figures/series_c.svg", "output_png": "figures/series_c.png"}]}
```

### Path C — 缺失必选图探测与回填（仅当无法用 Path A/B 表达时）
先跑一次 `build` 生成 `/app/work/image_model_requests.json`（含锁定色板 hex、字体与 `--ref` 锚点图），按 `resources.yaml` 调用平台生图模型写入 `/app/work/generated/`，再在 `external_figures` 登记回填（优先 `generated_svg`，位图填 `generated_image`）。

## 第 3 步：构建交付、色卡联检与独立验收（`build` + `verify`）

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/series_style_engine.py" build \
  --spec /app/work/series-spec.json --case /input/case.json \
  --input /input --work /app/work --output /app/output
python3 -B /app/output/verify_series_style.py /app/output
```

打开 `/app/work/series_contact_sheet.png`（顶部色卡条 + 全系列缩略图）目视终检：
- [ ] **契约产物齐全**：系列图（SVG + PNG）、`style_config.json`、`asset_mapping.json`、`series-style-guide.md`、`panel-audit.csv`、`label-changes.csv` 与 `result.json`（`status: "completed"`）严格对齐契约路径。
- [ ] **样式/素材/术语零漂移**：`consistency_audit` 确认 `uniform_font_family == true`、`remaining_style_blocks == []`、`off_palette_colors_by_panel == {}`、`remaining_source_terms == {}` 且 `asset_count_audit.passed == true`。
- [ ] **科学保真无损**：对象数、阶段顺序、箭头方向与数值单位 100% 保留；若发现单图偏差仅定点修正后重跑至 `BUILD PASS`，简明汇总改动与交付路径。
