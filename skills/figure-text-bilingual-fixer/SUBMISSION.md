# 科研绘图文字修正与中英双语排版（`figure-text-bilingual-fixer` v5.0.0）

## 好任务

面向已渲染科研位图（曲线图、流程图、示意图等）中的文字错拼、科学符号遗漏、单位写法不规范及中文/英文/双语标签替换需求，在严格锁定目标语言版本且保证非目标曲线、箭头、坐标轴与配色 100% 零漂移的前提下，输出准确可读的修订图稿、标签核对清单与合规 `result.json`。不自行臆译未给定的专业术语，不擅自删减科学限定语。

## 好作品

采用极简 3 步双轨架构（入口 [SKILL.md](SKILL.md)，脚本 `scripts/label_fix_guard.py` + `scripts/typeset.py` + `scripts/core_guardrails.py`）：

1. **只读盘点与像素网格定位（`init`）**：汇总 `/input/case.json`、`task.md`、`environment/resources.yaml`、`font_rules.json`、`terms.json` 与本机可用中英字体，自动生成坐标网格参考图 `/app/work/grid_overlay.png` 与 `labels-spec.starter.json`。
2. **双轨改图与零漂移保护（`composite` / `typeset.py`）**：
   - **轨道 A（生图/编辑模型 + 零漂移羽化回贴）**：将编辑模型成稿经自动尺寸对齐与羽化遮罩精准回贴至授权文字框内，数学保证 `outside_changed_pixels == 0`，同步产出 `composite_report.json`（含 `per_box_metrics`、`mae`、`ssim`、`protected_drift`）与 3× 放大前后对比图 `audit_sheet.png`。
   - **轨道 B（单字体确定性精排）**：纯色底自动中位采样、纹理底配合去字层，支持原子不可拆分科学记号折行（`10 mA cm⁻²`、`5.0 × 10⁻³ mol L⁻¹`、`p < 0.001`、`95% CI`）、`rotate_degrees`、单字体 cmap 校验的 `−`/`µ`/`μ` 安全回退（零豆腐块且不跨字体混排）与每行 `contrast_p10 >= 3.0`。
3. **语言锁洁净交付与独立终验（`build` + `verify`）**：自动对齐 `output_contract` 文件名与顶层字段，清理 `/app/output/` 中未请求的语言版本与草稿文件，产出 `labels_check.json`、`label_verification.json/.md`、`validation.json` 与 `verify_labels_fix.py`。

## 好效果

- **离线单元测试**：`python3 -B -m unittest discover -s tests -v`（32 项，覆盖双轨端到端流程、原子科学单位折行、单字体 U+2212/微符号 cmap 安全回退、零漂移羽化回贴、保护区漂移监测与语言锁洁净清理）全部通过。
- **对抗消融验证**：`python3 -B benchmarks/run_ablation.py` 10/10 护栏探针全部命中。
- **边界限制**：轨道 A 依赖宿主环境可用的图像编辑模型；未安装 `fontTools`/`tesseract` 时自动使用 Pillow 字体度量与人工网格框平滑降级。

详见 [SKILL.md](SKILL.md)、[README.md](README.md) 与 [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md)。
