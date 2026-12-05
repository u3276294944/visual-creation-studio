#!/usr/bin/env python3
"""
Environment & Toolchain Health Check (`doctor.py`) for AI Cinema Studio Kit.
Checks local runtimes, Google Colab CLI/MCP, colab-dfs-ext, google-flow-mcp,
Chrome CDP port 9333, and AI agent MCP JSON configurations.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request

HOME = os.path.expanduser("~")
KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOW_DEFAULT_DIR = os.path.join(KIT_ROOT, "tools", "google-flow-mcp")

MCP_CONFIG_CANDIDATES = [
    os.path.join(HOME, ".gemini", "config", "mcp_config.json"),
    os.path.join(HOME, ".claude.json"),
    os.path.join(HOME, ".cursor", "mcp.json"),
]


def cmd_version(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=6)
        out = (res.stdout or res.stderr).strip().splitlines()
        return out[0] if out else None
    except Exception:
        return None


def find_bin(name: str) -> str | None:
    p = shutil.which(name)
    if p:
        return p
    for extra in (
        os.path.join(HOME, ".local", "bin", name),
        os.path.join(HOME, ".local", "node", "bin", name),
        os.path.join("/opt/homebrew/bin", name),
        os.path.join("/usr/local/bin", name),
    ):
        if os.path.isfile(extra) and os.access(extra, os.X_OK):
            return extra
    return None


def check_cdp(port: int = 9333) -> tuple[bool, str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.8)
    try:
        sock.connect(("127.0.0.1", port))
        sock.close()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as resp:
            info = json.loads(resp.read().decode("utf-8"))
        return True, info.get("Browser", "CDP Active")
    except Exception:
        return False, "Not running (normal until you launch Google Flow browser)"


def check_mcp_configs() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for path in MCP_CONFIG_CANDIDATES:
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            servers = data.get("mcpServers", {})
            found[path] = {
                "has_colab_mcp": "colab-mcp" in servers or "colab" in servers,
                "has_google_flow": "google-flow" in servers or "google-flow-mcp" in servers,
            }
        except Exception as exc:
            found[path] = {"error": str(exc)}
    return found


def run_doctor(strict: bool = False) -> dict:
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    node_bin = find_bin("node")
    node_ver = cmd_version([node_bin, "-v"]) if node_bin else None
    uv_bin = find_bin("uv")
    colab_bin = find_bin("colab")
    colab_mcp_bin = find_bin("colab-mcp")
    colab_dfs_bin = find_bin("colab-dfs-ext") or os.path.join(HOME, ".local", "bin", "colab-dfs-ext")
    if not os.path.isfile(colab_dfs_bin):
        colab_dfs_bin = None
    ffmpeg_bin = find_bin("ffmpeg") or find_bin("ffprobe")
    gh_bin = find_bin("gh")

    flow_candidates = [
        FLOW_DEFAULT_DIR,
        os.path.join(HOME, ".gemini", "antigravity", "scratch", "google-flow-mcp"),
    ]
    flow_dir = next(
        (d for d in flow_candidates if os.path.exists(os.path.join(d, "src", "index.js"))),
        None,
    )

    cdp_ok, cdp_info = check_cdp(9333)
    mcp_status = check_mcp_configs()

    checks = {
        "python3_9plus": {"ok": sys.version_info >= (3, 9), "detail": py_ver},
        "node_18plus": {
            "ok": bool(node_ver and int(node_ver.lstrip("v").split(".")[0]) >= 18),
            "detail": node_ver or "missing",
        },
        "uv": {"ok": bool(uv_bin), "detail": uv_bin or "missing"},
        "ffmpeg": {"ok": bool(ffmpeg_bin), "detail": ffmpeg_bin or "missing"},
        "colab_cli": {"ok": bool(colab_bin), "detail": colab_bin or "missing"},
        "colab_mcp": {"ok": bool(colab_mcp_bin), "detail": colab_mcp_bin or "missing"},
        "colab_dfs_ext": {"ok": bool(colab_dfs_bin), "detail": colab_dfs_bin or "missing (optional unless mounting Drive over tunnel)"},
        "google_flow_mcp": {"ok": bool(flow_dir), "detail": flow_dir or "missing"},
        "chrome_cdp_9333": {"ok": cdp_ok, "detail": cdp_info, "optional": True},
        "gh_cli": {"ok": bool(gh_bin), "detail": gh_bin or "missing", "optional": True},
        "mcp_configs": mcp_status,
        "kit_root": KIT_ROOT,
    }

    print("=== AI Cinema Studio Kit :: Environment Doctor ===")
    required_failures = 0
    for name, info in checks.items():
        if not isinstance(info, dict) or "ok" not in info:
            continue
        opt = info.get("optional", False)
        tag = "OK" if info["ok"] else ("INFO" if opt else "MISSING")
        if not info["ok"] and not opt:
            required_failures += 1
        print(f"  [{tag:7s}] {name:18s} -> {info['detail']}")

    print("\n--- MCP Config Files ---")
    if not mcp_status:
        print("  (none detected yet — run bash install.sh to register colab-mcp & google-flow)")
    for path, st in mcp_status.items():
        print(f"  {path}: {st}")

    if strict and required_failures > 0:
        sys.exit(1)
    return checks


def main() -> None:
    parser = argparse.ArgumentParser(description="Check AI Cinema Studio Kit installation health.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any required dependency is missing")
    parser.add_argument("--json", action="store_true", help="Output JSON summary")
    args = parser.parse_args()

    if args.json:
        import io
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        res = run_doctor(strict=False)
        sys.stdout = old
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if args.strict:
            req_bad = any(
                isinstance(v, dict) and not v.get("optional") and "ok" in v and not v["ok"]
                for v in res.values()
            )
            if req_bad:
                sys.exit(1)
    else:
        run_doctor(strict=args.strict)


if __name__ == "__main__":
    main()
