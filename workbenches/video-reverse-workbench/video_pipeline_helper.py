#!/usr/bin/env python3
"""
Leaf Yeah! (@leaf_sanren) 全自动视频逆向与出片辅助工具集
功能子命令：
1. prep-ref          : 参考视频预处理（剥离音轨 -an、四角台标模糊、按 <=10s 切段并留 0.15s 余量）
2. extract-last-frame: 截取视频最后一帧高清 PNG（用于通道三长镜头尾帧续写）
3. restore-audio     : 将原视频音轨配回生成的无声/替换音轨成片
4. compare-6frames   : 从原片与成片各等距抽 6 帧，生成上下并排 6 帧对比验收图（带时间戳标注）
5. depth-gray        : 调用本地或 HuggingFace transformers Depth-Anything-V2 生成深度灰模视频（供 Google Flow 过审）
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_cmd(cmd, check=True):
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}):\n{res.stderr}")
    return res


def get_video_info(video_path: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
        "-of", "json", video_path
    ]
    res = run_cmd(cmd)
    data = json.loads(res.stdout)
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    duration = float(fmt.get("duration") or stream.get("duration") or 0.0)
    width = int(stream.get("width") or 1280)
    height = int(stream.get("height") or 720)
    return {"duration": duration, "width": width, "height": height}


def cmd_prep_ref(args):
    src = Path(args.input).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    info = get_video_info(str(src))
    w, h, dur = info["width"], info["height"], info["duration"]

    vf_filters = []
    if args.blur_corners:
        cw = max(64, int(w * 0.16))
        ch = max(40, int(h * 0.10))
        # Blur four corners to mask TV/platform watermarks
        vf_filters.append(
            f"delogo=x=4:y=4:w={cw}:h={ch}:show=0,"
            f"delogo=x={w - cw - 4}:y=4:w={cw}:h={ch}:show=0,"
            f"delogo=x=4:y={h - ch - 4}:w={cw}:h={ch}:show=0,"
            f"delogo=x={w - cw - 4}:y={h - ch - 4}:w={cw}:h={ch}:show=0"
        )

    max_sec = float(args.max_segment_sec)
    overlap = float(args.overlap_sec)
    outputs = []

    if max_sec > 0 and dur > max_sec:
        # Split into segments <= max_sec (default 9.8s so it is <=10s for Gemini API)
        step = max_sec - overlap
        idx = 0
        start = 0.0
        while start < dur - 0.3:
            end = min(dur, start + max_sec)
            seg_len = end - start
            out_file = out_dir / f"{src.stem}_seg{idx:02d}_{start:.1f}s-{end:.1f}s.mp4"
            cmd = ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{seg_len:.3f}"]
            if args.strip_audio:
                cmd.append("-an")
            else:
                cmd.extend(["-c:a", "aac"])
            if vf_filters:
                cmd.extend(["-vf", ",".join(vf_filters), "-c:v", "libx264", "-crf", "18", "-preset", "fast"])
            else:
                cmd.extend(["-c:v", "libx264", "-crf", "18", "-preset", "fast"])
            cmd.append(str(out_file))
            run_cmd(cmd)
            outputs.append({"segment": idx, "start": round(start, 2), "end": round(end, 2),
                            "duration": round(seg_len, 2), "recommended_target_sec": round(max(1.0, seg_len - 0.15), 2),
                            "path": str(out_file)})
            if end >= dur:
                break
            start += step
            idx += 1
    else:
        out_file = out_dir / f"{src.stem}_prepped.mp4"
        cmd = ["ffmpeg", "-y", "-i", str(src)]
        if args.strip_audio:
            cmd.append("-an")
        if vf_filters:
            cmd.extend(["-vf", ",".join(vf_filters), "-c:v", "libx264", "-crf", "18", "-preset", "fast"])
        else:
            cmd.extend(["-c:v", "copy"])
        cmd.append(str(out_file))
        run_cmd(cmd)
        outputs.append({"segment": 0, "start": 0.0, "end": round(dur, 2),
                        "duration": round(dur, 2), "recommended_target_sec": round(max(1.0, dur - 0.15), 2),
                        "path": str(out_file)})

    print(json.dumps({"input": str(src), "info": info, "outputs": outputs}, ensure_ascii=False, indent=2))


def cmd_extract_last_frame(args):
    src = Path(args.input).expanduser().resolve()
    out = Path(args.output).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    info = get_video_info(str(src))
    ts = max(0.0, info["duration"] - 0.08)
    cmd = ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)]
    run_cmd(cmd)
    print(json.dumps({"input": str(src), "timestamp": round(ts, 3), "output": str(out)}, ensure_ascii=False))


def cmd_restore_audio(args):
    ref = Path(args.ref_video).expanduser().resolve()
    gen = Path(args.gen_video).expanduser().resolve()
    out = Path(args.output).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(gen),
        "-i", str(ref),
        "-map", "0:v:0",
        "-map", "1:a:0?",
        "-c:v", "copy",
        "-c:a", "aac",
        "-shortest",
        str(out)
    ]
    run_cmd(cmd)
    print(json.dumps({"ref_video": str(ref), "gen_video": str(gen), "output": str(out)}, ensure_ascii=False))


def cmd_compare_6frames(args):
    from PIL import Image, ImageDraw, ImageFont

    ref = Path(args.ref_video).expanduser().resolve()
    gen = Path(args.gen_video).expanduser().resolve()
    out = Path(args.output).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    n = int(args.frames)

    ref_info = get_video_info(str(ref))
    gen_info = get_video_info(str(gen))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        ref_imgs = []
        gen_imgs = []
        for i in range(n):
            frac = (i + 0.5) / n
            t_ref = max(0.0, min(ref_info["duration"] - 0.05, ref_info["duration"] * frac))
            t_gen = max(0.0, min(gen_info["duration"] - 0.05, gen_info["duration"] * frac))
            rf = tmp / f"ref_{i}.jpg"
            gf = tmp / f"gen_{i}.jpg"
            run_cmd(["ffmpeg", "-y", "-ss", f"{t_ref:.3f}", "-i", str(ref), "-frames:v", "1", "-q:v", "2", str(rf)])
            run_cmd(["ffmpeg", "-y", "-ss", f"{t_gen:.3f}", "-i", str(gen), "-frames:v", "1", "-q:v", "2", str(gf)])
            ref_imgs.append((t_ref, Image.open(rf).convert("RGB")))
            gen_imgs.append((t_gen, Image.open(gf).convert("RGB")))

        thumb_w = 360
        aspect = ref_info["height"] / max(1, ref_info["width"])
        thumb_h = int(thumb_w * aspect)
        pad = 12
        header_h = 36
        canvas_w = n * thumb_w + (n + 1) * pad
        canvas_h = 2 * (thumb_h + header_h) + 3 * pad
        canvas = Image.new("RGB", (canvas_w, canvas_h), (24, 24, 28))
        draw = ImageDraw.Draw(canvas)

        for i in range(n):
            x = pad + i * (thumb_w + pad)
            # Row 1: Reference
            t_r, im_r = ref_imgs[i]
            im_r = im_r.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            y1 = pad + header_h
            draw.text((x + 6, pad + 8), f"REF #{i+1} ({t_r:.1f}s)", fill=(160, 220, 255))
            canvas.paste(im_r, (x, y1))

            # Row 2: Generated
            t_g, im_g = gen_imgs[i]
            im_g = im_g.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            y2 = 2 * pad + thumb_h + 2 * header_h
            draw.text((x + 6, y2 - header_h + 8), f"GEN #{i+1} ({t_g:.1f}s)", fill=(160, 255, 180))
            canvas.paste(im_g, (x, y2))

        canvas.save(out, quality=92)
    print(json.dumps({"ref_video": str(ref), "gen_video": str(gen), "frames": n, "output": str(out)}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="Leaf Yeah! 全自动视频逆向与出片辅助脚本")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prep-ref", help="预处理参考视频（去音轨、糊四角台标、按<=10s切段）")
    p_prep.add_argument("--input", "-i", required=True, help="原视频路径")
    p_prep.add_argument("--out-dir", "-o", required=True, help="输出目录")
    p_prep.add_argument("--strip-audio", action="store_true", default=True, help="剥离音轨（默认开启）")
    p_prep.add_argument("--keep-audio", dest="strip_audio", action="store_false", help="保留音轨")
    p_prep.add_argument("--blur-corners", action="store_true", help="模糊四角台标")
    p_prep.add_argument("--max-segment-sec", type=float, default=9.8, help="最大切段秒数（默认9.8s适配Gemini API 10s上限；设0不切段）")
    p_prep.add_argument("--overlap-sec", type=float, default=0.8, help="切段重叠秒数")
    p_prep.set_defaults(func=cmd_prep_ref)

    p_last = sub.add_parser("extract-last-frame", help="截取成片最后一帧用于尾帧续写")
    p_last.add_argument("--input", "-i", required=True)
    p_last.add_argument("--output", "-o", required=True)
    p_last.set_defaults(func=cmd_extract_last_frame)

    p_aud = sub.add_parser("restore-audio", help="将原视频音轨配回成片")
    p_aud.add_argument("--ref-video", "-r", required=True)
    p_aud.add_argument("--gen-video", "-g", required=True)
    p_aud.add_argument("--output", "-o", required=True)
    p_aud.set_defaults(func=cmd_restore_audio)

    p_cmp = sub.add_parser("compare-6frames", help="原片与成片各抽6帧生成上下并排对比验收图")
    p_cmp.add_argument("--ref-video", "-r", required=True)
    p_cmp.add_argument("--gen-video", "-g", required=True)
    p_cmp.add_argument("--output", "-o", required=True)
    p_cmp.add_argument("--frames", "-n", type=int, default=6)
    p_cmp.set_defaults(func=cmd_compare_6frames)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
