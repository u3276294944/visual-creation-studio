#!/usr/bin/env bash
set -euo pipefail

# On-demand fetcher for third-party open-source upstream bases.
# Keeps the main repository feather-light and strictly license-separated.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream"
mkdir -p "$UPSTREAM_DIR"

usage() {
  cat <<'EOF'
Usage: bash scripts/bootstrap-upstream.sh [flags]

Flags:
  --2d-mv       Clone JohnHeibel/ClaudeAnimationBase (MIT) and run npm install
  --flow-mcp    Clone vynnlee/google-flow-mcp into ai-cinema-workstation/tools/ and run npm install
  --explainer   Clone vibe-motion/remotion-code-motion-explainer into upstream/
  --all         Fetch all optional upstream bases above
  -h, --help    Show this help
EOF
}

fetch_2d_mv() {
  local dir="$UPSTREAM_DIR/claude-animation-base"
  if [ -d "$dir/.git" ]; then
    echo "[skip] $dir already exists"
  else
    echo "[clone] JohnHeibel/ClaudeAnimationBase -> $dir"
    git clone --depth 1 https://github.com/JohnHeibel/ClaudeAnimationBase.git "$dir"
  fi
  if command -v npm >/dev/null 2>&1; then
    echo "[npm] installing dependencies in $dir"
    (cd "$dir" && npm install)
  fi
}

fetch_flow_mcp() {
  local dir="$ROOT_DIR/workbenches/ai-cinema-workstation/tools/google-flow-mcp"
  mkdir -p "$(dirname "$dir")"
  if [ -d "$dir/.git" ]; then
    echo "[skip] $dir already exists"
  else
    echo "[clone] vynnlee/google-flow-mcp -> $dir"
    git clone --depth 1 https://github.com/vynnlee/google-flow-mcp.git "$dir"
  fi
  if command -v npm >/dev/null 2>&1; then
    echo "[npm] installing dependencies in $dir"
    (cd "$dir" && npm install)
  fi
}

fetch_explainer() {
  local dir="$UPSTREAM_DIR/remotion-code-motion-explainer"
  if [ -d "$dir/.git" ]; then
    echo "[skip] $dir already exists"
  else
    echo "[clone] vibe-motion/remotion-code-motion-explainer -> $dir"
    git clone --depth 1 https://github.com/vibe-motion/remotion-code-motion-explainer.git "$dir"
  fi
}

if [ $# -eq 0 ]; then
  usage
  exit 0
fi

for arg in "$@"; do
  case "$arg" in
    --2d-mv) fetch_2d_mv ;;
    --flow-mcp) fetch_flow_mcp ;;
    --explainer) fetch_explainer ;;
    --all)
      fetch_2d_mv
      fetch_flow_mcp
      fetch_explainer
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown flag: $arg" >&2; usage; exit 1 ;;
  esac
done

echo "Done!"
