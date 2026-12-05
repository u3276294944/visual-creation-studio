# Visual Creation Studio · AI 视觉与视频创作总工坊

> **An open-source, multi-engine AI Agent visual & video production framework** — unifying programmatic code animation (5 engines + 2D hand-painted watercolor MV), viral video reverse-engineering & multi-channel generation, and 7-stage Cloud GPU (Colab G4/L4) AI short-film pipelines under strict project isolation, two-step visual pre-review, and zero-waste GPU billing discipline.
>
> **一套面向 AI Coding Agent（Claude Code / Codex / Antigravity / Cindy / Pi）的开源视觉与视频创作工程体系** —— 统管「五引擎代码动效 + 手绘水彩 2D MV」「爆款视频逆向三通道出片」「Google Colab 云端 GPU 七阶段 AI 短片管线」三大工作流，内置前置选型、两步预审门禁、三层看图自检与云端算力停费双核销规范。

---

## 核心架构 · Architecture

```mermaid
flowchart LR
    U["创作者需求 / 音频 / 参考视频"] --> A["AGENTS.template.md<br/>视觉创作总控规则 + 7大 Agent Skills"]
    A --> W1["工作流一：代码动效与程序化视频<br/>5 引擎底座 + 2D 水彩 MV + 22 份配方"]
    A --> W2["工作流二：视频逆向与三通道出片<br/>深度灰模 + 多通道调度 + 6帧对比质检"]
    A --> W3["工作流三：Colab 云端 GPU AI 短片<br/>7阶段管线 + ComfyUI + 停费双核销"]
    W1 --> Q["标准化项目隔离落盘<br/>projects/YYYYMMDD_项目名/{素材,源码,预览,成片}"]
    W2 --> Q
    W3 --> Q
    Q --> V["硬核交付验收<br/>ffprobe + blackdetect + volumedetect + 关键帧总览图"]
```

---

## 三大核心工作流 · Three Production Workflows

### 1. 代码动效与程序化视频（五引擎底座 + 手绘水彩 2D MV）
位于 [`workbenches/code-video-workbench/`](workbenches/code-video-workbench/)、[`skills/2d-mv/`](skills/2d-mv/) 与 [`recipes/`](recipes/)：

| 引擎 / 管线 | 擅长题材 | 工程入口 |
| --- | --- | --- |
| **Manim Community** | 数学公式推导、几何变换、算法与物理概念可视化 | `workbenches/code-video-workbench/manim/` |
| **Remotion** | 数据图表、产品发布短片、文字排版动效、透明叠层 UI | `workbenches/code-video-workbench/remotion/` |
| **Motion Canvas** | 代码演示、流程图/架构演变、时间轴编排科普片 | `workbenches/code-video-workbench/motion-canvas/` |
| **Three.js + WebGL** | 3D 交互场景、地球航线、粒子宇宙网、着色器视觉 | `workbenches/code-video-workbench/threejs/` |
| **Blender Headless** | 电影级 3D 渲染、物理刚体/布料模拟、3D 转绘素模底片 | `skills/blender-flow/` + `skills/colab-blender-headless-render/` |
| **手绘水彩 2D 角色 MV** | 音乐节拍锁死、歌词卡点分镜、手绘水彩 2D 角色动画 MV | `skills/2d-mv/`（内置 `mv_audio_prep.py` 自动测 BPM/首拍 + `init_mv_project.mjs`） |

- **迪士尼 12 原则五引擎落参**：内置 [`ANIMATION_PRINCIPLES.md`](workbenches/code-video-workbench/ANIMATION_PRINCIPLES.md)，彻底消除 AI 代码动画“站桩、发飘、匀速机械感”。
- **22 份按需加载汉化配方**：总目见 [`recipes/00_动效配方总目录.md`](recipes/00_动效配方总目录.md)，按题材只读对应单份 `.md`，极大节省上下文 Token。
- **两步预审门禁**：涉及角色与 3D 叙事时，强制先出 **静态定妆图** → 再出 **8–10 秒高潮动态彩排片** → 确认后才启动数千帧全片精渲。

### 2. 爆款视频逆向与三通道出片
位于 [`workbenches/video-reverse-workbench/`](workbenches/video-reverse-workbench/)：
- **逆向知识库与提示词母本**：[`KNOWLEDGE_BASE.md`](workbenches/video-reverse-workbench/KNOWLEDGE_BASE.md) 与 [`AGENTS.md`](workbenches/video-reverse-workbench/AGENTS.md)。
- **三通道低清试样铁律**：先报预计消耗，优先跑 `360p`/`480p` 动作构图试样，满意后再升 `1080p`。
- **自动化音轨回配与 6 帧并排质检**：[`video_pipeline_helper.py`](workbenches/video-reverse-workbench/video_pipeline_helper.py) 一键完成去音轨、裁切对齐、原音轨回配及原片/成片 6 帧并排对比图生成。

