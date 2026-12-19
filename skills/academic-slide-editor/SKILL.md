---
name: academic-slide-editor
description: Targeted in-place academic PPTX editor with body_idx-free title/bullet targeting, combined bullets+patches support, rich-text run & dynamic-field preservation, paragraph condensation, native table-cell & embedded chart-workbook sync (plus signed-bar autoZero), aspect-fit image replacement, untouched-slide SHA-256 guard, backup preservation, before/after visual diff & PyMuPDF PDF geometry audit, plus from_template creation.
license: MIT
metadata:
  version: "6.1.0"
  compatibility: "Python 3.9+ with python-pptx, Pillow (optional PyMuPDF / LibreOffice)"
---

# 学术演示稿精准修订引擎（Academic Slide Editor v6.1.0）

> 预算护栏：**64 请求 / 900 秒 / 16,384 tokens**。三步闭环：**原稿盘点 (`init`) → 编写局部修订规格 (`deck-spec.json`) → 原位构建、回读验真与几何验收 (`build`)**；字段字典与进阶规则见 [references/domain-rules.md](./references/domain-rules.md)。

## 核心原则
1. **原位精准修订 + 未改页零漂移**：优先定点更新原对象（保留字体、粗体、上下标、超链接、动态页码域与手动换行）；未列入 `slides[]` 的页面保持 XML/图片/图表 SHA-256 与讲稿 100% 不变，并自动备份 `starting_deck_backup.pptx`。
2. **非阻断落盘 + 软告警自纠**：忠实执行全部合法结构化修订，弱锚点/密度/渲染提示仅记入 `warnings[]` 与 `claim-source-map.json["anchor_status"] = "unverified_warning"`，绝不将有效成稿降级为 `partial`。
3. **二次回读与顺序一致性验真**：重开成稿校验未改页 XML 哈希、同一对象多步顺序补丁与终态一致（`reopened_match`），以及原生图表 `<c:numCache>` 与内嵌 `.xlsx` 双向一致（`workbook_verified`）。
4. **双模式与同页混编**：支持修订/追加已有稿（`mode: "edit_existing"` + `action: "append"`）及套模板新建（`mode: "from_template"`）；同一页可同时组合 `bullets[]`（免 `body_idx` 自动定位主正文框）与 `patches[]`（表格/图表/图片/文字定点补丁）。

## 第 1 步：盘点原稿与对象编号（`init`）

```bash
S=/skills/weekly-skill/scripts/ppt_engine.py
python3 -B "$S" init --case /input/case.json --input /input --work /app/work --output /app/output
cp /app/work/deck-spec.starter.json /app/work/deck-spec.json
```

阅读 `/app/work/corpus-digest.md`（置顶 `case.json`/`task.md` 与工单）及 `/app/work/pptx-inventory.json`，核对整数 `shape_id`、表格 0 起算 `cells` 与图表 `labels`/`series`，交叉排查同一更新数值是否在标题、正文、表格、图表或讲稿中联动同步。

## 第 2 步：编写 `deck-spec.json`

### 模式 A：精准修改已有原稿（`mode: "edit_existing"`，完整样例见 [assets/deck-spec-template.json](./assets/deck-spec-template.json)）

```json
{
  "case_id": "EDIT_01", "mode": "edit_existing",
  "starting_deck_rel": "starting.pptx", "output_pptx_name": "revised_deck.pptx", "slide_count_target": 3,
  "slides": [
    {
      "slide_number": 1, "edit_reason": "同步复核回收率并替换高清原图",
      "bullets": ["Baseline recovery verified at 93.6% (n=6).", "Protocol unchanged across sites."],
      "patches": [{"shape_id": 5, "operation": "replace_image", "image_rel": "revision.png"}],
      "source_anchors": [{"source_rel": "source.md", "locator": "Update", "quote": "Recovery 93.6% at baseline."}]
    },
    {
      "slide_number": 2, "edit_reason": "同步更新第 2 页文字、表格单元格与图表数据点",
      "patches": [
        {"shape_id": 3, "operation": "replace_text", "old": "83%", "new": "85%"},
        {"shape_id": 4, "operation": "replace_cell", "cell": [2, 1], "old": "83%", "new": "85%"},
        {"shape_id": 6, "operation": "update_chart_point", "series": "Rate", "category": "B", "old": 83, "new": 85}
      ]
    }
  ],
  "contract_fields": {}
}
```

| 修订场景 | 字段写法与核心语义 |
|---|---|
| **精准改字 (`replace_text`)** | `{"shape_id": 3, "old": "唯一完整短语", "new": "新值"}`（默认操作）；跨 run 保粗体/颜色/超链接与动态域。 |
| **多段精简 (`replace_paragraphs`)** | `{"shape_id": 3, "operation": "replace_paragraphs", "old": "该框原文", "new": "段1\n段2"}`；按原层级原地缩减。 |
| **免 `body_idx` 改要点 (`bullets[]`)** | 页级 `bullets[]` 自动定位主正文框（也可显式 `body_idx`/`body_shape_id`），支持等长/增删条数并与 `patches[]` 同页联用。 |
| **表格与换图 (`replace_cell`/`replace_image`)** | 表格用 `cell: [r, c]`（0 起算，合并格取左上角）；换图在原框内等比居中（裁切图加 `"reset_crop": true`）。 |
| **图表单点/整表同步** | 单点用 `patches[]` 的 `update_chart_point`（`series`, `category`, `old`, `new`），整表重刷用页级 `chart` + `source_rel`；均双同步 `<c:numCache>` 与 `.xlsx` 且写 `invertIfNegative=0`/`autoZero`。 |
| **讲稿 / 补页 / 模板新建** | 省 `speaker_notes` 默认保留原讲稿；末尾补页加 `"action": "append"`；无原稿新建设 `mode: "from_template"` + `template_rel`。 |

## 第 3 步：构建、视觉对照与几何验收（`build`）

```bash
S=/skills/weekly-skill/scripts/ppt_engine.py
python3 -B "$S" build --spec /app/work/deck-spec.json --index /app/work/material-index.json \
  --case /input/case.json --input /input --work /app/work --output /app/output
python3 -B /app/output/verify_pptx_deck.py /app/output /input
```

1. 核对 `slide-diff-report.md`、`slide-diff-ledger.json`（确认全部 `reopened_match: true`、`workbook_verified: true`）与 `starting_deck_backup.pptx`。
2. 具备 LibreOffice 与 PyMuPDF 时检查 `/app/work/before_after_diff.png`、`/app/output/deck_contact_sheet.png` 与 `page-audit.json["pdf_geometry_summary"]`（软提示不阻断交付）。
3. **契约核对**：确认输出 `.pptx`/`.pdf` 命名与 `output_contract` / `task.md` 一致、`result.json["status"] == "completed"`、`validation.json` 齐全，且 `verify_pptx_deck.py` 返回 `VERIFY PASS`。
