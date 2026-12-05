# 06_Logo矢量化动效（pixel2motion v2）

- **来源**：`vibe-motion/skills/pixel2motion`
- **适用场景**：把任意 PNG/JPG/WebP 或截图里的普通位图 Logo，先精准重绘成**平滑、极简、可分层动画化的矢量 SVG**，再按迪士尼动画 12 原则编排品牌入场动效、原子微动效（悬停/呼吸/描边/弹跳）与带倍速/重播控件的离线交互展示 HTML（还可录制导出 GIF/MP4）。
- **配套脚本与规范**：`$VISUAL_STUDIO_ROOT/upstream/pixel2motion/`
  - 规范文档：`references/motion-personality.md`、`references/reveal-patterns.md`、`references/twelve-principles-for-logos.md`、`references/html-delivery-template.md`、`references/ribbon-fitting.md`
  - 核心脚本：`scripts/raster_logo_trace.py`、`scripts/render_overlay.py`、`scripts/fit_ribbon_centerline.py`、`scripts/svg_path_audit.py`、`scripts/overlay_progress_strip.py`、`scripts/animate_svg_showcase.py`、`scripts/capture_motion_frames.py`、`scripts/probe_motion_continuity.py`

## 三阶段执行流程（全过程落盘至 `$VISUAL_STUDIO_ROOT/projects/YYYYMMDD_项目名/`）

### 阶段 1：像素分析与动效简报
1. 读取 `素材/` 中的源 Logo，记录尺寸、透明通道、配色，拆出语义部件（图形标志、文字标、单个字母、点、飘带、负空间）。
2. 结合 `references/motion-personality.md` 定出 3 个品牌性格词、时长档位（开屏 1200–2000ms / 顶栏 300–800ms / 加载循环 / 悬停 150–300ms）与编排草图，写入 `源码/motion_spec.md`。

### 阶段 2：极简平滑矢量化（平滑度一票否决）
1. 遵循复杂度阶梯：**基础几何体 → 组合布尔 → 少量三次贝塞尔曲线 → 封闭变宽丝带中心线拟合（`fit_ribbon_centerline.py`）→ 轮廓追踪辅助**。严禁交付 400 个锯齿像素点的粗暴描图。
2. **面向动画拆结构**：每个要独立动的部件给稳定 `id`（`#mark`、`#swoosh`、`#dot` 等）；描边动画路径必须加 `pathLength="1"` 且校对起笔方向。
3. **几何叠加质检（最多 10 轮）**：用 `render_overlay.py` 生成青色叠加图到 `预览/fit_iterations/`，结合 `svg_path_audit.py` 与 `overlay_progress_strip.py` 复核边缘平滑度与结构对齐，不盲目追 IoU 数值而牺牲曲线平滑。

### 阶段 3：动效编排、交付与定量验收
1. 时间轴参考黄金比例：**预备蓄力 20% : 主动作 50% : 缓冲落位 30%**；部件错峰 10%–20%，严禁齐步起停。
2. **Chromium 铁律**：`@keyframes` 内部的 `animation-timing-function` 必须写字面量 `cubic-bezier(...)`，禁用 `var(--token)`（否则静默退化成线性匀速产生顿挫）。
3. 自交叉描边（如 `∞` 或手写体）必须采用 `references/reveal-patterns.md` §1b 的分段遮罩 + 平头端点（butt cap）+ 笔尖微光方案防交叉口提前露馅。
4. 用 `animate_svg_showcase.py` 生成最终展示页至 `成片/logo_motion.html`（含 0.7x 呼吸舞台、≥3 个原子动效、重播/慢放/倍速实时滑块、支持 `prefers-reduced-motion` 及 `?t=<ms>` / `?static=1` 质检钩子）。
5. 运行定量动效验收：`capture_motion_frames.py` 抽关键帧拼图到 `预览/motion_strip.png`，`probe_motion_continuity.py --probe` 验证真实缓动生效、`--ink-sweep` 检查衔接无卡顿，并确认最终帧与静态 `logo.svg` 完全像素一致。
