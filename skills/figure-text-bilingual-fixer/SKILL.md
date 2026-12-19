---
name: figure-text-bilingual-fixer
description: Correct scientific labels, numbers, symbols, formulas, and Chinese/English/bilingual text on raster figures (G04). Routes localized edits through zero-drift isolated repair (feather composite or mixed-font adaptive-contrast typesetting) and full-flowchart translations through model pass + pixel/OCR readback inspection + targeted defect patching, with contract-safe delivery.
license: MIT
metadata:
  version: "7.0.0"
  compatibility: "Python 3.9+ with Pillow (optional fontTools / tesseract)"
---

# 科研绘图｜G04 文字修正与中英双语排版（v7.0）

> 预算：**64 请求 / 900 秒 / 16,384 tokens**。按 **盘点 (`init`) → 分流改图（局部零漂移隔离修复 vs 整图翻译+像素/OCR 回读补修）→ 核验交付 (`build` + `verify`)** 闭环执行；提示词与字段字典见 [references/domain-rules.md](references/domain-rules.md)。

## 4 条红线
1. **逐字逐符号零差错**：严格按 `/input/task.md`、`capability_scope.json`、`terms.json`/`terms.csv` 与 `font_rules.json` 执行；保留大小写（`mW`≠`MW`、`mg`≠`Mg`）、正负号、上下标（`CO₂`、`10⁻³`、`L⁻¹`）、希腊字母、单位与科学限定语，绝不缩略、删词或自译未授权术语。
2. **语言版本硬锁定**：`requested_language_mode` 仅取 `zh` / `en` / `bilingual`；绝不因中文提问擅改要求保持英文的图稿，勿在 `/app/output/` 遗留草稿图或多余语言副本。
3. **非目标图形与引导线 100% 保留**：原有曲线、数据点、图标、箭头、引导线、边框、配色与未列出文字必须原样保留。
4. **契约对齐与如实交付**：产物路径与字段对齐 `output_contract`；绝不虚报未执行的模型调用或目视核验。

## 第 1 步：盘点输入与生成规格骨架（`init`）

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
cp /app/work/labels-spec.starter.json /app/work/labels-spec.json
```

阅读 `/app/work/corpus-digest.md`（汇集 `resources.yaml`、契约目标名、`capability_scope.json`、`font_rules.json`、完整 `terms.json`/`terms.csv` 与容器字体）。`/app/work/grid_overlay.png` 仅用于读取像素框坐标——**严禁将 `grid_overlay.png` 传给生图模型！生图模型必须直接输入干净原图 `/input/original.png`**。

## 第 2 步：按任务形态精准分流（核心破局）

### 场景 A — 局部定点修正（1–6 处错字/公式/长标题/阈值删除，如 `MAPs→MMPs`、三处公式、删除阈值）
**目标：非目标区域零像素漂移（`outside_changed_pixels == 0`），绝不损坏邻近引导线、箭头与曲线！**
- **A1 · 生图模型 + 零漂移羽化回贴（首选复杂底图/公式/斜体）**：将干净的 `/input/original.png` 与精确替换表交平台生图模型保存至 `/app/work/model_edited.png`，再用 `composite` 仅回贴目标框（数学保证框外零漂移且自动对齐分辨率与边框色温）：
```bash
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" composite \
  --source /input/original.png --edited /app/work/model_edited.png \
  --spec /app/work/labels-spec.json --output /app/output/figure.png \
  --work /app/work --feather 3 --tone-match
```
  （`labels-spec.json` 设 `"edit_mode": "model_composite"`、`composite_report: "composite-report.json"`，并将邻近箭头/引导线记入 `protected_boxes`；未手填 `box` 可加 `--auto-boxes`。）
- **A2 · 确定性外科精排（纯色/浅色框、精确公式符号、双语两行、阈值删除或无生图模型）**：
```bash
python3 -B "$SKILL_DIR/scripts/typeset.py" \
  /input/original.png /app/work/labels-spec.json /app/output/figure.png /app/work/layout.json \
  --rules /input/font_rules.json
```
  支持 `"background": "auto"`、`"color": "auto"`（深/浅色框自适应高对比度）、`"preserve_borders": true`（保护边框/引导线）、`"align": "left|center|right"`、`"secondary_scale": 0.88`（双语次行层级）及**中英+上下标/希腊符逐字混合字库回退**（设 `"edit_mode": "typeset"`、`"typeset_report": "layout.json"`）。

### 场景 B — 整图流程图按词表全量转译（大量节点框，如完整 `terms.json` 转中文/双语）
1. **第 1 遍全画布模型转译**：将干净的 `/input/original.png` 与**全部 `terms.json` 映射表**传入平台生图模型，保存至 `/app/work/pass1.png`（长标签自动折行避免截断拥挤）。
2. **像素/OCR 回读 + 3× 放大核验（`inspect`）**：
```bash
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" inspect \
  --source /input/original.png --candidate /app/work/pass1.png \
  --spec /app/work/labels-spec.json --input /input --work /app/work
```
   阅读 `/app/work/inspect-report.json` 中的 `suspected_untranslated_terms` 并打开 `/app/work/audit_sheet.png` 与 `/app/work/pass1.png` 逐框核对。
3. **只修错框、不重掷好框**：若仅有 1–3 个节点漏译/错字/截断，**直接在 `/app/work/pass1.png` 上用 `composite` 或 `typeset.py` 孤立修补缺陷框**输出至 `/app/output/figure.png`（无缺陷则直接复制 `pass1.png`），设 `"edit_mode": "model_full_canvas"`。

## 第 3 步：目视确认与洁净交付（`build` + `verify`）

逐项原尺寸核对终图无错字、无漏符号、无重叠裁切、非目标零漂移后，将 `labels-spec.json` 每项 `verified_in_figure`、`font_rules_followed`、`non_target_graphics_preserved` 置为 `true`（删除项 `action: "delete"`, `expected_text: ""`；原图未出现词条列入 `not_in_figure_terms`）：

```bash
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" build \
  --spec /app/work/labels-spec.json --case /input/case.json \
  --input /input --work /app/work --output /app/output
python3 -B /app/output/verify_labels_fix.py /app/output
```

确认 `/app/output/result.json` 为 `"status": "completed"`、`labels_check.json` 与契约产物齐全，简明汇总修改清单、语言版本与像素/目视核验结果。
