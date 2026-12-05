# Google Colab Hardware Matrix & CCU Economics

| Tier / Accelerator | Exact GPU | VRAM | RAM | Approx. CCU/hr | Ideal Role in AI Cinema Studio |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CPU High-RAM** | None | 0 GB | ~53 GB | `0.00` (Free) | Inspecting Google Drive, unpacking archives, dry-runs |
| **T4 (`t4`)** | Tesla T4 | 15 GB | 51 GB | `1.19` | Lightweight utility scripts only (too tight for H3 video) |
| **L4 (`l4`)** | RTX L4 | 22.5 GB | 53 GB | `1.71` | Wan 2.2 `5B` / `4x-UltraSharp` / Flux FP8 image gen |
| **G4 (`g4`)** | **RTX PRO 6000 Blackwell** | **96 GB** | **188 GB+** | `8.71 – 10.05` | **Recommended Standard**: `MiniMax-H3` I2V + GPU Audio (`scheme_a` fits comfortably in 96GB VRAM + NVMe `3.4 TB` local disk) |
| **H100 (`h100`)** | H100 | 80 GB | 167 GB | `18.05` | Heavy 14B/LTX-2 training; avoid for H3 (costs ~2x G4 per hour with less VRAM) |

## Tri-Parallel NVMe Provisioning (`scheme_a`)

Use `cloud/launch_g4_comfyui_fast.py` with `--scheme scheme_a` on G4:
- Downloads ~42.33 GB (`MiniMax-H3` High/Low/VAE/Audio + `4x-UltraSharp` + Realism LoRAs) over parallel aria2/hf-transfer streams directly to `/content/ComfyUI` local NVMe (never Google Drive FUSE!).
- Exposes ComfyUI externally via Cloudflare quick tunnel (`https://*.trycloudflare.com`).
- Parallel dual-G4 rendering cuts a 20–25 shot film GPU phase from ~40 minutes down to ~18 minutes at the **same total CCU cost**.

## Safe Drive Mounting via MCP

- Never run interactive `drive.mount()` cells expecting user clicks over headless sessions unless required.
- Use `cloud/mcp_dfs_mount.py` + `colab-dfs-ext` when moving artifacts directly to/from Drive.
- Remember: `colab auth login --force-oauth` requires the user to manually check the Google Drive permission box during OAuth consent.
