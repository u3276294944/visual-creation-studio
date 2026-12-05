---
name: 2d-mv
description: 在需要用纯代码制作手绘水彩 2D 角色 MV、卡通剧情短片或音乐叙事动画时使用。基于外置盘
  ClaudeAnimationBase（p5.js + p5.brush + Chrome + FFmpeg）底座，自动执行音频 BPM
  与首拍偏移检测、歌词时间轴对齐、逐乐句分镜表（STORYBOARD.md）先拍板再编码、两步预审、三层看图自检与 24fps 音画同步精渲交付。
example-prompt: 用这首 MP3 歌曲和歌词，帮我做一支手绘水彩风 2D 角色 MV，先测 BPM 和对齐歌词时间轴，出分镜表给我拍板再开始写代码。
---

# 手绘水彩 2D 角色 MV 动画制作规范

用于以程序化手绘水彩风格（`p5.js` + `p5.brush` + 无头 Chrome + FFmpeg）制作音乐 MV 与 2D 角色剧情短片。核心特征：真实水彩渗色与纸纹、12fps 稳定手绘煮线（Line Boil）、31 种微表演情绪、纯 2D 五视角转身、大笔刷横扫与虹膜转场，以及严格对齐音乐节拍与歌词剧情的导演节奏。

## 本地底座与参考文档

- **详细配方**：`$VISUAL_STUDIO_ROOT/recipes/21_手绘水彩2D角色MV动画.md`
- **共享渲染底座**：`$VISUAL_STUDIO_ROOT/upstream/claude-animation-base/`
  - 编码前必读原装规则与 API：`ANIMATION_GUIDE.md`
  - 角色表情与视角设定表：`docs/emotions.jpg`、`docs/views.jpg`
  - 扩展工具目录：`tools/`（`init_mv_project.mjs`、`mv_audio_prep.py`、`mv_helpers.js`）
- **项目隔离铁律**：严禁修改模板底座；每次新作品必须建在 `$VISUAL_STUDIO_ROOT/projects/YYYYMMDD_项目名/`（含 `素材/`、`源码/`、`预览/`、`成片/`）。

## 开工前必确认 5 项输入

1. 歌曲/音频文件路径（或剪裁段落时长）。
2. 歌词来源（`.lrc`/`.srt` 优先；无时间轴时支持纯文本辅助对齐、本机 ASR 转写或助手直听音频校对）。
3. 角色方案（默认方块小人 Clawd 换装体系，或自定义 2D 主角/配角）。
4. 画幅与帧率（默认 `1920×1080 / 24fps`）。
5. 字幕策略（纯无字演绎 / 底部中文歌词轨 `mvCaption` / 高潮句手绘弹幕大字 `mvPopText`）。

## 核心七步工作流

### 1. 建项与音乐/歌词卡点分析（必做）

运行脚手架建立独立项目目录并自动分析音频：

```bash
node $VISUAL_STUDIO_ROOT/skills/2d-mv/tools/init_mv_project.mjs \
  --name=YYYYMMDD_项目名 \
  --title="歌名" \
  --audio=/绝对路径/歌曲.mp3 \
  --lyrics=/绝对路径/歌词.lrc
```

- 自动输出 `预览/mv_audio_analysis.json`、`预览/STORYBOARD_DRAFT.md` 与 `源码/src/mv_lyrics.js`。
- **BPM 与首拍校验**：检查实测 `bpm`、`offset`（首拍秒数）与候选倍速/半速；对照副歌乐句长度确认真实节拍（必要时加 `--bpm=<值>` 重跑），将结果写入 `源码/src/config.js` 的 `PROJECT`。
- **歌词时间轴补全**：无 `.lrc`/`.srt` 时，可运行 `mv_audio_prep.py --transcribe` 调用本机 ASR，或由助手直接读取音频文件听写并补齐精确时间码至 `mv_lyrics.js`。

### 2. 逐乐句分镜表（`STORYBOARD.md`）先拍板再编码

