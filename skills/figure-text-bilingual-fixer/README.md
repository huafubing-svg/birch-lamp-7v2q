# Figure Text & Bilingual Fixer (`figure-text-bilingual-fixer` v7.0.0)

面向 **G04 科研绘图·文字修正与中英双语排版**（`challenge-f2630d48`）的平台生图模型优先工程 Skill：以“干净原图直交平台生图编辑模型 + 原尺寸目视自检返修”为主路径，配以按需可选的局部零漂移羽化回贴与确定性 Pillow 排版救援，以及硬/软分级的契约安全交付。

## 核心能力
- **智能盘点（`init`）**：解析 `case.json`、`font_rules.json`、`terms.json`/`terms.csv`、`capability_scope.json` 与 `environment/resources.yaml`，自动推断明确语言版本并默认 `"edit_mode": "model_full_canvas"`；可选生成坐标网格 `grid_overlay.png` 并强提示严禁将其传给生图模型。
- **主路径 · 平台生图直改 + 目视返修**：直接将 `/input/original.png` 与逐字映射表交由平台生图/编辑模型处理整图流程图转译、长标题重排与阈值删除，规避局部硬裁切，结合 1–2 轮原尺寸目视返修达成高精度排版。
- **可选救援 A · 局部零漂移回贴（`composite`）**：仅当局部单词修改出现可见框外漂移时启用，执行 LANCZOS 尺寸对齐、2px 中位环色温对齐（`--tone-match`）与框内羽化回贴（`outside_changed_pixels == 0`）。
- **可选救援 B · 确定性精排（`typeset.py`）**：支持 `"background": "auto"` 中位底色采样、科学计数法/复合单位/p-value/CI 原子不断行、FontTools cmap 核查与 `contrast_p10 >= 3.0`。
- **硬/软分级交付（`build`）**：真正阻断项才标 `partial`，软告警记入 `warnings[]` 不误伤成品图；自动清理 `/app/output/` 临时草稿图并输出 `labels_check.json`、`result.json`、`validation.json` 与 `verify_labels_fix.py`（支持 `--strict` 严格门禁）。

## 离线复现与测试
```bash
python3 -B -m unittest discover -s tests -v
python3 -B benchmarks/run_ablation.py
```