### 3. Google Colab 云端 GPU 与 7 阶段 AI 短片工作站
位于 [`workbenches/ai-cinema-workstation/`](workbenches/ai-cinema-workstation/) 与 [`scripts/colab-acct`](scripts/colab-acct)：
- **全流程工程脚本**：环境体检 `doctor.py`、剧本工程脚手架 `story_project.py`、Google Flow 批量生图 `flow_batch_generate.js`、ComfyUI / MiniMax-H3 工作流构建 `h3_workflow_builder.py`、G4 GPU 语音合成 `g4_gpu_voice_studio.py`、双卡分片渲染 `dual_g4_render.py`、1.0x 24fps 音画锁定后期 `cinema_post_1x.py` 与算力计量 `colab_meter.py`。
- **防卡死与停费双核销**：配合 `skills/colab-exec-anti-hang/` 与 `scripts/colab-acct`，坚持单账号有序调度（不跨号并发），任务完成或中断第一时间释放全部 GPU，并用 `colab sessions` 空闲 + `colab usage` 速率 `0.00/hr` 实测回显核销。

---

## 仓库目录 · Directory Structure

```text
visual-creation-studio/
├── README.md                           # 项目总览与快速上手
├── AGENTS.template.md                  # 脱敏可移植总控规则模板（适配任意 AI Agent）
├── LICENSE                             # MIT License
├── CREDITS.md                          # 上游开源底座与原协议致谢清单
├── scripts/
│   ├── setup.sh                        # 一键挂载 7 个 Agent Skills 与工作目录
│   ├── bootstrap-upstream.sh           # 按需拉取第三方开源上游底座（保持主仓轻量）
│   └── colab-acct                      # 跨平台 Colab 多账号隔离与一键停费工具
├── skills/                             # 7 个标准 Agent Skills（SKILL.md）
│   ├── 2d-mv/                          # 手绘水彩 2D MV 闭环 + tools/（BPM检测/歌词对齐/脚手架）
│   ├── code-video-engine/              # 五引擎前置选型与两步预审
│   ├── vibe-remotion/                  # Remotion / Three.js / Canvas 配方动效规范
│   ├── blender-flow/                   # Blender 素模底片 → Google Flow AI 转绘
│   ├── ai-cinema-studio/               # 7 阶段 AI 短片工作流与 SOP 参考
│   ├── colab-blender-headless-render/  # Colab 无头 Cycles 分片渲染与保活核销
│   └── colab-exec-anti-hang/           # Colab 远端执行防卡死机制
├── workbenches/
│   ├── code-video-workbench/           # 5 引擎最小可运行骨架 + ANIMATION_PRINCIPLES.md
│   ├── video-reverse-workbench/        # 视频逆向知识库 + video_pipeline_helper.py
│   └── ai-cinema-workstation/          # AI 短片 7 阶段 Python/JS 流水线脚本
└── recipes/                            # 00_动效配方总目录.md + 01–22 汉化动效指南
```

---

## 快速上手 · Quick Start

### 1. 克隆并一键初始化
```bash
git clone https://github.com/u3276294944/visual-creation-studio.git
cd visual-creation-studio
bash scripts/setup.sh
```
然后在你的 Shell 配置文件（`~/.zshrc` 或 `~/.bashrc`）中加入：
```bash
export VISUAL_STUDIO_ROOT="/path/to/visual-creation-studio"
```

### 2. 按需拉取第三方上游底座（可选）
为保持本仓库轻量（`< 1 MB`）并严格遵守上游协议，第三方底座通过脚本按需拉取：
```bash
# 仅拉取 2D 手绘水彩 MV 底座（JohnHeibel/ClaudeAnimationBase, MIT）
bash scripts/bootstrap-upstream.sh --2d-mv

# 仅拉取 Google Flow MCP 桥接（vynnlee/google-flow-mcp）
bash scripts/bootstrap-upstream.sh --flow-mcp

# 全部拉取
bash scripts/bootstrap-upstream.sh --all
```

### 3. 接入你的 AI Agent
- **Agent Skills**：`scripts/setup.sh` 已自动将 `skills/*` 软链至 `~/.agents/skills/`，支持遵循 `SKILL.md` 规范的各类 AI Agent 自动召回。
- **系统规则**：将 [`AGENTS.template.md`](AGENTS.template.md) 合并进你的工作区 `AGENTS.md` 或 `CLAUDE.md` 即可开启完整三工作流 + 两步预审 + 验收闭环。

---

## 安全与开源合规承诺 · Security & Hygiene

- **零隐私残留**：无任何硬编码个人路径、个人账号、Cookie、Token 或 API Key；本地凭据与媒体文件已全部纳入 `.gitignore`。
- **零侵权素材**：不包含任何受版权保护的音频、商业字体、第三方成片或闭源模型权重。
- **零体积膨胀**：不包含 `node_modules/`、`.venv/`、构建产物与第三方大型源码库；上游项目均在 [`CREDITS.md`](CREDITS.md) 完整致谢并按需拉取。

## License

Original scripts, skills, templates, and documentation in this repository are released under the [MIT License](LICENSE). See [CREDITS.md](CREDITS.md) for upstream open-source attributions.
