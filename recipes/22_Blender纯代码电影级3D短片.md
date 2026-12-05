# 22_Blender纯代码电影级3D短片（SDF角色+绒毛+防穿模+光流稳帧）

- **来源**：`awesomeguy2323/keep-warm`（全流程纯 Python 驱动 Blender Cycles 电影级 3D 动画短片架构），适配本机 **Blender 5.2.1 LTS + Apple M4 Metal 硬件光追** 并抽象为通用电影短片底座。
- **适用场景**：制作 15–45 秒**皮克斯/电影质感纯代码 3D 角色动画短片**（动物/玩偶/萌物主角、10 万级绒毛/羽毛、雨雪湖面/森林/微缩夜景、情感故事镜头），全程零手工建模与零外部 3D 资产，支持宽银幕 `2.39:1`（`1920×804`）或标准 `16:9`（`1920×1080`）。
- **配套源码与工具底座**：`$VISUAL_STUDIO_ROOT/upstream/blender-sdf-cinema/`
  - 独立后期/质检虚拟环境：`.venv/bin/python`（预装 `numpy`、`scipy`、`opencv-python-headless`、`OpenEXR`、`opencolorio`、`soundfile`、`pillow`）
  - 通用核心库 `core/`：
    - `core/geo.py`：Perlin/FBM/Ridged 噪声、无极点 `quadsphere`、SDF 平滑布尔建模（`smin`/`smax`/`sd_ellipsoid`/`sd_cone_capsule`）、切向拉普拉斯松弛 `sdf_mesh`、眼眶雕刻 `carve_eye_sockets`、面积分层采样 `Surf` 与两级 KDTree 绒毛梳理 `groom`
    - `core/bl.py`：Apple Silicon Metal + `metalrt='ON'` 配置、Cycles OIDN GPU 预设、高速批量网格/曲线构造、着色器节点 DSL `NT`、闭式无噪大气雾与点光源空气散射 `atmosphere_group` / `apply_atmosphere`、二次弹射降耗 `cheap_secondary`、凹面虹膜+独立角膜+弧形眼睑、通用 `FurDeform` 几何节点
    - `core/anim.py`：无过冲单调三次样条 `Clip.c()`、二阶弹簧惯性 `spring()`、呼吸微动 `drift()`、心跳双峰 `pulse()`、Blender 5.2 分层通道袋烘焙 `channelbag()`/`bake()`、防滑步摇摆步态 `plant_waddle_walk()`、四元数连续景深相机 `bake_camera()`
    - `core/audit.py`：基于 `BVHTree` 三射线奇偶表决的逐帧穿模深度测量、脚底离地/滑步排查、头/道具峰值加加速度（Jerk）检测
    - `core/post.py`：线性 EXR 读取、对数空间 `DISOpticalFlow` 3 帧运动补偿稳帧（专治低采样降噪导致的毛发沸腾闪烁）、多尺度能量守恒泛光、暗角、Blender 5.2 OCIO `AgX` 色调映射与中间调加权胶片颗粒
    - `core/render_budget.py`：支持断点续渲与实测温控降频的动态 SPP 预算调度器
    - `core/qc.py`：成片序列逐帧萤火虫噪点、高光裁切、近重复帧、非切镜闪烁突变与光流残差对比检测
  - 项目初始化脚手架：`init_3d_project.py`
  - 原装完整示范工程参考：`reference_keep_warm/`（`keep-warm` 原版建模、镜头、光效与交响编曲代码）

---

## 动工前必确认的参数
1. **主角与核心道具**：角色品类、萌感比例、标志配色与互动道具（例如小鸭子 + 纸船/发光萤火虫/小莲灯）。
2. **故事弧线与镜头数**：默认 18–24 秒、5–6 个电影镜头（建立孤独/探索 → 发现互动 → 转折危机 → 温暖高潮 → 治愈收尾）。
3. **画幅与氛围色调**：默认宽银幕 `1920×804`（`2.39:1`）或 `1920×1080`（`16:9`），`24fps`；确定冷暖色调对比（如冷蓝暮雨 vs 暖金微光）。
4. **声音方案**：可选 SuperCollider 程序化合成配乐+环境音效，或轻量 CC0 采样器编曲。

---

## 七大核心电影级黑科技（直接复用）

1. **SDF 数学雕塑 + 无极点立方球松弛（`core/geo.py`）**
   - 用 `sd_ellipsoid`、`sd_cone_capsule` 与平滑并/交 `smin`/`smax` 拼出圆润连贯躯干与头脸，再把无极点 `quadsphere` 射线投影并做切向拉普拉斯松弛，获得均匀无极点四边面，天然杜绝 UV 接缝与硬拼球体感。
2. **两级 KDTree 绒毛梳理 + 曲面跟随风场（`core/geo.py` + `core/bl.py`）**
   - 经 `Surf.sample()` 做面积加权分层采样（眼周与面部加密、眼眶/嘴根抠空），再由 `groom()` 按贴面流向场生成先细簇（`clump2`）后大簇（`clump`）的自然毛簇；通过 `GeometryNodeDeformCurvesOnSurface` 绑定到变形网格，并用毛根位置采样 4D 噪声让整簇毛随风同步摆动。
