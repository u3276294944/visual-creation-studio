#!/usr/bin/env bash
set -euo pipefail

# One-click local setup for Visual Creation Studio
# Installs Agent Skills into ~/.agents/skills/, creates isolated projects/ & upstream/ directories,
# and optionally installs colab-acct into ~/.local/bin/.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_TARGET="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
BIN_TARGET="${LOCAL_BIN_DIR:-$HOME/.local/bin}"
MODE="symlink"

for arg in "$@"; do
  case "$arg" in
    --copy) MODE="copy" ;;
    --symlink) MODE="symlink" ;;
    -h|--help)
      echo "Usage: bash scripts/setup.sh [--symlink | --copy]"
      echo "  --symlink (default): Symlink skills/* into \$HOME/.agents/skills/"
      echo "  --copy:              Copy skills/* into \$HOME/.agents/skills/"
      exit 0
      ;;
  esac
done

echo "=== Visual Creation Studio Setup ==="
echo "Repo root:     $ROOT_DIR"
echo "Skills target: $SKILLS_TARGET ($MODE)"

mkdir -p "$ROOT_DIR/projects" "$ROOT_DIR/projects/cinema" "$ROOT_DIR/upstream" "$SKILLS_TARGET" "$BIN_TARGET"

for skill_dir in "$ROOT_DIR"/skills/*; do
  [ -d "$skill_dir" ] || continue
  name="$(basename "$skill_dir")"
  dest="$SKILLS_TARGET/$name"
  if [ "$MODE" = "symlink" ]; then
    ln -sfn "$skill_dir" "$dest"
  else
    rm -rf "$dest"
    cp -R "$skill_dir" "$dest"
  fi
  echo "  [skill] $name -> $dest"
done

if [ -f "$ROOT_DIR/scripts/colab-acct" ]; then
  chmod +x "$ROOT_DIR/scripts/colab-acct"
  ln -sfn "$ROOT_DIR/scripts/colab-acct" "$BIN_TARGET/colab-acct"
  echo "  [cli]   colab-acct -> $BIN_TARGET/colab-acct"
fi

echo ""
echo "Next steps:"
echo "  1. Export the studio root in your shell profile (~/.zshrc or ~/.bashrc):"
echo "       export VISUAL_STUDIO_ROOT=\"$ROOT_DIR\""
echo "  2. Optional: fetch third-party upstream bases on demand:"
echo "       bash \"$ROOT_DIR/scripts/bootstrap-upstream.sh\" --2d-mv"
echo "  3. Optional: install engine dependencies inside workbenches/code-video-workbench/"
echo "  4. Copy AGENTS.template.md into your AI agent workspace rules."
