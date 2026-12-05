---
name: colab-blender-headless-render
description: 在 Google Colab 云端 GPU 上运行 Blender 5.2.1 无头 Cycles 光追长动画分片渲染：涵盖 Linux 无头依赖安装、OPTIX/OIDN GPU 驱动与时间轴相机 Marker 对齐、G4 超时回退 L4 4 并发渲染、本机 60 秒守护保活、远端压制 MP4、本地 ffprobe 核验与 2x3 抽帧质检，以及异常必执行的停机归零核销。适用于需要用 Colab 显卡批量渲染数百至上万帧 Blender 动画的工程。
---

# Colab Blender 5.2.1 无头 GPU 长动画渲染

## 目标

将已内嵌贴图的 `.blend` 工程在 Google Colab GPU 上稳定渲染为满帧无缺的 1080p 高清无声 MP4，回传本地完成逐帧参数核验与视觉抽检，并在收尾或异常时确保云端算力完全释放归零。

## 执行步骤

### 1. 申请并确认 Colab GPU 实例
- 启动实例前先执行 `colab sessions < /dev/null` 与 `colab usage < /dev/null` 记录初始余额并确认无重复在线会话。
- 按算力与预算申请 `G4`、`A100` 或 `L4`；若 `G4` 申请约 75 秒仍未分配，则直接回退申请 `NVIDIA L4`。
- 规则：后续所有 `colab exec` 调用均显式传入 `REQUEST_TIMEOUT=60` 并关闭标准输入阻塞（如 `< /dev/null` 或 `subprocess.DEVNULL`），因为高负载或冷启动时默认短握手易超时断连。

### 2. 安装 Linux 无头依赖与 Blender 5.2.1 LTS
- 在远端实例一次性安装无头图形运行库、下载并解压官方 Linux x64 包，随后校验版本与 GPU 信息：
  ```bash
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq \
    libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libxkbcommon0 libsm6 libice6 ffmpeg aria2 curl xz-utils
  BLENDER_URL="https://download.blender.org/release/Blender5.2/blender-5.2.1-linux-x64.tar.xz"
  aria2c -x 8 -s 8 -k 1M -o blender-5.2.1-linux-x64.tar.xz -d /content "$BLENDER_URL" \
    || curl -fSL --retry 3 -o /content/blender-5.2.1-linux-x64.tar.xz "$BLENDER_URL"
  tar -xf /content/blender-5.2.1-linux-x64.tar.xz -C /content
  rm -f /content/blender-5.2.1-linux-x64.tar.xz
  /content/blender-5.2.1-linux-x64/blender --version
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
  ```
- 规则：解压运行 Blender 前必须装齐上述 X11/OpenGL 共享库，否则即使带 `-b` 无头参数启动也会因缺少动态链接库直接报错退出。

### 3. 编写 Blender 5.2.1 无头 GPU 分片驱动脚本
- 驱动脚本按 `blender -b <project.blend> -P <render_driver.py> -- <out_dir> <start_frame> <end_frame>` 接收参数，核心配置如下：
  1. **Cycles GPU 后端**：设置 `scene.render.engine = "CYCLES"` 与 `scene.cycles.device = "GPU"`；在 `bpy.context.preferences.addons["cycles"].preferences` 中优先尝试 `"OPTIX"`（不可用时回退 `"CUDA"`），调用 `prefs.get_devices()` 后仅将匹配该后端的设备设为 `d.use = True`。
  2. **降噪与常驻缓存**：保留工程采样数设置，启用 `scene.cycles.use_denoising = True`、`scene.cycles.denoiser = "OPENIMAGEDENOISE"`、`scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"`、`scene.cycles.denoising_use_gpu = True` 与 `scene.render.use_persistent_data = True`。
  3. **分片占位与命名**：输出 `JPEG`（quality `95`）至 `<out_dir>/frame_####`，同时开启 `scene.render.use_file_extension = True`、`scene.render.use_overwrite = False`、`scene.render.use_placeholder = True`。
  4. **分片首帧相机 Marker 对齐**：在调用 `bpy.ops.render.render(animation=True)` 前遍历 `scene.timeline_markers`，找到 `mk.camera` 非空且 `mk.frame <= start_f` 的最大帧标记，并将其相机赋给 `scene.camera`。
- 规则：
  - 并发分片必须使用 Blender 5.2.1 有效属性 `scene.render.use_placeholder = True` 搭配 `use_overwrite = False`，否则多进程写入同一目录会发生争抢或破坏断点续跑。
  - 从中段帧号起渲的分片必须在脚本里手动同步 `scene.camera` 到最近的历史时间轴 Marker，因为跳帧启动时 Blender 不会自动回溯前面已触发的相机切换。

