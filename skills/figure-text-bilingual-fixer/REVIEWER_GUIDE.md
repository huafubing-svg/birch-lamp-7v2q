# Reviewer Guide — 5 分钟离线复核手册（`figure-text-bilingual-fixer` v7.0.0）

本手册用于评审在无外网、无在线生图模型的干净环境中，快速验证本 Skill 的核心能力、反作弊门禁与零假 `partial` 交付质量。

## 1. 一键运行全量单测与对抗消融（~3 秒）
```bash
python3 -B -m unittest discover -s tests -v
python3 -B benchmarks/run_ablation.py
```
预期结果：单元测试全部 `OK`（`skipped=0`），零 `__pycache__` 写入；消融基准全部探针 `[PASS]`。

## 2. 重点核查的 4 项工程增益
1. **原生生图全画布零假 `partial`（`tests/test_v61_upgrades.py`）**：模拟整图算法流程图 `terms.json` 转中文与长标题+阈值删除场景，验证 `init` 自动推断 `requested_language_mode` 与 `model_full_canvas`，`build` 在存在软告警（如尺寸微变、词表补充项或保护区 MAE 提示）时仍如实输出 `status: "completed"` 并保留全部审计告警，同时自动清理 `/app/output/` 临时草稿图。
2. **可选局部零漂移回贴（`test_composite_eliminates_drift_and_resizes`）**：对分辨率偏移且携带全画布扩散噪声的模型编辑图，`composite --tone-match` 利用 2px 中位环校准与向内羽化实现 `after_outside_changed_pixels == 0`、`after_protected_mae == 0.0`。
3. **原子科学排版与双语保真（`test_regression.py` + `test_integrity.py` + `test_v61_upgrades.py`）**：保护科学计数法/复合单位/`p < 0.001`/`95% CI` 不断行，支持 `"background": "auto"` 中位底色采样与 `contrast_p10 >= 3.0`。
4. **严格门禁与交付防篡改（`--strict` + `verify_labels_fix.py`）**：`--strict` 模式对全部硬错误与软告警返回非零退出码；独立验真脚本核对成品图 SHA-256 与标签核验状态。
