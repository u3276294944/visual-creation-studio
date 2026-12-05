#!/usr/bin/env python3
"""Shared ComfyUI remote HTTP/tunnel API & FFmpeg utilities for AI Cinema Studio."""

from __future__ import annotations

import io
import json
import mimetypes
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HEADERS = {"User-Agent": "Mozilla/5.0"}


def find_ffmpeg() -> str:
    """Locate a working ffmpeg binary across ~/.local/bin, Homebrew, and PATH."""
    for cand in (
        os.path.expanduser("~/.local/bin/ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        shutil.which("ffmpeg") or "",
    ):
        if cand and os.path.exists(cand):
            return cand
    raise FileNotFoundError("ffmpeg not found. Please install ffmpeg (e.g., `brew install ffmpeg` or `apt install ffmpeg`).")


def probe_duration(path: str, ff: str | None = None) -> float:
    """Probe media duration in seconds using ffmpeg stderr output (no separate ffprobe needed)."""
    ff = ff or find_ffmpeg()
    out = subprocess.run([ff, "-i", path], capture_output=True, text=True).stderr
    if "Duration: " not in out:
        raise RuntimeError(f"Could not parse duration for {path}")
    t = out.split("Duration: ")[1].split(",")[0].strip()
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def scale_image(src: str, dst: str, w: int, h: int, ff: str | None = None) -> None:
    """Center-crop and Lanczos-scale any still frame to exact (w, h) dimensions."""
    ff = ff or find_ffmpeg()
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    subprocess.run(
        [
            ff, "-y", "-loglevel", "error", "-i", src,
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}",
            "-frames:v", "1", "-q:v", "2", dst,
        ],
        check=True,
    )


def http_json(url: str, data: dict | None = None, timeout: int = 30) -> dict:
    """Send GET or POST JSON request with retry tolerance for tunnel transients."""
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={**HEADERS, "Content-Type": "application/json"} if data is not None else HEADERS,
        method="POST" if data is not None else "GET",
    )
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())


def free_vram(base_url: str) -> None:
    """Ask remote ComfyUI instance to unload idle models and purge fragmented CUDA VRAM."""
    base_url = base_url.rstrip("/")
    try:
        http_json(f"{base_url}/free", {"unload_models": True, "free_memory": True}, timeout=30)
    except Exception:
        pass


def upload_file(base_url: str, local_path: str, remote_name: str | None = None, overwrite: bool = True) -> str:
    """Upload an image or audio file to ComfyUI /upload/image (used for both images and wavs)."""
    base_url = base_url.rstrip("/")
    remote_name = remote_name or os.path.basename(local_path)
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    mime = mimetypes.guess_type(remote_name)[0] or "application/octet-stream"
    with open(local_path, "rb") as f:
        file_bytes = f.read()

    body = io.BytesIO()
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="image"; filename="{remote_name}"\r\n'.encode())
    body.write(f"Content-Type: {mime}\r\n\r\n".encode())
    body.write(file_bytes)
    body.write(f"\r\n--{boundary}\r\n".encode())
    body.write(b'Content-Disposition: form-data; name="overwrite"\r\n\r\n')
    body.write(b"true" if overwrite else b"false")
    body.write(f"\r\n--{boundary}--\r\n".encode())

    for attempt in range(4):
        try:
            req = urllib.request.Request(
                f"{base_url}/upload/image",
                data=body.getvalue(),
                headers={**HEADERS, "Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            resp = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
            return resp["name"]
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2.0 * (attempt + 1))
    return remote_name


def run_remote_wf(base_url: str, wf: dict, label: str, max_wait: int = 720) -> tuple[float, dict]:
    """Submit a ComfyUI API workflow and poll /history until completion or OOM/error."""
    base_url = base_url.rstrip("/")
    try:
        resp = http_json(f"{base_url}/prompt", {"prompt": wf}, timeout=30)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"[{label}] submit failed: {exc.read().decode()[:1500]}") from exc
    pid = resp["prompt_id"]
    t0 = time.time()
    while True:
        time.sleep(2.0)
        el = time.time() - t0
        if el > max_wait:
            raise TimeoutError(f"[{label}] timed out after {el:.0f}s > {max_wait}s")
        try:
            hist = http_json(f"{base_url}/history/{pid}", timeout=20)
        except Exception:
            continue
        if pid in hist:
            st = hist[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(f"[{label}] execution error: {json.dumps(st)[:1500]}")
            return el, hist[pid].get("outputs", {})


def download_output_file(base_url: str, outputs: dict, dst_path: str) -> None:
    """Download the first generated video/image/audio file from ComfyUI /view into dst_path."""
    base_url = base_url.rstrip("/")
    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    for _node_id, out_obj in outputs.items():
        for key in ("images", "videos", "gifs", "audio"):
            if key in out_obj and out_obj[key]:
                item = out_obj[key][0]
                qs = urllib.parse.urlencode(
                    {
                        "filename": item["filename"],
                        "subfolder": item.get("subfolder", ""),
                        "type": item.get("type", "output"),
                    }
                )
                for attempt in range(4):
                    try:
                        req = urllib.request.Request(f"{base_url}/view?{qs}", headers=HEADERS)
                        data = urllib.request.urlopen(req, timeout=180).read()
                        with open(dst_path, "wb") as f:
                            f.write(data)
                        return
                    except Exception:
                        if attempt == 3:
                            raise
                        time.sleep(2.0 * (attempt + 1))
    raise FileNotFoundError(f"No output file found in ComfyUI outputs: {json.dumps(outputs)[:600]}")
