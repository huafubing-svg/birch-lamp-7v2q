# G01 系列图素材复用与风格统一 — 领域规则、三路径参考与生图锚定模板（v6.1）

## 1. CSS `<style>` 剥离内联、精确透明度乘法与视觉锁
1. **完整 CSS 解析与剥离**：`harmonize()` 解析全部 `<style>` 块（含 `:root` 自定义属性、`var(--x, fallback)`、元素/类/ID/属性选择器以及后代 `A B` 与直接子代 `A > B` 作用域），按 CSS 优先级内联后移除旧 `<style>` 节点，杜绝 off-palette 颜色泄漏。
2. **148 色表、精确 `alpha×opacity` 乘法与 `<marker>` 对齐**：支持全部 148 个标准 CSS 命名色及 `#rgb`/`#rgba`/`#rrggbbaa`/`rgb()`/`rgba()`/`hsl()`/`hsla()`；当色值带半透明通道且元素已有 `fill-opacity`/`stroke-opacity`/`stop-opacity` 时，按精确乘法合并有效透明度并剥离内嵌 alpha；`<defs><marker>` 内的箭头填充与描边自动对齐 `connector_color`。
3. **跨面板字号、线宽与圆角锁**：按元素的 `class`/`id`/`data-role` 锁定 `title`/`subtitle`/`axis`/`tick`/`legend`/`caption`/`label` 字号（同步更新内联 `style` 中的 `font-size`），统一 `stroke_width` 与 `connector_width`，并仅对已圆角节点统一 `rx`/`ry`（不改全画布背景矩形与 `<ellipse>`）。

## 2. 同目录区分、原地 z-order 替换与 `terms.csv`/`terms.json` 统一
1. **同目录智能区分**：即使 `sample_tube.svg` 等素材与 `series_a.svg` 同处一目录，`init` 依据 `assets_map.json` 引用、目录关键词及 `series_*`/`output_contract` 精准区分系列图与素材文件。
2. **原地 z-order 与子元素保护**：`bind()` 与 `auto_bind_assets()` 在原 `<g>` 内**按首个被替换图形的索引位原地插入 `<use>`**，完整保留宿主 `transform`/`clip-path`/`opacity`/`mask`、直接或嵌套 `<g>` 包裹的 `<text>` 标签及组内连接箭头（计算图标包围盒时自动排除连接箭头），并改写带引号/无引号 `url(#...)` 防止 ID 碰撞。
3. **跨图术语统一与审计**：`init` 与 `build` 自动发现并合并 `terms.csv` 与 `terms.json`（兼容常见表头与 `;`/`|` 分隔多别名）；多字符短语自动兼容多余空格与大小写变体（幂等不改已是规范词的文本），同时保持短科学单位/缩写（`mW`/`MW`/`mg`/`Mg`）大小写严格区分，并在 `consistency_audit.terms_audit` 汇总审计结果。

## 3. 科学符号不变量与优雅降级
1. **逐标签不变量**：`panel_check()` 核查每个 `<text>` 的数值、科学计数法、比较符（`<=`/`>=`/`≤`/`≥`/`±`）、反应箭头（`→`/`⇌`）、上下标、单位大小写（`mW`≠`MW`、`mg`≠`Mg`）及 `protected_by_file` 整词片段。
2. **非阻断预览与联图**：含 `<marker>`/`<pattern>`/`<mask>` 时优先 `rsvg-convert` → `cairosvg` → `pymupdf`；缺可选光栅化库或联图异常时记软告警而不降级有效 SVG 交付的 `status: "completed"`。

## 4. 生图模型风格锁定提示词模板（Path C）
仅在存在输入缺失且无法用 `compose_figures` 表达的必选新图时，查看 `/app/work/image_model_requests.json`，附带 `--ref` 锚点图与素材图调用平台生图模型：

```text
Generate/update Figure <figure_id> in a unified scientific figure series matching the attached Style Reference
and reusing the exact supplied icon assets (<asset_list>).
Locked Series Style: vector diagram, stroke=<stroke_width>, palette=<role=hex>, bg=<background>, font=<font_family>.
Preserve exact node counts, stage order, arrow directions, numbers, and units verbatim.
```