3. **皮克斯级凹面虹膜 + 独立角膜 + 弧形遮阳板眼睑（`core/bl.py`）**
   - 先用 `carve_eye_sockets()` 在头模抠出眼窝；眼球虹膜区域向内凹陷制造真实折射视差，内置放射状纤维噪声与极微弱 `IRIS_LIFT` 自发光防暗场死眼；外罩独立透明高光 `Cornea`（关闭 `visible_shadow`/`visible_diffuse`）配专属 `Light Linking` 眼神光灯；上下眼睑为带圆润厚边的球壳并配 `arch` 形态键，确保眨眼/开心/委屈自然贴合且绝不互穿。
4. **闭式无噪大气雾 + 羽毛内透暖光（`core/bl.py`）**
   - 放弃昂贵且噪点重的物理体积雾，用 `apply_atmosphere()` 在材质末级挂载闭式指数雾与点光源解析空气散射（`ATMOS` 节点组），并关闭所有非光源材质的 `emission_sampling='NONE'` 避免 Cycles 灯光树浪费算力；配合 `Light Linking` 遮挡列表把角色皮肤排除出内光源，实现“暖光穿过皮肤从绒毛内部透出”的电影级透光效果。
5. **无过冲样条 + 贴地防滑步步态 + 骨骼/形态键分工（`core/anim.py`）**
   - 动作通道用单调三次样条 `Clip.c()` 保证无意外回弹、二阶弹簧 `spring()` 做头顶呆毛与翅膀余震、`plant_waddle_walk()` 自动按抬脚俯仰补偿脚底最低点防止插地与滑步；大幅下蹲位移交给骨骼而非形态键，防止脸部皮肤相对眼球滑移。
6. **BVHTree 逐帧几何体检（`core/audit.py`）**
   - 正式精渲前自动跑全帧 `BVHTree` 射线奇偶碰撞检查，量化打印翅膀/嘴/道具穿模毫米数、脚底离地高度、着地滑步距离与动作加加速度尖峰，用数据修干净人眼容易漏看的穿帮。
7. **EXR 光流 3 帧稳帧 + 多尺度泛光 + AgX 调色（`core/post.py` + `core/qc.py`）**
   - Cycles 渲染输出 16-bit 线性 `OPEN_EXR`（`ZIP` 压缩），在 `.venv` 中先在对数空间用 `DISOpticalFlow` 做前后 3 帧边缘保护运动补偿稳帧，彻底消除低采样 OIDN 降噪带来的毛发沸腾闪烁；再叠多尺度物理泛光、暗角、Blender 5.2 OCIO `AgX - Medium High Contrast` 色调映射与微弱胶片颗粒；最后用 `core/qc.py` 自动扫萤火虫噪点与异常跳帧。

---

## 标准化制作流程（严格落实两步本机预审）

### 1. 建项初始化
```bash
python3 $VISUAL_STUDIO_ROOT/upstream/blender-sdf-cinema/init_3d_project.py \
  --name=YYYYMMDD_项目名 --title="短片名"
```
项目目录自动落在 `$VISUAL_STUDIO_ROOT/projects/YYYYMMDD_项目名/`（含 `素材/`、`源码/`、`预览/`、`成片/`，并软链 `源码/cinema_core`）。

### 2. 第一步本机预审：静态角色与主场景定妆图（必过门禁）
- 编写 `源码/character.py`（生成 `build/character.blend`）与 `源码/lookdev.py`；
- 渲染**多视角角色定妆拼图**（正/3/4侧/正侧/表情特写）与**主场景电影静帧定妆图**（带真实大气雾、水/雪/地面与光影），存入 `预览/` 并交用户审阅确认造型、比例、毛发质感与故事分镜。

### 3. 第二步本机预审：全镜装配 + BVH 几何体检 + 低清动态彩排片
- 编写 `源码/world.py` 与 `源码/film.py` 装配全部镜头 `build/shot1.blend ... shotN.blend`；
- 运行 `audit.py` 消除穿模与滑步；
- 低分辨率快渲动态彩排片（如 `50%` 分辨率、`8–12 spp` 或 EEVEE Playblast）拼成带镜头编号的彩排 MP4 存入 `预览/`，交用户确认节奏、镜头因果与表演逻辑。

### 4. 分镜预算精渲 + 光流稳帧调色 + 音效合成与成片验收
- 通过 `core/render_budget.py` 断点续渲全片线性 EXR（Apple M4 Metal 硬件光追下，20 秒约 480 帧可按 24–48 spp 合理控制在 1–2 小时内，耗时超 15 分钟须后台脱钩并配完成唤醒）；
- 用 `.venv/bin/python` 跑 `core/post.py` 稳帧调色出 16-bit PNG，跑 `core/qc.py` 查零坏帧零闪烁；
- 用 SuperCollider（`/Applications/SuperCollider.app/Contents/MacOS/sclang`）或 Python 合成贴合镜头帧号的原创配乐与环境音；
- FFmpeg 压制通用交付母版（H.264 `yuv420p` + `bt709` + `tv` + `AAC` + `+faststart`）存入 `成片/`，执行 `ffprobe`、`blackdetect` 与 12 帧实片抽检拼图验收后附绝对路径交付。
