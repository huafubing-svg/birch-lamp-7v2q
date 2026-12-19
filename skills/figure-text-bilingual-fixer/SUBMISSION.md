# 科研绘图·文字修正与中英双语排版（v7.0）

## 好任务

科研插图在投稿与答辩返修中，高频遇到四类需求：① 定点修正拼写错字、科学符号、上下标公式与量纲单位（如 `MAPs → MMPs`、`mW` vs `MW`）；② 依据权威词表（`terms.json`/`terms.csv`）将整张算法流程图或机制图切换为中文、英文或中英双语版本；③ 将短标题扩展为较长标题并合理换行而不截断、不重叠；④ 彻底删除冗余阈值说明并自然还原局部底色。本 Skill 明确面向给定原图、权威词表、字体规则与指定语言版本的文字修正与双语排版任务，不创作未授权科学内容，也不因中文提问擅改要求保持英文的图稿。

## 好作品

本 Skill 采用**平台生图模型直改优先 + 轻量护栏与按需救援**的三步闭环架构（入口 [SKILL.md](SKILL.md)，详尽提示词模板与字段字典见 [references/domain-rules.md](references/domain-rules.md)）：

1. **智能盘点与规格初始化（`scripts/label_fix_guard.py init`）**：一次读取 `case.json`、`task.md`、`capability_scope.json`、`font_rules.json`、`terms.json`/`terms.csv` 与 `environment/resources.yaml`，自动推断明确的 `requested_language_mode` 与默认 `"edit_mode": "model_full_canvas"`，并生成可选坐标参考图 `grid_overlay.png`（明确警示严禁把网格图传入生图模型）。
2. **生图模型直改 + 原尺寸目视自检返修（主路径）**：将干净的 `/input/original.png` 与完整逐字映射表直接交给平台生图/编辑模型输出至 `/app/output/figure.png`，在全画布范围内自然适配长标题换行、整图中文翻译与删除底色还原，再经 1–2 轮原尺寸目视定向返修消除错字、截断与图形畸变。仅在局部单词替换出现明显框外漂移时选用 `composite`（LANCZOS 对齐 + 2px 边缘中位色温校准 + 向内羽化零漂移回贴）；仅在无生图模型或纯色底排字更稳时选用 `scripts/typeset.py`（支持 `"background": "auto"`、科学计数法/复合单位/`p`-value/CI 原子不断行与 `contrast_p10 >= 3.0`）。
3. **硬/软分级审计与洁净交付（`build` + `verify_labels_fix.py`）**：严格区分阻断性硬错误（缺图、空白/未改动、非法语言模式、未目视确认标签、契约缺失）与软告警（词表差异、保护区 MAE、全画布尺寸差、草稿清理），杜绝有效成品图因合成阈值被误降级为 `partial`；自动清理 `/app/output/` 中的临时草稿图并输出精确对齐 `output_contract` 的交付物与独立验真脚本。

## 好效果

全部验证均基于本机合成科研图与模拟对抗夹具离线完成（未接触平台隐藏测试素材，不编造线上分数）：

- **单元测试**：通过 `tests/` 全部回归、完整性、双轨及 `v6.1` 新增测试（覆盖整图流程图 `terms.json` 转中文、`G04-R04` 式长标题+阈值删除无假 `partial`、灵活契约文件名、`terms.csv` 回退、自动清理临时草稿图、科学指数/p-value/CI 原子不断行、中位环 `--tone-match` 与 `"background": "auto"`），0 失败、0 跳过。
- **消融对抗**：运行 `benchmarks/run_ablation.py`，10 项对抗探针全部通过。
- **已知边界与限制**：离线测试采用合成图像模拟平台生图编辑，未在离线环境调用真实在线生图 API；自动像素审计无法替代视觉复核对科学词义、公式排版与局部美感的最终判断；运行需 Python 3.9+ 与 Pillow（可选 FontTools / Tesseract）。
