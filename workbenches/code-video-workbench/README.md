# 代码视频工作台

工作台路径为 `$VISUAL_STUDIO_ROOT/workbenches/code-video-workbench`。四套示例可直接重跑，输出为 H.264 MP4，1280 × 720，24 fps，2 秒。

**动画质感规范**：编写代码动画、动效或 3D 运镜前，统一遵循本目录的 [ANIMATION_PRINCIPLES.md](ANIMATION_PRINCIPLES.md)（迪士尼 12 原则 5 引擎精简落参版）。

| 引擎 | 本机版本 | 工程入口 | 示例输出路径 |
| --- | --- | --- | --- |
| Manim Community | 0.22.1 · Python 3.13.13 | `manim/test_scene.py` | `manim/out/smoke_manim.mp4` |
| Remotion | 4.0.547 · React 19.3.1 · React Three Fiber 9.8.2 | `remotion/src/index.tsx` | `remotion/out/smoke_remotion.mp4` |
| Motion Canvas | 3.17.2 · Vite 6.4.6 | `motion-canvas/src/project.ts` | `motion-canvas/out/smoke_motion_canvas.mp4` |
| Three.js | 0.187.0 · Vite 8.4.0 · Playwright Core 1.65.1 · Anime.js 4.5.0 · Tween.js 25.0.0 · Ammo.js (`ammojs-typed` 1.1.0) · TSL Textures 3.0.5 | `threejs/scene.js` | `threejs/out/smoke_threejs.mp4` |
| Blender | 5.2.1 LTS · Cycles Metal（Apple M4 GPU） | `/Applications/Blender.app` | 由渲染命令指定 |

## 一键出片

```sh
cd $VISUAL_STUDIO_ROOT/workbenches/code-video-workbench
./manim/render.sh
npm --prefix remotion run render
npm --prefix motion-canvas run render
npm --prefix threejs run render
```

### Manim

渲染脚本调用工程自己的 `.venv`。交互开发可在 `manim/` 执行 `source .venv/bin/activate`。如需重建环境，在 `manim/` 执行以下命令。本机 Cairo、Pango 和 `pkg-config` 已就绪。

```sh
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
```

中文用 `Text` 和系统苹方字体渲染。使用 `MathTex` 时，需另配 LaTeX 工具链。

### Remotion

执行 `npm --prefix remotion run studio` 预览。出片入口调用 Remotion CLI，使用本机 Google Chrome，并以 `ThreeCanvas` 同步 React 三维画面和视频帧。

### Motion Canvas

执行 `npm --prefix motion-canvas run dev` 后，用浏览器打开终端显示的本地地址进入编辑器。命令行导出会启动仅本机可访问的 Vite 服务，由无头 Chrome 调用 Motion Canvas 的 Video (FFmpeg) 导出器。输出后自动关闭服务和浏览器。工程以依赖覆盖固定 Vite 6.4.6。样片导出范围、尺寸和帧率在 `motion-canvas/src/render.ts`。

### Three.js

执行 `npm --prefix threejs run dev` 预览。导出脚本用无头 Chrome 逐帧读取画布，由本机 FFmpeg 编码。可传入路径、帧率和秒数，输出尺寸为 1280 × 720。相对输出路径以 `threejs/` 为基准。

```sh
npm --prefix threejs run render -- out/custom.mp4 30 4
```

`threejs/` 工程已内置 `animejs`（二维/SVG 动效）、`@tweenjs/tween.js`（缓动过渡）、`ammojs-typed`（Bullet 刚体物理）与 `tsl-textures`（程序化 TSL 纹理库）。三个 Node 工程各有 `package-lock.json`。重建依赖时在对应工程内运行 `npm ci`。本机运行环境为 Node.js 26.13.1、Google Chrome 158.0.8127.38、FFmpeg 8.1.1。Motion Canvas 和 Three.js 可通过环境变量 `CHROME_EXECUTABLE` 指定 Chrome 路径。

### Blender

替换下面的工程和输出路径即可批量渲染场景帧，输出目录需已存在。帧范围、相机和渲染设备沿用工程设置。

```sh
"/Applications/Blender.app/Contents/MacOS/Blender" \
  --background "/完整路径/工程.blend" --python-exit-code 1 \
  --python-expr "import bpy; r=bpy.context.scene.render; r.image_settings.media_type='VIDEO'; r.ffmpeg.format='MPEG4'; r.ffmpeg.codec='H264'" \
  -o "/完整路径/out/video" -a
```

使用 Metal 时，在 Blender 偏好设置的系统页为 Cycles 选中 Apple M4 GPU，在场景中选用 Cycles 和 GPU Compute。

### SuperCollider（程序化音效与音频合成）

本机已通过 Homebrew Cask 安装 `/Applications/SuperCollider.app`（`sclang 3.14.1`、`scsynth 3.14.1`）。无头出片时可通过 `Score.recordNRT` 离线渲染 WAV 音轨，再用 FFmpeg 与视频画面合并：

```sh
/Applications/SuperCollider.app/Contents/MacOS/sclang /完整路径/synth.scd </dev/null
```
