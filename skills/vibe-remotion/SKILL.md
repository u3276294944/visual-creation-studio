---
name: vibe-remotion
description: 在使用 Remotion 4.x、Three.js、Canvas 或本地汉化动效配方库制作代码动效与程序化视频时使用。确保逐帧确定性渲染、浏览器字体与音频同步、H.264/透明 ProRes 导出规范，以及按需读取本地单文件 MD 配方库与按项目归档落盘。
---

# Vibe 动效与 Remotion 基础开发规范

## 1. 按需读取本地动效配方库（不预挂载）

- 本地汉化单文件动效配方库位于 `$VISUAL_STUDIO_ROOT/recipes/`，总目录见 `00_动效配方总目录.md`。
- 当用户点名某一动效或题材匹配目录中的配方时，**只读取该单份 `.md` 文件**；需要原装脚本、模板或参考文档时，按该 `.md` 中标明的 `_配套源码与脚本/<原技能名>/` 绝对路径调用。
- 复用本地运行时底座 `$VISUAL_STUDIO_ROOT/workbenches/code-video-workbench/`（含 `Remotion 4.0.547`、`Manim`、`Motion Canvas`、`Three.js`、`Blender`），但所有用户作品必须按项目独立落盘，不污染引擎底座目录。

## 2. 按项目隔离落盘铁律

- 每次制作新作品，必须在 `$VISUAL_STUDIO_ROOT/projects/YYYYMMDD_项目名/` 下建立独立目录，内部固定分为：
  - `素材/`：本项目图片、Logo、字体、SRT 字幕、音轨、参考片；
  - `源码/`：本项目代码工程、配置文件、时间轴数据；
  - `预览/`：静态定妆帧、关键帧拼接图、低清彩排视频；
  - `成片/`：最终交付的 MP4 / 透明 MOV / GIF / 离线 HTML。
- 严禁把临时脚本、单帧截图或零散成片直接堆在 `$VISUAL_STUDIO_ROOT/` 或 `03_项目/` 根目录。

## 3. Remotion 4.x 与代码动效核心铁律

1. **严格逐帧确定性**：所有画面状态必须写成 `frame` 与 `fps` 的纯函数（`useCurrentFrame()`、`interpolate()`、`spring()`），严禁使用 CSS `transition`、`setTimeout`/`requestAnimationFrame`、`Date.now()` 或无固定种子的 `Math.random()`，以免并行渲染时闪烁错帧。
2. **Chromium 关键帧缓动避坑**：若在 HTML/SVG 动画中使用 CSS `@keyframes`，每段 `animation-timing-function` 必须写字面量 `cubic-bezier(...)`，不要在 `@keyframes` 内部用 `var(--token)`（Chromium 会静默退化为线性匀速）。
3. **资源加载门禁**：Remotion 中加载本地 JSON、图片、自定义字体或远程数据时，统一经 `staticFile()` 并配合 `delayRender()` / `continueRender()` 等待就绪后再出帧；中文字体优先系统苹方或本地打包字体（如霞鹜文楷），防止中文回退缺字。
4. **动画质感对齐**：默认遵循 `$VISUAL_STUDIO_ROOT/workbenches/code-video-workbench/ANIMATION_PRINCIPLES.md`，禁用无理由线性匀速，主动作前加 2–5 帧蓄力，多元素错开 2–6 帧入场与收尾，关键信息留 0.3–0.6 秒阅读停顿。
5. **音频与字幕驱动**：有旁白或 SRT 字幕时，以字幕时间码作为镜头与标签触发基准；背景音乐相对人声做压低（侧链闪避），片尾保留自然收束与定格帧。
6. **Three.js / WebGL 无头渲染**：浏览器 3D 或 WebGL 场景导出时优先经本机 Chrome/Playwright/Puppeteer 确定性逐帧抓取（Remotion WebGL 场景配 `--gl=angle`），避免实机录屏丢帧。

## 4. 导出格式与验收标准

- **常规通用成片**：H.264 编码 + `yuv420p` 像素格式 + AAC 音频（`.mp4`），确保微信、手机和剪映直接可播。
- **叠加剪辑用透明成片**：ProRes 4444 + `yuva444p10le` 像素格式（`.mov`），供剪映/PR 直接叠层免抠像。
- **交付前双检**：
  1. 用 `ffprobe` 核实分辨率、帧率、总时长、编码格式与音轨完整，排查音频削波；
  2. 从成品抽取开头、中段、高潮、转场与结尾关键帧拼接成总览图放入 `预览/`，人工/视觉复核无裁切、无文字重叠、无黑帧后再交付。