把歌词按乐句与小节拍点整理为正式 `STORYBOARD.md`，必须写明：
- **Logline**（一句话故事冲突）与**首尾呼应母题**；
- **全片色彩情绪弧线**（前奏 → 主歌 → 转折 → 副歌高潮 → 尾声的色板变化）；
- **逐句镜头表**：起止时间与小节、歌词原句、**可见的动作事件与喜剧演出**（严禁站桩对口型）、角色情绪键与道具、进出转场方式。

**硬门禁**：必须先向用户展示分镜表并获批，再开始写任何 `src/scenes/` 动画代码。

### 3. 角色与核心道具静态定妆预审

先实现主角/配角换装与关键道具绘制，用 `node render.mjs --stills=... --out=../预览/stills` 输出静态定妆图请用户确认造型、比例（中景 `u=20–28`、特写 `u=40–70`）与背景分离度。

### 4. 手绘水彩与微表演编码铁律

- **媒介统一**：全量使用 `paint()` 与 `inkLine()`（角色用平面 `wash` + 墨线，背景用渗色水彩 `fill`，光源用 `glow()`）；禁用原生 `rect()`/`ellipse()` 与纯黑纯白。
- **独立煮线**：每个独立背景层、道具、特效前调用 `boilSeed(key)`，保持 12fps 手绘微抖但不乱闪。
- **纯 2D 视角**：严禁 3D 旋转；转身用 `turn()` 经五视角配 `smear` 残影完成。
- **表演与卡点**：情绪切换一律走 `emotions()`（蓄力 → 惊愕 → 回弹）；弹跳、冲击与切镜通过 `pulse()`/`beatN()` 锁死 `PROJECT.bpm` 与 `offset`；镜头衔接必带 `brushWipe()`、`iris()`、动作剪辑或推拉转场；每帧必须是时间 `t` 的纯函数。
- **中文字幕与弹幕**：按需在 `studio.html` 挂载 `src/mv_lyrics.js` 与 `src/mv_helpers.js`，使用 `mvCaption(t)` 绘制底部字幕、`mvPopText()` 绘制高潮手绘弹幕字、`mvColorArc()` 驱动全片色彩弧线；若需转场笔刷遮住文字，先调用 `flushLetters()`。

### 5. 三级“看图自检”闭环（逐镜验收）

每完成一个镜头，在 `源码/` 中运行 `render.mjs` 导出三层诊断图并实际打开核查修复，严禁盲写全片：
1. **联系表（`--sheet`）**：检查构图、色弧与每条信息阅读时长（24 帧 = 1 秒）。
2. **逐帧条带（`--strip`）**：检查蓄力、弧线、过冲、转场衔接与静止元素煮线是否稳定。
3. **局部放大裁切（`--crop` / `--crop-at`）**：检查脚是否踩地、手持道具是否贴合手臂末端、表情是否清晰。

### 6. 动态彩排预审

先对 5–10 秒核心高潮/转折段快渲彩排片（`node render.mjs --clip --range=a:b --audio=../素材/音频 --out=../预览/rehearsal.mp4`），确认音乐卡点与动作因果逻辑。

### 7. 多进程精渲与成片验收

- **改图重渲硬门禁**：按反馈修改任何画面、角色或剧情细节后，严禁直接启动后台局部或全片重渲；必须先导出修改后的关键帧预审图发给用户确认，等用户满意并明确放行后再开渲，避免浪费耗时渲染算力并防止中途反复返工。

```bash
cd $VISUAL_STUDIO_ROOT/projects/YYYYMMDD_项目名/源码
node render.mjs --frames --workers=4
node render.mjs --encode --audio=../素材/歌曲.mp3 --out=../成片/YYYYMMDD_项目名.mp4
```

- 交付前必做 `ffprobe` 规格核验（H.264 `yuv420p`、AAC 音频、`24fps`、音画时长一致）与全片关键帧拼图抽检，确认无黑帧、无裁切、无穿帮后附绝对路径交付。
- 创建与执行本技能不自动触发对外发布、发消息或上传平台等外部动作。