### 4. 单帧试点验收与远端多并发分片自愈渲染
- 上传打包好全部贴图的 `.blend` 工程、驱动脚本与远端调度脚本，先试渲染 1–2 个代表帧并回传检查分辨率、贴图、降噪与光影无误后再全量开跑。
- 远端通过 `setsid python3 -u /content/render_master.py </dev/null >>/content/render_master.log 2>&1 &` 后台启动多并发调度：
  - 在 `NVIDIA L4`（24 GB 显存）上默认开启 `4` 并发进程（每分片 `200–250` 帧）；更大显存 GPU 可结合试点期 `nvidia-smi` 显存占用适当提高并发。
  - 每轮结束后自动扫描并删除 `<1000` 字节的损坏或残余占位帧，将缺失帧重新合并为连续区间自动补渲（最多 3–4 轮），确认有效帧数等于总帧数后再进入压制。
- 规则：严禁跳过试点直接盲跑数千帧，且并发数必须为显存留足安全余量，避免显存溢出触发 OOM 导致分片反复失败。

### 5. 本机独立进程守护保活与远端 MP4 压制
- 本地通过独立进程组（`nohup perl -MPOSIX -e 'setsid; exec @ARGV' ...`）运行守护脚本，每 `60` 秒执行一次轻量化 `colab exec` 查询远端有效帧数、`render_master.py` 存活状态、`blender` 进程数、MP4 大小及 `nvidia-smi` 利用率，实现 Colab 活跃保活与进度日志记录；若远端主调度意外退出且未写入终态标记，自动拉起续跑（设最大重启次数上限，如 `2` 次）。
- 远端确认全帧就绪后直接执行无损级 H.264 压制并先做远端 `ffprobe` 自检，写入状态标记文件：
  ```bash
  ffmpeg -y -framerate 24 -i /content/frames/frame_%04d.jpg \
    -c:v libx264 -crf 15 -preset fast -pix_fmt yuv420p -r 24 /content/colab_raw_1080p.mp4
  ```
- 规则：长耗时渲染必须采用远端后台调度 + 本机 60 秒轮询，并在远端合成为单文件 MP4 后再下载，避免同步长连接中断或下载数千张散帧引发超时。

### 6. 回传校验、6 帧抽检与强制停机归零
- 守护脚本检测到远端 `OK` 标记后，使用 `colab download -s <session> /content/colab_raw_1080p.mp4 <local_mp4>`（含失败重试）拉取成片，校验本地文件字节数与远端一致。
- 在本机依次运行逐帧 `ffprobe` 校验与 6 帧 2×3 视觉抽检拼图（注意 1-indexed 帧号 `f` 在 `select` 滤镜中对应 0-indexed `n = f - 1`）：
  ```bash
  ffprobe -v error -count_frames -select_streams v:0 \
    -show_entries stream=codec_name,width,height,r_frame_rate,nb_read_frames,duration \
    -of default=noprint_wrappers=1 <local_mp4>

  ffmpeg -y -i <local_mp4> \
    -vf "select='eq(n,f1)+eq(n,f2)+eq(n,f3)+eq(n,f4)+eq(n,f5)+eq(n,f6)',scale=640:360,tile=3x2" \
    -vsync vfr -frames:v 1 -q:v 2 <qc_2x3.jpg>
  ```
- 无论成功或异常中断，守护脚本的 `finally` 块均须立即执行 `colab stop -s <session>`（失败自动重试），并实测保存 `colab sessions < /dev/null` 与 `colab usage < /dev/null` 回显凭证。
- 规则：停机与归零校验必须写在 `finally` 兜底块中，确保任何中间报错都不会遗留在线 GPU 持续计费。

## 验收标准

1. **成片完整**：本地 `ffprobe -count_frames` 实测编码为 `h264`、目标分辨率（如 `1920x1080`）、目标帧率（如 `24/1`）且 `nb_read_frames` 精确等于工程总帧数，字节数与远端一致。
2. **画面合格**：目视检查 6 帧 2×3 抽检拼图，确认无黑帧、花屏、贴图丢失或中段分片相机错位。
3. **计费归零**：`colab sessions < /dev/null` 返回 `No active sessions found on server.`，且 `colab usage < /dev/null` 同时满足 `Usage rate: 0.00/hr` 与 `Active assignments: 0`。
