# G04 科研图文字修正与中英双语排版 — 领域规则、提示词模板与字段字典（v7.0）

## 1. 场景分流决策表
| 场景 | 典型案例 | 推荐主路径 | 关键防失分护栏 |
|---|---|---|---|
| **A. 局部定点修改（1–6 处）** | 错字修正（`MAPs→MMPs`）、三处文字/公式修正、长标题重排、删除冗余阈值 | **生图模型 + `composite --feather 3 --tone-match`**（零漂移回贴）或 **`typeset.py`**（纯色/浅色框外科精排） | 严禁整图覆盖破坏邻近曲线/引导线；将引导线与箭头加入 `protected_boxes`；纯色框设 `background: "auto"`、`color: "auto"`、`preserve_borders: true` |
| **B. 整图流程图转译（多框词表）** | 算法流程图按 `terms.json` 全量转中文/中英双语 | **Pass 1 生图直译 → `inspect`（OCR 残留回读 + 3× 放大）→ 仅对缺陷框做孤立补修** | 绝不重跑整图覆盖已译对的节点；按 `inspect-report.json` 逐一排查 `suspected_untranslated_terms` |

## 2. 平台生图/编辑模型精确提示词模板
调用 `environment/resources.yaml` 声明的平台生图/编辑模型时，**务必直接输入干净的 `/input/original.png`（严禁输入带网格线的 `grid_overlay.png`）**：

```text
Edit ONLY the specified text labels in this scientific figure. Keep ALL non-target graphics,
curves, data points, icons, arrows, leader lines, borders, layout, aspect ratio, colors, and
unlisted text 100% identical to the original image.

Target language mode: <zh | en | bilingual>
Typography constraints: <font_family / crisp anti-aliased rendering / balanced size / high contrast / no overlap or clipping>

Exact label mapping table (follow spelling, case, units, subscripts/superscripts, Greek symbols verbatim):
1. [Region / Position]: "<original_text>" -> "<exact target text or 2-line bilingual text>"
2. [Region / Position]: "<original_text>" -> REMOVE completely and restore clean local background without touching leader lines

Hard rules:
- Do NOT abbreviate, paraphrase, or drop qualifiers/units (preserve mW vs MW, mg vs Mg, minus sign, Greek letters, p < 0.001, 95% CI).
- For full-flowchart translation or long titles, wrap neatly so every character stays inside its box with zero clipping or overlap.
- Do NOT translate terms not listed above or alter arrows/legends/axis ticks.
- Output at crisp high resolution matching the original aspect ratio.
```

## 3. 核验、排版与像素/OCR 护栏规则
1. **词表方向与覆盖**：
   - `terms.json` / `terms.csv` 含显式 `source/target`（或 `original/replacement`、`before/after`）时严格按给定方向；
   - 仅含 `en/zh` 双列时，目标语言为 `en` 按 `zh → en` 核验，为 `zh` 按 `en → zh` 核验；
   - 原图中确实不存在的参考词条列入 `not_in_figure_terms`，切勿静默伪造。
2. **双语与删除特例**：
   - `requested_language_mode == "bilingual"` 时，普通译文设两行 `display_text`（如 `"特征提取\nFeature Extraction"`），可选 `secondary_scale: 0.88` 拉开主次层级；
   - 双语同时纠错时保持 `original_text`，设 `approved_secondary` 与两行 `display_text`；
   - 中英共用科学符号/缩写（如 `MMPs`、`pH`、`DNA`）填写 `shared_label_reason` 即可单行保留；
   - 删除标签或冗余阈值设 `action: "delete"`、`expected_text: ""`、`display_text: ""`。
3. **`typeset.py` v7.0 零崩溃精排特性**：
   - **逐字混合字库回退**：自动组合容器 CJK 字体与 Latin/DejaVu 数学字体，混排 `基质金属蛋白酶 CO₂ ≥ 1.2×10⁻³ mol L⁻¹` 零缺字崩溃；
   - **字体族跨系统等价**：`Arial`/`Helvetica`↔`Liberation Sans`/`DejaVu Sans`、`SimHei`/`Microsoft YaHei`↔`Noto Sans CJK SC`/`WenQuanYi Zen Hei` 记为 `alias_equivalent` 不误报；
   - **自适应高对比度（`"color": "auto"`）**：自动测算框内背景亮度，浅底配 `#111827`、深底配 `#FFFFFF`；
   - **边框/引导线保护（`"preserve_borders": true`）**：填充底色向内缩进 `border_inset`（默认 `2px`），完整保留框边与邻近引导线。
4. **`inspect` 与硬/软分级交付**：
   - `inspect` 输出 `/app/work/inspect-report.json` 与 3× 放大 `/app/work/audit_sheet.png`，并在容器含 Tesseract 时自动检测 `suspected_untranslated_terms`；
   - `build` 仅对真正阻断缺陷（缺图、空白/未改、非法语言模式、未目视核验 `verified_in_figure != true`、契约缺件）标 `partial`，软告警记入 `warnings[]`（严格门禁加 `--strict`）。

## 4. `labels-spec.json` 核心字段速查
| 字段 | 适用模式 | 说明 |
|---|---|---|
| `edit_mode` | 通用 | `model_composite`（局部零漂移回贴）/ `model_full_canvas`（整图模型转译）/ `typeset`（外科精排）/ `external` |
| `requested_language_mode` | 通用 | `zh` / `en` / `bilingual` |
| `protected_boxes` | 推荐 | 邻近引导线、箭头、曲线像素框 `[[x1,y1,x2,y2], ...]` |
| `labels[].color` / `align` / `secondary_scale` | `typeset` | `"auto"` 自适应对比度；`left`/`center`/`right`；双语次行缩放（如 `0.88`） |
| `labels[].preserve_borders` / `border_inset` | `typeset` | `true` 时底色填充向内缩进 1–4px，保护细边框与引导线 |
| `labels[].verified_in_figure` | 通用 | 必须在实际目视查看终图并核对逐字无误后设为 `true` |
| `contract_fields` | 通用 | 案例 `output_contract` 要求的附加顶层字段 |
