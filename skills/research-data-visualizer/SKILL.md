---
name: research-data-visualizer
description: >-
  Publication-grade scientific data visualization engine for CSV/TSV/JSON and
  read-only SQLite inputs. Automates integer group-code detection, SQLite numeric
  group_order matching, exact-N provenance, Okabe-Ito CVD/grayscale encoding,
  zero-baseline bars, explicit error bars (SD/SE/95% CI/IQR) & per-group n captions,
  editable SVG + PDF + 300-DPI PNG export, advisory edge-clip audit, and verification.
license: MIT
metadata:
  version: "6.1.0"
  compatibility: "Python 3.9+ with Matplotlib and Pillow for full rendering; optional SciPy"
---

# 科研数据可视化与出版级图注引擎（v6.1.0）

先明确每幅图要回答的科学问题与读者对比维度，严格区分独立观测、同对象配对重复测量、同日技术重复与已汇总统计量，确保每个视觉元素、误差定义与组内样本量可回溯至 `/input` 源表。

## 一、标准 3 步闭环（`init` → 填写规格 → `build` → `verify`）

保持 `/input` 与程序目录只读，独立设置工作与输出目录（预算 64 req / 900s）：
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
INPUT="${INPUT:-/input}"; CASE="${CASE:-$INPUT/case.json}"
WORK="${WORK:-/app/work}"; OUT="${OUT:-/app/output}"
ENGINE="$SKILL_DIR/scripts/viz_engine.py"; SPEC="$WORK/viz-spec.json"
python3 -B "$ENGINE" init --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT"
cp "$WORK/viz-spec.starter.json" "$SPEC"
```
核对 `$CASE`（`case_id`、`output_contract.required_files`/`required_fields`、`status` 枚举）、`$WORK/data-profile.json` 与 `$WORK/corpus-digest.md`；`init` 自动识别低基数整数分组码（如 `class`/`cultivar`/`arm`/`stage`）用于 `group_col`，避免误入连续轴。

## 二、最小可执行规格（`$SPEC`）

基于 starter 精修（切勿猜字段名）：
```json
{
  "case_id": "<exact case_id from case.json>",
  "status": "answered",
  "executive_summary": "Concise overview of plotted variables, sample sizes, and design choices.",
  "cleaning_rules": [{"rule_id": "V1", "policy": "Retain all source rows; plot complete valid observations per panel."}],
  "charts": [
    {
      "chart_id": "Fig1", "chart_type": "scatter", "source_rel": "data.csv", "reported_n": 24,
      "title": "Response vs. Dose by Group", "x_col": "dose", "y_col": "response", "group_col": "group",
      "group_order": ["Control", "Treated"], "x_label": "Dose (mg/L)", "y_label": "Response (a.u.)",
      "show_trendline": true,
      "figure_caption": "Each marker represents one independent sample (n=24); color and shape encode group.",
      "selection_rationale": "Scatter with OLS trendline exposes dose-response linearity and subgroup spread."
    },
    {
      "chart_id": "Fig2", "chart_type": "bar_with_error", "source_rel": "data.csv", "reported_n": 24,
      "title": "Group Comparison with 95% CI", "x_col": "group", "y_col": "response",
      "x_label": "Group", "y_label": "Response (a.u.)", "error_bar_definition": "ci95",
      "truncated_baseline": false, "show_points": true, "group_inference": true,
      "figure_caption": "Bars show group means from y=0 with 95% CI error bars and overlaid observations."
    }
  ],
  "exceptions": [], "contract_fields": {}, "file_map": {}
}
```

### 核心编码与出版级防错规范
1. **图型与 SQLite 数值分组对齐**：相关用 `scatter`（OLS + 95% CI 带）；分布用 `box`/`violin`/`histogram`（小样本 `show_points: true`）；时间/剂量用 `line`（ISO 日期按真实间隔，`shared_x: true` 在缺测留断点，重复 `x` 填 `replicates: "mean"|"median"`）；同对象前后测用 `paired`（`pair_id` + `group_order`）；相关矩阵用 `heatmap_corr`（2–18 列，产出 `correlation-cells.csv` 与逐格 WCAG 对比度）。SQLite 表补 `table_name`；`group_order` 自动兼容数值字符串等价（如 `"1"` ↔ `"1.0"`）。
2. **诚实基线、显式误差定义与零值保留**：柱状图强制 `y=0` 基线（`truncated_baseline: false`）；`error_bar_definition` 明确选 `ci95`/`sd`/`se`/`iqr`/`none`（`n=1` 不画区间）。`figure-captions.md` 与 `figure-descriptions.md` 自动显式写明误差线口径及每组精确 `n`，严格保留实测零值，并以 `NA` / `detail_kind=empty_cell` 区分未观测（`unobserved`）与无有效值（`no_valid_value`）。
3. **可编辑导出、边缘裁剪自检与无障碍审计**：锁定 `svg.fonttype='none'` 与 `pdf.fonttype=42`，导出 `.svg` + `.pdf` + 300-DPI `.png`、`figure_composite.png`、`accessibility-audit.json` 与 `plot_repro.py`。300-DPI PNG 导出后自动执行外缘 2px 墨迹裁剪自检（若检出裁剪自动加留白重渲，仅将残余提示写入 `validation.json` 的非阻断 `edge_clip_warning`）。详见 [assets/viz-spec-template.json](assets/viz-spec-template.json) 与 [references/domain-rules.md](references/domain-rules.md)。

## 三、渲染出图与独立终验（`build` + `verify`）

```bash
python3 -B "$ENGINE" build --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT" --spec "$SPEC" --index "$WORK/material-index.json"
python3 -B "$OUT/verify_delivery.py" --input-dir "$INPUT" --with-domain --report "$WORK/delivery-review.json"
```

## 四、`output_contract` 合规与交付清点

- **契约精准对齐**：`result.json` 自动锁定 `$CASE` 的 `case_id` 与 `status` 枚举；`figures/` 前缀、预览页与 `accessibility_audit.json` 自动镜像；其余自定义文件经 `file_map` 映射，自定义字段写 `contract_fields`/`result_extra`。
- **软提示与硬故障分离**：叙述性提醒与 `edge_clip_warning` 不降级有效交付的 `status`；仅零成图、缺必交件或契约校验失败时标 `partial`。核对 `figure_composite.png`、`figure_data_summary.csv`、`figure-captions.md`、`figure-descriptions.md` 与 `validation.json`（`passed=true`）。
