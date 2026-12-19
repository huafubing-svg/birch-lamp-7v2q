# 科研绘图·系列图的素材与风格统一（v7.0）

## 好任务

论文与汇报中的系列插图（如多张同系列实验流程图、机理图）常出现同类对象画法不一致、旧 CSS `<style>` 泄漏杂色、箭头与 `<defs><marker>` 配色脱节、跨面板字号/线宽不统一、术语变体散乱，以及新增/替换单图时难以沿用既有风格与素材的问题。本 Skill 面向纯 SVG 系列为主、兼顾增量复用与缺失图增补的科研绘图统一场景，完整保留科学内容、对象数量、阶段顺序、箭头方向与数值单位，交付统一图稿与可继续复用的样式/素材配置。

## 好作品

以精炼的 [SKILL.md](SKILL.md) 为入口、轻量双脚本引擎 `scripts/series_style_engine.py` + `scripts/core_guardrails.py` 驱动：
1. **零杂色泄漏的 CSS 剥离内联、精确透明度乘法与 `<marker>` 对齐**：解析并内联全部 `<style>`（支持作用域选择器、`:root`/`var()`、148 个标准 CSS 命名色与精确 `alpha×opacity` 乘法）后剥离旧 `<style>` 块；自动对齐 `<defs><marker>` 箭头色至 `connector_color`，统一跨面板角色字号（`title`/`subtitle`/`axis`/`tick`/`legend`/`caption`/`label`）、线宽与圆角。
2. **同目录区分与原地 z-order 素材复用**：自动区分同目录 `series_*.svg` 与独立素材 `.svg`，通过 `<defs><symbol>` + `<use>` 原地替换占位图形，**严格保持原始子元素层序、宿主 `transform`/`clip-path`/`opacity`/`mask`、直接或嵌套 `<g>` 包裹的 `<text>` 标签及组内连接箭头**，并核验 `required_counts`。
3. **跨图 `terms.csv`/`terms.json` 术语统一与契约交付**：自动读取并合并 `terms.csv`/`terms.json`，在保护科学单位大小写（`mW`≠`MW`）的前提下规范化多词短语空格与大小写变体并完成跨面板审计；同时支持 Path B `compose_figures`、Path C 缺失图回填、`inherit-config` 不可变继承、非阻断色卡联审图与 `style_config.json`/`asset_mapping.json`/`result.json` 完整交付。

## 好效果

全部验证基于本地合成 SVG 与合成位图离线完成（0 失败、0 跳过）：
- 覆盖 CSS `<style>` 剥离与 148 命名色/精确 `alpha×opacity` 乘法/`<marker>` 箭头对齐、同目录素材与系列区分、原地 z-order + 嵌套标签组 + 组内箭头保留、跨图 `terms.csv`/`terms.json` 大小写与空格变体规范化审计、跨面板角色字号与线宽统一、Path B 新图编排、Path C 缺失图回填、`inherit-config` 增量复用及 6 项反作弊消融探针。
- 限制说明：外部生图位图或复杂滤镜仍需结合 `/app/work/series_contact_sheet.png` 做人工目视复核。
